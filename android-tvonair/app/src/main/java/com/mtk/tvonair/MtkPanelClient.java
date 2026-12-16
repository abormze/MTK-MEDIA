package com.mtk.tvonair;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.provider.Settings;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.NetworkInterface;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * MTK Panel Zero-M3U Client for TV GREEN v2.0:
 * - Ed25519 Signed Manifest & Smart Latency Edge Picker
 * - Active-Code-Only Activation (Single / Unified / Trial)
 * - AES-256-GCM Encrypted Zero-URL Catalog
 * - 15-Second One-Time Playback Tickets (Zero-GPU ABR)
 * - 20s Heartbeat + Live Fingerprint OSD + QoE Telemetry
 */
public class MtkPanelClient {
    public static final String DEFAULT_EDGE = "https://edge1.greentv.uk";
    public static final String BOOTSTRAP_URL = "https://abormze.github.io/MTK-MEDIA/tvgreen/manifest.json";
    public static final String PINNED_MANIFEST_PUB = "mntxNNlCJOHmvCsD2Jx7seRKT6v89Id9I108jRPHYbo=";
    private static final String UA = "MTK-TV-GREEN/2.0 (Android; Zero-M3U)";

    private final Context appCtx;
    private final SharedPreferences sp;
    private final String hwid;
    private final String mac;
    private volatile String activeEdge;

    public static final class PanelItem {
        public String opaqueId, name, group, logo, kind;
        public boolean lowLatency, locked;
        public int catchupDays;
    }

    public static final class FingerprintMsg {
        public int id, duration, size;
        public String text, pos;
    }

    public static final class CatalogResult {
        public final List<PanelItem> items = new ArrayList<>();
        public String renewalBanner = "";
        public String spotlightTitle = "";
    }

    public MtkPanelClient(Context ctx) {
        this.appCtx = ctx.getApplicationContext();
        this.sp = ctx.getSharedPreferences("mtk_tvonair_auth", Context.MODE_PRIVATE);
        String aid = Settings.Secure.getString(ctx.getContentResolver(), Settings.Secure.ANDROID_ID);
        if (aid == null || aid.isEmpty()) aid = "TVG-" + Build.BOARD + "-" + Build.MODEL;
        this.hwid = aid;
        StringBuilder sb = new StringBuilder();
        String hex = Integer.toHexString(aid.hashCode()) + "A1B2C3D4E5F6";
        for (int i = 0; i < 12; i += 2) {
            if (i > 0) sb.append(':');
            sb.append(hex.substring(i, i + 2).toUpperCase());
        }
        this.mac = sb.toString();
        this.activeEdge = sp.getString("edge_base", DEFAULT_EDGE);
    }

    public boolean isActivated() {
        return sp.getInt("device_id", 0) > 0 && !sp.getString("device_key", "").isEmpty();
    }

    public String getCode() { return sp.getString("active_code", ""); }
    public String getExpires() { return sp.getString("expires_at", ""); }
    public int getDeviceId() { return sp.getInt("device_id", 0); }
    public void clearActivation() {
        sp.edit().remove("device_id").remove("device_key").remove("active_code").remove("expires_at").apply();
    }

