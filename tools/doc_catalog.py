#!/usr/bin/env python3
"""MTK DOC: discover Arabic dubbed/subtitled/original documentaries on YouTube -> doc/cat.json + doc/s/<id>.json.
Incremental: keeps existing series, appends new videos to known playlists, adds new playlists, never repeats a video."""
import json, os, re, sys, hashlib, datetime, urllib.parse
from concurrent.futures import ThreadPoolExecutor
import yt_dlp

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = os.path.join(ROOT, 'doc')
CACHE = os.path.expanduser(os.environ.get('DOC_CACHE', '~/doc_cache.json'))
TODAY = datetime.date.today().strftime('%Y%m%d')
D30 = (datetime.date.today() - datetime.timedelta(days=30)).strftime('%Y%m%d')
cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}

CATS = [
    ('الحياة البرية والطبيعة', r'حيا[ةه] بري|بري[ةه]|حيوان|مفترس|افتراس|أسود|الاسود|نمر|فهد|ذئب|ذئاب|دب |الدب|قرش|قروش|حيتان|حوت|دلفين|طيور|نسر|صقر|زواحف|أفاعي|افاعي|ثعبان|تماسيح|تمساح|حشرات|نمل|نحل|قرد|غوريلا|فيل|فيلة|غاب[ةه]|غابات|أدغال|ادغال|السافانا|الطبيعة|wild|animal|nature|planet earth|الكوكب الأزرق|سافانا|القطب|البطريق|المحيط|محيطات|البحار|الشعاب|مرجان'),
    ('الفضاء والكون', r'فضاء|الكون|كواكب|كوكب|مجر[ةه]|نجوم|ثقوب سوداء|ثقب أسود|ثقب اسود|ناسا|nasa|المريخ|القمر|الشمس|الانفجار العظيم|space|universe|cosmos|galaxy|فلك'),
    ('العلوم والتكنولوجيا', r'علم|علوم|علمي|فيزياء|كيمياء|جسم الإنسان|جسم الانسان|الدماغ|الطب|طبي|أمراض|فيروس|جينات|تكنولوجيا|تقني|ذكاء اصطناعي|روبوت|اختراع|مخترع|science|technology|ديناصور|البراكين|بركان|زلازل|زلزال|الأرض|المناخ|طقس'),
    ('هندسة وصناعة عملاقة', r'هندس|عملاق|مصانع|مصنع|ميغا|mega|ناطحات|جسور|جسر|سفن|سفين[ةه]|طائرات|طائر[ةه]|سيارات|سيار[ةه]|قطار|بناء|مشاريع|engineering|machines|آلات|الات'),
    ('الحروب والعسكرية', r'حرب|حروب|الحرب|معرك[ةه]|معارك|عسكري|جيش|جيوش|أسلح[ةه]|اسلح[ةه]|سلاح|هتلر|النازي|نازي|ستالين|غواص[ةه]|دبابات|war|military|ww2|ww1|الحرب العالمي[ةه]|المخابرات|جاسوس|تجسس|kgb|cia|الموساد'),
    ('التاريخ والحضارات', r'تاريخ|تاريخي|حضار[ةه]|حضارات|إمبراطوري[ةه]|امبراطوري[ةه]|الفراعن[ةه]|فرعون|مصر القديم[ةه]|الرومان|روما|الإغريق|اليونان القديم|المغول|العثماني|عثماني|الأندلس|الاندلس|الصليبي|الخلاف[ةه]|الأمويين|العباسي|الفاطمي|المماليك|صلاح الدين|الملك|ملوك|القديم[ةه]|آثار|اثار|history|ancient|empire|أساطير|اساطير|ألغاز|الغاز|غموض|لغز'),
    ('الجريمة والتحقيقات', r'جريم[ةه]|جرائم|قاتل|قتل|سفاح|تحقيق|تحقيقات|سجن|سجون|عصاب[ةه]|مافيا|مخدرات|كارتل|كوارث جوي[ةه]|تحقيقات الكوارث|air crash|crime|محقق|اغتيال|سرق[ةه]'),
    ('شعوب ورحلات ومدن', r'رحل[ةه]|رحلات|سفر|شعوب|قبائل|قبيل[ةه]|مدن|مدين[ةه]|دول|بلاد|جزير[ةه]|جزر|صحراء|الصحراء|ثقافات|travel|عادات|أغرب|اغرب'),
    ('الاقتصاد والسياسة', r'احتلال|فلسطين|غزة|القدس|إسرائيل|اسرائيل|المقاوم|استعمار|انتخاب|دبلوماس|شاهد على العصر|ما خفي أعظم|سياسي[ةه]?|اقتصاد|اقتصادي|شرك[ةه]|شركات|مال|أموال|ثرو[ةه]|أغنى|اغنى|بنك|نفط|بترول|سياس[ةه]|سياسي|رئيس|زعيم|انقلاب|ثور[ةه]|القضي[ةه]|economy|business'),
    ('المجتمع والإنسان', r'مجتمع|إنسان|انسان|قص[ةه]|حيا[ةه]|عائل[ةه]|أطفال العالم|نساء|فقر|لاجئ|هجر[ةه]|مهاجر|رياض[ةه]|كر[ةه] القدم|طعام|أكل|مطبخ'),
]
OTHER = 'منوعات وثائقية'
DOCX = re.compile(r'وثائق|documentar|docu|ناشيونال|national geographic|nat ?geo|discovery|ديسكفري|bbc|\bdw\b|dw عربي|history|هيستوري|الجزيرة الوثائقي|أنيمال بلانيت|animal planet|سلسل[ةه] علمي', re.I)
BAD = re.compile(r'ببجي|korg|ستايلات|pubg|فري فاير|free ?fire|ماينكرافت|minecraft|فورتنايت|fortnite|بلايستيشن|gameplay|تختيم|العاب|ألعاب|لعبة|ريأكشن|reaction|اورج|أورج|كيبورد|keyboard|عزف|كرتون|انمي|أنمي|اطفال|أطفال|للأطفال|kids|cartoon|أغني[ةه]|اغني[ةه]|اناشيد|أناشيد|نشيد|قرآن|قران|تلاو[ةه]|سور[ةه] |رقي[ةه]|خطب[ةه]|درس|دروس|محاضر[ةه]|مسلسل(?!.*وثائق)|ملخص|ردة فعل|react|لعب[ةه]|تختيم|gameplay|minecraft|ماينكرافت|shorts|#short|بث مباشر|live|مباشر|تيك توك|tiktok|بودكاست|podcast|مقلب|مقالب|توقعات|أبراج|ابراج|طبخ|وصف[ةه]|asmr|تعلم|كورس|course|شرح|برج|فيلم هندي|فيلم تركي|مترجم كامل HD', re.I)
DUB = re.compile(r'مدبلج|دبلج|بالعربي|باللغ[ةه] العربي[ةه]|بالعربية|عربي HD', re.I)
SUB = re.compile(r'مترجم|ترجم[ةه]|subtitle|sub ', re.I)
AR = re.compile('[\u0600-\u06FF]')

