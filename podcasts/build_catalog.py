#!/usr/bin/env python3
"""Build a massive, organized Arabic Podcasts & Creators catalog for GitHub Pages.
Outputs:
  - podcasts/catalog.json         (lightweight index: shows metadata + latest 80 episodes)
  - podcasts/shows/<id>.json      (full episode list per creator/show)
"""
import json, os, re, subprocess, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

OUT_DIR = "/home/ubuntu/repos/MTK-MEDIA/podcasts"
SHOWS_DIR = os.path.join(OUT_DIR, "shows")
CATALOG_PATH = os.path.join(OUT_DIR, "catalog.json")
YTDLP = "/home/ubuntu/.local/bin/yt-dlp"

# (id, name, creator, category, url, limit, filter_regex, pinned_vids)
SHOWS_SPEC = [
    # --- Featured Stars ---
    ("daheeh", "الدحيح", "أحمد الغندور", "ثقافة وعلوم",
     "https://www.youtube.com/@NewMedia_Life/videos", 120, None, ["N_bi4jLus3M"]),
    ("joe_hattab", "جو حطاب", "Joe Hattab", "رحلات ومغامرات",
     "https://www.youtube.com/@JoeHattab/videos", 150, None, []),
    ("finjan", "بودكاست فنجان", "عبدالرحمن أبومالح · ثمانية", "بودكاست وحوارات",
     "https://www.youtube.com/@thmanyahPodcasts/videos", 320, r"فنجان", []),
    ("mrbeast_ar", "MrBeast بالعربي", "مستر بيست · مدبلج عربي", "مدبلج بالعربي",
     "https://www.youtube.com/@MrBeastArabic/videos", 150, None, []),

    # --- Top Podcasts & Interviews ---
    ("abtalks", "ABtalks", "أنس بوخش", "بودكاست وحوارات",
     "https://www.youtube.com/@ABtalks/videos", 120, None, []),
    ("bidon_waraq", "بودكاست بدون ورق", "فيصل العقل", "بودكاست وحوارات",
     "https://www.youtube.com/@BidonWaraq/videos", 120, None, []),
    ("fahem", "بودكاست فاهم", "فاهم بودكاست", "بودكاست وحوارات",
     "https://www.youtube.com/@Fahem.Podcast/videos", 120, None, []),
    ("areeka", "بودكاست أريكة", "بيبي وطارق", "بودكاست وحوارات",
     "https://www.youtube.com/@AreekaPodcast/videos", 120, None, []),
    ("mics", "مايكس · كنبة السبت وأسمار", "شبكة مايكس", "بودكاست وحوارات",
     "https://www.youtube.com/@MicsPodc/videos", 120, None, []),
    ("murabba", "بودكاست مربع", "حاتم النجار · ثمانية", "بودكاست وحوارات",
     "https://www.youtube.com/@thmanyahPodcasts/videos", 320, r"مربع", []),
    ("socrates", "بودكاست سقراط", "عمر الجريسي · ثمانية", "بودكاست وحوارات",
     "https://www.youtube.com/@thmanyahPodcasts/videos", 320, r"سقراط", []),
    ("mukhtalif", "إذاعة مختلف", "بودكاست بترولي ومختلف", "بودكاست وحوارات",
     "https://www.youtube.com/@Mukhtalif_Career/videos", 100, None, []),
    ("kalam_yenawar", "بودكاست كلام ينوّر", "TPP Network", "بودكاست وحوارات",
     "https://www.youtube.com/@tpp.network/videos", 100, None, []),
    ("aljazeera_prog", "الجزيرة · برامج وبودكاست", "شبكة الجزيرة", "بودكاست وحوارات",
     "https://www.youtube.com/@Aljazeera.Programs/videos", 100, None, []),

    # --- Travel & Adventures ---
    ("ibn_hattuta", "ابن حتوتة", "قاسم الحتو · Ibn Hattuta", "رحلات ومغامرات",
     "https://www.youtube.com/@IbnHattuta/videos", 140, None, []),
    ("omar_farooq", "عمر فاروق", "عمر فاروق · عمر يجرب", "رحلات ومغامرات",
     "https://www.youtube.com/@omr94/videos", 120, None, []),
    ("shugairi", "أحمد الشقيري", "خواطر وسين · آرام", "رحلات ومغامرات",
     "https://www.youtube.com/@aramtv/videos", 120, None, []),

    # --- Arabic-Dubbed Global Giants ---
    ("kurzgesagt_ar", "بكل بساطة · Kurzgesagt", "مدبلج عربي · علوم وفضاء", "مدبلج بالعربي",
     "https://www.youtube.com/@kurzgesagt_ar/videos", 120, None, []),
    ("veritasium_ar", "Veritasium بالعربي", "فريتاسيوم · مدبلج عربي", "مدبلج بالعربي",
     "https://www.youtube.com/@veritasiumarabic-8392/videos", 120, None, []),
    ("ted_ed_ar", "TED-Ed بالعربي", "تيد إيد · مدبلج عربي", "مدبلج بالعربي",
     "https://www.youtube.com/@TEDEdArabic/videos", 120, None, []),
    ("mark_rober_ar", "Mark Rober بالعربي", "مارك روبر · مدبلج عربي", "مدبلج بالعربي",
     "https://www.youtube.com/@MarkRoper_e/videos", 80, None, []),

    # --- Culture, Science & Docs ---
    ("ajplus", "AJ+ كبريت", "وثائقيات وثقافة عربية", "ثقافة وعلوم",
     "https://www.youtube.com/@AJpluskibreet/videos", 200, None, []),
    ("thmanyah_docs", "وثائقيات ثمانية", "أفلام ووثائقيات ثمانية", "ثقافة وعلوم",
     "https://www.youtube.com/@thmanyah/videos", 120, None, []),
    ("mohamed_qasem", "سايوير · د. محمد قاسم", "د. محمد قاسم", "ثقافة وعلوم",
     "https://www.youtube.com/@mohamedqasem/videos", 100, None, []),
    ("ali_m_ali", "علي محمد علي", "ملخصات كتب وفكر", "ثقافة وعلوم",
     "https://www.youtube.com/@AliMuhammadAli/videos", 100, None, []),
    ("yalla_docs", "يلا وثائقيات", "قصص ووثائقيات", "ثقافة وعلوم",
     "https://www.youtube.com/@YallaDocs/videos", 80, None, []),

    # --- Self-Development & Awareness ---
    ("droos", "دروس أونلاين", "أحمد أبو زيد", "تطوير ووعي",
     "https://www.youtube.com/@DroosOnline4u/videos", 120, None, []),
    ("dupamicaffeine", "دوباميكافين", "ناصر العقيل", "تطوير ووعي",
     "https://www.youtube.com/@dupamicaffeine/videos", 120, None, []),
    ("waie", "بودكاست وعي", "أحمد عامر وحازم وشريف", "تطوير ووعي",
     "https://www.youtube.com/@waie/videos", 120, None, []),
    ("eh_el_moshkla", "بودكاست إيه المشكلة", "ياسر ممدوح وأمير منير", "تطوير ووعي",
     "https://www.youtube.com/@eh_el_moshkla/videos", 120, None, []),
    ("kareem_esmail", "كريم إسماعيل", "بودكاست وتطوير ذاتي", "تطوير ووعي",
     "https://www.youtube.com/@KareemEsmail/videos", 100, None, []),
    ("emad_rashad", "د. عماد رشاد عثمان", "التعافي والوعي النفسي", "تطوير ووعي",
     "https://www.youtube.com/@EmadRashadOsman/videos", 100, None, []),
    ("abdullah_alawi", "عبدالله العلاوي", "تطوير الذات والعادات", "تطوير ووعي",
     "https://www.youtube.com/@Abdullah_yw/videos", 100, None, []),
    ("yasser_mamdouh", "ياسر ممدوح", "وعي وبودكاست", "تطوير ووعي",
     "https://www.youtube.com/@YasserMamdouh/videos", 100, None, []),

    # --- Business & Economy ---
    ("sawalif", "سوالف بزنس", "مشهور الدبيان · ثمانية", "أعمال واقتصاد",
     "https://www.youtube.com/@thmanyahPodcasts/videos", 320, r"سوالف بزنس|بزنس", []),
    ("mokhbir", "المخبر الاقتصادي", "أشرف إبراهيم · AJ+", "أعمال واقتصاد",
     "https://www.youtube.com/@AJpluskibreet/videos", 200, r"المخبر الاقتصادي", []),

    # --- Entertainment & Sports ---
    ("aboflah", "أبو فلة · AboFlah", "حسن سليمان", "ترفيه ورياضة",
     "https://www.youtube.com/@AboFlah/videos", 120, None, []),
    ("murtada", "بودكاست مرتدة", "رياضة ثمانية", "ترفيه ورياضة",
     "https://www.youtube.com/@thmanyahSports/videos", 100, None, []),
    ("hussain_abdullah", "حسين عبدالله", "رسوم متحركة وقصص", "ترفيه ورياضة",
     "https://www.youtube.com/@HussainAHN/videos", 100, None, []),
    ("mahmoud_ismail", "محمود إسماعيل TV", "مراجعات وقصص", "ترفيه ورياضة",
     "https://www.youtube.com/@MahmoudIsmailTV/videos", 100, None, []),
    ("ahmed_behiry", "أحمد البحيري", "قصص وتحليلات", "ترفيه ورياضة",
     "https://www.youtube.com/@AhmedBehiry/videos", 100, None, []),

    # --- Religion & Thought ---
    ("elkamali", "الشيخ سعيد الكملي", "أدب وفقه وتاريخ", "دين وفكر",
     "https://www.youtube.com/@elkamali/videos", 100, None, []),
    ("othman_alkamees", "الشيخ عثمان الخميس", "دروس وتاريخ إسلامي", "دين وفكر",
     "https://www.youtube.com/@othmanalkamees/videos", 100, None, []),
    ("mustafa_hosny", "مصطفى حسني", "خواطر وبودكاست إيماني", "دين وفكر",
     "https://www.youtube.com/@MustafaHosny/videos", 100, None, []),
]


