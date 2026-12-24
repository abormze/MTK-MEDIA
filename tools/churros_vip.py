#!/usr/bin/env python3
"""Pull all major categories from churros.tv (series, movies, turkish, anime,
crime, kids, animation, action, drama, comedy, thriller, horror, documentary),
resolve exact IMDb/TMDB IDs via Cinemeta, verify playback servers (vidfast/vidsrcsu)
AND real Hebrew VTT subtitles on panel.greentv.uk, and output vod/churros_vip.json
with zero duplicates for the TV GREEN VIP section.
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

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "vod", "churros_vip.json")
CACHE_OUT = os.path.join(ROOT, "vod", "churros_vip_cache.json")
TR_CACHE = os.path.join(ROOT, "vod", "churros_turkish_he_cache.json")
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "he,en;q=0.9",
}
RETRY_BAD_SECS = 3 * 86400
MAX_YEAR = 2025

# (category_key, base_url, pages_to_scrape)
SECTIONS = [
    ("new", "https://churros.tv/series/", 1),
    ("new", "https://churros.tv/movies/", 1),
    ("series", "https://churros.tv/series/", 3),
    ("movies", "https://churros.tv/movies/", 3),
    ("turkish", "https://churros.tv/turkish-series/", 4),
    ("kids", "https://churros.tv/genre/kids/", 2),
    ("kids", "https://churros.tv/genre/animation/", 2),
    ("crime", "https://churros.tv/genre/crime/", 2),
    ("action", "https://churros.tv/genre/action/", 2),
    ("drama", "https://churros.tv/genre/drama/", 2),
    ("comedy", "https://churros.tv/genre/comedy/", 2),
    ("thriller", "https://churros.tv/genre/thriller/", 2),
    ("anime", "https://churros.tv/anime/", 2),
    ("horror", "https://churros.tv/genre/horror/", 2),
    ("doc", "https://churros.tv/genre/documentary/", 2),
]


def fetch_text(url: str, timeout: int = 14, tries: int = 2) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == tries - 1:
                return ""
            time.sleep(0.5)
    return ""


def fetch_json(url: str, timeout: int = 14, tries: int = 2) -> dict | None:
    txt = fetch_text(url, timeout=timeout, tries=tries)
    if not txt:
        return None
    try:
        return json.loads(txt)
    except Exception:
        return None


def norm_title(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-z\u0590-\u05ff]+", " ", html.unescape(s or "").lower())).strip()


def scrape_all_sections() -> list[dict]:
    by_url: dict[str, dict] = {}
    order: list[str] = []

    def _scrape_page(args):
        cat, base, p = args
        u = f"{base}?page={p}" if p > 1 else base
        h = fetch_text(u, timeout=14)
        if not h:
            return cat, []
        cards = re.findall(
            r'<a[^>]+href="(https://churros\.tv/(series|movie)/[^"]+)"[^>]*>.*?<h[234][^>]*>(.*?)</h[234]>',
            h,
            re.S,
        )
        out = []
        for su, kind, raw_t in cards:
            he = html.unescape(re.sub(r"<[^>]+>", "", raw_t)).strip()
            if he:
                out.append((su, "s" if kind == "series" else "m", he))
        return cat, out

    jobs = [(cat, base, p) for cat, base, maxp in SECTIONS for p in range(1, maxp + 1)]
    with cf.ThreadPoolExecutor(8) as ex:
        for cat, rows in ex.map(_scrape_page, jobs):
            for su, kind, he in rows:
                if su not in by_url:
                    by_url[su] = {"url": su, "kind": kind, "he": he, "cats": []}
                    order.append(su)
                if cat not in by_url[su]["cats"]:
                    by_url[su]["cats"].append(cat)
                # Also tag base kind category
                base_cat = "series" if kind == "s" else "movies"
                if base_cat not in by_url[su]["cats"]:
                    by_url[su]["cats"].append(base_cat)

    items = [by_url[u] for u in order]
    print(f"Churros VIP unique URLs scraped: {len(items)}", flush=True)
    return items


def fetch_en_title(it: dict) -> dict:
    sh = fetch_text(it["url"], timeout=14)
    m = re.search(r'title-en"[^>]*>([^<]{2,120})<', sh)
    it["en"] = html.unescape(m.group(1)).strip() if m else ""
    return it


def verify_item(it: dict) -> dict:
    now = int(time.time())
    en = it.get("en") or ""
    if not en:
        return {"ok": False, "ts": now}
    kind = it["kind"]
    cm_type = "series" if kind == "s" else "movie"

    d = fetch_json(
        f"https://v3-cinemeta.strem.io/catalog/{cm_type}/top/search={urllib.parse.quote(en)}.json",
        timeout=14,
    )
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

    md = fetch_json(f"https://v3-cinemeta.strem.io/meta/{cm_type}/{imdb_id}.json", timeout=14)
    meta = (md or {}).get("meta") or best
    tmdb_id = meta.get("moviedb_id")
    if not tmdb_id or not str(tmdb_id).isdigit():
        return {"ok": False, "ts": now}
    tmdb_id = int(tmdb_id)

    yr = 0
    ym = re.match(r"(\d{4})", str(meta.get("releaseInfo") or ""))
    if ym:
        yr = int(ym.group(1))
    if yr > MAX_YEAR:
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id}

    if kind == "s":
        tv = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/tv/{tmdb_id}?lang=he", timeout=16)
        if not tv or not (tv.get("episodes") or []):
            return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id}
        pl_url = f"https://panel.greentv.uk/api/v1/vidsrc/play?type=tv&id={tmdb_id}&s=1&e=1&lang=he"
    else:
        pl_url = f"https://panel.greentv.uk/api/v1/vidsrc/play?type=movie&id={tmdb_id}&lang=he"

    pl = fetch_json(pl_url, timeout=16)
    srvs = {s.get("id") for s in ((pl or {}).get("servers") or [])}
    if not (srvs & {"vidfast", "vidsrcsu"}):
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id}

    sub_url = str((pl or {}).get("sub_vtt") or "")
    sub_body = fetch_text(sub_url, timeout=14, tries=1) if sub_url else ""
    if "-->" not in sub_body:
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id, "no_he_sub": True}

    rating = 0.0
    try:
        rating = round(float(meta.get("imdbRating") or 0), 1)
    except Exception:
        rating = 0.0
    poster = meta.get("poster") or f"https://images.metahub.space/poster/medium/{imdb_id}/img"
    return {
        "ok": True,
        "ts": now,
        "k": kind,
        "t": tmdb_id,
        "i": imdb_id,
        "he": it["he"],
        "n": str(meta.get("name") or en).strip(),
        "y": yr,
        "p": poster,
        "r": rating,
    }


def main() -> int:
    cache: dict[str, dict] = {}
    if os.path.exists(CACHE_OUT):
        try:
            cache = dict(json.load(open(CACHE_OUT, encoding="utf-8")) or {})
        except Exception:
            cache = {}
    # Seed from Turkish cache if available
    if os.path.exists(TR_CACHE):
        try:
            tc = json.load(open(TR_CACHE, encoding="utf-8")) or {}
            for k, v in tc.items():
                if v.get("ok") and f"s:{k}" not in cache:
                    nv = dict(v)
                    nv["k"] = "s"
                    cache[f"s:{k}"] = nv
        except Exception:
            pass

    items = scrape_all_sections()
    if not items:
        print("ERROR: failed to scrape churros.tv", flush=True)
        return 1

    # Fetch English titles only for URLs not already cached by URL
    need_en = [it for it in items if it["url"] not in cache]
    print(f"Fetching English titles for {len(need_en)} pages...", flush=True)
    if need_en:
        with cf.ThreadPoolExecutor(10) as ex:
            list(ex.map(fetch_en_title, need_en))

    now = int(time.time())
    todo = []
    for it in items:
        ent_u = cache.get(it["url"])
        if ent_u and ent_u.get("ok"):
            continue
        if ent_u and not ent_u.get("ok") and (now - int(ent_u.get("ts") or 0)) < RETRY_BAD_SECS:
            continue
        en_key = f"{it['kind']}:{norm_title(it.get('en') or '')}"
        if it.get("en") and en_key in cache and cache[en_key].get("ok"):
            cache[it["url"]] = cache[en_key]
            continue
        if it.get("en"):
            todo.append(it)
        else:
            cache[it["url"]] = {"ok": False, "ts": now}

    print(f"Verifying {len(todo)} items (playback + Hebrew VTT subtitles)...", flush=True)
    if todo:
        with cf.ThreadPoolExecutor(4) as ex:
            futs = {ex.submit(verify_item, it): it for it in todo}
            done = 0
            ok_n = 0
            for fut in cf.as_completed(futs):
                it = futs[fut]
                try:
                    res = fut.result()
                except Exception:
                    res = {"ok": False, "ts": now}
                cache[it["url"]] = res
                done += 1
                if res.get("ok"):
                    ok_n += 1
                if done % 30 == 0 or done == len(todo):
                    print(f"  {done}/{len(todo)} checked (verified_he={ok_n})", flush=True)

    seen_keys: set[str] = set()
    out_items: list[dict] = []
    cat_counts: dict[str, int] = {}
    for it in items:
        ent = cache.get(it["url"])
        if not ent or not ent.get("ok"):
            continue
        dk = f"{ent['k']}:{ent['t']}"
        if dk in seen_keys:
            # Merge extra categories into existing item
            for ex_it in out_items:
                if f"{ex_it['k']}:{ex_it['t']}" == dk:
                    for c in it["cats"]:
                        if c not in ex_it["cats"]:
                            ex_it["cats"].append(c)
                    break
            continue
        seen_keys.add(dk)
        row = {
            "k": ent["k"],
            "t": int(ent["t"]),
            "i": ent["i"],
            "he": ent["he"],
            "n": ent["n"],
            "y": ent.get("y", 0),
            "p": ent.get("p", ""),
            "r": ent.get("r", 0),
            "cats": list(it["cats"]),
        }
        out_items.append(row)

    for r in out_items:
        for c in r["cats"]:
            cat_counts[c] = cat_counts.get(c, 0) + 1

    payload = {
        "updated_at": int(time.time()),
        "source": "churros.tv",
        "count": len(out_items),
        "cat_counts": cat_counts,
        "items": out_items,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    with open(CACHE_OUT, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))
    print(f"DONE: {len(out_items)} verified VIP items -> {OUT} | cats={cat_counts}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
