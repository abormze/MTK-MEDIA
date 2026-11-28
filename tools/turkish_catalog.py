#!/usr/bin/env python3
"""Build turkish/cat.json + turkish/s/*.json from ~/turk_disc.json (Arabic-dubbed Turkish series playlists only)."""
import json, os, re, sys, hashlib
from concurrent.futures import ThreadPoolExecutor
import yt_dlp

ROOT = os.path.join(os.path.dirname(__file__), '..')
OUT = os.path.join(ROOT, 'turkish')
CACHE = os.path.expanduser(os.environ.get('TURK_CACHE', '~/turk_cache.json'))
DISC = {}
for _f in ('~/turk_disc.json', '~/turk_disc2.json', '~/turk_disc3.json', '~/turk_disc4.json'):
    if os.path.exists(os.path.expanduser(_f)):
        DISC.update(json.load(open(os.path.expanduser(_f))))
DUB = re.compile(r'مدبلج|مدبلجة|دبلج|dubbed|باللغة العربية|بالعربي', re.I)
SUB = re.compile(r'مترجم|ترجمة|subtitle|altyaz|\bsub\b|english sub|turkish audio|بالتركي|نسخة تركية', re.I)
JUNK = re.compile(r'ملخص|اعلان|إعلان|trailer|promo|برومو|shorts|اغنية|أغنية|موسيقى|شارة|تتر|كواليس|مشاهد(?![ةه])|مقاطع|ردة فعل|react|تحليل|fragman|اقوى|أقوى|تجميعة|compilation', re.I)
NOTTR = re.compile(r'cozy drama|astra drama|coffee drama|moment ?drama|soleil stage|xoainsnje|dramabox|reelshort|shortmax|netshort|goodshort|flextv|chinese|c-drama|صين|كوري|korea|k-drama|هندي|indian|hindi|urdu|اردو|أوردو|ايران|إيران|iran|pakistan|باكستان|انمي|أنمي|anime|كرتون|cartoon|لعب[ةه]|تختيم|gameplay|game|فيلم|افلام|أفلام|movie|iqiyi|wetv|youku|tencent|podcast|بودكاست|مكسيك|برازيل|اسبان|ملياردير|الرئيس التنفيذي|\bceo\b|english dub|thai|تايلند|ياباني|japan|filipino|pinoy|bollywood', re.I)
ARAB = re.compile('[\u0600-\u06FF]')
TR = re.compile(r'تركي|turkish|torki|turk|türk|[çşğıöü]|🇹🇷|atv|show tv|star tv|kanal d|trt|fox tv|ay yap[ıi]m|medyap[ıi]m|o3 medya|tims', re.I)
SEEDS = sorted({l.strip() for f in ('turkish_seed.txt', 'turkish_seed2.txt') for l in open(os.path.join(os.path.dirname(__file__), f), encoding='utf-8') if l.strip()})
HIST = ['عثمان', 'ارطغرل', 'أرطغرل', 'سلطان', 'السلطانة', 'السلاجقة', 'ألب', 'الب ', 'بربروس', 'الفاتح', 'فاتح', 'يونس', 'الملحمة',
        'كوسم', 'حريم', 'عبد الحميد', 'المؤسس', 'قيامة', 'الامبراطورية', 'العثماني', 'محمد سلطان', 'صلاح الدين', 'كوت العمارة', 'مولانا']
ORD = ['الاول', 'الثاني', 'الثالث', 'الرابع', 'الخامس', 'السادس', 'السابع', 'الثامن', 'التاسع', 'العاشر']
EPRX = re.compile(r'(?:الحلق[ةه]?|حلق[ةه]|episode|ep|bölüm)\s*(?:رقم\s*)?(\d{1,4})', re.I)


def norm(s):
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s or '')
    s = re.sub('[أإآٱ]', 'ا', s).replace('ة', 'ه').replace('ى', 'ي').replace('ؤ', 'و').replace('ئ', 'ي')
    s = re.sub(r'[^\w\s]', ' ', s.lower())
    return ' ' + re.sub(r'\s+', ' ', s).strip() + ' '


def season_of(t):
    n = norm(t)
    for i, o in sorted(enumerate(ORD), key=lambda x: -len(x[1])):
        if norm('الموسم ' + o) in n or norm('الجزء ' + o) in n:
            return i + 1
    m = re.search(r'(?:الموسم|الجزء|موسم|جزء|season|s)\s*(\d{1,2})\b', n)
    return int(m.group(1)) if m else 1


