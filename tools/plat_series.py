#!/usr/bin/env python3
"""Build vod/plat_series.json: TV series per streaming platform from public Wikidata.

{pid: [{t: tmdb_tv_id, n: english, a: arabic, y: year, i: imdb, l: lang}]}, newest first.
The app plays them through Plus+ (vidsrc tv by TMDB id, Arabic subtitles); nothing is streamed from the platforms.
"""
import csv, io, json, os, re, time, urllib.parse, urllib.request

UA = {'User-Agent': 'MTK-catalog/1.0 (rmzeasas@gmail.com)', 'Accept': 'text/csv'}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vod', 'plat_series.json')
NETS = {'netflix': ['Q907311'], 'disney': ['Q54958752'], 'apple': ['Q62446736'], 'prime': ['Q4740856'],
        'hbo': ['Q23633', 'Q65359104'], 'hulu': ['Q1630304'], 'paramount': ['Q27903045'], 'peacock': ['Q67765302'],
        'bbc': ['Q191472'], 'ch4': ['Q501070']}


def q(cos):
    sp = ('SELECT ?w ?tt ?imdb ?en ?ar ?d ?lc WHERE { VALUES ?co { %s } ?w wdt:P449 ?co ; wdt:P4983 ?tt . '
          'OPTIONAL { ?w wdt:P345 ?imdb } OPTIONAL { ?w wdt:P580 ?d } '
          'OPTIONAL { ?w wdt:P364 ?ol . ?ol wdt:P218 ?lc } '
          'OPTIONAL { ?w rdfs:label ?en FILTER(lang(?en)="en") } OPTIONAL { ?w rdfs:label ?ar FILTER(lang(?ar)="ar") } }'
          ) % ' '.join('wd:' + c for c in cos)
    u = 'https://query.wikidata.org/sparql?' + urllib.parse.urlencode({'query': sp})
    for i in range(4):
        try:
            return list(csv.DictReader(io.StringIO(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=170).read().decode('utf-8'))))
        except Exception as e:
            print('retry', i, e, flush=True)
            time.sleep(20)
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
        by = {}
        for r in rows:
            if not r['tt'].isdigit():
                continue
            w = by.setdefault(r['w'], {'t': int(r['tt']), 'n': '', 'a': '', 'y': 0, 'i': '', 'l': ''})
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
        print(pid, len(lst), 'arabic names', sum(1 for x in lst if x.get('a')), flush=True)
        time.sleep(2)
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
