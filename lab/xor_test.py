import itertools, zipfile, os

files = [f for f in os.listdir('premium_cache/skin_packs')
         if not f.startswith('.') and os.path.isfile('premium_cache/skin_packs/' + f)]

data = {}
for f in files:
    try:
        z = zipfile.ZipFile('premium_cache/skin_packs/' + f)
        data[f] = z.read('skins.json')
    except Exception as e:
        print('skip', f, e)

print('sizes:', {k: len(v) for k, v in sorted(data.items())})

# If key+IV are identical across packs, plaintext XOR = ciphertext XOR
def show(a, b):
    x = bytes(p ^ q for p, q in zip(data[a], data[b]))[:40]
    return x.hex()

print('\nXOR of first 40 bytes between pairs (zeros => same keystream):')
for a, b in itertools.combinations(sorted(data), 2):
    h = show(a, b)
    zeros = h.count('00') // 1
    print('%-22s %-22s %s  (00x%d)' % (a.strip('='), b.strip('='), h, sum(1 for i in range(0, len(h), 2) if h[i:i+2] == '00')))

print('\nfirst 24 bytes each:')
for f in sorted(data):
    print('  %-22s %s' % (f.strip('='), data[f][:24].hex()))