STRIP = re.compile(r'مسلسل(?:ات)?|المسلسل|التركي[ةه]?|تركي[ةه]?|turkish|series|drama|مدبلج[ةه]?|مدبلج|بالعربي[ةه]?|للعربي[ةه]?|باللغ[ةه] العربي[ةه]|العربي[ةه]|dubbed|arabic|'
                   r'الحلقات|حلقات|كامل[ةه]?|جميع|كل|الموسم.*|الجزء.*|season.*|\bhd\b|full|4k|1080p?|بجود[ةه].*|بدق[ةه].*|\d{4}|'
                   r'الحلق[ةه].*|حلق[ةه].*|playlist|قائم[ةه]|بطول[ةه].*|نسخ[ةه].*|الطويل[ةه]|طويل[ةه]|قصير[ةه]|بدون فواصل|\|.*|-.*|–.*|:.*', re.I)


ALIAS = {norm('ارطغرل').strip(): 'قيامة أرطغرل', norm('أرطغرل').strip(): 'قيامة أرطغرل', norm('عبد الحميد').strip(): 'السلطان عبد الحميد',
         norm('عاصمة عبد الحميد').strip(): 'السلطان عبد الحميد', norm('السلطان عبد الحميد الثاني').strip(): 'السلطان عبد الحميد',
         norm('خير الدين بربروس').strip(): 'بربروس', norm('بربروس سيوف البحر المتوسط').strip(): 'بربروس', norm('عثمان').strip(): 'المؤسس عثمان',
         norm('قيامة عثمان').strip(): 'المؤسس عثمان', norm('السلاجقة العظام').strip(): 'نهضة السلاجقة العظمى'}


def name_of(t):
    nt = norm(t)
    head = norm(re.split(r'[|:\-–(\[]', t)[0])
    best = None
    for s in SEEDS:
        ns = norm(s)
        if ns in nt or ns.replace(' ال', ' ') in nt.replace(' ال', ' '):
            k = (ns in head or ns.replace(' ال', ' ') in head.replace(' ال', ' '), len(s))
            if not best or k > best[0]:
                best = (k, s)
    if best:
        return ALIAS.get(norm(best[1]).strip(), best[1])
    n = STRIP.sub(' ', t)
    n = re.sub(r'[^\w\s\u0600-\u06FF]|_', ' ', n)
    n = re.sub(r'\b(?:all|episodes?|edho|\d+)\b|[A-Za-z][A-Za-z\u0130\u0131çşğöüÇŞĞÖÜ]*', ' ', n, flags=re.I)
    n = re.sub(r'(?:\s+(?:ال|و|من|في|عربي|كوميدي|رومانسي|ايراني|الایرانی))+\s*$', '', ' ' + re.sub(r'\s+', ' ', n).strip(' .،,_')).strip(' .،,_')
    if len(norm(n).strip()) < 3 or norm(n).strip() in {'اقسام', 'الي', 'السلطان', 'عثمان', 'الحب', 'العشق', 'اسرار', 'الحلم', 'الطريق', 'الطبيب', 'الانتقام', 'المعلم', 'العاشق', 'اه اين', 'الملكه', 'السوق'}:
        return None
    return ALIAS.get(norm(n).strip(), n) if 2 <= len(n) <= 30 and re.search('[\u0600-\u06FF]', n) else None


cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}


def ents(pl):
    if pl in cache:
        return cache[pl]
    o = {'extract_flat': True, 'quiet': True, 'no_warnings': True, 'skip_download': True}
    try:
        with yt_dlp.YoutubeDL(o) as y:
            d = y.extract_info('https://www.youtube.com/playlist?list=' + pl, download=False)
        r = {'ch': d.get('channel') or d.get('uploader') or '', 'cid': d.get('channel_id') or d.get('uploader_id') or '',
             'es': [{'id': e.get('id'), 't': e.get('title') or '', 'd': int(e.get('duration') or 0), 'v': int(e.get('view_count') or 0)}
                    for e in d.get('entries') or [] if e.get('id')]}
    except Exception:
        r = None
    cache[pl] = r
    return r