TOPICS = ['حياة برية', 'الحيوانات المفترسة', 'عالم الحيوان', 'أفريقيا البرية', 'الحيوانات', 'المحيطات', 'البحار والأسماك', 'الطيور', 'الأفاعي والزواحف', 'الأسود', 'أسماك القرش', 'الحشرات', 'الطبيعة', 'القطب الشمالي',
          'الفضاء', 'الكون', 'الكواكب', 'الثقوب السوداء', 'علمي', 'جسم الإنسان', 'الديناصورات', 'البراكين', 'الأرض', 'التكنولوجيا', 'الطب', 'الذكاء الاصطناعي',
          'هندسة عملاقة', 'مصانع عملاقة', 'مشاريع عملاقة', 'الطائرات', 'السفن', 'السيارات', 'القطارات',
          'الحرب العالمية الثانية', 'الحرب العالمية الأولى', 'عسكري', 'الأسلحة', 'المعارك', 'هتلر', 'الحرب الباردة', 'المخابرات والجواسيس',
          'تاريخ', 'الحضارات القديمة', 'الفراعنة', 'مصر القديمة', 'الإمبراطورية الرومانية', 'الدولة العثمانية', 'التاريخ الإسلامي', 'الأندلس', 'الحروب الصليبية', 'المغول', 'الألغاز', 'الآثار',
          'جريمة', 'تحقيقات الكوارث الجوية', 'السجون', 'المافيا', 'تحقيق',
          'رحلات', 'الشعوب والقبائل', 'المدن', 'الصحراء', 'الجزر',
          'اقتصادي', 'الشركات', 'سياسي', 'الثورات', 'كرة القدم']
