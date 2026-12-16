#!/usr/bin/env python3
"""
MTK MEDIA - Core API extractor, SQLite resume DB, 16-thread Rocket HLS downloader,
live 0%-100% progress bar, and NVIDIA NVENC 720p encoder for 3iskk.xyz.
Zero third-party Python dependencies (Python stdlib + ffmpeg).
"""
import html
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
SITE = "https://3iskk.xyz"
DB_LOCK = threading.Lock()
PRINT_LOCK = threading.Lock()


def sanitize_filename(name: str) -> str:
    name = html.unescape(name or "").strip()
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name or "Unknown"


def english_series_name(series_url: str, fallback: str = "") -> str:
    """Extracts a clean English title from the 3iskk.xyz URL slug."""
    if series_url:
        slug = urllib.parse.unquote(series_url.rstrip("/").split("/")[-1])
        slug = re.sub(r"^(?:serie|series|tvshow|show|مسلسل)-+", "", slug, flags=re.I)
        slug = re.sub(r"-\d{1,2}[a-z]{3}\d{0,4}$", "", slug, flags=re.I)
        slug = re.sub(r"-\d{6,}$", "", slug)
        # Keep only ASCII letters/digits/spaces if slug is Latin
        latin = re.sub(r"[-_]+", " ", slug).strip()
        if latin and re.search(r"[A-Za-z]{2,}", latin):
            latin = re.sub(r"\bmudblij\b", "Dubbed", latin, flags=re.I)
            latin = re.sub(r"\bmotarjam\b", "Subbed", latin, flags=re.I)
            latin = re.sub(r"\bepisode\s*\d+\b", "", latin, flags=re.I)
            latin = re.sub(r"[^A-Za-z0-9 '&]+", " ", latin)
            latin = re.sub(r"\s+", " ", latin).strip()
            if latin:
                return sanitize_filename(" ".join(w.capitalize() for w in latin.split()))
    ascii_fb = re.sub(r"[^A-Za-z0-9 '&_-]+", " ", fallback or "").strip()
    if ascii_fb and re.search(r"[A-Za-z]{2,}", ascii_fb):
        return sanitize_filename(ascii_fb)
    return sanitize_filename(fallback or "Series")


def fmt_eta(seconds: float) -> str:
    if seconds <= 0 or seconds > 86400:
        return "--:--"
    s = int(seconds)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def render_bar(pct: float, width: int = 24) -> str:
    pct = max(0.0, min(100.0, pct))
    filled = int(round(width * pct / 100.0))
    return "#" * filled + "-" * (width - filled)


def print_progress(line: str, end: str = ""):
    with PRINT_LOCK:
        sys.stdout.write("\r" + line.ljust(92) + end)
        sys.stdout.flush()


def http_req(url: str, referer: str = None, post_data: dict = None, timeout: int = 15) -> str:
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/json,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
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


