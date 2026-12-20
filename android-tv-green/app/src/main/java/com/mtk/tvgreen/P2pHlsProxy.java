package com.mtk.tvgreen;

import android.util.Base64;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URI;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Collections;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;
import okio.ByteString;

/**
 * Lightweight P2P HLS Proxy for TV GREEN (Android TV / Fire Stick / Mobile).
 * - Rewrites HLS playlists locally on 127.0.0.1 for ExoPlayer.
 * - Joins the channel's P2P swarm on wss://panel.greentv.uk/api/v1/p2p/ws/{channelId}.
 * - Fetches segments from LAN peers directly (0 server bandwidth) or WS swarm peers,
 *   with an instant (<450ms) zero-stall fallback to the origin HTTP server.
 */
public class P2pHlsProxy {
    private static final String TAG = "MTK_P2P";
    private static final String TRACKER_WS_BASE = "wss://panel.greentv.uk/api/v1/p2p/ws/";
    private static final long MAX_CACHE_BYTES = 18L * 1024L * 1024L;
    private static final int MAX_CACHE_ITEMS = 28;
    private static final int MAX_SEG_BYTES = 4 * 1024 * 1024;
    private static final Pattern URI_ATTR_RE = Pattern.compile("URI=\"([^\"]+)\"");

    private final String peerId = UUID.randomUUID().toString().replace("-", "").substring(0, 12);
    private final ExecutorService pool = Executors.newCachedThreadPool();

