import base64, collections, math

for f in ['2214431163.ent', '759984744.ent']:
    raw = open(f, 'rb').read()
    b = base64.b64decode(raw[8:])
    print('===', f, len(b))
    # entropy
    c = collections.Counter(b)
    ent = -sum(v/len(b)*math.log2(v/len(b)) for v in c.values())
    print('  entropy %.3f bits/byte, unique %d' % (ent, len(c)))
    # periodicity for repeating-key XOR
    best = []
    for p in range(1, 65):
        same = sum(1 for i in range(len(b)-p) if b[i] == b[i+p])
        best.append((same/(len(b)-p), p))
    best.sort(reverse=True)
    print('  top periods (match-rate, period):', [(round(r, 4), p) for r, p in best[:6]])
    # first 64 bytes hex
    print('  head:', b[:48].hex())
