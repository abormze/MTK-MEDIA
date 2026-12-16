import json, re, urllib.request, urllib.parse, time, os, hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"
BASE_URL = "https://ind.bidooo.workers.dev/"
OUT_DIR = "/home/ubuntu/repos/MTK-MEDIA/kidsvip"
SERIES_DIR = os.path.join(OUT_DIR, "s")
os.makedirs(SERIES_DIR, exist_ok=True)

tree = json.load(open("/tmp/kidsvip_tree.json"))

# --- 1) Title cleaning & normalization ---
NOISE_RE = re.compile(
    r"""(?ix)
    \b(?:
        2160p|1080p|720p|480p|360p|4k|uhd|hdr10?|dv|
        bluray|blu-ray|bdrip|brrip|web-dl|webdl|webrip|dvdrip|hdrip|hdtv|remux|
        x264|x265|h\.?264|h\.?265|hevc|avc|10bit|8bit|xvid|divx|
        aac\d*(?:\.\d)?|ac3|ddp?\d?(?:\.\d)?|dts(?:-hd)?|atmos|truehd|flac|mp3|
        dual[\s._-]*audio|multi[\s._-]*audio|multi[\s._-]*subs?|
        arabic|dubbed|subbed|dub|sub|ar|en|eng|
        osn|dsnp|nf|amzn|shahid|mbc3|spacetoon|ast|myegy|akoam|egybest|cima|
        extended|uncut|unrated|remastered|proper|repack|internal|directors?[\s._-]*cut|
        complete[\s._-]*series|hd|hq
    )\b
    """
)
JUNK_MOVIE_RE = re.compile(r"(?i)\b(?:trailer|teaser|sample|deleted|behind\s*the\s*scenes|featurette|bonus|promo|extras?|intro|outro)\b")
YEAR_RE = re.compile(r"(?:^|[\s(\[._-])((?:19|20)\d{2})(?:$|[\s)\]._-])")

