import json, re, urllib.request, urllib.parse, time, os, hashlib, math
from concurrent.futures import ThreadPoolExecutor, as_completed
from PIL import Image, ImageDraw, ImageFont

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"
BASE_URL = "https://ind.bidooo.workers.dev/"
OUT_DIR = "/home/ubuntu/repos/MTK-MEDIA/kidsvip"
POSTERS_DIR = os.path.join(OUT_DIR, "posters")
os.makedirs(POSTERS_DIR, exist_ok=True)

tree = json.load(open("/tmp/kidsvip_tree.json"))
poster_cache_path = "/tmp/kidsvip_posters.json"
poster_cache = json.load(open(poster_cache_path)) if os.path.isfile(poster_cache_path) else {}

NOISE_RE = re.compile(
    r"""(?ix)
    \b(?:
        2160p|1080p|720p|480p|360p|4k|uhd|hdr10?\+?|sdr|dovi|dv|
        bluray|blu-ray|bdrip|brrip|web-dl|webdl|webrip|dvdrip|hdrip|hdtv|remux|web|bd|it|
        x264|x265|h\.?264|h\.?265|hevc|avc|av1|vp9|10bit|8bit|xvid|divx|
        aac\d*(?:\.\d)?|ac3|eac3|ddp?\d?(?:\.\d)?|dts(?:-hd)?|atmos|truehd|flac|mp3|
        dual[\s._-]*audio|multi[\s._-]*audios?|multi[\s._-]*subs?|2?arabic[\s._-]*audios?|engsub|arsub|
        arabic|dubbed|subbed|dub|sub|ar|en|eng|
        osn|dsnp|nf|amzn|atvp|hmax|shahid|mbc3|spacetoon|ast|myegy|akoam|egybest|cima|
        extended|uncut|unrated|remastered|proper|repack|internal|directors?[\s._-]*cut|
        complete[\s._-]*series|hd|hq
    )\b
    """
)
JUNK_MOVIE_RE = re.compile(r"(?i)\b(?:trailer|teaser|sample|deleted|behind\s*the\s*scenes|featurette|bonus|promo|extras?|intro|outro)\b")
YEAR_RE = re.compile(r"(?:^|[\s(\[._-])((?:19|20)\d{2})(?:$|[\s)\]._-])")

def clean_title(raw_name, folder_hint=""):
    s = re.sub(r"\.(?:mkv|mp4|avi|mov|m4v|webm|flv|ts)$", "", raw_name, flags=re.I)
    ym = YEAR_RE.search(s) or YEAR_RE.search(folder_hint)
    year = int(ym.group(1)) if ym else 0
    if year < 1920 or year > 2027:
        year = 0
    s = re.sub(r"[\[\(][^\]\)]*(?:1080p|720p|480p|2160p|4k|x264|x265|hevc|h264|h265|bluray|web-?dl|dvdrip|brrip|arabic|dubbed|subbed|dual|multi|aac|ac3|ddp|10bit|8bit|osn|shahid|nf|dsnp|amzn|ast|hd|bd|[0-9a-f]{8})[^\]\)]*[\]\)]", " ", s, flags=re.I)
    if year:
        s = re.sub(rf"[\[\(]?\b{year}\b[\]\)]?", " ", s)
    s = re.sub(r"[._]+", " ", s)
    s = NOISE_RE.sub(" ", s)
    s = re.sub(r"\+?\s*[57]\s*1\b", " ", s)
    s = re.sub(r"[\[\(]\s*[\]\)]", " ", s)
    s = re.sub(r"\s*[-–—:|+]+\s*$", "", s)
    s = re.sub(r"^\s*[-–—:|+]+\s*", "", s)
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
    else: sc += 2
    if v["cat"] == "movie_4k" or "2160p" in name or "4k" in name: sc += 50
    elif "1080p" in name: sc += 30
    elif "720p" in name: sc += 15
    if "arabic" in name or "dub" in name or "مدبلج" in name: sc += 20
    elif "dual" in name or "multi" in name: sc += 12
    if "subbed" in name and "dub" not in name: sc -= 5
    mb = v["size"] / 1048576.0
    if 100 <= mb <= 6000: sc += 10
    elif mb > 6000: sc += 6
    elif mb < 30: sc -= 30
    return sc

# Deduplicate all movies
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

dated_nks = {nk for (nk, y) in by_key_year if y > 0}
final_movies = []
seen_nk_final = set()
for (nk, y), cand in sorted(by_key_year.items(), key=lambda kv: (-kv[1]["score"], kv[0][0])):
    if y == 0 and nk in dated_nks:
        continue
    if (nk, y) in seen_nk_final:
        continue
    if y > 0 and ((nk, y - 1) in seen_nk_final or (nk, y + 1) in seen_nk_final):
        continue
    seen_nk_final.add((nk, y))
    final_movies.append(cand)

print(f"Total deduplicated movies: {len(final_movies)}", flush=True)