def fmt_dur(sec):
    if not sec:
        return ""
    sec = int(sec)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_views(v):
    if not v:
        return ""
    v = int(v)
    if v >= 1_000_000:
        return f"{v / 1_000_000:.1f}M"
    if v >= 1_000:
        return f"{v / 1_000:.0f}K"
    return str(v)


def fetch_channel(url, limit):
    cmd = [
        YTDLP, "--flat-playlist", "--dump-json",
        "--playlist-end", str(limit), "--no-warnings",
        "--extractor-args", "youtube:lang=ar", url,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        items = []
        for line in r.stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            vid = d.get("id") or ""
            title = (d.get("title") or "").strip()
            if not vid or len(vid) != 11 or not title or title in ("[Deleted video]", "[Private video]"):
                continue
            dur = d.get("duration") or 0
            # Skip ultra-short clips (< 90s)
            if dur and dur < 90:
                continue
            items.append({
                "vid": vid,
                "title": title,
                "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                "duration": fmt_dur(dur),
                "duration_sec": int(dur) if dur else 0,
                "views": int(d.get("view_count") or 0),
                "views_txt": fmt_views(d.get("view_count") or 0),
            })
        return items
    except Exception:
        return []


def fetch_oembed(vid):
    u = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json"
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read().decode("utf-8"))
        return {
            "vid": vid,
            "title": d.get("title") or "حلقة مميزة",
            "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "duration": "",
            "duration_sec": 0,
            "views": 0,
            "views_txt": "",
        }
    except Exception:
        return None


