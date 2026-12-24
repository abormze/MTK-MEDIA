#!/usr/bin/env python3
"""Pull Israeli Football Leagues (@ipflofficial) highlights, extended highlights,
and full matches directly from YouTube channel & playlists with zero duplicates.
Outputs vod/ipfl_highlights.json for TV GREEN (أهداف وملخصات + עברית).
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "vod", "ipfl_highlights.json")
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "he,en;q=0.9",
    "Cookie": "CONSENT=YES+1; SOCS=CAI",
}


def fetch_text(url: str, timeout: int = 15) -> str:
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == 1:
                return ""
            time.sleep(0.6)
    return ""


def parse_yt_initial(html_txt: str) -> dict:
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html_txt, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except Exception:
        return {}


def classify_title(title: str, pl_title: str = "") -> tuple[str, str]:
    t = (title or "") + " " + (pl_title or "")
    if "מורחב" in t:
        return "ipfl_ext", "תקציר מורחב"
    if "המשחק המלא" in t or "משחקים מלאים" in t:
        return "ipfl_full", "משחק מלא"
    return "ipfl_hl", "תקציר"


def extract_videos(d: dict, pl_title: str = "") -> list[dict]:
    out: list[dict] = []

    def walk(o):
        if isinstance(o, dict):
            if "lockupViewModel" in o:
                lv = o["lockupViewModel"]
                vid = str(lv.get("contentId") or "")
                tt = str((((lv.get("metadata") or {}).get("lockupMetadataViewModel") or {}).get("title") or {}).get("content") or "").strip()
                if len(vid) == 11 and tt and not vid.startswith("PL"):
                    cat, badge = classify_title(tt, pl_title)
                    out.append({"vid": vid, "title": tt, "published": pl_title, "badge": badge, "cat": cat})
            for k in ("videoRenderer", "playlistVideoRenderer"):
                if k in o:
                    vr = o[k]
                    vid = str(vr.get("videoId") or "")
                    runs = ((vr.get("title") or {}).get("runs") or [])
                    title = "".join(r.get("text", "") for r in runs).strip()
                    pub = ((vr.get("publishedTimeText") or {}).get("simpleText") or "").strip()
                    dur = ((vr.get("lengthText") or {}).get("simpleText") or "").strip()
                    if len(vid) == 11 and title:
                        cat, badge = classify_title(title, pl_title)
                        out.append({
                            "vid": vid,
                            "title": title,
                            "published": pub or pl_title or dur,
                            "badge": f"{badge} · {dur}" if dur else badge,
                            "cat": cat,
                        })
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    walk(d)
    return out


def get_channel_videos() -> list[dict]:
    return extract_videos(parse_yt_initial(fetch_text("https://www.youtube.com/@ipflofficial/videos")))


def get_playlists() -> list[tuple[str, str]]:
    d = parse_yt_initial(fetch_text("https://www.youtube.com/@ipflofficial/playlists"))
    pls: list[tuple[str, str]] = []
    seen = set()

    def walk(o):
        if isinstance(o, dict):
            if "lockupViewModel" in o:
                lv = o["lockupViewModel"]
                pid = lv.get("contentId") or ""
                tt = (((lv.get("metadata") or {}).get("lockupMetadataViewModel") or {}).get("title") or {}).get("content") or ""
                if pid.startswith("PL") and tt and pid not in seen:
                    seen.add(pid)
                    pls.append((pid, tt))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    walk(d)
    return pls[:30]


def fetch_playlist_videos(args: tuple[str, str]) -> list[dict]:
    pid, pl_title = args
    return extract_videos(parse_yt_initial(fetch_text(f"https://www.youtube.com/playlist?list={pid}")), pl_title)


def main() -> int:
    rows: list[dict] = []
    rows.extend(get_channel_videos())
    pls = get_playlists()
    print(f"IPFL playlists found: {len(pls)}", flush=True)
    with cf.ThreadPoolExecutor(6) as ex:
        for batch in ex.map(fetch_playlist_videos, pls):
            rows.extend(batch)

    seen: set[str] = set()
    items: list[dict] = []
    counts = {"ipfl_hl": 0, "ipfl_ext": 0, "ipfl_full": 0}
    for r in rows:
        vid = r["vid"]
        if not vid or vid in seen:
            continue
        seen.add(vid)
        cat = r["cat"]
        counts[cat] = counts.get(cat, 0) + 1
        items.append({
            "id": "ipfl_" + vid,
            "title": r["title"],
            "url": "yt:" + vid,
            "poster": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "badge": r["badge"],
            "published": r["published"],
            "cats": [cat],
        })

    payload = {
        "updated_at": int(time.time()),
        "source": "https://www.youtube.com/@ipflofficial",
        "count": len(items),
        "counts": counts,
        "items": items,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"DONE: {len(items)} IPFL videos -> {OUT} | counts={counts}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
