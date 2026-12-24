#!/usr/bin/env python3
"""Pull animated & Disney movies from laroza-tv.quest (7-aflammdblgh & anime-movies-7),
resolve exact IMDb/TMDB metadata via Cinemeta, verify playback servers via panel.greentv.uk,
map Disney+ sub-brands (pixar/marvel/starwars/disney/animation/plus) using vod/disney.json,
and output vod/laroza_disney.json with zero duplicates.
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

BASE = "https://laroza-tv.quest"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "vod", "laroza_disney.json")
CACHE_OUT = os.path.join(ROOT, "vod", "laroza_disney_cache.json")
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "ar,en;q=0.9",
}
RETRY_BAD_SECS = 3 * 86400
MAX_RELEASED_YEAR = 2025

SECTIONS = [
    ("7-aflammdblgh", 12),
    ("anime-movies-7", 12),
]

GENRE_MAP = [
    ("kids", re.compile(r"animation|family|kids|children", re.I)),
    ("anime", re.compile(r"anime", re.I)),
    ("action", re.compile(r"action|adventure", re.I)),
    ("comedy", re.compile(r"comedy", re.I)),
    ("scifi", re.compile(r"sci-?fi|science[- ]fiction|fantasy", re.I)),
    ("drama", re.compile(r"drama", re.I)),
    ("thriller", re.compile(r"thriller|mystery", re.I)),
    ("romance", re.compile(r"romance", re.I)),
    ("crime", re.compile(r"crime", re.I)),
    ("doc", re.compile(r"documentary|biography|history", re.I)),
]

HEB_RE = re.compile(r"[\u0590-\u05ff]")
STRIP_PREFIX_RE = re.compile(r"^(?:فيلم|كرتون|انمي|أنمي|مسلسل)\s+", re.I)
CUT_AFTER_RE = re.compile(
    r"\s+(?:مدبلج[ةه]?|مترجم[ةه]?|HD|WEB-?DL|BluRay|1080p|720p|اون\s*لاين|أون\s*لاين|كامل).*$",
    re.I,
)


def fetch_text(url: str, timeout: int = 18, tries: int = 2) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == tries - 1:
                return ""
            time.sleep(1.0)
    return ""


def fetch_json(url: str, timeout: int = 15, tries: int = 2) -> dict | None:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if i == tries - 1:
                return None
            time.sleep(0.8)
    return None


def norm_title(s: str) -> str:
    s = html.unescape(s or "").lower()
    s = re.sub(r"[^0-9a-z\u0600-\u06ff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_movie(raw: str) -> tuple[str, str, int]:
    t = html.unescape(raw or "").strip()
    if not re.match(r"^(?:فيلم|كرتون|انمي|أنمي)", t):
        return "", "", 0
    ym = re.search(r"\b(19\d{2}|20[0-3]\d)\b", t)
    yr = int(ym.group(1)) if ym else 0
    t = STRIP_PREFIX_RE.sub("", t).strip()
    t = CUT_AFTER_RE.sub("", t).strip()
    t = re.sub(r"\b(19\d{2}|20[0-3]\d)\b", " ", t)
    t = re.sub(r"[()\[\]]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" -:|–—")
    # Extract Arabic title (before English) if present
    ar = re.sub(r"[A-Za-z0-9:;&'\".,!?/+-]+", " ", t)
    ar = re.sub(r"\s+", " ", ar).strip(" -:|–—")
    # Extract English title
    eng = re.sub(r"[\u0600-\u06ff]+", " ", t)
    eng = re.sub(r"\s+", " ", eng).strip(" -:|–—")
    if len(eng) >= 2 and re.search(r"[A-Za-z]{2,}", eng):
        return eng, ar, yr
    return "", "", 0


def scrape_laroza() -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for cat, max_p in SECTIONS:
        for p in range(1, max_p + 1):
            u = f"{BASE}/category.php?cat={cat}&page={p}" if p > 1 else f"{BASE}/category.php?cat={cat}"
            h = fetch_text(u, timeout=18, tries=2)
            if not h:
                break
            titles = re.findall(r'title="([^"]{6,180})"', h)
            found_on_page = 0
            for raw in titles:
                eng, ar, yr = extract_movie(raw)
                if not eng:
                    continue
                found_on_page += 1
                k = f"{norm_title(eng)}|{yr}"
                if k in seen:
                    continue
                seen.add(k)
                out.append({"key": k, "eng": eng, "ar": ar, "yr": yr, "cat": cat})
            if found_on_page == 0:
                break
    print(f"Laroza unique movie candidates: {len(out)}", flush=True)
    return out


def load_disney_brands() -> dict[int, str]:
    m: dict[int, str] = {}
    try:
        dj = json.load(open(os.path.join(ROOT, "vod", "disney.json"), encoding="utf-8"))
        for tid, b in (dj.get("tmdb_m") or {}).items():
            if str(tid).isdigit():
                m[int(tid)] = str(b)
    except Exception:
        pass
    return m


def map_genres(items: list[str]) -> list[str]:
    joined = " ".join(items or [])
    return [code for code, rx in GENRE_MAP if rx.search(joined)]


def resolve_movie(cand: dict, dbrands: dict[int, str]) -> dict:
    now = int(time.time())
    eng = cand["eng"]
    yr = int(cand.get("yr") or 0)
    if yr > MAX_RELEASED_YEAR:
        return {"ok": False, "ts": now}

    d = fetch_json(f"https://v3-cinemeta.strem.io/catalog/movie/top/search={urllib.parse.quote(eng)}.json", timeout=15)
    metas = (d or {}).get("metas") or []
    qn = norm_title(eng)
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
        if my > MAX_RELEASED_YEAR:
            continue
        if cn == qn:
            sc = 100.0
        elif cn.startswith(qn) or qn.startswith(cn):
            sc = 75.0 * min(len(qn), len(cn)) / max(len(qn), len(cn))
        else:
            qt, ct = set(qn.split()), set(cn.split())
            ov = len(qt & ct) / max(len(qt), len(ct)) if (qt and ct) else 0.0
            sc = 65.0 * ov if ov >= 0.65 else 0.0
        if yr and my:
            if abs(yr - my) <= 1:
                sc += 15.0
            elif abs(yr - my) >= 4:
                sc -= 25.0
        if sc > best_sc:
            best_sc = sc
            best = m
    if not best or best_sc < 65.0:
        return {"ok": False, "ts": now}

    imdb_id = str(best.get("id") or "")
    if not imdb_id.startswith("tt"):
        return {"ok": False, "ts": now}

    md = fetch_json(f"https://v3-cinemeta.strem.io/meta/movie/{imdb_id}.json", timeout=15)
    meta = (md or {}).get("meta") or best
    tmdb_id = meta.get("moviedb_id")
    if not tmdb_id or not str(tmdb_id).isdigit():
        return {"ok": False, "ts": now}
    tmdb_id = int(tmdb_id)

    my = 0
    ym = re.match(r"(\d{4})", str(meta.get("releaseInfo") or ""))
    if ym:
        my = int(ym.group(1))
    if my > MAX_RELEASED_YEAR:
        return {"ok": False, "ts": now}

    # Verify playback servers on panel.greentv.uk
    pl = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/play?type=movie&id={tmdb_id}&lang=ar", timeout=20)
    srvs = {s.get("id") for s in ((pl or {}).get("servers") or [])}
    if not (srvs & {"vidfast", "vidsrcsu"}):
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id}

    rating = 0.0
    try:
        rating = round(float(meta.get("imdbRating") or 0), 1)
    except Exception:
        rating = 0.0

    en_name = str(meta.get("name") or eng).strip()
    ar_name = str(cand.get("ar") or "").strip()
    if HEB_RE.search(ar_name) or len(ar_name) < 2:
        ar_name = ""
    poster = meta.get("poster") or f"https://images.metahub.space/poster/medium/{imdb_id}/img"
    genres = map_genres(meta.get("genres") or [])
    if "kids" not in genres:
        genres.append("kids")
    brand = dbrands.get(tmdb_id, "animation")

    return {
        "ok": True,
        "ts": now,
        "t": tmdb_id,
        "i": imdb_id,
        "n": en_name,
        "a": ar_name,
        "y": my or yr,
        "p": poster,
        "g": genres,
        "r": rating,
        "b": brand,
    }


def main() -> int:
    workers = int(os.environ.get("LAROZA_WORKERS", "12"))
    dbrands = load_disney_brands()

    cache: dict[str, dict] = {}
    if os.path.exists(CACHE_OUT):
        try:
            cache = dict(json.load(open(CACHE_OUT, encoding="utf-8")) or {})
        except Exception:
            cache = {}

    cands = scrape_laroza()
    if not cands:
        print("ERROR: failed to scrape laroza-tv.quest", flush=True)
        return 1

    now = int(time.time())
    todo = []
    for c in cands:
        ent = cache.get(c["key"])
        if ent and ent.get("ok"):
            continue
        if ent and not ent.get("ok") and (now - int(ent.get("ts") or 0)) < RETRY_BAD_SECS:
            continue
        todo.append(c)

    print(f"Resolving {len(todo)} new/stale out of {len(cands)} candidates...", flush=True)
    if todo:
        with cf.ThreadPoolExecutor(workers) as ex:
            futs = {ex.submit(resolve_movie, c, dbrands): c for c in todo}
            done = 0
            ok_n = 0
            for fut in cf.as_completed(futs):
                c = futs[fut]
                try:
                    res = fut.result()
                except Exception:
                    res = {"ok": False, "ts": now}
                cache[c["key"]] = res
                done += 1
                if res.get("ok"):
                    ok_n += 1
                if done % 50 == 0 or done == len(todo):
                    print(f"  {done}/{len(todo)} resolved (verified_ok={ok_n})", flush=True)

    seen_tids: set[int] = set()
    movies: list[dict] = []
    brand_counts: dict[str, int] = {}
    for c in cands:
        ent = cache.get(c["key"])
        if not ent or not ent.get("ok"):
            continue
        tid = int(ent["t"])
        if tid in seen_tids:
            continue
        seen_tids.add(tid)
        item = {"t": tid, "i": ent.get("i", ""), "n": ent.get("n", ""), "b": ent.get("b", "animation")}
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
        brand_counts[item["b"]] = brand_counts.get(item["b"], 0) + 1

    payload = {
        "updated_at": int(time.time()),
        "source": "laroza-tv.quest",
        "count": len(movies),
        "brands": brand_counts,
        "movies": movies,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    with open(CACHE_OUT, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))
    print("DONE:", len(movies), "movies", brand_counts, "->", OUT, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
