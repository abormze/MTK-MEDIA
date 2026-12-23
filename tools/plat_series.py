#!/usr/bin/env python3
"""Build vod/plat_series.json: TV series per streaming platform from public Wikidata.

{pid: [{t: tmdb_tv_id, n: english, a: arabic, y: year, i: imdb, l: lang, v: wikipedia sitelinks (popularity), g: [genre codes]}]}, newest first.
The app plays them through Plus+ (vidsrc tv by TMDB id, Arabic subtitles); nothing is streamed from the platforms.
"""
import concurrent.futures, csv, io, json, os, re, time, urllib.parse, urllib.request

UA = {'User-Agent': 'MTK-catalog/1.0 (rmzeasas@gmail.com)', 'Accept': 'text/csv'}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vod', 'plat_series.json')
NETS = {'netflix': ['Q907311'], 'disney': ['Q54958752'], 'apple': ['Q62446736'], 'prime': ['Q4740856'],
        'hbo': ['Q23633', 'Q65359104'], 'hulu': ['Q1630304'], 'paramount': ['Q27903045'], 'peacock': ['Q67765302'],
        'bbc': ['Q191472'], 'ch4': ['Q501070']}
GENRES = [
    ('sport', r'sport|football|soccer|basketball|baseball|tennis|golf|boxing|wrestling|cricket|rugby|olympic|formula one|motorsport|racing|athlet|mixed martial'),
    ('crime', r'crime|criminal|police|detective|legal drama|procedural|murder|gangster|heist|mafia'),
    ('thriller', r'thriller|mystery|espionage|spy|suspense|conspiracy'),
    ('action', r'action|adventure|superhero|war |war$|military|western|martial arts'),
    ('scifi', r'science fiction|fantasy|dystopia|apocalyptic|alternate history|speculative|supernatural|paranormal|time travel'),
    ('horror', r'horror|zombie|vampire'),
    ('comedy', r'comedy|sitcom|satir|stand-up|mockumentary|parody|sketch'),
    ('romance', r'romance|romantic|telenovela|soap opera|teen drama'),
    ('drama', r'drama'),
    ('doc', r'documentar|docu|nature|true crime|biograph|history'),
    ('reality', r'reality|game show|talent show|cooking|dating|panel game|talk show|competition'),
    ('kids', r"children|family|preschool|youth|animated|animation|cartoon"),
    ('anime', r'anime'),
]
GRE = [(c, re.compile(r, re.I)) for c, r in GENRES]


def sparql(sp):
    u = 'https://query.wikidata.org/sparql?' + urllib.parse.urlencode({'query': sp})
    for i in range(4):
        try:
            return list(csv.DictReader(io.StringIO(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=170).read().decode('utf-8'))))
        except Exception as e:
            print('retry', i, e, flush=True)
            time.sleep(20)
    return None


def genres(cos):
    rows = sparql(('SELECT ?w ?gl WHERE { VALUES ?co { %s } ?w wdt:P449 ?co ; wdt:P4983 ?tt . '
                   '{ ?w wdt:P136 ?g } UNION { ?w wdt:P921 ?g } ?g rdfs:label ?gl FILTER(lang(?gl)="en") }')
                  % ' '.join('wd:' + c for c in cos)) or []
    out = {}
    for r in rows:
        out.setdefault(r['w'], set()).update(c for c, rx in GRE if rx.search(r['gl']))
    return out


def q(cos):
    sp = ('SELECT ?w ?tt ?imdb ?en ?ar ?d ?lc ?sl WHERE { VALUES ?co { %s } ?w wdt:P449 ?co ; wdt:P4983 ?tt ; wikibase:sitelinks ?sl . '
          'OPTIONAL { ?w wdt:P345 ?imdb } OPTIONAL { ?w wdt:P580 ?d } '
          'OPTIONAL { ?w wdt:P364 ?ol . ?ol wdt:P218 ?lc } '
          'OPTIONAL { ?w rdfs:label ?en FILTER(lang(?en)="en") } OPTIONAL { ?w rdfs:label ?ar FILTER(lang(?ar)="ar") } }'
          ) % ' '.join('wd:' + c for c in cos)
    return sparql(sp)
PLUS = 'https://panel.greentv.uk/api/v1/vidsrc/tv/%d?lang=ar'


def has_eps(t):
    for i in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(PLUS % t, headers={'User-Agent': 'Mozilla/5.0'}), timeout=40)
            return bool(json.loads(r.read()).get('episodes'))
        except Exception:
            time.sleep(2)
    return None


def main():
    try:
        old = json.load(open(OUT, encoding='utf-8'))
    except Exception:
        old = {}
    out = {}
    for pid, cos in NETS.items():
        rows = q(cos)
        if rows is None:
            out[pid] = old.get(pid, [])
            continue
        gm = genres(cos)
        by = {}
        for r in rows:
            if not r['tt'].isdigit():
                continue
            w = by.setdefault(r['w'], {'t': int(r['tt']), 'n': '', 'a': '', 'y': 0, 'i': '', 'l': '',
                                       'v': int(r['sl'] or 0), 'g': sorted(gm.get(r['w'], ()), key=[c for c, _ in GENRES].index)})
            w['t'] = min(w['t'], int(r['tt']))
            w['n'] = w['n'] or r['en']
            w['a'] = w['a'] or r['ar']
            w['i'] = w['i'] or (r['imdb'] if r['imdb'].startswith('tt') else '')
            w['l'] = w['l'] or r['lc']
            m = re.match(r'(\d{4})', r['d'] or '')
            if m:
                w['y'] = min(w['y'] or 9999, int(m.group(1)))
        seen, lst = set(), []
        for w in sorted(by.values(), key=lambda w: -w['y']):
            if w['t'] in seen or not (w['n'] or w['a']):
                continue
            seen.add(w['t'])
            lst.append({k: v for k, v in w.items() if v})
        if len(lst) < len(old.get(pid, [])) * 0.7:
            lst = old[pid]
        out[pid] = lst
        print(pid, len(lst), 'arabic names', sum(1 for x in lst if x.get('a')), 'with genre', sum(1 for x in lst if x.get('g')), flush=True)
        time.sleep(2)
    ok = set(old.get('_ok', []))
    todo = sorted({x['t'] for k, v in out.items() for x in v} - ok)
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        res = dict(zip(todo, ex.map(has_eps, todo)))
    ok |= {t for t, r in res.items() if r}
    bad = {t for t, r in res.items() if r is False}
    print('Plus+ check', len(todo), 'ok', sum(1 for r in res.values() if r), 'no episodes', len(bad),
          'errors', sum(1 for r in res.values() if r is None), flush=True)
    for k in list(out):
        out[k] = [x for x in out[k] if x['t'] not in bad]
        print(k, len(out[k]), flush=True)
    out['_ok'] = sorted(ok & {x['t'] for v in out.values() for x in v})
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
