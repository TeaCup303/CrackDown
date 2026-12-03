import urllib.request, urllib.parse, re

CONST = "X(nG*ejm&E8)m+8c;-SkLTjF)*QdN6_Y"
queries = ['"%s"' % CONST, 'minecraft entitlement .ent decrypt Version2', 'minecraftwinrt (de)serialize .ent']

for q in queries:
    url = 'https://html.duckduckgo.com/html/?q=' + urllib.parse.quote(q)
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        html = urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'ignore')
        print('###', q, len(html))
        for m in re.finditer(r'<a[^>]+class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.S):
            link, title = m.group(1), re.sub('<[^>]+>', '', m.group(2))
            link = urllib.parse.unquote(link)
            print('  ', title.strip()[:90], '->', link[:160])
    except Exception as e:
        print('###', q, 'ERR', e)
