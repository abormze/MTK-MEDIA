#!/usr/bin/env python3
"""Fetch fresh Roya FAST channel tickets and promote to 24h hdntl URLs."""
import json
import os
import re
import time
import urllib.request

CHANNEL_IDS = [
    1, 21, 48, 50, 3, 4, 14, 38, 40, 41, 34, 35, 16, 13,
    8, 26, 37, 30, 28, 31, 32, 9, 10, 33, 36, 22, 6,
]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
OUT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vod", "roya_fast_cache.json")


def fetch_text(url, timeout=15):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Origin": "https://roya.tv",
        "Referer": "https://roya.tv/",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="ignore")


def promote_to_24h(raw_url):
    now = int(time.time())
    exp = now + 21600
    m = re.search(r"exp=(\d+)", raw_url)
    if m:
        exp = int(m.group(1))
    try:
        body = fetch_text(raw_url, timeout=12)
        if "#EXTM3U" in body:
            best = ""
            best_bw = -1
            cur_bw = 0
            for ln in body.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                if ln.startswith("#EXT-X-STREAM-INF"):
                    bm = re.search(r"BANDWIDTH=(\d+)", ln)
                    cur_bw = int(bm.group(1)) if bm else 0
                elif not ln.startswith("#") and "hdntl=" in ln:
                    if cur_bw >= best_bw:
                        best_bw = cur_bw
                        best = ln
            if best:
                if best.startswith("/"):
                    from urllib.parse import urlparse
                    u = urlparse(raw_url)
                    best = f"{u.scheme}://{u.netloc}{best}"
                elif not best.startswith("http"):
                    best = raw_url.rsplit("/", 1)[0] + "/" + best
                em = re.search(r"exp=(\d+)", best)
                if em:
                    exp = int(em.group(1))
                return best, exp
    except Exception:
        pass
    return raw_url, exp


def main():
    existing = {}
    if os.path.isfile(OUT_PATH):
        try:
            existing = json.load(open(OUT_PATH, "r", encoding="utf-8")).get("channels", {})
        except Exception:
            existing = {}

    now = int(time.time())
    channels = {}
    ok = 0
    for cid in CHANNEL_IDS:
        try:
            raw = fetch_text(f"https://ticket.roya-tv.com/api/v5/fastchannel/{cid}", timeout=12)
            data = json.loads(raw)
            secured = (data.get("data") or {}).get("secured_url") or ""
            if secured:
                final_url, exp = promote_to_24h(secured)
                channels[str(cid)] = {
                    "url": final_url,
                    "exp": max(exp - 1800, now + 3600),
                    "ts": now,
                }
                ok += 1
                time.sleep(0.35)
                continue
        except Exception as e:
            print(f"ch {cid} err: {e}")
        # Keep existing valid entry if fetch failed
        prev = existing.get(str(cid))
        if prev and int(prev.get("exp", 0)) > now + 600:
            channels[str(cid)] = prev

    out = {"updated_at": now, "count": len(channels), "fresh": ok, "channels": channels}
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"Roya refresh complete: fresh={ok}/{len(CHANNEL_IDS)}, total_valid={len(channels)}")
    if ok == 0 and len(channels) == 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
