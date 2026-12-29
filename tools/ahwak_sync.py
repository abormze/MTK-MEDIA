#!/usr/bin/env python3
"""Sync missing movies & series from ahwaktv.net across all categories,
resolve verified embed streams (vidmoly/anafast/mp4plus/1vid + #fb=),
deduplicate against existing catalogs, and write vod/ahwak_catalog.json.
"""
from __future__ import annotations

import concurrent.futures as cf
import html as htmllib
import json
import os
import re
import time
import urllib.parse
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "vod", "ahwak_catalog.json")
CACHE_OUT = os.path.join(ROOT, "vod", "ahwak_cache.json")
DUB_FILE = os.path.join(ROOT, "vod", "dubbed_movies.json")
AHWAK_BASE = "https://ahwaktv.net"
UA = "Mozilla/5.0"

PREFERRED_HOSTS = ("vidmoly.", "anafast.", "mp4plus.", "vidoba.", "vidspeeds.", "1vid.", "vk.com", "ok.ru")

MOVIE_CATS = [
    ("arabic-films-2026", "أفلام عربية", 2),
    ("arabic-films-2025", "أفلام عربية", 2),
    ("aflam-arabya1", "أفلام عربية", 2),
    ("english-movies-2026", "أفلام أجنبية", 2),
    ("english-movies-2025", "أفلام أجنبية", 2),
    ("aflam-turky", "أفلام تركية", 2),
    ("aflam-hindi", "أفلام هندية", 2),
    ("Asian-Movies", "أفلام آسيوية", 2),
    ("aflam-cartoon", "أفلام كرتون", 2),
    ("msr7yat", "مسرحيات", 2),
]

SERIES_CATS = [
    ("ramdan-series-2026", "مسلسلات رمضان", 4),
    ("moslslat-ramdan-2025", "مسلسلات رمضان", 3),
    ("arabic-series-2025", "مسلسلات عربية", 3),
    ("1moslslat-arbyaa", "مسلسلات عربية", 3),
    ("moslslat-msriya", "مسلسلات عربية", 2),
    ("moslslat-Khalegia-2021", "مسلسلات عربية", 2),
    ("turkish-series", "مسلسلات تركية", 3),
    ("moslslat-turkiaa-motrgma", "مسلسلات تركية", 3),
    ("moslslat-turkiaa-modblga", "مسلسلات تركية", 3),
    ("mosalslat-english", "مسلسلات أجنبية", 3),
    ("moslslat-asia", "مسلسلات آسيوية وهندية", 3),
    ("indian-series", "مسلسلات آسيوية وهندية", 2),
    ("moslslat-hndia-modblja", "مسلسلات آسيوية وهندية", 2),
    ("moslslat-modblga", "مسلسلات مدبلجة", 3),
    ("moslslat-cartoon", "مسلسلات أنمي وكرتون", 3),
]

MAX_RESOLVE_NEW = int(os.environ.get("AHWAK_MAX_NEW", "700"))


