import base64, hashlib, json, sys
from Crypto.Cipher import AES

CONST = b'X(nG*ejm&E8)m+8c;-SkLTjF)*QdN6_Y'
FILES = ['2214431163.ent', '759984744.ent']

bases = {}
def addb(n, s):
    if isinstance(s, str):
        s = s.encode()
    if s:
        bases[n] = s

for a in ['F59FF4E73587EC7B', '9474FF9D537C2DF', '2214431163', '759984744',
          '0000000083F70F9B', '000000002D4A2D68']:
    for tag, v in [('', a), ('l', a.lower())]:
        addb(a + tag, v); addb(a + tag + 'N', v + '\0'); addb(a + tag + 'N2', '\0' + v)
    addb(a + '_u16le', a.encode('utf-16-le')); addb(a + '_rev', a[::-1])
addb('const', CONST); addb('v2', b'Version2')

keys = set()
for n, b in bases.items():
    keys.add(bytes(p ^ q for p, q in zip(b * 32, CONST * 32))[:16])
    keys.add(bytes(p ^ q for p, q in zip(b * 32, CONST * 32))[16:32])
    for h in ('md5', 'sha1', 'sha256', 'sha512'):
        d = hashlib.new(h, b).digest()
        keys.add(d[:16])
        keys.add(hashlib.new(h, CONST + b).digest()[:16])
        keys.add(hashlib.new(h, b + CONST).digest()[:16])
keys = [k for k in keys if len(k) == 16]
print('keys', len(keys), file=sys.stderr)

def verdict(d):
    t = d.strip()
    if t[:1] in (b'{', b'['):
        try:
            json.loads(t.decode('utf-8'))
            return 'JSON:' + t[:60].decode()
        except Exception:
            pass
    if d[:2] == b'\x1f\x8b':
        return 'GZIP'
    if t[:7] == b'Version':
        return 'VERSION'
    return None

hits = 0
for f in FILES:
    ct = base64.b64decode(open(f, 'rb').read()[8:])
    for k in keys:
        for label, body, iv in (
            ('iv=CT[0:16]', ct[16:], ct[:16]),
            ('iv=CT[-16:]', ct[:-16], ct[-16:]),
        ):
            for seg in (128, 8):
                d = AES.new(k, AES.MODE_CFB, iv, segment_size=seg).decrypt(body)
                v = verdict(d)
                if v:
                    hits += 1
                    print('HIT', f, k.hex(), label, seg, v)
print('TOTAL', hits)
