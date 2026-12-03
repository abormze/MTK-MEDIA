#!/usr/bin/env python3
"""Import classic Egyptian series (YouTube playlists from the Egyseries app, tools/egyseries_list.json) into syria/cat.json, skipping series/videos we already have."""
import json, os, sys, hashlib, datetime
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
import syria_catalog as SC

OUT = SC.OUT
CAT = 'كلاسيكيات مصرية'
TODAY = datetime.date.today().isoformat()


def main():
    items = json.load(open(os.path.join(os.path.dirname(__file__), 'egyseries_list.json'), encoding='utf-8'))
    cat = json.load(open(os.path.join(OUT, 'cat.json')))
    have = {SC.norm(x['name']).strip() for x in cat['series']}
    vids = set()
    for x in cat['series']:
        j = json.load(open(os.path.join(OUT, 's', x['id'] + '.json')))
        vids |= {e['id'] for s in j['seasons'] for e in s['eps']}
    items = [i for i in items if SC.norm(i['title']).strip() not in have]
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda i: (i, SC.eps_of(i['pl'], i['title'])[0]), items))
    json.dump(SC.cache, open(SC.CACHE, 'w'), ensure_ascii=False)
    added, miss, dup = 0, [], []
    for it, eps in res:
        name = it['title']
        if not eps or len(eps) < 3:
            miss.append(name)
            continue
        if sum(e['id'] in vids for e in eps) > len(eps) // 3:
            dup.append(name)
            continue
        vids |= {e['id'] for e in eps}
        sid = hashlib.md5(name.encode()).hexdigest()[:8]
        if CAT not in cat['cats']:
            cat['cats'].append(CAT)
        cat['series'].append({'id': sid, 'name': name, 'cat': CAT, 'ns': 1, 'ne': len(eps), 'img': eps[0]['id'],
                              'v': sum(e.get('v') or 0 for e in eps), 'live': 0, 'add': TODAY, 'co': 'مصر'})
        json.dump({'id': sid, 'name': name, 'seasons': [{'s': 1, 'pl': it['pl'], 'eps': [{'n': e['n'], 'id': e['id'], 'd': e['d']} for e in eps]}]},
                  open(os.path.join(OUT, 's', sid + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
        added += 1
    json.dump(cat, open(os.path.join(OUT, 'cat.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('added', added, 'total', len(cat['series']), 'dup-videos', dup, 'missing', len(miss), miss)


if __name__ == '__main__':
    main()
