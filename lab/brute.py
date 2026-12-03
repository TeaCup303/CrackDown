import base64, hashlib, itertools
from Crypto.Cipher import AES

CONST = b'X(nG*ejm&E8)m+8c;-SkLTjF)*QdN6_Y'
titles = {'2214431163.ent': '2214431163', '759984744.ent': '759984744'}
acct = 'F59FF4E73587EC7B'

mats = {'acct': acct.encode(), 'acctl': acct.lower().encode(),
        'const': CONST, 'v2': b'Version2', 'v': b'Version'}
for t in titles.values():
    mats['title' + t] = t.encode()

keys = {}
def add(n, k):
    for tag, kk in (('_h', k[:16]), ('_t', k[-16:]), ('_32', k[:32])):
        if len(kk) in (16, 32):
            keys[n + tag] = kk

for l, m in list(mats.items()):
    add('m:' + l, m)
    for h in ['md5', 'sha1', 'sha256', 'sha512', 'sha3_256', 'blake2b']:
        add('h' + h + ':' + l, hashlib.new(h, m).digest())

for l1, l2 in itertools.permutations(list(mats), 2):
    m = mats[l1] + mats[l2]
    for h in ['md5', 'sha256', 'sha512']:
        add('cat' + h + ':' + l1 + '+' + l2, hashlib.new(h, m).digest())
    # pkcs7-ish? also repeated xor
    r1, r2 = mats[l1], mats[l2]
    n = max(len(r1), len(r2)) * 4
    x = bytes(a ^ b for a, b in zip((r1 * 8)[:n], (r2 * 8)[:n]))
    add('xor:' + l1 + '^' + l2, x)

print('candidates', len(keys))
sigs = [b'{', b'[', b'\x1f\x8b', b'Version', b'PK']

for f, title in titles.items():
    b = base64.b64decode(open(f, 'rb').read()[8:])
    found = []
    for kn, k in keys.items():
        ivs = {'k': k[:16], 'z': bytes(16), 'c': CONST[:16]}
        for ivn, iv in ivs.items():
            try:
                ciphers = {
                    'cfb128': lambda: AES.new(k, AES.MODE_CFB, iv, segment_size=128),
                    'cfb8': lambda: AES.new(k, AES.MODE_CFB, iv, segment_size=8),
                    'ofb': lambda: AES.new(k, AES.MODE_OFB, iv),
                    'cbc': lambda: AES.new(k, AES.MODE_CBC, iv),
                }
            except Exception:
                continue
            for mn, mk in ciphers.items():
                try:
                    d = mk().decrypt(b)
                except Exception:
                    continue
                head = d[:64]
                printable = sum(1 for c in head if 32 <= c < 127) / len(head)
                if any(d.startswith(s) for s in sigs) or printable > 0.9:
                    found.append((kn, ivn, mn, d[:80]))
    print(f, 'hits', len(found))
    for x in found[:10]:
        print('   ', x)
