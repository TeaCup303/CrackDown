# bajak — Minecraft Bedrock Marketplace content harvester

Memindai `premium_cache` milik Minecraft (Windows/Bedrock), mendeteksi konten yang
**baru** di-download dari Marketplace, lalu membungkusnya jadi `.mcaddon` / `.mcpack`
yang bisa langsung di-import.

## Pakai

```powershell
.\bajak.cmd              # scan + proses konten baru
.\bajak.cmd scan         # lihat apa yang baru, tanpa menulis file
.\bajak.cmd sync         # proses + tulis (sama dengan default)
.\bajak.cmd list         # isi folder hasil
.\bajak.cmd doctor       # cek path premium_cache yang terdeteksi
.\bajak.cmd watch        # pantau terus, proses otomatis saat ada download baru
.\bajak.cmd reset        # lupakan state, proses ulang semua
```

Opsi: `--src PATH` `--out PATH` `--force` `--no-fix-skins` `--open` `--json` `--interval N`

Kalau `.\bajak.cmd` tidak dikenali, pakai `python bajak.py` (butuh Python 3.10+,
`pycryptodome` hanya dipakai skrip eksperimen `.ent`, bukan tool ini).

## Alur kerja

1. **Deteksi cache** otomatis:
   `%APPDATA%\Minecraft Bedrock\premium_cache`, Preview, dan paket UWP di `%LOCALAPPDATA%\Packages`.
2. **Fingerprint** tiap paket (nama file + ukuran + mtime) disimpan di `bajak_out\_bajak_state.json`.
   Jadi run berikutnya cuma memproses yang benar-benar baru/berubah.
3. **Bungkus**:
   - BP + RP yang saling terhubung lewat UUID dependency → satu `.mcaddon`
   - sisanya → `.mcpack` per paket, dirapikan per kategori
   - `contents.json` & `signatures.json` dibuang (cache marketplace, tidak perlu)
4. **Rekonstruksi `skins.json`** yang terenkripsi, dibangun ulang dari daftar PNG +
   `texts/*.lang` (nama skin, serialize_name, geometry slim/classic).
5. **Nama file** diambil dari `texts/en_US.lang`, fallback ke `personaCatalogItemCache.json`.

## Output

```
bajak_out/
├─ addons/           *.mcaddon  (BP + RP tergabung)
├─ skin_packs/       *.mcpack
├─ persona/          *.mcpack
├─ resource_packs/   *.mcpack   (RP tanpa pasangan BP)
├─ behavior_packs/   *.mcpack   (BP tanpa pasangan RP)
├─ _bajak_state.json            (riwayat, jangan dihapus kalau mau incremental)
└─ _bajak_log.txt               (log tiap run)
```

Import: buka file `.mcaddon`/`.mcpack` → Minecraft otomatis memasangnya.
Aktifkan di Settings → packs saat membuat/mengedit world.

## Batasan

- File `.ent` di root folder Minecraft (`759984744.ent`, `2214431163.ent`) berisi
  entitlement terenkripsi AES (`Version2` + base64). Tool ini **tidak** menyentuhnya —
  isi pack sudah diambil langsung dari `premium_cache` yang sudah terdekripsi.
- Beberapa `skins.json` memang terenkripsi di sumber; versi rekonstruksi mungkin
  tidak identik dengan aslinya (terutama urutan skin dan flag `type`).
- Kalau pack di-download ulang dengan isi identik, ia dianggap tidak berubah.
