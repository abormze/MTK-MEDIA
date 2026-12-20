package com.mtk.tvonairplus;

import android.content.Context;
import android.content.SharedPreferences;
import android.provider.Settings;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.NetworkInterface;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Date;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * TV On Air Plus — XUI.ONE MAC-Address Authentication & Live/VOD/Series Client.
 * Authenticates device MAC directly against xui.mag_devices on 181.233.126.15 (shtvott.com).
 */
public class MtkPanelClient {

    private static final String AUTH_HTTPS = "https://shtvott.com/tvonairplus_api.php";
    private static final String AUTH_HTTP = "http://181.233.126.15/tvonairplus_api.php";
    private static final String DEFAULT_HTTP = "http://181.233.126.15";
    private static final String DEFAULT_HTTPS = "https://shtvott.com";
    private static final String UA = "TVOnAirPlus/1.0 (Android)";

    public static final class PanelItem {
        public String opaqueId;
        public String name;
        public String group;
        public String logo;
        public String kind;
        public String url;
        public String poster;
        public String badge;
    }

    public static final class CatalogResult {
        public final List<PanelItem> items = new ArrayList<>();
    }

    public static final class FingerprintMsg {
        public String text;
        public int duration;
    }

    private final SharedPreferences sp;
    private final String deviceMac;

    public MtkPanelClient(Context ctx) {
        this.sp = ctx.getSharedPreferences("tvonairplus_xui_auth", Context.MODE_PRIVATE);
        this.deviceMac = detectOrGenerateMac(ctx, sp);
    }

    private static String detectOrGenerateMac(Context ctx, SharedPreferences sp) {
        // 1. Try real hardware MAC (eth0 / wlan0) on Android TV boxes
        try {
            for (String ifaceName : new String[]{"eth0", "wlan0"}) {
                NetworkInterface ni = NetworkInterface.getByName(ifaceName);
                if (ni != null) {
                    byte[] hw = ni.getHardwareAddress();
                    if (hw != null && hw.length == 6) {
                        StringBuilder sb = new StringBuilder();
                        for (int i = 0; i < 6; i++) {
                            if (i > 0) sb.append(':');
                            sb.append(String.format(Locale.US, "%02X", hw[i] & 0xFF));
                        }
                        String m = sb.toString();
                        if (!"02:00:00:00:00:00".equals(m) && !"00:00:00:00:00:00".equals(m)) {
                            return m;
                        }
                    }
                }
            }
        } catch (Exception ignored) {}

        // 2. Stable MAG-format MAC (00:1A:79:XX:XX:XX) derived from ANDROID_ID
        String cached = sp.getString("device_mac", "");
        if (!cached.isEmpty()) return cached;
        try {
            String aid = Settings.Secure.getString(ctx.getContentResolver(), Settings.Secure.ANDROID_ID);
            if (aid == null) aid = "tvonairplus";
            byte[] h = MessageDigest.getInstance("SHA-256").digest(("tvonairplus:" + aid).getBytes(StandardCharsets.UTF_8));
            String m = String.format(Locale.US, "00:1A:79:%02X:%02X:%02X", h[0] & 0xFF, h[1] & 0xFF, h[2] & 0xFF);
            sp.edit().putString("device_mac", m).apply();
            return m;
        } catch (Exception e) {
            return "00:1A:79:00:00:01";
        }
    }

    public static String normalizeMac(String raw) {
        if (raw == null) return "";
        String hex = raw.replaceAll("[^0-9A-Fa-f]", "").toUpperCase(Locale.US);
        if (hex.length() != 12) return "";
        return hex.substring(0, 2) + ":" + hex.substring(2, 4) + ":" + hex.substring(4, 6) + ":"
                + hex.substring(6, 8) + ":" + hex.substring(8, 10) + ":" + hex.substring(10, 12);
    }

    public String getMac() {
        String saved = sp.getString("active_mac", "");
        return !saved.isEmpty() ? saved : deviceMac;
    }

    public String getDeviceMac() {
        return deviceMac;
    }

    public boolean isActivated() {
        return !sp.getString("xui_user", "").isEmpty() && !sp.getString("xui_pass", "").isEmpty();
    }

    public String getCode() {
        return getMac();
    }

