#!/usr/bin/env python3
"""Play-test Plus+ titles shown on TV GREEN platform pages; writes vod/plat_play.json.

{"tv:<tmdb>": "vf"|"vl", "movie:<tmdb>": ..., "_bad": {key: unix_time}}
A title is listed only if a real browser gets a video stream (.m3u8/.mp4) from VidFast ("vf") or VidLink ("vl").
Needs a headed Chrome (run under xvfb-run on servers); headless gets no streams from these players.
Usage: plat_verify.py [--budget SECONDS] [--extra keys.json]
"""
import argparse, asyncio, json, os, re, time, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vod')
OUT = os.path.join(ROOT, 'plat_play.json')
API = 'https://panel.greentv.uk/api/v1/vidsrc/'
MEDIA = re.compile(r'\.(m3u8|mp4)(\?|$)', re.I)
RETRY_BAD = 3 * 86400


def get(u):
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'})
    return json.loads(urllib.request.urlopen(req, timeout=40).read())


def candidates(extra):
    keys = []
    try:
        for k, v in json.load(open(os.path.join(ROOT, 'plat_series.json'), encoding='utf-8')).items():
            if not k.startswith('_'):
                keys += ['tv:%d' % x['t'] for x in v]
    except Exception as e:
        print('plat_series', e)
    try:
        c = get(API + 'catalog?lang=ar')
        keys += ['movie:%s' % x['tmdb_id'] for x in c.get('movies', []) if x.get('tmdb_id')]
        keys += ['tv:%s' % x['tmdb_id'] for x in c.get('series', []) if x.get('tmdb_id')]
    except Exception as e:
        print('catalog', e)
    if extra:
        keys += json.load(open(extra))
    return list(dict.fromkeys(keys))


def servers(key):
    kind, tid = key.split(':')
    if kind == 'tv':
        eps = get(API + 'tv/%s?lang=ar' % tid).get('episodes') or []
        if not eps:
            return []
        d = get(API + 'play?type=tv&id=%s&s=%s&e=%s&lang=ar' % (tid, eps[0]['season'], eps[0]['episode']))
    else:
        d = get(API + 'play?type=movie&id=%s&lang=ar' % tid)
    by = {s['id']: s['url'] for s in d.get('servers') or []}
    return [(n, by[i]) for n, i in (('vf', 'vidfast'), ('vl', 'vidlink')) if i in by]


async def probe(browser, url, wait):
    ctx = await browser.new_context(viewport={'width': 960, 'height': 540})
    hit = asyncio.Event()
    page = await ctx.new_page()
    page.on('request', lambda r: hit.set() if MEDIA.search(r.url) else None)
    await ctx.route(re.compile(r'\.(png|jpe?g|webp|gif|woff2?|ttf)(\?|$)', re.I), lambda r: r.abort())
    try:
        try:
            await page.goto(url, timeout=25000, wait_until='commit')
        except Exception:
            pass
        try:
            await asyncio.wait_for(hit.wait(), wait)
        except asyncio.TimeoutError:
            pass
        return hit.is_set()
    finally:
        await ctx.close()


def merge(out, files):
    try:
        res = json.load(open(out))
    except Exception:
        res = {}
    bad = res.pop('_bad', {})
    for f in files:
        try:
            d = json.load(open(f))
        except Exception as e:
            print('skip', f, e)
            continue
        for k, v in d.pop('_bad', {}).items():
            if k not in res and v > bad.get(k, 0):
                bad[k] = v
        res.update(d)
    for k in res:
        bad.pop(k, None)
    json.dump(dict(res, _bad=bad), open(out, 'w'), separators=(',', ':'))
    print('merged ok', len(res), 'bad', len(bad))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget', type=int, default=0)
    ap.add_argument('--extra')
    ap.add_argument('--workers', type=int, default=10)
    ap.add_argument('--shard', default='0/1', help='i/n: test every n-th candidate starting at i')
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--recheck-bad', action='store_true', help='only re-test titles that failed before')
    ap.add_argument('--wait', type=int, default=14, help='seconds to wait for a stream per server')
    ap.add_argument('--merge', nargs='*', help='merge these result files into --out and exit')
    a = ap.parse_args()
    if a.merge is not None:
        return merge(a.out, a.merge)
    from playwright.async_api import async_playwright
    try:
        res = json.load(open(OUT))
    except Exception:
        res = {}
    bad = res.pop('_bad', {})
    now = time.time()
    si, sn = map(int, a.shard.split('/'))
    if a.recheck_bad:
        todo = sorted(bad)[si::sn]
    else:
        todo = [k for k in candidates(a.extra) if k not in res and now - bad.get(k, 0) > RETRY_BAD][si::sn]
    print('candidates to test', len(todo), 'already ok', len(res), flush=True)
    t0, q, done = time.time(), asyncio.Queue(), [0]
    for k in todo:
        q.put_nowait(k)

    def save():
        json.dump(dict(res, _bad=bad), open(a.out, 'w'), separators=(',', ':'))

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, channel=os.environ.get('CHROME_CHANNEL') or None,
                                          executable_path=os.environ.get('CHROME_BIN') or None,
                                          args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required', '--mute-audio'])

        async def worker():
            while not q.empty():
                if a.budget and time.time() - t0 > a.budget:
                    return
                k = q.get_nowait()
                ok = None
                try:
                    for name, url in await asyncio.to_thread(servers, k):
                        if await probe(browser, url, a.wait):
                            ok = name
                            break
                except Exception:
                    ok = None
                if ok:
                    res[k] = ok
                    bad.pop(k, None)
                else:
                    bad[k] = int(time.time())
                done[0] += 1
                if done[0] % 50 == 0:
                    save()
                    print(done[0], '/', len(todo), 'ok', len(res), 'bad', len(bad), int(time.time() - t0), 's', flush=True)

        await asyncio.gather(*[worker() for _ in range(a.workers)])
        await browser.close()
    save()
    print('done', done[0], 'ok', len(res), 'bad', len(bad), flush=True)


if __name__ == '__main__':
    asyncio.run(main())
