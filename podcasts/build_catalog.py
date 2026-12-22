#!/usr/bin/env python3
"""Build curated Arabic Podcasts catalog (200+ real YouTube episodes) for GitHub Pages.
Organized by creator/show + separate 'latest' feed sorted by recency.
"""
import concurrent.futures, json, os, subprocess, urllib.request
from datetime import datetime, timezone

SHOWS_SPEC = [
    # (id, name, creator, category, url, max_eps, filter_kw, pinned_vids)
    ("aldaheeh", "الدحيح", "أحمد الغندور", "ثقافة وعلوم", "https://www.youtube.com/@NewMedia_Life/videos", 15, "", ["N_bi4jLus3M"]),
    ("fnjan", "بودكاست فنجان", "عبد الرحمن أبومالح · ثمانية", "حوارات", "https://www.youtube.com/@thmanyahPodcasts/videos", 14, "فنجان", []),
    ("joehattab", "جو حطاب", "Joe Hattab", "رحلات وقصص", "https://www.youtube.com/@JoeHattab/videos", 12, "", []),
    ("abtalks", "ABtalks", "أنس بوخش", "حوارات", "https://www.youtube.com/@ABtalks/videos", 12, "", []),
    ("bedoonwaraq", "بودكاست بدون ورق", "فيصل العقل", "حوارات", "https://www.youtube.com/@BidonWaraq/videos", 12, "", []),
    ("droos", "بودكاست دروس أونلاين", "أحمد أبو زيد", "تطوير ووعي", "https://www.youtube.com/@DroosOnline4u/videos", 12, "", []),
    ("waie", "بودكاست وعي", "أحمد عامر وحازم وشريف", "تطوير ووعي", "https://www.youtube.com/@waie/videos", 12, "", []),
    ("ehelmoshkla", "بودكاست إيه المشكلة", "أمير منير وياسر ممدوح", "تطوير ووعي", "https://www.youtube.com/@eh_el_moshkla/videos", 12, "", []),
    ("fahem", "بودكاست فاهم", "أحمد العريان", "تطوير ووعي", "https://www.youtube.com/@Fahem.Podcast/videos", 12, "", []),
    ("areeka", "بودكاست أريكة", "معاذ وببي", "ترفيه ورياضة", "https://www.youtube.com/@AreekaPodcast/videos", 12, "", []),
    ("mics", "مايكس · كنبة السبت وأصفار", "شبكة مايكس للبودكاست", "حوارات", "https://www.youtube.com/@MicsPodc/videos", 12, "", []),
    ("sawalif", "سوالف بزنس", "مشهور الدبيان · ثمانية", "أعمال واقتصاد", "https://www.youtube.com/@thmanyahPodcasts/videos", 10, "سوالف بزنس", []),
    ("socrates", "بودكاست سقراط", "عمر الجريسي · ثمانية", "أعمال واقتصاد", "https://www.youtube.com/@thmanyahPodcasts/videos", 10, "سقراط", []),
    ("ajplus", "AJ+ كبريت · المخبر الاقتصادي", "أشرف إبراهيم · AJ+", "أعمال واقتصاد", "https://www.youtube.com/@AJpluskibreet/videos", 12, "", []),
    ("ibnhattuta", "ابن حتوتة", "Ibn Hattuta", "رحلات وقصص", "https://www.youtube.com/@IbnHattuta/videos", 12, "", []),
    ("omarfarooq", "عمر فاروق", "Omar Farooq", "رحلات وقصص", "https://www.youtube.com/@omr94/videos", 10, "", []),
    ("hussein", "حسين عبدالله", "Hussain Abdullah", "ثقافة وعلوم", "https://www.youtube.com/@HussainAHN/videos", 12, "", []),
    ("dupamicaffeine", "دوباميكافين", "ناصر العقيل", "ثقافة وعلوم", "https://www.youtube.com/@dupamicaffeine/videos", 12, "", []),
    ("mortada", "بودكاست مرتدة", "ثمانية الرياضية", "ترفيه ورياضة", "https://www.youtube.com/@thmanyahSports/videos", 10, "", []),
    ("mukhtalif", "إذاعة مختلف", "بودكاست مهني وريادي", "أعمال واقتصاد", "https://www.youtube.com/@Mukhtalif_Career/videos", 10, "", []),
]

def fmt_dur(sec):
    if not sec or not isinstance(sec, (int, float)):
        return ""
    s = int(sec)
    h, m, r = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{r:02d}" if h else f"{m}:{r:02d}"

def fmt_views(v):
    if not v or not isinstance(v, (int, float)):
        return ""
    v = int(v)
    if v >= 1_000_000:
        return f"{v/1_000_000:.1f}M"
    if v >= 1_000:
        return f"{v/1_000:.0f}K"
    return str(v)

