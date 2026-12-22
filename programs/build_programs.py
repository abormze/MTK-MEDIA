#!/usr/bin/env python3
"""Build a massive Arabic Programs & Classic Theater YouTube catalog for GitHub Pages.
Outputs:
  - programs/catalog.json         (lightweight index: shows metadata + latest/featured 80 items)
  - programs/shows/<id>.json      (full episode/play list per program/collection)
"""
import json, os, subprocess, time
from concurrent.futures import ThreadPoolExecutor

OUT_DIR = "/home/ubuntu/repos/MTK-MEDIA/programs"
SHOWS_DIR = os.path.join(OUT_DIR, "shows")
CATALOG_PATH = os.path.join(OUT_DIR, "catalog.json")
YTDLP = "/home/ubuntu/.local/bin/yt-dlp"

# (id, name, subtitle, category, query, limit, min_dur_sec)
PROGRAMS_SPEC = [
    # --- Classic TV Programs ---
    ("al_hisn", "برنامج الحصن القديم", "النسخة العربية الكلاسيكية · جميع الحلقات", "برامج قديمة",
     "ytsearch70:برنامج الحصن القديم كامل", 70, 480),
    ("millionaire", "من سيربح المليون", "جورج قرداحي · حلقات كاملة", "برامج قديمة",
     "ytsearch60:من سيربح المليون جورج قرداحي حلقة كاملة", 60, 600),
    ("khawater", "برنامج خواطر", "أحمد الشقيري · جميع المواسم", "برامج قديمة",
     "ytsearch70:خواطر أحمد الشقيري حلقة كاملة", 70, 300),
    ("ilm_iman", "العلم والإيمان", "د. مصطفى محمود · حلقات كاملة", "برامج قديمة",
     "ytsearch70:العلم والإيمان مصطفى محمود حلقة كاملة", 70, 600),
    ("musameh", "المسامح كريم", "جورج قرداحي · حلقات كاملة", "برامج قديمة",
     "ytsearch50:المسامح كريم جورج قرداحي حلقة كاملة", 50, 600),
    ("camera_khafeya", "الكاميرا الخفية الكلاسيكية", "إبراهيم نصر · زكية زكريا", "برامج قديمة",
     "ytsearch50:الكاميرا الخفية إبراهيم نصر حلقة كاملة", 50, 240),
    ("shahed_asr", "شاهد على العصر", "الجزيرة · حلقات تاريخية كاملة", "برامج قديمة",
     "ytsearch60:شاهد على العصر الجزيرة حلقة كاملة", 60, 900),
    ("sibaq_mushahideen", "سباق المشاهدين", "حامد الغامدي · حلقات الزمن الجميل", "برامج قديمة",
     "ytsearch45:سباق المشاهدين حلقة كاملة", 45, 600),

    # --- Modern Hit Programs ---
    ("qalbi_itmaan", "قلبي اطمأن", "غيث · جميع المواسم", "برامج جديدة",
     "ytsearch60:قلبي اطمأن غيث حلقة كاملة", 60, 300),
    ("sahibat_saada", "صاحبة السعادة", "إسعاد يونس · حلقات كاملة", "برامج جديدة",
     "ytsearch60:صاحبة السعادة إسعاد يونس حلقة كاملة", 60, 900),
    ("el_bernameg", "البرنامج · باسم يوسف", "باسم يوسف · الحلقات الكاملة", "برامج جديدة",
     "ytsearch60:البرنامج باسم يوسف حلقة كاملة", 60, 600),
    ("seen_shugairi", "برنامج سين", "أحمد الشقيري · حلقات كاملة", "برامج جديدة",
     "ytsearch50:برنامج سين أحمد الشقيري حلقة كاملة", 50, 600),
    ("sadma", "برنامج الصدمة", "مواقف إنسانية · حلقات كاملة", "برامج جديدة",
     "ytsearch50:برنامج الصدمة حلقة كاملة", 50, 300),
    ("mona_shazly", "معكم منى الشاذلي", "لقاءات وحلقات كاملة", "برامج جديدة",
     "ytsearch50:معكم منى الشاذلي حلقة كاملة", 50, 900),
    ("ramez", "مقالب رامز جلال", "حلقات رمضانية كاملة", "برامج جديدة",
     "ytsearch50:برنامج رامز جلال حلقة كاملة", 50, 600),
    ("hebr_serri", "حبر سري", "أسما إبراهيم · لقاءات جريئة", "برامج جديدة",
     "ytsearch45:برنامج حبر سري حلقة كاملة", 45, 900),
    ("ahmar_khat", "أحمر بالخط العريض", "مالك مكتبي · حلقات كاملة", "برامج جديدة",
     "ytsearch45:أحمر بالخط العريض حلقة كاملة", 45, 900),

    # --- Full Arabic Theater Plays ---
    ("plays_adel_imam", "مسرحيات عادل إمام", "الزعيم · مسرحيات كاملة", "مسرحيات كاملة",
     "ytsearch45:مسرحية عادل إمام كاملة", 45, 1800),
    ("plays_samir_ghanem", "مسرحيات سمير غانم", "المتزوجون وأشهر المسرحيات الكاملة", "مسرحيات كاملة",
     "ytsearch45:مسرحية سمير غانم كاملة", 45, 1800),
    ("plays_mohamed_sobhy", "مسرحيات محمد صبحي", "تخاريف ووجهة نظر والجوكر · كاملة", "مسرحيات كاملة",
     "ytsearch45:مسرحية محمد صبحي كاملة", 45, 1800),
    ("plays_egypt_classic", "روائع المسرح المصري الكلاسيكي", "العيال كبرت · ريا وسكينة · سك على بناتك", "مسرحيات كاملة",
     "ytsearch55:مسرحية مصرية كوميدية كاملة قديمة", 55, 1800),
    ("plays_tariq_ali", "مسرحيات طارق العلي", "أشهر المسرحيات الخليجية الكاملة", "مسرحيات كاملة",
     "ytsearch55:مسرحية طارق العلي كاملة", 55, 1800),
    ("plays_kuwait_classic", "مسرحيات عبدالحسين عبدالرضا", "باي باي لندن · سيف العرب · مراهق في الخمسين", "مسرحيات كاملة",
     "ytsearch45:مسرحية عبدالحسين عبدالرضا كاملة", 45, 1800),
    ("plays_duraid_lahham", "مسرحيات دريد لحام", "كاسك يا وطن · غربة · ضيعة تشرين", "مسرحيات كاملة",
     "ytsearch35:مسرحية دريد لحام كاملة", 35, 1800),
    ("masrah_masr", "مسرح مصر · أشرف عبدالباقي", "جميع عروض مسرح مصر الكاملة", "مسرحيات كاملة",
     "ytsearch70:مسرح مصر مسرحية كاملة", 70, 1200),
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


def fetch_spec(spec):
    sid, name, sub, cat, query, lim, min_dur = spec
    cmd = [
        YTDLP, "--flat-playlist", "--dump-json",
        "--playlist-end", str(lim), "--no-warnings",
        "--extractor-args", "youtube:lang=ar", query,
    ]
    eps = []
    seen = set()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=75)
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
            if not vid or len(vid) != 11 or vid in seen or not title:
                continue
            dur = int(d.get("duration") or 0)
            if dur and dur < min_dur:
                continue
            seen.add(vid)
            eps.append({
                "vid": vid,
                "title": title,
                "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                "duration": fmt_dur(dur),
                "duration_sec": dur,
                "views": int(d.get("view_count") or 0),
                "views_txt": fmt_views(d.get("view_count") or 0),
            })
    except Exception:
        pass
    return (spec, eps)


