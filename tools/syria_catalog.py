#!/usr/bin/env python3
import json, os, re, sys, urllib.parse, hashlib
from concurrent.futures import ThreadPoolExecutor
import yt_dlp

ROOT = os.path.join(os.path.dirname(__file__), '..')
OUT = os.path.join(ROOT, 'syria')
CACHE = os.path.expanduser(os.environ.get('SYRIA_CACHE', '~/syria_cache.json'))
ORD = ['الأول', 'الثاني', 'الثالث', 'الرابع', 'الخامس', 'السادس', 'السابع', 'الثامن', 'التاسع', 'العاشر',
       'الحادي عشر', 'الثاني عشر', 'الثالث عشر', 'الرابع عشر', 'الخامس عشر']
GOOD_CH = ['سامه', 'sama', 'syria art', 'سوريا الدولية', 'المؤسسة العامة', 'الشرق', 'golden line', 'غولدن', 'ياسر العظمة',
           'دريد', 'سيريانا', 'syriana', 'cliq', 'ايمار', 'imar', 'kutchi', 'رمضان', 'mbc', 'شاهد', 'ebdaa', 'إبداع']
BAD = ['مدبلج', 'ملخص', 'شارة', 'اغنية', 'أغنية', 'كواليس', 'اعلان', 'إعلان', 'trailer', 'مقاطع', 'مشاهد', 'shorts',
       'تحليل', 'ردة فعل', 'react', 'promo', 'برومو', 'تتر', 'dubbed', 'مترجم', 'تركي', 'turkish', 'ömer']


def norm(s):
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s or '')
    s = re.sub('[أإآٱ]', 'ا', s).replace('ة', 'ه').replace('ى', 'ي').replace('ؤ', 'و').replace('ئ', 'ي')
    s = re.sub(r'[^\w\s]', ' ', s.lower())
    return ' ' + re.sub(r'\s+', ' ', s).strip() + ' '


AFTER = set(norm('الحلقة الحلقات حلقة حلقات الجزء الموسم كامل كاملة جميع كل بطولة سوري السوري ج بجودة بدقة عالية نسخة الاصلية الأصلية الاول الثاني مسلسل رمضان').split())
BEFORE = set(norm('مسلسل حلقات جميع المسلسل السوري').split())


def has(title, name, strict=True):
    t, n = norm(title), norm(name)
    for v in (n, n.replace(' ال', ' ')):
        i = t.find(v)
        while i >= 0:
            if not strict:
                return True
            a = t[i + len(v):].split()[:1]
            b = t[:i].split()[-1:]
            ok_a = not a or a[0] in AFTER or not re.search('[\u0600-\u06FF]', a[0])
            ok_b = not b or b[0] in BEFORE or not re.search('[\u0600-\u06FF]', b[0])
            if ok_a and ok_b:
                return True
            i = t.find(v, i + 1)
    return False


SEASON_RX = [(i + 1, norm('الجزء ' + o)) for i, o in enumerate(ORD)]


def season_of(t):
    n = norm(t)
    found = 0
    for k, o in sorted(SEASON_RX, key=lambda x: -len(x[1])):
        if o in n:
            return k
    m = re.search(r'(?:الجزء|ج|season|s)\s*(\d{1,2})\b', n)
    return int(m.group(1)) if m else 0


cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}


def ydl(url, end=None):
    key = url + '|' + str(end)
    if key in cache:
        return cache[key]
    o = {'extract_flat': True, 'quiet': True, 'no_warnings': True, 'skip_download': True}
    if end:
        o['playlistend'] = end
    try:
        with yt_dlp.YoutubeDL(o) as y:
            d = y.extract_info(url, download=False)
        r = {'title': d.get('title'), 'channel': d.get('channel') or d.get('uploader'),
             'entries': [{'id': e.get('id'), 'title': e.get('title'), 'd': e.get('duration'), 'v': e.get('view_count'),
                          'ch': e.get('channel'), 'cnt': e.get('playlist_count')} for e in d.get('entries') or []]}
    except Exception as ex:
        r = {'err': str(ex)[:200], 'entries': []}
    cache[key] = r
    return r


def search(q, n=12):
    return ydl('https://www.youtube.com/results?sp=EgIQAw%253D%253D&search_query=' + urllib.parse.quote(q), n)['entries']


EPRX = re.compile(r'(?:الحلق[ةه]?|حلق[ةه]|episode|ep|eps|الحلقه)\s*(?:رقم\s*)?(\d{1,3})', re.I)


