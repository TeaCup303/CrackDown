import base64, hashlib, itertools, sys
from Crypto.Cipher import AES

CONST = b'X(nG*ejm&E8)m+8c;-SkLTjF)*QdN6_Y'
FILES = ['2214431163.ent', '759984744.ent']
FIRST = {}
for f in FILES:
    b = base64.b64decode(open(f, 'rb').read()[8:])
    FIRST[f] = b[:16]
    print(f, 'C0 =', b[:16].hex(), 'tail-len', len(b), file=sys.stderr)

bases = {}
def addb(n, s):
    if isinstance(s, str):
        s = s.encode()
    if s:
        bases[n] = s

accts = ['F59FF4E73587EC7B', '9474FF9D537C2DF', '2214431163', '759984744',
         '0000000083F70F9B', '000000002D4A2D68']
for a in accts:
    for tag, v in [('', a), ('l', a.lower())]:
        addb(a + tag, v)
        addb(a + tag + 'N', v + '\0')
    addb(a + '_u16le', a.encode('utf-16-le'))
    addb(a + '_rev', a[::-1])
addb('const', CONST)
addb('v2', b'Version2')
addb('empty', b'\0')

# key/iv candidates (16 & 32 byte)
cands = set()
def addk(k):
    if len(k) >= 16:
        cands.add(k[:16])
        if len(k) >= 32:
            cands.add(k[:32])

for n, b in bases.items():
    stream = b * 16
    addk(bytes(p ^ q for p, q in zip(stream, CONST * 16)))
    for h in ('md5', 'sha1', 'sha256', 'sha512'):
        addk(hashlib.new(h, b).digest())
        addk(hashlib.new(h, CONST + b).digest())
        addk(hashlib.new(h, b + CONST).digest())
addk(CONST)
addk(bytes(16))
cands = sorted(cands)
ivs = [c for c in cands if len(c) == 16]
print('cands', len(cands), 'ivs', len(ivs), file=sys.stderr)

# E_K(IV) table
table = {}
for k in cands:
    ecb = AES.new(k, AES.MODE_ECB)
    for iv in ivs:
        table[(k, iv)] = ecb.encrypt(iv)
print('table built', len(table), file=sys.stderr)

def plausible(p):
    if p[:2] == b'\x1f\x8b':
        return 'GZIP'
    if p[:1] in (b'{', b'[', b'"'):
        return 'JSONish'
    if p[:4] == b'Vers':
        return 'VERSION'
    if all(32 <= c < 127 for c in p[:8]):
        return 'ASCII'
    return None

for f, c0 in FIRST.items():
    hits = 0
    for (k, iv), stream in table.items():
        p = bytes(a ^ b for a, b in zip(c0, stream))
        r = plausible(p)
        if r:
            hits += 1
            if hits <= 8:
                print('  cand', f, k.hex(), iv.hex(), r, p)
    print(f, 'hits', hits)
