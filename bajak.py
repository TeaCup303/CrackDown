#!/usr/bin/env python3
"""
bajak.py - Minecraft Bedrock Marketplace content harvester.

Memindai premium_cache milik Minecraft, mendeteksi konten yang BARU di-download,
lalu membungkusnya menjadi .mcaddon / .mcpack yang bisa langsung di-import.

Pemakaian:
    python bajak.py                 # scan + proses konten baru (default: sync)
    python bajak.py scan            # cuma lapor, tidak menulis apa pun
    python bajak.py sync            # proses + tulis ke folder output
    python bajak.py list            # isi folder output
    python bajak.py doctor          # tampilkan path yang terdeteksi
    python bajak.py reset           # lupakan state (proses ulang semua)

Opsi:
    --src PATH      paksa lokasi premium_cache
    --out PATH      folder hasil (default: bajak_out)
    --force         proses ulang walau tidak berubah
    --no-fix-skins  jangan perbaiki skins.json yang terenkripsi
    --open          buka folder hasil di Explorer setelah selesai
    --json          keluaran mesin (JSON)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------- konstanta

KINDS = {
    "behavior_packs": "BP",
    "resource_packs": "RP",
    "skin_packs": "skin",
    "persona": "persona",
}
CACHE_FILES = {"contents.json", "signatures.json"}
STATE_NAME = "_bajak_state.json"
LOG_NAME = "_bajak_log.txt"

LANG_ORDER = ("en_US", "en_GB", "id_ID", "en_US.lang")
BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

# ---------------------------------------------------------------- util kecil


def out(text: str = "") -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", "replace").decode("ascii"))


def safe_name(name: str, fallback: str = "pack") -> str:
    name = BAD_CHARS.sub("-", (name or "")).strip().strip(".").strip()
    name = re.sub(r"\s+", " ", name)
    return name[:120] or fallback


def load_json(data, default=None):
    """json.loads yang toleran BOM / bytes."""
    try:
        if isinstance(data, bytes):
            data = data.decode("utf-8-sig", "ignore")
        return json.loads(data)
    except Exception:
        return default


def read_manifest(folder: Path):
    return load_json((folder / "manifest.json").read_bytes(), {}) or {}


def read_manifest_zip(zf: zipfile.ZipFile):
    try:
        return load_json(zf.read("manifest.json"), {}) or {}
    except Exception:
        return {}


def lang_lookup(lines, key):
    for line in lines:
        line = line.split("##")[0]
        if "=" in line:
            k, v = line.split("=", 1)
            if k.strip() == key and v.strip():
                return v.strip()
    return None


def lang_first(lines, prefix):
    for line in lines:
        line = line.split("##")[0]
        if "=" in line:
            k, v = line.split("=", 1)
            if k.strip().startswith(prefix) and v.strip():
                return v.strip()
    return None


def lang_lines_dir(folder: Path):
    for loc in LANG_ORDER:
        p = folder / "texts" / f"{loc}.lang"
        if p.is_file():
            yield loc, p.read_text(encoding="utf-8-sig", errors="ignore").splitlines()


def lang_lines_zip(zf: zipfile.ZipFile):
    for loc in LANG_ORDER:
        for entry in (f"texts/{loc}.lang", f"texts/{loc}"):
            try:
                yield loc, zf.read(entry).decode("utf-8-sig", "ignore").splitlines()
                break
            except KeyError:
                continue


# ---------------------------------------------------------------- fingerprint


def fingerprint(folder: Path, is_dir: bool) -> str:
    """Hash ringan: nama + ukuran + mtime. Cukup untuk deteksi konten baru."""
    h = hashlib.sha1()
    if is_dir:
        for root, dirs, files in os.walk(folder):
            dirs.sort()
            for fn in sorted(files):
                if fn in CACHE_FILES:
                    continue
                p = Path(root) / fn
                st = p.stat()
                h.update(f"{p.relative_to(folder).as_posix()}|{st.st_size}|{int(st.st_mtime)}\n".encode())
    else:
        st = folder.stat()
        h.update(f"{folder.name}|{st.st_size}|{int(st.st_mtime)}\n".encode())
        with open(folder, "rb") as f:
            h.update(hashlib.sha1(f.read()).digest())
    return h.hexdigest()


# ---------------------------------------------------------------- deteksi cache


def candidate_roots() -> list[Path]:
    cands: list[Path] = []
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData/Roaming"))
    local = Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local"))
    cands += [
        appdata / "Minecraft Bedrock",
        appdata / "Minecraft Bedrock Preview",
        local / "Packages/Microsoft.MinecraftUWP_8wekyb3d8bbwe/LocalState",
        local / "Packages/Microsoft.MinecraftWindowsBeta_8wekyb3d8bbwe/LocalState",
    ]
    # semua paket Minecraft di folder Packages
    packages = local / "Packages"
    if packages.is_dir():
        for p in packages.iterdir():
            if "Minecraft" in p.name and (p / "LocalState").is_dir():
                cands.append(p / "LocalState")
    return cands


def find_cache(explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit).expanduser()
        if p.name != "premium_cache" and (p / "premium_cache").is_dir():
            p = p / "premium_cache"
        return p if p.is_dir() else None
    for root in candidate_roots():
        if not root.is_dir():
            continue
        direct = root / "premium_cache"
        if direct.is_dir():
            return direct
        # kadang di dalam LocalState/games/com.mojang
        for sub in root.glob("*/premium_cache"):
            if sub.is_dir():
                return sub
        for sub in root.glob("*/*/premium_cache"):
            if sub.is_dir():
                return sub
    return None


# ---------------------------------------------------------------- inventaris


class Item:
    """Satu paket di dalam premium_cache (folder atau file zip)."""

    catalog: dict = {}  # uuid -> nama item persona (dari personaCatalogItemCache.json)

    def __init__(self, kind: str, path: Path):
        self.kind = kind
        self.path = path
        self.key = f"{kind}:{path.name}"
        self.is_dir = path.is_dir()
        self.manifest = read_manifest(path) if self.is_dir else {}
        self._z = None
        self.error = None
        if not self.is_dir and not self.manifest:
            try:
                self._z = zipfile.ZipFile(path)
                self.manifest = read_manifest_zip(self._z)
            except Exception as exc:  # bukan zip rusak / bukan pack
                self.error = f"tidak bisa dibaca: {exc}"

    @property
    def uuid(self) -> str:
        return (self.manifest.get("header") or {}).get("uuid", "") or ""

    @property
    def raw_name(self) -> str:
        return (self.manifest.get("header") or {}).get("name", "") or ""

    @property
    def dependencies(self) -> list[str]:
        return [d.get("uuid", "") for d in self.manifest.get("dependencies", []) if isinstance(d, dict)]

    @property
    def modules(self) -> list[str]:
        return [m.get("type", "") for m in self.manifest.get("modules", []) if isinstance(m, dict)]

    def lang_lines(self):
        if self.is_dir:
            return lang_lines_dir(self.path)
        if self._z is None:
            try:
                self._z = zipfile.ZipFile(self.path)
            except Exception:
                return iter(())
        return lang_lines_zip(self._z)

    def display_name(self) -> str:
        raw = self.raw_name
        if raw and not raw.startswith(("pack.", "skinpack.")):
            return raw
        wanted = raw if raw else "pack.name"
        for _, lines in self.lang_lines():
            v = lang_lookup(lines, wanted)
            if v:
                return v
        # persona: cari judul item di dalam lang-nya (persona.<x>.title)
        if self.kind == "persona":
            for _, lines in self.lang_lines():
                for line in lines:
                    line = line.split("##")[0]
                    if "=" not in line:
                        continue
                    k, v = (x.strip() for x in line.split("=", 1))
                    if k.startswith("persona.") and k.endswith(".title") and v:
                        return v
            # terakhir: nama dari katalog marketplace (kalau ada)
            cat = Item.catalog.get(self.uuid)
            if cat:
                return cat
        for _, lines in self.lang_lines():
            v = lang_first(lines, "skinpack.") or lang_lookup(lines, "pack.name")
            if v:
                return v
        return safe_name(self.path.name.rstrip("="), "pack")

    def changelog_sig(self) -> str:
        st = self.path.stat()
        return f"{st.st_size}|{int(st.st_mtime)}"


def load_catalog(cache: Path) -> dict:
    """Nama item persona dari cache katalog marketplace (opsional)."""
    p = cache / "persona" / "personaCatalogItemCache.json"
    data = load_json(p.read_bytes(), {}) if p.is_file() else {}
    names = {}
    for _, item in (data.get("pieceids") or {}).items():
        if isinstance(item, dict) and item.get("pieceid") and item.get("piecename"):
            names[item["pieceid"]] = item["piecename"]
    return names


def inventory(cache: Path) -> list[Item]:
    items: list[Item] = []
    Item.catalog = load_catalog(cache)
    for kind in KINDS:
        base = cache / kind
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir(), key=lambda p: p.name):
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                if not (entry / "manifest.json").is_file():
                    continue  # folder tapi bukan pack
            elif entry.suffix.lower() == ".json":
                continue      # .lru.json / personaCatalogItemCache.json
            items.append(Item(kind, entry))
    return items


# ---------------------------------------------------------------- perbaikan skins.json


def rebuild_skins_json(item: Item, zf: zipfile.ZipFile | None) -> dict | None:
    """Skin pack lama kadang menyimpan skins.json terenkripsi.
    Kita rekonstruksi dari daftar PNG + texts/*.lang."""
    if zf is None:
        try:
            zf = zipfile.ZipFile(item.path)
        except Exception:
            return None
    names = zf.namelist()
    textures = [n for n in names if n.lower().endswith(".png") and "/" not in n
                and not n.lower().startswith("pack_icon")]
    if not textures:
        return None

    skin_map, serialize, localization = {}, None, None
    for _, lines in lang_lines_zip(zf):
        for line in lines:
            line = line.split("##")[0]
            if "=" not in line:
                continue
            k, v = (x.strip() for x in line.split("=", 1))
            if not v:
                continue
            if k.startswith("skinpack."):
                serialize = serialize or k.split(".", 1)[1]
                localization = localization or v
            elif k.startswith("skin.") and "." in k[5:]:
                _, stem = k[5:].split(".", 1)
                skin_map[stem] = v
        if skin_map:
            break

    serialize = serialize or re.sub(r"[^A-Za-z0-9]", "", item.path.name.rstrip("=")) or "skinpack"
    localization = localization or serialize

    skins = []
    for t in sorted(textures):
        stem = Path(t).stem
        low = stem.lower()
        slim = "slim" in low or low.endswith("_alex") or "alex" in low.split("_")
        skins.append({
            "localization_name": skin_map.get(stem, stem),
            "geometry": "geometry.humanoid.customSlim" if slim else "geometry.humanoid.custom",
            "texture": t,
            "type": "free",
        })
    return {"skins": skins, "serialize_name": serialize, "localization_name": localization}


# ---------------------------------------------------------------- pembungkus


def write_zip(folder: Path, dest: Path, fix_skins: bool, report: dict) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for root, dirs, files in os.walk(folder):
            dirs.sort()
            for fn in sorted(files):
                if fn in CACHE_FILES:
                    continue
                full = Path(root) / fn
                rel = full.relative_to(folder).as_posix()
                if fix_skins and rel == "skins.json":
                    data = load_json(full.read_bytes())
                    if data is None:
                        item = Item("skin_packs", folder)
                        rebuilt = rebuild_skins_json(item, None)
                        if rebuilt:
                            z.writestr(rel, json.dumps(rebuilt, indent=2))
                            report.setdefault("fixed_skins", []).append(str(folder.name))
                            continue
                z.write(full, rel)


def wrap_file(path: Path, dest: Path, fix_skins: bool, report: dict) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not fix_skins:
        shutil.copyfile(path, dest)
        return
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as dst:
        fixed = False
        for name in src.namelist():
            data = src.read(name)
            if name == "skins.json":
                if load_json(data) is None:
                    rebuilt = rebuild_skins_json(Item("skin_packs", path), src)
                    if rebuilt:
                        data = json.dumps(rebuilt, indent=2).encode()
                        fixed = True
            if name in CACHE_FILES:
                continue
            dst.writestr(name, data)
        if fixed:
            report.setdefault("fixed_skins", []).append(path.name)


# ---------------------------------------------------------------- inti proses


def build_outputs(items: list[Item], outdir: Path, fix_skins: bool, report: dict) -> dict[str, list[Path]]:
    """Bungkus sekumpulan item. BP yang punya pasangan RP digabung jadi .mcaddon."""
    rp_by_uuid = {it.uuid: it for it in items if it.kind == "resource_packs" and it.uuid}
    made: dict[str, list[Path]] = {}
    paired_rp: set[str] = set()
    used_names: set[str] = set()

    def unique(path: Path, tag: str = "") -> Path:
        if path.name.lower() not in used_names:
            used_names.add(path.name.lower())
            return path
        stem, suffix = path.stem, path.suffix
        i = 2
        while True:
            cand = path.with_name(f"{stem} ({i}){suffix}")
            if cand.name.lower() not in used_names:
                used_names.add(cand.name.lower())
                return cand
            i += 1

    # pass 1: tentukan pasangan BP<->RP
    for it in items:
        if it.kind != "behavior_packs" or it.error:
            continue
        partner = next((rp_by_uuid[u] for u in it.dependencies if u in rp_by_uuid), None)
        if not partner:
            continue
        paired_rp.add(partner.key)
        name = safe_name(it.display_name(), it.path.name.rstrip("="))
        final = unique(outdir / "addons" / f"{name}.mcaddon")

        with tempfile.TemporaryDirectory() as td:
            tmp_bp = Path(td) / "bp.mcpack"
            tmp_rp = Path(td) / "rp.mcpack"
            for item, tmp in ((it, tmp_bp), (partner, tmp_rp)):
                if item.is_dir:
                    write_zip(item.path, tmp, fix_skins, report)
                else:
                    wrap_file(item.path, tmp, fix_skins, report)
            final.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(final, "w", zipfile.ZIP_STORED) as z:
                z.write(tmp_bp, f"{name} [BP].mcpack")
                z.write(tmp_rp, f"{name} [RP].mcpack")
        made.setdefault(it.key, []).append(final)
        made.setdefault(partner.key, []).append(final)

    # pass 2: sisanya dibungkus sendiri-sendiri
    subdir = {
        "behavior_packs": "behavior_packs",
        "resource_packs": "resource_packs",
        "skin_packs": "skin_packs",
        "persona": "persona",
    }
    for it in items:
        if it.key in made:
            continue
        if it.error:
            report.setdefault("errors", []).append(f"{it.path.name}: {it.error}")
            continue
        name = safe_name(it.display_name(), it.path.name.rstrip("="))
        final = unique(outdir / subdir.get(it.kind, "misc") / f"{name} [{it.path.name.rstrip('=')}].mcpack")
        if it.is_dir:
            write_zip(it.path, final, fix_skins, report)
        else:
            wrap_file(it.path, final, fix_skins, report)
        made.setdefault(it.key, []).append(final)

    return made


# ---------------------------------------------------------------- state


def state_path(outdir: Path) -> Path:
    return outdir / STATE_NAME


def load_state(outdir: Path) -> dict:
    p = state_path(outdir)
    if p.is_file():
        return load_json(p.read_bytes(), {}) or {}
    return {}


def save_state(outdir: Path, state: dict) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    state_path(outdir).write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")


def append_log(outdir: Path, text: str) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    with open(outdir / LOG_NAME, "a", encoding="utf-8") as f:
        f.write(text.rstrip() + "\n")


# ---------------------------------------------------------------- perintah


def cmd_scan(args, items, state, outdir, do_write: bool):
    new, changed, same = [], [], []
    for it in items:
        fp = fingerprint(it.path, it.is_dir)
        prev = state.get(it.key)
        if prev is None:
            new.append((it, fp))
        elif prev.get("fingerprint") != fp:
            changed.append((it, fp))
        else:
            same.append(it)

    if args.json:
        out(json.dumps({
            "cache": str(args.resolved_cache),
            "out": str(outdir),
            "new": [{"kind": i.kind, "id": i.path.name, "name": i.display_name()} for i, _ in new],
            "changed": [{"kind": i.kind, "id": i.path.name, "name": i.display_name()} for i, _ in changed],
            "unchanged": len(same),
        }, indent=2, ensure_ascii=False))
        if not do_write:
            return 0

    if not args.json:
        out(f"cache : {args.resolved_cache}")
        out(f"output: {outdir.resolve()}")
        out(f"paket : {len(items)} total | {len(new)} baru | {len(changed)} berubah | {len(same)} tetap")
        if not new and not changed:
            out("\nTidak ada konten baru. Pakai --force untuk proses ulang semuanya.")

    todo = [(it, fp) for it, fp in new + changed]
    if args.force:
        todo = [(it, fingerprint(it.path, it.is_dir)) for it in items]

    if not do_write or not todo:
        if not args.json and todo:
            out("\n[scan] yang akan diproses:")
            for it, _ in todo:
                out(f"  + {it.kind:16s} {it.path.name:24s} {it.display_name()[:50]}")
        return 0

    report: dict = {}
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not args.json:
        out("\nMemproses...")

    todo_items = [it for it, _ in todo]
    made_map = build_outputs(todo_items, outdir, not args.no_fix_skins, report)

    for it, fp in todo:
        paths = made_map.get(it.key, [])
        state[it.key] = {
            "fingerprint": fp,
            "kind": it.kind,
            "id": it.path.name,
            "name": it.display_name(),
            "uuid": it.uuid,
            "outputs": [str(p.relative_to(outdir)) for p in paths],
            "processed_at": stamp,
        }
        if not args.json:
            for p in paths:
                out(f"  + {p.relative_to(outdir)}")

    save_state(outdir, state)

    if not args.json:
        fixed = sorted(set(report.get("fixed_skins", [])))
        if fixed:
            out(f"\nskins.json direkonstruksi: {len(fixed)} pack ({', '.join(fixed[:4])}{'...' if len(fixed) > 4 else ''})")
        for err in report.get("errors", []):
            out(f"  ! {err}")
        out(f"\nSelesai. {len(todo)} paket diproses -> {outdir.resolve()}")
    append_log(outdir, f"[{stamp}] processed={len(todo)} new={len(new)} changed={len(changed)} "
                        f"fixed_skins={len(set(report.get('fixed_skins', [])))} errors={len(report.get('errors', []))}")
    return 0


def cmd_list(args, outdir: Path):
    if not outdir.is_dir():
        out(f"{outdir} belum ada. Jalankan: python bajak.py sync")
        return 1
    groups: dict[str, list[Path]] = {}
    for sub in ("addons", "resource_packs", "behavior_packs", "skin_packs", "persona"):
        d = outdir / sub
        if d.is_dir():
            files = sorted(p for p in d.iterdir() if p.suffix in (".mcpack", ".mcaddon"))
            if files:
                groups[sub] = files
    total = 0
    for sub, files in groups.items():
        size = sum(p.stat().st_size for p in files) / 1e6
        out(f"\n{sub} ({len(files)} file, {size:.1f} MB)")
        for p in files:
            out(f"  {p.name}")
        total += len(files)
    out(f"\ntotal: {total} file siap import")
    return 0


def cmd_doctor(args, cache: Path | None):
    out("Kandidat lokasi:")
    for c in candidate_roots():
        out(f"  {'[ada]' if c.is_dir() else '[   ]'} {c}")
    out("")
    if cache:
        out(f"premium_cache terdeteksi: {cache}")
        for kind in KINDS:
            d = cache / kind
            n = len([p for p in d.iterdir() if not p.name.startswith('.')]) if d.is_dir() else 0
            out(f"  {kind:16s} {n} item")
    else:
        out("premium_cache TIDAK terdeteksi. Pakai --src PATH.")
        return 1
    return 0


def cmd_reset(args, outdir: Path):
    p = state_path(outdir)
    if p.is_file():
        p.unlink()
        out(f"state dihapus: {p}")
    else:
        out("state memang belum ada.")
    return 0


def cmd_watch(args, cache: Path, outdir: Path):
    """Pantau premium_cache dan proses otomatis begitu ada download baru."""
    interval = max(5, args.interval)
    out(f"Memantau: {cache}")
    out(f"Output  : {outdir.resolve()}")
    out(f"Interval: {interval}s  (Ctrl+C untuk berhenti)")

    def snapshot() -> dict:
        snap = {}
        for kind in KINDS:
            base = cache / kind
            if not base.is_dir():
                continue
            for entry in base.iterdir():
                if entry.name.startswith("."):
                    continue
                try:
                    st = entry.stat()
                except OSError:
                    continue
                snap[f"{kind}:{entry.name}"] = (st.st_size, int(st.st_mtime))
        return snap

    prev = snapshot()
    out(f"Awal: {len(prev)} item terdeteksi.\n")
    try:
        while True:
            time.sleep(interval)
            cur = snapshot()
            added = [k for k in cur if k not in prev]
            touched = [k for k in cur if k in prev and cur[k] != prev[k]]
            removed = [k for k in prev if k not in cur]
            if not (added or touched or removed):
                continue
            stamp = datetime.now().strftime("%H:%M:%S")
            for k in added:
                out(f"[{stamp}] + {k}")
            for k in touched:
                out(f"[{stamp}] ~ {k}")
            for k in removed:
                out(f"[{stamp}] - {k}")
            state = load_state(outdir)
            cmd_scan(args, inventory(cache), state, outdir, do_write=True)
            prev = cur
    except KeyboardInterrupt:
        out("\nBerhenti.")
    return 0


# ---------------------------------------------------------------- main


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="bajak",
        description="Bajak konten Minecraft Marketplace yang sudah di-download ke .mcpack/.mcaddon.",
    )
    ap.add_argument("command", nargs="?", default="sync",
                    choices=["sync", "scan", "list", "doctor", "reset", "watch"])
    ap.add_argument("--src", help="lokasi premium_cache (atau folder induknya)")
    ap.add_argument("--out", default="bajak_out", help="folder hasil (default: bajak_out)")
    ap.add_argument("--force", action="store_true", help="proses ulang semua paket")
    ap.add_argument("--no-fix-skins", action="store_true", help="jangan perbaiki skins.json terenkripsi")
    ap.add_argument("--open", action="store_true", help="buka folder hasil")
    ap.add_argument("--json", action="store_true", help="keluaran JSON")
    ap.add_argument("--interval", type=int, default=30, help="interval watch dalam detik (default 30)")
    args = ap.parse_args(argv)

    outdir = Path(args.out).expanduser().resolve()
    args.resolved_cache = None

    if args.command == "list":
        return cmd_list(args, outdir)
    if args.command == "reset":
        return cmd_reset(args, outdir)

    cache = find_cache(args.src)
    args.resolved_cache = cache

    if args.command == "doctor":
        return cmd_doctor(args, cache)

    if not cache:
        out("premium_cache tidak ditemukan. Jalankan: python bajak.py doctor")
        return 1

    items = inventory(cache)
    state = load_state(outdir)

    if args.command == "watch":
        return cmd_watch(args, cache, outdir)

    if args.command == "scan":
        return cmd_scan(args, items, state, outdir, do_write=False)

    rc = cmd_scan(args, items, state, outdir, do_write=True)
    if args.open and outdir.is_dir():
        try:
            os.startfile(outdir)  # type: ignore[attr-defined]
        except Exception:
            pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