def cinemeta_search(q, year=0):
    q = re.sub(r"[\[\(\]\)\u0600-\u06ff]+", " ", q)
    q = re.sub(r"\s{2,}", " ", q).strip(" -–—:.")
    if len(q) < 2:
        return ""
    try:
        u = "https://v3-cinemeta.strem.io/catalog/movie/top/search=" + urllib.parse.quote(q) + ".json"
        data = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=7).read().decode("utf-8", "ignore"))
        metas = data.get("metas", [])
        if not metas:
            return ""
        best = None
        if year:
            for m in metas[:6]:
                if str(year) in str(m.get("releaseInfo", "")) and m.get("poster"):
                    best = m
                    break
        if not best:
            for m in metas[:4]:
                if m.get("poster"):
                    best = m
                    break
        p = (best.get("poster") or "") if best else ""
        return p.replace("/poster/small/", "/poster/medium/") if p else ""
    except Exception:
        return ""

def lookup_poster_smart(m):
    title, year, top = m["title"], m["year"], m["v"]["top"]
    # Check existing cache first
    for ck in [f"movie:{title.lower()}:{year}", f"smart:{title.lower()}:{year}"]:
        if poster_cache.get(ck):
            return poster_cache[ck]
    # Try multiple clean queries
    candidates = [title]
    # Strip trailing episode/part numbers or dash segments
    t2 = re.sub(r"\s*[-–—:]\s*.*$", "", title).strip()
    if t2 and t2 != title and len(t2) >= 3:
        candidates.append(t2)
    t3, _ = clean_title(top, "")
    if t3 and t3 not in candidates and len(t3) >= 3:
        candidates.append(t3)
    # First 4 words
    words = title.split()
    if len(words) > 4:
        candidates.append(" ".join(words[:4]))
    for q in candidates:
        p = cinemeta_search(q, year)
        if p:
            poster_cache[f"smart:{title.lower()}:{year}"] = p
            return p
    return ""

t0 = time.time()
with ThreadPoolExecutor(max_workers=24) as ex:
    futs = {ex.submit(lookup_poster_smart, m): m for m in final_movies}
    for fut in as_completed(futs):
        futs[fut]["img"] = fut.result()

with open(poster_cache_path, "w") as fp:
    json.dump(poster_cache, fp, ensure_ascii=False)

real_cnt = sum(1 for m in final_movies if m.get("img"))
print(f"Real HD posters found: {real_cnt}/{len(final_movies)} in {time.time()-t0:.1f}s", flush=True)

# --- Generate Cinema-grade custom posters for any remaining movies ---
PALETTES = [
    ((16, 42, 86), (48, 128, 224), (255, 209, 102)),   # Royal Pixar Blue + Gold
    ((74, 20, 92), (178, 58, 168), (255, 214, 112)),   # Magic Disney Purple + Gold
    ((14, 68, 58), (26, 175, 130), (255, 228, 122)),   # Emerald Adventure
    ((112, 24, 38), (218, 62, 82), (255, 220, 128)),   # Crimson Hero
    ((22, 34, 66), (78, 84, 200), (143, 148, 251)),    # Cosmic Night
    ((120, 52, 12), (235, 132, 36), (255, 240, 180)),  # Warm Sunset
    ((12, 58, 78), (0, 168, 204), (168, 255, 226)),    # Ocean Quest
    ((66, 26, 62), (206, 68, 118), (255, 214, 165)),   # Fairy Berry
]

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

def wrap_lines(draw, text, font, max_w):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:5]

