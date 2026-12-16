#!/usr/bin/env python3
"""
MTK MEDIA - Script #2: Targeted 3iskk.xyz Picker (Series / Season / Episode)
- 100% English interactive prompts & clean English filenames (S01E01)
- 16-thread parallel Rocket HLS downloader + live 0%->100% progress bar + GPU NVENC 720p
- Shared SQLite resume DB (same 3isk_downloads.db as 3isk_api_all.py)
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mtk_3isk_core as core


def parse_ep_filter(spec: str) -> set:
    if not spec or spec.strip().lower() in ("all", "*"):
        return set()
    out = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        elif part.isdigit():
            out.add(int(part))
    return out


def download_one(
    db: core.DownloadDB,
    out_dir: str,
    series_url: str,
    series_name: str,
    ep: dict,
    enc: str,
    gpu: int,
    seg_workers: int,
    force_reencode: bool,
    force: bool,
    dry_run: bool,
    idx: int,
    total: int,
) -> str:
    ep_url = ep["url"]
    season = ep.get("season", 1)
    ep_num = ep.get("ep_num", 0)
    target = core.build_output_path(out_dir, series_name, season, ep_num)

    if not force and db.is_done(ep_url, target):
        return f"  [{idx}/{total}] [SKIP-DB] {target.name}"

    try:
        m3u8, ref, hint = core.extract_episode_hls(ep_url)
        if not series_name and hint:
            series_name = hint
            target = core.build_output_path(out_dir, series_name, season, ep_num)
        if not m3u8:
            db.mark(ep_url, series_url, series_name, season, ep_num, str(target), 0, "skipped_no_stream", "no direct ukrcdn hls")
            return f"  [{idx}/{total}] [NO-HLS]  {series_name} - S{season:02d}E{ep_num:02d}"

        if dry_run:
            return f"  [{idx}/{total}] [DRY-OK]  {target.name}"

        overlay = f"{series_name} - S{season:02d}E{ep_num:02d}"
        print(f"  [{idx}/{total}] Starting: {target.name}", flush=True)
        ok = core.transcode_720p(
            m3u8,
            ref,
            target,
            mode=enc,
            gpu_id=gpu,
            seg_workers=seg_workers,
            overlay_text=overlay,
            show_progress=True,
        )
        if ok:
            sz = target.stat().st_size
            db.mark(ep_url, series_url, series_name, season, ep_num, str(target), sz, "done", "")
            return f"  [{idx}/{total}] [DONE]    {target.name} ({sz / (1024*1024):.1f} MB)"
        db.mark(ep_url, series_url, series_name, season, ep_num, str(target), 0, "failed", "ffmpeg failed")
        return f"  [{idx}/{total}] [FAIL]    {target.name}"
    except Exception as e:
        db.mark(ep_url, series_url, series_name, season, ep_num, str(target), 0, "failed", str(e))
        return f"  [{idx}/{total}] [ERROR]   {series_name} - S{season:02d}E{ep_num:02d}: {e}"


def main():
    ap = argparse.ArgumentParser(description="MTK 3isk Targeted Picker (English + Rocket HLS + SQLite Resume + NVENC 720p)")
    ap.add_argument("url", nargs="?", default="", help="Series URL (/watch/tvshows/...) or Episode URL (/watch/episodes/...)")
    ap.add_argument("--season", type=int, default=0, help="Specific season number (0 = all)")
    ap.add_argument("--ep", default="", help="Episode filter, e.g. '5' or '1-10' or '1,3,5-8' (empty = all)")
    ap.add_argument("--out", default="./downloads", help="Output root directory")
    ap.add_argument("--db", default="./3isk_downloads.db", help="Shared SQLite DB path")
    ap.add_argument("--seg-workers", type=int, default=16, help="Parallel HLS download threads (default: 16)")
    ap.add_argument("--encoder", choices=["auto", "cuda", "cpu"], default="auto", help="Encoder mode (default: auto NVENC)")
    ap.add_argument("--gpu", type=int, default=0, help="NVIDIA GPU index (default: 0)")
    ap.add_argument("--reencode", action="store_true", help="Force GPU NVENC re-encode even if source is 720p")
    ap.add_argument("--force", action="store_true", help="Re-download even if already marked done in DB")
    ap.add_argument("--dry-run", action="store_true", help="Resolve HLS links only, do not download")
    args = ap.parse_args()

    url = args.url.strip()
    if not url:
        url = input("Enter 3iskk.xyz Series or Episode URL: ").strip()
    if not url:
        print("No URL entered.")
        return

    db = core.DownloadDB(args.db)
    enc = args.encoder if args.encoder != "auto" else core.detect_nvenc()
    print(f"=== MTK 3isk Picker | encoder={enc} (GPU {args.gpu}) | threads={args.seg_workers} | DB={args.db} ===", flush=True)

    if "/watch/episodes/" in url:
        mn = re.search(r"episode-(\d+)", url)
        ep_num = int(mn.group(1)) if mn else 1
        ep = {"season": args.season or 1, "ep_num": ep_num, "url": url}
        print(download_one(db, args.out, "", "", ep, enc, args.gpu, args.seg_workers, args.reencode, args.force, args.dry_run, 1, 1))
        return

    series_title, eps = core.fetch_series_episodes(url)
    seasons = sorted({e["season"] for e in eps})
    print(f"Series: {series_title} | Seasons: {seasons} | Total Episodes: {len(eps)}", flush=True)

    season_pick = args.season
    ep_spec = args.ep
    if not args.url:
        if len(seasons) > 1 and not season_pick:
            s_in = input(f"Select season {seasons} (press Enter for ALL): ").strip()
            if s_in.isdigit():
                season_pick = int(s_in)
        if not ep_spec:
            ep_spec = input("Select episodes (e.g. 5 or 1-10, or Enter for ALL): ").strip()

    ep_set = parse_ep_filter(ep_spec)
    selected = [
        e for e in eps
        if (not season_pick or e["season"] == season_pick)
        and (not ep_set or e["ep_num"] in ep_set)
    ]
    print(f"Processing {len(selected)} episode(s)...", flush=True)

    for idx, ep in enumerate(selected, 1):
        print(
            download_one(
                db, args.out, url, series_title, ep, enc, args.gpu,
                args.seg_workers, args.reencode, args.force, args.dry_run, idx, len(selected)
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
