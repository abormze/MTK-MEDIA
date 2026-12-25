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
    return {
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


def build_wrestling() -> None:
    root = REPO / "wrestling"
    root.mkdir(parents=True, exist_ok=True)

    # Full shows / full seasons ONLY (no individual match clips per user requirement)
    shows: list[dict[str, Any]] = [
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

    # Remove old individual-match YouTube JSON files if present
    shows_dir = root / "shows"
    if shows_dir.exists():
        for p in shows_dir.glob("*.json"):
            p.unlink()

    total_eps = sum(int(s.get("episode_count") or 0) for s in shows)
    catalog = {
        "version": 2,
        "updated_at": _now_iso(),
        "total_shows": len(shows),
        "total_episodes": total_eps,
        "categories": ["الكل", "NEW · أحدث العروض", "WWE", "UFC", "WCW", "AEW", "TNA"],
        "latest": [],
        "shows": shows,
    }
    (root / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[wrestling] {len(shows)} full shows, {total_eps} full episodes (no separate matches)")


def build_f1() -> None:
    root = REPO / "f1"
    root.mkdir(parents=True, exist_ok=True)

    f1_all = _yt_fetch("https://www.youtube.com/@Formula1/videos", limit=80, min_dur=150)

    race_hl = [e for e in f1_all if re.search(r"race highlights|sprint highlights|qualifying highlights|grand prix", e["title"], re.I)]
    radio_top = [e for e in f1_all if e not in race_hl and re.search(r"radio|top 10|onboard|pole|lap|jolyon|tech|analysis|best", e["title"], re.I)]
    other_new = [e for e in f1_all if e not in race_hl and e not in radio_top]

    shows: list[dict[str, Any]] = []
    latest_rail: list[dict[str, Any]] = []

    if race_hl:
        shows.append(_write_show(root, "f1_new_races", {
            "name": "Formula 1 · أحدث ملخصات السباقات والتصفيات (NEW)",
            "creator": "Formula 1 Official · تحديث يومي تلقائي",
            "category": "NEW · أحدث السباقات",
            "avatar": race_hl[0]["thumb"],
        }, race_hl[:36]))
        for ep in race_hl[:16]:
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
        "categories": ["الكل", "NEW · أحدث السباقات", "وثائقيات ومسلسلات F1", "لقطات وتحليلات F1"],
        "latest": latest_rail[:16],
        "shows": shows,
    }
    (root / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[f1] {len(shows)} shows, {total_eps} episodes, {len(catalog['latest'])} latest items")


if __name__ == "__main__":
    build_wrestling()
    build_f1()