def check(pl, meta, name):
    """Return season dict if playlist is a real Arabic-dubbed episode list for this series."""
    if SUB.search(meta['t']) or JUNK.search(meta['t']) or NOTTR.search(meta['t']) or not ARAB.search(meta['t']):
        return None
    pd = ents(pl)
    if not pd or not pd['es']:
        return None
    if NOTTR.search(pd['ch']):
        return None
    es = pd['es']
    es = [e for e in es if not re.match(r'\[(Private|Deleted)', e['t'])]
    es = [e for e in es if not e['d'] or e['d'] > 600]
    trt = bool(TR.search(meta['t']) or TR.search(pd['ch']) or any(norm(x) in norm(meta['t']) for x in SEEDS))
    mn = 5 if trt else 8
    if len(es) < mn:
        return None
    sub = sum(1 for e in es if SUB.search(e['t']))
    junk = sum(1 for e in es if JUNK.search(e['t']))
    if sub > len(es) * .15 or junk > len(es) * .3 or sum(1 for e in es if NOTTR.search(e['t'])) > len(es) * .1:
        return None
    es = [e for e in es if not SUB.search(e['t']) and not JUNK.search(e['t'])]
    dub = sum(1 for e in es if DUB.search(e['t']))
    arab = sum(1 for e in es if ARAB.search(e['t']))
    if len(es) < mn or (dub < len(es) * .5 and arab < len(es) * .6):
        return None
    nn = norm(name)
    nums = [(int(m.group(1)) if m else None, e) for e in es for m in [EPRX.search(e['t'])]]
    nmatch = sum(1 for e in es if nn.strip() in norm(e['t']) or nn.replace(' ال', ' ').strip() in norm(e['t']).replace(' ال', ' ') or nn.split()[0] in norm(e['t']).split())
    if nmatch < len(es) * .3 and not (trt and dub >= len(es) * .6 and sum(1 for n, _ in nums if n) >= len(es) * .6):
        return None
    if sum(1 for n, _ in nums if n) >= len(es) * .7:
        out = {}
        for n, e in nums:
            if n and n not in out and n < 2000:
                out[n] = e
        items = sorted(out.items())
    else:
        items = [(i + 1, e) for i, e in enumerate(es)]
    if len(items) < mn:
        return None
    pre = {}
    for e in es:
        h = re.split(r'\s*(?:[|\-–(\[:]|الحلق[ةه]|حلق[ةه]|episode)', e['t'], 1, flags=re.I)[0]
        h = re.sub(r'^\s*(?:مسلسل|المسلسل)\s+', '', h).replace('\u0640', '').strip(' .،,_')
        if 2 <= len(h) <= 30 and ARAB.search(h) and not re.search('[A-Za-z]', h):
            pre[h] = pre.get(h, 0) + 1
    en = max(pre, key=pre.get) if pre else ''
    ec = pre.get(en, 0)
    en = re.sub(r'\s+', ' ', re.sub(r'(?:^|\s)(?:الجزء|الموسم|موسم|جزء|مدبلج|بالعربي|كامل|جميع|كل)(?:\s.*|$)|#.*|\d+\s*$', ' ', en)).strip(' .،,_')
    if re.search(r'[()#]|دوبلاج|تم بث|كلاسيكيات|التركي|^ال$|\sل$', en):
        en = ''
    if not en or ec < len(es) * .4 or nn.strip() not in norm(en) or len(norm(en)) <= len(nn):
        en = ''
    trk = bool(trt or any(norm(x) in norm(meta['t']) for x in SEEDS) or sum(1 for e in es if TR.search(e['t'])) >= len(es) * .3)
    return {'en': en, 's': season_of(meta['t']), 'pl': pl, 't': meta['t'], 'ch': pd['ch'], 'cid': pd['cid'], 'trk': trk,
            'eps': [{'n': n, 'id': e['id'], 'd': e['d'], 'v': e['v']} for n, e in items]}


def updated(vid):
    k = 'up:' + vid
    if k not in cache:
        try:
            with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True, 'skip_download': True}) as y:
                cache[k] = y.extract_info('https://www.youtube.com/watch?v=' + vid, download=False).get('upload_date') or ''
        except Exception:
            cache[k] = ''
    return cache[k]


CANON = {}
for _a, _b in [('أنت اطرق بابي', 'أطرق بابي'), ('السيدالخطأ', 'السيد الخطأ'), ('قطاع الطرق لن يحكمو العالم', 'قطاع الطرق'), ('العروسالجديدة', 'العروس الجديدة'),
               ('فريق الاول', 'الفريق الأول'), ('في السر والخفاء', 'السر والخفاء'), ('العشق، المنطق، الانتقام', 'عشق منطق انتقام'), ('قصة الشتاء', 'قصة شتاء'),
               ('طيور جريحة', 'الطيور الجريحة'), ('لیلى', 'ليلى'), ('العشق الاسود العشق المشبوه', 'العشق الأسود'), ('أليف دوبلاج', 'أليف'),
               ('4 1 البدايات الجديدة', 'البدايات الجديدة'), ('عميل الحب الى', 'عميل الحب'), ('الاعراف موسم الثاني', 'الأعراف'), ('موسم الكرز مدمجة', 'موسم الكرز'),
               ('الحب الأول', 'الحب الأول 4N1K'), ('طريق أمير', 'طريق أمير'), ('ححجر الأمنيات البدر', 'حجر الأمنيات البدر'),
               ('البدر', 'حجر الأمنيات البدر'), ('العروسالجديدة', 'العروس الجديدة'), ('حكاية المدينة البعيدة', 'المدينة البعيدة'), ('أخير نجمة الشمال', 'نجمة الشمال'),
               ('بيت من ورق على نفس', 'بيت من ورق'), ('حكاية غير مكتملة اسمعني', 'حكاية غير مكتملة')]:
    CANON[norm(_a).strip()] = _b