    public String getExpires() {
        long exp = sp.getLong("xui_exp", 0L);
        if (exp <= 0L) return "Unlimited";
        try {
            return new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date(exp * 1000L));
        } catch (Exception e) {
            return String.valueOf(exp);
        }
    }

    public String getServerHttp() {
        return sp.getString("xui_http", DEFAULT_HTTP);
    }

    public String getServerHttps() {
        return sp.getString("xui_https", DEFAULT_HTTPS);
    }

    public String getUsername() {
        return sp.getString("xui_user", "");
    }

    public String getPassword() {
        return sp.getString("xui_pass", "");
    }

    public void clearActivation() {
        sp.edit()
                .remove("active_mac")
                .remove("xui_user")
                .remove("xui_pass")
                .remove("xui_exp")
                .apply();
    }

    public void refreshManifest() {
        // Re-verify active MAC silently when possible
    }

    public boolean tryAutoRebind() {
        String candidate = getMac();
        if (candidate.isEmpty()) return false;
        return activate(candidate) == null;
    }

    /**
     * Authenticates a MAC address against XUI mag_devices.
     * Returns null on success, or an error message string on failure.
     */
    public String activate(String macInput) {
        String mac = normalizeMac(macInput);
        if (mac.isEmpty()) {
            mac = normalizeMac(deviceMac);
        }
        if (mac.isEmpty()) {
            return "صيغة الماك غير صحيحة (مثال: 00:1A:79:XX:XX:XX)";
        }
        String resp = null;
        try {
            String qs = "?action=auth&mac=" + URLEncoder.encode(mac, "UTF-8");
            resp = httpGet(AUTH_HTTPS + qs, 10000);
            if (resp == null || resp.isEmpty() || !resp.trim().startsWith("{")) {
                resp = httpGet(AUTH_HTTP + qs, 10000);
            }
        } catch (Exception ignored) {}

        if (resp == null || resp.isEmpty()) {
            return "تعذّر الاتصال بسيرفر التفعيل — تحقق من الإنترنت";
        }
        try {
            JSONObject o = new JSONObject(resp);
            if (o.optBoolean("ok", false)) {
                String u = o.optString("username", "");
                String p = o.optString("password", "");
                if (u.isEmpty() || p.isEmpty()) return "بيانات الحساب غير مكتملة";
                long exp = o.isNull("exp_date") ? 0L : o.optLong("exp_date", 0L);
                String sHttp = o.optString("server_http", DEFAULT_HTTP);
                String sHttps = o.optString("server_https", DEFAULT_HTTPS);
                sp.edit()
                        .putString("active_mac", o.optString("mac", mac))
                        .putString("xui_user", u)
                        .putString("xui_pass", p)
                        .putLong("xui_exp", exp)
                        .putString("xui_http", sHttp)
                        .putString("xui_https", sHttps)
                        .apply();
                return null;
            }
            String st = o.optString("status", "not_found");
            if ("expired".equals(st)) return "انتهت صلاحية الاشتراك للماك: " + mac;
            if ("disabled".equals(st)) return "الحساب موقوف حالياً للماك: " + mac;
            return "الماك غير مفعّل في اللوحة: " + mac;
        } catch (Exception e) {
            return "خطأ في استجابة السيرفر";
        }
    }

    private String playerApi(String actionExtra) {
        String u = getUsername();
        String p = getPassword();
        if (u.isEmpty() || p.isEmpty()) return "";
        try {
            String q = "/player_api.php?username=" + URLEncoder.encode(u, "UTF-8")
                    + "&password=" + URLEncoder.encode(p, "UTF-8") + actionExtra;
            String body = httpGet(getServerHttp() + q, 15000);
            if (body == null || body.isEmpty()) {
                body = httpGet(getServerHttps() + q, 15000);
            }
            return body != null ? body : "";
        } catch (Exception e) {
            return "";
        }
    }

    private Map<String, String> fetchCategoryMap(String action) {
        Map<String, String> map = new HashMap<>();
        String raw = playerApi("&action=" + action);
        if (raw.isEmpty()) return map;
        try {
            JSONArray arr = new JSONArray(raw);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                String id = o.optString("category_id", "");
                String name = o.optString("category_name", "").trim();
                if (!id.isEmpty() && !name.isEmpty()) map.put(id, name);
            }
        } catch (Exception ignored) {}
        return map;
    }

    /** Fetches Live TV channels exclusively from XUI (181.233.126.15). */
    public CatalogResult fetchCatalog() {
        CatalogResult res = new CatalogResult();
        if (!isActivated()) return res;
        Map<String, String> cats = fetchCategoryMap("get_live_categories");
        String raw = playerApi("&action=get_live_streams");
        if (raw.isEmpty()) return res;
        try {
            JSONArray arr = new JSONArray(raw);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                String sid = o.optString("stream_id", "");
                String name = o.optString("name", "").trim();
                if (sid.isEmpty() || name.isEmpty()) continue;
                String cid = o.optString("category_id", "");
                String grp = cats.containsKey(cid) ? cats.get(cid) : "Live TV";
                PanelItem it = new PanelItem();
                it.opaqueId = sid;
                it.name = name;
                it.group = grp;
                it.logo = o.optString("stream_icon", "");
                it.kind = "live";
                res.items.add(it);
            }
        } catch (Exception ignored) {}
        return res;
    }

    /** Fetches XUI VOD Movies (181.233.126.15 / VOD 1). */
    public List<PanelItem> fetchXuiMovies() {
        List<PanelItem> out = new ArrayList<>();
        if (!isActivated()) return out;
        Map<String, String> cats = fetchCategoryMap("get_vod_categories");
        String raw = playerApi("&action=get_vod_streams");
        if (raw.isEmpty()) return out;
        String base = getServerHttp() + "/movie/" + getUsername() + "/" + getPassword() + "/";
        try {
            JSONArray arr = new JSONArray(raw);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                String sid = o.optString("stream_id", "");
                String name = o.optString("name", "").trim();
                if (sid.isEmpty() || name.isEmpty()) continue;
                String ext = o.optString("container_extension", "mp4");
                if (ext.isEmpty()) ext = "mp4";
                String cid = o.optString("category_id", "");
                String grp = cats.containsKey(cid) ? cats.get(cid) : "VOD Movies";
                PanelItem it = new PanelItem();
                it.opaqueId = "xuim_" + sid;
                it.name = name;
                it.group = grp;
                it.poster = o.optString("stream_icon", "");
                it.url = base + sid + "." + ext;
                it.kind = "movie";
                it.badge = "VOD HD";
                out.add(it);
            }
        } catch (Exception ignored) {}
        return out;
    }

    /** Fetches XUI VOD Series (181.233.126.15 / VOD 1). */
    public List<PanelItem> fetchXuiSeries() {
        List<PanelItem> out = new ArrayList<>();
        if (!isActivated()) return out;
        Map<String, String> cats = fetchCategoryMap("get_series_categories");
        String raw = playerApi("&action=get_series");
        if (raw.isEmpty()) return out;
        try {
            JSONArray arr = new JSONArray(raw);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                String sid = o.optString("series_id", "");
                String name = o.optString("name", "").trim();
                if (sid.isEmpty() || name.isEmpty()) continue;
                String cid = o.optString("category_id", "");
                String grp = cats.containsKey(cid) ? cats.get(cid) : "VOD Series";
                PanelItem it = new PanelItem();
                it.opaqueId = "xuis_" + sid;
                it.name = name;
                it.group = grp;
                it.poster = o.optString("cover", "");
                it.url = "xui_series:" + sid;
                it.kind = "series";
                it.badge = "VOD SERIES";
                out.add(it);
            }
        } catch (Exception ignored) {}
        return out;
    }

    /** Fetches episodes for an XUI series ID as a JSONArray ready for onEpisodes(). */
    public JSONArray fetchXuiSeriesEpisodes(String seriesId, String title) {
        JSONArray out = new JSONArray();
        if (!isActivated() || seriesId == null || seriesId.isEmpty()) return out;
        String raw = playerApi("&action=get_series_info&series_id=" + seriesId);
        if (raw.isEmpty()) return out;
        String base = getServerHttp() + "/series/" + getUsername() + "/" + getPassword() + "/";
        try {
            JSONObject root = new JSONObject(raw);
            JSONObject epsObj = root.optJSONObject("episodes");
            if (epsObj == null) return out;
            List<Integer> seasonKeys = new ArrayList<>();
            Iterator<String> it = epsObj.keys();
            while (it.hasNext()) {
                try { seasonKeys.add(Integer.parseInt(it.next())); } catch (Exception ignored) {}
            }
            Collections.sort(seasonKeys);
            boolean multiSeason = seasonKeys.size() > 1;
            for (int sk : seasonKeys) {
                JSONArray arr = epsObj.optJSONArray(String.valueOf(sk));
                if (arr == null) continue;
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject e = arr.optJSONObject(i);
                    if (e == null) continue;
                    String eid = e.optString("id", "");
                    if (eid.isEmpty()) continue;
                    String ext = e.optString("container_extension", "mp4");
                    if (ext.isEmpty()) ext = "mp4";
                    String epNum = e.optString("episode_num", String.valueOf(i + 1));
                    String label = multiSeason ? ("م" + sk + " · ح" + epNum) : ("الحلقة " + epNum);
                    String epTitle = e.optString("title", "").trim();
                    JSONObject eo = new JSONObject();
                    eo.put("label", label);
                    eo.put("title", epTitle.isEmpty() ? (title + " - " + label) : epTitle);
                    eo.put("url", base + eid + "." + ext);
                    out.put(eo);
                }
            }
        } catch (Exception ignored) {}
        return out;
    }

    public String requestTicketUrl(String opaqueId, String kind) {
        if (!isActivated() || opaqueId == null || opaqueId.isEmpty()) return "";
        return getServerHttp() + "/live/" + getUsername() + "/" + getPassword() + "/" + opaqueId + ".m3u8";
    }

    public FingerprintMsg sendHeartbeat(String op) {
        return null;
    }

    private static String httpGet(String urlStr, int timeoutMs) {
        HttpURLConnection hc = null;
        try {
            hc = (HttpURLConnection) new URL(urlStr).openConnection();
            hc.setConnectTimeout(timeoutMs);
            hc.setReadTimeout(timeoutMs);
            hc.setInstanceFollowRedirects(true);
            hc.setUseCaches(false);
            hc.setRequestProperty("User-Agent", UA);
            if (hc.getResponseCode() != 200) return "";
            BufferedReader br = new BufferedReader(new InputStreamReader(hc.getInputStream(), StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder();
            String ln;
            while ((ln = br.readLine()) != null) sb.append(ln).append('\n');
            br.close();
            return sb.toString();
        } catch (Exception e) {
            return "";
        } finally {
            if (hc != null) hc.disconnect();
        }
    }
}
