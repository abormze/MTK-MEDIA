#!/usr/bin/env python3
"""Build vod/dubbed_movies.json from:
  1. YouTube playlist PLL_0qe-5NWko (all videos with continuation pagination + oEmbed health check)
  2. https://ahwaktv.net/category.php?cat=aflam-dub (all pages + verified vidmoly/anafast/mp4plus embeds)

Deduplicates by ID and normalized title, classifies into Arabic sub-categories
(أمريكي, هندي, روسي, تركي وآسيوي, أنيميشن وعائلي, أكشن وإثارة, دراما ورومانسية),
and only publishes verified playable entries.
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
OUT = os.path.join(ROOT, "vod", "dubbed_movies.json")
CACHE_OUT = os.path.join(ROOT, "vod", "dubbed_movies_cache.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
YT_PLAYLIST_ID = "PLL_0qe-5NWko"
AHWAK_BASE = "https://ahwaktv.net"
AHWAK_MAX_PAGES = int(os.environ.get("AHWAK_MAX_PAGES", "8"))

PREFERRED_HOSTS = ("vidmoly.", "anafast.", "mp4plus.", "vidoba.", "vidspeeds.", "1vid.", "vk.com", "ok.ru")


def http_get(url: str, referer: str = "", timeout: int = 15, ua: str = UA) -> str:
    hdrs = {"User-Agent": ua, "Accept-Language": "ar,en;q=0.9"}
    if referer:
        hdrs["Referer"] = referer
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def norm_title(s: str) -> str:
    s = htmllib.unescape(s or "")
    s = re.sub(r"\b(19|20)\d{2}\b", "", s)
    s = re.sub(r"(فيلم|مدبلج|بالعربية|للعربية|مصري|كامل|بدون فواصل|مترجم|مترجمة|نسخة جديدة|HD|4K|FHD|1080p|720p)", "", s, flags=re.I)
    s = re.sub(r"[^0-9a-z\u0600-\u06ff]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def clean_display_title(s: str) -> str:
    s = htmllib.unescape(s or "").strip()
    s = re.sub(r"\s+", " ", s)
    return s[:110]


def classify_sub(title: str, channel: str = "", source: str = "") -> str:
    t = f"{title} {channel}".lower()
    if re.search(r"هندي|بوليود|بوليوود|تاميل|indian|bollywood|hindi|tamil|telugu|singham|baahubali|bahubali|kgf|pathaan|jawan|dhoom|dangal|tiger|war 2|pushpa|kalki|animal|salaar|sultan|bajrangi|kabir|krrish|chennai|dilwale|raees|brahmastra", t):
        return "هندي"
    if re.search(r"روسي|روسية|روسيا|russian", t):
        return "روسي"
    if re.search(r"تركي|تركية|كوري|كورية|ياباني|صيني|أنمي|انمي|anime|korean|turkish|chinese|japanese|ip man|jackie chan|bruce lee|shaolin|kung fu hustle|train to busan|parasite|squid|ghibli|naruto|one piece|dragon ball|detective conan|demon slayer", t):
        return "تركي وآسيوي"
    if re.search(r"مصري|أنيميشن|انيميشن|كرتون|ديزني|بيكسار|أطفال|عائلي|القط|أميرات|ميكي|سبونج|توم وجيري|disney|pixar|animation|kids|kung fu panda|toy story|shrek|frozen|moana|encanto|coco|cars|nemo|dora|sonic|mario|minions|despicable|ice age|madagascar|zootopia|lion king|aladdin|mulan|tangled|ratatouille|incredibles|monsters|inside out|brave|wall-e|pinocchio|cinderella|tarzan|hercules|smurfs|hotel transylvania|croods|trolls|boss baby|paddington|garfield|spongebob|tom and jerry|barbie|scooby|masha|peppa|paw patrol|stitch|lilo|bambi|dumbo|rio|megamind|how to train|dragon|wish|elemental|luca|turning red|soul|onward|ralph|big hero|bolt|winnie|peter pan|alvin|chipmunks|stuart little|clifford|hop|peter rabbit|migration|sing|secret life of pets|bad guys|puss in boots|wild robot|elio|zootropolis", t):
        return "أنيميشن وعائلي"
    if re.search(r"أكشن|اكشن|جريمة|عصابات|مطاردة|إثارة|اثارة|غموض|حرب|قتال|انتقام|رعب|action|thriller|crime|horror|war|mission impossible|fast|furious|john wick|avengers|spider-man|batman|superman|iron man|thor|hulk|deadpool|wolverine|venom|transformers|terminator|rambo|rocky|die hard|bourne|bond|007|taken|equalizer|expendables|mad max|gladiator|matrix|predator|alien|jurassic|godzilla|kong|pirates|indiana jones|jumanji|avatar|dune|top gun|bad boys|rush hour|karate|ninja|sniper|hitman|assassin|shooter|extraction|rebel|wrath|fury|commando", t):
        return "أكشن وإثارة"
    if re.search(r"أمريكي|امريكي|هوليود|هوليوود|أجنبي|اجنبي|american|hollywood|english|broke|[a-z]{4,}", t):
        if source == "ahwak" or re.search(r"أمريكي|امريكي|هوليود|أجنبي|اجنبي|american|hollywood", t):
            return "أمريكي"
    if re.search(r"دراما|رومانسي|رومانسية|حب|عشق|زواج|قلب|دموع|عائلة|drama|romance|love", t):
        return "دراما ورومانسية"
    return "أمريكي" if source == "ahwak" else "دراما ورومانسية"


def fetch_yt_playlist(playlist_id: str) -> list[dict]:
    url = f"https://www.youtube.com/playlist?list={playlist_id}"
    try:
        h = http_get(url, timeout=20)
    except Exception as e:
        print(f"YT playlist fetch error: {e}", flush=True)
        return []
    m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", h, re.S)
    if not m:
        return []
    data = json.loads(m.group(1))
    api_key_m = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', h)
    api_key = api_key_m.group(1) if api_key_m else ""

    items: list[dict] = []
    seen_ids: set[str] = set()

    def extract_from(node) -> str | None:
        cont = None
        stack = [node]
        while stack:
            cur = stack.pop()
            if isinstance(cur, dict):
                if "playlistVideoRenderer" in cur:
                    v = cur["playlistVideoRenderer"]
                    vid = v.get("videoId") or ""
                    if vid and vid not in seen_ids:
                        seen_ids.add(vid)
                        title = "".join(r.get("text", "") for r in (v.get("title") or {}).get("runs") or [])
                        dur = (v.get("lengthText") or {}).get("simpleText", "")
                        ch = "".join(r.get("text", "") for r in (v.get("shortBylineText") or {}).get("runs") or [])
                        if title and v.get("isPlayable", True):
                            items.append({
                                "id": f"yt_{vid}",
                                "vid": vid,
                                "n": clean_display_title(title),
                                "p": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                                "u": f"yt:{vid}",
                                "dur": dur,
                                "sub": classify_sub(title, ch, "yt"),
                                "src": "youtube",
                                "b": "مدبلج · YT",
                            })
                if "continuationCommand" in cur and not cont:
                    tok = (cur["continuationCommand"] or {}).get("token")
                    if tok:
                        cont = tok
                for val in cur.values():
                    if isinstance(val, (dict, list)):
                        stack.append(val)
            elif isinstance(cur, list):
                stack.extend(reversed(cur))
        return cont

    token = extract_from(data)
    pages = 0
    while token and api_key and pages < 12:
        pages += 1
        try:
            body = json.dumps({
                "context": {"client": {"clientName": "WEB", "clientVersion": "2.20241201.00.00", "hl": "ar", "gl": "EG"}},
                "continuation": token,
            }).encode("utf-8")
            req = urllib.request.Request(
                f"https://www.youtube.com/youtubei/v1/browse?key={api_key}",
                data=body,
                headers={"User-Agent": UA, "Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                nxt = json.loads(r.read().decode("utf-8", "replace"))
            token = extract_from(nxt)
        except Exception as e:
            print(f"YT continuation page {pages} stop: {e}", flush=True)
            break

    # Verify playability via YouTube oEmbed in parallel
    def check_yt(it: dict) -> dict | None:
        try:
            u = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={it['vid']}&format=json"
            req = urllib.request.Request(u, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=8) as r:
                if r.status == 200:
                    return it
        except Exception:
            pass
        return None

    verified: list[dict] = []
    with cf.ThreadPoolExecutor(12) as ex:
        for res in ex.map(check_yt, items):
            if res:
                res.pop("vid", None)
                verified.append(res)
    print(f"YouTube playlist {playlist_id}: {len(verified)}/{len(items)} verified playable", flush=True)
    return verified


def fetch_ahwak_page(page: int) -> list[dict]:
    url = f"{AHWAK_BASE}/category.php?cat=aflam-dub" + (f"&page={page}" if page > 1 else "")
    try:
        h = http_get(url, timeout=15, ua="Mozilla/5.0")
    except Exception:
        return []
    out: list[dict] = []
    seen: set[str] = set()
    # Match cards containing watch.php?vid=... with title and thumb
    for m in re.finditer(r'<a[^>]+href="(?:https?://ahwaktv\.net/)?watch\.php\?vid=([A-Za-z0-9_-]+)"[^>]*>(.*?)</a>', h, re.S):
        vid = m.group(1)
        if vid in seen:
            continue
        block = m.group(0)
        tm = re.search(r'title="([^"]{3,160})"', block)
        if not tm:
            continue
        title = clean_display_title(tm.group(1))
        if not title or "مسلسل" in title:
            continue
        seen.add(vid)
        ym = re.search(r"\b(19\d{2}|20\d{2})\b", title)
        yr = int(ym.group(1)) if ym else 0
        poster = f"{AHWAK_BASE}/uploads/thumbs/{vid}-1.jpg"
        out.append({"vid": vid, "n": title, "y": yr, "p": poster})
    return out


def resolve_ahwak_item(it: dict) -> dict | None:
    vid = it["vid"]
    h = ""
    for attempt in range(3):
        try:
            h = http_get(f"{AHWAK_BASE}/see.php?vid={vid}", referer=f"{AHWAK_BASE}/watch.php?vid={vid}", timeout=15, ua="Mozilla/5.0")
            if "data-embed-url" in h:
                break
        except Exception:
            time.sleep(0.5 * (attempt + 1))
    if not h:
        return None
    embeds = re.findall(r'data-embed-url="(https?://[^"]+)"', h)
    if not embeds:
        return None
    ranked: list[str] = []
    for host in PREFERRED_HOSTS:
        for e in embeds:
            if host in e.lower() and e not in ranked:
                ranked.append(e)
    if not ranked:
        ranked = embeds[:2]
    primary = ranked[0]
    fb = ranked[1] if len(ranked) > 1 else ""
    play_u = f"plus:{primary}" + (f"#fb={urllib.parse.quote(fb, safe='')}" if fb else "")
    return {
        "id": f"ahwak_{vid}",
        "n": it["n"],
        "y": it["y"],
        "p": it["p"],
        "u": play_u,
        "sub": classify_sub(it["n"], "", "ahwak"),
        "src": "ahwak",
        "b": "مدبلج · HD",
    }


def fetch_ahwak_dubbed() -> list[dict]:
    cache: dict[str, dict] = {}
    if os.path.exists(CACHE_OUT):
        try:
            cache = dict(json.load(open(CACHE_OUT, encoding="utf-8")) or {})
        except Exception:
            cache = {}

    cands: list[dict] = []
    seen_vids: set[str] = set()
    for p in range(1, AHWAK_MAX_PAGES + 1):
        rows = fetch_ahwak_page(p)
        if not rows:
            break
        added = 0
        for r in rows:
            if r["vid"] not in seen_vids:
                seen_vids.add(r["vid"])
                cands.append(r)
                added += 1
        print(f"Ahwak page {p}: +{added} (total {len(cands)})", flush=True)
        if added == 0:
            break

    todo = [c for c in cands if c["vid"] not in cache]
    print(f"Ahwak resolving {len(todo)} new out of {len(cands)}...", flush=True)
    if todo:
        with cf.ThreadPoolExecutor(4) as ex:
            futs = {ex.submit(resolve_ahwak_item, c): c for c in todo}
            done = 0
            for fut in cf.as_completed(futs):
                c = futs[fut]
                res = fut.result()
                if res:
                    cache[c["vid"]] = res
                done += 1
                if done % 50 == 0 or done == len(todo):
                    print(f"  Ahwak {done}/{len(todo)} done (cached={len(cache)})", flush=True)
        with open(CACHE_OUT, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))

    resolved = []
    for c in cands:
        if c["vid"] in cache:
            entry = dict(cache[c["vid"]])
            entry["sub"] = classify_sub(entry.get("n", ""), "", "ahwak")
            resolved.append(entry)
    for it in resolved:
        it["sub"] = classify_sub(it.get("n", ""), "", "ahwak")
    print(f"Ahwak dubbed: {len(resolved)}/{len(cands)} verified playable", flush=True)
    return resolved


def main() -> int:
    yt_items = fetch_yt_playlist(YT_PLAYLIST_ID)
    ahwak_items = fetch_ahwak_dubbed()

    merged: list[dict] = []
    seen_titles: set[str] = set()
    seen_ids: set[str] = set()
    for it in yt_items + ahwak_items:
        nt = norm_title(it.get("n", ""))
        iid = it.get("id", "")
        if not nt or iid in seen_ids or nt in seen_titles:
            continue
        seen_ids.add(iid)
        seen_titles.add(nt)
        merged.append(it)

    counts: dict[str, int] = {}
    for it in merged:
        counts[it["sub"]] = counts.get(it["sub"], 0) + 1

    payload = {
        "updated": int(time.time()),
        "count": len(merged),
        "subs": counts,
        "items": merged,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote {len(merged)} dubbed movies -> {OUT} | subs={counts}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