def fetch_yt_channel(url, limit=30):
    cmd = [
        "/home/ubuntu/.local/bin/yt-dlp",
        "--flat-playlist",
        "--dump-json",
        "--playlist-end", str(limit),
        "--no-warnings",
        "--extractor-args", "youtube:lang=ar",
        url,
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
    rows = []
    for ln in p.stdout.splitlines():
        ln = ln.strip()
        if not ln.startswith("{"):
            continue
        try:
            rows.append(json.loads(ln))
        except Exception:
            pass
    return rows

def fetch_single_video(vid):
    try:
        u = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json"
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            d = json.loads(r.read().decode("utf-8", "ignore"))
        return {
            "vid": vid,
            "title": d.get("title", ""),
            "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "duration": "",
            "duration_sec": 0,
            "views": 0,
            "views_txt": "",
            "rank": 0,
        }
    except Exception:
        return None

def main():
    unique_urls = {}
    for spec in SHOWS_SPEC:
        u = spec[4]
        lim = 90 if u == "https://www.youtube.com/@thmanyahPodcasts/videos" else (35 if spec[6] else 20)
        unique_urls[u] = max(unique_urls.get(u, 0), lim)

    channel_data = {}
    print(f"Fetching {len(unique_urls)} YouTube channels in parallel...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=9) as ex:
        futs = {ex.submit(fetch_yt_channel, u, lim): u for u, lim in unique_urls.items()}
        for fut in concurrent.futures.as_completed(futs):
            u = futs[fut]
            try:
                channel_data[u] = fut.result()
                print(f"  OK {u}: {len(channel_data[u])} items")
            except Exception as e:
                print(f"  ERR {u}: {e}")
                channel_data[u] = []

    shows = []
    latest_pool = []
    seen_global = set()

    for idx_show, (sid, name, creator, cat, url, max_eps, kw, pinned) in enumerate(SHOWS_SPEC):
        raw_items = channel_data.get(url, [])
        eps = []
        seen_local = set()

        for pv in pinned:
            info = fetch_single_video(pv)
            if info and pv not in seen_local:
                seen_local.add(pv)
                seen_global.add(pv)
                eps.append(info)

        for pos, it in enumerate(raw_items):
            if len(eps) >= max_eps:
                break
            vid = it.get("id") or ""
            title = (it.get("title") or "").strip()
            dur = it.get("duration") or 0
            if not vid or len(vid) != 11 or vid in seen_local or vid in seen_global:
                continue
            if not title or title.lower() in ("[deleted video]", "[private video]"):
                continue
            if dur and dur < 180:
                continue
            if kw and kw not in title:
                continue
            views = it.get("view_count") or 0
            thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
            ep = {
                "vid": vid,
                "title": title,
                "thumb": thumb,
                "duration": fmt_dur(dur),
                "duration_sec": int(dur or 0),
                "views": int(views or 0),
                "views_txt": fmt_views(views),
                "rank": pos + 1,
            }
            seen_local.add(vid)
            seen_global.add(vid)
            eps.append(ep)

        if not eps:
            print(f"  WARN: show {sid} had 0 episodes!")
            continue

        avatar = eps[0]["thumb"]
        total_views = sum(e["views"] for e in eps)
        shows.append({
            "id": sid,
            "name": name,
            "creator": creator,
            "category": cat,
            "avatar": avatar,
            "episode_count": len(eps),
            "total_views": total_views,
            "total_views_txt": fmt_views(total_views),
            "episodes": eps,
        })

        for r_idx, ep in enumerate(eps[:3]):
            latest_pool.append({
                "vid": ep["vid"],
                "title": ep["title"],
                "thumb": ep["thumb"],
                "duration": ep["duration"],
                "views_txt": ep["views_txt"],
                "show_id": sid,
                "show_name": name,
                "creator": creator,
                "category": cat,
                "_sort": (r_idx, idx_show),
            })

    latest_pool.sort(key=lambda x: x["_sort"])
    latest = [{k: v for k, v in x.items() if k != "_sort"} for x in latest_pool[:48]]

    categories = ["الكل"] + list(dict.fromkeys(s["category"] for s in shows))
    total_eps = sum(s["episode_count"] for s in shows)

    catalog = {
        "version": 1,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_shows": len(shows),
        "total_episodes": total_eps,
        "categories": categories,
        "latest": latest,
        "shows": shows,
    }
    out_path = "/home/ubuntu/repos/MTK-MEDIA/podcasts/catalog.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, separators=(",", ":"))
    print(f"BUILT {out_path}: {len(shows)} shows, {total_eps} episodes, {len(latest)} latest, size={os.path.getsize(out_path)//1024}KB")

if __name__ == "__main__":
    main()
