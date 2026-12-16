#!/usr/bin/env python3
"""
MTK MEDIA - Script #2: Targeted 3iskk.xyz Downloader (Pick Series / Season / Episode + SQLite Resume + NVENC 720p)

Examples:
  # Interactive mode (prompts for URL, season, and episode range):
  python3 3isk_pick.py --out /mnt/vod/3isk

  # Download a single episode URL directly:
  python3 3isk_pick.py "https://3iskk.xyz/watch/episodes/..." --out /mnt/vod/3isk

  # Download an entire series URL:
  python3 3isk_pick.py "https://3iskk.xyz/watch/tvshows/..." --out /mnt/vod/3isk

  # Download only Season 2, episodes 5 to 12:
  python3 3isk_pick.py "https://3iskk.xyz/watch/tvshows/..." --season 2 --ep 5-12 --out /mnt/vod/3isk
"""
import argparse
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mtk_3isk_core as core


def parse_ep_filter(spec: str) -> set:
    """Parses '5', '1-10', or '1,3,5-8' into a set of ints. Empty = all."""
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


def download_one(db: core.DownloadDB, out_dir: str, series_url: str, series_name: str, ep: dict, enc: str, gpu: int, force: bool, dry_run: bool) -> str:
    ep_url = ep["url"]
    season = ep.get("season", 1)
    ep_num = ep.get("ep_num", 0)
    target = core.build_output_path(out_dir, series_name, season, ep_num)

    if not force and db.is_done(ep_url, target):
        return f"[SKIP-DB] {target.name}"

    try:
        m3u8, ref, hint = core.extract_episode_hls(ep_url)
        if not series_name and hint:
            series_name = re.sub(r"\s*الحلقة\s*\d+.*$", "", hint).strip() or hint
            target = core.build_output_path(out_dir, series_name, season, ep_num)
        if not m3u8:
            db.mark(ep_url, series_url, series_name, season, ep_num, str(target), 0, "skipped_no_stream", "no direct ukrcdn hls")
            return f"[NO-HLS]  {series_name} - الحلقة {ep_num:02d}"

        if dry_run:
            return f"[DRY-OK]  {target.name} <- {m3u8[:65]}..."

        ok = core.transcode_720p(m3u8, ref, target, mode=enc, gpu_id=gpu)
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
    ap = argparse.ArgumentParser(description="MTK 3isk Targeted Picker (Series / Season / Episode + SQLite Resume + NVENC 720p)")
    ap.add_argument("url", nargs="?", default="", help="Series URL (/watch/tvshows/...) or single Episode URL (/watch/episodes/...)")
    ap.add_argument("--season", type=int, default=0, help="Filter specific season number (0 = all seasons)")
    ap.add_argument("--ep", default="", help="Episode filter, e.g. '5' or '1-10' or '1,3,5-8' (empty = all)")
    ap.add_argument("--out", default="./downloads_3isk", help="Output root directory")
    ap.add_argument("--db", default="./3isk_downloads.db", help="Shared SQLite DB path (same as 3isk_api_all.py)")
    ap.add_argument("--workers", type=int, default=2, help="Parallel NVENC workers (default: 2)")
    ap.add_argument("--encoder", choices=["auto", "cuda", "cpu"], default="auto", help="Encoder mode (default: auto NVENC)")
    ap.add_argument("--gpu", type=int, default=0, help="NVIDIA GPU index (default: 0)")
    ap.add_argument("--force", action="store_true", help="Re-download even if already marked done in DB")
    ap.add_argument("--dry-run", action="store_true", help="Resolve HLS links only, do not run ffmpeg")
    args = ap.parse_args()

    url = args.url.strip()
    if not url:
        url = input("أدخل رابط المسلسل أو الحلقة من 3iskk.xyz: ").strip()
    if not url:
        print("لم يتم إدخال رابط.")
        return

    db = core.DownloadDB(args.db)
    enc = args.encoder if args.encoder != "auto" else core.detect_nvenc()
    print(f"=== MTK 3isk Picker | encoder={enc} (GPU {args.gpu}) | DB={args.db} ===")

    if "/watch/episodes/" in url:
        mn = re.search(r"episode-(\d+)", url)
        ep_num = int(mn.group(1)) if mn else 1
        ep = {"season": args.season or 1, "ep_num": ep_num, "url": url}
        print(download_one(db, args.out, "", "", ep, enc, args.gpu, args.force, args.dry_run))
        return

    series_title, eps = core.fetch_series_episodes(url)
    seasons = sorted({e["season"] for e in eps})
    print(f"المسلسل: {series_title} | المواسم: {seasons} | إجمالي الحلقات: {len(eps)}")

    season_pick = args.season
    ep_spec = args.ep
    if not args.url:
        if len(seasons) > 1 and not season_pick:
            s_in = input(f"اختر رقم الموسم {seasons} (اضغط Enter للكل): ").strip()
            if s_in.isdigit():
                season_pick = int(s_in)
        if not ep_spec:
            ep_spec = input("اختر الحلقات (مثال: 5 أو 1-10 أو Enter للكل): ").strip()

    ep_set = parse_ep_filter(ep_spec)
    selected = [
        e for e in eps
        if (not season_pick or e["season"] == season_pick)
        and (not ep_set or e["ep_num"] in ep_set)
    ]
    print(f"سيتم معالجة {len(selected)} حلقة...")

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [
            ex.submit(download_one, db, args.out, url, series_title, ep, enc, args.gpu, args.force, args.dry_run)
            for ep in selected
        ]
        for fut in as_completed(futs):
            print(" ", fut.result(), flush=True)


if __name__ == "__main__":
    main()
