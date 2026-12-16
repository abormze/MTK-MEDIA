#!/usr/bin/env python3
"""
MTK MEDIA - Core API extractor, SQLite state DB, and NVIDIA NVENC 720p downloader for 3iskk.xyz
Zero third-party Python dependencies (stdlib + ffmpeg).
"""
import html
import json
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
SITE = "https://3iskk.xyz"
DB_LOCK = threading.Lock()


def sanitize_filename(name: str) -> str:
    name = html.unescape(name or "").strip()
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name or "Unknown"


def http_req(url: str, referer: str = None, post_data: dict = None, timeout: int = 12) -> str:
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/json,*/*;q=0.8",
        "Accept-Language": "ar,en;q=0.9",
    }
    if referer:
        headers["Referer"] = referer
    data = None
    if post_data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        data = urllib.parse.urlencode(post_data).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


class DownloadDB:
    def __init__(self, db_path: str):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        with DB_LOCK:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS downloads (
                    ep_url TEXT PRIMARY KEY,
                    series_url TEXT,
                    series_name TEXT,
                    season INTEGER DEFAULT 1,
                    ep_num INTEGER DEFAULT 0,
                    file_path TEXT,
                    file_size INTEGER DEFAULT 0,
                    status TEXT NOT NULL,
                    error TEXT DEFAULT '',
                    updated_at INTEGER NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                )
                """
            )
            self.conn.commit()

    def is_done(self, ep_url: str, target_path: Path = None) -> bool:
        with DB_LOCK:
            row = self.conn.execute(
                "SELECT status, file_path FROM downloads WHERE ep_url = ?", (ep_url,)
            ).fetchone()
        if row and row[0] == "done":
            saved = Path(row[1]) if row[1] else None
            if saved and saved.is_file() and saved.stat().st_size > 1_000_000:
                return True
            if target_path and target_path.is_file() and target_path.stat().st_size > 1_000_000:
                return True
        if target_path and target_path.is_file() and target_path.stat().st_size > 1_000_000:
            self.mark(ep_url, "", "", 1, 0, str(target_path), target_path.stat().st_size, "done", "")
            return True
        return False

    def mark(
        self,
        ep_url: str,
        series_url: str,
        series_name: str,
        season: int,
        ep_num: int,
        file_path: str,
        file_size: int,
        status: str,
        error: str = "",
    ):
        with DB_LOCK:
            self.conn.execute(
                """
                INSERT INTO downloads
                    (ep_url, series_url, series_name, season, ep_num, file_path, file_size, status, error, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ep_url) DO UPDATE SET
                    series_url = COALESCE(NULLIF(excluded.series_url, ''), downloads.series_url),
                    series_name = COALESCE(NULLIF(excluded.series_name, ''), downloads.series_name),
                    season = excluded.season,
                    ep_num = excluded.ep_num,
                    file_path = excluded.file_path,
                    file_size = excluded.file_size,
                    status = excluded.status,
                    error = excluded.error,
                    updated_at = excluded.updated_at
                """,
                (ep_url, series_url, series_name, season, ep_num, file_path, file_size, status, error[:300], int(time.time())),
            )
            self.conn.commit()

    def get_state(self, key: str, default: str = "") -> str:
        with DB_LOCK:
            row = self.conn.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set_state(self, key: str, value: str):
        with DB_LOCK:
            self.conn.execute(
                """
                INSERT INTO state(key, value, updated_at) VALUES(?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (key, str(value), int(time.time())),
            )
            self.conn.commit()

    def stats(self) -> dict:
        with DB_LOCK:
            rows = self.conn.execute(
                "SELECT status, COUNT(*), COALESCE(SUM(file_size), 0) FROM downloads GROUP BY status"
            ).fetchall()
        out = {"done": 0, "failed": 0, "skipped_no_stream": 0, "bytes": 0}
        for st, cnt, sz in rows:
            out[st] = cnt
            if st == "done":
                out["bytes"] = sz
        return out


def fetch_series_list_page(page: int = 1) -> list:
    url = f"{SITE}/w-srs/" if page <= 1 else f"{SITE}/w-srs/page/{page}/"
    body = http_req(url)
    seen = set()
    items = []
    for m in re.finditer(
        r'<a[^>]+href=["\'](https?://3iskk\.xyz/watch/tvshows/[^"\']+)["\'][^>]*title=["\']([^"\']+)["\']',
        body,
    ):
        u, title = m.group(1), html.unescape(m.group(2)).strip()
        if u not in seen:
            seen.add(u)
            items.append({"name": title, "url": u})
    if not items:
        for m in re.finditer(r'href=["\'](https?://3iskk\.xyz/watch/tvshows/[^"\']+)["\']', body):
            u = m.group(1)
            if u not in seen:
                seen.add(u)
                slug = u.rstrip("/").split("/")[-1]
                items.append({"name": slug, "url": u})
    return items


def fetch_series_episodes(series_url: str) -> tuple:
    """Returns (series_title, list of {season, ep_num, title, url}) sorted ascending."""
    body = http_req(series_url)
    mt = re.search(r'<h1[^>]*class=["\'][^"\']*title[^"\']*["\'][^>]*>(.*?)</h1>', body, re.S)
    if not mt:
        mt = re.search(r"<title>(.*?)</title>", body, re.S)
    series_title = html.unescape(re.sub(r"<[^>]+>", "", mt.group(1))).strip() if mt else series_url.rstrip("/").split("/")[-1]
    series_title = re.sub(r"\s*[-–|]?\s*قصة عشق.*$", "", series_title).strip()

    episodes = []
    seen = set()
    season_blocks = list(re.finditer(r'id=["\']season-num-(\d+)["\'][^>]*>([\s\S]*?)</div>', body))
    if season_blocks:
        for sb in season_blocks:
            s_num = int(sb.group(1))
            chunk = sb.group(2)
            for me in re.finditer(
                r"<a[^>]+class=[\"'][^\"']*ep-num[^\"']*[\"'][^>]*data-ep-num=[\"'](\d+)[\"'][^>]*href=[\"'](https?://3iskk\.xyz/watch/episodes/[^\"']+)[\"']",
                chunk,
            ):
                ep_num, ep_url = int(me.group(1)), me.group(2)
                if ep_url not in seen:
                    seen.add(ep_url)
                    episodes.append({"season": s_num, "ep_num": ep_num, "url": ep_url})
    if not episodes:
        for me in re.finditer(
            r"<a[^>]+href=[\"'](https?://3iskk\.xyz/watch/episodes/[^\"']+)[\"'][^>]*>([\s\S]*?)</a>",
            body,
        ):
            ep_url = me.group(1)
            if ep_url in seen:
                continue
            seen.add(ep_url)
            txt = re.sub(r"<[^>]+>", " ", me.group(2))
            mn = re.search(r"(\d+)", txt) or re.search(r"episode-(\d+)", ep_url)
            ep_num = int(mn.group(1)) if mn else len(episodes) + 1
            episodes.append({"season": 1, "ep_num": ep_num, "url": ep_url})

    episodes.sort(key=lambda x: (x["season"], x["ep_num"]))
    return series_title, episodes


def extract_episode_hls(ep_url: str) -> tuple:
    """
    Resolves a 3iskk.xyz episode URL to (m3u8_url, referer, episode_title_hint).
    Returns ('', '', title_hint) if no direct playable HLS stream (e.g. ukrcdn) is available.
    """
    eh = http_req(ep_url)
    mt = re.search(r'<h1[^>]*class=["\'][^"\']*title[^"\']*["\'][^>]*>(.*?)</h1>', eh, re.S)
    title_hint = html.unescape(re.sub(r"<[^>]+>", "", mt.group(1))).strip() if mt else ""

    ph, p_ref = "", ep_url
    for _ in range(2):
        wh, w_ref = "", ep_url
        ma = re.search(
            r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>\s*<i[^>]*></i>\s*<span>مشاهدة الحلقة</span>", eh
        )
        if ma:
            w_ref = ma.group(1).replace("&amp;", "&")
            wh = http_req(w_ref, referer=ep_url)
        else:
            mf = re.search(
                r"<form[^>]+method=[\"']post[\"'][^>]+action=[\"']([^\"']+)[\"'][^>]*>([\s\S]*?)</form>",
                eh,
                re.I,
            )
            if mf:
                w_ref = mf.group(1).replace("&amp;", "&")
                mn = re.search(r"name=[\"']news[\"'][^>]+value=[\"']([^\"']+)[\"']", mf.group(2))
                if mn:
                    wh = http_req(w_ref, referer=ep_url, post_data={"news": mn.group(1), "u": "", "submit": "submit"})
        if not wh:
            continue
        m_url = re.search(r"var\s+myUrl\s*=\s*[\"']([^\"']+)[\"']", wh)
        m_val = re.search(r"myInput\.value\s*=\s*[\"']([^\"']+)[\"']", wh)
        if m_url and m_val:
            p_ref = m_url.group(1)
            ph = http_req(p_ref, referer=w_ref, post_data={"news": m_val.group(1), "u": "", "submit": "submit"})
        else:
            ph, p_ref = wh, w_ref
        if "<iframe" in ph:
            break

    m_ifr = re.search(r"<iframe[^>]+src=[\"'](https?://[^\"']+)[\"']", ph)
    if not m_ifr:
        return "", "", title_hint

    base_emb = m_ifr.group(1)
    candidates = []
    m_base = re.search(r"(https?://3iskk\.xyz/embed/)(\d+)(/[^\"']+)", base_emb)
    if m_base:
        for n in (1, 2, 3):
            try:
                emb_html = http_req(f"{m_base.group(1)}{n}{m_base.group(3)}", referer=p_ref)
                mi = re.search(r"<iframe[^>]+src=[\"'](https?://[^\"']+)[\"']", emb_html)
                if mi and mi.group(1) not in candidates:
                    candidates.append(mi.group(1))
            except Exception:
                pass
    else:
        candidates.append(base_emb)

    for emb in candidates:
        if "ukrcdn" in emb:
            uh = http_req(emb, referer=f"{SITE}/").replace("\\/", "/")
            m_api = re.search(r"https?://[^\"'\s<>]+/api/videos/[^\"'\s<>]+/playback[^\"'\s<>]*", uh)
            if m_api:
                pj = json.loads(http_req(m_api.group(0), referer=emb))
                m3u8 = pj.get("url", "")
                if m3u8:
                    return m3u8, "https://ukrcdn.club/", title_hint

    return "", "", title_hint


def default_ffmpeg() -> str:
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    local_ff = Path(__file__).resolve().parent / "bin" / exe
    if local_ff.is_file():
        return str(local_ff)
    return exe


def detect_nvenc(ffmpeg_bin: str = "") -> str:
    """Returns 'cuda' if NVIDIA GPU + h264_nvenc is available, else 'cpu'."""
    ffmpeg_bin = ffmpeg_bin or default_ffmpeg()
    if not (os.path.isfile(ffmpeg_bin) or shutil.which(ffmpeg_bin)):
        return "missing"
    try:
        out = subprocess.check_output([ffmpeg_bin, "-hide_banner", "-encoders"], stderr=subprocess.STDOUT, text=True)
        if "h264_nvenc" in out:
            nvsmi = shutil.which("nvidia-smi") or (
                r"C:\Windows\System32\nvidia-smi.exe" if os.name == "nt" and os.path.isfile(r"C:\Windows\System32\nvidia-smi.exe") else None
            )
            if nvsmi and subprocess.call([nvsmi], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
                return "cuda"
    except Exception:
        pass
    return "cpu"


def build_output_path(out_dir: str, series_name: str, season: int, ep_num: int) -> Path:
    s_clean = sanitize_filename(series_name)
    folder = Path(out_dir) / s_clean
    if season > 1:
        folder = folder / f"الموسم {season:02d}"
        fname = f"{s_clean} - الموسم {season:02d} - الحلقة {ep_num:02d}.mp4"
    else:
        fname = f"{s_clean} - الحلقة {ep_num:02d}.mp4"
    return folder / fname


def transcode_720p(
    m3u8_url: str,
    referer: str,
    output_path: Path,
    mode: str = "auto",
    gpu_id: int = 0,
    ffmpeg_bin: str = "",
) -> bool:
    ffmpeg_bin = ffmpeg_bin or default_ffmpeg()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".part.mp4")
    if tmp_path.exists():
        tmp_path.unlink()

    if mode == "auto":
        mode = detect_nvenc(ffmpeg_bin)
    if mode == "missing":
        raise RuntimeError("ffmpeg not found in PATH")

    hdr = f"User-Agent: {UA}\r\nReferer: {referer}\r\n"

    def run_ff(cmd: list) -> int:
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        return proc.returncode

    if mode == "cuda":
        # Full GPU pipeline (CUDA decode + scale_cuda 720p + h264_nvenc)
        cmd_full_gpu = [
            ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
            "-hwaccel", "cuda", "-hwaccel_device", str(gpu_id), "-hwaccel_output_format", "cuda",
            "-headers", hdr, "-i", m3u8_url,
            "-vf", "scale_cuda=-2:720:interp_algo=lanczos",
            "-c:v", "h264_nvenc", "-gpu", str(gpu_id), "-preset", "p4", "-rc", "vbr",
            "-cq", "23", "-b:v", "1800k", "-maxrate", "2500k", "-bufsize", "5000k",
            "-c:a", "aac", "-b:a", "128k", "-ac", "2",
            "-movflags", "+faststart", str(tmp_path),
        ]
        rc = run_ff(cmd_full_gpu)
        if rc != 0:
            # Hybrid fallback: CPU decode + scale 720p + GPU h264_nvenc encode
            cmd_nvenc = [
                ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                "-headers", hdr, "-i", m3u8_url,
                "-vf", "scale=-2:720",
                "-c:v", "h264_nvenc", "-gpu", str(gpu_id), "-preset", "p4", "-rc", "vbr",
                "-cq", "23", "-b:v", "1800k", "-maxrate", "2500k", "-bufsize", "5000k",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                "-movflags", "+faststart", str(tmp_path),
            ]
            rc = run_ff(cmd_nvenc)
    else:
        cmd_cpu = [
            ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
            "-headers", hdr, "-i", m3u8_url,
            "-vf", "scale=-2:720",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-maxrate", "2500k", "-bufsize", "5000k", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ac", "2",
            "-movflags", "+faststart", str(tmp_path),
        ]
        rc = run_ff(cmd_cpu)

    if rc == 0 and tmp_path.is_file() and tmp_path.stat().st_size > 1_000_000:
        tmp_path.replace(output_path)
        return True
    if tmp_path.exists():
        tmp_path.unlink()
    return False
