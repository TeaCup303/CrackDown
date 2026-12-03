import urllib.request, urllib.parse, re, time

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'}
CONST = "X(nG*ejm&E8)m+8c;-SkLTjF)*QdN6_Y"

def get(url):
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode('utf-8', 'ignore')
    except Exception as e:
        print('ERR', e)
        return ''

for q in ['"%s"' % CONST, 'X(nG*ejm E8 minecraft', 'minecraft bedrock ".ent" entitlement decrypt']:
    h = get('https://www.bing.com/search?q=' + urllib.parse.quote(q) + '&count=20')
    print('###', q, len(h))
    # extract all links inside li.b_algo
    for block in re.findall(r'<li class="b_algo".*?</li>', h, re.S):
        m = re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"', block)
        t = re.search(r'<h2[^>]*>(.*?)</h2>', block, re.S)
        if m:
            title = re.sub('<[^>]+>', '', t.group(1)) if t else ''
            print('   ', title.strip()[:85], '->', m.group(1)[:120])
    snip = re.findall(r'<p[^>]*>(.*?)</p>', h, re.S)
    for s in snip[:6]:
        s = re.sub('<[^>]+>', '', s)
        if CONST[:10] in s or 'ent' in s.lower():
            print('    SNIP:', ' '.join(s.split())[:200])
