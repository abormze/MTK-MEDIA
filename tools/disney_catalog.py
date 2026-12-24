#!/usr/bin/env python3
"""Expand Disney+ movie catalog from vod/disney.json (Marvel, Pixar, Star Wars,
Disney Classics, Animation, Disney+ Originals & Star).

Verifies each movie has working playback servers (vidfast / vidsrcsu) via
panel.greentv.uk and fetches IMDb poster/rating/genres via Cinemeta, outputting
vod/disney_catalog.json with zero duplicates.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DISNEY_JSON = os.path.join(ROOT, "vod", "disney.json")
OUT = os.path.join(ROOT, "vod", "disney_catalog.json")
CACHE_OUT = os.path.join(ROOT, "vod", "disney_catalog_cache.json")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36"}
MAX_RELEASED_YEAR = 2025

# Per-brand caps (all Marvel, Pixar, Star Wars, Animation; newest Disney Classics, Originals, Star)
BRAND_LIMITS = {
    "marvel": 60,
    "pixar": 90,
    "starwars": 40,
    "animation": 100,
    "disney": 160,
    "plus": 120,
    "star": 80,
    "nature": 10,
}

GENRE_MAP = [
    ("kids", re.compile(r"animation|family|kids|children", re.I)),
    ("action", re.compile(r"action|adventure", re.I)),
    ("scifi", re.compile(r"sci-?fi|science[- ]fiction|fantasy", re.I)),
    ("comedy", re.compile(r"comedy", re.I)),
    ("drama", re.compile(r"drama", re.I)),
    ("thriller", re.compile(r"thriller|mystery", re.I)),
    ("crime", re.compile(r"crime", re.I)),
    ("romance", re.compile(r"romance", re.I)),
    ("doc", re.compile(r"documentary|biography|history", re.I)),
]
AR_RE = re.compile(r"[\u0600-\u06ff]")
HEB_RE = re.compile(r"[\u0590-\u05ff]")


def fetch_json(url: str, timeout: int = 15, tries: int = 2) -> dict | None:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if i == tries - 1:
                return None
            time.sleep(0.6)
    return None


def norm_title(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-z\u0600-\u06ff]+", " ", (s or "").lower())).strip()


def map_genres(items: list[str]) -> list[str]:
    joined = " ".join(items or [])
    return [code for code, rx in GENRE_MAP if rx.search(joined)]


def extract_candidates() -> list[dict]:
    dj = json.load(open(DISNEY_JSON, encoding="utf-8"))
    by_tid: dict[int, dict] = {}
    for title, arr in (dj.get("by_title") or {}).items():
        if not isinstance(arr, list) or len(arr) < 4:
            continue
        b, yr, tm, _ = arr[0], int(arr[1] or 0), int(arr[2] or 0), int(arr[3] or 0)
        if not tm or b not in BRAND_LIMITS:
            continue
        if yr > MAX_RELEASED_YEAR or (yr and yr < 1975):
            continue
        ent = by_tid.setdefault(tm, {"t": tm, "b": b, "y": yr, "en": "", "ar": ""})
        if yr > ent["y"]:
            ent["y"] = yr
        if AR_RE.search(title) and not HEB_RE.search(title):
            if not ent["ar"] or len(title) < len(ent["ar"]):
                ent["ar"] = title.strip()
        elif re.search(r"[A-Za-z]{2,}", title) and not HEB_RE.search(title):
            if not ent["en"] or len(title) < len(ent["en"]):
                ent["en"] = title.strip()

    # Group by brand, sort newest first, apply per-brand limits
    by_brand: dict[str, list[dict]] = {}
    for ent in by_tid.values():
        if not ent["en"]:
            continue
        by_brand.setdefault(ent["b"], []).append(ent)

    out: list[dict] = []
    for b, lim in BRAND_LIMITS.items():
        rows = sorted(by_brand.get(b, []), key=lambda x: (-x["y"], x["en"]))[:lim]
        out.extend(rows)
    print(f"Selected {len(out)} Disney+ movie candidates across {len(by_brand)} brands", flush=True)
    return out


def verify_movie(cand: dict) -> dict:
    now = int(time.time())
    tid = cand["t"]
    en = cand["en"]
    yr = cand["y"]

    # 1. Verify playback servers on panel.greentv.uk
    pl = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/play?type=movie&id={tid}&lang=ar", timeout=18)
    srvs = {s.get("id") for s in ((pl or {}).get("servers") or [])}
    if not (srvs & {"vidfast", "vidsrcsu"}):
        return {"ok": False, "ts": now}

    # 2. Fetch IMDb ID, poster, rating, genres via Cinemeta
    d = fetch_json(f"https://v3-cinemeta.strem.io/catalog/movie/top/search={urllib.parse.quote(en)}.json", timeout=15)
    metas = (d or {}).get("metas") or []
    qn = norm_title(en)
    best = None
    best_sc = 0.0
    for m in metas[:6]:
        cn = norm_title(m.get("name") or "")
        if not cn:
            continue
        my = 0
        ym = re.match(r"(\d{4})", str(m.get("releaseInfo") or ""))
        if ym:
            my = int(ym.group(1))
        sc = 100.0 if cn == qn else (75.0 if (cn.startswith(qn) or qn.startswith(cn)) else 0.0)
        if not sc:
            qt, ct = set(qn.split()), set(cn.split())
            ov = len(qt & ct) / max(len(qt), len(ct)) if (qt and ct) else 0.0
            sc = 65.0 * ov if ov >= 0.65 else 0.0
        if yr and my:
            if abs(yr - my) <= 1:
                sc += 15.0
            elif abs(yr - my) >= 4:
                sc -= 30.0
        if sc > best_sc:
            best_sc = sc
            best = m

    if not best or best_sc < 65.0:
        return {"ok": False, "ts": now}

    imdb_id = str(best.get("id") or "")
    if not imdb_id.startswith("tt"):
        return {"ok": False, "ts": now}

    rating = 0.0
    try:
        rating = round(float(best.get("imdbRating") or 0), 1)
    except Exception:
        rating = 0.0

    genres = map_genres(best.get("genres") or [])
    if cand["b"] in ("pixar", "animation", "disney") and "kids" not in genres:
        genres.append("kids")
    if cand["b"] in ("marvel", "starwars") and "action" not in genres:
        genres.append("action")

    en_clean = str(best.get("name") or en).strip()
    ar_clean = cand["ar"] if (cand["ar"] and not HEB_RE.search(cand["ar"])) else ""
    poster = best.get("poster") or f"https://images.metahub.space/poster/medium/{imdb_id}/img"

    return {
        "ok": True,
        "ts": now,
        "t": tid,
        "i": imdb_id,
        "n": en_clean,
        "a": ar_clean,
        "y": yr,
        "p": poster,
        "g": genres,
        "r": rating,
        "b": cand["b"],
    }


def main() -> int:
    workers = int(os.environ.get("DISNEY_WORKERS", "14"))
    cache: dict[str, dict] = {}
    if os.path.exists(CACHE_OUT):
        try:
            cache = dict(json.load(open(CACHE_OUT, encoding="utf-8")) or {})
        except Exception:
            cache = {}

    cands = extract_candidates()
    todo = [c for c in cands if str(c["t"]) not in cache]
    print(f"Verifying {len(todo)} new out of {len(cands)} candidates...", flush=True)

    if todo:
        with cf.ThreadPoolExecutor(workers) as ex:
            futs = {ex.submit(verify_movie, c): c for c in todo}
            done = 0
            ok_n = 0
            for fut in cf.as_completed(futs):
                c = futs[fut]
                try:
                    res = fut.result()
                except Exception:
                    res = {"ok": False, "ts": int(time.time())}
                cache[str(c["t"])] = res
                done += 1
                if res.get("ok"):
                    ok_n += 1
                if done % 100 == 0 or done == len(todo):
                    print(f"  {done}/{len(todo)} verified (ok={ok_n})", flush=True)

    seen: set[int] = set()
    movies: list[dict] = []
    counts: dict[str, int] = {}
    for c in cands:
        ent = cache.get(str(c["t"]))
        if not ent or not ent.get("ok"):
            continue
        tid = int(ent["t"])
        if tid in seen:
            continue
        seen.add(tid)
        item = {"t": tid, "i": ent["i"], "n": ent["n"], "b": ent["b"]}
        if ent.get("a"):
            item["a"] = ent["a"]
        if ent.get("y"):
            item["y"] = ent["y"]
        if ent.get("p"):
            item["p"] = ent["p"]
        if ent.get("g"):
            item["g"] = ent["g"]
        if ent.get("r"):
            item["r"] = ent["r"]
        movies.append(item)
        counts[item["b"]] = counts.get(item["b"], 0) + 1

    payload = {
        "updated_at": int(time.time()),
        "source": "vod/disney.json",
        "count": len(movies),
        "brands": counts,
        "movies": movies,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    with open(CACHE_OUT, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))
    print("DONE:", len(movies), "movies", counts, "->", OUT, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