def eps_of(pl, name):
    d = ydl('https://www.youtube.com/playlist?list=' + pl)
    ents = [e for e in d['entries'] if e['id'] and e.get('title') and not re.match(r'\[(Private|Deleted)', e['title'])]
    if not ents:
        return None, 0
    match = sum(1 for e in ents if has(e['title'], name, False))
    eps, seen = [], set()
    for i, e in enumerate(ents):
        m = EPRX.search(e['title'] or '')
        n = int(m.group(1)) if m else None
        eps.append([n, e])
    numbered = sum(1 for n, _ in eps if n)
    if numbered >= max(3, len(eps) * 0.7):
        out = {}
        for n, e in eps:
            if n and n not in out and n < 400:
                out[n] = e
        items = [(n, out[n]) for n in sorted(out)]
    else:
        items = [(i + 1, e) for i, (_, e) in enumerate(eps)]
    res = [{'n': n, 'id': e['id'], 'd': int(e['d'] or 0), 'v': int(e.get('v') or 0)} for n, e in items if not e.get('d') or e['d'] > 300]
    return res, match / len(ents)


def pick(name, season, total, extra=False):
    if extra:
        qs = ['مسلسل %s الحلقة 1' % name, 'مسلسل %s كامل' % name, '%s playlist' % name, 'مسلسل %s السوري' % name]
    elif total > 1:
        qs = ['مسلسل %s الجزء %s' % (name, ORD[season - 1]), '%s الجزء %s جميع الحلقات' % (name, ORD[season - 1])]
    else:
        qs = ['مسلسل %s' % name, '%s جميع الحلقات' % name]
    cands = {}
    for q in qs:
        for e in search(q):
            t = e.get('title') or ''
            if not e.get('id') or not has(t, name) or any(b in t.lower() for b in BAD):
                continue
            s = season_of(t)
            if total > 1 and s != season and not (season == 1 and s == 0):
                continue
            if total == 1 and s > 1:
                continue
            cands.setdefault(e['id'], (t, e.get('ch') or ''))
    best = None
    for pl, (t, ch) in list(cands.items())[:6]:
        eps, ratio = eps_of(pl, name)
        if not eps or len(eps) < 5 or ratio < 0.5:
            continue
        score = min(len(eps), 120) + (25 if any(g in (ch or '').lower() for g in GOOD_CH) else 0) + ratio * 10
        if 'hd' in t.lower() or '4k' in t.lower():
            score += 3
        if not best or score > best[0]:
            best = (score, {'s': season, 'pl': pl, 't': t, 'ch': ch, 'eps': eps})
    return best and best[1]


def load_list():
    cat, out = None, []
    for ln in open(os.path.join(os.path.dirname(__file__), 'syria_list.txt'), encoding='utf-8'):
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith('#'):
            cat = ln[1:]
            continue
        m = re.search(r'\(ج1\s*-\s*ج(\d+)\)', ln)
        out.append((cat, re.sub(r'\s*\(.*\)', '', ln).strip(), int(m.group(1)) if m else 1))
    return out


def one(item):
    cat, name, total = item
    seasons = [x for x in (pick(name, s, total) for s in range(1, total + 1)) if x]
    if not seasons:
        seasons = [x for x in (pick(name, s, total, True) for s in range(1, total + 1)) if x]
    return cat, name, seasons


def main():
    items = load_list()
    if len(sys.argv) > 1:
        items = [i for i in items if i[1] in sys.argv[1:]]
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(one, items))
    json.dump(cache, open(CACHE, 'w'), ensure_ascii=False)
    os.makedirs(os.path.join(OUT, 's'), exist_ok=True)
    cats, series, miss = [], [], []
    for cat, name, seasons in res:
        if not seasons or sum(len(x['eps']) for x in seasons) < 10:
            miss.append(name)
            continue
        sid = hashlib.md5(name.encode()).hexdigest()[:8]
        if cat not in cats:
            cats.append(cat)
        ne = sum(len(s['eps']) for s in seasons)
        views = sum((e.get('v') or 0) for s in seasons for e in s['eps'])
        series.append({'id': sid, 'name': name, 'cat': cat, 'ns': len(seasons), 'ne': ne,
                       'img': seasons[0]['eps'][0]['id'], 'v': views})
        json.dump({'id': sid, 'name': name, 'seasons': [{'s': s['s'], 'pl': s['pl'], 'eps': [{'n': e['n'], 'id': e['id'], 'd': e['d']} for e in s['eps']]} for s in seasons]},
                  open(os.path.join(OUT, 's', sid + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
        print('%-28s %d seasons %3d eps  %s | %s' % (name, len(seasons), ne, seasons[0]['ch'], seasons[0]['t'][:60]))
    if len(sys.argv) == 1:
        json.dump({'cats': cats, 'series': series}, open(os.path.join(OUT, 'cat.json'), 'w'), ensure_ascii=False,
                  separators=(',', ':'))
    print('found', len(series), 'missing', len(miss), miss)


if __name__ == '__main__':
    main()
