import base64, gzip, hashlib, json, sys
from Crypto.Cipher import AES

CONST = b'X(nG*ejm&E8)m+8c;-SkLTjF)*QdN6_Y'
FILES = ['2214431163.ent', '759984744.ent']
FULL = {f: base64.b64decode(open(f, 'rb').read()[8:]) for f in FILES}

bases = {}
def addb(name, s):
    if isinstance(s, str):
        s = s.encode()
    if s:
        bases[name] = s

accts = ['F59FF4E73587EC7B', '9474FF9D537C2DF', '2214431163', '759984744',
         'F59FF4E73587EC7', '474FF9D537C2DF', '0000000083F70F9B', '000000002D4A2D68']
for a in accts:
    for tag, v in [('', a), ('l', a.lower())]:
        addb(a + tag, v)
        addb(a + tag + 'N', v + '\0')
        addb(a + tag + 'N2', '\0' + v)
    addb(a + '_u16le', a.encode('utf-16-le'))
    try:
        addb(a + '_hex', bytes.fromhex(a if len(a) % 2 == 0 else '0' + a))
    except Exception:
        pass
    addb(a + '_rev', a[::-1])
addb('const', CONST)
addb('v2', b'Version2')
addb('v', b'Version')

keys = {}
def addk(n, k):
    if len(k) >= 16:
        keys[n + '[:16]'] = k[:16]
        if len(k) >= 32:
            keys[n + '[16:32]'] = k[16:32]

for n, b in bases.items():
    stream = b * ((64 // max(len(b), 1)) + 2)
    addk('xor:' + n, bytes(p ^ q for p, q in zip(stream, CONST * 8)))
    for h in ('md5', 'sha1', 'sha256', 'sha512'):
        addk(h + ':' + n, hashlib.new(h, b).digest())
        addk(h + 'c+:' + n, hashlib.new(h, CONST + b).digest())
        addk(h + 'c-:' + n, hashlib.new(h, b + CONST).digest())
print('keys', len(keys), file=sys.stderr)

def verdict(d):
    t = d.strip()
    if t[:5] == b'Version':
        return 'VERSION:' + t[:40].decode('latin1')
    if t[:1] in (b'{', b'['):
        try:
            json.loads(t.decode('utf-8'))
            return 'JSON-OK:' + t[:60].decode('utf-8')
        except Exception:
            pass
    if d[:2] == b'\x1f\x8b':
        try:
            out = gzip.decompress(d)
            return 'GZIP:' + out[:60].decode('utf-8', 'ignore')
        except Exception:
            pass
    return None

found = 0
for f, ct in FULL.items():
    for kn, k in keys.items():
        for ivn, iv in {'key': k, 'zero': bytes(16), 'const': CONST[:16], 'constB': CONST[16:32]}.items():
            for seg in (128, 8):
                try:
                    d = AES.new(k, AES.MODE_CFB, iv, segment_size=seg).decrypt(ct)
                except Exception:
                    continue
                v = verdict(d)
                if v:
                    found += 1
                    print('HIT', f, kn, ivn, seg, v)
    print('...', f, 'done', file=sys.stderr)
print('TOTAL', found)