BRANDS = ['ناشيونال جيوغرافيك أبوظبي', 'ناشيونال جيوغرافيك مدبلج', 'ديسكفري مدبلج', 'BBC مترجم', 'BBC عربي وثائقي', 'DW وثائقية', 'الجزيرة الوثائقية', 'وثائقيات الشرق', 'العربية وثائقيات',
          'سكاي نيوز عربية وثائقي', 'History مدبلج', 'نتفليكس مترجم', 'Animal Planet مدبلج', 'قناة المجد الوثائقية', 'وثائقيات مدبلجة', 'وثائقيات مترجمة', 'سلسلة وثائقية مدبلجة', 'سلسلة وثائقية مترجمة',
          'سلسلة وثائقية', 'أفلام وثائقية', 'برنامج وثائقي', 'وثائقي كامل', 'أفضل الوثائقيات', 'documentary arabic', 'arabic documentary dubbed']
# trusted channels: None = every playlist is documentary, regex = only matching program playlists
CHANNELS = [
    ('@aljazeeradocumentary', None), ('@aljazeera360', None), ('@asharqdiscovery', None), ('@asharqdoc', None),
    ('channel/UCfiwzLy-8yKzIbsmZTzxDgw', r'شاهد على العصر|القصة الكاملة|ملف خاص|المنشقون|صناع الرئيس|الطريق 66|مصر الثورة|ما خفي أعظم|المسافة صفر|الصندوق الأسود|تحت المجهر|تحقيق|وثائقي|التحليل العسكري|محاولة فهم|للقصة بقية|أرشيفهم'),
    ('@AlMayadeenTV', r'الأسطورة|حكايات البداية|درابين العراق|مدن على المتوسط|الماضي الحاضر|أيام زمان|البحارة|تقليد وعادة|بصمة مفكر|غير مألوف|ما القصة|وثائقي|ولاد البلد|كنت جديرا|الميادين وثائقي|حكاية'),
]
NOCH = re.compile(r'مطبخ|شيف|طبخ|دايت|تجميل|هدايا المشاهير|كاش كاب|Test Drive|الناقد|PROMO|الأكثر مشاهدة', re.I)
BRANDS += ['ما خفي أعظم', 'المسافة صفر الجزيرة', 'الصندوق الأسود الجزيرة', 'الجزيرة تحقيقات', 'تحت المجهر الجزيرة', 'الميادين وثائقي', 'وثائقي سياسي',
           'أفلام وثائقية سياسية', 'وثائقي فلسطين', 'الشرق ديسكفري', 'Discovery الشرق', 'الشرق الوثائقية', 'الجزيرة 360']
PLQ = [f'وثائقي {t} {s}'.strip() for t in TOPICS for s in ('مدبلج', 'مترجم', '')] + [f'سلسلة وثائقية {t}' for t in TOPICS] + BRANDS
VQ = [f'وثائقي {t} {s}'.strip() for t in TOPICS for s in ('مدبلج', 'مترجم')] + BRANDS


