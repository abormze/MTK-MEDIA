#!/usr/bin/env python3
"""Build deduplicated FaselHD missing-content catalog -> vod/faselhd_catalog.json.

Takes scraped FaselHD titles (bypassed past Cloudflare via browser session),
removes everything already present in TV GREEN catalogs (zero duplicates),
resolves exact IMDb/TMDB IDs via Cinemeta, verifies every series has episodes > 0
on panel.greentv.uk (Plus+ 1080p + Arabic subs), and outputs vod/faselhd_catalog.json.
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

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_PATH = sys.argv[1] if len(sys.argv) > 1 else "/home/ubuntu/Downloads/fasel_raw.json"
OUT_PATH = os.path.join(REPO_ROOT, "vod", "faselhd_catalog.json")


def fetch_json(url: str, timeout: int = 10) -> dict | list | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status != 200:
                return None
            return json.loads(r.read().decode("utf-8", "ignore"))
    except Exception:
        return None


def norm_title(s: str) -> str:
    s = str(s or "").lower()
    s = re.sub(r"\b(19|20)\d{2}\b", "", s)
    s = re.sub(r"[^a-z0-9\u0600-\u06ff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_query_and_year(raw_title: str) -> tuple[str, int]:
    t = str(raw_title or "").strip()
    ym = re.findall(r"\b(19\d{2}|20[0-2]\d)\b", t)
    year = int(ym[-1]) if ym else 0
    # Strip common Arabic FaselHD wrappers
    q = re.sub(
        r"(مشاهدة|فيلم|مسلسل|انمي|أنمي|برنامج|كارتون|كرتون|الفيلم|المسلسل|"
        r"مترجم|مترجمة|مدبلج|مدبلجة|كامل|كاملة|اون لاين|أون لاين|"
        r"الموسم\s+\S+|الجزء\s+\S+|الحلقة\s+\d+|بالعربية|عربي|"
        r"hd|fhd|4k|web-dl|bluray|1080p|720p)",
        " ",
        t,
        flags=re.I,
    )
    q = re.sub(r"\b(19\d{2}|20[0-2]\d)\b", " ", q)
    q = re.sub(r"\bS\d{1,2}\b", " ", q, flags=re.I)
    # Prefer Latin substring if present (FaselHD foreign/anime/hindi titles almost always include English title)
    latin = re.findall(r"[A-Za-z0-9][A-Za-z0-9'’:&!?,.\- ]{1,}", q)
    if latin:
        cand = max(latin, key=len).strip(" -:|–—.")
        if len(cand) >= 2:
            return re.sub(r"\s+", " ", cand), year
    q = re.sub(r"\s+", " ", q).strip(" -:|–—.")
    return q, year


def load_existing_keys() -> tuple[set[tuple[str, int]], set[str]]:
    seen_tmdb: set[tuple[str, int]] = set()
    seen_norm: set[str] = set()

    # 1. Existing local JSON catalogs
    local_files = [
        "vod/ahwak_catalog.json",
        "vod/bilibili_catalog.json",
        "vod/disney_catalog.json",
        "vod/viola_platforms.json",
        "vod/topcinema_netflix.json",
        "vod/churros_vip.json",
        "vod/dubbed_movies.json",
    ]
    for rel in local_files:
        p = os.path.join(REPO_ROOT, rel)
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        lists = []
        if isinstance(d, dict):
            for k in ("movies", "series", "items"):
                if isinstance(d.get(k), list):
                    lists.append((k, d[k]))
        elif isinstance(d, list):
            lists.append(("items", d))
        for k, arr in lists:
            for x in arr:
                if not isinstance(x, dict):
                    continue
                nm = x.get("n") or x.get("name") or x.get("e") or x.get("en") or ""
                if nm:
                    seen_norm.add(norm_title(nm))
                en = x.get("en") or x.get("en_name") or x.get("e") or ""
                if en:
                    seen_norm.add(norm_title(en))
                tid = x.get("t") or x.get("tmdb_id")
                if tid and str(tid).isdigit():
                    kind = "series" if (k == "series" or x.get("k") in ("series", "tv") or x.get("kind") == "series") else "movie"
                    seen_tmdb.add((kind, int(tid)))

    # 2. Live Plus+ AR catalog on panel.greentv.uk
    cat = fetch_json("https://panel.greentv.uk/api/v1/vidsrc/catalog?lang=ar", timeout=15)
    if isinstance(cat, dict):
        for k, kind in (("movies", "movie"), ("series", "series")):
            for x in (cat.get(k) or []):
                tid = x.get("tmdb_id") or x.get("id")
                if tid and str(tid).isdigit():
                    seen_tmdb.add((kind, int(tid)))
                for fkey in ("name", "en_name", "orig_name"):
                    if x.get(fkey):
                        seen_norm.add(norm_title(x[fkey]))

    print(f"Loaded existing keys: {len(seen_tmdb)} tmdb IDs, {len(seen_norm)} normalized titles", flush=True)
    return seen_tmdb, seen_norm


def resolve_item(it: dict, seen_tmdb: set[tuple[str, int]], seen_norm: set[str]) -> dict | None:
    raw_title = it.get("title") or ""
    kind = "series" if it.get("kind") == "series" else "movie"
    group = it.get("group") or ("Plus+ · مسلسلات" if kind == "series" else "أفلام أجنبية")
    q, year = extract_query_and_year(raw_title)
    if not q or len(q) < 2:
        return None
    qn = norm_title(q)
    if not qn or qn in seen_norm:
        return None

    stype = "series" if kind == "series" else "movie"
    cd = fetch_json(
        f"https://v3-cinemeta.strem.io/catalog/{stype}/top/search={urllib.parse.quote(q)}.json",
        timeout=10,
    )
    metas = (cd or {}).get("metas") or []
    best = None
    best_sc = 0.0
    for m in metas[:6]:
        cn = norm_title(m.get("name") or "")
        if not cn:
            continue
        if cn == qn:
            sc = 100.0
        elif cn.startswith(qn) or qn.startswith(cn):
            sc = 80.0 * min(len(qn), len(cn)) / max(len(qn), len(cn))
        else:
            qt, ct = set(qn.split()), set(cn.split())
            ov = len(qt & ct) / max(len(qt), len(ct)) if (qt and ct) else 0.0
            sc = 72.0 * ov if ov >= 0.72 else 0.0
        if sc > 0 and year:
            ry = str(m.get("releaseInfo") or m.get("year") or "")
            ym = re.search(r"(19\d{2}|20\d{2})", ry)
            if ym:
                diff = abs(int(ym.group(1)) - year)
                if diff == 0:
                    sc += 12.0
                elif diff == 1:
                    sc += 5.0
                elif diff > 3:
                    sc -= 25.0
        if sc > best_sc:
            best_sc = sc
            best = m

    if not best or best_sc < 75.0:
        return None

    imdb_id = str(best.get("id") or "")
    if not imdb_id.startswith("tt"):
        return None

    md = fetch_json(f"https://v3-cinemeta.strem.io/meta/{stype}/{imdb_id}.json", timeout=10)
    meta = (md or {}).get("meta") or best
    tmdb_id = meta.get("moviedb_id")
    if not tmdb_id or not str(tmdb_id).isdigit():
        return None
    tmdb_id = int(tmdb_id)

    if (kind, tmdb_id) in seen_tmdb:
        return None

    # Verify series actually has episodes on panel.greentv.uk (never publish empty series!)
    if kind == "series":
        pv = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/tv/{tmdb_id}?lang=ar", timeout=12)
        if not pv or not (pv.get("episodes") or []):
            return None

    en_name = str(meta.get("name") or best.get("name") or q).strip()
    if norm_title(en_name) in seen_norm:
        return None

    poster = str(meta.get("poster") or best.get("poster") or it.get("poster") or "").strip()
    if not poster:
        poster = f"https://images.metahub.space/poster/medium/{imdb_id}/img"
    ry = str(meta.get("releaseInfo") or best.get("releaseInfo") or year or "")
    ym = re.search(r"(19\d{2}|20\d{2})", ry)
    final_year = int(ym.group(1)) if ym else year
    try:
        rating = round(float(meta.get("imdbRating") or best.get("imdbRating") or 0), 1)
    except Exception:
        rating = 0.0

    rec = {
        "t": tmdb_id,
        "i": imdb_id,
        "n": en_name,
        "a": raw_title,
        "g": group,
        "k": kind,
        "p": poster,
        "y": final_year,
        "r": rating,
    }
    if kind == "movie":
        rec["u"] = f"vidsrc:movie:{tmdb_id}:ar"
    return rec


def main() -> int:
    t0 = time.monotonic()
    with open(RAW_PATH, encoding="utf-8") as f:
        raw = json.load(f)
    print(f"Loaded {len(raw)} raw FaselHD items from {RAW_PATH}", flush=True)

    seen_tmdb, seen_norm = load_existing_keys()

    # Pre-dedupe raw items by normalized query + kind
    unique_raw = []
    seen_q: set[tuple[str, str]] = set()
    for it in raw:
        q, _ = extract_query_and_year(it.get("title") or "")
        qn = norm_title(q)
        kind = "series" if it.get("kind") == "series" else "movie"
        if not qn or qn in seen_norm or (kind, qn) in seen_q:
            continue
        seen_q.add((kind, qn))
        unique_raw.append(it)
    print(f"After pre-dedupe: {len(unique_raw)} missing candidates to resolve via Cinemeta + Plus+", flush=True)

    resolved: list[dict] = []
    with cf.ThreadPoolExecutor(max_workers=20) as ex:
        futs = [ex.submit(resolve_item, it, seen_tmdb, seen_norm) for it in unique_raw]
        for fut in cf.as_completed(futs):
            r = fut.result()
            if r:
                resolved.append(r)

    # Strict final deduplication by (kind, tmdb_id)
    movies: list[dict] = []
    series: list[dict] = []
    final_seen: set[tuple[str, int]] = set()
    for r in resolved:
        key = (r["k"], r["t"])
        if key in final_seen:
            continue
        final_seen.add(key)
        if r["k"] == "movie":
            movies.append(r)
        else:
            series.append(r)

    movies.sort(key=lambda x: (-(x.get("y") or 0), -(x.get("r") or 0)))
    series.sort(key=lambda x: (-(x.get("y") or 0), -(x.get("r") or 0)))

    mg: dict[str, int] = {}
    for m in movies:
        mg[m["g"]] = mg.get(m["g"], 0) + 1
    sg: dict[str, int] = {}
    for s in series:
        sg[s["g"]] = sg.get(s["g"], 0) + 1

    out = {
        "updated_at": int(time.time()),
        "source": "faselhd.cc (Cloudflare-bypassed, deduplicated, Plus+ 1080p AR)",
        "movies_count": len(movies),
        "series_count": len(series),
        "movie_groups": mg,
        "series_groups": sg,
        "movies": movies,
        "series": series,
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    dt = round(time.monotonic() - t0, 1)
    print(f"Done in {dt}s -> {OUT_PATH}: {len(movies)} movies {mg}, {len(series)} series {sg}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