def http_bytes(url: str, referer: str = None, timeout: int = 20, retries: int = 3) -> bytes:
    headers = {"User-Agent": UA, "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:
            last_err = e
            if attempt + 1 < retries:
                time.sleep(0.4 * (attempt + 1))
    raise last_err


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

    def is_known_no_stream(self, ep_url: str) -> bool:
        with DB_LOCK:
            row = self.conn.execute(
                "SELECT status FROM downloads WHERE ep_url = ?", (ep_url,)
            ).fetchone()
        return bool(row and row[0] == "skipped_no_stream")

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
            items.append({"name": english_series_name(u, title), "raw_name": title, "url": u})
    if not items:
        for m in re.finditer(r'href=["\'](https?://3iskk\.xyz/watch/tvshows/[^"\']+)["\']', body):
            u = m.group(1)
            if u not in seen:
                seen.add(u)
                items.append({"name": english_series_name(u), "raw_name": "", "url": u})
    return items


def fetch_series_episodes(series_url: str) -> tuple:
    """Returns (english_title, list of {season, ep_num, url}) sorted ascending."""
    body = http_req(series_url)
    mt = re.search(r'<h1[^>]*class=["\'][^"\']*title[^"\']*["\'][^>]*>(.*?)</h1>', body, re.S)
    if not mt:
        mt = re.search(r"<title>(.*?)</title>", body, re.S)
    raw_title = html.unescape(re.sub(r"<[^>]+>", "", mt.group(1))).strip() if mt else ""
    series_title = english_series_name(series_url, raw_title)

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
    Resolves a 3iskk.xyz episode URL to (m3u8_url, referer, english_title_hint).
    Returns ('', '', title_hint) if no direct playable HLS stream is available.
    """
    eh = http_req(ep_url)
    title_hint = english_series_name(ep_url)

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
        folder = folder / f"Season {season:02d}"
    fname = f"{s_clean} - S{season:02d}E{ep_num:02d}.mp4"
    return folder / fname


def resolve_hls_media_playlist(m3u8_url: str, referer: str) -> tuple:
    """
    Resolves master playlist -> best 720p (or <=720p) media playlist.
    Returns (media_url, media_text, src_height).
    """
    txt = http_req(m3u8_url, referer=referer)
    if "#EXT-X-STREAM-INF" not in txt:
        return m3u8_url, txt, 0

    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    variants = []
    for i, line in enumerate(lines):
        if line.startswith("#EXT-X-STREAM-INF") and i + 1 < len(lines):
            nxt = lines[i + 1]
            if nxt.startswith("#"):
                continue
            mh = re.search(r"RESOLUTION=\d+x(\d+)", line)
            height = int(mh.group(1)) if mh else 0
            mb = re.search(r"BANDWIDTH=(\d+)", line)
            bw = int(mb.group(1)) if mb else 0
            variants.append((height, bw, urllib.parse.urljoin(m3u8_url, nxt)))

    if not variants:
        return m3u8_url, txt, 0

    # Prefer exact 720p, else highest <=720p, else lowest >720p
    v720 = [v for v in variants if v[0] == 720]
    if v720:
        chosen = max(v720, key=lambda x: x[1])
    else:
        le720 = [v for v in variants if 0 < v[0] <= 720]
        if le720:
            chosen = max(le720, key=lambda x: (x[0], x[1]))
        else:
            chosen = min(variants, key=lambda x: (x[0] or 9999, -x[1]))

    media_url = chosen[2]
    media_txt = http_req(media_url, referer=referer)
    return media_url, media_txt, chosen[0]


def download_hls_parallel(
    media_url: str,
    media_txt: str,
    referer: str,
    ts_path: Path,
    seg_workers: int = 16,
    show_progress: bool = True,
) -> tuple:
    """
    Downloads unencrypted HLS .ts segments in parallel (16 threads) with live 0%->100% progress.
    Returns (ok, total_duration_sec, total_bytes).
    """
    if "#EXT-X-KEY" in media_txt:
        return False, 0.0, 0

    segs = []
    total_dur = 0.0
    for line in media_txt.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("#EXTINF:"):
            try:
                total_dur += float(s.split(":", 1)[1].split(",", 1)[0])
            except Exception:
                pass
        elif not s.startswith("#"):
            segs.append(urllib.parse.urljoin(media_url, s))

    if not segs:
        return False, 0.0, 0

    total = len(segs)
    ts_path.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    done_cnt = 0
    total_bytes = 0
    next_write = 0
    ready_buf = {}
    last_print = 0.0
    failed = False

    with open(ts_path, "wb") as fout:
        with ThreadPoolExecutor(max_workers=max(1, seg_workers)) as ex:
            fut_map = {ex.submit(http_bytes, u, referer, 20, 3): idx for idx, u in enumerate(segs)}
            for fut in as_completed(fut_map):
                idx = fut_map[fut]
                try:
                    data = fut.result()
                except Exception:
                    failed = True
                    continue
                ready_buf[idx] = data
                done_cnt += 1
                total_bytes += len(data)
                while next_write in ready_buf:
                    fout.write(ready_buf.pop(next_write))
                    next_write += 1
                now = time.time()
                if show_progress and (now - last_print >= 0.25 or done_cnt == total):
                    last_print = now
                    pct = (done_cnt * 100.0) / total
                    elapsed = max(0.1, now - t0)
                    mbps = (total_bytes / (1024 * 1024)) / elapsed
                    eta = ((total - done_cnt) / (done_cnt / elapsed)) if done_cnt > 0 else 0
                    print_progress(
                        f"  DL  [{render_bar(pct)}] {pct:5.1f}% | {done_cnt}/{total} segs | {mbps:5.1f} MB/s | ETA {fmt_eta(eta)}",
                        end="\n" if done_cnt == total else "",
                    )

    if failed or next_write < total:
        if show_progress:
            print_progress("", end="\n")
        return False, total_dur, total_bytes
    return True, total_dur, total_bytes


def run_ffmpeg_with_progress(cmd: list, total_dur: float, tag: str = "ENC", show_progress: bool = True) -> int:
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )
    t0 = time.time()
    last_print = 0.0
    cur_sec = 0.0
    speed = ""
    for line in proc.stdout:
        line = line.strip()
        if line.startswith("out_time_us="):
            try:
                cur_sec = int(line.split("=", 1)[1]) / 1_000_000.0
            except Exception:
                pass
        elif line.startswith("speed="):
            speed = line.split("=", 1)[1].strip()
        elif line.startswith("progress="):
            now = time.time()
            is_end = line.endswith("end")
            if show_progress and (is_end or now - last_print >= 0.25):
                last_print = now
                pct = 100.0 if is_end else ((cur_sec * 100.0 / total_dur) if total_dur > 0 else 0.0)
                pct = max(0.0, min(100.0, pct))
                elapsed = max(0.1, now - t0)
                eta = ((100.0 - pct) * elapsed / pct) if (pct > 1.0 and not is_end) else 0.0
                print_progress(
                    f"  {tag} [{render_bar(pct)}] {pct:5.1f}% | speed={speed or 'n/a'} | ETA {fmt_eta(eta)}",
                    end="\n" if is_end else "",
                )
    return proc.wait()


def _drawtext_filter(overlay_text: str) -> str:
    if not overlay_text:
        return ""
    safe = (
        overlay_text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
    )
    font_opt = ""
    if os.name == "nt":
        for fp in (r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"):
            if os.path.isfile(fp):
                esc_fp = fp.replace("\\", "/").replace(":", "\\:")
                font_opt = f"fontfile='{esc_fp}':"
                break
    else:
        for fp in (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ):
            if os.path.isfile(fp):
                font_opt = f"fontfile='{fp}':"
                break
    return (
        f"drawtext={font_opt}text='{safe}':x=24:y=20:fontsize=24:"
        f"fontcolor=white:borderw=2:bordercolor=black@0.8:"
        f"box=1:boxcolor=black@0.55:boxborderw=10"
    )


def transcode_720p(
    m3u8_url: str,
    referer: str,
    output_path: Path,
    mode: str = "auto",
    gpu_id: int = 0,
    ffmpeg_bin: str = "",
    seg_workers: int = 16,
    overlay_text: str = "",
    show_progress: bool = True,
) -> bool:
    ffmpeg_bin = ffmpeg_bin or default_ffmpeg()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_ts = output_path.with_suffix(".part.ts")
    tmp_mp4 = output_path.with_suffix(".part.mp4")
    for p in (tmp_ts, tmp_mp4):
        if p.exists():
            p.unlink()

    if mode == "auto":
        mode = detect_nvenc(ffmpeg_bin)
    if mode == "missing":
        raise RuntimeError("ffmpeg not found in PATH or ./bin/")

    # Step 1: Resolve 720p media playlist & parallel-download segments at rocket speed
    media_url, media_txt, _ = resolve_hls_media_playlist(m3u8_url, referer)
    ok_dl, total_dur, _ = download_hls_parallel(
        media_url, media_txt, referer, tmp_ts, seg_workers=seg_workers, show_progress=show_progress
    )

    if ok_dl and tmp_ts.is_file() and tmp_ts.stat().st_size > 1_000_000:
        in_args = ["-i", str(tmp_ts)]
    else:
        hdr = f"User-Agent: {UA}\r\nReferer: {referer}\r\n"
        in_args = ["-http_persistent", "1", "-multiple_requests", "1", "-headers", hdr, "-i", media_url]

    base_ff = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-progress", "pipe:1", "-nostats"]
    dt = _drawtext_filter(overlay_text)
    vf_720 = f"scale=-2:720,{dt}" if dt else "scale=-2:720"

    # Step 2: Fast 720p encode + top-left English title/episode burn on NVIDIA GPU (NVENC p1) or CPU fallback
    rc = 1
    if mode == "cuda":
        cmd_nvenc = base_ff + in_args + [
            "-vf", vf_720,
            "-c:v", "h264_nvenc", "-gpu", str(gpu_id), "-preset", "p1", "-rc", "vbr",
            "-cq", "23", "-b:v", "1800k", "-maxrate", "2500k", "-bufsize", "5000k",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ac", "2",
            "-movflags", "+faststart", str(tmp_mp4),
        ]
        rc = run_ffmpeg_with_progress(cmd_nvenc, total_dur, tag="GPU", show_progress=show_progress)
    else:
        cmd_cpu = base_ff + in_args + [
            "-vf", vf_720,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-maxrate", "2500k", "-bufsize", "5000k", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ac", "2",
            "-movflags", "+faststart", str(tmp_mp4),
        ]
        rc = run_ffmpeg_with_progress(cmd_cpu, total_dur, tag="CPU", show_progress=show_progress)

    if tmp_ts.exists():
        tmp_ts.unlink()

    if rc == 0 and tmp_mp4.is_file() and tmp_mp4.stat().st_size > 1_000_000:
        tmp_mp4.replace(output_path)
        return True
    if tmp_mp4.exists():
        tmp_mp4.unlink()
    return False
