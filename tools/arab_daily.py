#!/usr/bin/env python3
"""Daily: add new Arabic series (Syrian/Egyptian/Lebanese/Jordanian/Palestinian) from YouTube playlists + new episodes of running series -> syria/."""
import json, os, re, sys, hashlib, datetime, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault('SYRIA_CACHE', '/tmp/arab_daily_cache.json')
import syria_catalog as SC

SC.cache = {}
OUT = SC.OUT
NOW = datetime.date.today()
TODAY = NOW.strftime('%Y%m%d')
D30 = (NOW - datetime.timedelta(days=30)).strftime('%Y%m%d')
D60 = (NOW - datetime.timedelta(days=60)).strftime('%Y%m%d')
Y = NOW.year
CO = [('سوري', 'دراما سورية', r'سوري|سوريا|syria|شامي'), ('مصري', 'دراما مصرية', r'مصري|مصر|egypt'),
      ('لبناني', 'دراما لبنانية', r'لبنان|lebanon'), ('أردني', 'دراما أردنية', r'اردني|أردني|الأردن|jordan|بدوي'), ('فلسطيني', 'دراما فلسطينية', r'فلسطين|palestin')]
Q = ['مسلسل %s ' + str(Y), 'مسلسل %s ' + str(Y - 1), 'مسلسل %s رمضان ' + str(Y), 'مسلسل %s جديد', 'مسلسل %s الحلقة 1', 'مسلسلات %s']
NAMEX = re.compile(r'مسلسل(?:ات)?|المسلسل|(?:ال)?(?:سوري|مصري|لبناني|اردني|أردني|فلسطيني|خليجي|عربي|بدوي)[ةه]?|دراما|رمضان|الحلقات|حلقات|جميع|كامل[ةه]?|كل|'
                   r'الجزء.*|الموسم.*|الحلق[ةه].*|حلق[ةه].*|بطول[ةه].*|بجود[ةه].*|بدق[ةه].*|\d{4}|hd|full|playlist|[|:\-–(\[«"].*', re.I)
BADX = re.compile(r'مدبلج|dubbed|مترجم|تركي|turkish|هندي|كوري|ملخص|اعلان|إعلان|برومو|promo|trailer|اغنية|أغنية|شارة|تتر|كواليس|مقاطع|shorts|ردة فعل|فيلم|افلام|أفلام|كرتون|انمي|şampiyon|[çşğıöü]|game|لعب[ةه]|تختيم|اطفال|أطفال|kids', re.I)

cat = json.load(open(os.path.join(OUT, 'cat.json')))
stp = os.path.join(OUT, 'state.json')
st = json.load(open(stp)) if os.path.exists(stp) else {'up': {}, 'seen': {}}
ser = {x['id']: x for x in cat['series']}
sj = {i: json.load(open(os.path.join(OUT, 's', i + '.json'))) for i in ser}
vid2 = {e['id']: i for i, j in sj.items() for s in j['seasons'] for e in s['eps']}
known = {s['pl'] for j in sj.values() for s in j['seasons']}
byname = {SC.norm(x['name']).strip(): i for i, x in ser.items()}


def rss(pl):
    try:
        x = urllib.request.urlopen(urllib.request.Request('https://www.youtube.com/feeds/videos.xml?playlist_id=' + pl,
                                                          headers={'User-Agent': 'Mozilla/5.0'}), timeout=20).read().decode()
        return max(d.replace('-', '') for d in re.findall(r'<published>(\d{4}-\d\d-\d\d)', x)[1:] or [''])
    except Exception:
        return ''


JUNKN = re.compile(r'برنامج|مطبخ|سفر[ةه]|طبخ|وصفات|إفطار|افطار|علوم|روايات|اكشن|كوميدي|مي عز الدين|مصطفى شعبان|كريم عبد العزيز|نادين نجيم|محمد رمضان|عادل امام|عادل إمام|باسم ياخور|تيم حسن')


def name_of(t):
    t = re.sub('[\u0640״׀]', '', t)
    if JUNKN.search(t.split('|')[0]):
        return None
    n = re.sub(r'\s+', ' ', NAMEX.sub(' ', t)).strip(' .،,_')
    n = re.sub(r'(?:\s+(?:ال|و|من|في))+$', '', n).strip()
    return n if 2 <= len(n) <= 28 and re.search('[\u0600-\u06FF]', n) and not re.search('[A-Za-z]', n) and len(SC.norm(n).strip()) >= 3 else None


