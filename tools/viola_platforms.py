#!/usr/bin/env python3
"""Pull active series from hq.vio-la.com, map them to TV GREEN streaming platforms,
verify real episodes & playback servers via panel.greentv.uk, and output vod/viola_platforms.json.

Platforms supported:
  netflix, disney, appletv, prime, hbomax, hulu, paramount, peacock, bbcone, channel4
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

BASE = "https://hq.vio-la.com"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "vod", "viola_platforms.json")
CACHE_OUT = os.path.join(ROOT, "vod", "viola_platforms_cache.json")
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "ar,en;q=0.9",
}
RETRY_BAD_SECS = 3 * 86400

# Categories to crawl on hq.vio-la.com: (cat_slug, max_pages)
SECTIONS = [
    ("Israeliseries", 5),
    ("moslslat2026", 15),
    ("moslslatajnbyahmotrjma", 45),
    ("koreandrama", 15),
]

NET_MAP = [
    ("netflix", re.compile(r"\bnetflix\b", re.I)),
    ("disney", re.compile(r"\bdisney\+?\b|\bdisney channel\b|\bdisney xd\b", re.I)),
    ("appletv", re.compile(r"\bapple\s*tv\+?\b", re.I)),
    ("prime", re.compile(r"\bprime\s*video\b|\bamazon\b|\bfreevee\b", re.I)),
    ("hbomax", re.compile(r"\bhbo\b|\bmax\b", re.I)),
    ("hulu", re.compile(r"\bhulu\b", re.I)),
    ("paramount", re.compile(r"\bparamount\+?\b|\bshowtime\b", re.I)),
    ("peacock", re.compile(r"\bpeacock\b", re.I)),
    ("bbcone", re.compile(r"\bbbc\s*(one|1|two|three|iplayer)\b", re.I)),
    ("channel4", re.compile(r"\bchannel\s*4\b|\be4\b", re.I)),
]

# International Netflix exclusives pinned at the top of Netflix (exact Top 1-10 order)
FORCE_PLATFORM = {
    69557:  ("netflix", "فوضى - Fauda"),
    96677:  ("netflix", "لوبين - Lupin"),
    93405:  ("netflix", "لعبة الحبار - Squid Game"),
    71446:  ("netflix", "لا كاسا دي بابيل - La Casa de Papel"),
    236235: ("netflix", "ذا جنتلمن - The Gentlemen"),
    63351:  ("netflix", "ناركوس - Narcos"),
    129552: ("netflix", "العميل الليلي - The Night Agent"),
    113988: ("netflix", "دامر - Dahmer"),
    1425:   ("netflix", "بيت من ورق - House of Cards"),
    63333:  ("netflix", "المملكة الأخيرة - The Last Kingdom"),
}

GENRE_MAP = [
    ("crime", re.compile(r"crime|detective|police|heist|mafia", re.I)),
    ("thriller", re.compile(r"thriller|mystery|suspense|espionage", re.I)),
    ("action", re.compile(r"action|adventure|war|western", re.I)),
    ("scifi", re.compile(r"sci-?fi|science[- ]fiction|fantasy|supernatural", re.I)),
    ("horror", re.compile(r"horror", re.I)),
    ("comedy", re.compile(r"comedy", re.I)),
    ("romance", re.compile(r"romance", re.I)),
    ("drama", re.compile(r"drama", re.I)),
    ("doc", re.compile(r"documentary|biography|history", re.I)),
    ("reality", re.compile(r"reality|game-?show|talk-?show", re.I)),
    ("anime", re.compile(r"anime", re.I)),
    ("kids", re.compile(r"animation|family|kids|children", re.I)),
]

HEB_RE = re.compile(r"[\u0590-\u05ff]")
STRIP_PREFIX_RE = re.compile(r"^(?:مسلسل|برنامج|انمي|أنمي|كرتون|فيلم)\s+", re.I)
CUT_AFTER_RE = re.compile(
    r"\s+(?:الموسم\s+\S+|الجزء\s+\S+|الحلقة\s*\d+|موسم\s*\d+|جزء\s*\d+|Season\s*\d+|S\d+|مترجم[ةه]?|مدبلج[ةه]?|HD|WEB-?DL|1080p|720p|اون\s*لاين).*$",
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


def extract_series_title(raw: str) -> tuple[str, str]:
    """Extract (english_query, raw_clean_title) from a Viola episode title."""
    t = html.unescape(raw or "").strip()
    if not re.match(r"^(?:مسلسل|برنامج|انمي|أنمي)", t):
        return "", ""
    t = STRIP_PREFIX_RE.sub("", t).strip()
    t = CUT_AFTER_RE.sub("", t).strip()
    t = re.sub(r"\b(19\d{2}|20[0-3]\d)\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" -:|–—")
    # Pull English portion if present (e.g. "Fauda فوضى" -> "Fauda")
    eng = re.sub(r"[\u0600-\u06ff]+", " ", t)
    eng = re.sub(r"\s+", " ", eng).strip(" -:|–—")
    if len(eng) >= 2 and re.search(r"[a-zA-Z]{2,}", eng):
        return eng, t
    return "", ""


def scrape_viola() -> list[dict]:
    urls = []
    for cat, max_p in SECTIONS:
        for p in range(1, max_p + 1):
            urls.append((cat, f"{BASE}/category.php?cat={cat}&page={p}" if p > 1 else f"{BASE}/category.php?cat={cat}"))

    print(f"Scraping hq.vio-la.com: {len(urls)} pages...", flush=True)
    seen: set[str] = set()
    out: list[dict] = []

    def _get(item):
        cat, u = item
        h = fetch_text(u, timeout=18, tries=2)
        if not h:
            return []
        titles = re.findall(r'title="([^"]{6,160})"', h)
        return [(cat, t) for t in titles]

    with cf.ThreadPoolExecutor(8) as ex:
        for rows in ex.map(_get, urls):
            for cat, raw in rows:
                eng, clean = extract_series_title(raw)
                if not eng:
                    continue
                k = norm_title(eng)
                if not k or k in seen:
                    continue
                seen.add(k)
                out.append({"key": k, "eng": eng, "clean": clean, "cat": cat})

    print(f"Viola unique series candidates: {len(out)}", flush=True)
    return out


def load_known_platforms() -> dict[int, str]:
    """Load existing tmdb_id -> platform mappings from vod/plat_series.json, vod/netflix.json, vod/disney.json."""
    m: dict[int, str] = {}
    pid_map = {
        "netflix": "netflix", "disney": "disney", "apple": "appletv", "prime": "prime",
        "hbo": "hbomax", "hulu": "hulu", "paramount": "paramount", "peacock": "peacock",
        "bbc": "bbcone", "ch4": "channel4",
    }
    try:
        ps = json.load(open(os.path.join(ROOT, "vod", "plat_series.json"), encoding="utf-8"))
        for k, v in ps.items():
            if k in pid_map and isinstance(v, list):
                for x in v:
                    if isinstance(x, dict) and x.get("t"):
                        m[int(x["t"])] = pid_map[k]
    except Exception:
        pass
    for fn, pid in [("netflix.json", "netflix"), ("disney.json", "disney")]:
        try:
            d = json.load(open(os.path.join(ROOT, "vod", fn), encoding="utf-8"))
            for tid in (d.get("tmdb_t") or {}):
                if str(tid).isdigit():
                    m[int(tid)] = pid
        except Exception:
            pass
    for tid, (pid, _) in FORCE_PLATFORM.items():
        m[tid] = pid
    return m


def map_network(name: str) -> str:
    if not name:
        return ""
    for pid, rx in NET_MAP:
        if rx.search(name):
            return pid
    return ""


def map_genres(items: list[str]) -> list[str]:
    joined = " ".join(items or [])
    return [code for code, rx in GENRE_MAP if rx.search(joined)]


def resolve_series(cand: dict, known_plat: dict[int, str]) -> dict:
    now = int(time.time())
    eng = cand["eng"]
    # 1. Cinemeta search for IMDb + exact title match
    d = fetch_json(f"https://v3-cinemeta.strem.io/catalog/series/top/search={urllib.parse.quote(eng)}.json", timeout=15)
    metas = (d or {}).get("metas") or []
    qn = norm_title(eng)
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

    # 2. Cinemeta meta -> TMDB ID
    md = fetch_json(f"https://v3-cinemeta.strem.io/meta/series/{imdb_id}.json", timeout=15)
    meta = (md or {}).get("meta") or best
    tmdb_id = meta.get("moviedb_id")
    if not tmdb_id or not str(tmdb_id).isdigit():
        return {"ok": False, "ts": now}
    tmdb_id = int(tmdb_id)

    # 3. Determine platform (existing catalog map -> TVMaze webChannel/network)
    plat = known_plat.get(tmdb_id, "")
    tv_genres: list[str] = []
    if not plat:
        tm = fetch_json(f"https://api.tvmaze.com/lookup/shows?imdb={imdb_id}", timeout=12)
        if tm and isinstance(tm, dict):
            net_name = ((tm.get("webChannel") or {}).get("name") or (tm.get("network") or {}).get("name") or "")
            plat = map_network(net_name)
            tv_genres = tm.get("genres") or []
    if not plat:
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id}

    # 4. Verify REAL episodes + REAL playback servers on panel.greentv.uk
    pv = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/tv/{tmdb_id}?lang=ar", timeout=20)
    if not pv or not (pv.get("episodes") or []):
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id, "plat": plat}

    pl = fetch_json(f"https://panel.greentv.uk/api/v1/vidsrc/play?type=tv&id={tmdb_id}&s=1&e=1&lang=ar", timeout=20)
    srvs = {s.get("id") for s in ((pl or {}).get("servers") or [])}
    if not (srvs & {"vidfast", "vidsrcsu"}):
        return {"ok": False, "ts": now, "t": tmdb_id, "i": imdb_id, "plat": plat}

    yr = 0
    ym = re.match(r"(\d{4})", str(meta.get("releaseInfo") or ""))
    if ym:
        yr = int(ym.group(1))
    rating = 0.0
    try:
        rating = round(float(meta.get("imdbRating") or 0), 1)
    except Exception:
        rating = 0.0

    en_name = str(meta.get("name") or eng).strip()
    ar_name = str(pv.get("name") or "").strip()
    if HEB_RE.search(ar_name):
        ar_name = ""
    if tmdb_id in FORCE_PLATFORM:
        ar_name = FORCE_PLATFORM[tmdb_id][1]
    elif not (ar_name and re.search(r"[\u0600-\u06ff]", ar_name)):
        ar_name = ""

    poster = meta.get("poster") or f"https://images.metahub.space/poster/medium/{imdb_id}/img"
    genres = map_genres((meta.get("genres") or []) + tv_genres)

    return {
        "ok": True,
        "ts": now,
        "plat": plat,
        "t": tmdb_id,
        "i": imdb_id,
        "n": en_name,
        "a": ar_name,
        "y": yr,
        "p": poster,
        "g": genres,
        "r": rating,
    }


def main() -> int:
    workers = int(os.environ.get("VIOLA_WORKERS", "10"))
    known_plat = load_known_platforms()

    cache: dict[str, dict] = {}
    if os.path.exists(CACHE_OUT):
        try:
            cache = dict(json.load(open(CACHE_OUT, encoding="utf-8")) or {})
        except Exception:
            cache = {}

    cands = scrape_viola()
    if not cands:
        print("ERROR: failed to scrape hq.vio-la.com", flush=True)
        return 1

    # Always ensure pinned Netflix Top 1-10 stay in exact order
    pinned = [
        {"key": "fauda", "eng": "Fauda", "clean": "Fauda فوضى", "cat": "Israeliseries"},
        {"key": "lupin", "eng": "Lupin", "clean": "Lupin لوبين", "cat": "moslslatajnbyahmotrjma"},
        {"key": "squid game", "eng": "Squid Game", "clean": "Squid Game لعبة الحبار", "cat": "moslslatajnbyahmotrjma"},
        {"key": "la casa de papel", "eng": "La Casa de Papel", "clean": "La Casa de Papel", "cat": "moslslatajnbyahmotrjma"},
        {"key": "the gentlemen", "eng": "The Gentlemen", "clean": "The Gentlemen", "cat": "moslslatajnbyahmotrjma"},
        {"key": "narcos", "eng": "Narcos", "clean": "Narcos ناركوس", "cat": "moslslatajnbyahmotrjma"},
        {"key": "the night agent", "eng": "The Night Agent", "clean": "The Night Agent", "cat": "moslslatajnbyahmotrjma"},
        {"key": "dahmer", "eng": "Dahmer", "clean": "Dahmer", "cat": "moslslatajnbyahmotrjma"},
        {"key": "house of cards", "eng": "House of Cards", "clean": "House of Cards", "cat": "moslslatajnbyahmotrjma"},
        {"key": "the last kingdom", "eng": "The Last Kingdom", "clean": "The Last Kingdom", "cat": "moslslatajnbyahmotrjma"},
    ]
    pinned_keys = {p["key"] for p in pinned}
    cands = pinned + [c for c in cands if c["key"] not in pinned_keys]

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
            futs = {ex.submit(resolve_series, c, known_plat): c for c in todo}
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

    # Assemble per-platform deduplicated lists (Fauda Top 1 in netflix)
    plats: dict[str, list[dict]] = {}
    seen_per_plat: dict[str, set[int]] = {}
    for c in cands:
        ent = cache.get(c["key"])
        if not ent or not ent.get("ok"):
            continue
        pid = ent["plat"]
        tid = int(ent["t"])
        sp = seen_per_plat.setdefault(pid, set())
        if tid in sp:
            continue
        sp.add(tid)
        item = {"t": tid, "i": ent.get("i", ""), "n": ent.get("n", "")}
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
        plats.setdefault(pid, []).append(item)

    payload = {
        "updated_at": int(time.time()),
        "source": "hq.vio-la.com",
        "counts": {k: len(v) for k, v in sorted(plats.items())},
        "platforms": plats,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    with open(CACHE_OUT, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))
    print("DONE:", payload["counts"], "->", OUT, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