def main():
    os.makedirs(SHOWS_DIR, exist_ok=True)
    # Deduplicate channel fetches with max limit per URL
    url_limits = {}
    for _, _, _, _, url, lim, _, _ in SHOWS_SPEC:
        url_limits[url] = max(url_limits.get(url, 0), lim)

    print(f"Fetching {len(url_limits)} YouTube channels in parallel (full lists)...")
    cache = {}
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(fetch_channel, u, lim): u for u, lim in url_limits.items()}
        for f, u in futs.items():
            res = f.result()
            cache[u] = res
            print(f"  {'OK' if res else 'EMPTY'} {u}: {len(res)} items")

    shows_index = []
    latest_pool = []
    total_eps = 0
    seen_global = set()

    for sid, name, creator, cat, url, lim, flt, pinned in SHOWS_SPEC:
        raw = cache.get(url, [])
        if flt:
            rx = re.compile(flt, re.I)
            raw = [x for x in raw if rx.search(x["title"])]

        eps = []
        seen_local = set()

        for pv in pinned:
            ep = fetch_oembed(pv)
            if ep and ep["vid"] not in seen_local:
                seen_local.add(ep["vid"])
                seen_global.add(ep["vid"])
                eps.append(ep)

        for x in raw:
            v = x["vid"]
            if v in seen_local:
                continue
            # Allow same video in dedicated filtered sub-show (e.g. mokhbir vs ajplus) only if not in same show
            seen_local.add(v)
            eps.append(dict(x))

        if not eps:
            print(f"  SKIP {sid} ({name}): 0 episodes")
            continue

        # Assign rank (0 = newest)
        for idx, e in enumerate(eps):
            e["rank"] = idx

        # Write full per-show JSON file
        show_file = os.path.join(SHOWS_DIR, f"{sid}.json")
        show_payload = {
            "id": sid,
            "name": name,
            "creator": creator,
            "category": cat,
            "avatar": eps[0]["thumb"],
            "episode_count": len(eps),
            "episodes": eps,
        }
        with open(show_file, "w", encoding="utf-8") as f:
            json.dump(show_payload, f, ensure_ascii=False, separators=(",", ":"))

        total_views = sum(e.get("views", 0) for e in eps)
        shows_index.append({
            "id": sid,
            "name": name,
            "creator": creator,
            "category": cat,
            "avatar": eps[0]["thumb"],
            "episode_count": len(eps),
            "total_views": total_views,
            "total_views_txt": fmt_views(total_views),
            "file": f"shows/{sid}.json",
        })
        total_eps += len(eps)

        # Contribute top 3 newest episodes from each show to the separate "Latest" feed
        for pos, e in enumerate(eps[:3]):
            latest_pool.append({
                "vid": e["vid"],
                "title": e["title"],
                "thumb": e["thumb"],
                "duration": e["duration"],
                "views_txt": e["views_txt"],
                "show_id": sid,
                "show_name": name,
                "creator": creator,
                "category": cat,
                "_sort": (pos, -e.get("views", 0)),
            })

    # Deduplicate latest by vid
    latest_pool.sort(key=lambda x: x["_sort"])
    latest = []
    seen_lat = set()
    for x in latest_pool:
        if x["vid"] in seen_lat:
            continue
        seen_lat.add(x["vid"])
        latest.append({k: v for k, v in x.items() if k != "_sort"})
        if len(latest) >= 80:
            break

    cats = ["الكل"]
    for sh in shows_index:
        if sh["category"] not in cats:
            cats.append(sh["category"])

    catalog = {
        "version": 2,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_shows": len(shows_index),
        "total_episodes": total_eps,
        "categories": cats,
        "latest": latest,
        "shows": shows_index,
    }
    with open(CATALOG_PATH, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, separators=(",", ":"))

    idx_kb = os.path.getsize(CATALOG_PATH) // 1024
    print(f"\nBUILT {CATALOG_PATH}: {len(shows_index)} shows, {total_eps} episodes, {len(latest)} latest, index={idx_kb}KB")


if __name__ == "__main__":
    main()