def make_custom_poster(title, year, badge, out_path):
    W, H = 300, 450
    h_int = int(hashlib.md5(title.encode("utf-8")).hexdigest()[:8], 16)
    c1, c2, accent = PALETTES[h_int % len(PALETTES)]
    img = Image.new("RGB", (W, H), c1)
    px = img.load()
    # Smooth diagonal gradient + soft center spotlight
    for y in range(H):
        t = y / (H - 1)
        for x in range(W):
            u = x / (W - 1)
            mix = 0.65 * t + 0.35 * u
            dx, dy = (x - W * 0.5) / 170.0, (y - H * 0.34) / 170.0
            glow = max(0.0, 1.0 - (dx * dx + dy * dy)) * 0.28
            r = min(255, int(c1[0] * (1 - mix) + c2[0] * mix + 255 * glow))
            g = min(255, int(c1[1] * (1 - mix) + c2[1] * mix + 255 * glow))
            b = min(255, int(c1[2] * (1 - mix) + c2[2] * mix + 255 * glow))
            px[x, y] = (r, g, b)

    draw = ImageDraw.Draw(img, "RGBA")
    # Decorative cinema rings & stars in upper illustration zone
    cx, cy = W // 2, 152
    draw.ellipse((cx - 86, cy - 86, cx + 86, cy + 86), fill=(255, 255, 255, 22), outline=(accent[0], accent[1], accent[2], 130), width=3)
    draw.ellipse((cx - 60, cy - 60, cx + 60, cy + 60), fill=(255, 255, 255, 30))
    # Stylized play/star emblem inside circle
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        rad = 36 if i % 2 == 0 else 16
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    draw.polygon(pts, fill=(accent[0], accent[1], accent[2], 235))

    # Subtle sparkles
    for sx, sy, sr in [(46, 86, 4), (254, 96, 5), (68, 212, 3), (236, 206, 4), (220, 70, 3)]:
        draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 255, 255, 160))

    # Dark bottom vignette for crisp title readability
    for y in range(230, H):
        alpha = int(215 * ((y - 230) / (H - 230)) ** 1.15)
        draw.line([(0, y), (W, y)], fill=(8, 12, 22, alpha))

    # Top KIDS VIP pill
    f_pill = ImageFont.truetype(FONT_BOLD, 14)
    draw.rounded_rectangle((18, 18, 124, 44), radius=12, fill=(10, 14, 24, 190), outline=(accent[0], accent[1], accent[2], 210), width=2)
    draw.text((31, 23), "KIDS VIP", font=f_pill, fill=(accent[0], accent[1], accent[2], 255))

    # Quality pill top-right
    q_txt = "4K" if "4K" in badge else "HD"
    draw.rounded_rectangle((W - 64, 18, W - 18, 44), radius=12, fill=(accent[0], accent[1], accent[2], 235))
    draw.text((W - 53, 23), q_txt, font=f_pill, fill=(14, 18, 28, 255))

    # Title typography
    f_size = 24 if len(title) <= 22 else (21 if len(title) <= 36 else 18)
    f_title = ImageFont.truetype(FONT_BOLD, f_size)
    lines = wrap_lines(draw, title, f_title, W - 36)
    line_h = f_size + 7
    start_y = 266 + max(0, (3 - len(lines)) * 12)
    for i, ln in enumerate(lines):
        bbox = draw.textbbox((0, 0), ln, font=f_title)
        lw = bbox[2] - bbox[0]
        tx = (W - lw) // 2
        ty = start_y + i * line_h
        draw.text((tx + 2, ty + 2), ln, font=f_title, fill=(0, 0, 0, 210))
        draw.text((tx, ty), ln, font=f_title, fill=(255, 255, 255, 255))

    # Year + bottom accent bar
    if year:
        f_yr = ImageFont.truetype(FONT_REG, 15)
        yt = str(year)
        yb = draw.textbbox((0, 0), yt, font=f_yr)
        draw.text(((W - (yb[2] - yb[0])) // 2, H - 36), yt, font=f_yr, fill=(accent[0], accent[1], accent[2], 240))
    draw.rectangle((0, H - 5, W, H), fill=(accent[0], accent[1], accent[2], 255))

    img.save(out_path, "JPEG", quality=84, optimize=True)

gen_cnt = 0
for m in final_movies:
    if not m.get("img"):
        hid = hashlib.md5((m["title"] + str(m["year"])).encode("utf-8")).hexdigest()[:12]
        out_p = os.path.join(POSTERS_DIR, f"{hid}.jpg")
        badge = "4K · مدبلج" if m["is_4k"] else ("جديد" if m["year"] >= 2024 else "HD · مدبلج")
        if not os.path.isfile(out_p):
            make_custom_poster(m["title"], m["year"], badge, out_p)
        m["img"] = f"https://abormze.github.io/MTK-MEDIA/kidsvip/posters/{hid}.jpg"
        m["custom_poster"] = True
        gen_cnt += 1

# Sort: real posters + 4K + newest year first, then custom posters newest year first
final_movies.sort(key=lambda m: (0 if not m.get("custom_poster") else 1, 0 if m["is_4k"] else 1, -(m["year"] or 0), m["title"].lower()))

movie_items = []
seen_disp = set()
for m in final_movies:
    disp = f"{m['title']} ({m['year']})" if m["year"] else m["title"]
    nk = re.sub(r"[^a-z0-9\u0600-\u06ff]+", "", disp.lower())
    if nk in seen_disp:
        continue
    seen_disp.add(nk)
    badge = "4K · مدبلج" if m["is_4k"] else ("جديد" if m["year"] >= 2024 else "HD · مدبلج")
    u = BASE_URL + urllib.parse.quote(m["v"]["path"], safe="/:")
    movie_items.append({
        "name": disp,
        "img": m["img"],
        "url": u,
        "badge": badge,
    })

with open(os.path.join(OUT_DIR, "movies.json"), "w") as fp:
    json.dump({"updated": int(time.time()), "count": len(movie_items), "items": movie_items}, fp, ensure_ascii=False)

# Also verify series.json and 3isk/cat.json have 0 empty posters!
for check_p in [os.path.join(OUT_DIR, "series.json"), "/home/ubuntu/repos/MTK-MEDIA/3isk/cat.json"]:
    cd = json.load(open(check_p))
    empty = sum(1 for it in cd.get("items", []) if not it.get("img"))
    print(f"Check {check_p}: total={len(cd.get('items', []))} empty_img={empty}")

print(f"ALL DONE! movies.json={len(movie_items)} (real_hd={real_cnt}, generated={gen_cnt}, empty=0)")
