#!/usr/bin/env python3
"""Sync full Aradeb (.ARDB) Arabic & Turkish catalog into vod/ardb_catalog.json."""
from __future__ import annotations

import concurrent.futures
import json
import pathlib
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "vod" / "ardb_catalog.json"
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"}

CATS = [
    ("series", "ramadan_series", "ramadan", 30),
    ("series", "latest_arabic_series", "latest_ar_s", 50),
    ("movie", "latest_arabic_movies", "latest_ar_m", 50),
    ("series", "egyptian_series", "egyptian_s", 80),
    ("movie", "egyptian_movies", "egyptian_m", 180),
    ("series", "syrian_series", "syrian_s", 40),
    ("movie", "syrian_movies", "syrian_m", 20),
    ("series", "gulf_series", "gulf_s", 60),
    ("movie", "gulf_movies", "gulf_m", 30),
    ("series", "lebanese_series", "lebanese_s", 30),
    ("movie", "lebanese_movies", "lebanese_m", 25),
    ("movie", "arabic_theatre", "theatre", 35),
    ("series", "turkish_series", "turkish_s", 45),
    ("movie", "turkish_movies", "turkish_m", 25),
]


def _fetch_cat(spec: tuple[str, str, str, int]) -> list[tuple[str, str, dict]]:
    kind, cid, tag, max_pages = spec
    rows: list[tuple[str, str, dict]] = []
    seen: set[str] = set()
    skip = 0
    for _ in range(max_pages):
        url = f"https://aradeb.518878.xyz/catalog/{kind}/{cid}" + (f"/skip={skip}.json" if skip else ".json")
        try:
            req = urllib.request.Request(url, headers=HDR)
            with urllib.request.urlopen(req, timeout=15) as r:
                metas = json.loads(r.read().decode("utf-8", errors="replace")).get("metas") or []
        except Exception:
            break
        if not metas:
            break
        added = 0
        for m in metas:
            mid = str(m.get("id") or "").strip()
            name = str(m.get("name") or "").strip()
            if not mid or not name or mid in seen:
                continue
            seen.add(mid)
            added += 1
            rows.append((kind, tag, m))
        if added == 0 or len(metas) < 10:
            break
        skip += len(metas)
    return rows


def main() -> None:
    t0 = time.time()
    merged: dict[str, dict] = {}
    order: list[str] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as ex:
        results = list(ex.map(_fetch_cat, CATS))

    for rows in results:
        for kind, tag, m in rows:
            mid = str(m.get("id") or "").strip()
            key = f"{kind}:{mid}"
            if key in merged:
                if tag not in merged[key]["c"]:
                    merged[key]["c"].append(tag)
                continue
            yr = str(m.get("releaseInfo") or m.get("year") or "").strip()[:4]
            if not yr.isdigit():
                yr = ""
            genres = [str(g).strip() for g in (m.get("genres") or []) if g][:4]
            rat = str(m.get("imdbRating") or "").strip()[:4]
            item = {
                "id": mid,
                "k": "s" if kind == "series" else "m",
                "n": str(m.get("name") or "").strip(),
                "p": str(m.get("poster") or "").strip(),
                "y": yr,
                "r": rat,
                "g": genres,
                "c": [tag],
            }
            merged[key] = item
            order.append(key)

    items = [merged[k] for k in order]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated": int(time.time()),
        "total": len(items),
        "movies": sum(1 for x in items if x["k"] == "m"),
        "series": sum(1 for x in items if x["k"] == "s"),
        "items": items,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {OUT} | total={payload['total']} (movies={payload['movies']}, series={payload['series']}) in {time.time()-t0:.1f}s ({OUT.stat().st_size/1024:.0f} KB)")


if __name__ == "__main__":
    main()
