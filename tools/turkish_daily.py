#!/usr/bin/env python3
"""Daily: find new Arabic-dubbed Turkish series on YouTube, add them / new seasons, append new episodes of running series."""
import json, os, re, sys, hashlib, datetime, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault('TURK_CACHE', '/tmp/turk_daily_cache.json')
import turkish_catalog as C
import turkish_trusted as T

OUT = C.OUT
NOW = datetime.date.today()
TODAY = NOW.strftime('%Y%m%d')
D30 = (NOW - datetime.timedelta(days=30)).strftime('%Y%m%d')
D60 = (NOW - datetime.timedelta(days=60)).strftime('%Y%m%d')
Y = NOW.year
KIDS = re.compile(r'اطفال|أطفال|طفل|kids|marvel|سبايدر|spider|تعليم|نشيد|اناشيد|cocomelon|ريان|كرتون|cartoon|انمي|anime|disney|ديزني|game|جيم|لعب|تختيم|remake|walkthrough|silent hill|سايلنت|ماينكرافت|minecraft|ببجي|pubg', re.I)
CAT_LIVE, CAT_NEW, CAT_HIST, CAT_DRAMA = 'يُعرض الآن %d' % Y, 'جديد %d-%d' % (Y - 1, Y), 'تاريخي وعثماني', 'دراما ورومانسية'
P = ['مسلسل تركي مدبلج', 'دراما تركية مدبلجة', 'مسلسل مدبلج بالعربية', 'arabic dubbed turkish series', 'مسلسلات تركية مدبلجة',
     'مسلسل تركي مدبلج للعربية', 'مسلسل تاريخي تركي مدبلج']
S = ['', str(Y), str(Y - 1), 'جديد', 'الحلقة 1', 'الحلقات كاملة', 'الموسم الثاني']
SEEDS = sorted({l.strip() for f in ('turkish_seed.txt', 'turkish_seed2.txt', 'turkish_seed3.txt')
                for l in open(os.path.join(os.path.dirname(__file__), f), encoding='utf-8') if l.strip()})

cat = json.load(open(os.path.join(OUT, 'cat.json')))
stp = os.path.join(OUT, 'state.json')
st = json.load(open(stp)) if os.path.exists(stp) else {'ch': [], 'up': {}, 'seen': {}}
TRC = set(st['ch'])
ser = {x['id']: x for x in cat['series']}
sj = {i: json.load(open(os.path.join(OUT, 's', i + '.json'))) for i in ser}
vid2 = {e['id']: i for i, j in sj.items() for s in j['seasons'] for e in s['eps']}
known = {s['pl'] for j in sj.values() for s in j['seasons']}
byname = {C.norm(x['name']).strip(): i for i, x in ser.items()}


def flat(url, end=None):
    o = {'extract_flat': True, 'quiet': True, 'no_warnings': True, 'skip_download': True}
    if end: o['playlistend'] = end
    try:
        with C.yt_dlp.YoutubeDL(o) as y:
            return y.extract_info(url, download=False).get('entries') or []
    except Exception:
        return []


def rss(pl):
    try:
        x = urllib.request.urlopen(urllib.request.Request('https://www.youtube.com/feeds/videos.xml?playlist_id=' + pl,
                                                          headers={'User-Agent': 'Mozilla/5.0'}), timeout=20).read().decode()
        return max(d.replace('-', '') for d in re.findall(r'<published>(\d{4}-\d\d-\d\d)', x)[1:] or [''])
    except Exception:
        return ''


def upd(vid, pl):
    return rss(pl)


def category(name, up):
    return CAT_HIST if any(h in name for h in C.HIST) else CAT_LIVE if up >= D60 else CAT_NEW if up >= '%d0101' % (Y - 1) else CAT_DRAMA


def discover():
    found = {}
    qs = [p + ' ' + s for p in P for s in S] + [x + ' مدبلج' for x in SEEDS]
    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(lambda q: flat('https://www.youtube.com/results?sp=EgIQAw%253D%253D&search_query=' + urllib.parse.quote(q), 30), qs):
            for e in r:
                if e.get('id') and C.DUB.search(e.get('title') or ''):
                    found.setdefault(e['id'], {'t': e.get('title') or ''})
    n = len(found)
    with ThreadPoolExecutor(6) as ex:
        for r in ex.map(lambda c: flat('https://www.youtube.com/channel/%s/playlists' % c, 60), T.CH):
            for e in r:
                if e.get('id'):
                    found.setdefault(e['id'], {'t': e.get('title') or '', 'dub': 1})
    print('found', n, len(found), file=sys.stderr)
    return {k: v for k, v in found.items() if k not in known and st['seen'].get(k, '0') < (NOW - datetime.timedelta(days=10)).strftime('%Y%m%d')}