def ydl(url, end=None):
    k = url + '|' + str(end)
    if k in cache:
        return cache[k]
    o = {'extract_flat': True, 'quiet': True, 'no_warnings': True, 'skip_download': True,
         'extractor_args': {'youtube': {'lang': ['ar']}}, 'http_headers': {'Accept-Language': 'ar'}}
    if end:
        o['playlistend'] = end
    try:
        with yt_dlp.YoutubeDL(o) as y:
            d = y.extract_info(url, download=False)
        r = {'title': d.get('title'), 'ch': d.get('channel') or d.get('uploader'), 'desc': (d.get('description') or '')[:300],
             'entries': [{'id': e.get('id'), 't': e.get('title'), 'd': int(e.get('duration') or 0), 'v': int(e.get('view_count') or 0),
                          'ch': e.get('channel') or e.get('uploader'), 'n': e.get('playlist_count')} for e in d.get('entries') or []]}
    except Exception as ex:
        r = {'err': str(ex)[:200], 'entries': []}
    cache[k] = r
    return r


def search(q, sp, n):
    return ydl('https://www.youtube.com/results?sp=' + sp + '&search_query=' + urllib.parse.quote(q), n)['entries']


def classify(text):
    best, bs = OTHER, 0
    for c, rx in CATS:
        s = len(re.findall(rx, text, re.I))
        if s > bs:
            best, bs = c, s
    return best


def lang(text):
    return 'مدبلج' if DUB.search(text) else 'مترجم' if SUB.search(text) else 'عربي'


CLEAN = re.compile(r'\s*(\||｜|-\s*(?:الحلق[ةه]|ح)\s*\d+|#\S+).*$')


def clean(t):
    t = re.sub(r'[\U0001F000-\U0001FFFF\u2600-\u27BF]', '', t or '')
    t = re.sub(r'\b(HD|4K|FHD|1080p?)\b', '', t, flags=re.I)
    return re.sub(r'\s+', ' ', t).strip(' -|:،.')


def good_video(e, mind=480, tr=False):
    t = e.get('t') or ''
    return e.get('id') and t and not re.match(r'\[(Private|Deleted)', t) and (e['d'] >= mind or (tr and not e['d'])) and AR.search(t) and not BAD.search(t)


def eval_pl(pl, t0, ch0, tr=False):
    d = ydl('https://www.youtube.com/playlist?list=' + pl)
    ents = d['entries']
    if not ents:
        return None
    t = d.get('title') or t0 or ''
    ch = d.get('ch') or ch0 or ''
    if BAD.search(t) or not AR.search(t):
        return None
    good = [e for e in ents if good_video(e, tr=tr)]
    if len(good) < 2 or len(good) < len(ents) * .5 or max(.5, len(ents) * .2) <= sum(1 for e in ents if BAD.search(e.get('t') or '')):
        return None
    blob = ' '.join([t] * 5 + [ch] + [e['t'] for e in good[:30]])
    if not (tr or DOCX.search(t) or DOCX.search(ch) or sum(1 for e in good if DOCX.search(e['t'])) >= len(good) * .3):
        return None
    return {'pl': pl, 't': t, 'ch': ch, 'eps': good[:400], 'cat': classify(blob), 'lg': lang(blob)}


def name_of(t):
    n = clean(t)
    n = re.sub(r'^(قائم[ةه] تشغيل|playlist)\s*[:\-]?\s*', '', n, flags=re.I)
    return n[:70] or t[:70]


