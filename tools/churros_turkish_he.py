#!/usr/bin/env python3
"""Pull Turkish series with Hebrew titles from churros.tv/turkish-series/,
resolve exact IMDb/TMDB metadata via Cinemeta, and gently verify each series on
panel.greentv.uk for:
  1) real episodes (vidsrc/tv/{tmdb_id}?lang=he)
  2) working playback servers (vidfast / vidsrcsu)
  3) real Hebrew subtitles (sub_vtt returning HTTP 200 with VTT cues)

Outputs vod/churros_turkish_he.json with zero duplicates.
"""
from __future__ import annotations

import concurrent.futures as cf
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

BASE = "https://churros.tv/turkish-series/"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "vod", "churros_turkish_he.json")
CACHE_OUT = os.path.join(ROOT, "vod", "churros_turkish_he_cache.json")
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "he,en;q=0.9",
}
RETRY_BAD_SECS = 3 * 86400


def fetch_text(url: str, timeout: int = 15, tries: int = 2) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == tries - 1:
                return ""
            time.sleep(0.8)
    return ""


def fetch_json(url: str, timeout: int = 15, tries: int = 2) -> dict | None:
    txt = fetch_text(url, timeout=timeout, tries=tries)
    if not txt:
        return None
    try:
        return json.loads(txt)
    except Exception:
        return None


def norm_title(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-z\u0590-\u05ff]+", " ", html.unescape(s or "").lower())).strip()


def scrape_churros() -> list[dict]:
    seen_urls: set[str] = set()
    items: list[dict] = []
    for p in range(1, 12):
        u = f"{BASE}?page={p}" if p > 1 else BASE
        h = fetch_text(u, timeout=15)
        if not h:
            break
        cards = re.findall(
            r'<a[^>]+href="(https://churros\.tv/series/[^"]+)"[^>]*>.*?<h[234][^>]*>(.*?)</h[234]>',
            h,
            re.S,
        )
        added = 0
        for su, raw_t in cards:
            if su in seen_urls:
                continue
            seen_urls.add(su)
            he = html.unescape(re.sub(r"<[^>]+>", "", raw_t)).strip()
            if he:
                items.append({"url": su, "he": he})
                added += 1
        if added == 0:
            break
    print(f"Churros Turkish series found: {len(items)}", flush=True)

    # Fetch English title from each series page (gentle concurrency against churros.tv)
    def _en(it):
        sh = fetch_text(it["url"], timeout=15)
        m = re.search(r'title-en"[^>]*>([^<]{2,120})<', sh)
        en = html.unescape(m.group(1)).strip() if m else ""
        it["en"] = en
        return it

    with cf.ThreadPoolExecutor(6) as ex:
        items = list(ex.map(_en, items))
    items = [it for it in items if it.get("en")]
    print(f"Churros series with English title: {len(items)}", flush=True)
    return items


