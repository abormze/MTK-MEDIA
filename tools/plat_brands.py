#!/usr/bin/env python3
"""Build vod/disney.json and vod/netflix.json from public Wikidata (TMDB/IMDb ids + titles).
The app matches these against our own catalogs (akwam, Plus+, Kids VIP, MySeed); playback stays ours."""
import csv, io, json, os, re, time, urllib.parse, urllib.request
UA = {'User-Agent': 'MTK-catalog/1.0 (rmzeasas@gmail.com)', 'Accept': 'text/csv'}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vod')
DISNEY = {'Q191224': 'disney', 'Q7414': 'disney', 'Q497155': 'disney', 'Q2501552': 'nature', 'Q54958752': 'plus',
          'Q127552': 'pixar', 'Q1047410': 'animation', 'Q367466': 'marvel', 'Q242446': 'starwars',
          'Q434841': 'star', 'Q178837': 'channel', 'Q313621': 'channel', 'Q1858139': 'channel', 'Q1392453': 'channel'}
PRI = ['pixar', 'marvel', 'starwars', 'animation', 'channel', 'plus', 'nature', 'disney', 'star']
NETFLIX = {'Q907311': 'netflix'}

def q(cos, props):
    vals = ' '.join('wd:' + c for c in cos)
    sp = ('SELECT DISTINCT ?w ?co ?tm ?tt ?imdb ?en ?ar ?d WHERE { VALUES ?co { %s } ?w %s ?co . '
          'OPTIONAL { ?w wdt:P4947 ?tm } OPTIONAL { ?w wdt:P4983 ?tt } OPTIONAL { ?w wdt:P345 ?imdb } OPTIONAL { ?w wdt:P577 ?d } '
          'OPTIONAL { ?w rdfs:label ?en FILTER(lang(?en)="en") } OPTIONAL { ?w rdfs:label ?ar FILTER(lang(?ar)="ar") } }') % (vals, props)
    u = 'https://query.wikidata.org/sparql?' + urllib.parse.urlencode({'query': sp})
    for i in range(4):
        try:
            return list(csv.DictReader(io.StringIO(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=170).read().decode('utf-8'))))
        except Exception as e:
            print('retry', i, e); time.sleep(20)
    raise SystemExit('wikidata failed')

def clean(s):
    s = re.sub('[\u064B-\u065F\u0670]', '', s or '')
    s = re.sub('[أإآ]', 'ا', s).replace('ة', 'ه').replace('ى', 'ي')
    return re.sub(r'\s+', ' ', re.sub(r'[^0-9a-z\u0600-\u06FF]+', ' ', s.lower())).strip()

def build(name, cmap, props):
    rows = q(list(cmap), props)
    works = {}
    for r in rows:
        w = works.setdefault(r['w'], {'b': set(), 'tm': set(), 'tt': set(), 'im': set(), 't': set(), 'y': None})
        w['b'].add(cmap[r['co'].rsplit('/', 1)[-1]])
        if r['tm'].isdigit(): w['tm'].add(r['tm'])
        if r['tt'].isdigit(): w['tt'].add(r['tt'])
        if r['imdb'].startswith('tt'): w['im'].add(r['imdb'])
        for t in (r['en'], r['ar']):
            if t: w['t'].add(clean(t))
        m = re.match(r'(\d{4})', r['d'] or '')
        if m: w['y'] = min(w['y'] or 9999, int(m.group(1)))
    out = {'updated_at': int(time.time()), 'works': len(works), 'tmdb_m': {}, 'tmdb_t': {}, 'imdb': {}, 'by_title': {}}
    for w in works.values():
        b = next((p for p in PRI if p in w['b']), None) or sorted(w['b'])[0]
        for i in w['tm']: out['tmdb_m'][i] = b
        for i in w['tt']: out['tmdb_t'][i] = b
        for i in w['im']: out['imdb'][i] = b
        for t in w['t']:
            if len(t.replace(' ', '')) >= 4:
                out['by_title'][t] = [b, w['y'] or 0, int(min(w['tm'], key=int)) if w['tm'] else 0, int(min(w['tt'], key=int)) if w['tt'] else 0]
    json.dump(out, open(os.path.join(OUT, name + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print(name, 'works', len(works), 'tmdb_m', len(out['tmdb_m']), 'tmdb_t', len(out['tmdb_t']), 'imdb', len(out['imdb']), 'titles', len(out['by_title']))

build('disney', DISNEY, 'wdt:P272|wdt:P750|wdt:P449')
build('netflix', NETFLIX, 'wdt:P272|wdt:P449')
