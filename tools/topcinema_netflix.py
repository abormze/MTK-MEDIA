#!/usr/bin/env python3
"""Pull Netflix series & movies from topcineema.guru and verify playback via Plus+ (TMDB/Cinemeta).

Outputs:
  vod/topcinema_netflix.json

Incremental cache:
  Previously resolved slugs are reused so scheduled runs only query newly added titles.
  Failed/unreleased slugs are retried after RETRY_BAD_SECS (3 days) so newly released items appear automatically.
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

BASE = "https://topcineema.guru"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vod", "topcinema_netflix.json")
CACHE_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vod", "topcinema_netflix_cache.json")
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "ar,en;q=0.9",
}
RETRY_BAD_SECS = 3 * 86400

GENRE_MAP = [
    ("crime", re.compile(r"crime|detective|police|heist|mafia|جريمة", re.I)),
    ("thriller", re.compile(r"thriller|mystery|suspense|غموض|إثارة|اثارة", re.I)),
    ("action", re.compile(r"action|adventure|war|western|أكشن|اكشن|مغامرة|حرب", re.I)),
    ("scifi", re.compile(r"sci-?fi|science fiction|fantasy|خيال|فانتازيا", re.I)),
    ("horror", re.compile(r"horror|رعب", re.I)),
    ("comedy", re.compile(r"comedy|كوميديا|كوميدي", re.I)),
    ("romance", re.compile(r"romance|رومانسي", re.I)),
    ("drama", re.compile(r"drama|دراما", re.I)),
    ("doc", re.compile(r"documentary|biography|history|وثائقي|سيرة|تاريخي", re.I)),
    ("reality", re.compile(r"reality|game-?show|talk-?show|واقع", re.I)),
    ("anime", re.compile(r"anime|انمي|أنمي", re.I)),
    ("kids", re.compile(r"animation|family|kids|كرتون|عائلي|أطفال", re.I)),
]

CARD_RE = re.compile(
    r'<div class="Small--Box">\s*<a[^>]+href="(https://topcineema\.guru/[^"]+)"[^>]+title="([^"]+)"[^>]*>(.*?)</a>\s*</div>',
    re.S | re.I,
)
STRIP_RE = re.compile(
    r"(?:^|\s)(?:مسلسل|فيلم|انمي|أنمي|كرتون|برنامج|مترجم|مترجمة|مدبلج|مدبلجة|اون\s*لاين|أون\s*لاين|كامل|كاملة|جديد|HD|WEB-?DL|1080p|720p|BluRay|الموسم\s+\S+|الجزء\s+\S+|Season\s*\d+|S\d+)(?=\s|$)",
    re.I,
)


def fetch_text(url: str, timeout: int = 20, tries: int = 3) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))
    return ""


def fetch_json(url: str, timeout: int = 18, tries: int = 2) -> dict | None:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if i == tries - 1:
                return None
            time.sleep(1.0)
    return None


def norm_title(s: str) -> str:
    s = html.unescape(s or "").lower()
    s = re.sub(r"[^0-9a-z\u0600-\u06ff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def clean_card_title(raw: str) -> tuple[str, int]:
    t = html.unescape(raw or "").strip()
    yr = 0
    m = re.search(r"\b(19\d{2}|20[0-3]\d)\b", t)
    if m:
        yr = int(m.group(1))
    t = re.sub(r"\b(19\d{2}|20[0-3]\d)\b", " ", t)
    t = STRIP_RE.sub(" ", t)
    t = re.sub(r"[()\[\]|:–—-]+$", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t, yr


def map_genres(items: list[str]) -> list[str]:
    joined = " ".join(items or [])
    out = []
    for code, rx in GENRE_MAP:
        if rx.search(joined):
            out.append(code)
    return out


def parse_listing_page(html_text: str) -> tuple[list[dict], int]:
    cards = []
    for href, title, body in CARD_RE.findall(html_text):
        pm = re.search(r'data-src="([^"]+)"', body) or re.search(r'<img[^>]+src="([^"]+)"', body)
        poster = pm.group(1) if pm else ""
        if poster.endswith("/cover.jpg"):
            poster = ""
        tags = [html.unescape(x).strip() for x in re.findall(r"<li>([^<]+)</li>", body)]
        slug = urllib.parse.unquote(href.rstrip("/").split("/")[-1])
        clean, yr = clean_card_title(title)
        cards.append(
            {
                "slug": slug,
                "url": href,
                "raw": html.unescape(title).strip(),
                "clean": clean,
                "year": yr,
                "poster": poster,
                "tags": tags,
            }
        )
    pages = [int(p) for p in re.findall(r"/page/(\d+)/", html_text)]
    return cards, max(pages, default=1)


def scrape_section(path: str, max_pages: int = 40) -> list[dict]:
    first_url = f"{BASE}/{path.strip('/')}/"
    try:
        h1 = fetch_text(first_url)
    except Exception as e:
        print(f"WARN: failed {first_url}: {e}", flush=True)
        return []
    cards, total_pages = parse_listing_page(h1)
    total_pages = min(total_pages, max_pages)
    print(f"Section {path}: page 1 -> {len(cards)} cards, total_pages={total_pages}", flush=True)
    if total_pages > 1:
        urls = [f"{BASE}/{path.strip('/')}/page/{p}/" for p in range(2, total_pages + 1)]

        def _get_page(u: str) -> list[dict]:
            try:
                c, _ = parse_listing_page(fetch_text(u, timeout=20, tries=2))
                return c
            except Exception:
                return []

        with cf.ThreadPoolExecutor(6) as ex:
            for page_cards in ex.map(_get_page, urls):
                cards.extend(page_cards)

    seen: set[str] = set()
    uniq = []
    for c in cards:
        if c["slug"] in seen or not c["clean"]:
            continue
        seen.add(c["slug"])
        uniq.append(c)
    print(f"Section {path}: total unique cards={len(uniq)}", flush=True)
    return uniq


def score_match(query_clean: str, query_year: int, cand_name: str, cand_rel: str) -> float:
    qn = norm_title(query_clean)
    cn = norm_title(cand_name)
    if not qn or not cn:
        return 0.0
    score = 0.0
    if qn == cn:
        score = 100.0
    elif cn.startswith(qn) or qn.startswith(cn):
        ratio = min(len(qn), len(cn)) / max(len(qn), len(cn))
        score = 70.0 * ratio
    else:
        qt = set(qn.split())
        ct = set(cn.split())
        if not qt or not ct:
            return 0.0
        overlap = len(qt & ct) / max(len(qt), len(ct))
        if overlap < 0.6:
            return 0.0
        score = 65.0 * overlap
    cy = 0
    m = re.match(r"(\d{4})", str(cand_rel or ""))
    if m:
        cy = int(m.group(1))
    if query_year and cy:
        diff = abs(query_year - cy)
        if diff == 0:
            score += 20.0
        elif diff == 1:
            score += 10.0
        elif diff >= 3:
            score -= 25.0
    return score


def resolve_item(card: dict, kind: str) -> dict:
    """Resolve a TopCinema card to TMDB + IMDb via Cinemeta and verify on panel.greentv.uk."""
    now = int(time.time())
    q = card["clean"]
    # Strip trailing Arabic words if English title is present
    eng = re.sub(r"[\u0600-\u06ff]+", " ", q).strip()
    eng = re.sub(r"\s+", " ", eng)
    search_q = eng if len(eng) >= 2 else q
    if not search_q:
        return {"ok": False, "ts": now}

    u = f"https://v3-cinemeta.strem.io/catalog/{kind}/top/search={urllib.parse.quote(search_q)}.json"
    d = fetch_json(u, timeout=15)
    metas = (d or {}).get("metas") or []
    best = None
    best_score = 0.0
    for m in metas[:8]:
        sc = score_match(search_q, card["year"], m.get("name") or "", m.get("releaseInfo") or "")
        if sc > best_score:
            best_score = sc
            best = m
    if not best or best_score < 58.0:
        return {"ok": False, "ts": now}

    imdb_id = str(best.get("id") or "")
    if not imdb_id.startswith("tt"):
        return {"ok": False, "ts": now}

    meta_d = fetch_json(f"https://v3-cinemeta.strem.io/meta/{kind}/{imdb_id}.json", timeout=15)
    meta = (meta_d or {}).get("meta") or best
    tmdb_id = meta.get("moviedb_id")
    if not tmdb_id or not str(tmdb_id).isdigit():
        return {"ok": False, "ts": now}
    tmdb_id = int(tmdb_id)

    # Verify playable on panel.greentv.uk
    ar_name = ""
    if kind == "series":
        pv = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/tv/{tmdb_id}?lang=ar", timeout=20)
        if not pv or not (pv.get("episodes") or []):
            return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id}
        ar_name = str(pv.get("name") or "").strip()
    else:
        pv = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/play?type=movie&id={tmdb_id}&lang=ar", timeout=20)
        if not pv or not (pv.get("servers") or []):
            return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id}

    yr = card["year"]
    if not yr:
        ym = re.match(r"(\d{4})", str(meta.get("releaseInfo") or ""))
        if ym:
            yr = int(ym.group(1))
    if yr and yr >= 2026:
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id}

    rating = 0.0
    try:
        rating = round(float(meta.get("imdbRating") or 0), 1)
    except Exception:
        rating = 0.0

    genres = map_genres((meta.get("genres") or []) + card["tags"])
    poster = meta.get("poster") or card["poster"] or f"https://images.metahub.space/poster/medium/{imdb_id}/img"
    en_name = str(meta.get("name") or search_q).strip()
    disp = ar_name if (ar_name and re.search(r"[\u0600-\u06ff]", ar_name)) else en_name

    return {
        "ok": True,
        "ts": now,
        "t": tmdb_id,
        "i": imdb_id,
        "n": en_name,
        "a": disp if disp != en_name else "",
        "y": yr,
        "p": poster,
        "g": genres,
        "r": rating,
    }


def process_section(cards: list[dict], kind: str, cache: dict[str, dict], workers: int = 12) -> list[dict]:
    now = int(time.time())
    to_resolve = []
    for c in cards:
        ck = f"{kind}:{c['slug']}"
        ent = cache.get(ck)
        if ent and ent.get("ok"):
            continue
        if ent and not ent.get("ok") and (now - int(ent.get("ts") or 0)) < RETRY_BAD_SECS:
            continue
        to_resolve.append(c)

    print(f"Resolving {kind}: {len(to_resolve)} new/stale out of {len(cards)} cards", flush=True)
    if to_resolve:
        with cf.ThreadPoolExecutor(workers) as ex:
            futs = {ex.submit(resolve_item, c, kind): c for c in to_resolve}
            done = 0
            ok_n = 0
            for fut in cf.as_completed(futs):
                c = futs[fut]
                ck = f"{kind}:{c['slug']}"
                try:
                    res = fut.result()
                except Exception:
                    res = {"ok": False, "ts": now}
                cache[ck] = res
                done += 1
                if res.get("ok"):
                    ok_n += 1
                if done % 50 == 0 or done == len(to_resolve):
                    print(f"  [{kind}] {done}/{len(to_resolve)} resolved (ok={ok_n})", flush=True)

    # Assemble newest-first list preserving TopCinema order
    seen_tmdb: set[int] = set()
    out = []
    for c in cards:
        ent = cache.get(f"{kind}:{c['slug']}")
        if not ent or not ent.get("ok"):
            continue
        tid = int(ent["t"])
        if tid in seen_tmdb:
            continue
        seen_tmdb.add(tid)
        item = {
            "t": tid,
            "i": ent.get("i", ""),
            "n": ent.get("n", ""),
        }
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
        out.append(item)
    return out


def main() -> int:
    max_s = int(os.environ.get("TOPCINEMA_SERIES_PAGES", "35"))
    max_m = int(os.environ.get("TOPCINEMA_MOVIES_PAGES", "20"))
    workers = int(os.environ.get("TOPCINEMA_WORKERS", "12"))

    old = {}
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding="utf-8") as f:
                old = json.load(f)
        except Exception:
            old = {}

    cache: dict[str, dict] = {}
    if os.path.exists(CACHE_OUT):
        try:
            with open(CACHE_OUT, encoding="utf-8") as f:
                cache = dict(json.load(f) or {})
        except Exception:
            cache = {}
    elif old.get("_cache"):
        cache = dict(old.get("_cache") or {})
    series_cards = scrape_section("netflix-series", max_pages=max_s)
    movies_cards = scrape_section("netflix-movies", max_pages=max_m)

    if not series_cards and not movies_cards:
        print("ERROR: failed to scrape both sections; preserving existing output", flush=True)
        return 1

    series_out = process_section(series_cards, "series", cache, workers=workers) if series_cards else (old.get("series") or [])
    movies_out = process_section(movies_cards, "movie", cache, workers=workers) if movies_cards else (old.get("movies") or [])

    # Safety guard: never wipe existing catalog on partial outage
    if old.get("series") and len(series_out) < len(old["series"]) * 0.5:
        series_out = old["series"]
    if old.get("movies") and len(movies_out) < len(old["movies"]) * 0.5:
        movies_out = old["movies"]

    payload = {
        "updated_at": int(time.time()),
        "source": "topcineema.guru",
        "series_count": len(series_out),
        "movies_count": len(movies_out),
        "series": series_out,
        "movies": movies_out,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    with open(CACHE_OUT, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))
    print(f"DONE: series={len(series_out)} movies={len(movies_out)} cache={len(cache)} -> {OUT}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