def main():
    os.makedirs(os.path.join(OUT, 's'), exist_ok=True)
    cp = os.path.join(OUT, 'cat.json')
    cat = json.load(open(cp)) if os.path.exists(cp) else {'cats': [], 'series': []}
    ser = {x['id']: x for x in cat['series']}
    sj = {i: json.load(open(os.path.join(OUT, 's', i + '.json'))) for i in ser}
    vids = set()
    for i, j in sj.items():
        for se in j['seasons']:
            k = [e for e in se['eps'] if not (e['id'] in vids or vids.add(e['id']))]
            if len(k) != len(se['eps']):
                for n, e in enumerate(k):
                    e['n'] = n + 1
                se['eps'] = k
        ser[i]['ne'] = sum(len(se['eps']) for se in j['seasons'])
    known = {s['pl']: i for i, j in sj.items() for s in j['seasons'] if s.get('pl')}
    names = {re.sub(r'\W+', '', x['name']).lower() for x in ser.values()}
    stp = os.path.join(OUT, 'state.json')
    seen = set(json.load(open(stp)).get('seen', [])) if os.path.exists(stp) else set()

    with ThreadPoolExecutor(10) as ex:
        pr = list(ex.map(lambda q: search(q, 'EgIQAw%253D%253D', 40), PLQ))
        vr = list(ex.map(lambda q: search(q, 'EgIYAg%253D%253D', 40), VQ))
    json.dump(cache, open(CACHE, 'w'), ensure_ascii=False)
    cands = {}
    for r in pr:
        for e in r:
            if e.get('id') and e['id'] not in cands and e['id'] not in seen and e['id'] not in known:
                cands[e['id']] = (e.get('t') or '', e.get('ch') or '')
    trusted = set()
    for u, rx in CHANNELS:
        d = ydl('https://www.youtube.com/' + u + '/playlists')
        for e in d['entries']:
            t = e.get('t') or ''
            if e.get('id') and e['id'] not in known and not NOCH.search(t) and not BAD.search(t) and (rx is None or re.search(rx, t)):
                cands[e['id']] = (t, d.get('ch') or ''); trusted.add(e['id'])
        if rx is None:
            for e in ydl('https://www.youtube.com/' + u + '/videos', 300)['entries']:
                e['ch'] = e.get('ch') or d.get('ch') or ''
                e['tr'] = 1
                vr.append([e])
    print('playlist candidates', len(cands), 'trusted', len(trusted), file=sys.stderr)
    # refresh known playlists + evaluate new ones
    with ThreadPoolExecutor(10) as ex:
        res = list(ex.map(lambda kv: (kv[0], eval_pl(kv[0], *kv[1], kv[0] in trusted)), cands.items()))
        kres = list(ex.map(lambda pl: (pl, ydl('https://www.youtube.com/playlist?list=' + pl)), [p for p in known if p not in cands]))
    json.dump(cache, open(CACHE, 'w'), ensure_ascii=False)
    newep = 0
    allpl = {pl: r for pl, r in res if r}
    for pl, d in kres:
        good = [e for e in d['entries'] if good_video(e)]
        allpl[pl] = {'pl': pl, 'eps': good, 'known': 1}
    for pl, i in known.items():
        r = allpl.get(pl)
        if not r:
            continue
        se = next(s for s in sj[i]['seasons'] if s.get('pl') == pl)
        mx = max([e['n'] for e in se['eps']] or [0])
        for e in r['eps']:
            if e['id'] not in vids:
                mx += 1; vids.add(e['id']); newep += 1
                se['eps'].append({'n': mx, 'id': e['id'], 'd': e['d'], 't': clean(e['t'])})
                ser[i]['ne'] = sum(len(s['eps']) for s in sj[i]['seasons']); ser[i]['up'] = TODAY
    added = 0
    for pl, r in sorted(((p, r) for p, r in allpl.items() if p not in known and not r.get('known')), key=lambda x: -sum(e['v'] for e in x[1]['eps'])):
        u = set()
        eps = [e for e in r['eps'] if e['id'] not in vids and not (e['id'] in u or u.add(e['id']))]
        if len(eps) < 2 or len(eps) < len(r['eps']) * .6:
            continue
        name = name_of(r['t'])
        nk = re.sub(r'\W+', '', name).lower()
        if nk in names:
            name = name + ' - ' + (r['ch'] or '')[:24]
            nk = re.sub(r'\W+', '', name).lower()
            if nk in names:
                continue
        names.add(nk)
        i = hashlib.md5(pl.encode()).hexdigest()[:8]
        vids |= {e['id'] for e in eps}
        sj[i] = {'id': i, 'name': name, 'ch': r['ch'], 'seasons': [{'s': 1, 'pl': pl, 'eps': [{'n': k + 1, 'id': e['id'], 'd': e['d'], 't': clean(e['t'])} for k, e in enumerate(eps)]}]}
        ser[i] = {'id': i, 'name': name, 'cat': r['cat'], 'lg': r['lg'], 'ch': r['ch'], 'ns': 1, 'ne': len(eps), 'img': eps[0]['id'],
                  'v': sum(e['v'] for e in eps), 'add': TODAY, 'u': 'حلقة'}
        added += 1
    # standalone documentary films -> per category/language collections
    films = {}
    for r in vr:
        for e in r:
            if good_video(e, 1200, e.get('tr')) and e['id'] not in vids and not NOCH.search(e.get('t') or '') and (e.get('tr') or DOCX.search((e['t'] or '') + ' ' + (e.get('ch') or ''))):
                films.setdefault(e['id'], e)
    fadd = 0
    for e in sorted(films.values(), key=lambda e: -e['v']):
        c, lg = classify(e['t']), lang(e['t'])
        i = hashlib.md5(('films|' + c + '|' + lg).encode()).hexdigest()[:8]
        if i not in sj:
            nm = 'أفلام وثائقية ' + ({'مدبلج': 'مدبلجة', 'مترجم': 'مترجمة'}.get(lg, 'عربية')) + ': ' + c
            sj[i] = {'id': i, 'name': nm, 'seasons': [{'s': 1, 'eps': []}]}
            ser[i] = {'id': i, 'name': nm, 'cat': c, 'lg': lg, 'ns': 1, 'ne': 0, 'img': e['id'], 'v': 0, 'add': TODAY, 'u': 'فيلم', 'col': 1}
        se = sj[i]['seasons'][0]
        if len(se['eps']) >= 800:
            continue
        se['eps'].append({'n': len(se['eps']) + 1, 'id': e['id'], 'd': e['d'], 't': clean(e['t']), 'ch': e.get('ch') or ''})
        vids.add(e['id']); fadd += 1
        ser[i]['ne'] = len(se['eps']); ser[i]['v'] += e['v']
    for i in list(ser):
        if ser[i]['ne'] < 2:
            del ser[i]; del sj[i]
    for i in [i for i, x in ser.items() if not x.get('col')]:
        eps = sj[i]['seasons'][0]['eps']
        if BAD.search(ser[i]['name']) or max(.5, len(eps) * .2) <= sum(1 for e in eps if BAD.search(e.get('t', ''))):
            seen.update(se['pl'] for se in sj[i]['seasons'] if se.get('pl'))
            del ser[i]; del sj[i]
    for i, x in ser.items():
        if not x.get('col'):
            eps = sj[i]['seasons'][0]['eps']
            x['cat'] = classify(' '.join([x['name']] * 5 + [x.get('ch') or ''] + [e.get('t', '') for e in eps[:30]]))
    order = [c for c, _ in CATS] + [OTHER]
    cat['cats'] = [c for c in order if any(x['cat'] == c for x in ser.values())]
    cat['series'] = list(ser.values()); cat['d30'] = D30
    for i, j in sj.items():
        json.dump(j, open(os.path.join(OUT, 's', i + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump(cat, open(cp, 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump({'seen': sorted(seen | set(cands))}, open(stp, 'w'), separators=(',', ':'))
    print('series %d (+%d playlists, +%d films, +%d eps on known) videos %d' % (len(ser), added, fadd, newep, len(vids)), file=sys.stderr)
    from collections import Counter
    print(Counter(x['cat'] for x in ser.values()), Counter(x['lg'] for x in ser.values()), file=sys.stderr)


if __name__ == '__main__':
    main()
