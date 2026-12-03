import base64, os, re, zipfile

def head(p, n=320):
    b = open(p, 'rb').read(n)
    print('---', p, os.path.getsize(p))
    print('   hex :', b[:64].hex())
    txt = ''.join(chr(c) if 32 <= c < 127 else '.' for c in b)
    print('   txt :', txt)

# contents.json from packs
for p in ['premium_cache/behavior_packs/tb5N0EsAlLk=/contents.json',
          'premium_cache/resource_packs/NCrznxNLkzw=/contents.json',
          'premium_cache/behavior_packs/tPvtr65cZdA=/contents.json',
          'premium_cache/behavior_packs/tb5N0EsAlLk=/signatures.json',
          'premium_cache/persona/dpt4Zgxt0xc=/contents.json']:
    head(p)

# garbled skins.json inside skin packs
for f in ['1adxb4iOmfc=', 'AtfTevOUQXE=', 'K6KxThjO4YI=', 'QJaXD58FNxY=', 'pjJazBfBn1I=', 'urc5srewPW4=']:
    z = zipfile.ZipFile('premium_cache/skin_packs/' + f)
    d = z.read('skins.json')
    print('===', f, 'skins.json', len(d), 'b64?', bool(re.fullmatch(rb'[A-Za-z0-9+/=\s]+', d[:200])))
    print('   hex:', d[:48].hex())
    print('   txt:', ''.join(chr(c) if 32 <= c < 127 else '.' for c in d[:160]))

# a working (plaintext) skins.json for comparison
z = zipfile.ZipFile('premium_cache/skin_packs/0YgS8DDjuBI=')
print('=== plaintext skins.json sample:')
print(z.read('skins.json').decode('utf-8-sig')[:400])
