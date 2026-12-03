"""MTK DOC: drop videos YouTube won't play anonymously (age-gated, removed, claimed) from doc catalog."""
import json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'doc')
CP = os.path.join(OUT, 'chk.json')
TODAY = time.strftime('%Y%m%d')
UA = 'com.google.android.apps.youtube.vr.oculus/1.60.19 (Linux; U; Android 12L; eureka-user Build/SQ3A.220605.009.A1) gzip'
GEO = ('country', 'region', 'بلد')


def status(v):
    b = json.dumps({'context': {'client': {'clientName': 'ANDROID_VR', 'clientVersion': '1.60.19', 'deviceMake': 'Oculus', 'deviceModel': 'Quest 3',
                    'androidSdkVersion': 32, 'osName': 'Android', 'osVersion': '12L', 'hl': 'en', 'gl': 'US'}},
                    'videoId': v, 'contentCheckOk': True, 'racyCheckOk': True}).encode()
    r = urllib.request.Request('https://www.youtube.com/youtubei/v1/player?prettyPrint=false', b,
                               {'Content-Type': 'application/json', 'User-Agent': UA, 'X-YouTube-Client-Name': '28', 'X-YouTube-Client-Version': '1.60.19'})
    for i in range(3):
        try:
            p = json.load(urllib.request.urlopen(r, timeout=10)).get('playabilityStatus', {})
            break
        except Exception:
            time.sleep(2 + i * 3)
    else:
        return None
    st, why = p.get('status'), (p.get('reason') or '')
    if st == 'OK':
        return 'ok'
    if st == 'LOGIN_REQUIRED' and 'bot' in why:
        return None
    if p.get('desktopLegacyAgeGateReason') or 'age' in why.lower():
        return 'age'
    if any(g in why.lower() for g in GEO):
        return None
    return 'bad'


def main():
    chk = json.load(open(CP)) if os.path.exists(CP) else {}
    cp = os.path.join(OUT, 'cat.json')
    cat = json.load(open(cp))
    sj = {x['id']: json.load(open(os.path.join(OUT, 's', x['id'] + '.json'))) for x in cat['series']}
    ids = {e['id'] for j in sj.values() for se in j['seasons'] for e in se['eps']}
    old = sorted((v for v in ids if v in chk and chk[v][0] == 'ok'), key=lambda v: chk[v][1])
    todo = [v for v in ids if v not in chk] + [v for v in old if chk[v][1] < time.strftime('%Y%m%d', time.gmtime(time.time() - 30 * 86400))][:3000]
    limit = int(os.environ.get('DOC_CHECK_MAX', '40000'))
    todo = todo[:limit]
    print('checking', len(todo), 'of', len(ids), flush=True)
    bot = 0
    t0, budget = time.time(), float(os.environ.get('DOC_CHECK_MIN', '50')) * 60
    with ThreadPoolExecutor(16) as ex:
        for c in range(0, len(todo), 500):
            if time.time() - t0 > budget:
                print('time budget hit at', c, flush=True)
                todo = todo[:c]
                break
            for v, s in zip(todo[c:c + 500], ex.map(status, todo[c:c + 500])):
                if s:
                    chk[v] = [s, TODAY]
                else:
                    bot += 1
            print(c + 500, 'unknown', bot, round(time.time() - t0), flush=True)
    if bot > len(todo) * .5 and len(todo) > 50:
        print('mostly blocked/unknown, not pruning', bot)
    drop = {v for v in ids if v in chk and chk[v][0] != 'ok'}
    gone = 0
    for x in list(cat['series']):
        j = sj[x['id']]
        for se in j['seasons']:
            k = [e for e in se['eps'] if e['id'] not in drop]
            if len(k) != len(se['eps']):
                gone += len(se['eps']) - len(k)
                for n, e in enumerate(k):
                    e['n'] = n + 1
                se['eps'] = k
        j['seasons'] = [se for se in j['seasons'] if se['eps']]
        x['ne'] = sum(len(se['eps']) for se in j['seasons'])
        if x['ne'] < 2:
            cat['series'].remove(x)
            continue
        x['ns'] = len(j['seasons'])
        if x['img'] in drop:
            x['img'] = j['seasons'][0]['eps'][0]['id']
        json.dump(j, open(os.path.join(OUT, 's', x['id'] + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    cat['cats'] = [c for c in cat['cats'] if any(x['cat'] == c for x in cat['series'])]
    json.dump(cat, open(cp, 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump(chk, open(CP, 'w'), separators=(',', ':'))
    c = {}
    for s, _ in chk.values():
        c[s] = c.get(s, 0) + 1
    print('status', c, 'removed eps', gone, 'series', len(cat['series']), 'unknown', bot)


if __name__ == '__main__':
    main()