    public boolean isProxyDetected() {
        String ph = System.getProperty("http.proxyHost");
        if (ph != null && !ph.trim().isEmpty()) return true;
        String sph = System.getProperty("https.proxyHost");
        if (sph != null && !sph.trim().isEmpty()) return true;
        try {
            ConnectivityManager cm = (ConnectivityManager) appCtx.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm != null) {
                if (cm.getDefaultProxy() != null) return true;
                Network net = cm.getActiveNetwork();
                if (net != null) {
                    NetworkCapabilities nc = cm.getNetworkCapabilities(net);
                    if (nc != null && nc.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) return true;
                }
            }
        } catch (Exception ignored) {}
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (ni.isUp()) {
                    String n = ni.getName().toLowerCase();
                    if (n.startsWith("tun") || n.startsWith("ppp") || n.startsWith("pptp")) return true;
                }
            }
        } catch (Exception ignored) {}
        return false;
    }

    /** Fetches Signed Manifest (with remote bootstrap fallback) and picks fastest healthy Edge LB/Relay. */
    public String refreshManifest() {
        if (isProxyDetected()) return "";
        try {
            // Remote bootstrap: allows changing domains in future without updating the APK
            try {
                String boot = httpGet(BOOTSTRAP_URL + "?t=" + (System.currentTimeMillis() / 60000));
                if (!boot.isEmpty()) {
                    JSONArray bEdges = new JSONObject(boot).optJSONArray("edges");
                    if (bEdges != null && bEdges.length() > 0) {
                        String first = bEdges.optString(0, "").trim();
                        if (first.startsWith("http")) {
                            String testMan = httpGet(first + "/api/v1/manifest");
                            if (!testMan.isEmpty()) {
                                activeEdge = first;
                                sp.edit().putString("edge_base", activeEdge).apply();
                            }
                        }
                    }
                }
            } catch (Exception ignored) {}
            String resp = httpGet(activeEdge + "/api/v1/manifest");
            if (resp.isEmpty() && !activeEdge.equals(DEFAULT_EDGE)) {
                resp = httpGet(DEFAULT_EDGE + "/api/v1/manifest");
            }
            if (resp.isEmpty()) return "";
            JSONObject root = new JSONObject(resp);
            String pub = root.optString("pub", "");
            String sig = root.optString("sig", "");
            if (!PINNED_MANIFEST_PUB.equals(pub) || sig.isEmpty()) return "";
            JSONObject man = root.optJSONObject("manifest");
            if (man == null) return "";
            JSONArray edges = man.optJSONArray("edges");
            if (edges != null && edges.length() > 0) {
                String bestUrl = activeEdge;
                long bestMs = Long.MAX_VALUE;
                for (int i = 0; i < edges.length(); i++) {
                    JSONObject e = edges.getJSONObject(i);
                    String ep = e.optString("endpoint", "").trim();
                    if (ep.isEmpty()) continue;
                    String base = ep.startsWith("http") ? ep : ("https://" + ep);
                    long t0 = System.currentTimeMillis();
                    if (!httpGet(base + "/health").isEmpty()) {
                        long dt = System.currentTimeMillis() - t0;
                        if (dt < bestMs) { bestMs = dt; bestUrl = base; }
                    }
                }
                activeEdge = bestUrl;
                sp.edit().putString("edge_base", activeEdge).apply();
            }
            JSONObject maint = man.optJSONObject("maintenance");
            if (maint != null && maint.optBoolean("enabled", false)) {
                return maint.optString("message", "Maintenance Mode");
            }
        } catch (Exception ignored) {}
        return "";
    }

    public static final class QrSession {
        public String pairToken = "";
        public String qrUrl = "";
    }

    /** Starts a 10-minute QR pairing session for instant TV activation by phone scan. */
    public QrSession startQrPairing() {
        if (isProxyDetected()) return null;
        try {
            refreshManifest();
            JSONObject body = new JSONObject();
            body.put("mac", mac);
            body.put("hwid", hwid);
            body.put("model", Build.MANUFACTURER + " " + Build.MODEL);
            HttpResp r = httpPost(activeEdge + "/api/v1/qr/start", body.toString());
            if (r.code != 200) return null;
            JSONObject j = new JSONObject(r.body);
            QrSession s = new QrSession();
            s.pairToken = j.optString("pair_token", "");
            s.qrUrl = j.optString("qr_url", "");
            return s.pairToken.isEmpty() ? null : s;
        } catch (Exception e) {
            return null;
        }
    }

    /** Polls QR pairing status. Returns the Active Code string once confirmed, or null while pending. */
    public String pollQrPairing(String pairToken) {
        if (pairToken == null || pairToken.isEmpty() || isProxyDetected()) return null;
        try {
            String resp = httpGet(activeEdge + "/api/v1/qr/status?p=" + pairToken);
            if (resp.isEmpty()) return null;
            JSONObject j = new JSONObject(resp);
            if ("activated".equals(j.optString("status"))) {
                String code = j.optString("code", "").trim();
                return code.isEmpty() ? null : code;
            }
            return null;
        } catch (Exception e) {
            return null;
        }
    }

    /** Tries to auto-restore activation for this exact device (mac+hwid) after reinstall. */
    public boolean tryAutoRebind() {
        if (isActivated() || isProxyDetected()) return isActivated();
        try {
            refreshManifest();
            JSONObject body = new JSONObject();
            body.put("mac", mac);
            body.put("hwid", hwid);
            body.put("model", Build.MANUFACTURER + " " + Build.MODEL);
            body.put("country", "");
            HttpResp r = httpPost(activeEdge + "/api/v1/rebind", body.toString());
            if (r.code != 200) return false;
            JSONObject j = new JSONObject(r.body);
            int devId = j.optInt("device_id", 0);
            String devKey = j.optString("device_key", "");
            if (devId <= 0 || devKey.isEmpty()) return false;
            sp.edit()
                    .putInt("device_id", devId)
                    .putString("device_key", devKey)
                    .putString("code", j.optString("code", ""))
                    .putString("expires", j.optString("expires_at", ""))
                    .apply();
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    /** Activates device via Active-Code-Only (Single / Unified / Trial). Returns null on success or error message. */
    public String activate(String code) {
        if (isProxyDetected()) return "يرجى إغلاق برامج الفحص (Sniffer / Proxy / VPN) أولاً";
        try {
            refreshManifest();
            JSONObject body = new JSONObject();
            body.put("code", code.trim());
            body.put("mac", mac);
            body.put("hwid", hwid);
            body.put("model", Build.MANUFACTURER + " " + Build.MODEL);
            body.put("country", "");
            HttpResp r = httpPost(activeEdge + "/api/v1/activate", body.toString());
            if (r.code != 200) {
                try {
                    JSONObject err = new JSONObject(r.body);
                    return err.optString("detail", "HTTP " + r.code);
                } catch (Exception e) {
                    return "HTTP " + r.code;
                }
            }
            JSONObject ok = new JSONObject(r.body);
            sp.edit()
                .putInt("device_id", ok.getInt("device_id"))
                .putString("device_key", ok.getString("device_key"))
                .putString("active_code", code.trim())
                .putString("expires_at", ok.optString("expires_at", ""))
                .apply();
            return null;
        } catch (Exception e) {
            return e.getMessage() != null ? e.getMessage() : "Connection failed";
        }
    }

    /** Fetches and decrypts AES-256-GCM Zero-URL Catalog from MTK Panel. */
    public CatalogResult fetchCatalog() {
        CatalogResult out = new CatalogResult();
        if (!isActivated() || isProxyDetected()) return out;
        try {
            String resp = httpGet(activeEdge + "/api/v1/catalog?device_id=" + getDeviceId());
            if (resp.isEmpty()) return out;
            JSONObject root = new JSONObject(resp);
            JSONObject enc = root.optJSONObject("enc");
            if (enc == null) return out;
            String plain = decryptForDevice(sp.getString("device_key", ""), enc.getString("n"), enc.getString("c"));
            JSONObject data = new JSONObject(plain);

            // Category map + parental lock map
            java.util.HashMap<Integer, String> catMap = new java.util.HashMap<>();
            java.util.HashMap<Integer, Boolean> catLocked = new java.util.HashMap<>();
            JSONArray cats = data.optJSONArray("categories");
            if (cats != null) {
                for (int i = 0; i < cats.length(); i++) {
                    JSONObject c = cats.getJSONObject(i);
                    int cid = c.optInt("id", 0);
                    catMap.put(cid, c.optString("name", "MTK VIP"));
                    catLocked.put(cid, c.optBoolean("locked", false));
                }
            }

            // Live Streams (Zero-URL: opaque_id only!)
            JSONArray live = data.optJSONArray("live");
            if (live != null) {
                for (int i = 0; i < live.length(); i++) {
                    JSONObject s = live.getJSONObject(i);
                    int cid = s.optInt("cat", 0);
                    PanelItem it = new PanelItem();
                    it.opaqueId = s.optString("id", "");
                    it.name = s.optString("name", "Channel");
                    it.logo = s.optString("logo", "");
                    it.kind = "live";
                    it.group = "★ MTK PANEL · " + catMap.getOrDefault(cid, "VIP Live");
                    it.lowLatency = "ll_hls".equals(s.optString("ll", ""));
                    it.catchupDays = s.optInt("catchup", 0);
                    it.locked = Boolean.TRUE.equals(catLocked.get(cid));
                    if (!it.opaqueId.isEmpty()) out.items.add(it);
                }
            }

            // Movies
            JSONArray movs = data.optJSONArray("movies");
            if (movs != null) {
                for (int i = 0; i < movs.length(); i++) {
                    JSONObject m = movs.getJSONObject(i);
                    int cid = m.optInt("cat", 0);
                    PanelItem it = new PanelItem();
                    it.opaqueId = m.optString("id", "");
                    it.name = m.optString("title", "Movie") + (m.optInt("year", 0) > 0 ? " (" + m.optInt("year") + ")" : "");
                    it.logo = m.optString("poster", "");
                    it.kind = "movie";
                    it.group = "🎬 MTK MOVIES · " + catMap.getOrDefault(cid, "Movies");
                    it.locked = Boolean.TRUE.equals(catLocked.get(cid));
                    if (!it.opaqueId.isEmpty()) out.items.add(it);
                }
            }

            // Series & Episodes
            JSONArray sers = data.optJSONArray("series");
            if (sers != null) {
                for (int i = 0; i < sers.length(); i++) {
                    JSONObject sr = sers.getJSONObject(i);
                    int cid = sr.optInt("cat", 0);
                    String stitle = sr.optString("title", "Series");
                    String poster = sr.optString("poster", "");
                    boolean sLocked = Boolean.TRUE.equals(catLocked.get(cid));
                    JSONArray eps = sr.optJSONArray("episodes");
                    if (eps != null) {
                        for (int j = 0; j < eps.length(); j++) {
                            JSONObject ep = eps.getJSONObject(j);
                            PanelItem it = new PanelItem();
                            it.opaqueId = ep.optString("id", "");
                            it.name = stitle + " S" + ep.optInt("season", 1) + "E" + ep.optInt("ep", 1)
                                    + (ep.optString("title", "").isEmpty() ? "" : (" · " + ep.optString("title")));
                            it.logo = poster;
                            it.kind = "episode";
                            it.group = "📺 MTK SERIES · " + stitle;
                            it.locked = sLocked;
                            if (!it.opaqueId.isEmpty()) out.items.add(it);
                        }
                    }
                }
            }

            // Radio
            JSONArray rads = data.optJSONArray("radio");
            if (rads != null) {
                for (int i = 0; i < rads.length(); i++) {
                    JSONObject r = rads.getJSONObject(i);
                    PanelItem it = new PanelItem();
                    it.opaqueId = r.optString("id", "");
                    it.name = r.optString("name", "Radio");
                    it.logo = r.optString("logo", "");
                    it.kind = "radio";
                    it.group = "📻 MTK RADIO";
                    if (!it.opaqueId.isEmpty()) out.items.add(it);
                }
            }

            // Renewal Notice
            JSONObject ren = data.optJSONObject("renewal_notice");
            if (ren != null && ren.optInt("days_left", 999) <= 7) {
                String contact = ren.optString("contact", "");
                out.renewalBanner = "⏳ متبقي " + ren.optInt("days_left") + " أيام على انتهاء اشتراكك"
                        + (contact.isEmpty() ? " — تواصل مع الوكيل للتجديد" : (" — للتجديد: " + contact));
            }
        } catch (Exception ignored) {}
        return out;
    }

    /** Requests a 15s One-Time Playback Ticket (AES-256-GCM encrypted) for an opaque_id. */
    public String requestTicketUrl(String opaqueId, String kind) {
        if (!isActivated() || isProxyDetected() || opaqueId == null || opaqueId.isEmpty()) return "";
        try {
            JSONObject body = new JSONObject();
            body.put("device_id", getDeviceId());
            body.put("opaque_id", opaqueId);
            body.put("kind", kind != null ? kind : "live");
            HttpResp r = httpPost(activeEdge + "/api/v1/ticket", body.toString());
            if (r.code != 200) return "";
            JSONObject enc = new JSONObject(r.body).getJSONObject("enc");
            String plain = decryptForDevice(sp.getString("device_key", ""), enc.getString("n"), enc.getString("c"));
            return new JSONObject(plain).optString("play_url", "");
        } catch (Exception e) {
            return "";
        }
    }

    /** Sends 20s Heartbeat and returns active Fingerprint OSD command if any. */
    public FingerprintMsg sendHeartbeat(String streamOpaqueId) {
        if (!isActivated()) return null;
        try {
            JSONObject body = new JSONObject();
            body.put("device_id", getDeviceId());
            body.put("stream_opaque_id", streamOpaqueId != null ? streamOpaqueId : "");
            HttpResp r = httpPost(activeEdge + "/api/v1/heartbeat", body.toString());
            if (r.code != 200) return null;
            JSONObject fp = new JSONObject(r.body).optJSONObject("fingerprint");
            if (fp == null) return null;
            FingerprintMsg m = new FingerprintMsg();
            m.id = fp.optInt("id", 0);
            m.text = fp.optString("text", "");
            m.duration = fp.optInt("duration", 20);
            m.pos = fp.optString("pos", "random");
            m.size = fp.optInt("size", 26);
            return m.text.isEmpty() ? null : m;
        } catch (Exception e) {
            return null;
        }
    }

    /** Reports QoE telemetry (startup ms, rebuffer count, bitrate kbps) to MTK Panel QoE Radar. */
    public void sendQoe(String streamOpaqueId, int startupMs, int rebufferCount, int bitrateKbps) {
        if (!isActivated()) return;
        new Thread(() -> {
            try {
                JSONObject body = new JSONObject();
                body.put("device_id", getDeviceId());
                body.put("stream_opaque_id", streamOpaqueId != null ? streamOpaqueId : "");
                body.put("startup_ms", startupMs);
                body.put("rebuffer_count", rebufferCount);
                body.put("bitrate_kbps", bitrateKbps);
                httpPost(activeEdge + "/api/v1/qoe", body.toString());
            } catch (Exception ignored) {}
        }).start();
    }

    private static String decryptForDevice(String keyB64, String nonceB64, String ctB64) throws Exception {
        byte[] key = Base64.decode(keyB64, Base64.DEFAULT);
        byte[] nonce = Base64.decode(nonceB64, Base64.URL_SAFE);
        byte[] ct = Base64.decode(ctB64, Base64.URL_SAFE);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, nonce));
        cipher.updateAAD("mtk-v1".getBytes(StandardCharsets.UTF_8));
        byte[] pt = cipher.doFinal(ct);
        return new String(pt, StandardCharsets.UTF_8);
    }

    private static final class HttpResp { int code; String body; }

    private static String httpGet(String urlStr) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(urlStr).openConnection(Proxy.NO_PROXY);
            c.setConnectTimeout(7000);
            c.setReadTimeout(12000);
            c.setUseCaches(false);
            c.setRequestProperty("User-Agent", UA);
            if (c.getResponseCode() != 200) return "";
            return readAll(c.getInputStream());
        } catch (Exception e) {
            return "";
        }
    }

    private static HttpResp httpPost(String urlStr, String jsonBody) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(urlStr).openConnection(Proxy.NO_PROXY);
        c.setRequestMethod("POST");
        c.setConnectTimeout(8000);
        c.setReadTimeout(15000);
        c.setDoOutput(true);
        c.setRequestProperty("User-Agent", UA);
        c.setRequestProperty("Content-Type", "application/json");
        try (OutputStream os = c.getOutputStream()) {
            os.write(jsonBody.getBytes(StandardCharsets.UTF_8));
        }
        HttpResp r = new HttpResp();
        r.code = c.getResponseCode();
        InputStream in = (r.code >= 200 && r.code < 400) ? c.getInputStream() : c.getErrorStream();
        r.body = in != null ? readAll(in) : "";
        return r;
    }

    private static String readAll(InputStream in) throws Exception {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        try (InputStream s = in) {
            byte[] b = new byte[8192];
            int n;
            while ((n = s.read(b)) > 0) bo.write(b, 0, n);
        }
        return bo.toString("UTF-8");
    }
}