def http_get(url: str, referer: str = "", timeout: int = 15) -> str:
    hdrs = {"User-Agent": UA, "Accept-Language": "ar,en;q=0.9"}
    if referer:
        hdrs["Referer"] = referer
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def norm_title(s: str) -> str:
    s = htmllib.unescape(s or "")
    s = re.sub(r"\b(19|20)\d{2}\b", "", s)
    s = re.sub(
        r"(مشاهدة|فيلم|مسلسل|مسرحية|مدبلج|مدبلجة|مترجم|مترجمة|بالعربية|للعربية|مصري|كامل|كاملة|اون لاين|أون لاين|HD|FHD|4K|1080p|720p|WEB-DL)",
        "",
        s,
        flags=re.I,
    )
    s = re.sub(r"[إأآا]", "ا", s)
    s = re.sub(r"[ةه]", "ه", s)
    s = re.sub(r"[ىي]", "ي", s)
    s = re.sub(r"[^0-9a-z\u0600-\u06ff]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def clean_title(s: str) -> str:
    s = htmllib.unescape(s or "").strip()
    s = re.sub(r"^مشاهدة\s+", "", s)
    s = re.sub(r"\s+", " ", s)
    return s[:110]


def parse_episode_info(title: str) -> tuple[str, int, int, str]:
    """Return (series_name, season_num, ep_num, ep_label)."""
    t = clean_title(title)
    sm = re.search(r"(?:الموسم|الجزء|season|s)\s*(\d+)", t, re.I)
    season = int(sm.group(1)) if sm else 1
    em = re.search(r"(?:الحلقة|حلقة|episode|ep)\s*(\d+)", t, re.I)
    ep = int(em.group(1)) if em else 0
    # Strip episode/season suffix to get base series title
    base = re.split(r"(?:الحلقة|حلقة|episode|ep)\s*\d+", t, maxsplit=1, flags=re.I)[0]
    base = re.sub(r"(?:الموسم|الجزء)\s*(?:الأول|الاول|الثاني|الثالث|الرابع|الخامس|\d+)", "", base)
    base = re.sub(r"(?:مترجم|مترجمة|مدبلج|مدبلجة|كامل|كاملة|HD|اون لاين|أون لاين|الأخيرة|الاخيرة)\s*$", "", base, flags=re.I)
    base = re.sub(r"\s+", " ", base).strip(" -–:|")
    if not base:
        base = t
    label = f"م{season} · ح{ep}" if (season > 1 and ep) else (f"الحلقة {ep}" if ep else t[:40])
    return base, season, ep, label


def fetch_cat_page(cat: str, page: int) -> list[dict]:
    url = f"{AHWAK_BASE}/category.php?cat={urllib.parse.quote(cat)}" + (f"&page={page}&sortby=date" if page > 1 else "&sortby=date")
    try:
        h = http_get(url, timeout=15)
    except Exception:
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for m in re.finditer(r'<a[^>]+href="(?:https?://ahwaktv\.net/)?watch\.php\?vid=([A-Za-z0-9_-]+)"[^>]*>(.*?)</a>', h, re.S):
        vid = m.group(1)
        if vid in seen:
            continue
        block = m.group(0)
        tm = re.search(r'title="([^"]{3,160})"', block)
        if not tm:
            continue
        title = clean_title(tm.group(1))
        if not title:
            continue
        seen.add(vid)
        ym = re.search(r"\b(19\d{2}|20\d{2})\b", title)
        yr = int(ym.group(1)) if ym else 0
        em = re.search(r'(?:data-echo|data-src)="(https?://[^"]+)"', block, re.I)
        poster = em.group(1).strip() if em else ""
        if not poster or "echo-lzld" in poster:
            poster = f"{AHWAK_BASE}/uploads/thumbs/{vid}-1.jpg"
        out.append({"vid": vid, "n": title, "y": yr, "p": poster})
    return out


def resolve_vid(vid: str) -> str:
    h = ""
    for attempt in range(2):
        try:
            h = http_get(f"{AHWAK_BASE}/see.php?vid={vid}", referer=f"{AHWAK_BASE}/watch.php?vid={vid}", timeout=12)
            if "data-embed-url" in h:
                break
        except Exception:
            time.sleep(0.4 * (attempt + 1))
    if not h:
        return ""
    embeds = re.findall(r'data-embed-url="(https?://[^"]+)"', h)
    if not embeds:
        return ""
    ranked: list[str] = []
    for host in PREFERRED_HOSTS:
        for e in embeds:
            if host in e.lower() and e not in ranked:
                ranked.append(e)
    if not ranked:
        ranked = embeds[:2]
    primary = ranked[0]
    fb = ranked[1] if len(ranked) > 1 else ""
    return f"plus:{primary}" + (f"#fb={urllib.parse.quote(fb, safe='')}" if fb else "")


def load_existing_norms() -> tuple[set[str], set[str]]:
    mov_norms: set[str] = set()
    ser_norms: set[str] = set()
    if os.path.exists(DUB_FILE):
        try:
            d = json.load(open(DUB_FILE, encoding="utf-8"))
            for it in d.get("items") or []:
                nt = norm_title(it.get("n") or "")
                if nt:
                    mov_norms.add(nt)
        except Exception:
            pass
    try:
        raw = http_get("https://panel.greentv.uk/api/v1/vidsrc/catalog?lang=ar", timeout=12)
        d = json.loads(raw)
        for it in d.get("movies") or []:
            nt = norm_title(it.get("name") or "")
            if nt:
                mov_norms.add(nt)
        for it in d.get("series") or []:
            nt = norm_title(it.get("name") or "")
            if nt:
                ser_norms.add(nt)
    except Exception:
        pass
    return mov_norms, ser_norms


def main() -> int:
    cache: dict[str, str] = {}
    if os.path.exists(CACHE_OUT):
        try:
            cache = dict(json.load(open(CACHE_OUT, encoding="utf-8")) or {})
        except Exception:
            cache = {}

    # Seed from dubbed_movies_cache if present
    dub_cache_path = os.path.join(ROOT, "vod", "dubbed_movies_cache.json")
    if os.path.exists(dub_cache_path):
        try:
            dc = json.load(open(dub_cache_path, encoding="utf-8")) or {}
            for k, v in dc.items():
                if isinstance(v, dict) and v.get("u") and k not in cache:
                    cache[k] = v["u"]
        except Exception:
            pass

    existing_mov, existing_ser = load_existing_norms()

    # 1. Crawl Movie categories
    movie_cands: list[dict] = []
    seen_mov_vids: set[str] = set()
    seen_mov_norms: set[str] = set(existing_mov)
    for cat, group, max_p in MOVIE_CATS:
        got = 0
        for p in range(1, max_p + 1):
            rows = fetch_cat_page(cat, p)
            if not rows:
                break
            for r in rows:
                if r["vid"] in seen_mov_vids:
                    continue
                if "الحلقة" in r["n"] or "مسلسل" in r["n"]:
                    continue
                nt = norm_title(r["n"])
                if not nt or nt in seen_mov_norms:
                    continue
                seen_mov_vids.add(r["vid"])
                seen_mov_norms.add(nt)
                r["g"] = group
                movie_cands.append(r)
                got += 1
        print(f"Ahwak movies [{cat} -> {group}]: +{got} unique new", flush=True)

    # 2. Crawl Series categories and group by series name
    series_map: dict[str, dict] = {}
    seen_ep_vids: set[str] = set()
    for cat, group, max_p in SERIES_CATS:
        got_eps = 0
        for p in range(1, max_p + 1):
            rows = fetch_cat_page(cat, p)
            if not rows:
                break
            for r in rows:
                if r["vid"] in seen_ep_vids:
                    continue
                seen_ep_vids.add(r["vid"])
                base, season, ep, label = parse_episode_info(r["n"])
                nt = norm_title(base)
                if not nt or nt in existing_ser:
                    continue
                if nt not in series_map:
                    series_map[nt] = {
                        "id": f"ahwak_s_{r['vid']}",
                        "n": base,
                        "g": group,
                        "y": r["y"],
                        "p": r["p"],
                        "eps": [],
                    }
                series_map[nt]["eps"].append({
                    "vid": r["vid"],
                    "s": season,
                    "e": ep,
                    "l": label,
                    "t": r["n"],
                })
                got_eps += 1
        print(f"Ahwak series [{cat} -> {group}]: +{got_eps} ep cards (total series={len(series_map)})", flush=True)

    # Collect all vids needing embed resolution (prioritize movies + series episodes)
    vids_needed: list[str] = []
    for m in movie_cands:
        if m["vid"] not in cache:
            vids_needed.append(m["vid"])
    for s in series_map.values():
        for ep in s["eps"]:
            if ep["vid"] not in cache:
                vids_needed.append(ep["vid"])

    vids_needed = list(dict.fromkeys(vids_needed))[:MAX_RESOLVE_NEW]
    print(f"Resolving {len(vids_needed)} new Ahwak embed URLs (cached={len(cache)})...", flush=True)
    if vids_needed:
        with cf.ThreadPoolExecutor(6) as ex:
            futs = {ex.submit(resolve_vid, v): v for v in vids_needed}
            done = 0
            ok_cnt = 0
            for fut in cf.as_completed(futs):
                v = futs[fut]
                u = fut.result()
                cache[v] = u or ""
                if u:
                    ok_cnt += 1
                done += 1
                if done % 100 == 0 or done == len(vids_needed):
                    print(f"  resolved {done}/{len(vids_needed)} (ok={ok_cnt})", flush=True)
        with open(CACHE_OUT, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))

    # Build verified movies list
    movies_out: list[dict] = []
    for m in movie_cands:
        u = cache.get(m["vid"], "")
        if not u:
            continue
        movies_out.append({
            "id": f"ahwak_m_{m['vid']}",
            "n": m["n"],
            "g": m["g"],
            "y": m["y"],
            "p": m["p"],
            "u": u,
            "b": "HD",
        })

    # Build verified series list (sorted episodes, only series with >= 1 verified episode)
    series_out: list[dict] = []
    for s in series_map.values():
        eps_ok = []
        seen_se: set[tuple[int, int, str]] = set()
        for ep in sorted(s["eps"], key=lambda x: (x["s"], x["e"], x["l"])):
            u = cache.get(ep["vid"], "")
            if not u:
                continue
            sk = (ep["s"], ep["e"], ep["l"])
            if sk in seen_se:
                continue
            seen_se.add(sk)
            eps_ok.append({"l": ep["l"], "t": ep["t"], "u": u})
        if eps_ok:
            series_out.append({
                "id": s["id"],
                "n": s["n"],
                "g": s["g"],
                "y": s["y"],
                "p": s["p"],
                "b": f"{len(eps_ok)} حلقة",
                "eps": eps_ok,
            })

    series_out.sort(key=lambda x: (-int(x.get("y") or 0), -len(x["eps"])))
    mov_groups: dict[str, int] = {}
    for m in movies_out:
        mov_groups[m["g"]] = mov_groups.get(m["g"], 0) + 1
    ser_groups: dict[str, int] = {}
    for s in series_out:
        ser_groups[s["g"]] = ser_groups.get(s["g"], 0) + 1

    payload = {
        "updated_at": int(time.time()),
        "source": "ahwaktv.net (auto-synced, deduplicated)",
        "movies_count": len(movies_out),
        "series_count": len(series_out),
        "episodes_count": sum(len(s["eps"]) for s in series_out),
        "movie_groups": mov_groups,
        "series_groups": ser_groups,
        "movies": movies_out,
        "series": series_out,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote {len(movies_out)} movies ({mov_groups}) + {len(series_out)} series / {payload['episodes_count']} eps ({ser_groups}) -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
