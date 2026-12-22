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


def shahid_titles():
    out = set()
    with cf.ThreadPoolExecutor(6) as ex:
        for t in ex.map(get, MAPS):
            for loc in re.findall(r'<loc>https://shahid\.mbc\.net/ar/player/episodes/([^<]+?)/id-\d+</loc>', t):
                m = re.match(r'(.+?)-الموسم-', urllib.parse.unquote(loc))
                if m:
                    out.add(clean(m.group(1).replace('-', ' ')))
    return {t for t in out if len(t) >= 3}


def main():
    sh = shahid_titles()
    if len(sh) < 1000:
        raise SystemExit(f'too few Shahid titles ({len(sh)}), keeping old map')
    padded = [' ' + t + ' ' for t in sh]
    items = json.loads(get(AKWAM))['items']
    by_title = {}
    for a in items:
        name = a.get('name') or ''
        n = norm(name)
        cands = [clean(STOP.sub(' ', p)) for p in re.split(r'\s*[:：|]\s*', name)]
        hit = n in sh or any(len(c) >= 4 and c in sh for c in cands)
        if not hit:  # e.g. akwam "القصة الكاملة: جريمة في الزمالك" vs Shahid "القصة الكاملة دراما جريمة في الزمالك"
            hit = any(len(c) >= 10 and c.count(' ') >= 2 and any(' ' + c + ' ' in p for p in padded) for c in cands + [clean(name)])
        if hit and n:
            by_title[n] = 'shahid'
    json.dump({'updated_at': int(time.time()), 'count': len(by_title), 'shahid_titles': len(sh), 'akwam_series': len(items), 'by_title': by_title},
              open('vod/shahid.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print(f'shahid titles {len(sh)}, akwam {len(items)}, matched {len(by_title)}')


if __name__ == '__main__':
    main()