def main():
    os.makedirs(SHOWS_DIR, exist_ok=True)
    print(f"Fetching {len(PROGRAMS_SPEC)} Arabic TV programs & theater collections in parallel...")
    shows_index = []
    latest_pool = []
    total_eps = 0

    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(fetch_spec, PROGRAMS_SPEC))

    for (sid, name, sub, cat, _, _, _), eps in results:
        print(f"  {'OK' if eps else 'EMPTY'} {sid} ({name}): {len(eps)} items")
        if not eps:
            continue
        for idx, e in enumerate(eps):
            e["rank"] = idx

        show_file = os.path.join(SHOWS_DIR, f"{sid}.json")
        with open(show_file, "w", encoding="utf-8") as f:
            json.dump({
                "id": sid,
                "name": name,
                "creator": sub,
                "category": cat,
                "avatar": eps[0]["thumb"],
                "episode_count": len(eps),
                "episodes": eps,
            }, f, ensure_ascii=False, separators=(",", ":"))

        total_views = sum(e.get("views", 0) for e in eps)
        shows_index.append({
            "id": sid,
            "name": name,
            "creator": sub,
            "category": cat,
            "avatar": eps[0]["thumb"],
            "episode_count": len(eps),
            "total_views": total_views,
            "total_views_txt": fmt_views(total_views),
            "file": f"shows/{sid}.json",
        })
        total_eps += len(eps)

        for pos, e in enumerate(eps[:3]):
            latest_pool.append({
                "vid": e["vid"],
                "title": e["title"],
                "thumb": e["thumb"],
                "duration": e["duration"],
                "views_txt": e["views_txt"],
                "show_id": sid,
                "show_name": name,
                "creator": sub,
                "category": cat,
                "_sort": (pos, -e.get("views", 0)),
            })

    latest_pool.sort(key=lambda x: x["_sort"])
    latest = []
    seen_lat = set()
    for x in latest_pool:
        if x["vid"] in seen_lat:
            continue
        seen_lat.add(x["vid"])
        latest.append({k: v for k, v in x.items() if k != "_sort"})
        if len(latest) >= 60:
            break

    cats = ["الكل", "برامج قديمة", "برامج جديدة", "مسرحيات كاملة"]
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
    print(f"\nBUILT {CATALOG_PATH}: {len(shows_index)} collections, {total_eps} episodes/plays, {len(latest)} featured, index={idx_kb}KB")


if __name__ == "__main__":
    main()
