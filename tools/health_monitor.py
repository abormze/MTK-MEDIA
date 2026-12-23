#!/usr/bin/env python3
"""TV GREEN A-to-Z Background Health Monitor & Auto-Healer.

Checks all catalog/playback APIs, tests Plus+ external servers, and probes
Highlights btolat_resolve IDs, then writes tvgreen/health.json so the TV UI
automatically routes to working servers and hides dead 404 highlights.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

UA = (
    "Mozilla/5.0 (Linux; Android 12; TV) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

CATALOG_CHECKS = [
    ("highlights", "https://panel.greentv.uk/api/v1/highlights/catalog"),
    ("matchday", "https://panel.greentv.uk/api/v1/matchday?day=today"),
    ("platforms", "https://panel.greentv.uk/api/v1/vod/platforms.json"),
    ("shahid_map", "https://abormze.github.io/MTK-MEDIA/vod/shahid.json"),
    ("netflix_map", "https://abormze.github.io/MTK-MEDIA/vod/netflix.json"),
    ("disney_map", "https://abormze.github.io/MTK-MEDIA/vod/disney.json"),
    ("plat_series", "https://abormze.github.io/MTK-MEDIA/vod/plat_series.json"),
    ("new_episodes", "https://panel.greentv.uk/api/v1/vod/series/new-episodes.json"),
    ("podcast", "https://abormze.github.io/MTK-MEDIA/podcasts/catalog.json"),
    ("programs", "https://abormze.github.io/MTK-MEDIA/programs/catalog.json"),
    ("islamic", "https://abormze.github.io/MTK-MEDIA/islamic/cat.json"),
    ("hebrew_series", "https://panel.greentv.uk/api/v1/vod/hebrew/series.json"),
    ("hebrew_movies", "https://panel.greentv.uk/api/v1/vod/hebrew/movies.json"),
    ("hebrew_en", "https://panel.greentv.uk/api/v1/hebrew_en/catalog"),
    ("plus_he", "https://panel.greentv.uk/api/v1/vidsrc/catalog?lang=he"),
    ("plus_ar", "https://panel.greentv.uk/api/v1/vidsrc/catalog?lang=ar"),
    ("expressdizi", "https://panel.greentv.uk/api/v1/expressdizi/catalog"),
    ("turkish123", "https://panel.greentv.uk/api/v1/turkish123/catalog"),
]

# Known reliability baseline when multiple servers return HTTP 200 on embed page
BASE_PLUS_ORDER = ["vidfast", "vidsrcsu", "primesrc", "vidsrcsh", "vidlink", "cinesrc"]
# Servers known to fail media resolution in headless/WebView even when embed returns 200
DEGRADED_PLUS = {"vidlink", "vidsrcsh", "primesrc"}


def fetch_raw(url: str, timeout: int = 12, extra_headers: dict | None = None):
    t0 = time.monotonic()
    headers = {"User-Agent": UA}
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            return resp.status, round(time.monotonic() - t0, 2), body
    except urllib.error.HTTPError as e:
        return e.code, round(time.monotonic() - t0, 2), b""
    except Exception as e:
        return str(type(e).__name__), round(time.monotonic() - t0, 2), b""


def check_catalog(item: tuple[str, str]):
    name, url = item
    status, dt, raw = fetch_raw(url, timeout=15)
    if status != 200:
        return name, {"ok": False, "status": status, "sec": dt}, None
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except Exception as e:
        return name, {"ok": False, "status": f"json:{e}", "sec": dt}, None
    count = 0
    if isinstance(data, dict):
        for k in ("items", "highlights", "series", "movies", "shows", "by_title", "matches", "cats"):
            v = data.get(k)
            if isinstance(v, (list, dict)):
                count = len(v)
                break
        if not count:
            count = len(data)
    elif isinstance(data, list):
        count = len(data)
    return name, {"ok": True, "status": 200, "sec": dt, "count": count}, data


def probe_plus_servers(plus_ar: dict | None, plus_he: dict | None):
    """Probe Plus+ embed servers from live Arabic & Hebrew titles."""
    probes = []
    if plus_ar and plus_ar.get("series"):
        tid = plus_ar["series"][0].get("tmdb_id")
        if tid:
            probes.append(f"https://panel.greentv.uk/api/v1/vidsrc/play?type=tv&id={tid}&s=1&e=1&lang=ar")
    if plus_he and plus_he.get("movies"):
        tid = plus_he["movies"][0].get("tmdb_id")
        if tid:
            probes.append(f"https://panel.greentv.uk/api/v1/vidsrc/play?type=movie&id={tid}&lang=he")

    server_urls: dict[str, str] = {}
    for purl in probes:
        st, _, raw = fetch_raw(purl, timeout=12)
        if st == 200:
            try:
                d = json.loads(raw.decode("utf-8", "replace"))
                for s in d.get("servers") or []:
                    sid = s.get("id")
                    su = s.get("url")
                    if sid and su and sid not in server_urls:
                        server_urls[sid] = su
            except Exception:
                pass

    results: dict[str, dict] = {}
    def _probe_one(kv):
        sid, url = kv
        st, dt, body = fetch_raw(url, timeout=10, extra_headers={"Referer": "https://vidsrc.win/"})
        ok = (st == 200 and len(body) > 200)
        return sid, {"ok": ok, "status": st, "sec": dt}

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for sid, info in ex.map(_probe_one, server_urls.items()):
            results[sid] = info

    # Rank: healthy non-degraded first (by BASE_PLUS_ORDER), then degraded healthy, block dead (404/403/428/timeout)
    healthy = [s for s, info in results.items() if info["ok"]]
    blocked = [s for s, info in results.items() if not info["ok"]]

    def rank_key(sid: str):
        base = BASE_PLUS_ORDER.index(sid) if sid in BASE_PLUS_ORDER else 50
        penalty = 20 if sid in DEGRADED_PLUS else 0
        return (penalty, base, results.get(sid, {}).get("sec", 9.9))

    priority = sorted(healthy, key=rank_key)
    if not priority:
        priority = ["vidfast", "vidsrcsu", "primesrc", "vidsrcsh", "vidlink"]
    # Keep cinesrc blocked if it failed or wasn't healthy
    if "cinesrc" not in healthy and "cinesrc" not in blocked:
        blocked.append("cinesrc")
    return priority, sorted(set(blocked)), results


def probe_btolat_highlights(hl_data: dict | None, prev_dead: set[str] | None = None):
    """Find dead 404 btolat highlight IDs so the TV UI hides broken cards."""
    if not hl_data:
        return [], 0, 0
    prev_dead = prev_dead or set()
    bids = []
    for x in hl_data.get("highlights") or []:
        u = str(x.get("url") or "")
        if u.startswith("btolat:"):
            bids.append(u[7:])
    if not bids:
        return [], 0, 0

    def _check_bid(bid: str):
        st, _, raw = fetch_raw(
            f"https://panel.greentv.uk/api/v1/highlights/btolat_resolve?bid={urllib.parse.quote(bid)}",
            timeout=10,
        )
        # Only mark as dead on explicit 404 / missing stream URL; transient 5xx/timeouts preserve prior state
        if st == 404:
            return bid, "dead"
        if st == 200:
            try:
                d = json.loads(raw.decode("utf-8", "replace"))
                return bid, ("alive" if d.get("url") else "dead")
            except Exception:
                return bid, "dead"
        return bid, "transient"

    dead = []
    alive = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for bid, state in ex.map(_check_bid, bids):
            if state == "dead" or (state == "transient" and bid in prev_dead):
                dead.append(bid)
            else:
                alive += 1
    return sorted(set(dead)), alive, len(bids)


def main():
    t0 = time.monotonic()
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = os.path.join(repo_root, "tvgreen", "health.json")
    prev_dead: set[str] = set()
    try:
        with open(out_path, encoding="utf-8") as f:
            prev_dead = set(str(x) for x in (json.load(f).get("dead_btolat_ids") or []))
    except Exception:
        pass
    checks: dict[str, dict] = {}
    payloads: dict[str, dict] = {}

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for name, info, data in ex.map(check_catalog, CATALOG_CHECKS):
            checks[name] = info
            if data is not None:
                payloads[name] = data

    plus_priority, plus_blocked, plus_checks = probe_plus_servers(
        payloads.get("plus_ar"), payloads.get("plus_he")
    )
    dead_btolat, btolat_alive, btolat_total = probe_btolat_highlights(payloads.get("highlights"), prev_dead)

    ok_cnt = sum(1 for v in checks.values() if v.get("ok"))
    fail_cnt = len(checks) - ok_cnt

    out = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.monotonic() - t0, 2),
        "summary": {
            "catalogs_ok": ok_cnt,
            "catalogs_fail": fail_cnt,
            "btolat_alive": btolat_alive,
            "btolat_total": btolat_total,
            "btolat_dead_filtered": len(dead_btolat),
        },
        "plus_priority": plus_priority,
        "plus_blocked": plus_blocked,
        "plus_servers": plus_checks,
        "dead_btolat_ids": dead_btolat,
        "checks": checks,
    }

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = os.path.join(repo_root, "tvgreen", "health.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(
        f"Health monitor done in {out['elapsed_sec']}s: "
        f"catalogs {ok_cnt}/{len(checks)} OK, "
        f"plus_priority={plus_priority}, plus_blocked={plus_blocked}, "
        f"btolat {btolat_alive}/{btolat_total} alive ({len(dead_btolat)} dead filtered)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
