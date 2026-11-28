#!/usr/bin/env python3
"""Discover Arabic-dubbed Turkish series playlists on YouTube -> ~/turk_disc.json"""
import json, os, re, sys, urllib.parse
from concurrent.futures import ThreadPoolExecutor
import yt_dlp

OUT = os.path.expanduser(os.environ.get('OUT', '~/turk_disc.json'))
DUB = re.compile(r'مدبلج|dubbed|دبلجة', re.I)
P = ['مسلسل تركي مدبلج', 'دراما تركية مدبلجة', 'مسلسل مدبلج بالعربية', 'arabic dubbed turkish series', 'مسلسلات تركية مدبلجة',
     'مسلسل تركي مدبلج للعربية', 'مسلسل تاريخي تركي مدبلج']
S = ['', 'الحلقات كاملة', 'جميع الحلقات', '2026', '2025', '2024', '2023', '2022', '2021', '2020', '2019', '2018', '2017', '2016',
     '2015', '2013', '2010', 'رومانسي', 'تاريخي', 'عائلي', 'اكشن', 'كوميدي', 'الموسم الأول', 'الموسم الثاني', 'الموسم الثالث',
     'حلقات طويلة', 'بجودة عالية', 'full hd', 'mbc', 'شاهد', 'osn', 'حب', 'انتقام', 'عشق', 'جريمة', 'مافيا', 'عثماني', 'قديم',
     'جديد', 'صيفي', 'دراما', 'نجوم', 'قصير', 'ستار تايمز', 'روتانا', 'دبي', 'ابوظبي', 'القاهرة والناس']
SEEDS = [l.strip() for l in open(os.path.join(os.path.dirname(__file__), os.environ.get('SEED', 'turkish_seed.txt')), encoding='utf-8') if l.strip()] \
    if os.path.exists(os.path.join(os.path.dirname(__file__), os.environ.get('SEED', 'turkish_seed.txt'))) else []


def flat(url, end=None):
    o = {'extract_flat': True, 'quiet': True, 'no_warnings': True, 'skip_download': True}
    if end: o['playlistend'] = end
    try:
        with yt_dlp.YoutubeDL(o) as y:
            return y.extract_info(url, download=False).get('entries') or []
    except Exception:
        return []


def search(q, n=40):
    return flat('https://www.youtube.com/results?sp=EgIQAw%253D%253D&search_query=' + urllib.parse.quote(q), n)


found = {}


def add(e, src):
    pid = e.get('id'); t = e.get('title') or ''
    if not pid or not pid.startswith(('PL', 'UU', 'OL')) and len(pid) < 20: return
    found.setdefault(pid, {'t': t, 'ch': e.get('channel') or e.get('uploader') or '',
                           'cu': e.get('channel_url') or e.get('uploader_url') or '', 'src': src})


qs = ([] if os.environ.get('SEED') else [p + ' ' + s for p in P for s in S]) + [x + ' مدبلج' for x in SEEDS] + [x + ' مدبلج الحلقات كاملة' for x in SEEDS]
with ThreadPoolExecutor(8) as ex:
    for q, r in zip(qs, ex.map(search, qs)):
        for e in r: add(e, 'q')
print('search playlists', len(found), file=sys.stderr)
chs = {}
for v in found.values():
    if DUB.search(v['t']) and v['cu']:
        chs[v['cu']] = chs.get(v['cu'], 0) + 1
top = [c for c, n in chs.items() if n >= 2]
print('channels', len(top), file=sys.stderr)
with ThreadPoolExecutor(8) as ex:
    for c, r in zip(top, ex.map(lambda c: flat(c.rstrip('/') + '/playlists'), top)):
        for e in r:
            e.setdefault('channel_url', c); add(e, 'ch')
dub = {k: v for k, v in found.items() if DUB.search(v['t'])}
print('total', len(found), 'dubbed', len(dub), file=sys.stderr)
json.dump(dub, open(OUT, 'w'), ensure_ascii=False)
