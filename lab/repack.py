import json, os, re, shutil, zipfile

SRC = 'premium_cache'
OUT = 'dist'
SKIP = {'contents.json', 'signatures.json'}

os.makedirs(OUT, exist_ok=True)

def safe(name):
    return re.sub(r'[<>:"/\\|?*]', '-', name).strip().rstrip('.')

def lang_lookup(lines, key):
    for line in lines:
        line = line.split('##')[0]
        if '=' in line:
            k, v = line.split('=', 1)
            if k.strip() == key and v.strip():
                return v.strip()
    return None

def lang_first(lines, prefix):
    for line in lines:
        line = line.split('##')[0]
        if '=' in line:
            k, v = line.split('=', 1)
            if k.strip().startswith(prefix) and v.strip():
                return v.strip()
    return None

def lang_value_dir(folder, key):
    for loc in ('en_US', 'en_GB', 'id_ID'):
        p = os.path.join(folder, 'texts', loc + '.lang')
        if os.path.isfile(p):
            v = lang_lookup(open(p, encoding='utf-8-sig', errors='ignore').read().splitlines(), key)
            if v:
                return v
    return None

def lang_value_zip(z, key):
    for loc in ('texts/en_US.lang', 'texts/en_GB.lang'):
        try:
            lines = z.read(loc).decode('utf-8-sig', 'ignore').splitlines()
        except KeyError:
            continue
        v = lang_lookup(lines, key)
        if v:
            return v
    return None

def lang_any_zip(z):
    for loc in ('texts/en_US.lang', 'texts/en_GB.lang'):
        try:
            lines = z.read(loc).decode('utf-8-sig', 'ignore').splitlines()
        except KeyError:
            continue
        for pref in ('skinpack.', 'pack.name='):
            v = lang_first(lines, pref)
            if v:
                return v
    return None

def pack_name(folder):
    m = json.load(open(os.path.join(folder, 'manifest.json'), encoding='utf-8-sig'))
    n = m['header'].get('name', '') or 'pack.name'
    if not n.startswith('pack.'):
        return n
    return lang_value_dir(folder, n) or lang_value_dir(folder, 'pack.name') or os.path.basename(folder)

def zip_dir(folder, zpath):
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(folder):
            for fn in files:
                if fn in SKIP:
                    continue
                full = os.path.join(root, fn)
                z.write(full, os.path.relpath(full, folder).replace('\\', '/'))
    return zpath

made = []

bps = [os.path.join(SRC, 'behavior_packs', d) for d in os.listdir(os.path.join(SRC, 'behavior_packs'))
       if os.path.isdir(os.path.join(SRC, 'behavior_packs', d))]
rps = [os.path.join(SRC, 'resource_packs', d) for d in os.listdir(os.path.join(SRC, 'resource_packs'))
       if os.path.isdir(os.path.join(SRC, 'resource_packs', d))]

rp_by_uuid = {}
for rp in rps:
    m = json.load(open(os.path.join(rp, 'manifest.json'), encoding='utf-8-sig'))
    rp_by_uuid[m['header']['uuid']] = rp

used_rp = set()
for bp in bps:
    bm = json.load(open(os.path.join(bp, 'manifest.json'), encoding='utf-8-sig'))
    name = safe(pack_name(bp))
    partner = None
    for dep in bm.get('dependencies', []):
        if dep.get('uuid') in rp_by_uuid:
            partner = rp_by_uuid[dep['uuid']]
    if partner:
        used_rp.add(partner)
        tmp_bp = zip_dir(bp, os.path.join(OUT, '_bp.mcpack'))
        tmp_rp = zip_dir(partner, os.path.join(OUT, '_rp.mcpack'))
        out = os.path.join(OUT, name + '.mcaddon')
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:
            z.write(tmp_bp, name + ' [BP].mcpack')
            z.write(tmp_rp, name + ' [RP].mcpack')
        os.remove(tmp_bp); os.remove(tmp_rp)
        made.append(out)
    else:
        made.append(zip_dir(bp, os.path.join(OUT, name + '.mcpack')))

for rp in rps:
    if rp not in used_rp:
        made.append(zip_dir(rp, os.path.join(OUT, safe(pack_name(rp)) + '.mcpack')))

for sub in ('persona', 'skin_packs'):
    base = os.path.join(SRC, sub)
    for d in os.listdir(base):
        folder = os.path.join(base, d)
        if os.path.isdir(folder):
            made.append(zip_dir(folder, os.path.join(OUT, safe(pack_name(folder)) + '.mcpack')))

for fn in os.listdir(os.path.join(SRC, 'skin_packs')):
    path = os.path.join(SRC, 'skin_packs', fn)
    if not os.path.isfile(path) or fn.startswith('.'):
        continue
    try:
        with zipfile.ZipFile(path) as z:
            raw = json.loads(z.read('manifest.json').decode('utf-8-sig'))['header']['name']
            if raw.startswith('pack.') or raw.startswith('skinpack.'):
                name = lang_value_zip(z, raw) or lang_any_zip(z) or raw
            else:
                name = raw
    except Exception as e:
        print('skip', fn, e)
        continue
    dst = os.path.join(OUT, safe(name) + ' [' + fn.strip('=') + '].mcpack')
    shutil.copyfile(path, dst)
    made.append(dst)

for p in sorted(made):
    print(p)
print('total:', len(made))
