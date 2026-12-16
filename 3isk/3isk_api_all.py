#!/usr/bin/env python3
"""
MTK MEDIA - Script #1: Full 3iskk.xyz Site Downloader
- 100% English interface & clean English filenames (S01E01)
- Downloads ALL series across the entire 3iskk.xyz site by default (--mode live)
- 16-thread parallel Rocket HLS downloader + live 0%->100% progress bar + GPU NVENC 720p
- Shared SQLite resume DB (resumes exact page & skips already downloaded episodes)
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mtk_3isk_core as core


def process_episode(
    db: core.DownloadDB,
    out_dir: str,
    series_url: str,
    series_name: str,
    ep: dict,
    enc: str,
    gpu_id: int,
    seg_workers: int,
    force_reencode: bool,
    dry_run: bool,
    ep_idx: int,
    ep_total: int,
) -> str:
    ep_url = ep["url"]
    season = ep.get("season", 1)
    ep_num = ep.get("ep_num", 0)
    target = core.build_output_path(out_dir, series_name, season, ep_num)

    if db.is_done(ep_url, target):
        return f"  [{ep_idx}/{ep_total}] [SKIP-DB] {target.name}"
    if db.is_known_no_stream(ep_url):
        return f"  [{ep_idx}/{ep_total}] [SKIP-CF] {target.name} (Cloudflare/no direct HLS)"

    try:
        m3u8, ref, _ = core.extract_episode_hls(ep_url)
        if not m3u8:
            db.mark(ep_url, series_url, series_name, season, ep_num, str(target), 0, "skipped_no_stream", "no direct ukrcdn hls")
            return f"  [{ep_idx}/{ep_total}] [NO-HLS]  {series_name} - S{season:02d}E{ep_num:02d}"

        if dry_run:
            return f"  [{ep_idx}/{ep_total}] [DRY-OK]  {target.name}"

        overlay = f"{series_name} - S{season:02d}E{ep_num:02d}"
        print(f"  [{ep_idx}/{ep_total}] Starting: {target.name}", flush=True)
        ok = core.transcode_720p(
            m3u8,
            ref,
            target,
            mode=enc,
            gpu_id=gpu_id,
            seg_workers=seg_workers,
            overlay_text=overlay,
            show_progress=True,
        )
        if ok:
            sz = target.stat().st_size
            db.mark(ep_url, series_url, series_name, season, ep_num, str(target), sz, "done", "")
            return f"  [{ep_idx}/{ep_total}] [DONE]    {target.name} ({sz / (1024*1024):.1f} MB)"
        db.mark(ep_url, series_url, series_name, season, ep_num, str(target), 0, "failed", "ffmpeg failed")
        return f"  [{ep_idx}/{ep_total}] [FAIL]    {target.name}"
    except Exception as e:
        db.mark(ep_url, series_url, series_name, season, ep_num, str(target), 0, "failed", str(e))
        return f"  [{ep_idx}/{ep_total}] [ERROR]   {series_name} - S{season:02d}E{ep_num:02d}: {e}"


def handle_series(db, args, enc, s_url: str, label: str, processed: int) -> int:
    try:
        s_title, eps = core.fetch_series_episodes(s_url)
    except Exception as e:
        print(f"{label} Skip ({s_url}): {e}", flush=True)
        return processed

    pending = [
        ep for ep in eps
        if not db.is_done(ep["url"], core.build_output_path(args.out, s_title, ep["season"], ep["ep_num"]))
        and not db.is_known_no_stream(ep["url"])
    ]
    print(f"\n{label} {s_title} | total={len(eps)} | pending={len(pending)}", flush=True)
    if not pending:
        return processed

    for ep_idx, ep in enumerate(pending, 1):
        if args.limit > 0 and processed >= args.limit:
            break
        res = process_episode(
            db, args.out, s_url, s_title, ep, enc, args.gpu,
            args.seg_workers, args.reencode, args.dry_run, ep_idx, len(pending)
        )
        print(res, flush=True)
        processed += 1
    return processed


def main():
    ap = argparse.ArgumentParser(description="MTK 3isk Full-Site Rocket Downloader (English + SQLite Resume + NVENC 720p)")
    ap.add_argument("--mode", choices=["live", "cat"], default="live", help="live = ALL series on 3iskk.xyz (default) | cat = cat.json only")
    ap.add_argument("--cat", default=str(Path(__file__).resolve().parent / "cat.json"), help="Path to cat.json (for --mode cat)")
    ap.add_argument("--out", default="./downloads", help="Output root directory")
    ap.add_argument("--db", default="./3isk_downloads.db", help="Shared SQLite DB path")
    ap.add_argument("--seg-workers", type=int, default=16, help="Parallel HLS download threads per episode (default: 16)")
    ap.add_argument("--encoder", choices=["auto", "cuda", "cpu"], default="auto", help="Encoder mode (default: auto NVENC)")
    ap.add_argument("--gpu", type=int, default=0, help="NVIDIA GPU index (default: 0)")
    ap.add_argument("--reencode", action="store_true", help="Force GPU NVENC re-encode even if source is already 720p")
    ap.add_argument("--start-page", type=int, default=0, help="Live mode start page (0 = resume last saved page)")
    ap.add_argument("--max-pages", type=int, default=500, help="Max site pages to scan (default: 500 = entire site)")
    ap.add_argument("--limit", type=int, default=0, help="Stop after N episodes (0 = unlimited)")
    ap.add_argument("--dry-run", action="store_true", help="Resolve HLS links only, do not download")
    args = ap.parse_args()

    db = core.DownloadDB(args.db)
    enc = args.encoder if args.encoder != "auto" else core.detect_nvenc()
    st = db.stats()
    print(f"=== MTK 3isk Rocket Downloader | mode={args.mode} | encoder={enc} (GPU {args.gpu}) | threads={args.seg_workers} ===", flush=True)
    print(f"=== DB: {args.db} | done={st['done']} | failed={st['failed']} | saved={st['bytes']/(1024**3):.2f} GB ===", flush=True)

    processed = 0
    if args.mode == "cat":
        data = json.load(open(args.cat, encoding="utf-8"))
        series_queue = data.get("items", data) if isinstance(data, dict) else data
        print(f"Loaded {len(series_queue)} series from {args.cat}", flush=True)
        for idx, sh in enumerate(series_queue, 1):
            processed = handle_series(db, args, enc, sh["url"], f"[{idx}/{len(series_queue)}]", processed)
            if args.limit > 0 and processed >= args.limit:
                break
    else:
        start_pg = args.start_page or int(db.get_state("live_last_page", "1"))
        print(f"Scanning ALL series on 3iskk.xyz starting from page {start_pg}...", flush=True)
        seen_series = set()
        for pg in range(start_pg, args.max_pages + 1):
            try:
                found = core.fetch_series_list_page(pg)
            except Exception as e:
                print(f"\n[Page {pg}] Fetch error: {e}", flush=True)
                break
            if not found:
                print(f"\n[Page {pg}] Reached end of site catalog.", flush=True)
                db.set_state("live_last_page", "1")
                break
            print(f"\n================ PAGE {pg} ({len(found)} series) ================", flush=True)
            for idx, sh in enumerate(found, 1):
                if sh["url"] in seen_series:
                    continue
                seen_series.add(sh["url"])
                processed = handle_series(db, args, enc, sh["url"], f"[P{pg} {idx}/{len(found)}]", processed)
                if args.limit > 0 and processed >= args.limit:
                    break
            db.set_state("live_last_page", str(pg + 1))
            if args.limit > 0 and processed >= args.limit:
                break

    st = db.stats()
    print(f"\n=== FINISHED | done={st['done']} | failed={st['failed']} | total={st['bytes']/(1024**3):.2f} GB ===", flush=True)


if __name__ == "__main__":
    main()