def evaluate(pl, m):
    name = C.name_of(m['t'])
    if not name:
        return None
    if KIDS.search(m['t']):
        return None
    r = C.check(pl, m, name)
    if not r or not (r['trk'] or r['cid'] in TRC) or KIDS.search(r['ch']) or sum(1 for e in r['eps'] if KIDS.search(e.get('t', ''))):
        return None
    ds = sorted(e['d'] for e in r['eps'] if e['d'])
    if len(ds) < 8 or ds[len(ds) // 2] < 1500 or not (C.TR.search(m['t'] + ' ' + r['ch']) or r['cid'] in T.CH or r['cid'] in TRC):
        return None
    n = C.clean(r['en'] or name)
    if not n or len(C.norm(n).strip()) < 3:
        return None
    r['name'] = n
    return r


def add_new(cands):
    res = {}
    with ThreadPoolExecutor(10) as ex:
        for (pl, m), r in zip(cands.items(), ex.map(lambda kv: evaluate(*kv), cands.items())):
            if r:
                res[pl] = r
            else:
                st['seen'][pl] = TODAY
    groups, added, seasons = {}, [], 0
    for pl, r in res.items():
        if any(e['id'] in vid2 for e in r['eps']):
            continue
        k = C.norm(r['name']).strip()
        if k in byname:
            j = sj[byname[k]]
            if r['s'] > len(j['seasons']):
                groups.setdefault(('old', k), {})[r['s']] = r
            continue
        cur = groups.setdefault(('new', k), {}).get(r['s'])
        if not cur or len(r['eps']) > len(cur['eps']):
            groups[('new', k)][r['s']] = r
    for (kind, k), ss in groups.items():
        sl = [ss[s] for s in sorted(ss)]
        if kind == 'old':
            i = byname[k]
            for r in sl:
                sj[i]['seasons'].append({'s': len(sj[i]['seasons']) + 1, 'pl': r['pl'], 'eps': [{'n': e['n'], 'id': e['id'], 'd': e['d']} for e in r['eps']]})
                ser[i]['v'] += sum(e['v'] for e in r['eps']); seasons += 1
            touch(i, sl[-1]['eps'][-1]['id'], sl[-1]['pl'])
            continue
        n = sl[0]['name']
        i = hashlib.md5(n.encode()).hexdigest()[:8]
        if i in ser:
            continue
        sj[i] = {'id': i, 'name': n, 'seasons': [{'s': x + 1, 'pl': r['pl'], 'eps': [{'n': e['n'], 'id': e['id'], 'd': e['d']} for e in r['eps']]}
                                               for x, r in enumerate(sl)]}
        ser[i] = {'id': i, 'name': n, 'cat': '', 'ns': 0, 'ne': 0, 'img': sl[0]['eps'][0]['id'], 'v': sum(e['v'] for r in sl for e in r['eps']),
                  'live': 0, 'up': '', 'add': TODAY}
        byname[k] = i
        for r in sl:
            for e in r['eps']:
                vid2[e['id']] = i
        touch(i, sl[-1]['eps'][-1]['id'], sl[-1]['pl'])
        added.append(n)
        print('NEW %-26s %d s %4d eps | %s | %s' % (n, len(sl), ser[i]['ne'], sl[0]['ch'][:24], sl[0]['t'][:60]), file=sys.stderr)
    return added, seasons


def touch(i, vid, pl):
    j, x = sj[i], ser[i]
    up = upd(vid, pl) or st['up'].get(i, '')
    st['up'][i] = up
    x['ns'] = len(j['seasons']); x['ne'] = sum(len(s['eps']) for s in j['seasons'])
    x['up'] = up[:4]; x['live'] = 1 if up >= D60 else 0; x['cat'] = category(x['name'], up)


def refresh(i):
    j = sj[i]; se = j['seasons'][-1]
    es = flat('https://www.youtube.com/playlist?list=' + se['pl'])
    ns = {e['n'] for e in se['eps']}; mx = max(ns or {0}); add = 0
    for e in es:
        v, t, d = e.get('id'), e.get('title') or '', int(e.get('duration') or 0)
        if not v or v in vid2 or (d and d < 600) or re.match(r'\[(Private|Deleted)', t) or C.SUB.search(t) or C.JUNK.search(t):
            continue
        m = C.EPRX.search(t); n = int(m.group(1)) if m else mx + 1
        if n in ns:
            continue
        ns.add(n); mx = max(mx, n); vid2[v] = i; add += 1
        se['eps'].append({'n': n, 'id': v, 'd': d})
    if add:
        se['eps'].sort(key=lambda e: e['n'])
        touch(i, se['eps'][-1]['id'], se['pl'])
    return add


def main():
    cands = discover()
    print('candidates', len(cands), file=sys.stderr)
    added, seasons = add_new(cands)
    run = [i for i in ser if st['up'].get(i, '') >= '%d0101' % (Y - 1)]
    with ThreadPoolExecutor(8) as ex:
        eps = sum(ex.map(refresh, run))
    for i, x in ser.items():
        x['live'] = 1 if st['up'].get(i, '') >= D60 else 0
        x['cat'] = category(x['name'], st['up'].get(i, '') or (x.get('up') or '') + '0101')
    for i, j in sj.items():
        json.dump(j, open(os.path.join(OUT, 's', i + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    series = sorted(ser.values(), key=lambda x: -x['v'])
    cats = [c for c in [CAT_LIVE, CAT_NEW, CAT_HIST, CAT_DRAMA] if any(x['cat'] == c for x in series)]
    json.dump({'cats': cats, 'series': series, 'd30': D30}, open(os.path.join(OUT, 'cat.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump(st, open(stp, 'w'), ensure_ascii=False, separators=(',', ':'))
    print('series %d (+%d new, +%d seasons, +%d eps in %d running)' % (len(series), len(added), seasons, eps, len(run)), file=sys.stderr)


if __name__ == '__main__':
    main()