def discover():
    found = {}
    qs = [(c, q % c) for c, _, _ in CO for q in Q]
    with ThreadPoolExecutor(8) as ex:
        for (c, _), r in zip(qs, ex.map(lambda cq: SC.search(cq[1], 30), qs)):
            for e in r:
                t = e.get('title') or ''
                if e.get('id') and not BADX.search(t):
                    co = next((k for k, _, rx in CO if re.search(rx, t + ' ' + (e.get('ch') or ''), re.I)), c)
                    found.setdefault(e['id'], (t, co))
    old = (NOW - datetime.timedelta(days=10)).strftime('%Y%m%d')
    return {k: v for k, v in found.items() if k not in known and k not in st.setdefault('ban', []) and st['seen'].get(k, '0') < old}


def evaluate(pl, t):
    n = name_of(t)
    if not n or SC.norm(n).strip() in byname:
        return None
    eps, ratio = SC.eps_of(pl, n)
    if not eps or len(eps) < 8 or ratio < 0.6 or sum(1 for e in eps if e['d'] and e['d'] < 900) > len(eps) * .3:
        return None
    return n, eps


def add_new():
    cands = discover()
    print('candidates', len(cands), file=sys.stderr)
    added = []
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda kv: (kv[0], kv[1], evaluate(kv[0], kv[1][0])), cands.items()))
    best = {}
    for pl, (t, co), r in res:
        if not r:
            st['seen'][pl] = TODAY
            continue
        n, eps = r
        if SC.season_of(t) > 1 or any(e['id'] in vid2 for e in eps):
            continue
        k = SC.norm(n).strip()
        if k not in best or len(eps) > len(best[k][2]):
            best[k] = (n, pl, eps, co, t)
    for k, (n, pl, eps, co, t) in best.items():
        i = hashlib.md5(n.encode()).hexdigest()[:8]
        if i in ser:
            continue
        up = rss(pl) or TODAY
        c = next(cat_ for k_, cat_, _ in CO if k_ == co)
        sj[i] = {'id': i, 'name': n, 'seasons': [{'s': 1, 'pl': pl, 'eps': [{'n': e['n'], 'id': e['id'], 'd': e['d']} for e in eps]}]}
        ser[i] = {'id': i, 'name': n, 'cat': c, 'ns': 1, 'ne': len(eps), 'img': eps[0]['id'], 'v': sum(e['v'] for e in eps), 'add': TODAY,
                  'live': 1 if up >= D60 else 0}
        st['up'][i] = up; byname[k] = i; added.append(n)
        for e in eps:
            vid2[e['id']] = i
        if c not in cat['cats']:
            cat['cats'].insert(0, c)
        print('NEW %-24s %-18s %3d eps | %s' % (n, c, len(eps), t[:60]), file=sys.stderr)
    return added


def refresh(i):
    se = sj[i]['seasons'][-1]
    d = SC.ydl('https://www.youtube.com/playlist?list=' + se['pl'])
    ns = {e['n'] for e in se['eps']}; mx = max(ns or {0}); add = 0
    for e in d['entries']:
        v, t, du = e.get('id'), e.get('title') or '', int(e.get('d') or 0)
        if not v or v in vid2 or (du and du < 600) or re.match(r'\[(Private|Deleted)', t) or BADX.search(t):
            continue
        m = SC.EPRX.search(t); n = int(m.group(1)) if m else mx + 1
        if n in ns:
            continue
        ns.add(n); mx = max(mx, n); vid2[v] = i; add += 1
        se['eps'].append({'n': n, 'id': v, 'd': du})
    if add:
        se['eps'].sort(key=lambda e: e['n'])
        st['up'][i] = TODAY
        ser[i]['ns'] = len(sj[i]['seasons']); ser[i]['ne'] = sum(len(s['eps']) for s in sj[i]['seasons'])
    return add


def main():
    miss = [i for i in ser if i not in st['up']]
    with ThreadPoolExecutor(8) as ex:
        for i, u in zip(miss, ex.map(lambda i: rss(sj[i]['seasons'][-1]['pl']), miss)):
            st['up'][i] = u or '20000101'
    added = add_new()
    run = [i for i in ser if st['up'].get(i, '') >= D60]
    with ThreadPoolExecutor(8) as ex:
        eps = sum(ex.map(refresh, run))
    for i, x in ser.items():
        x['live'] = 1 if st['up'].get(i, '') >= D60 else 0
    for i, j in sj.items():
        json.dump(j, open(os.path.join(OUT, 's', i + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    cat['series'] = list(ser.values()); cat['d30'] = D30
    json.dump(cat, open(os.path.join(OUT, 'cat.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump(st, open(stp, 'w'), ensure_ascii=False, separators=(',', ':'))
    print('series %d (+%d new, +%d eps in %d running)' % (len(ser), len(added), eps, len(run)), file=sys.stderr)


if __name__ == '__main__':
    main()
