#!/usr/bin/env python3
"""Crawl official Arabic-dub channels (TRT Drama Arabic, atv Arabic...) -> ~/turk_disc4.json; playlists marked dub=1."""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
import yt_dlp

CH = ['UCiLjmA70t_77XFGj9UVOq_Q', 'UC8L0YprBSLoJwNth9bh2kHg', 'UCxUddfzHo4zXvprbbdVkEnA', 'UC1aaoxMoDOUUv6tfEzLmL_A', 'UCATWT0mPuzTVqeqTe13eAFQ',
      'UCVsKm3cA7NUB7eNY4N0i2Bg', 'UCzxiouCBUZeMYBmnHnFo7nQ', 'UCf6gE1duWtFfJZl6HZTkSDg', 'UCxjNe-5X3Lj-yNvTL33tzfA', 'UCDrh3KUFYaemLbobx33cO4w',
      'UCRDaVZCYfS00AQZHjn83OoA', 'UCS2jPbGnsHeLIEwL1225Atw', 'UC0CiAkuPTt9JiZcTtpC0dvw', 'UCEJeUO1-pWK66O3RoiyJfgw', 'UCjo_9nedwjxpPTKJZ3_Q8iQ',
      'UCsr0ssAB_IVpypZnLHNLhGQ', 'UCku42dqwCtS87-CUEOi-L5A', 'UCMs05ow4WWWoWLUd3b1hvaA', 'UCMhXGDog4jyrLrwG4Ig4EOQ',
      'UCdPjdws-2V2EHnKhBPqNWyg', 'UCxMqhQSZbGuVbY63RQZw2Jw', 'UCd79_wb4bbk3XHo9ORdpeGA', 'UC65pmo9gDyGnl060JyW601g', 'UCJV2RYLkaF8tSOHSvlC8hDw', 'UCw5bbepiVFL5_w2bKUAIE2g', 'UCBbFJIrfEGfXAM4jwKYwytw', 'UCyz_wkauSuT8VqKTLhflbnA', 'UCRLkLTN8ZtVBCmA6n8lhcUg', 'UCh-3wR6bJxseJ_IdLyUxMSw', 'UCQ6SMOd5_Goop14_P5L_Leg', 'UC-eoxvMc43SbH0MUBKYkBrg', 'UCoPxT9dSAzhE3cl6-qJ3ykQ', 'UCnmp7bgiRa34NSlXITUGmhQ', 'UCkBfChQb1F43MAADq5YmVBA', 'UCY-Mk_yddp00-I5xDGfPlnQ', 'UC0Kn5K5le8Ma7skd6WKWgaw', 'UCPEGNPcoconycwnKPYPRxig', 'UCmWRVI0kBNWVGc1jwxmCA1g']


def flat(url):
    try:
        with yt_dlp.YoutubeDL({'extract_flat': True, 'quiet': True, 'no_warnings': True, 'skip_download': True}) as y:
            i = y.extract_info(url, download=False)
            return i.get('channel') or i.get('uploader') or '', i.get('entries') or []
    except Exception:
        return '', []



def main():
    out = {}
    with ThreadPoolExecutor(6) as ex:
        for c, (name, es) in zip(CH, ex.map(lambda c: flat('https://www.youtube.com/channel/%s/playlists' % c), CH)):
            print(c, name, len(es), file=sys.stderr)
            for e in es:
                if e.get('id'):
                    out[e['id']] = {'t': e.get('title') or '', 'ch': name, 'cu': 'https://www.youtube.com/channel/' + c, 'src': 'trusted', 'dub': 1}
    json.dump(out, open(os.path.expanduser('~/turk_disc4.json'), 'w'), ensure_ascii=False)
    print('playlists', len(out), file=sys.stderr)


if __name__ == '__main__':
    main()
