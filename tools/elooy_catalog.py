"""Build vod/elooy/{ar,tr}.json + vod/elooy/s/<id>.json from elooytv.autos.

Only Shahid titles (shahid.mbc.net sitemaps) and Netflix titles (vod/netflix.json) that are NOT already in our
akwam catalogs are added. Parts/dub variants of one show are merged into one card (dubbed preferred over subtitled).
Every series is play-tested (ffprobe: real video+audio packets of its first episode) before it is listed.
Also registers the added Shahid titles in vod/shahid.json (by_title + meta 'el_<id>') so they show on the Shahid page.
"""
import re, json, os, sys, time, hashlib, subprocess, urllib.request, urllib.parse, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shahid_map as SM

BASE = 'https://elooytv.autos'
VID = 'https://videos.alooytv.work/'
PAGES = 'https://abormze.github.io/MTK-MEDIA/vod/elooy/s/'
AKWAM = ['https://panel.greentv.uk/api/v1/vod/akwam/series-ar.json', 'https://panel.greentv.uk/api/v1/vod/akwam/series-tr.json']
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36'}
OUT = 'vod/elooy'
RECHECK = 3 * 86400


def get(u, tries=3):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read().decode('utf-8', 'ignore')
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 + 3 * i)


def vid_ok(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=dict(UA, Range='bytes=0-1')), timeout=20)
        return r.status in (200, 206) and 'video' in (r.headers.get('Content-Type') or '')
    except Exception:
        return False