DROP = {norm(x).strip() for x in ['دوبلاج', 'فل إتش دي', 'المافيا', 'برنامج يهديهم في الطريق', 'عودة زعيم المافيا']}


def clean(n):
    n = re.sub(r'^(?:مسلسل\s*)', '', re.sub(r'\s+', ' ', n.replace('\u0640', '').replace('Ç', '')).strip()).strip()
    k = norm(n).strip()
    if k in DROP:
        return None
    return CANON.get(k, n)


def main():
    groups = {}
    for pl, m in DISC.items():
        n = name_of(m['t'])
        if n:
            groups.setdefault(norm(n).strip(), (n, []))[1].append((pl, m))
    print('candidate series', len(groups), file=sys.stderr)
    jobs = [(n, pl, m) for n, lst in groups.values() for pl, m in lst]
    with ThreadPoolExecutor(10) as ex:
        res = list(ex.map(lambda j: (j[0], check(j[1], j[2], j[0])), jobs))
    json.dump(cache, open(CACHE, 'w'), ensure_ascii=False)
    chs = {}
    for n, r in res:
        if r:
            c = chs.setdefault(r['cid'] or r['ch'], [0, 0]); c[0] += 1; c[1] += r['trk']
    trc = {k for k, (a, b) in chs.items() if b >= 2 and b >= a * .3}
    by = {}
    for n, r in res:
        if not r or not (r['trk'] or (r['cid'] or r['ch']) in trc):
            continue
        n = clean(r['en'] or n)
        if not n:
            continue
        ss = by.setdefault(norm(n).strip(), (n, {}))[1]
        cur = ss.get(r['s'])
        if not cur or len(r['eps']) > len(cur['eps']) or (len(r['eps']) == len(cur['eps']) and sum(e['v'] for e in r['eps']) > sum(e['v'] for e in cur['eps'])):
            ss[r['s']] = r
    with ThreadPoolExecutor(10) as ex:
        list(ex.map(lambda ss: updated(ss[1][max(ss[1])]['eps'][-1]['id']), by.values()))
    json.dump(cache, open(CACHE, 'w'), ensure_ascii=False)
    seen_vid, series = set(), []
    for n, ss in by.values():
        seasons = [ss[k] for k in sorted(ss)]
        first = seasons[0]['eps'][0]['id']
        if first in seen_vid:
            continue
        seen_vid.add(first)
        sid = hashlib.md5(n.encode()).hexdigest()[:8]
        up = updated(seasons[-1]['eps'][-1]['id'])
        live = up >= '20261001'
        cat = 'تاريخي وعثماني' if any(h in n for h in HIST) else 'يُعرض الآن 2026' if live else 'جديد 2025-2026' if up >= '20250101' else 'دراما ورومانسية'
        ne = sum(len(s['eps']) for s in seasons)
        v = sum(e['v'] for s in seasons for e in s['eps'])
        series.append({'id': sid, 'name': n, 'cat': cat, 'ns': len(seasons), 'ne': ne, 'img': first, 'v': v, 'live': 1 if live else 0, 'up': up[:4]})
        json.dump({'id': sid, 'name': n, 'seasons': [{'s': i + 1, 'pl': s['pl'], 'eps': [{'n': e['n'], 'id': e['id'], 'd': e['d']} for e in s['eps']]}
                                                     for i, s in enumerate(seasons)]},
                  open(os.path.join(OUT, 's', sid + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
        print('%-26s %d s %4d eps %s | %s' % (n, len(seasons), ne, seasons[0]['ch'][:20], seasons[0]['t'][:60]))
    series.sort(key=lambda x: -x['v'])
    cats = [c for c in ['يُعرض الآن 2026', 'جديد 2025-2026', 'تاريخي وعثماني', 'دراما ورومانسية'] if any(x['cat'] == c for x in series)]
    json.dump({'cats': cats, 'series': series}, open(os.path.join(OUT, 'cat.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('series', len(series), 'eps', sum(x['ne'] for x in series), file=sys.stderr)


if __name__ == '__main__':
    main()