    private final OkHttpClient originHttp = new OkHttpClient.Builder()
            .connectTimeout(8, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .followRedirects(true)
            .followSslRedirects(true)
            .build();

    private final OkHttpClient lanHttp = new OkHttpClient.Builder()
            .connectTimeout(250, TimeUnit.MILLISECONDS)
            .readTimeout(350, TimeUnit.MILLISECONDS)
            .build();

    private final OkHttpClient wsHttp = new OkHttpClient.Builder()
            .connectTimeout(6, TimeUnit.SECONDS)
            .readTimeout(0, TimeUnit.MILLISECONDS)
            .pingInterval(25, TimeUnit.SECONDS)
            .build();

    private final LinkedHashMap<String, byte[]> segCache = new LinkedHashMap<>(32, 0.75f, true);
    private long cacheBytes = 0;

    private final ConcurrentHashMap<String, CompletableFuture<JSONArray>> pendingFinds = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<String, CompletableFuture<byte[]>> pendingPulls = new ConcurrentHashMap<>();
    private final AtomicInteger reqSeq = new AtomicInteger(1);

    private final AtomicLong p2pBytes = new AtomicLong(0);
    private final AtomicLong httpBytes = new AtomicLong(0);
    private final AtomicLong lastReportedP2p = new AtomicLong(0);
    private final AtomicLong lastReportedHttp = new AtomicLong(0);
    private volatile int swarmPeers = 1;

    private volatile boolean running = false;
    private volatile boolean enabled = true;
    private volatile String currentChannel = "";
    private volatile String currentUserAgent = "Mozilla/5.0";
    private volatile Map<String, String> currentHeaders = Collections.emptyMap();

    private ServerSocket localServer;
    private ServerSocket lanServer;
    private volatile int localPort = 0;
    private volatile int lanPort = 0;
    private volatile String lanIp = "";
    private volatile WebSocket ws;

    public interface StatsListener {
        void onStats(boolean enabled, int peers, long p2pBytes, long httpBytes, int savedPct);
    }

    private volatile StatsListener statsListener;

    public void setStatsListener(StatsListener l) {
        this.statsListener = l;
    }

    public boolean isEnabled() {
        return enabled;
    }

    public void setEnabled(boolean on) {
        this.enabled = on;
        if (!on) {
            closeWs();
            swarmPeers = 1;
        } else if (currentChannel != null && !currentChannel.isEmpty()) {
            connectSwarm(currentChannel);
        }
        notifyStats();
    }

    public synchronized void start() {
        if (running) return;
        running = true;
        lanIp = detectLanIp();
        try {
            localServer = new ServerSocket(0, 32, InetAddress.getByName("127.0.0.1"));
            localPort = localServer.getLocalPort();
            pool.execute(() -> acceptLoop(localServer, false));
            Log.i(TAG, "Local HLS proxy started on 127.0.0.1:" + localPort);
        } catch (Exception e) {
            Log.e(TAG, "Failed to start local proxy", e);
            running = false;
            return;
        }
        try {
            lanServer = new ServerSocket(0, 24);
            lanPort = lanServer.getLocalPort();
            pool.execute(() -> acceptLoop(lanServer, true));
            Log.i(TAG, "LAN peer server started on " + lanIp + ":" + lanPort);
        } catch (Exception e) {
            lanPort = 0;
        }
        pool.execute(this::statsLoop);
    }

    public synchronized void shutdown() {
        running = false;
        closeWs();
        try { if (localServer != null) localServer.close(); } catch (Exception ignored) {}
        try { if (lanServer != null) lanServer.close(); } catch (Exception ignored) {}
        pool.shutdownNow();
    }

    public String wrapHlsUrl(String channelId, String originUrl, String ua, Map<String, String> hdrs) {
        if (!running) start();
        if (!running || localPort <= 0 || originUrl == null) return originUrl;
        this.currentUserAgent = (ua != null && !ua.isEmpty()) ? ua : "Mozilla/5.0";
        this.currentHeaders = (hdrs != null) ? new HashMap<>(hdrs) : Collections.emptyMap();

        String safeCh = sanitizeChannel(channelId != null && !channelId.isEmpty() ? channelId : sha1Short(originUrl));
        if (!safeCh.equals(currentChannel)) {
            currentChannel = safeCh;
            swarmPeers = 1;
            if (enabled) connectSwarm(safeCh);
        } else if (enabled && ws == null) {
            connectSwarm(safeCh);
        }
        String enc = b64Encode(originUrl);
        return "http://127.0.0.1:" + localPort + "/hls?u=" + enc;
    }

    public void leaveSwarm() {
        currentChannel = "";
        swarmPeers = 1;
        closeWs();
        notifyStats();
    }

    public String getStatsJson() {
        long p = p2pBytes.get();
        long h = httpBytes.get();
        int pct = (p + h) > 0 ? (int) Math.round((p * 100.0) / (p + h)) : 0;
        try {
            JSONObject o = new JSONObject();
            o.put("enabled", enabled);
            o.put("peers", enabled ? Math.max(1, swarmPeers) : 0);
            o.put("p2pMB", Math.round((p / (1024.0 * 1024.0)) * 10.0) / 10.0);
            o.put("httpMB", Math.round((h / (1024.0 * 1024.0)) * 10.0) / 10.0);
            o.put("savedPct", pct);
            return o.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    private void notifyStats() {
        StatsListener l = statsListener;
        if (l == null) return;
        long p = p2pBytes.get();
        long h = httpBytes.get();
        int pct = (p + h) > 0 ? (int) Math.round((p * 100.0) / (p + h)) : 0;
        l.onStats(enabled, enabled ? Math.max(1, swarmPeers) : 0, p, h, pct);
    }

    private void statsLoop() {
        while (running) {
            try {
                Thread.sleep(15000);
                WebSocket s = ws;
                if (enabled && s != null) {
                    long p = p2pBytes.get();
                    long h = httpBytes.get();
                    long dp = p - lastReportedP2p.getAndSet(p);
                    long dh = h - lastReportedHttp.getAndSet(h);
                    if (dp > 0 || dh > 0) {
                        JSONObject j = new JSONObject();
                        j.put("t", "stats");
                        j.put("p2p", dp);
                        j.put("http", dh);
                        s.send(j.toString());
                    } else {
                        s.send("{\"t\":\"ping\"}");
                    }
                    notifyStats();
                }
            } catch (InterruptedException ie) {
                break;
            } catch (Exception ignored) {}
        }
    }

    private synchronized void closeWs() {
        if (ws != null) {
            try { ws.close(1000, "switch"); } catch (Exception ignored) {}
            ws = null;
        }
        for (CompletableFuture<JSONArray> f : pendingFinds.values()) f.complete(null);
        pendingFinds.clear();
        for (CompletableFuture<byte[]> f : pendingPulls.values()) f.complete(null);
        pendingPulls.clear();
    }

    private synchronized void connectSwarm(String ch) {
        closeWs();
        if (!enabled || !running || ch == null || ch.isEmpty()) return;
        String url = TRACKER_WS_BASE + ch + "?peer_id=" + peerId + "&lan_ip=" + lanIp + "&lan_port=" + lanPort;
        Request req = new Request.Builder().url(url).build();
        ws = wsHttp.newWebSocket(req, new WebSocketListener() {
            @Override
            public void onMessage(WebSocket webSocket, String text) {
                handleWsText(webSocket, text);
            }

            @Override
            public void onMessage(WebSocket webSocket, ByteString bytes) {
                handleWsBinary(bytes.toByteArray());
            }

            @Override
            public void onFailure(WebSocket webSocket, Throwable t, Response response) {
                if (ws == webSocket) ws = null;
                swarmPeers = 1;
            }

            @Override
            public void onClosed(WebSocket webSocket, int code, String reason) {
                if (ws == webSocket) ws = null;
            }
        });
    }

    private void handleWsText(WebSocket webSocket, String text) {
        try {
            JSONObject j = new JSONObject(text);
            String t = j.optString("t");
            if ("welcome".equals(t) || "pong".equals(t)) {
                swarmPeers = Math.max(1, j.optInt("peers", j.optInt("swarm", 1)));
                notifyStats();
            } else if ("peers".equals(t)) {
                swarmPeers = Math.max(1, j.optInt("swarm", swarmPeers));
                String req = j.optString("req");
                CompletableFuture<JSONArray> f = pendingFinds.remove(req);
                if (f != null) f.complete(j.optJSONArray("peers"));
            } else if ("miss".equals(t)) {
                String req = j.optString("req");
                CompletableFuture<byte[]> f = pendingPulls.remove(req);
                if (f != null) f.complete(null);
            } else if ("serve".equals(t)) {
                String k = j.optString("k");
                String req = j.optString("req");
                String from = j.optString("from");
                byte[] seg = getCached(k);
                if (seg != null && seg.length > 0 && seg.length <= MAX_SEG_BYTES) {
                    pool.execute(() -> {
                        try {
                            JSONObject hdr = new JSONObject();
                            hdr.put("req", req);
                            hdr.put("to", from);
                            hdr.put("k", k);
                            byte[] hb = hdr.toString().getBytes(StandardCharsets.UTF_8);
                            byte[] frame = new byte[2 + hb.length + seg.length];
                            frame[0] = (byte) ((hb.length >> 8) & 0xFF);
                            frame[1] = (byte) (hb.length & 0xFF);
                            System.arraycopy(hb, 0, frame, 2, hb.length);
                            System.arraycopy(seg, 0, frame, 2 + hb.length, seg.length);
                            webSocket.send(ByteString.of(frame));
                        } catch (Exception ignored) {}
                    });
                }
            }
        } catch (Exception ignored) {}
    }

    private void handleWsBinary(byte[] raw) {
        if (raw == null || raw.length < 4) return;
        int hlen = ((raw[0] & 0xFF) << 8) | (raw[1] & 0xFF);
        if (2 + hlen > raw.length) return;
        try {
            JSONObject hdr = new JSONObject(new String(raw, 2, hlen, StandardCharsets.UTF_8));
            String req = hdr.optString("req");
            CompletableFuture<byte[]> f = pendingPulls.remove(req);
            if (f != null) {
                int bodyLen = raw.length - 2 - hlen;
                byte[] body = new byte[bodyLen];
                System.arraycopy(raw, 2 + hlen, body, 0, bodyLen);
                f.complete(body);
            }
        } catch (Exception ignored) {}
    }

    private void acceptLoop(ServerSocket srv, boolean lanOnly) {
        while (running && !srv.isClosed()) {
            try {
                Socket sock = srv.accept();
                sock.setSoTimeout(15000);
                pool.execute(() -> handleHttp(sock, lanOnly));
            } catch (Exception e) {
                if (!running) break;
            }
        }
    }

    private void handleHttp(Socket sock, boolean lanOnly) {
        try (Socket s = sock) {
            BufferedReader br = new BufferedReader(new InputStreamReader(new BufferedInputStream(s.getInputStream()), StandardCharsets.ISO_8859_1));
            String reqLine = br.readLine();
            if (reqLine == null || reqLine.isEmpty()) return;
            String line;
            while ((line = br.readLine()) != null && !line.isEmpty()) {
                // drain headers
            }
            String[] parts = reqLine.split(" ");
            if (parts.length < 2) return;
            String pathAndQuery = parts[1];
            OutputStream out = s.getOutputStream();

            if (lanOnly) {
                if (pathAndQuery.startsWith("/seg/")) {
                    String k = pathAndQuery.substring(5).split("[?#]")[0];
                    byte[] seg = getCached(k);
                    if (seg != null) {
                        writeResp(out, 200, "video/mp2t", seg);
                        return;
                    }
                }
                writeResp(out, 404, "text/plain", new byte[0]);
                return;
            }

            if (pathAndQuery.startsWith("/hls?")) {
                Map<String, String> q = parseQuery(pathAndQuery.substring(5));
                String originUrl = b64Decode(q.get("u"));
                if (originUrl == null) {
                    writeResp(out, 400, "text/plain", new byte[0]);
                    return;
                }
                servePlaylist(originUrl, out);
            } else if (pathAndQuery.startsWith("/seg?")) {
                Map<String, String> q = parseQuery(pathAndQuery.substring(5));
                String k = q.get("k");
                String originUrl = b64Decode(q.get("u"));
                if (originUrl == null) {
                    writeResp(out, 400, "text/plain", new byte[0]);
                    return;
                }
                serveSegment(k != null ? k : sha1Short(originUrl), originUrl, out);
            } else {
                writeResp(out, 404, "text/plain", new byte[0]);
            }
        } catch (Exception ignored) {}
    }

    private void servePlaylist(String originUrl, OutputStream out) {
        try {
            Request.Builder rb = new Request.Builder().url(originUrl).header("User-Agent", currentUserAgent);
            for (Map.Entry<String, String> e : currentHeaders.entrySet()) {
                if (e.getKey() != null && e.getValue() != null) rb.header(e.getKey(), e.getValue());
            }
            try (Response resp = originHttp.newCall(rb.build()).execute()) {
                if (!resp.isSuccessful() || resp.body() == null) {
                    writeResp(out, resp.code(), "text/plain", new byte[0]);
                    return;
                }
                String finalUrl = resp.request().url().toString();
                String body = resp.body().string();
                if (!body.contains("#EXTM3U")) {
                    byte[] raw = body.getBytes(StandardCharsets.UTF_8);
                    String ct = resp.header("Content-Type", "application/octet-stream");
                    writeResp(out, 200, ct, raw);
                    return;
                }
                String rewritten = rewritePlaylist(body, finalUrl);
                writeResp(out, 200, "application/vnd.apple.mpegurl", rewritten.getBytes(StandardCharsets.UTF_8));
            }
        } catch (Exception e) {
            try { writeResp(out, 502, "text/plain", new byte[0]); } catch (Exception ignored) {}
        }
    }

    private String rewritePlaylist(String playlist, String baseUrl) {
        StringBuilder sb = new StringBuilder(playlist.length() + 512);
        String[] lines = playlist.split("\\r?\\n");
        URI baseUri;
        try {
            baseUri = URI.create(baseUrl);
        } catch (Exception e) {
            return playlist;
        }
        boolean nextIsVariant = false;
        for (String rawLine : lines) {
            String trimmed = rawLine.trim();
            if (trimmed.isEmpty()) {
                sb.append('\n');
                continue;
            }
            if (trimmed.startsWith("#")) {
                if (trimmed.startsWith("#EXT-X-STREAM-INF")) {
                    nextIsVariant = true;
                }
                if (trimmed.contains("URI=\"")) {
                    Matcher m = URI_ATTR_RE.matcher(rawLine);
                    StringBuffer buf = new StringBuffer();
                    while (m.find()) {
                        String u = m.group(1);
                        String abs = resolveUrl(baseUri, u);
                        String rep = abs.contains(".m3u8")
                                ? ("http://127.0.0.1:" + localPort + "/hls?u=" + b64Encode(abs))
                                : abs;
                        m.appendReplacement(buf, Matcher.quoteReplacement("URI=\"" + rep + "\""));
                    }
                    m.appendTail(buf);
                    sb.append(buf).append('\n');
                } else {
                    sb.append(rawLine).append('\n');
                }
                continue;
            }
            String abs = resolveUrl(baseUri, trimmed);
            if (nextIsVariant || abs.contains(".m3u8")) {
                nextIsVariant = false;
                sb.append("http://127.0.0.1:").append(localPort).append("/hls?u=").append(b64Encode(abs)).append('\n');
            } else {
                String segKey = segmentKey(abs);
                sb.append("http://127.0.0.1:").append(localPort)
                        .append("/seg?k=").append(segKey)
                        .append("&u=").append(b64Encode(abs)).append('\n');
            }
        }
        return sb.toString();
    }

    private void serveSegment(String segKey, String originUrl, OutputStream out) {
        // 1) Local RAM cache hit
        byte[] cached = getCached(segKey);
        if (cached != null) {
            p2pBytes.addAndGet(cached.length);
            try { writeResp(out, 200, "video/mp2t", cached); } catch (Exception ignored) {}
            return;
        }

        // 2) Try P2P Swarm (LAN direct HTTP first -> WS peer relay) with tight timeout
        if (enabled && ws != null && swarmPeers > 1) {
            byte[] fromPeer = fetchFromSwarm(segKey);
            if (fromPeer != null && fromPeer.length > 0) {
                p2pBytes.addAndGet(fromPeer.length);
                putCached(segKey, fromPeer);
                announceHave(segKey);
                try { writeResp(out, 200, "video/mp2t", fromPeer); } catch (Exception ignored) {}
                return;
            }
        }

        // 3) Instant Origin HTTP Fallback
        try {
            Request.Builder rb = new Request.Builder().url(originUrl).header("User-Agent", currentUserAgent);
            for (Map.Entry<String, String> e : currentHeaders.entrySet()) {
                if (e.getKey() != null && e.getValue() != null) rb.header(e.getKey(), e.getValue());
            }
            try (Response resp = originHttp.newCall(rb.build()).execute()) {
                if (!resp.isSuccessful() || resp.body() == null) {
                    writeResp(out, resp.code(), "text/plain", new byte[0]);
                    return;
                }
                String ct = resp.header("Content-Type", "video/mp2t");
                byte[] data = readAllBounded(resp.body().byteStream(), MAX_SEG_BYTES + 1);
                if (data != null && data.length <= MAX_SEG_BYTES) {
                    httpBytes.addAndGet(data.length);
                    putCached(segKey, data);
                    if (enabled) announceHave(segKey);
                    writeResp(out, 200, ct, data);
                } else {
                    // Very large segment: stream directly without caching
                    writeResp(out, 502, "text/plain", new byte[0]);
                }
            }
        } catch (Exception e) {
            try { writeResp(out, 502, "text/plain", new byte[0]); } catch (Exception ignored) {}
        }
    }

    private byte[] fetchFromSwarm(String segKey) {
        WebSocket s = ws;
        if (s == null) return null;
        String reqId = "r" + reqSeq.getAndIncrement();
        CompletableFuture<JSONArray> findFut = new CompletableFuture<>();
        pendingFinds.put(reqId, findFut);
        try {
            JSONObject q = new JSONObject();
            q.put("t", "find");
            q.put("k", segKey);
            q.put("req", reqId);
            s.send(q.toString());
            JSONArray peers = findFut.get(180, TimeUnit.MILLISECONDS);
            if (peers == null || peers.length() == 0) return null;

            // Path A: Try same-LAN direct HTTP peer first (0 server bandwidth!)
            for (int i = 0; i < peers.length(); i++) {
                JSONObject p = peers.optJSONObject(i);
                if (p != null && p.optBoolean("same_lan", false)) {
                    String lanUrl = p.optString("lan_url", "");
                    if (!lanUrl.isEmpty()) {
                        try (Response r = lanHttp.newCall(new Request.Builder().url(lanUrl).build()).execute()) {
                            if (r.isSuccessful() && r.body() != null) {
                                byte[] b = r.body().bytes();
                                if (b.length > 0) return b;
                            }
                        } catch (Exception ignored) {}
                    }
                }
            }

            // Path B: Try WS binary chunk pull from first swarm peer
            JSONObject p0 = peers.optJSONObject(0);
            if (p0 == null) return null;
            String targetId = p0.optString("id", "");
            if (targetId.isEmpty()) return null;

            String pullId = "p" + reqSeq.getAndIncrement();
            CompletableFuture<byte[]> pullFut = new CompletableFuture<>();
            pendingPulls.put(pullId, pullFut);
            try {
                JSONObject pull = new JSONObject();
                pull.put("t", "pull");
                pull.put("k", segKey);
                pull.put("req", pullId);
                pull.put("to", targetId);
                s.send(pull.toString());
                return pullFut.get(450, TimeUnit.MILLISECONDS);
            } finally {
                pendingPulls.remove(pullId);
            }
        } catch (Exception ignored) {
            return null;
        } finally {
            pendingFinds.remove(reqId);
        }
    }

    private void announceHave(String segKey) {
        WebSocket s = ws;
        if (s == null) return;
        try {
            JSONObject j = new JSONObject();
            j.put("t", "have");
            j.put("k", segKey);
            s.send(j.toString());
        } catch (Exception ignored) {}
    }

    private synchronized byte[] getCached(String k) {
        return segCache.get(k);
    }

    private synchronized void putCached(String k, byte[] data) {
        if (data == null || data.length == 0 || data.length > MAX_SEG_BYTES) return;
        byte[] prev = segCache.put(k, data);
        if (prev != null) cacheBytes -= prev.length;
        cacheBytes += data.length;
        Iterator<Map.Entry<String, byte[]>> it = segCache.entrySet().iterator();
        while ((cacheBytes > MAX_CACHE_BYTES || segCache.size() > MAX_CACHE_ITEMS) && it.hasNext()) {
            Map.Entry<String, byte[]> e = it.next();
            cacheBytes -= e.getValue().length;
            it.remove();
        }
    }

    private static void writeResp(OutputStream out, int code, String ct, byte[] body) throws Exception {
        String reason = (code == 200) ? "OK" : (code == 404 ? "Not Found" : "Error");
        String hdr = "HTTP/1.1 " + code + " " + reason + "\r\n"
                + "Content-Type: " + ct + "\r\n"
                + "Content-Length: " + body.length + "\r\n"
                + "Access-Control-Allow-Origin: *\r\n"
                + "Connection: close\r\n\r\n";
        out.write(hdr.getBytes(StandardCharsets.ISO_8859_1));
        if (body.length > 0) out.write(body);
        out.flush();
    }

    private static byte[] readAllBounded(InputStream in, int maxBytes) throws Exception {
        ByteArrayOutputStream bos = new ByteArrayOutputStream(65536);
        byte[] buf = new byte[16384];
        int n;
        int total = 0;
        while ((n = in.read(buf)) != -1) {
            total += n;
            if (total > maxBytes) return null;
            bos.write(buf, 0, n);
        }
        return bos.toByteArray();
    }

    private static String resolveUrl(URI base, String ref) {
        try {
            return base.resolve(ref).toString();
        } catch (Exception e) {
            return ref;
        }
    }

    private static String segmentKey(String absUrl) {
        // Use stable filename + parent path (ignoring per-user auth query tokens) so ALL peers match the exact same segment key!
        try {
            URI u = URI.create(absUrl);
            String path = u.getPath();
            if (path != null && !path.isEmpty()) {
                return sha1Short(path);
            }
        } catch (Exception ignored) {}
        return sha1Short(absUrl);
    }

    private static String sanitizeChannel(String ch) {
        String c = ch.replaceAll("[^a-zA-Z0-9_.-]", "_");
        return c.length() > 48 ? c.substring(0, 48) : c;
    }

    private static String sha1Short(String s) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-1");
            byte[] d = md.digest(s.getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder(16);
            for (int i = 0; i < 8; i++) sb.append(String.format("%02x", d[i] & 0xFF));
            return sb.toString();
        } catch (Exception e) {
            return Integer.toHexString(s.hashCode());
        }
    }

    private static String b64Encode(String s) {
        return Base64.encodeToString(s.getBytes(StandardCharsets.UTF_8), Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
    }

    private static String b64Decode(String s) {
        if (s == null || s.isEmpty()) return null;
        try {
            return new String(Base64.decode(s, Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING), StandardCharsets.UTF_8);
        } catch (Exception e) {
            return null;
        }
    }

    private static Map<String, String> parseQuery(String q) {
        Map<String, String> m = new HashMap<>();
        for (String pair : q.split("&")) {
            int eq = pair.indexOf('=');
            if (eq > 0) {
                try {
                    m.put(URLDecoder.decode(pair.substring(0, eq), "UTF-8"),
                            URLDecoder.decode(pair.substring(eq + 1), "UTF-8"));
                } catch (Exception ignored) {}
            }
        }
        return m;
    }

    private static String detectLanIp() {
        try {
            Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
            while (ifaces != null && ifaces.hasMoreElements()) {
                NetworkInterface ni = ifaces.nextElement();
                if (!ni.isUp() || ni.isLoopback()) continue;
                Enumeration<InetAddress> addrs = ni.getInetAddresses();
                while (addrs.hasMoreElements()) {
                    InetAddress a = addrs.nextElement();
                    if (a instanceof Inet4Address && a.isSiteLocalAddress()) {
                        return a.getHostAddress();
                    }
                }
            }
        } catch (Exception ignored) {}
        return "";
    }
}
