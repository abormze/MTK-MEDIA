#!/usr/bin/env python3
"""Build wadi/cat.json from the YouTube playlist (yt-dlp flat)."""
import json, os, re, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PL = 'https://www.youtube.com/playlist?list=PL4ha-uMxOWdJ-qVDY31pvSQQrnnvoy0E4'
src = sys.argv[1] if len(sys.argv) > 1 else None
d = json.load(open(src)) if src else json.loads(subprocess.check_output(['yt-dlp', '--flat-playlist', '-J', PL]))
eps = {}
for x in d['entries']:
    m = re.search(r'الحلق[ةه]?\s*(\d+)', x.get('title') or '')
    if not m or not x.get('id') or (x.get('availability') not in (None, 'public', 'unlisted')): continue
    n = int(m.group(1))
    if n in eps: continue
    eps[n] = {'n': n, 'id': x['id'], 'd': int(x.get('duration') or 0), 'v': int(x.get('view_count') or 0)}
P1 = 'https://www.youtube.com/playlist?list=PLJe-lSTzKPxDH-EOC8iDlwLzOOmB7FyxF'
tr = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
d1 = json.loads(subprocess.check_output(['yt-dlp', '--flat-playlist', '-J', P1]))
e1 = {}
for x in d1['entries']:
    m = re.search(r'الحلق[ةه]?\s*(\d+)', (x.get('title') or '').translate(tr))
    if m and x.get('id') and int(m.group(1)) not in e1:
        k = int(m.group(1)); e1[k] = {'n': 1000 + k, 'm': k, 'p': 'وادي الذئاب', 'id': x['id'], 'd': int(x.get('duration') or 0), 'v': int(x.get('view_count') or 0)}
for e in eps.values(): e['p'] = 'وادي الذئاب الكمين'
out = {'title': 'وادي الذئاب', 'eps': [e1[k] for k in sorted(e1)] + [eps[k] for k in sorted(eps)]}
json.dump(out, open(os.path.join(R, 'wadi/cat.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print(len(out['eps']), 'episodes; missing', sorted(set(range(1, max(eps) + 1)) - set(eps)))
