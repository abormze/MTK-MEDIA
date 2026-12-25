#!/usr/bin/env python3
"""Sync Wrestling (WWE · UFC · WCW · AEW · TNA) & Formula 1 catalogs.

Builds:
  - wrestling/catalog.json + wrestling/shows/*.json
  - f1/catalog.json        + f1/shows/*.json

Sources:
  1. Verified TMDB/Plus+ full series (1080p + automatic Arabic subtitles).
  2. Official YouTube channels via yt-dlp --flat-playlist (auto-refreshed daily,
     strictly deduplicated by video ID, sorted newest-first).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


import urllib.request

def _parse_dur_text(txt: str) -> int:
    parts = [int(x) for x in re.findall(r"\d+", txt or "")]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] if parts else 0


def _yt_fetch(url: str, limit: int = 35, min_dur: int = 120) -> list[dict[str, Any]]:
    """Fetch recent non-Shorts videos from a YouTube channel /videos tab via ytInitialData."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
            "Cookie": "CONSENT=YES+cb.20230531-07-p0.en+FX+917",
        },
    )
    try:
        html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
    except Exception:
        return []
    m = re.search(r"var\s+ytInitialData\s*=\s*(\{.*?\});</script>", html, re.S)
    if not m:
        m = re.search(r"ytInitialData\"\s*\]\s*=\s*(\{.*?\});", html, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
    except Exception:
        return []

    seen: set[str] = set()
    eps: list[dict[str, Any]] = []

    def _find_dur_txt(node: Any) -> str:
        if isinstance(node, dict):
            if "text" in node and isinstance(node["text"], str) and re.fullmatch(r"\d{1,2}:\d{2}(?::\d{2})?", node["text"].strip()):
                return node["text"].strip()
            for v in node.values():
                r = _find_dur_txt(v)
                if r:
                    return r
        elif isinstance(node, list):
            for v in node:
                r = _find_dur_txt(v)
                if r:
                    return r
        return ""

    def walk(obj: Any) -> None:
        if len(eps) >= limit:
            return
        if isinstance(obj, dict):
            lvm = obj.get("lockupViewModel")
            if isinstance(lvm, dict):
                vid = str(lvm.get("contentId") or "").strip()
                if vid and len(vid) == 11 and vid not in seen:
                    meta = (lvm.get("metadata") or {}).get("lockupMetadataViewModel") or {}
                    title = str((meta.get("title") or {}).get("content") or "").strip()
                    dur_txt = _find_dur_txt(lvm.get("contentImage"))
                    dur = _parse_dur_text(dur_txt)
                    if title and (not min_dur or not dur or dur >= min_dur):
                        seen.add(vid)
                        eps.append({
                            "id": vid,
                            "vid": vid,
                            "title": title,
                            "url": f"yt:{vid}",
                            "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                            "duration": dur_txt,
                            "duration_sec": dur,
                            "published": "",
                        })
                return
            vr = obj.get("videoRenderer")
            if isinstance(vr, dict):
                vid = str(vr.get("videoId") or "").strip()
                if vid and len(vid) == 11 and vid not in seen:
                    runs = (vr.get("title") or {}).get("runs") or []
                    title = "".join(r.get("text", "") for r in runs).strip() or str((vr.get("title") or {}).get("simpleText") or "").strip()
                    dur_txt = str((vr.get("lengthText") or {}).get("simpleText") or "").strip()
                    dur = _parse_dur_text(dur_txt)
                    if title and (not min_dur or dur >= min_dur):
                        seen.add(vid)
                        pub = str((vr.get("publishedTimeText") or {}).get("simpleText") or "").strip()
                        eps.append({
                            "id": vid,
                            "vid": vid,
                            "title": title,
                            "url": f"yt:{vid}",
                            "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                            "duration": dur_txt,
                            "duration_sec": dur,
                            "published": pub,
                        })
                return
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    walk(data)
    return eps


def _write_show(root: Path, show_id: str, meta: dict[str, Any], eps: list[dict[str, Any]]) -> dict[str, Any]:
    shows_dir = root / "shows"
    shows_dir.mkdir(parents=True, exist_ok=True)
    # Deduplicate episodes strictly by video ID
    seen: set[str] = set()
    clean_eps: list[dict[str, Any]] = []
    for idx, ep in enumerate(eps):
        vid = str(ep.get("id") or "").strip()
        if not vid or vid in seen:
            continue
        seen.add(vid)
        ep_copy = dict(ep)
        ep_copy["rank"] = idx
        clean_eps.append(ep_copy)
    rel_file = f"shows/{show_id}.json"
    payload = {
        "id": show_id,
        "name": meta["name"],
        "creator": meta["creator"],
        "category": meta["category"],
        "avatar": meta["avatar"],
        "updated_at": _now_iso(),
        "episode_count": len(clean_eps),
        "episodes": clean_eps,
    }
    (shows_dir / f"{show_id}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "id": show_id,
        "name": meta["name"],
        "orig_name": meta.get("orig_name", meta["name"]),
        "creator": meta["creator"],
        "category": meta["category"],
        "avatar": meta["avatar"],
        "backdrop": meta.get("backdrop", meta["avatar"]),
        "episode_count": len(clean_eps),
        "file": rel_file,
    }


def _plus_show(
    show_id: str,
    name: str,
    orig_name: str,
    creator: str,
    category: str,
    tmdb_id: int,
    imdb_id: str,
    ep_count: int,
) -> dict[str, Any]:
    hidden_ids: set[int] = set()
    hp = REPO / "tvgreen" / "health.json"
    if hp.exists():
        try:
            hidden_ids = set(int(x) for x in (json.loads(hp.read_text(encoding="utf-8")).get("hidden_plus_tmdb_ids") or []))
        except Exception:
            pass
    item = {
        "id": show_id,
        "name": name,
        "orig_name": orig_name,
        "creator": creator,
        "category": category,
        "source": "vidsrc",
        "tmdb_id": tmdb_id,
        "imdb_id": imdb_id,
        "avatar": f"https://images.metahub.space/poster/small/{imdb_id}/img",
        "backdrop": f"https://images.metahub.space/background/medium/{imdb_id}/img",
        "episode_count": ep_count,
        "episodes": [],
    }
    if tmdb_id in hidden_ids:
        item["hidden"] = True
    return item


def _fetch_mmareplays_ufc(max_events: int = 10) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Scrape latest UFC full events & fights from https://mmareplays.com/ufc/."""
    hdrs = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0"}
    try:
        html = urllib.request.urlopen(urllib.request.Request("https://mmareplays.com/ufc/", headers=hdrs), timeout=15).read().decode("utf-8", "replace")
    except Exception:
        return [], []
    # Collect unique /events/ufc-... slugs and /fight/ufc-... slugs
    ev_slugs: list[str] = []
    for m in re.findall(r'href="(/events/ufc[^"]+)"', html):
        if m not in ev_slugs:
            ev_slugs.append(m)
    top_fights: list[str] = []
    for m in re.findall(r'href="(/fight/ufc[^"]+)"', html):
        if m not in top_fights:
            top_fights.append(m)

    # Group top_fights by event prefix (e.g. ufc-335) so latest event is always included
    ev_pages: list[tuple[str, str, list[str]]] = []
    seen_ev_keys: set[str] = set()
    by_pref: dict[str, list[str]] = {}
    for fpath in top_fights:
        m = re.match(r"/fight/(ufc-(?:vegas-\d+|fight-night-[a-z0-9-]+|\d+))-", fpath)
        key = m.group(1) if m else "ufc-latest"
        by_pref.setdefault(key, []).append(fpath)
    for key, flist in by_pref.items():
        if key not in seen_ev_keys:
            seen_ev_keys.add(key)
            nice = key.replace("-", " ").upper()
            ev_pages.append((key, f"{nice} · عرض UFC كامل (NEW)", flist[:12]))
    for ep in ev_slugs[:max_events]:
        key = ep.rstrip("/").split("/")[-1]
        if key in seen_ev_keys:
            continue
        seen_ev_keys.add(key)
        try:
            eh = urllib.request.urlopen(urllib.request.Request("https://mmareplays.com" + ep, headers=hdrs), timeout=12).read().decode("utf-8", "replace")
        except Exception:
            continue
        flist = []
        for fm in re.findall(r'href="(/fight/[^"]+)"', eh):
            if fm not in flist:
                flist.append(fm)
        if flist:
            nice = key.replace("-", " ").upper()
            ev_pages.append((key, f"{nice} · عرض UFC كامل", flist[:12]))

    shows: list[dict[str, Any]] = []
    latest_items: list[dict[str, Any]] = []
    for idx_ev, (key, ev_title, flist) in enumerate(ev_pages[:max_events]):
        eps: list[dict[str, Any]] = []
        ev_thumb = "https://images.metahub.space/poster/small/tt0445912/img"
        for fpath in flist:
            try:
                fh = urllib.request.urlopen(urllib.request.Request("https://mmareplays.com" + fpath, headers=hdrs), timeout=10).read().decode("utf-8", "replace")
            except Exception:
                continue
            embs = re.findall(r'data-embed-href="(/embed/[^"]+)"', fh)
            if not embs:
                continue
            emb_url = "https://mmareplays.com" + embs[0]
            tm = re.search(r'<title>([^<]+)</title>', fh)
            ftitle = re.sub(r'\s*[-|].*mmareplays.*$', '', tm.group(1), flags=re.I).strip() if tm else fpath.split("/")[-1].replace("-", " ").title()
            im = re.search(r'https://img\.mmareplays\.com/mma/fighters/[^"\']+', fh)
            thumb = im.group(0) if im else ev_thumb
            if ev_thumb.endswith("img") and im:
                ev_thumb = thumb
            eps.append({
                "id": emb_url,
                "vid": emb_url,
                "title": ftitle,
                "url": emb_url,
                "thumb": thumb,
                "duration": "Full Replay",
                "published": "",
            })
        if not eps:
            continue
        sid = "mma_" + re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")
        cat = "NEW · أحدث العروض" if idx_ev < 3 else "UFC"
        entry = _write_show(REPO / "wrestling", sid, {
            "name": ev_title,
            "creator": "UFC · mmareplays.com · Full Event Replays",
            "category": cat,
            "avatar": ev_thumb,
        }, eps)
        shows.append(entry)
        if idx_ev < 3:
            for ep in eps[:4]:
                latest_items.append({
                    "id": ep["id"],
                    "vid": ep["vid"],
                    "title": ep["title"],
                    "url": ep["url"],
                    "thumb": ep["thumb"],
                    "duration": "Full Replay",
                    "category": "NEW · أحدث العروض",
                    "creator": "UFC · mmareplays.com",
                    "show_id": sid,
                    "show_name": ev_title,
                })
    return shows, latest_items


def _myseed_hls_url(page_url: str) -> str:
    import base64
    b = base64.urlsafe_b64encode(page_url.encode("utf-8")).decode("ascii").rstrip("=")
    return f"https://panel.greentv.uk/api/v1/vod/myseed/hls/{b}.m3u8"


def _fetch_myseed_wwe(max_pages: int = 8) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Scrape full Arabic-subtitled WWE/wrestling shows from https://myseed.sbs/category/wwe-shows/
    and wrap each show with the native panel.greentv.uk HLS proxy."""
    hdrs = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0"}
    seen_urls: set[str] = set()
    all_items: list[dict[str, str]] = []
    block_pat = re.compile(
        r'<a[^>]+href="(https?://myseed\.sbs/[^"]+)"[^>]*title="([^"]+)"[\s\S]{0,600}?(?:data-src|src)="(https?://myseed\.sbs/wp-content/uploads/[^"]+)"',
        re.I,
    )
    for page in range(1, max_pages + 1):
        u = "https://myseed.sbs/category/wwe-shows/" if page == 1 else f"https://myseed.sbs/category/wwe-shows/page/{page}/"
        try:
            html = urllib.request.urlopen(urllib.request.Request(u, headers=hdrs), timeout=15).read().decode("utf-8", "replace")
        except Exception:
            break
        added_on_page = 0
        for href, title, img in block_pat.findall(html):
            if href in seen_urls:
                continue
            low = (title + " " + urllib.parse.unquote(href)).lower()
            if not any(k in low for k in ("wwe", "raw", "smackdown", "nxt", "aew", "tna", "ufc", "عرض", "مصارع", "راو", "سماك", "راسلمينيا", "wrestlemania")):
                continue
            seen_urls.add(href)
            hls = _myseed_hls_url(href)
            clean_t = re.sub(r"\s+", " ", title).strip()
            all_items.append({
                "id": hls,
                "vid": hls,
                "title": clean_t,
                "url": hls,
                "page_url": href,
                "thumb": img,
                "duration": "عرض كامل · مترجم",
                "published": "",
            })
            added_on_page += 1
        if added_on_page == 0:
            break

    if not all_items:
        return [], []

    raw_eps, sd_eps, nxt_eps, aew_eps, ppv_eps = [], [], [], [], []
    for ep in all_items:
        low = ep["title"].lower()
        if "aew" in low:
            aew_eps.append(ep)
        elif "raw" in low or "الرو" in low or "راو" in low:
            raw_eps.append(ep)
        elif "smackdown" in low or "سماك" in low:
            sd_eps.append(ep)
        elif "nxt" in low:
            nxt_eps.append(ep)
        else:
            ppv_eps.append(ep)

    def _strip(eps: list[dict[str, str]]) -> list[dict[str, str]]:
        return [{k: v for k, v in e.items() if k != "page_url"} for e in eps]

    shows: list[dict[str, Any]] = []
    # NEW latest WWE full shows card
    new_eps = _strip(all_items[:30])
    shows.append(_write_show(REPO / "wrestling", "myseed_wwe_new", {
        "name": "WWE · أحدث العروض الكاملة مترجمة (NEW)",
        "creator": "MySeed · عروض كاملة مترجمة للعربية · HLS مباشر",
        "category": "NEW · أحدث العروض",
        "avatar": new_eps[0]["thumb"],
    }, new_eps))

    if raw_eps:
        shows.append(_write_show(REPO / "wrestling", "myseed_wwe_raw", {
            "name": "WWE Monday Night RAW · كامل مترجم",
            "creator": "WWE RAW · عروض كاملة مترجمة للعربية · MySeed",
            "category": "WWE",
            "avatar": raw_eps[0]["thumb"],
        }, _strip(raw_eps)))
    if sd_eps:
        shows.append(_write_show(REPO / "wrestling", "myseed_wwe_smackdown", {
            "name": "WWE SmackDown Live · كامل مترجم",
            "creator": "WWE SmackDown · عروض كاملة مترجمة للعربية · MySeed",
            "category": "WWE",
            "avatar": sd_eps[0]["thumb"],
        }, _strip(sd_eps)))
    if ppv_eps:
        shows.append(_write_show(REPO / "wrestling", "myseed_wwe_ppv", {
            "name": "WWE PPV & Specials · المهرجانات الكاملة مترجمة",
            "creator": "WrestleMania · Royal Rumble · SummerSlam · Survivor Series",
            "category": "WWE",
            "avatar": ppv_eps[0]["thumb"],
        }, _strip(ppv_eps)))
    if nxt_eps:
        shows.append(_write_show(REPO / "wrestling", "myseed_wwe_nxt", {
            "name": "WWE NXT · كامل مترجم",
            "creator": "WWE NXT · عروض كاملة مترجمة للعربية · MySeed",
            "category": "WWE",
            "avatar": nxt_eps[0]["thumb"],
        }, _strip(nxt_eps)))
    if aew_eps:
        shows.append(_write_show(REPO / "wrestling", "myseed_aew", {
            "name": "AEW · عروض كاملة مترجمة",
            "creator": "AEW · عروض كاملة مترجمة للعربية · MySeed",
            "category": "AEW",
            "avatar": aew_eps[0]["thumb"],
        }, _strip(aew_eps)))

    latest_items = [{
        "id": ep["id"],
        "vid": ep["vid"],
        "title": ep["title"],
        "url": ep["url"],
        "thumb": ep["thumb"],
        "duration": "عرض كامل · مترجم",
        "category": "NEW · أحدث العروض",
        "creator": "WWE · مترجم (MySeed)",
        "show_id": "myseed_wwe_new",
        "show_name": "WWE · أحدث العروض الكاملة مترجمة",
    } for ep in new_eps[:10]]
    return shows, latest_items


def build_wrestling() -> None:
    root = REPO / "wrestling"
    root.mkdir(parents=True, exist_ok=True)

    # Remove old JSON files if present
    shows_dir = root / "shows"
    if shows_dir.exists():
        for p in shows_dir.glob("*.json"):
            p.unlink()

    # 1. Full Arabic-subtitled WWE shows from myseed.sbs/category/wwe-shows/ (native HLS)
    ms_shows, ms_latest = _fetch_myseed_wwe(max_pages=8)

    # 2. UFC Full Events from mmareplays.com/ufc/
    mma_shows, mma_latest = _fetch_mmareplays_ufc(max_events=8)

    # 3. Plus+ Full shows / full seasons (auto-filtered by health_monitor.py)
    shows: list[dict[str, Any]] = list(ms_shows) + list(mma_shows) + [
        # NEW ongoing 2025-2026 full shows
        _plus_show("wwe_unreal_plus", "WWE: Unreal · جديد 2025–2026", "WWE: Unreal", "WWE · عروض كاملة · Plus+ 1080p · NEW 2025–2026", "NEW · أحدث العروض", 289485, "tt36614693", 15),
        # WWE Full Shows
        _plus_show("wwe_raw_plus", "WWE Monday Night RAW · كامل العروض", "WWE Monday Night RAW", "WWE · عروض كاملة · 1993–2026", "WWE", 4656, "tt0185103", 1759),
        _plus_show("wwe_smackdown_plus", "WWE SmackDown · كامل العروض", "WWE Smackdown!", "WWE · عروض كاملة · 1999–2026", "WWE", 1549, "tt0227972", 1434),
        _plus_show("wwe_nxt_plus", "WWE NXT · كامل العروض", "WWE NXT", "WWE · عروض كاملة · 2010–2026", "WWE", 31991, "tt1601141", 953),
        _plus_show("wwe_legends_bio", "Biography: WWE Legends · أساطير المصارعة", "Biography: WWE Legends", "WWE · حلقات كاملة · 2021–2026", "WWE", 119985, "tt14403784", 55),
        _plus_show("wwe_wm_rewind", "WrestleMania Rewind · عروض راسلمينيا كاملة", "WrestleMania Rewind", "WWE · عروض كاملة · Classics", "WWE", 94327, "tt3974344", 21),
        # UFC Full Shows
        _plus_show("ufc_tuf_plus", "UFC: The Ultimate Fighter · كامل المواسم", "The Ultimate Fighter", "UFC · مواسم كاملة · 2005–2026", "UFC", 517, "tt0445912", 476),
        _plus_show("ufc_dwcs_plus", "Dana White's Contender Series · UFC كامل", "Dana White's Contender Series", "UFC · عروض كاملة · 2017–2026", "UFC", 72801, "tt10845410", 113),
        # WCW Full Shows
        _plus_show("wcw_nitro_plus", "WCW Monday Nitro · كامل العروض الكلاسيكية", "WCW Monday Nitro", "WCW · عروض كاملة · 1995–2001", "WCW", 1837, "tt0185130", 289),
        _plus_show("wcw_thunder_plus", "WCW Thunder · كامل العروض", "WCW Thunder", "WCW · عروض كاملة · 1998–2001", "WCW", 708, "tt0251469", 156),
        # AEW Full Shows
        _plus_show("aew_dynamite_plus", "AEW Dynamite · كامل العروض", "AEW Dynamite", "AEW · عروض كاملة · 2019–2026", "AEW", 91555, "tt10691888", 387),
        _plus_show("aew_collision_plus", "AEW Collision · كامل العروض", "AEW Collision", "AEW · عروض كاملة · 2023–2026", "AEW", 226687, "tt27776045", 198),
        _plus_show("aew_rampage_plus", "AEW Rampage · كامل العروض", "AEW Rampage", "AEW · عروض كاملة · 2021–2026", "AEW", 126997, "tt14738480", 178),
        # TNA Full Shows
        _plus_show("tna_impact_plus", "TNA iMPACT! Wrestling · كامل العروض", "TNA iMPACT! Wrestling", "TNA · عروض كاملة · 2004–2026", "TNA", 4638, "tt0421463", 1184),
    ]

    total_eps = sum(int(s.get("episode_count") or 0) for s in shows)
    catalog = {
        "version": 2,
        "updated_at": _now_iso(),
        "total_shows": len(shows),
        "total_episodes": total_eps,
        "categories": ["الكل", "NEW · أحدث العروض", "WWE", "UFC", "WCW", "AEW", "TNA"],
        "latest": ms_latest[:8] + mma_latest[:6],
        "shows": shows,
    }
    (root / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[wrestling] {len(shows)} full shows ({len(ms_shows)} MySeed WWE, {len(mma_shows)} UFC mmareplays), {total_eps} episodes")


def _curl_get(url: str, timeout: int = 15) -> str:
    try:
        return subprocess.check_output(
            ["curl", "-4", "-sL", "-m", str(timeout), "-A", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0", url],
            stderr=subprocess.DEVNULL,
        ).decode("utf-8", "replace")
    except Exception:
        return ""


def _verify_okru_embed(embed_url: str) -> bool:
    """Verify ok.ru videoembed actually has a live playable video (not deleted/404)."""
    body = _curl_get(embed_url, timeout=10)
    if not body or len(body) < 2000:
        return False
    low = body.lower()
    if any(bad in low for bad in ("vp_video_stub", "video_not_found", "copyright", "video has been deleted", "видео удалено", "not found")):
        return False
    return ("data-options=" in low or "videoplayer" in low or "ok.ru/video" in low)


def _fetch_fullraces_f1(max_pages: int = 4) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Scrape & verify full Formula 1 Grand Prix races + qualifying/sprints from fullraces.com (ok.ru embeds)."""
    seen_pages: set[str] = set()
    page_items: list[tuple[str, str, str]] = []
    for pg in range(1, max_pages + 1):
        u = "https://fullraces.com/watch/formula_1/formula_1_2024/21" if pg == 1 else f"https://fullraces.com/watch/formula_1/formula_1_2024/21-{pg}"
        html = _curl_get(u, timeout=15)
        if not html:
            break
        for href in re.findall(r'href="(https?://fullraces\.com/[^"]*(?:grand-prix|formula-1)[^"]*)"', html, re.I):
            if href in seen_pages or "/watch/" in href:
                continue
            low = href.lower()
            if any(skip in low for skip in ("practice", "pre-race", "post-race", "build-up", "teds-")):
                continue
            seen_pages.add(href)
            slug = href.rstrip("/").split("/")[-1]
            title = re.sub(r"-full-race-replay.*$|-full-replay.*$", "", slug, flags=re.I).replace("-", " ").title()
            title = re.sub(r"\bF1\b", "F1", title)
            kind = "race" if low.startswith("https://fullraces.com/race-") else "qualifying"
            page_items.append((href, title, kind))

    race_eps: list[dict[str, Any]] = []
    qual_eps: list[dict[str, Any]] = []
    seen_embeds: set[str] = set()
    for href, title, kind in page_items[:36]:
        ph = _curl_get(href, timeout=12)
        if not ph:
            continue
        ok_ids = re.findall(r'ok\.ru/videoembed/(\d+)', ph)
        if not ok_ids:
            continue
        emb = f"https://ok.ru/videoembed/{ok_ids[0]}?autoplay=1"
        if emb in seen_embeds:
            continue
        if not _verify_okru_embed(emb):
            continue
        seen_embeds.add(emb)
        im = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', ph, re.I)
        thumb = im.group(1) if im else "https://images.metahub.space/poster/small/tt8289930/img"
        ep = {
            "id": emb,
            "vid": emb,
            "title": title,
            "url": emb,
            "thumb": thumb,
            "duration": "سباق كامل HD" if kind == "race" else "تصفيات / Sprint كاملة",
            "published": "",
        }
        if kind == "race":
            race_eps.append(ep)
        else:
            qual_eps.append(ep)

    shows: list[dict[str, Any]] = []
    latest_items: list[dict[str, Any]] = []
    if race_eps:
        shows.append(_write_show(REPO / "f1", "f1_full_races_verified", {
            "name": "Formula 1 · السباقات الكاملة 2025–2026 (NEW)",
            "creator": "Full Grand Prix Replays · HD مفحوصة ومباشرة",
            "category": "NEW · أحدث السباقات",
            "avatar": race_eps[0]["thumb"],
        }, race_eps))
        for ep in race_eps[:8]:
            latest_items.append({
                **ep,
                "category": "NEW · أحدث السباقات",
                "creator": "Formula 1 · سباق كامل",
                "show_id": "f1_full_races_verified",
                "show_name": "Formula 1 · السباقات الكاملة",
            })
    if qual_eps:
        shows.append(_write_show(REPO / "f1", "f1_full_quali_verified", {
            "name": "Formula 1 · التصفيات وسباقات Sprint الكاملة",
            "creator": "Qualifying & Sprint Full Replays · HD مفحوصة",
            "category": "سباقات كاملة",
            "avatar": qual_eps[0]["thumb"],
        }, qual_eps))
    return shows, latest_items


def build_f1() -> None:
    root = REPO / "f1"
    root.mkdir(parents=True, exist_ok=True)

    full_f1_shows, full_f1_latest = _fetch_fullraces_f1(max_pages=4)
    f1_all = _yt_fetch("https://www.youtube.com/@Formula1/videos", limit=80, min_dur=150)

    race_hl = [e for e in f1_all if re.search(r"race highlights|sprint highlights|qualifying highlights|grand prix", e["title"], re.I)]
    radio_top = [e for e in f1_all if e not in race_hl and re.search(r"radio|top 10|onboard|pole|lap|jolyon|tech|analysis|best", e["title"], re.I)]
    other_new = [e for e in f1_all if e not in race_hl and e not in radio_top]

    shows: list[dict[str, Any]] = list(full_f1_shows)
    latest_rail: list[dict[str, Any]] = list(full_f1_latest)

    if race_hl:
        shows.append(_write_show(root, "f1_new_races", {
            "name": "Formula 1 · أحدث ملخصات السباقات والتصفيات (NEW)",
            "creator": "Formula 1 Official · تحديث يومي تلقائي",
            "category": "NEW · أحدث السباقات",
            "avatar": race_hl[0]["thumb"],
        }, race_hl[:36]))
        for ep in race_hl[:8]:
            latest_rail.append({
                "id": ep["id"],
                "vid": ep["vid"],
                "title": ep["title"],
                "url": ep["url"],
                "thumb": ep["thumb"],
                "duration": ep["duration"],
                "category": "NEW · أحدث السباقات",
                "creator": "Formula 1 Official",
                "show_id": "f1_new_races",
                "show_name": "Formula 1 · أحدث السباقات",
            })

    if radio_top:
        shows.append(_write_show(root, "f1_radio_onboards", {
            "name": "Formula 1 · Radio Rewind · Top 10 · Onboards",
            "creator": "Formula 1 Official · تحليلات ولقطات حصرية",
            "category": "لقطات وتحليلات F1",
            "avatar": radio_top[0]["thumb"],
        }, radio_top[:30]))

    if other_new:
        shows.append(_write_show(root, "f1_latest_extras", {
            "name": "Formula 1 · أخبار وكواليس السائقين (NEW)",
            "creator": "Formula 1 Official · Paddock & Interviews",
            "category": "NEW · أحدث السباقات",
            "avatar": other_new[0]["thumb"],
        }, other_new[:24]))

    plus_f1 = [
        _plus_show("f1_dts_plus", "Formula 1: Drive to Survive · كامل المواسم", "Formula 1: Drive to Survive", "Netflix · Plus+ 1080p · مترجم بالعربية · 2019–2026", "وثائقيات ومسلسلات F1", 87083, "tt8289930", 78),
        _plus_show("f1_academy_plus", "F1: The Academy · جديد 2025", "F1: The Academy", "Netflix · Plus+ 1080p · مترجم بالعربية · 2025", "NEW · أحدث السباقات", 289742, "tt36711188", 7),
        _plus_show("f1_brawn_plus", "Brawn: The Impossible Formula 1 Story", "Brawn: The Impossible Formula 1 Story", "Disney+ · Plus+ 1080p · مترجم بالعربية · 2023", "وثائقيات ومسلسلات F1", 233254, "tt22297946", 4),
        _plus_show("f1_senna_plus", "Senna · أسطورة الفورمولا 1 (2024)", "Senna", "Netflix · Plus+ 1080p · مترجم بالعربية · 2024", "وثائقيات ومسلسلات F1", 211039, "tt9145758", 7),
    ]
    shows.extend(plus_f1)

    total_eps = sum(int(s.get("episode_count") or 0) for s in shows)
    catalog = {
        "version": 2,
        "updated_at": _now_iso(),
        "total_shows": len(shows),
        "total_episodes": total_eps,
        "categories": ["الكل", "NEW · أحدث السباقات", "سباقات كاملة", "وثائقيات ومسلسلات F1", "لقطات وتحليلات F1"],
        "latest": latest_rail[:16],
        "shows": shows,
    }
    (root / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[f1] {len(shows)} shows ({len(full_f1_shows)} verified full-race hubs), {total_eps} episodes, {len(catalog['latest'])} latest items")


if __name__ == "__main__":
    build_wrestling()
    build_f1()
