#!/usr/bin/env python3
"""Merge Egyptian/Syrian new + Lebanese/Jordanian/Palestinian series (tools/arab_seed.txt) into syria/cat.json."""
import json, os, re, sys, hashlib
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
import syria_catalog as SC

OUT = SC.OUT
COUNTRY = {'مصري': 'مصر', 'سوري': 'سوريا', 'لبناني': 'لبنان', 'أردني': 'الأردن', 'فلسطيني': 'فلسطين'}


def load():
    cat, out = None, []
    for ln in open(os.path.join(os.path.dirname(__file__), 'arab_seed.txt'), encoding='utf-8'):
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith('#'):
            cat = ln[1:]
            continue
        out.append((cat, ln, 1))
    return out


def seasons_for(item):
    cat, name, _ = item
    first = SC.pick(name, 1, 1) or SC.pick(name, 1, 1, True)
    if not first:
        return cat, name, []
    ss = [first]
    for s in range(2, 8):
        x = SC.pick(name, s, 8)
        if not x or any(e['id'] in {y['id'] for z in ss for y in z['eps']} for e in x['eps'][:3]):
            break
        ss.append(x)
    return cat, name, ss


def main():
    items = load()
    cat = json.load(open(os.path.join(OUT, 'cat.json')))
    have = {SC.norm(x['name']).strip() for x in cat['series']}
    vids = set()
    for x in cat['series']:
        j = json.load(open(os.path.join(OUT, 's', x['id'] + '.json')))
        vids |= {e['id'] for s in j['seasons'] for e in s['eps']}
    items = [i for i in items if SC.norm(i[1]).strip() not in have]
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(seasons_for, items))
    json.dump(SC.cache, open(SC.CACHE, 'w'), ensure_ascii=False)
    added, miss = 0, []
    for c, name, ss in res:
        ss = [s for s in ss if not any(e['id'] in vids for e in s['eps'])]
        if not ss or sum(len(s['eps']) for s in ss) < 8:
            miss.append(name)
            continue
        for s in ss:
            vids |= {e['id'] for e in s['eps']}
        sid = hashlib.md5(name.encode()).hexdigest()[:8]
        if c not in cat['cats']:
            cat['cats'].append(c)
        cat['series'].append({'id': sid, 'name': name, 'cat': c, 'ns': len(ss), 'ne': sum(len(s['eps']) for s in ss),
                              'img': ss[0]['eps'][0]['id'], 'v': sum(e.get('v') or 0 for s in ss for e in s['eps']),
                              'co': COUNTRY.get(c.split()[0], '')})
        json.dump({'id': sid, 'name': name, 'seasons': [{'s': i + 1, 'pl': s['pl'], 'eps': [{'n': e['n'], 'id': e['id'], 'd': e['d']} for e in s['eps']]}
                                                        for i, s in enumerate(ss)]},
                  open(os.path.join(OUT, 's', sid + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
        added += 1
        print('%-26s %-18s %d s %3d eps %s | %s' % (name, c, len(ss), sum(len(s['eps']) for s in ss), ss[0]['ch'], ss[0]['t'][:60]))
    json.dump(cat, open(os.path.join(OUT, 'cat.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('added', added, 'total', len(cat['series']), 'missing', len(miss), miss)


if __name__ == '__main__':
    main()
