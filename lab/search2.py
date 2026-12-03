import urllib.request, urllib.parse, re, time, json

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'}
CONST = "X(nG*ejm&E8)m+8c;-SkLTjF)*QdN6_Y"

def get(url, tries=3):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode('utf-8', 'ignore')
        except Exception as e:
            print('   retry', url[:70], e)
            time.sleep(2)
    return ''

# 1) grep.app
for q in [CONST, 'minecraft entitlement decrypt Version2']:
    h = get('https://grep.app/api/search?q=' + urllib.parse.quote(q))
    print('### grep.app', q[:40], len(h))
    if h:
        try:
            d = json.loads(h)
            for hit in d.get('hits', {}).get('hits', [])[:8]:
                print('   ', hit.get('repo', {}).get('raw'), hit.get('path', {}).get('raw'))
                for sn in hit.get('content', {}).get('snippet', [])[:3]:
                    print('      ', re.sub('<[^>]+>', '', sn.get('line', ''))[:150])
        except Exception as e:
            print('   parse err', e, h[:300])

# 2) bing
for q in ['"%s"' % CONST, 'minecraft ".ent" "Version2" decrypt entitlement cipher']:
    h = get('https://www.bing.com/search?q=' + urllib.parse.quote(q))
    print('### bing', q[:45], len(h))
    for m in re.finditer(r'<h2><a href="(http[^"]+)"[^>]*>(.*?)</a>', h, re.S):
        print('   ', re.sub('<[^>]+>', '', m.group(2))[:80], '->', m.group(1)[:130])
