import base64, hashlib, itertools, json, sys
from Crypto.Cipher import AES

CONST = b'X(nG*ejm&E8)m+8c;-SkLTjF)*QdN6_Y'
CT = {f: base64.b64decode(open(f, 'rb').read()[8:])[:64] for f in ['2214431163.ent', '759984744.ent']}
FULL = {f: base64.b64decode(open(f, 'rb').read()[8:]) for f in CT}

bases = {}
def addb(name, s):
    if isinstance(s, str):
        s = s.encode()
    if s:
        bases[name] = s

accts = ['F59FF4E73587EC7B', '9474FF9D537C2DF', '2214431163', '759984744']
for a in accts:
    for tag, v in [('', a), ('l', a.lower())]:
        addb(a + tag, v)
        addb(a + tag + 'N', v + '\0')
        addb(a + tag + 'N2', '\0' + v)
    addb(a + '_u16le', a.encode('utf-16-le'))
    addb(a + '_u16be', a.encode('utf-16-be'))
    try:
        addb(a + '_hex', bytes.fromhex(a if len(a) % 2 == 0 else '0' + a))
    except Exception:
        pass
addb('const', CONST)
addb('v2', b'Version2')

keys = {}
def addk(n, k):
    if len(k) >= 16:
        keys[n + '[:16]'] = k[:16]
        if len(k) >= 32:
            keys[n + '[16:32]'] = k[16:32]

# key = xor(stream(base), CONST)
for n, b in bases.items():
    stream = (b * ((64 // max(len(b), 1)) + 2))
    x = bytes(p ^ q for p, q in zip(stream, (CONST * 8)))
    addk('xor:' + n, x)
    for h in ('md5', 'sha1', 'sha256', 'sha512'):
        addk(h + ':' + n, hashlib.new(h, b).digest())
        addk(h + 'c+:' + n, hashlib.new(h, CONST + b).digest())
        addk(h + 'c-:' + n, hashlib.new(h, b + CONST).digest())

print('keys', len(keys), file=sys.stderr)

def check(d):
    if d[:2] == b'\x1f\x8b':
        return 'GZIP'
    if d[:1] in (b'{', b'['):
        return 'JSON'
    if d[:5] == b'Version':
        return 'VERSION'
    return None

hits = []
for f, ct in CT.items():
    for kn, k in keys.items():
        ivs = {'key': k, 'zero': bytes(16), 'const': CONST[:16], 'constB': CONST[16:32]}
        for ivn, iv in ivs.items():
            for seg in (128, 8):
                try:
                    d = AES.new(k, AES.MODE_CFB, iv, segment_size=seg).decrypt(ct)
                except Exception:
                    continue
                r = check(d)
                if r:
                    hits.append((f, kn, ivn, seg, r, d[:48].hex()))
print('hits', len(hits))
for h in hits[:20]:
    print(h)
