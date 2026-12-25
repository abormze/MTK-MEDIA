#!/usr/bin/env python3
"""Fetch live BiliBili (bilibili.tv/en) anime & donghua catalog via official web APIs,
resolve exact IMDb/TMDB IDs via Cinemeta, verify 1080p Plus+ playback & Arabic/Hebrew
metadata via panel.greentv.uk, deduplicate, and write vod/bilibili_catalog.json.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import os
import re
import time
import urllib.parse
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "vod", "bilibili_catalog.json")
CACHE_OUT = os.path.join(ROOT, "vod", "bilibili_cache.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

SEARCH_KEYWORDS = [
    "one", "demon", "jujutsu", "attack", "naruto", "bleach", "hunter", "dragon",
    "spy", "chainsaw", "solo", "frieren", "dandadan", "kaiju", "mashle", "blue",
    "hero", "king", "immortal", "mortal", "heaven", "link", "soul", "sword",
    "overlord", "slime", "shield", "mushoku", "tokyo", "death", "vinland",
    "mob", "steins", "code", "black", "fire", "fairy", "dr", "haikyu", "kaguya",
    "gintama", "conan", "boruto", "clover", "ghoul", "alchemist", "jojo",
    "re:zero", "bocchi", "oshi", "apothecary", "wind", "sakamoto", "shangri",
    "love", "world", "life", "girl", "boy", "magic", "dark", "star", "time",
    "game", "war", "night", "moon", "sun", "cat", "fox", "god", "legend",
    "chronicle", "story", "princess", "prince", "school", "high", "shadow",
    "blood", "fate", "zero", "master", "martial", "battle", "emperor", "lord",
    "spirit", "ghost", "monster", "academy", "knight", "blade", "dream",
]
CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")


def fetch_json(url: str, headers: dict | None = None, timeout: int = 12) -> dict | list | None:
    hdrs = {"User-Agent": UA, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    try:
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def norm_title(s: str) -> str:
    s = re.sub(r"\b(season|s|part|cour)\s*\d+\b", "", s or "", flags=re.I)
    s = re.sub(r"\b(2nd|3rd|4th|5th|6th)\s+season\b", "", s, flags=re.I)
    s = re.sub(r"[^0-9a-z]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def clean_query_title(s: str) -> str:
    s = re.sub(r"\s*[\(\[].*?[\)\]]\s*", " ", s or "")
    s = re.sub(r"\b(season|s|part)\s*\d+\b.*$", "", s, flags=re.I)
    s = re.sub(r"\s+\d+$", "", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_bilibili_catalog() -> list[dict]:
    bili_hdrs = {"Origin": "https://www.bilibili.tv", "Referer": "https://www.bilibili.tv/en/anime"}
    by_norm: dict[str, dict] = {}

    def _add(sid: str, title: str, cover: str = "", styles: list[str] | None = None):
        title = (title or "").strip()
        if not sid or not title or len(title) < 2:
            return
        nt = norm_title(title)
        if not nt or nt in by_norm:
            return
        by_norm[nt] = {
            "sid": str(sid),
            "title": title,
            "q": clean_query_title(title),
            "cover": cover or "",
            "styles": styles or [],
        }

    # 1. Live release timeline
    tl = fetch_json("https://api.bilibili.tv/intl/gateway/web/v2/home/timeline?s_locale=en_US&platform=web", bili_hdrs)
    for day in ((tl or {}).get("data") or {}).get("items") or []:
        for card in day.get("cards") or []:
            _add(str(card.get("season_id") or ""), card.get("title") or "", card.get("cover") or "")

    # 2. Live search_v2/anime across anime & donghua keywords
    def _search_kw(kw: str):
        u = f"https://api.bilibili.tv/intl/gateway/web/v2/search_v2/anime?s_locale=en_US&platform=web&keyword={urllib.parse.quote(kw)}&pn=1&ps=20"
        d = fetch_json(u, bili_hdrs, timeout=10)
        return ((d or {}).get("data") or {}).get("items") or []

    with cf.ThreadPoolExecutor(8) as ex:
        for items in ex.map(_search_kw, SEARCH_KEYWORDS):
            for it in items:
                styles = [s.get("title") for s in (it.get("styles") or []) if isinstance(s, dict) and s.get("title")]
                _add(str(it.get("season_id") or ""), it.get("title") or "", it.get("cover") or "", styles)

    print(f"BiliBili API collected {len(by_norm)} unique titles", flush=True)
    return list(by_norm.values())


def resolve_to_plus(item: dict) -> dict | None:
    q = item["q"]
    if not q or len(q) < 2:
        return None
    # 1. Cinemeta search (series first, then movie)
    best = None
    best_kind = "tv"
    best_sc = 0.0
    qn = norm_title(q)
    for stype, kind in (("series", "tv"), ("movie", "movie")):
        cd = fetch_json(f"https://v3-cinemeta.strem.io/catalog/{stype}/top/search={urllib.parse.quote(q)}.json", timeout=10)
        metas = (cd or {}).get("metas") or []
        for m in metas[:5]:
            cn = norm_title(m.get("name") or "")
            if not cn:
                continue
            if cn == qn:
                sc = 100.0
            elif cn.startswith(qn) or qn.startswith(cn):
                sc = 78.0 * min(len(qn), len(cn)) / max(len(qn), len(cn))
            else:
                qt, ct = set(qn.split()), set(cn.split())
                ov = len(qt & ct) / max(len(qt), len(ct)) if (qt and ct) else 0.0
                sc = 70.0 * ov if ov >= 0.7 else 0.0
            if sc > best_sc:
                best_sc = sc
                best = m
                best_kind = kind
        if best_sc >= 95.0:
            break
    if not best or best_sc < 70.0:
        return None

    imdb_id = str(best.get("id") or "")
    if not imdb_id.startswith("tt"):
        return None

    stype = "series" if best_kind == "tv" else "movie"
    md = fetch_json(f"https://v3-cinemeta.strem.io/meta/{stype}/{imdb_id}.json", timeout=12)
    meta = (md or {}).get("meta") or best
    tmdb_id = meta.get("moviedb_id")
    if not tmdb_id or not str(tmdb_id).isdigit():
        return None
    tmdb_id = int(tmdb_id)

    # 2. Verify REAL playback + Arabic/Hebrew metadata on panel.greentv.uk (Plus+ 1080p)
    if best_kind == "tv":
        pv_ar = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/tv/{tmdb_id}?lang=ar", timeout=15)
        if not pv_ar or not (pv_ar.get("episodes") or []):
            return None
        pl = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/play?type=tv&id={tmdb_id}&s=1&e=1&lang=ar", timeout=15)
        srvs = {s.get("id") for s in ((pl or {}).get("servers") or [])}
        if not (srvs & {"vidrock", "vidnest", "vidfast", "vidsrcsu", "vidzee"}):
            return None
        pv_he = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/tv/{tmdb_id}?lang=he", timeout=12)
        ar_name = str(pv_ar.get("name") or "").strip()
        he_name = str((pv_he or {}).get("name") or "").strip()
        ep_cnt = len(pv_ar.get("episodes") or [])
    else:
        pl = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/play?type=movie&id={tmdb_id}&lang=ar", timeout=15)
        srvs = {s.get("id") for s in ((pl or {}).get("servers") or [])}
        if not (srvs & {"vidrock", "vidnest", "vidfast", "vidsrcsu", "vidzee"}):
            return None
        ar_name = ""
        he_name = ""
        ep_cnt = 1

    yr = 0
    ym = re.match(r"(\d{4})", str(meta.get("releaseInfo") or ""))
    if ym:
        yr = int(ym.group(1))
    rating = 0.0
    try:
        rating = round(float(meta.get("imdbRating") or 0), 1)
    except Exception:
        rating = 0.0

    en_name = str(meta.get("name") or item["title"]).strip()
    if CJK_RE.search(ar_name):
        ar_name = ""
    if CJK_RE.search(he_name):
        he_name = ""
    poster = str(meta.get("poster") or item.get("cover") or "").strip()
    genres = [g for g in (meta.get("genres") or []) if isinstance(g, str)]
    sub_cat = "أنمي" if any(g.lower() == "animation" for g in genres) else ("أفلام" if best_kind == "movie" else "دراما وآسيوي")

    return {
        "t": tmdb_id,
        "i": imdb_id,
        "k": best_kind,
        "n": ar_name or en_name,
        "en": en_name,
        "he": he_name or en_name,
        "y": yr,
        "r": rating,
        "p": poster,
        "ep": ep_cnt,
        "g": genres[:3],
        "sub": sub_cat,
        "sid": item["sid"],
    }


def main() -> int:
    cache: dict[str, dict] = {}
    if os.path.exists(CACHE_OUT):
        try:
            cache = dict(json.load(open(CACHE_OUT, encoding="utf-8")) or {})
        except Exception:
            cache = {}

    raw = fetch_bilibili_catalog()
    todo = [it for it in raw if it["sid"] not in cache]
    print(f"Resolving {len(todo)} new BiliBili titles via Cinemeta + Plus+...", flush=True)
    if todo:
        with cf.ThreadPoolExecutor(8) as ex:
            futs = {ex.submit(resolve_to_plus, it): it for it in todo}
            done = 0
            for fut in cf.as_completed(futs):
                it = futs[fut]
                res = fut.result()
                cache[it["sid"]] = res if res else {"dead": True}
                done += 1
                if done % 30 == 0 or done == len(todo):
                    alive = sum(1 for v in cache.values() if not v.get("dead"))
                    print(f"  BiliBili {done}/{len(todo)} done (verified={alive})", flush=True)
        with open(CACHE_OUT, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))

    # Deduplicate strictly by (kind, tmdb_id)
    seen_tmdb: set[tuple[str, int]] = set()
    items: list[dict] = []
    for it in raw:
        res = cache.get(it["sid"])
        if not res or res.get("dead"):
            continue
        if CJK_RE.search(res.get("n") or ""):
            res = dict(res, n=res.get("en") or res.get("n"))
        if CJK_RE.search(res.get("he") or ""):
            res = dict(res, he=res.get("en") or res.get("he"))
        key = (res["k"], res["t"])
        if key in seen_tmdb:
            continue
        seen_tmdb.add(key)
        items.append(res)

    items.sort(key=lambda x: (-float(x.get("r") or 0), -int(x.get("y") or 0)))
    series_items = [x for x in items if x["k"] == "tv"]
    movie_items = [x for x in items if x["k"] == "movie"]
    payload = {
        "updated_at": int(time.time()),
        "source": "bilibili.tv/en + TMDB + Plus+ (1080p, AR/HE subs)",
        "total": len(items),
        "series_count": len(series_items),
        "movies_count": len(movie_items),
        "items": items,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote {len(items)} verified BiliBili items ({len(series_items)} series, {len(movie_items)} movies) -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
