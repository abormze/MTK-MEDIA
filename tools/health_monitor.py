#!/usr/bin/env python3
"""TV GREEN A-to-Z Background Health Monitor & Auto-Healer.

Checks all catalog/playback APIs, tests Plus+ external servers, and probes
Highlights btolat_resolve IDs, then writes tvgreen/health.json so the TV UI
automatically routes to working servers and hides dead 404 highlights.
"""

from __future__ import annotations

import base64
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

UA = (
    "Mozilla/5.0 (Linux; Android 12; TV) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

CATALOG_CHECKS = [
    ("highlights", "https://panel.greentv.uk/api/v1/highlights/catalog"),
    ("ipfl_highlights", "https://abormze.github.io/MTK-MEDIA/vod/ipfl_highlights.json"),
    ("matchday", "https://panel.greentv.uk/api/v1/matchday?day=today"),
    ("platforms", "https://panel.greentv.uk/api/v1/vod/platforms.json"),
    ("shahid_map", "https://abormze.github.io/MTK-MEDIA/vod/shahid.json"),
    ("netflix_map", "https://abormze.github.io/MTK-MEDIA/vod/netflix.json"),
    ("disney_map", "https://abormze.github.io/MTK-MEDIA/vod/disney.json"),
    ("disney_catalog", "https://abormze.github.io/MTK-MEDIA/vod/disney_catalog.json"),
    ("laroza_disney", "https://abormze.github.io/MTK-MEDIA/vod/laroza_disney.json"),
    ("viola_platforms", "https://abormze.github.io/MTK-MEDIA/vod/viola_platforms.json"),
    ("topcinema_netflix", "https://abormze.github.io/MTK-MEDIA/vod/topcinema_netflix.json"),
    ("churros_vip", "https://abormze.github.io/MTK-MEDIA/vod/churros_vip.json"),
    ("plat_series", "https://abormze.github.io/MTK-MEDIA/vod/plat_series.json"),
    ("dubbed_movies", "https://abormze.github.io/MTK-MEDIA/vod/dubbed_movies.json"),
    ("bilibili_catalog", "https://abormze.github.io/MTK-MEDIA/vod/bilibili_catalog.json"),
    ("ahwak_catalog", "https://abormze.github.io/MTK-MEDIA/vod/ahwak_catalog.json"),
    ("new_episodes", "https://panel.greentv.uk/api/v1/vod/series/new-episodes.json"),
    ("podcast", "https://abormze.github.io/MTK-MEDIA/podcasts/catalog.json"),
    ("programs", "https://abormze.github.io/MTK-MEDIA/programs/catalog.json"),
    ("islamic", "https://abormze.github.io/MTK-MEDIA/islamic/cat.json"),
    ("hebrew_series", "https://panel.greentv.uk/api/v1/vod/hebrew/series.json"),
    ("hebrew_movies", "https://panel.greentv.uk/api/v1/vod/hebrew/movies.json"),
    ("hebrew_en", "https://panel.greentv.uk/api/v1/hebrew_en/catalog"),
    ("plus_he", "https://panel.greentv.uk/api/v1/vidsrc/catalog?lang=he"),
    ("plus_ar", "https://panel.greentv.uk/api/v1/vidsrc/catalog?lang=ar"),
    ("expressdizi", "https://panel.greentv.uk/api/v1/expressdizi/catalog"),
    ("turkish123", "https://panel.greentv.uk/api/v1/turkish123/catalog"),
]

# Known reliability baseline when multiple servers pass real media verification
BASE_PLUS_ORDER = ["vidrock", "vidnest", "vidzee", "vidfast", "vidsrcsu", "primesrc", "vidsrcsh", "vidlink", "cinesrc"]
# Must match MainActivity.java WEB_UA so health_monitor tests the exact headers ExoPlayer sends
EXO_WEB_UA = "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
# Servers known to fail media resolution in headless/WebView even when embed returns 200
DEGRADED_PLUS = {"vidlink", "vidsrcsh", "primesrc"}
# Servers that actively block Android WebView ("In-App Browser Detected" / flixer.cx)
WEBVIEW_BLOCKED_PLUS = {"vidsrcsu", "cinesrc"}
MEDIA_URL_RE = re.compile(r"(?:\.m3u8(?:\?|$)|\.mp4(?:\?|$)|/master\.txt(?:\?|$))", re.I)
AD_HOST_RE = re.compile(r"(?:yamaexchange|suurl5|doubleclick|googlesyndication|popads|adsterra|exoclick|monetag)", re.I)


def _find_chrome_bin() -> str | None:
    for cand in (
        shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ):
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None


class _MiniCDP:
    """Zero-dependency pure-Python RFC6455 WebSocket client for local Chrome CDP."""

    def __init__(self, ws_url: str, timeout: float = 8.0):
        u = urllib.parse.urlparse(ws_url)
        self.sock = socket.create_connection((u.hostname or "127.0.0.1", u.port or 80), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        path = u.path + (f"?{u.query}" if u.query else "")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {u.hostname}:{u.port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("CDP handshake closed")
            buf += chunk
        self._buf = buf.split(b"\r\n\r\n", 1)[1]
        self._id = 0

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(max(4096, n - len(self._buf)))
            if not chunk:
                raise EOFError("CDP socket closed")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def send_cmd(self, method: str, params: dict | None = None) -> int:
        self._id += 1
        payload = json.dumps({"id": self._id, "method": method, "params": params or {}}).encode("utf-8")
        mask = os.urandom(4)
        hdr = bytearray([0x81])
        ln = len(payload)
        if ln < 126:
            hdr.append(0x80 | ln)
        elif ln < 65536:
            hdr.append(0x80 | 126)
            hdr.extend(struct.pack("!H", ln))
        else:
            hdr.append(0x80 | 127)
            hdr.extend(struct.pack("!Q", ln))
        hdr.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        self.sock.sendall(bytes(hdr) + masked)
        return self._id

    def recv_msg(self, timeout: float = 1.0) -> dict | None:
        self.sock.settimeout(timeout)
        try:
            b1, b2 = self._recv_exact(2)
        except (socket.timeout, TimeoutError):
            return None
        opcode = b1 & 0x0F
        ln = b2 & 0x7F
        if ln == 126:
            ln = struct.unpack("!H", self._recv_exact(2))[0]
        elif ln == 127:
            ln = struct.unpack("!Q", self._recv_exact(8))[0]
        if b2 & 0x80:
            mask = self._recv_exact(4)
            data = bytes(b ^ mask[i & 3] for i, b in enumerate(self._recv_exact(ln)))
        else:
            data = self._recv_exact(ln)
        if opcode == 0x8:
            raise EOFError("CDP close")
        if opcode == 0x9:
            return None
        if opcode == 0x1:
            try:
                return json.loads(data.decode("utf-8", "replace"))
            except Exception:
                return None
        return None

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def _probe_plus_real_playback_chrome(server_urls: dict[str, str], per_server_sec: float = 9.0) -> dict[str, dict] | None:
    """Actually open each Plus+ embed in headless Chrome and verify a real HTTP 200
    .m3u8/.mp4 media stream (or video readyState>=2), catching 503/404/428/FETCHING dead-ends.
    """
    chrome = _find_chrome_bin()
    if not chrome or not server_urls:
        return None
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    profile_dir = tempfile.mkdtemp(prefix="tvgreen_health_chrome_")
    proc = None
    try:
        proc = subprocess.Popen(
            [
                chrome,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--autoplay-policy=no-user-gesture-required",
                f"--user-agent={EXO_WEB_UA}",
                f"--remote-debugging-port={port}",
                f"--user-data-dir={profile_dir}",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ws_url = None
        for _ in range(30):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1.5) as r:
                    targets = json.loads(r.read().decode("utf-8", "replace"))
                    for t in targets:
                        if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                            ws_url = t["webSocketDebuggerUrl"]
                            break
                if ws_url:
                    break
            except Exception:
                time.sleep(0.25)
        if not ws_url:
            return None

        cdp = _MiniCDP(ws_url, timeout=5.0)
        cdp.send_cmd("Network.enable")
        cdp.send_cmd("Page.enable")
        cdp.send_cmd("Runtime.enable")

        results: dict[str, dict] = {}
        for sid, url in server_urls.items():
            t0 = time.monotonic()
            media_200 = ""
            media_req_hdrs: dict[str, str] = {}
            media_err = 0
            doc_status = 0
            ready_state = -1
            video_w = 0
            nav_err = ""
            try:
                cdp.send_cmd("Page.navigate", {"url": "about:blank"})
                time.sleep(0.15)
                while cdp.recv_msg(0.05) is not None:
                    pass
                nav_id = cdp.send_cmd("Page.navigate", {"url": url, "referrer": "https://vidsrc.win/"})
                deadline = time.monotonic() + per_server_sec
                last_eval = 0.0
                eval_id = -1
                while time.monotonic() < deadline:
                    msg = cdp.recv_msg(0.35)
                    if msg:
                        if msg.get("id") == nav_id and (msg.get("result") or {}).get("errorText"):
                            nav_err = str(msg["result"]["errorText"])
                            break
                        if msg.get("id") == eval_id:
                            val = (((msg.get("result") or {}).get("result") or {}).get("value")) or {}
                            if isinstance(val, dict):
                                ready_state = int(val.get("r", -1))
                                video_w = int(val.get("w", 0))
                        elif msg.get("method") == "Network.requestWillBeSent":
                            req = (msg.get("params") or {}).get("request") or {}
                            ru = str(req.get("url") or "")
                            if MEDIA_URL_RE.search(ru) and not AD_HOST_RE.search(ru):
                                media_req_hdrs[ru] = req.get("headers") or {}
                        elif msg.get("method") == "Network.responseReceived":
                            p = msg.get("params") or {}
                            resp = p.get("response") or {}
                            ru = str(resp.get("url") or "")
                            st = int(resp.get("status") or 0)
                            if p.get("type") == "Document" and not doc_status:
                                doc_status = st
                            if MEDIA_URL_RE.search(ru) and not AD_HOST_RE.search(ru):
                                if 200 <= st < 300:
                                    media_200 = ru
                                    break
                                else:
                                    media_err = st
                    now = time.monotonic()
                    if now - last_eval >= 2.0 and now - t0 >= 2.0:
                        last_eval = now
                        eval_id = cdp.send_cmd(
                            "Runtime.evaluate",
                            {
                                "expression": "(() => { const v = document.querySelector('video'); return {r: v ? v.readyState : -1, w: v ? v.videoWidth : 0}; })()",
                                "returnByValue": True,
                            },
                        )
            except Exception as e:
                nav_err = type(e).__name__

            dt = round(time.monotonic() - t0, 2)
            seg_ok = False
            if media_200:
                try:
                    # Simulate exact MainActivity.java ExoPlayer headers (only Referer/Origin that WebView GET sent)
                    _hdrs = {"User-Agent": EXO_WEB_UA, "Accept": "*/*"}
                    for hk, hv in (media_req_hdrs.get(media_200) or {}).items():
                        if hk.lower() == "referer" and hv:
                            _hdrs["Referer"] = hv
                        elif hk.lower() == "origin" and hv:
                            _hdrs["Origin"] = hv
                    if ".m3u8" in media_200.lower():
                        req1 = urllib.request.Request(media_200, headers=_hdrs)
                        m3u_txt = urllib.request.urlopen(req1, timeout=12).read().decode("utf-8", "replace")
                        m3u_lines = [ln.strip() for ln in m3u_txt.splitlines() if ln.strip() and not ln.strip().startswith("#")]
                        if m3u_lines:
                            nxt = urllib.parse.urljoin(media_200, m3u_lines[0])
                            if ".m3u8" in nxt.lower() or "EXT-X-STREAM-INF" in m3u_txt:
                                req2 = urllib.request.Request(nxt, headers=_hdrs)
                                sub_txt = urllib.request.urlopen(req2, timeout=12).read().decode("utf-8", "replace")
                                sub_lines = [ln.strip() for ln in sub_txt.splitlines() if ln.strip() and not ln.strip().startswith("#")]
                                nxt = urllib.parse.urljoin(nxt, sub_lines[0]) if sub_lines else ""
                            if nxt:
                                req3 = urllib.request.Request(nxt, headers={**_hdrs, "Range": "bytes=0-1023"})
                                with urllib.request.urlopen(req3, timeout=12) as r3:
                                    chunk = r3.read(16)
                                    seg_ok = (200 <= r3.status < 300) and len(chunk) >= 4
                    else:
                        req3 = urllib.request.Request(media_200, headers={**_hdrs, "Range": "bytes=0-1023"})
                        with urllib.request.urlopen(req3, timeout=12) as r3:
                            chunk = r3.read(16)
                            seg_ok = (200 <= r3.status < 300) and len(chunk) >= 4
                except Exception:
                    seg_ok = False
            ok = bool(media_200) and seg_ok and not media_err
            results[sid] = {
                "ok": ok,
                "mode": "chrome_media",
                "status": doc_status or (nav_err or "timeout"),
                "media_ok": bool(media_200),
                "seg_ok": seg_ok,
                "media_err": media_err,
                "ready_state": ready_state,
                "video_w": video_w,
                "sec": dt,
            }
        cdp.close()
        return results
    except Exception:
        return None
    finally:
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        shutil.rmtree(profile_dir, ignore_errors=True)


def fetch_raw(url: str, timeout: int = 12, extra_headers: dict | None = None):
    t0 = time.monotonic()
    headers = {"User-Agent": UA}
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            return resp.status, round(time.monotonic() - t0, 2), body
    except urllib.error.HTTPError as e:
        return e.code, round(time.monotonic() - t0, 2), b""
    except Exception as e:
        return str(type(e).__name__), round(time.monotonic() - t0, 2), b""


def check_catalog(item: tuple[str, str]):
    name, url = item
    status, dt, raw = fetch_raw(url, timeout=15)
    if status != 200:
        return name, {"ok": False, "status": status, "sec": dt}, None
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except Exception as e:
        return name, {"ok": False, "status": f"json:{e}", "sec": dt}, None
    count = 0
    if isinstance(data, dict):
        for k in ("items", "highlights", "series", "movies", "shows", "by_title", "matches", "cats"):
            v = data.get(k)
            if isinstance(v, (list, dict)):
                count = len(v)
                break
        if not count:
            count = len(data)
    elif isinstance(data, list):
        count = len(data)
    return name, {"ok": True, "status": 200, "sec": dt, "count": count}, data


def probe_plus_servers(plus_ar: dict | None, plus_he: dict | None):
    """Probe Plus+ embed servers from live Arabic & Hebrew titles using real headless Chrome
    media-stream verification (catching 503/404/428/FETCHING dead-ends even when HTML is 200).
    """
    test_tv_id = "69557"  # Fauda S1E1 (flagship Netflix Top 1)
    probes = [f"https://panel.greentv.uk/api/v1/vidsrc/play?type=tv&id={test_tv_id}&s=1&e=1&lang=ar"]
    if plus_ar and plus_ar.get("series"):
        tid = plus_ar["series"][0].get("tmdb_id")
        if tid and str(tid) != test_tv_id:
            probes.append(f"https://panel.greentv.uk/api/v1/vidsrc/play?type=tv&id={tid}&s=1&e=1&lang=ar")

    server_urls: dict[str, str] = {
        "vidrock": f"https://vidrock.net/tv/{test_tv_id}/1/1?server=2",
        "vidnest": f"https://vidnest.fun/tv/{test_tv_id}/1/1",
        "vidzee": f"https://player.vidzee.wtf/embed/tv/{test_tv_id}/1/1",
    }
    for purl in probes:
        st, _, raw = fetch_raw(purl, timeout=12)
        if st == 200:
            try:
                d = json.loads(raw.decode("utf-8", "replace"))
                for s in d.get("servers") or []:
                    sid = s.get("id")
                    su = s.get("url")
                    if sid and su and sid not in server_urls:
                        server_urls[sid] = su
            except Exception:
                pass

    results = _probe_plus_real_playback_chrome(server_urls, per_server_sec=9.0)
    if results is None:
        results = {}

        def _probe_one(kv):
            sid, url = kv
            st, dt, body = fetch_raw(url, timeout=10, extra_headers={"Referer": "https://vidsrc.win/"})
            ok = (st == 200 and len(body) > 200)
            return sid, {"ok": ok, "mode": "http_fallback", "status": st, "sec": dt}

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            for sid, info in ex.map(_probe_one, server_urls.items()):
                results[sid] = info

    # Multi-show Netflix Top 10 verification on top healthy direct servers (Fauda already tested; add La Casa & Squid Game)
    healthy = [s for s, info in results.items() if info["ok"]]
    blocked = [s for s, info in results.items() if not info["ok"]]

    def _tv_embed(sid: str, tid: str) -> str:
        if sid == "vidrock":
            return f"https://vidrock.net/tv/{tid}/1/1?server=2"
        if sid == "vidnest":
            return f"https://vidnest.fun/tv/{tid}/1/1"
        if sid == "vidzee":
            return f"https://player.vidzee.wtf/embed/tv/{tid}/1/1"
        if sid == "vidfast":
            return f"https://vidfast.pro/tv/{tid}/1/1?autoPlay=true&server=bravo"
        return ""

    extra_nf_ids = ("71446", "93405")  # La Casa de Papel S1E1, Squid Game S1E1
    extra_probe_urls: dict[str, str] = {}
    for sid in healthy[:3]:
        for tid in extra_nf_ids:
            eu = _tv_embed(sid, tid)
            if eu:
                extra_probe_urls[f"{sid}__{tid}"] = eu
    if extra_probe_urls:
        extra_res = _probe_plus_real_playback_chrome(extra_probe_urls, per_server_sec=8.5) or {}
        for sid in healthy[:3]:
            passes = 1  # Fauda 69557 already passed
            for tid in extra_nf_ids:
                k = f"{sid}__{tid}"
                if extra_res.get(k, {}).get("ok"):
                    passes += 1
            results[sid]["netflix_top_ok"] = passes
            results[sid]["netflix_top_total"] = 1 + len(extra_nf_ids)

    def rank_key(sid: str):
        base = BASE_PLUS_ORDER.index(sid) if sid in BASE_PLUS_ORDER else 50
        penalty = 20 if sid in DEGRADED_PLUS else 0
        err_pen = 10 if (results.get(sid, {}).get("media_err") or 0) >= 400 else 0
        nf_ok = results.get(sid, {}).get("netflix_top_ok", 0)
        nf_tot = results.get(sid, {}).get("netflix_top_total", 1 + len(extra_nf_ids))
        nf_miss = max(0, nf_tot - nf_ok)
        return (penalty + err_pen + nf_miss * 15, base, results.get(sid, {}).get("sec", 9.9))

    priority = [s for s in sorted(healthy, key=rank_key) if s not in WEBVIEW_BLOCKED_PLUS]
    if not priority:
        priority = ["vidfast", "vidrock", "vidnest", "vidzee"]
    for _wb in WEBVIEW_BLOCKED_PLUS:
        if _wb not in blocked:
            blocked.append(_wb)
    return priority, sorted(set(blocked)), results


def probe_btolat_highlights(hl_data: dict | None, prev_dead: set[str] | None = None):
    """Find dead 404 btolat highlight IDs so the TV UI hides broken cards."""
    if not hl_data:
        return [], 0, 0
    prev_dead = prev_dead or set()
    bids = []
    for x in hl_data.get("highlights") or []:
        u = str(x.get("url") or "")
        if u.startswith("btolat:"):
            bids.append(u[7:])
    if not bids:
        return [], 0, 0

    def _check_bid(bid: str):
        st, _, raw = fetch_raw(
            f"https://panel.greentv.uk/api/v1/highlights/btolat_resolve?bid={urllib.parse.quote(bid)}",
            timeout=10,
        )
        # Only mark as dead on explicit 404 / missing stream URL; transient 5xx/timeouts preserve prior state
        if st == 404:
            return bid, "dead"
        if st == 200:
            try:
                d = json.loads(raw.decode("utf-8", "replace"))
                return bid, ("alive" if d.get("url") else "dead")
            except Exception:
                return bid, "dead"
        return bid, "transient"

    dead = []
    alive = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for bid, state in ex.map(_check_bid, bids):
            if state == "dead" or (state == "transient" and bid in prev_dead):
                dead.append(bid)
            else:
                alive += 1
    return sorted(set(dead)), alive, len(bids)


def probe_hebrew_turkish(
    ed_data: dict | None,
    t123_data: dict | None,
    plus_he: dict | None,
    prev_dead_ed: set[str] | None = None,
    prev_dead_t123: set[str] | None = None,
):
    """Gently probe Hebrew Turkish series (ExpressDizi & Turkish123) + Plus+ Hebrew subtitles.
    Marks series as dead only on explicit missing episodes/stream/Hebrew subtitle;
    transient timeouts preserve prior state so healthy shows aren't hidden on brief blips.
    """
    prev_dead_ed = prev_dead_ed or set()
    prev_dead_t123 = prev_dead_t123 or set()

    dead_ed: list[str] = []
    ed_alive = 0
    ed_series = (ed_data or {}).get("series") or []
    # Check up to 35 ExpressDizi series (plus any previously dead slugs to allow auto-restore)
    ed_check = []
    seen_ed = set()
    for s in ed_series:
        sl = str(s.get("slug") or "")
        if not sl or sl in seen_ed:
            continue
        if len(ed_check) < 35 or sl in prev_dead_ed:
            ed_check.append(sl)
            seen_ed.add(sl)

    def _chk_ed(slug: str):
        st, _, raw = fetch_raw(
            f"https://panel.greentv.uk/api/v1/expressdizi/series/{urllib.parse.quote(slug)}",
            timeout=12,
        )
        if st != 200:
            return slug, ("dead" if st == 404 else "transient")
        try:
            eps = (json.loads(raw.decode("utf-8", "replace")).get("episodes") or [])
        except Exception:
            return slug, "transient"
        if not eps:
            return slug, "dead"
        ep_u = str(eps[0].get("url") or "")
        st2, _, raw2 = fetch_raw(
            f"https://panel.greentv.uk/api/v1/expressdizi/play?url={urllib.parse.quote(ep_u)}&lang=he",
            timeout=14,
        )
        if st2 != 200:
            return slug, ("dead" if st2 == 404 else "transient")
        try:
            pl = json.loads(raw2.decode("utf-8", "replace"))
            ok = bool(pl.get("url")) and bool(pl.get("sub_he"))
            return slug, ("alive" if ok else "dead")
        except Exception:
            return slug, "transient"

    if ed_check:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            for sl, state in ex.map(_chk_ed, ed_check):
                if state == "dead" or (state == "transient" and sl in prev_dead_ed):
                    dead_ed.append(sl)
                else:
                    ed_alive += 1

    dead_t123: list[str] = []
    t123_alive = 0
    t123_series = (t123_data or {}).get("series") or []
    t123_check = []
    seen_t = set()
    for s in t123_series:
        sl = str(s.get("slug") or "")
        if not sl or sl in seen_t:
            continue
        if len(t123_check) < 35 or sl in prev_dead_t123:
            t123_check.append(sl)
            seen_t.add(sl)

    def _chk_t123(slug: str):
        st, _, raw = fetch_raw(
            f"https://panel.greentv.uk/api/v1/turkish123/series/{urllib.parse.quote(slug)}",
            timeout=12,
        )
        if st != 200:
            return slug, ("dead" if st == 404 else "transient")
        try:
            eps = (json.loads(raw.decode("utf-8", "replace")).get("episodes") or [])
        except Exception:
            return slug, "transient"
        if not eps:
            return slug, "dead"
        ep_u = str(eps[0].get("url") or "")
        if ep_u.startswith("t123:"):
            ep_u = ep_u[5:]
        st2, _, raw2 = fetch_raw(
            f"https://panel.greentv.uk/api/v1/turkish123/play?url={urllib.parse.quote(ep_u)}",
            timeout=14,
        )
        if st2 != 200:
            return slug, ("dead" if st2 == 404 else "transient")
        try:
            pl = json.loads(raw2.decode("utf-8", "replace"))
            ok = bool(pl.get("url") or pl.get("yt_vid")) and bool(pl.get("sub_he"))
            return slug, ("alive" if ok else "dead")
        except Exception:
            return slug, "transient"

    if t123_check:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            for sl, state in ex.map(_chk_t123, t123_check):
                if state == "dead" or (state == "transient" and sl in prev_dead_t123):
                    dead_t123.append(sl)
                else:
                    t123_alive += 1

    # Verify Plus+ Hebrew subtitle endpoint returns real VTT cues
    plus_he_sub_ok = False
    for s in ((plus_he or {}).get("series") or [])[:3]:
        tid = s.get("tmdb_id")
        if not tid:
            continue
        st, _, raw = fetch_raw(
            f"https://panel.greentv.uk/api/v1/vidsrc/play?type=tv&id={tid}&s=1&e=1&lang=he",
            timeout=12,
        )
        if st == 200:
            try:
                sub_u = str(json.loads(raw.decode("utf-8", "replace")).get("sub_vtt") or "")
                if sub_u:
                    sst, _, sraw = fetch_raw(sub_u, timeout=12)
                    if sst == 200 and b"-->" in sraw:
                        plus_he_sub_ok = True
                        break
            except Exception:
                pass

    return {
        "dead_ed_slugs": sorted(set(dead_ed)),
        "dead_t123_slugs": sorted(set(dead_t123)),
        "hebrew_health": {
            "expressdizi_checked": len(ed_check),
            "expressdizi_alive": ed_alive,
            "expressdizi_dead": len(dead_ed),
            "turkish123_checked": len(t123_check),
            "turkish123_alive": t123_alive,
            "turkish123_dead": len(dead_t123),
            "plus_he_sub_ok": plus_he_sub_ok,
        },
    }


def probe_youtube_videos(
    ipfl_data: dict | None,
    hl_data: dict | None,
    heb_series: dict | None,
    heb_movies: dict | None,
    prev_dead_yt: set[str] | None = None,
    dubbed_data: dict | None = None,
):
    """Probe all YouTube video IDs (yt:...) across IPFL / ליגת העל, Highlights, Hebrew VOD, and Dubbed Movies.
    Only marks dead on explicit 404/401/403 (deleted/private/embed-blocked); transient errors
    preserve prior state; videos returning 200 are restored automatically.
    """
    prev_dead_yt = prev_dead_yt or set()
    vids: set[str] = set()

    def _collect(obj):
        if isinstance(obj, dict):
            u = str(obj.get("url") or obj.get("u") or "")
            if u.startswith("yt:"):
                vid = u[3:].split("#", 1)[0].split("?", 1)[0].strip()
                if vid:
                    vids.add(vid)
            for k in ("items", "highlights", "episodes", "series", "movies"):
                v = obj.get(k)
                if isinstance(v, list):
                    for it in v:
                        _collect(it)
        elif isinstance(obj, list):
            for it in obj:
                _collect(it)

    for src in (ipfl_data, hl_data, heb_series, heb_movies, dubbed_data):
        if src:
            _collect(src)

    if not vids:
        return [], 0, 0

    def _check_yt(vid: str):
        u = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={urllib.parse.quote(vid)}&format=json"
        st, _, _ = fetch_raw(u, timeout=8)
        if st == 200:
            return vid, "alive"
        if st in (401, 403, 404):
            return vid, "dead"
        return vid, "transient"

    dead = []
    alive = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        for vid, state in ex.map(_check_yt, sorted(vids)):
            if state == "dead" or (state == "transient" and vid in prev_dead_yt):
                dead.append(vid)
            else:
                alive += 1
    return sorted(set(dead)), alive, len(vids)


def probe_direct_vod_urls(
    heb_movies: dict | None,
    heb_series: dict | None,
    prev_dead_urls: set[str] | None = None,
):
    """Probe direct HTTP/HLS stream URLs in Hebrew Movies & Series (up to 40 + previously dead).
    Marks dead only on explicit 404/410; transient errors preserve prior state; auto-restores on 200/206.
    """
    prev_dead_urls = prev_dead_urls or set()
    urls: list[str] = []
    seen: set[str] = set()
    for src in (heb_movies, heb_series):
        for it in ((src or {}).get("items") or []):
            u = str(it.get("url") or "").strip()
            if u.startswith("http://") or u.startswith("https://"):
                if u not in seen and (len(urls) < 40 or u in prev_dead_urls):
                    seen.add(u)
                    urls.append(u)
    if not urls:
        return [], 0, 0

    def _chk_url(u: str):
        req = urllib.request.Request(u, headers={"User-Agent": UA, "Range": "bytes=0-1"})
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                return u, ("alive" if 200 <= r.status < 400 else "transient")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return u, "dead"
            return u, ("alive" if e.code in (206, 405, 416) else "transient")
        except Exception:
            return u, "transient"

    dead = []
    alive = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for u, state in ex.map(_chk_url, urls):
            if state == "dead" or (state == "transient" and u in prev_dead_urls):
                dead.append(u)
            else:
                alive += 1
    return sorted(set(dead)), alive, len(urls)


def probe_plus_movie_and_ar_sub(plus_priority: list[str]):
    """Verify Plus+ movie playback on the #1 ranked server via headless Chrome + Arabic VTT subtitles."""
    movie_ok = False
    top_srv = plus_priority[0] if plus_priority else "vidrock"
    movie_urls = {
        "vidrock": "https://vidrock.net/movie/1022789?server=2",
        "vidnest": "https://vidnest.fun/movie/1022789",
        "vidzee": "https://player.vidzee.wtf/embed/movie/1022789",
        "vidfast": "https://vidfast.pro/movie/1022789?autoPlay=true&server=bravo",
        "vidsrcsu": "https://vidsrc.su/embed/movie/1022789?autoplay=1",
    }
    for cand in (plus_priority[:2] or [top_srv]):
        if cand in movie_urls:
            res = _probe_plus_real_playback_chrome({cand: movie_urls[cand]}, per_server_sec=11.0)
            if res and res.get(cand, {}).get("ok"):
                movie_ok = True
                top_srv = cand
                break

    plus_ar_sub_ok = False
    st, _, raw = fetch_raw(
        "https://panel.greentv.uk/api/v1/vidsrc/play?type=tv&id=69557&s=1&e=1&lang=ar",
        timeout=12,
    )
    if st == 200:
        try:
            sub_u = str(json.loads(raw.decode("utf-8", "replace")).get("sub_vtt") or "")
            if sub_u:
                sst, _, sraw = fetch_raw(sub_u, timeout=12)
                if sst == 200 and b"-->" in sraw:
                    plus_ar_sub_ok = True
        except Exception:
            pass
    return {"plus_movie_ok": movie_ok, "plus_movie_server": top_srv, "plus_ar_sub_ok": plus_ar_sub_ok}


def probe_plus_hub_shows(repo_root: str) -> dict:
    """Verify every Plus+ (vidsrc) show in programs/wrestling/f1 catalogs using Chrome CDP.
    Auto-hides shows that 404 or hang on FETCHING/LOADING, and auto-restores them once working."""
    hub_files = [
        os.path.join(repo_root, "programs", "catalog.json"),
        os.path.join(repo_root, "wrestling", "catalog.json"),
        os.path.join(repo_root, "f1", "catalog.json"),
        os.path.join(repo_root, "vod", "bilibili_catalog.json"),
    ]
    tids: list[tuple[int, str]] = []
    seen: set[tuple[int, str]] = set()
    loaded: dict[str, dict] = {}
    for fp in hub_files:
        if not os.path.exists(fp):
            continue
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)
            loaded[fp] = data
            for sh in data.get("shows") or []:
                if sh.get("source") == "vidsrc" and sh.get("tmdb_id"):
                    key = (int(sh["tmdb_id"]), "tv")
                    if key not in seen:
                        seen.add(key)
                        tids.append(key)
            for it in data.get("items") or []:
                if it.get("t"):
                    kind = "movie" if it.get("k") == "movie" else "tv"
                    key = (int(it["t"]), kind)
                    if key not in seen:
                        seen.add(key)
                        tids.append(key)
        except Exception:
            continue

    if not tids:
        return {"plus_hub_alive": 0, "plus_hub_total": 0, "hidden_plus_tmdb_ids": []}

    chrome = _find_chrome_bin()
    if not chrome:
        return {"plus_hub_alive": len(tids), "plus_hub_total": len(tids), "hidden_plus_tmdb_ids": []}

    alive_set: set[int] = set()
    dead_list: list[int] = []

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    ud = tempfile.mkdtemp(prefix="tvg_hub_")
    proc = subprocess.Popen(
        [
            chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
            "--autoplay-policy=no-user-gesture-required", f"--user-agent={EXO_WEB_UA}",
            f"--remote-debugging-port={port}", f"--user-data-dir={ud}", "about:blank",
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        ws_url = None
        for _ in range(30):
            try:
                tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1.5).read())
                for t in tabs:
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        ws_url = t["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
            except Exception:
                time.sleep(0.2)
        if not ws_url:
            return {"plus_hub_alive": len(tids), "plus_hub_total": len(tids), "hidden_plus_tmdb_ids": []}

        cdp = _MiniCDP(ws_url, timeout=4.0)
        cdp.send_cmd("Page.enable")
        cdp.send_cmd("Runtime.enable")
        js_expr = (
            "(() => { const v = document.querySelector('video'); "
            "const txt = (document.body ? document.body.innerText : '').trim().replace(/\\s+/g,' ').slice(0,140); "
            "return {rs: v ? v.readyState : -1, dur: v ? Math.round(v.duration||0) : 0, txt}; })()"
        )
        for tid, kind in tids:
            ok = False
            try:
                p_url = (
                    f"https://vidfast.pro/movie/{tid}?autoPlay=true&title=false&poster=false"
                    if kind == "movie"
                    else f"https://vidfast.pro/tv/{tid}/1/1?autoPlay=true&title=false&poster=false"
                )
                cdp.send_cmd("Page.navigate", {"url": p_url})
                deadline = time.monotonic() + 9.0
                time.sleep(3.5)
                while time.monotonic() < deadline:
                    rid = cdp.send_cmd("Runtime.evaluate", {"expression": js_expr, "returnByValue": True})
                    val = None
                    w0 = time.monotonic()
                    while time.monotonic() - w0 < 2.0:
                        m = cdp.recv_msg(0.3)
                        if m and m.get("id") == rid:
                            val = m.get("result", {}).get("result", {}).get("value")
                            break
                    if val:
                        u_txt = (val.get("txt") or "").upper()
                        if "404" in u_txt or "OOPS" in u_txt or "SOMETHING WENT WRONG" in u_txt or "NOT FOUND" in u_txt:
                            ok = False
                            break
                        if val.get("dur", 0) > 60:
                            ok = True
                            break
                    time.sleep(0.7)
            except Exception:
                ok = False
            if ok:
                alive_set.add(tid)
            else:
                dead_list.append(tid)
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=4)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        shutil.rmtree(ud, ignore_errors=True)

    dead_set = set(dead_list)
    for fp, data in loaded.items():
        changed = False
        for sh in data.get("shows") or []:
            if sh.get("source") == "vidsrc" and sh.get("tmdb_id"):
                tid = int(sh["tmdb_id"])
                want_hide = tid in dead_set
                cur_hide = bool(sh.get("hidden"))
                if want_hide != cur_hide:
                    if want_hide:
                        sh["hidden"] = True
                    else:
                        sh.pop("hidden", None)
                    changed = True
        for it in data.get("items") or []:
            if it.get("t"):
                tid = int(it["t"])
                want_hide = tid in dead_set
                cur_hide = bool(it.get("hidden"))
                if want_hide != cur_hide:
                    if want_hide:
                        it["hidden"] = True
                    else:
                        it.pop("hidden", None)
                    changed = True
        if changed:
            with open(fp, "w", encoding="utf-8") as f:
                if fp.endswith("bilibili_catalog.json"):
                    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
                else:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                    f.write("\n")

    print(f"[plus-hub] {len(alive_set)}/{len(tids)} alive, hidden {len(dead_list)}: {dead_list}")
    return {
        "plus_hub_alive": len(alive_set),
        "plus_hub_total": len(tids),
        "hidden_plus_tmdb_ids": sorted(dead_list),
    }


def probe_sources_vod(repo_root: str) -> list[str]:
    """Sample every source in vod/sources.json:
    - For json: series sources, verify at least 1 of 5 sampled series has episodes > 0.
    - For direct panel.greentv.uk movie sources, verify at least 1 of 5 sampled URLs returns 200/206/302.
    Returns URL prefixes of completely dead sources (auto-restored once working again).
    """
    src_path = os.path.join(repo_root, "vod", "sources.json")
    if not os.path.exists(src_path):
        return []
    try:
        with open(src_path, "r", encoding="utf-8") as f:
            sources = json.load(f)
    except Exception:
        return []
    dead_prefixes: list[str] = []
    seen_pref: set[str] = set()
    for s in sources:
        cu = str(s.get("catUrl") or "").strip()
        if not cu:
            continue
        try:
            st, _, raw = fetch_raw(cu, timeout=12)
            if st != 200:
                continue
            d = json.loads(raw.decode("utf-8", "replace"))
            items = d if isinstance(d, list) else (d.get("items") or d.get("series") or d.get("movies") or [])
            if not items:
                continue
            sample = items[:5]
            u0 = str(sample[0].get("url") or "").strip()
            if u0.startswith("json:") and "/" in u0[5:]:
                pref = u0[: u0.rfind("/") + 1]
                if pref in seen_pref:
                    continue
                seen_pref.add(pref)
                alive = 0
                for it in sample:
                    eu = str(it.get("url") or "").strip()
                    if not eu.startswith("json:"):
                        continue
                    est, _, eraw = fetch_raw(eu[5:], timeout=8)
                    if est == 200:
                        try:
                            ed = json.loads(eraw.decode("utf-8", "replace"))
                            if len(ed.get("episodes") or []) > 0:
                                alive += 1
                                break
                        except Exception:
                            pass
                if alive == 0:
                    dead_prefixes.append(pref)
            elif u0.startswith("https://panel.greentv.uk/api/v1/vod/") and u0.endswith(".mp4"):
                pref = u0[: u0.rfind("/") + 1]
                if pref in seen_pref:
                    continue
                seen_pref.add(pref)
                alive = 0
                for it in sample:
                    mu = str(it.get("url") or "").strip()
                    if not mu.startswith("http"):
                        continue
                    req = urllib.request.Request(mu, headers={"User-Agent": UA, "Range": "bytes=0-1"})
                    try:
                        with urllib.request.urlopen(req, timeout=8) as r:
                            if 200 <= r.status < 400:
                                alive += 1
                                break
                    except urllib.error.HTTPError as e:
                        if e.code in (206, 301, 302, 416):
                            alive += 1
                            break
                    except Exception:
                        pass
                if alive == 0:
                    dead_prefixes.append(pref)
        except Exception:
            continue
    return sorted(set(dead_prefixes))


def probe_ahwak_catalog(repo_root: str) -> tuple[list[str], int, int]:
    """Check every movie and series in vod/ahwak_catalog.json and return dead IDs (auto-restored when alive)."""
    cat_path = os.path.join(repo_root, "vod", "ahwak_catalog.json")
    if not os.path.isfile(cat_path):
        return [], 0, 0
    try:
        with open(cat_path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return [], 0, 0

    DEAD_HOSTS = ("vk.com", "my.mail.ru")
    DEAD_KW = (
        "file was deleted", "file not found", "no longer available",
        "video has been removed", "video_removed", "vp_video_stub",
        "404 not found", "not_found", "access denied",
        "this video not found", "video not found", "media not found",
        "file is no longer available", "has been deleted", "copyright infringement",
    )
    MEDIA_KW = (".m3u8", ".mp4", "data-options", "sources:", "jwplayer", "videojs", "player.")

    def _split_candidates(raw_u: str) -> list[str]:
        s = str(raw_u or "").strip()
        if s.startswith("plus:"):
            s = s[5:]
        out = []
        if "#fb=" in s:
            main_u, fb_part = s.split("#fb=", 1)
            out.append(main_u.split("#", 1)[0])
            fb_u = urllib.parse.unquote(fb_part.split("#", 1)[0])
            if fb_u.startswith("http"):
                out.append(fb_u)
        else:
            out.append(s.split("#", 1)[0])
        return [u for u in out if u.startswith("http")]

    def _url_alive(u: str) -> bool:
        try:
            host = urllib.parse.urlparse(u).netloc.lower()
        except Exception:
            return False
        if any(host == dh or host.endswith("." + dh) for dh in DEAD_HOSTS):
            return False
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=8) as r:
                if r.status != 200:
                    return False
                body = r.read(65536).decode("utf-8", "ignore").lower()
                if any(k in body for k in DEAD_KW):
                    return False
                if not any(k in body for k in MEDIA_KW):
                    return False
                return True
        except Exception:
            return False

    def _check_item(item: tuple[str, list[str]]) -> tuple[str, bool]:
        item_id, urls = item
        for u in urls:
            if _url_alive(u):
                return item_id, True
        return item_id, False

    tasks: list[tuple[str, list[str]]] = []
    for m in (data.get("movies") or []):
        mid = str(m.get("id") or "").strip()
        if mid:
            tasks.append((mid, _split_candidates(m.get("u") or "")))
    for s in (data.get("series") or []):
        sid = str(s.get("id") or "").strip()
        eps = s.get("eps") or []
        if sid and eps:
            # Check first 2 episodes (if at least 1 is alive, series is alive)
            cand: list[str] = []
            for ep in eps[:2]:
                cand.extend(_split_candidates(ep.get("u") or ""))
            tasks.append((sid, cand))

    # Also check plus: items inside vod/dubbed_movies.json (e.g. ahwak_* dubbed movies)
    dub_path = os.path.join(repo_root, "vod", "dubbed_movies.json")
    if os.path.isfile(dub_path):
        try:
            with open(dub_path, encoding="utf-8") as f:
                dd = json.load(f)
            for it in (dd.get("items") or []):
                u = str(it.get("u") or "")
                iid = str(it.get("id") or "").strip()
                if iid and u.startswith("plus:"):
                    tasks.append((iid, _split_candidates(u)))
        except Exception:
            pass

    if not tasks:
        return [], 0, 0

    dead: list[str] = []
    alive = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=24) as ex:
        for item_id, ok in ex.map(_check_item, tasks):
            if ok:
                alive += 1
            else:
                dead.append(item_id)
    return sorted(set(dead)), alive, len(tasks)


def main():
    t0 = time.monotonic()
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = os.path.join(repo_root, "tvgreen", "health.json")
    prev_dead: set[str] = set()
    prev_dead_ed: set[str] = set()
    prev_dead_t123: set[str] = set()
    prev_dead_yt: set[str] = set()
    prev_dead_urls: set[str] = set()
    prev_h: dict = {}
    try:
        with open(out_path, encoding="utf-8") as f:
            prev_h = json.load(f)
            prev_dead = set(str(x) for x in (prev_h.get("dead_btolat_ids") or []))
            prev_dead_ed = set(str(x) for x in (prev_h.get("dead_ed_slugs") or []))
            prev_dead_t123 = set(str(x) for x in (prev_h.get("dead_t123_slugs") or []))
            prev_dead_yt = set(str(x) for x in (prev_h.get("dead_yt_ids") or []))
            prev_dead_urls = set(str(x) for x in (prev_h.get("dead_vod_urls") or []))
    except Exception:
        pass
    checks: dict[str, dict] = {}
    payloads: dict[str, dict] = {}

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for name, info, data in ex.map(check_catalog, CATALOG_CHECKS):
            checks[name] = info
            if data is not None:
                payloads[name] = data

    plus_priority, plus_blocked, plus_checks = probe_plus_servers(
        payloads.get("plus_ar"), payloads.get("plus_he")
    )
    plus_extra = probe_plus_movie_and_ar_sub(plus_priority)
    dead_btolat, btolat_alive, btolat_total = probe_btolat_highlights(payloads.get("highlights"), prev_dead)
    dead_yt, yt_alive, yt_total = probe_youtube_videos(
        payloads.get("ipfl_highlights"),
        payloads.get("highlights"),
        payloads.get("hebrew_series"),
        payloads.get("hebrew_movies"),
        prev_dead_yt,
        dubbed_data=payloads.get("dubbed_movies"),
    )
    dead_vod_urls, vod_url_alive, vod_url_total = probe_direct_vod_urls(
        payloads.get("hebrew_movies"),
        payloads.get("hebrew_series"),
        prev_dead_urls,
    )
    heb_info = probe_hebrew_turkish(
        payloads.get("expressdizi"),
        payloads.get("turkish123"),
        payloads.get("plus_he"),
        prev_dead_ed,
        prev_dead_t123,
    )
    hub_info = probe_plus_hub_shows(repo_root)
    dead_vod_prefixes = probe_sources_vod(repo_root)
    dead_ahwak, ahwak_alive, ahwak_total = probe_ahwak_catalog(repo_root)

    ok_cnt = sum(1 for v in checks.values() if v.get("ok"))
    fail_cnt = len(checks) - ok_cnt

    out = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.monotonic() - t0, 2),
        "summary": {
            "catalogs_ok": ok_cnt,
            "catalogs_fail": fail_cnt,
            "btolat_alive": btolat_alive,
            "btolat_total": btolat_total,
            "btolat_dead_filtered": len(dead_btolat),
            "yt_alive": yt_alive,
            "yt_total": yt_total,
            "yt_dead_filtered": len(dead_yt),
            "direct_vod_alive": vod_url_alive,
            "direct_vod_total": vod_url_total,
            "direct_vod_dead_filtered": len(dead_vod_urls),
            "plus_hub_alive": hub_info["plus_hub_alive"],
            "plus_hub_total": hub_info["plus_hub_total"],
            **plus_extra,
        },
        "plus_priority": plus_priority,
        "plus_blocked": plus_blocked,
        "plus_servers": plus_checks,
        "hidden_plus_tmdb_ids": hub_info["hidden_plus_tmdb_ids"],
        "dead_btolat_ids": dead_btolat,
        "dead_yt_ids": dead_yt,
        "dead_vod_urls": dead_vod_urls,
        "dead_vod_prefixes": dead_vod_prefixes,
        "dead_ahwak_ids": dead_ahwak,
        "dead_ed_slugs": heb_info["dead_ed_slugs"],
        "dead_t123_slugs": heb_info["dead_t123_slugs"],
        "hebrew_health": heb_info["hebrew_health"],
        "checks": checks,
    }
    for _keep_k in ("dead_tmdb_ids", "netflix_audit", "platforms_audit", "hebrew_audit"):
        if _keep_k in prev_h:
            out[_keep_k] = prev_h[_keep_k]

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")

    # Sync VIP Telegram Cloud HLS metadata catalog from LB-1 into GitHub (vod/vip_telegram.json, zero plain stream URLs)
    try:
        st_tg, _, raw_tg = fetch_raw("https://edge1.greentv.uk/vip/catalog.json", timeout=15)
        if st_tg == 200 and raw_tg:
            tg_data = json.loads(raw_tg.decode("utf-8", "replace"))
            if isinstance(tg_data, dict) and isinstance(tg_data.get("items"), list):
                vip_path = os.path.join(repo_root, "vod", "vip_telegram.json")
                with open(vip_path, "w", encoding="utf-8") as vf:
                    json.dump(tg_data, vf, ensure_ascii=False, indent=2)
                    vf.write("\n")
    except Exception:
        pass

    print(
        f"Health monitor done in {out['elapsed_sec']}s: "
        f"catalogs {ok_cnt}/{len(checks)} OK, "
        f"plus_priority={plus_priority}, plus_blocked={plus_blocked}, "
        f"movie_ok={plus_extra['plus_movie_ok']}, ar_sub={plus_extra['plus_ar_sub_ok']}, "
        f"yt {yt_alive}/{yt_total} alive ({len(dead_yt)} dead), "
        f"btolat {btolat_alive}/{btolat_total} alive ({len(dead_btolat)} dead)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
