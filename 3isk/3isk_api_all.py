#!/usr/bin/env python3
"""
MTK MEDIA - Script #1: Full 3iskk.xyz API Downloader (Resumable SQLite DB + NVIDIA NVENC 720p)

Examples:
  # Download all verified series from cat.json (resumes automatically where it stopped):
  python3 3isk_api_all.py --out /mnt/vod/3isk --workers 2

  # Crawl live site pages 1..50 and download everything new (skips anything already in DB):
  python3 3isk_api_all.py --mode live --start-page 1 --max-pages 50 --out /mnt/vod/3isk --workers 2

  # Dry-run test (checks API + resume DB without downloading):
  python3 3isk_api_all.py --dry-run --limit 3
"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mtk_3isk_core as core


def process_episode(db: core.DownloadDB, out_dir: str, series_url: str, series_name: str, ep: dict, mode: str, gpu_id: int, dry_run: bool) -> str:
    ep_url = ep["url"]
    season = ep.get("season", 1)
    ep_num = ep.get("ep_num", 0)
    target = core.build_output_path(out_dir, series_name, season, ep_num)

    if db.is_done(ep_url, target):
        return f"[SKIP-DB] {target.name}"

    try:
        m3u8, ref, _ = core.extract_episode_hls(ep_url)
        if not m3u8:
            db.mark(ep_url, series_url, series_name, season, ep_num, str(target), 0, "skipped_no_stream", "no direct ukrcdn hls")
            return f"[NO-HLS]  {series_name} - الحلقة {ep_num:02d}"

        if dry_run:
            return f"[DRY-OK]  {target.name} <- {m3u8[:65]}..."

        ok = core.transcode_720p(m3u8, ref, target, mode=mode, gpu_id=gpu_id)
        if ok:
            sz = target.stat().st_size
            db.mark(ep_url, series_url, series_name, season, ep_num, str(target), sz, "done", "")
            return f"[DONE]    {target.name} ({sz / (1024*1024):.1f} MB)"
        db.mark(ep_url, series_url, series_name, season, ep_num, str(target), 0, "failed", "ffmpeg failed")
        return f"[FAIL]    {target.name}"
    except Exception as e:
        db.mark(ep_url, series_url, series_name, season, ep_num, str(target), 0, "failed", str(e))
        return f"[ERR]     {series_name} - الحلقة {ep_num:02d}: {e}"


def main():
    ap = argparse.ArgumentParser(description="MTK 3isk Full-Site API Downloader (SQLite Resume + NVENC 720p)")
    ap.add_argument("--mode", choices=["cat", "live"], default="cat", help="cat = verified cat.json | live = crawl 3iskk.xyz/w-srs/")
    ap.add_argument("--cat", default=str(Path(__file__).resolve().parent / "cat.json"), help="Path to cat.json")
    ap.add_argument("--out", default="./downloads_3isk", help="Output root directory")
    ap.add_argument("--db", default="./3isk_downloads.db", help="Shared SQLite DB path (resume state)")
    ap.add_argument("--workers", type=int, default=2, help="Parallel NVENC encode workers (default: 2)")
    ap.add_argument("--encoder", choices=["auto", "cuda", "cpu"], default="auto", help="Encoder mode (default: auto NVENC)")
    ap.add_argument("--gpu", type=int, default=0, help="NVIDIA GPU index (default: 0)")
    ap.add_argument("--start-page", type=int, default=0, help="Live mode start page (0 = resume last saved page)")
    ap.add_argument("--max-pages", type=int, default=50, help="Live mode max pages to scan")
    ap.add_argument("--limit", type=int, default=0, help="Stop after N episodes (0 = unlimited)")
    ap.add_argument("--dry-run", action="store_true", help="Resolve HLS links only, do not run ffmpeg")
    args = ap.parse_args()

    db = core.DownloadDB(args.db)
    enc = args.encoder if args.encoder != "auto" else core.detect_nvenc()
    st = db.stats()
    print(f"=== MTK 3isk Full API Downloader | encoder={enc} (GPU {args.gpu}) | workers={args.workers} ===")
    print(f"=== DB: {args.db} | done={st['done']} | failed={st['failed']} | saved={st['bytes']/(1024**3):.2f} GB ===")

    series_queue = []
    if args.mode == "cat":
        data = json.load(open(args.cat, encoding="utf-8"))
        series_queue = data.get("items", data) if isinstance(data, dict) else data
        print(f"Loaded {len(series_queue)} series from {args.cat}")
    else:
        start_pg = args.start_page or int(db.get_state("live_last_page", "1"))
        print(f"Resuming live crawl from page {start_pg} up to {args.max_pages}...")
        for pg in range(start_pg, args.max_pages + 1):
            try:
                found = core.fetch_series_list_page(pg)
                if not found:
                    break
                series_queue.extend(found)
                db.set_state("live_last_page", str(pg))
                print(f"  Page {pg}: +{len(found)} series")
            except Exception as e:
                print(f"  Page {pg} error: {e}")
                break

    processed = 0
    for idx, sh in enumerate(series_queue, 1):
        s_url = sh["url"]
        try:
            s_title, eps = core.fetch_series_episodes(s_url)
        except Exception as e:
            print(f"[{idx}/{len(series_queue)}] Skip {sh.get('name', s_url)}: {e}")
            continue

        pending = [
            ep for ep in eps
            if not db.is_done(ep["url"], core.build_output_path(args.out, s_title, ep["season"], ep["ep_num"]))
        ]
        print(f"\n[{idx}/{len(series_queue)}] {s_title} | total={len(eps)} | pending={len(pending)}")
        if not pending:
            continue

        if args.limit > 0:
            rem = args.limit - processed
            if rem <= 0:
                break
            pending = pending[:rem]

        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            futs = [
                ex.submit(process_episode, db, args.out, s_url, s_title, ep, enc, args.gpu, args.dry_run)
                for ep in pending
            ]
            for fut in as_completed(futs):
                print(" ", fut.result(), flush=True)
                processed += 1

        if args.limit > 0 and processed >= args.limit:
            break

    st = db.stats()
    print(f"\n=== FINISHED | done={st['done']} | failed={st['failed']} | total={st['bytes']/(1024**3):.2f} GB ===")


if __name__ == "__main__":
    main()
