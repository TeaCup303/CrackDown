import base64, hashlib, json, itertools
from Crypto.Cipher import AES

CONST = b'X(nG*ejm&E8)m+8c;-SkLTjF)*QdN6_Y'

def hexpad(n):
    return format(int(n), '016X')

raw_accts = [
    'F59FF4E73587EC7B', '9474FF9D537C2DF',
    '2214431163', '759984744',
    '0000000083F70F9B', '000000002D4A2D68',  # decimal -> hex
]
accts = set()
for a in raw_accts:
    accts.update({a, a.lower(), a.upper()})
# also 15-digit variant (trailing/leading trim) like last_minecraft_id
for a in list(accts):
    if len(a) == 16:
        accts.update({a[:-1], a[1:]})

def key_variants(a):
    s = a.encode()
    pad = (s * 4)[:32]
    x = bytes(p ^ q for p, q in zip(pad, CONST))
    yield 'skema[:16],iv=key', x[:16], x[:16]
    yield 'skema[16:],iv=key', x[16:32], x[16:32]
    yield 'skema[:16],iv=0', x[:16], bytes(16)
    yield 'skema[:16],iv=const', x[:16], CONST[:16]
    yield 'skema[16:],iv=0', x[16:32], bytes(16)
    for h in ('md5', 'sha1', 'sha256'):
        d = hashlib.new(h, s).digest()
        yield h + ',iv=key', d[:16], d[:16]
        yield h + ',iv=0', d[:16], bytes(16)
        d2 = hashlib.new(h, s + CONST).digest()
        yield h + '(acct+const)', d2[:16], d2[:16]
        d3 = hashlib.new(h, CONST + s).digest()
        yield h3 if False else h + '(const+acct)', d3[:16], d3[:16]
    yield 'const256,iv=const', CONST, CONST[:16]
    yield 'const256,iv=0', CONST, bytes(16)

files = ['2214431163.ent', '759984744.ent']
for f in files:
    b = base64.b64decode(open(f, 'rb').read()[8:])
    hit = 0
    for a in sorted(accts):
        for name, k, iv in key_variants(a):
            for seg in (128, 8):
                for mode in ('cfb', 'ofb', 'cbc', 'ctr'):
                    try:
                        if mode == 'cfb':
                            d = AES.new(k, AES.MODE_CFB, iv, segment_size=seg).decrypt(b)
                        elif mode == 'ofb':
                            d = AES.new(k, AES.MODE_OFB, iv).decrypt(b)
                        elif mode == 'cbc':
                            d = AES.new(k, AES.MODE_CBC, iv).decrypt(b)
                        else:
                            d = AES.new(k, AES.MODE_CTR, nonce=b'',
                                         initial_value=int.from_bytes(iv, 'big')).decrypt(b)
                    except Exception:
                        continue
                    t = d.strip()
                    ok = False
                    if t[:1] in (b'{', b'['):
                        try:
                            json.loads(t.decode('utf-8', 'strict'))
                            ok = True
                        except Exception:
                            ok = False
                    if ok:
                        print('HIT', f, a, name, mode, seg, t[:120])
                        hit += 1
    print(f, '-> json-valid hits:', hit)