def plays(u):
    try:
        out = subprocess.run(['ffprobe', '-v', 'error', '-rw_timeout', '15000000', '-read_intervals', '%+3', '-count_packets',
                              '-show_entries', 'stream=codec_type,nb_read_packets', '-of', 'csv=p=0', u],
                             capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return False
    got = {l.split(',')[0] for l in out.splitlines() if l.count(',') >= 1 and l.split(',')[1].strip() not in ('', '0', 'N/A')}
    return {'video', 'audio'} <= got


def slugs():
    idx = get(BASE + '/sitemap.xml')
    out = []
    for sm in re.findall(r'<loc>([^<]*sitemap-series-\d+\.xml)</loc>', idx):
        out += [urllib.parse.unquote(u.rstrip('/').split('/')[-1]) for u in re.findall(r'<loc>([^<]+/series/[^<]+)</loc>', get(sm))]
    return list(dict.fromkeys(out))


def series_page(slug):
    h = get(BASE + '/series/' + urllib.parse.quote(slug) + '/')
    ld = re.search(r'"@type":"TVSeries","name":"([^"]+)".*?"image":"([^"]*)"', h)
    name, img = (json.loads('"' + ld.group(1) + '"'), ld.group(2).replace('\\/', '/')) if ld else (slug.replace('-', ' '), '')
    heads = [(m.start(), int(m.group(1))) for m in re.finditer(r'>\s*الموسم\s+(\d+)\s*<', h)]
    eps, seen = [], set()
    for m in re.finditer(r'<a[^>]+href="(/episode/[^"?]+/)"[^>]*>(.*?)</a>', h, re.S):
        href, txt = m.group(1), re.sub(r'<[^>]+>', ' ', m.group(2))
        n = re.search(r'الحلقة\s*(\d+)', txt) or re.search(r'Ep#(\d+)', txt)
        if not n or href in seen:
            continue
        seen.add(href)
        season = max([s for p, s in heads if p < m.start()] or [1])
        eps.append({'s': season, 'n': int(n.group(1)), 'href': href})
    return name, img, eps


def video_of(href):
    v = re.search(r'video=([^&"]+)', get(BASE + href + '?view=watch'))
    return VID + urllib.parse.unquote(v.group(1)) if v else ''


def resolve(slug):
    name, img, eps = series_page(slug)
    if not eps:
        return None
    eps.sort(key=lambda e: (e['s'], e['n']))
    first = video_of(eps[0]['href'])
    if not first or not plays(first):
        return None
    pat = re.match(r'(.*episode-)(\d+)(\.mp4)$', first)
    one_season = len({e['s'] for e in eps}) == 1
    for e in eps:
        e['u'] = pat.group(1) + str(e['n']).zfill(len(pat.group(2))) + pat.group(3) if pat and one_season else ''
    with cf.ThreadPoolExecutor(8) as ex:
        oks = list(ex.map(lambda e: bool(e['u']) and vid_ok(e['u']), eps))
    for e, ok in zip(eps, oks):
        if not ok:
            try:
                e['u'] = video_of(e['href'])
            except Exception:
                e['u'] = ''
    eps = [e for e in eps if e['u']]
    return {'slug': slug, 'name': name, 'img': img, 'eps': [{'s': e['s'], 'n': e['n'], 'u': e['u']} for e in eps],
            'kind': (re.match(r'https://[^/]+/(?:hdd-videos/)?([a-z]+)-', first) or [None, ''])[1]}


PART = re.compile(r'\s*(?:ج\s*(\d+)|الجزء\s*(\d+)|الموسم\s*(\S+)|(\d{1,2}))\s*$')
ORD = {'الاول': 1, 'الأول': 1, 'الثاني': 2, 'الثالث': 3, 'الرابع': 4, 'الخامس': 5, 'السادس': 6, 'السابع': 7, 'الثامن': 8, 'التاسع': 9, 'العاشر': 10}
DUB = re.compile(r'\s*(مدبلج|مترجم)\s*$')


def split_name(slug):
    t = slug.replace('-', ' ').replace('\u2069', '').strip()
    dub = ''
    m = DUB.search(t)
    if m:
        dub, t = m.group(1), t[:m.start()].strip()
    part = 1
    m = PART.search(t)
    if m and t[:m.start()].strip():
        g = next(x for x in m.groups() if x)
        part = int(g) if g.isdigit() else ORD.get(g, part)
        t = t[:m.start()].strip()
    m = DUB.search(t)
    if m:
        dub, t = dub or m.group(1), t[:m.start()].strip()
    return t, part, dub


def key(t):
    t = re.sub(r'[A-Za-z][A-Za-z0-9 ]*$', '', t).strip() or t  # akwam: "تحت السن Underage"
    k = SM.ak_key(SM.clean(SM.STOP.sub(' ', t.replace('؟', ' '))))
    return re.sub(r'^(?:ا)?ولاد', 'ولاد', k)


def main():
    t0 = time.time()
    os.makedirs(OUT + '/s', exist_ok=True)
    try:
        idx = json.load(open(OUT + '/index.json'))
    except Exception:
        idx = {}
    sh = SM.shahid_titles()
    sh_loose = {SM.sh_key(t) for t in sh if len(SM.sh_key(t)) >= 4}
    nf = json.load(open('vod/netflix.json'))['by_title']
    ours = set()
    for u in AKWAM:
        for a in json.loads(get(u))['items']:
            ours.add(key(a.get('name') or ''))
    plus = {i.get('tmdb_id') for i in json.loads(get('https://panel.greentv.uk/api/v1/vidsrc/catalog?lang=ar')).get('series', [])}
    all_slugs = slugs()
    groups = {}
    for slug in all_slugs:
        base, part, dub = split_name(slug)
        k = key(base)
        if len(k) < 4 or k in ours:
            continue
        plat = 'shahid' if k in sh_loose else ''
        nfe = nf.get(SM.clean(base))
        # netflix: series only (tmdb_t), not already on Plus+, and short Arabic names are too ambiguous ("كارما")
        if not plat and nfe and nfe[0] == 'netflix' and nfe[3] and nfe[3] not in plus and (re.search('[a-z]', base) or len(k) >= 8):
            plat = 'netflix'
        if not plat:
            continue
        groups.setdefault(k, {'base': base, 'plat': plat, 'nf_year': (nfe or [0, 0])[1] if plat == 'netflix' else 0, 'parts': {}})
        cur = groups[k]['parts'].get(part)
        if not cur or (cur[1] == 'مترجم' and dub != 'مترجم'):
            groups[k]['parts'][part] = (slug, dub)
    todo = [p[0] for g in groups.values() for p in g['parts'].values()]
    print(f'elooy series {len(all_slugs)}, shahid/netflix new shows {len(groups)}, parts {len(todo)}')
    now = int(time.time())
    stale = [s for s in todo if now - idx.get(s, {}).get('checked', 0) > RECHECK or not idx.get(s, {}).get('ok')]
    fresh = {s for s in todo if s not in stale}
    # cheap refresh: re-read series pages of fresh parts to pick up new episodes
    def refresh(s):
        try:
            _, _, eps = series_page(s)
            return s, len(eps)
        except Exception:
            return s, -1
    with cf.ThreadPoolExecutor(6) as ex:
        for s, n in ex.map(refresh, sorted(fresh)):
            if n > len(idx[s].get('eps', [])):
                stale.append(s)
    budget = float(os.environ.get('ELOOY_BUDGET', '2400'))

    def work(s):
        if time.time() - t0 > budget:
            return s, None, False
        try:
            return s, resolve(s), True
        except Exception:
            return s, None, False
    with cf.ThreadPoolExecutor(6) as ex:
        for s, r, done in ex.map(work, stale):
            if not done:
                continue
            idx[s] = dict(r or {}, ok=bool(r and r['eps']), checked=now)
    json.dump(idx, open(OUT + '/index.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    cats = {'ar': [], 'tr': [], 'fx': []}
    shj = json.load(open('vod/shahid.json'))
    shj['meta'] = {k: v for k, v in shj.get('meta', {}).items() if not k.startswith('el_')}
    written = set()
    for k, g in groups.items():
        parts = sorted((p, s) for p, (s, d) in g['parts'].items() if idx.get(s, {}).get('ok'))
        if not parts:
            continue
        eid = hashlib.md5(k.encode()).hexdigest()[:10]
        multi = len(parts) > 1
        dubbed = any(g['parts'][p][1] == 'مدبلج' for p, _ in parts)
        name = (g['base'].title() if re.fullmatch(r'[a-z0-9 ]+', g['base']) else g['base']) + (' مدبلج' if dubbed else '')
        eps = []
        for p, s in parts:
            seasons = {e['s'] for e in idx[s]['eps']}
            for e in idx[s]['eps']:
                tag = ('ج%d · ' % p if multi else '') + ('م%d · ' % e['s'] if len(seasons) > 1 else '')
                eps.append({'label': tag + 'الحلقة %d' % e['n'], 'title': name + ' - ' + tag + 'الحلقة %d' % e['n'], 'url': e['u']})
        eps.reverse()
        if eps:
            eps[0]['label'] += ' · جديد'
        json.dump({'id': eid, 'title': name, 'episodes': eps}, open(f'{OUT}/s/{eid}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
        written.add(eid + '.json')
        last = idx[parts[-1][1]]
        kind = last.get('kind', '')
        cat = 'fx' if re.search('[A-Za-z]', name) else 'tr' if kind == 'turkish' or dubbed else 'ar'
        item = {'id': 'el_' + eid, 'name': name, 'img': last.get('img', ''), 'url': 'json:' + PAGES + eid + '.json',
                'badge': str(g['nf_year']) if g['nf_year'] else 'شاهد' if g['plat'] == 'shahid' else '', 'year': str(g['nf_year'] or '')}
        cats[cat].append(item)
        if g['plat'] == 'shahid':
            shj['by_title'][SM.norm(name)] = 'shahid'
            shj['meta']['el_' + eid] = {'country': {'gulf': 'الخليج', 'turkish': 'تركيا'}.get(kind, ''), 'eps': len(eps),
                                        'wide': last.get('img', ''), 'updated': last.get('checked', now)}
    for f in os.listdir(OUT + '/s'):
        if f not in written:
            os.remove(f'{OUT}/s/{f}')
    for c, items in cats.items():
        json.dump({'updated_at': now, 'count': len(items), 'items': items}, open(f'{OUT}/{c}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    shj['count'] = len(shj['by_title'])
    json.dump(shj, open('vod/shahid.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print(f"listed ar {len(cats['ar'])}, tr {len(cats['tr'])}, resolved {len(stale)} parts in {int(time.time() - t0)}s")


if __name__ == '__main__':
    main()