def verify_series(it: dict) -> dict:
    now = int(time.time())
    en = it["en"]
    he = it["he"]

    d = fetch_json(f"https://v3-cinemeta.strem.io/catalog/series/top/search={urllib.parse.quote(en)}.json", timeout=15)
    metas = (d or {}).get("metas") or []
    qn = norm_title(en)
    best = None
    best_sc = 0.0
    for m in metas[:6]:
        cn = norm_title(m.get("name") or "")
        if not cn:
            continue
        if cn == qn:
            sc = 100.0
        elif cn.startswith(qn) or qn.startswith(cn):
            sc = 75.0 * min(len(qn), len(cn)) / max(len(qn), len(cn))
        else:
            qt, ct = set(qn.split()), set(cn.split())
            ov = len(qt & ct) / max(len(qt), len(ct)) if (qt and ct) else 0.0
            sc = 65.0 * ov if ov >= 0.65 else 0.0
        if sc > best_sc:
            best_sc = sc
            best = m
    if not best or best_sc < 65.0:
        return {"ok": False, "ts": now}

    imdb_id = str(best.get("id") or "")
    if not imdb_id.startswith("tt"):
        return {"ok": False, "ts": now}

    md = fetch_json(f"https://v3-cinemeta.strem.io/meta/series/{imdb_id}.json", timeout=15)
    meta = (md or {}).get("meta") or best
    tmdb_id = meta.get("moviedb_id")
    if not tmdb_id or not str(tmdb_id).isdigit():
        return {"ok": False, "ts": now}
    tmdb_id = int(tmdb_id)

    # Gentle verification on panel.greentv.uk: real episodes + servers + Hebrew subtitle
    tv = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/tv/{tmdb_id}?lang=he", timeout=18)
    if not tv or not (tv.get("episodes") or []):
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id}

    pl = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/play?type=tv&id={tmdb_id}&s=1&e=1&lang=he", timeout=18)
    srvs = {s.get("id") for s in ((pl or {}).get("servers") or [])}
    if not (srvs & {"vidfast", "vidsrcsu"}):
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id}

    sub_url = str((pl or {}).get("sub_vtt") or "")
    sub_body = fetch_text(sub_url, timeout=15, tries=1) if sub_url else ""
    if "-->" not in sub_body:
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id, "no_he_sub": True}

    yr = 0
    ym = re.match(r"(\d{4})", str(meta.get("releaseInfo") or ""))
    if ym:
        yr = int(ym.group(1))
    rating = 0.0
    try:
        rating = round(float(meta.get("imdbRating") or 0), 1)
    except Exception:
        rating = 0.0

    poster = meta.get("poster") or f"https://images.metahub.space/poster/medium/{imdb_id}/img"
    return {
        "ok": True,
        "ts": now,
        "t": tmdb_id,
        "i": imdb_id,
        "he": he,
        "n": str(meta.get("name") or en).strip(),
        "y": yr,
        "p": poster,
        "r": rating,
        "eps": len(tv.get("episodes") or []),
    }


def main() -> int:
    cache: dict[str, dict] = {}
    if os.path.exists(CACHE_OUT):
        try:
            cache = dict(json.load(open(CACHE_OUT, encoding="utf-8")) or {})
        except Exception:
            cache = {}

    items = scrape_churros()
    if not items:
        print("ERROR: failed to scrape churros.tv/turkish-series/", flush=True)
        return 1

    now = int(time.time())
    todo = []
    for it in items:
        k = norm_title(it["en"])
        it["key"] = k
        ent = cache.get(k)
        if ent and ent.get("ok"):
            continue
        if ent and not ent.get("ok") and (now - int(ent.get("ts") or 0)) < RETRY_BAD_SECS:
            continue
        todo.append(it)

    print(f"Verifying {len(todo)} new/stale Turkish-Hebrew series (gentle 3 workers)...", flush=True)
    if todo:
        with cf.ThreadPoolExecutor(3) as ex:
            futs = {ex.submit(verify_series, it): it for it in todo}
            done = 0
            ok_n = 0
            for fut in cf.as_completed(futs):
                it = futs[fut]
                try:
                    res = fut.result()
                except Exception:
                    res = {"ok": False, "ts": now}
                cache[it["key"]] = res
                done += 1
                if res.get("ok"):
                    ok_n += 1
                if done % 20 == 0 or done == len(todo):
                    print(f"  {done}/{len(todo)} checked (verified_with_he_sub={ok_n})", flush=True)

    seen_tids: set[int] = set()
    series: list[dict] = []
    for it in items:
        ent = cache.get(it["key"])
        if not ent or not ent.get("ok"):
            continue
        tid = int(ent["t"])
        if tid in seen_tids:
            continue
        seen_tids.add(tid)
        series.append({
            "t": tid,
            "i": ent["i"],
            "he": ent["he"],
            "n": ent["n"],
            "y": ent.get("y", 0),
            "p": ent.get("p", ""),
            "r": ent.get("r", 0),
        })

    payload = {
        "updated_at": int(time.time()),
        "source": "churros.tv/turkish-series/",
        "count": len(series),
        "series": series,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    with open(CACHE_OUT, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))
    print(f"DONE: {len(series)} verified Turkish series with Hebrew subtitles -> {OUT}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
