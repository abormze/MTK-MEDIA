"""Build vod/shahid.json: which akwam Arabic series are Shahid titles (names from shahid.mbc.net sitemaps)."""
import re, json, time, urllib.request, urllib.parse, concurrent.futures as cf

UA = {'User-Agent': 'Mozilla/5.0'}
AKWAM = 'https://panel.greentv.uk/api/v1/vod/akwam/series-ar.json'
MAPS = [f'https://shahid.mbc.net/sitemap-{k}-episodes-{i}.xml' for k in ('series', 'shows') for i in range(6)]
STOP = re.compile(r'(الموسم\s+\S+|الجزء\s+\S+|موسم\s+\d+|جزء\s+\d+|Season\s*\d+|S\d+|مدبلج|مترجم|كامل|جديد|الحلقة\s*\d+|مسلسل|HD|WEB-DL|1080p|720p|\(\d{4}\)|\b20[12]\d\b)', re.I)


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180).read().decode('utf-8', 'ignore')


def clean(s):
    s = re.sub('[\u064B-\u065F\u0670]', '', s)
    s = re.sub('[أإآ]', 'ا', s).replace('ة', 'ه').replace('ى', 'ي')
    return re.sub(r'\s+', ' ', re.sub(r'[^0-9A-Za-z_\u0600-\u06FF]+', ' ', s.lower())).strip()


def norm(t):  # same as _normPlatTitle in tvgreen/ui.html
    return clean(STOP.sub(' ', str(t or '')))


PRE = re.compile(r'^القصه الكامله( دراما)? ')


def sh_key(t):  # loose key for a Shahid title: drops "القصة الكاملة (دراما)" prefix and spaces
    return PRE.sub('', t).replace(' ', '')


def ak_key(t):  # loose key for an akwam name: also drops part/season numbers ("ج3", trailing "2")
    return re.sub(r'\bج\s*\d+\b|\b\d{1,2}$', '', PRE.sub('', t)).replace(' ', '')


def shahid_titles():
    out = set()
    with cf.ThreadPoolExecutor(6) as ex:
        for t in ex.map(get, MAPS):
            for loc in re.findall(r'<loc>https://shahid\.mbc\.net/ar/player/episodes/([^<]+?)/id-\d+</loc>', t):
                m = re.match(r'(.+?)-الموسم-', urllib.parse.unquote(loc))
                if m:
                    out.add(clean(m.group(1).replace('-', ' ')))
    return {t for t in out if len(t) >= 3}


def akwam_meta(i):
    h = get(f'https://akwam.ss/series/{i}')
    m = {'fetched': int(time.time())}
    ld = re.search(r'"@type":"TVSeries".*?"numberOfEpisodes":(\d+)', h, re.S)
    if ld:
        m['eps'] = int(ld.group(1))
    for k, rx in (('rating', r'"ratingValue":"([\d.]+)"'), ('votes', r'"ratingCount":(\d+)'), ('updated', r'"dateModified":"([^"]+)"'),
                  ('wide', r'"image":\["([^"]+)"'), ('desc', r'<meta name="description" content="([^"]*)"')):
        x = re.search(rx, h)
        if x:
            m[k] = x.group(1)
    if 'votes' in m:
        m['votes'] = int(m['votes'])
    if 'updated' in m:
        m['updated'] = int(time.mktime(time.strptime(m['updated'][:19], '%Y-%m-%dT%H:%M:%S')))
    if 'desc' in m:
        m['desc'] = re.sub(r'\s*على اكوام\.?\s*$', '.', re.sub(r'^\s*(مشاهدة و?تحميل[^.]*\.\s*)', '', m['desc']))[:260]
    c = re.search(r'انتاج\s*:\s*([^<\n]+)', h)
    if c:
        m['country'] = c.group(1).strip()
    g = re.findall(r'class="badge badge-pill badge-light ml-2">([^<]+)<', h)
    if g:
        m['genres'] = list(dict.fromkeys(x.strip() for x in g))[:4]
    return m


def main():
    sh = shahid_titles()
    if len(sh) < 1000:
        raise SystemExit(f'too few Shahid titles ({len(sh)}), keeping old map')
    padded = [' ' + t + ' ' for t in sh]
    loose = {k for k in map(sh_key, sh) if len(k) >= 4}
    items = json.loads(get(AKWAM))['items']
    try:
        old_meta = json.load(open('vod/shahid.json')).get('meta', {})
    except Exception:
        old_meta = {}
    by_title, hits = {}, []
    for a in items:
        name = a.get('name') or ''
        n = norm(name)
        cands = [clean(STOP.sub(' ', p)) for p in re.split(r'\s*[:：|]\s*', name)]
        hit = n in sh or any(len(c) >= 4 and c in sh for c in cands)
        if not hit:  # e.g. akwam "القصة الكاملة: جريمة في الزمالك" vs Shahid "القصة الكاملة دراما جريمة في الزمالك"
            hit = any(len(c) >= 10 and c.count(' ') >= 2 and any(' ' + c + ' ' in p for p in padded) for c in cands + [clean(name)])
        if not hit:  # spacing/part variants: "بنات عبدالغني" vs "بنات عبد الغني", "العتاولة 2", "القصة الكاملة لعبة جهنم"
            hit = any(len(ak_key(c)) >= 4 and ak_key(c) in loose for c in cands + [clean(name)])
        if hit and n:
            by_title[n] = 'shahid'
            hits.append(a)
    now = int(time.time())
    meta = {str(a['id']): old_meta[str(a['id'])] for a in hits if str(a['id']) in old_meta}
    stale = sorted((a for a in hits if now - meta.get(str(a['id']), {}).get('fetched', 0) > 86400),
                   key=lambda a: meta.get(str(a['id']), {}).get('fetched', 0))[:300]

    def fetch(a):
        try:
            return str(a['id']), akwam_meta(a['id'])
        except Exception:
            return str(a['id']), None
    with cf.ThreadPoolExecutor(8) as ex:
        for k, m in ex.map(fetch, stale):
            if m:
                meta[k] = m
    for a in hits:
        meta.setdefault(str(a['id']), {})['year'] = a.get('year') or ''
    json.dump({'updated_at': int(time.time()), 'count': len(by_title), 'shahid_titles': len(sh), 'akwam_series': len(items), 'by_title': by_title, 'meta': meta},
              open('vod/shahid.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print(f'shahid titles {len(sh)}, akwam {len(items)}, matched {len(by_title)}, meta refreshed {len(stale)}')


if __name__ == '__main__':
    main()