def clean_title(raw_name, folder_hint=""):
    s = re.sub(r"\.(?:mkv|mp4|avi|mov|m4v|webm|flv|ts)$", "", raw_name, flags=re.I)
    # Extract year first
    ym = YEAR_RE.search(s) or YEAR_RE.search(folder_hint)
    year = int(ym.group(1)) if ym else 0
    if year < 1920 or year > 2027:
        year = 0
    # Strip bracketed noise like [1080p], [Arabic], [HEVC x265], (Dual Audio)
    s = re.sub(r"[\[\(][^\]\)]*(?:1080p|720p|480p|2160p|4k|x264|x265|hevc|h264|h265|bluray|web-?dl|dvdrip|brrip|arabic|dubbed|subbed|dual|multi|aac|ac3|ddp|10bit|osn|shahid|nf|dsnp|amzn|ast|hd)[^\]\)]*[\]\)]", " ", s, flags=re.I)
    # Remove year token from title body
    if year:
        s = re.sub(rf"[\[\(]?\b{year}\b[\]\)]?", " ", s)
    # Replace dots/underscores with spaces (preserve apostrophes)
    s = re.sub(r"[._]+", " ", s)
    # Remove remaining noise words
    s = NOISE_RE.sub(" ", s)
    # Remove empty brackets / trailing hyphens
    s = re.sub(r"[\[\(]\s*[\]\)]", " ", s)
    s = re.sub(r"\s*[-–—:|]+\s*$", "", s)
    s = re.sub(r"^\s*[-–—:|]+\s*", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    if len(s) < 2 and folder_hint:
        return clean_title(folder_hint, "")
    return s, year

def norm_key(title):
    k = title.lower()
    k = re.sub(r"^(?:the|a|an)\s+", "", k)
    k = re.sub(r"[^a-z0-9\u0600-\u06ff]+", "", k)
    return k

def score_movie(v):
    name = v["name"].lower()
    ext = os.path.splitext(name)[1]
    sc = 0
    if ext in (".mp4", ".m4v"): sc += 40
    elif ext == ".mkv": sc += 38
    elif ext == ".webm": sc += 20
    elif ext == ".avi": sc += 10
    else: sc += 2 # .flv
    if v["cat"] == "movie_4k" or "2160p" in name or "4k" in name: sc += 50
    elif "1080p" in name: sc += 30
    elif "720p" in name: sc += 15
    if "arabic" in name or "dub" in name or "مدبلج" in name: sc += 20
    elif "dual" in name or "multi" in name: sc += 12
    if "subbed" in name and "dub" not in name: sc -= 5
    # Prefer reasonable file size (100MB - 6GB)
    mb = v["size"] / 1048576.0
    if 100 <= mb <= 6000: sc += 10
    elif mb > 6000: sc += 6
    elif mb < 30: sc -= 30
    return sc

# --- 2) Deduplicate Movies ---
# First, skip tiny files or obvious extras/trailers
by_key_year = {}
for v in tree["movie_vids"]:
    if JUNK_MOVIE_RE.search(v["name"]):
        continue
    if v["size"] and v["size"] < 25_000_000:
        continue
    title, year = clean_title(v["name"], v["top"])
    nk = norm_key(title)
    if len(nk) < 2:
        continue
    cand = {
        "title": title,
        "year": year,
        "nk": nk,
        "score": score_movie(v),
        "v": v,
        "is_4k": v["cat"] == "movie_4k" or "2160p" in v["name"].lower() or "4k" in v["name"].lower(),
    }
    ky = (nk, year)
    if ky not in by_key_year or cand["score"] > by_key_year[ky]["score"]:
        by_key_year[ky] = cand

# Collapse year=0 entries into dated entries with same nk
dated_nks = {nk for (nk, y) in by_key_year if y > 0}
final_movies = []
seen_nk_final = set()
for (nk, y), cand in sorted(by_key_year.items(), key=lambda kv: (-kv[1]["score"], kv[0][0])):
    if y == 0 and nk in dated_nks:
        continue
    # Also avoid exact same title+year or duplicate title when year differs by <= 1
    if (nk, y) in seen_nk_final:
        continue
    if y > 0 and ((nk, y - 1) in seen_nk_final or (nk, y + 1) in seen_nk_final):
        continue
    seen_nk_final.add((nk, y))
    final_movies.append(cand)

print(f"Movies raw={len(tree['movie_vids'])} -> deduplicated={len(final_movies)}", flush=True)

# --- 3) Clean & Deduplicate Series ---
# Group overlapping series cleanly into canonical series buckets
SERIES_BUCKETS = [
    ("hunter_x_hunter", "القناص — Hunter X Hunter", "Hunter x Hunter", "مدبلج"),
    ("tom_and_jerry", "توم وجيري — Tom & Jerry", "Tom and Jerry", "كلاسيك"),
    ("pink_panther", "النمر الوردي — Pink Panther", "The Pink Panther Show", "كلاسيك"),
    ("looney_tunes", "لوني تونز — Looney Tunes", "Looney Tunes", "1080p"),
    ("shaun_the_sheep", "شون ذا شيب — Shaun the Sheep", "Shaun the Sheep", "S01-S05"),
    ("mr_bean", "مستر بين — Mr. Bean Animated", "Mr. Bean: The Animated Series", "كامل"),
    ("donald_duck", "بطوط — Donald Duck", "Donald Duck", "كلاسيك"),
    ("mickey_mouse", "ميكي ماوس — Mickey Mouse", "Mickey Mouse", "مدبلج"),
    ("pluto", "بلوتو — Pluto Classic", "Pluto", "1080p"),
    ("the_simpsons", "عائلة سيمبسون — The Simpsons", "The Simpsons", "مترجم"),
    ("rick_and_morty", "ريك ومورتي — Rick & Morty", "Rick and Morty", "مترجم"),
    ("inside_job", "Inside Job", "Inside Job", "مترجم"),
    ("yogi_bear", "الدب يوغي — The Yogi Bear Show", "The Yogi Bear Show", "1080p"),
    ("woody_woodpecker", "نقار الخشب وأصدقاءه", "Woody Woodpecker", "كامل"),
    ("the_owl", "البومة — The Owl", "The Owl", "كامل"),
    ("angry_birds_toons", "Angry Birds Toons", "Angry Birds Toons", "كامل"),
    ("angry_birds_blues", "Angry Birds Blues", "Angry Birds Blues", "720p"),
    ("angry_birds_stella", "Angry Birds Stella", "Angry Birds Stella", "720p"),
    ("angry_birds_summer", "Angry Birds: Summer Madness", "Angry Birds: Summer Madness", "S01"),
    ("eena_meena_deeka", "Eena Meena Deeka", "Eena Meena Deeka", "1080p"),
    ("harveytoons", "The HarveyToons Show", "The HarveyToons Show", "كلاسيك"),
    ("the_inspector", "المفتش — The Inspector", "The Inspector", "كلاسيك"),
    ("barney_bear", "Barney Bear", "Barney Bear", "كلاسيك"),
    ("blue_racer", "The Blue Racer", "The Blue Racer", "كلاسيك"),
]

def map_series_bucket(top_name):
    tl = top_name.lower()
    if "hunter" in tl: return "hunter_x_hunter"
    if "tom" in tl and "jerry" in tl: return "tom_and_jerry"
    if "pink panther" in tl: return "pink_panther"
    if "looney" in tl: return "looney_tunes"
    if "shaun" in tl: return "shaun_the_sheep"
    if "mr bean" in tl: return "mr_bean"
    if "donald" in tl: return "donald_duck"
    if "mickey" in tl: return "mickey_mouse"
    if "pluto" in tl: return "pluto"
    if "simpsons" in tl: return "the_simpsons"
    if "rick" in tl: return "rick_and_morty"
    if "inside job" in tl: return "inside_job"
    if "yogi" in tl: return "yogi_bear"
    if "نقار الخشب" in tl or "woody" in tl: return "woody_woodpecker"
    if "owl" in tl: return "the_owl"
    if "blues" in tl: return "angry_birds_blues"
    if "stella" in tl: return "angry_birds_stella"
    if "summer" in tl: return "angry_birds_summer"
    if "angry birds" in tl: return "angry_birds_toons"
    if "eena meena" in tl: return "eena_meena_deeka"
    if "harvey" in tl: return "harveytoons"
    if "inspector" in tl: return "the_inspector"
    if "barney" in tl: return "barney_bear"
    if "blue racer" in tl: return "blue_racer"
    return None

bucket_vids = {b[0]: [] for b in SERIES_BUCKETS}
for path, info in tree["series_map"].items():
    bid = map_series_bucket(info["top"])
    if not bid:
        continue
    vids = info["vids"]
    # For Hunter X Hunter, prefer Spacetoon Arabic Dubbed folder ONLY so we don't duplicate 1999/2011/Dubbed!
    if bid == "hunter_x_hunter":
        dub_vids = [v for v in vids if "spacetoon" in v["path"].lower() or "مدبلج" in v["path"].lower()]
        if dub_vids:
            vids = dub_vids
    bucket_vids[bid].extend(vids)

# Deduplicate episodes inside each series bucket
final_series = []
for bid, disp_name, search_q, tag in SERIES_BUCKETS:
    raw_eps = bucket_vids.get(bid, [])
    if not raw_eps:
        continue
    seen_ep = {}
    for v in raw_eps:
        if JUNK_MOVIE_RE.search(v["name"]):
            continue
        ext = os.path.splitext(v["name"].lower())[1]
        if ext not in (".mp4", ".mkv", ".m4v", ".webm", ".avi"):
            continue
        ep_clean, _ = clean_title(v["name"])
        ek = norm_key(ep_clean) or v["name"].lower()
        sc = (30 if ext in (".mp4", ".mkv", ".m4v") else 10) + (20 if "1080p" in v["name"].lower() else 0)
        if ek not in seen_ep or sc > seen_ep[ek][0]:
            seen_ep[ek] = (sc, ep_clean, v)
    eps_sorted = sorted(seen_ep.values(), key=lambda x: x[2]["path"].lower())
    ep_objs = []
    for idx, (_, ep_clean, v) in enumerate(eps_sorted, 1):
        u = BASE_URL + urllib.parse.quote(v["path"], safe="/:")
        short_lbl = f"الحلقة {idx}"
        ep_title = f"{disp_name} - {ep_clean}" if ep_clean and len(ep_clean) <= 55 else f"{disp_name} - الحلقة {idx}"
        ep_objs.append({"label": short_lbl, "title": ep_title, "url": u})
    if ep_objs:
        final_series.append({
            "id": bid,
            "name": disp_name,
            "search_q": search_q,
            "tag": tag,
            "episodes": ep_objs,
        })

print(f"Series deduplicated={len(final_series)} (total eps={sum(len(s['episodes']) for s in final_series)})", flush=True)

# --- 4) Fetch Official HD Posters from Stremio Cinemeta ---
poster_cache_path = "/tmp/kidsvip_posters.json"
poster_cache = json.load(open(poster_cache_path)) if os.path.isfile(poster_cache_path) else {}

def fetch_poster(kind, query, year=0):
    ck = f"{kind}:{query.lower()}:{year}"
    if ck in poster_cache:
        return poster_cache[ck]
    # Clean query for search
    q = re.sub(r"[\[\(\]\)]", " ", query)
    q = re.sub(r"\s{2,}", " ", q).strip()
    if not q:
        return ""
    try:
        u = f"https://v3-cinemeta.strem.io/catalog/{kind}/top/search=" + urllib.parse.quote(q) + ".json"
        req = urllib.request.Request(u, headers={"User-Agent": UA})
        data = json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8", "ignore"))
        metas = data.get("metas", [])
        if not metas and ":" in q:
            q2 = q.split(":")[0].strip()
            u2 = f"https://v3-cinemeta.strem.io/catalog/{kind}/top/search=" + urllib.parse.quote(q2) + ".json"
            data = json.loads(urllib.request.urlopen(urllib.request.Request(u2, headers={"User-Agent": UA}), timeout=8).read().decode("utf-8", "ignore"))
            metas = data.get("metas", [])
        best = None
        if metas:
            if year:
                for m in metas[:6]:
                    ri = str(m.get("releaseInfo", ""))
                    if str(year) in ri and m.get("poster"):
                        best = m
                        break
            if not best:
                for m in metas[:5]:
                    if m.get("poster"):
                        best = m
                        break
        poster = (best.get("poster") or "") if best else ""
        if "/poster/small/" in poster:
            poster = poster.replace("/poster/small/", "/poster/medium/")
        poster_cache[ck] = poster
        return poster
    except Exception:
        return ""

t0 = time.time()
print(f"Fetching HD posters for {len(final_movies)} movies + {len(final_series)} series...", flush=True)
with ThreadPoolExecutor(max_workers=24) as ex:
    futs_m = {ex.submit(fetch_poster, "movie", m["title"], m["year"]): m for m in final_movies}
    futs_s = {ex.submit(fetch_poster, "series", s["search_q"], 0): s for s in final_series}
    done = 0
    for fut in as_completed(futs_m):
        m = futs_m[fut]
        m["img"] = fut.result()
        done += 1
        if done % 250 == 0 or done == len(futs_m):
            print(f"  movie posters: {done}/{len(futs_m)} ({time.time()-t0:.1f}s)", flush=True)
    for fut in as_completed(futs_s):
        s = futs_s[fut]
        s["img"] = fut.result()

with open(poster_cache_path, "w") as fp:
    json.dump(poster_cache, fp, ensure_ascii=False)

with_poster = sum(1 for m in final_movies if m.get("img"))
s_with_poster = sum(1 for s in final_series if s.get("img"))
print(f"Posters found: movies={with_poster}/{len(final_movies)}, series={s_with_poster}/{len(final_series)}", flush=True)

# --- 5) Sort & Write Final Catalogs ---
# Sort movies: ONLY include movies with a valid HD poster first (or fallback icon), newest year first, 4K boosted!
final_movies.sort(key=lambda m: (0 if m.get("img") else 1, 0 if m["is_4k"] else 1, -(m["year"] or 0), m["title"].lower()))

FALLBACK_KIDS_IMG = "https://images.metahub.space/poster/medium/tt0114709/img"

movie_items = []
for m in final_movies:
    v = m["v"]
    # Keep only items with real posters so the UI looks ultra-clean and premium!
    if not m.get("img"):
        continue
    disp = f"{m['title']} ({m['year']})" if m["year"] else m["title"]
    badge = "4K · مدبلج" if m["is_4k"] else ("جديد" if m["year"] >= 2024 else "HD · مدبلج")
    u = BASE_URL + urllib.parse.quote(v["path"], safe="/:")
    movie_items.append({
        "name": disp,
        "img": m["img"],
        "url": u,
        "badge": badge,
    })

series_items = []
# Sort series: Hunter X Hunter, Tom & Jerry, Pink Panther, Shaun the Sheep, Mr Bean, Looney Tunes, etc. (most episodes first)
final_series.sort(key=lambda s: -len(s["episodes"]))
for s in final_series:
    ep_file = os.path.join(SERIES_DIR, f"{s['id']}.json")
    with open(ep_file, "w") as fp:
        json.dump({"id": s["id"], "name": s["name"], "episodes": s["episodes"]}, fp, ensure_ascii=False)
    series_items.append({
        "name": s["name"],
        "img": s.get("img") or FALLBACK_KIDS_IMG,
        "url": f"json:https://abormze.github.io/MTK-MEDIA/kidsvip/s/{s['id']}.json",
        "badge": f"{len(s['episodes'])} EP · {s['tag']}",
    })

with open(os.path.join(OUT_DIR, "movies.json"), "w") as fp:
    json.dump({"updated": int(time.time()), "count": len(movie_items), "items": movie_items}, fp, ensure_ascii=False)

with open(os.path.join(OUT_DIR, "series.json"), "w") as fp:
    json.dump({"updated": int(time.time()), "count": len(series_items), "items": series_items}, fp, ensure_ascii=False)

print(f"WROTE movies.json ({len(movie_items)} items) and series.json ({len(series_items)} items)!")
