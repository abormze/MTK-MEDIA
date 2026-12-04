package com.xconn.doc;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;

public class MainActivity extends Activity {
    private static final String BASE = "https://abormze.github.io/MTK-MEDIA/doc/";
    private static final String SCRIPT_URL = "https://abormze.github.io/MTK-MEDIA/xconn/xconn-doc.user.js";
    private static final String VERSION_URL = "https://abormze.github.io/MTK-MEDIA/xconn/doc/version.json";
    private WebView web;
    private String script = "";
    private boolean resumed, playing;
    private long lastUpd;
    private volatile int seq;

    private void js(String s) { runOnUiThread(() -> { if (web != null) web.evaluateJavascript(s, null); }); }

    private class App {
        @JavascriptInterface
        public void play(String id, String key, String title, long start, String next) {
            final int my = ++seq;
            new Thread(() -> {
                Yt.Res r = null;
                Exception err = null;
                for (int i = 0; i < 2 && r == null; i++) {
                    try { r = Yt.resolve(id); } catch (Exception e) { err = e; }
                }
                if (my != seq) return;
                if (r == null) {
                    final String m = err == null ? "" : String.valueOf(err.getMessage());
                    android.util.Log.w("MTKDOC", "resolve " + id, err);
                    js("window.__mtkErr&&__mtkErr(" + org.json.JSONObject.quote(m.length() > 120 ? m.substring(0, 120) : m) + ")");
                    return;
                }
                final Yt.Res res = r;
                runOnUiThread(() -> {
                    if (my != seq || playing) return;
                    playing = true;
                    HashMap<String, String> hdr = new HashMap<>();
                    hdr.put("Origin", "https://www.youtube.com");
                    hdr.put("Referer", "https://www.youtube.com/");
                    startActivityForResult(new android.content.Intent(MainActivity.this, PlayerActivity.class)
                            .putExtra("url", res.video).putExtra("aurl", res.audio)
                            .putExtra("vman", res.vman).putExtra("aman", res.aman)
                            .putExtra("hdr", hdr).putExtra("ua", Yt.UA)
                            .putExtra("key", key).putExtra("title", title)
                            .putExtra("start", start).putExtra("next", next)
                            .putStringArrayListExtra("subs", res.subs), 7);
                });
            }).start();
        }

        @JavascriptInterface
        public void list(String pl) {
            new Thread(() -> {
                org.json.JSONArray a = new org.json.JSONArray();
                try {
                    Yt.init();
                    String url = "https://www.youtube.com/playlist?list=" + pl;
                    org.schabi.newpipe.extractor.StreamingService yt = org.schabi.newpipe.extractor.ServiceList.YouTube;
                    org.schabi.newpipe.extractor.playlist.PlaylistInfo info = org.schabi.newpipe.extractor.playlist.PlaylistInfo.getInfo(yt, url);
                    java.util.List<org.schabi.newpipe.extractor.stream.StreamInfoItem> items = new java.util.ArrayList<>(info.getRelatedItems());
                    org.schabi.newpipe.extractor.Page pg = info.getNextPage();
                    for (int i = 0; i < 40 && org.schabi.newpipe.extractor.Page.isValid(pg); i++) {
                        org.schabi.newpipe.extractor.ListExtractor.InfoItemsPage<org.schabi.newpipe.extractor.stream.StreamInfoItem> more =
                                org.schabi.newpipe.extractor.playlist.PlaylistInfo.getMoreItems(yt, url, pg);
                        items.addAll(more.getItems());
                        pg = more.getNextPage();
                    }
                    for (org.schabi.newpipe.extractor.stream.StreamInfoItem it : items) {
                        String u = it.getUrl(); int k = u.indexOf("v=");
                        if (k < 0) continue;
                        String id = u.substring(k + 2); int amp = id.indexOf('&'); if (amp > 0) id = id.substring(0, amp);
                        a.put(new org.json.JSONObject().put("id", id).put("t", it.getName()).put("d", Math.max(0, it.getDuration())));
                    }
                } catch (Exception e) { android.util.Log.w("MTKDOC", "list " + pl, e); }
                android.util.Log.i("MTKDOC", "list " + pl + " " + a.length());
                js("window.__mtkList&&__mtkList(" + org.json.JSONObject.quote(pl) + "," + a + ")");
            }).start();
        }

        @JavascriptInterface
        public void cancel() { seq++; }

        @JavascriptInterface
        public boolean tv() { return isTv(); }
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED);
        getWindow().setStatusBarColor(Color.parseColor("#0B0B0A"));
        getWindow().setNavigationBarColor(Color.parseColor("#0B0B0A"));
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0B0B0A"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportMultipleWindows(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        web.setFocusable(true);
        web.setFocusableInTouchMode(true);
        web.addJavascriptInterface(new App(), "MTKApp");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return true; }
        });
        setContentView(web);
        script = loadScript();
        web.loadDataWithBaseURL(BASE, shell(), "text/html", "utf-8", null);
        web.requestFocus();
        updateScript();
        Updater.check(this, VERSION_URL);
    }

    private String shell() {
        String cat = "null";
        try { cat = readAll(getAssets().open("cat.json")); } catch (Exception ignored) { }
        return "<!doctype html><html lang=\"ar\" dir=\"rtl\"><head><meta charset=\"utf-8\">"
                + "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1,viewport-fit=cover\">"
                + "<title>MTK</title></head><body style=\"background:#0B0B0A;margin:0\">"
                + "<script>window.__CAT=" + cat + ";</script><script>" + script + "</script></body></html>";
    }

    @Override
    protected void onActivityResult(int req, int res, android.content.Intent data) {
        super.onActivityResult(req, res, data);
        playing = false;
        if (req != 7 || data == null) { js("window.__mtkDone&&__mtkDone()"); return; }
        if (data.getBooleanExtra("err", false)) js("window.__mtkErr&&__mtkErr('')");
        String key = data.getStringExtra("key");
        if (key != null && !key.isEmpty())
            js("window.__mtkSetPos&&__mtkSetPos(" + org.json.JSONObject.quote(key) + "," + data.getLongExtra("pos", 0) + "," + data.getLongExtra("dur", 0) + ")");
        if (data.getBooleanExtra("goNext", false)) js("window.__mtkNext&&__mtkNext()");
        else js("window.__mtkDone&&__mtkDone()");
    }

    private boolean isTv() {
        return getPackageManager().hasSystemFeature(android.content.pm.PackageManager.FEATURE_LEANBACK);
    }

    private File cacheFile() { return new File(getFilesDir(), "xconn-doc.user.js"); }

    private String loadScript() {
        try {
            String asset = readAll(getAssets().open("xconn-doc.user.js"));
            File f = cacheFile();
            if (f.exists() && f.length() > 1000) {
                String cached = readAll(new java.io.FileInputStream(f));
                if (cmpVer(ver(cached), ver(asset)) >= 0) return cached;
            }
            return asset;
        } catch (Exception e) {
            return "";
        }
    }

    private static String ver(String js) {
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("@version\\s+([\\d.]+)").matcher(js);
        return m.find() ? m.group(1) : "0";
    }

    private static int cmpVer(String a, String b) {
        String[] x = a.split("\\."), y = b.split("\\.");
        for (int i = 0; i < Math.max(x.length, y.length); i++) {
            int p = i < x.length ? Integer.parseInt(x[i]) : 0, q = i < y.length ? Integer.parseInt(y[i]) : 0;
            if (p != q) return Integer.compare(p, q);
        }
        return 0;
    }

    private void updateScript() {
        lastUpd = System.currentTimeMillis();
        new Thread(() -> {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(SCRIPT_URL + "?t=" + System.currentTimeMillis()).openConnection();
                c.setConnectTimeout(10000);
                c.setReadTimeout(15000);
                if (c.getResponseCode() != 200) return;
                String js = readAll(c.getInputStream());
                if (!js.contains("==UserScript==") || !js.contains("function MTK")) return;
                File tmp = new File(getFilesDir(), "mtk.tmp");
                try (FileOutputStream o = new FileOutputStream(tmp)) { o.write(js.getBytes(StandardCharsets.UTF_8)); }
                tmp.renameTo(cacheFile());
                if (cmpVer(ver(js), ver(script)) > 0) runOnUiThread(() -> {
                    if (resumed && !playing && !isFinishing()) recreate();
                });
            } catch (Exception ignored) {
            }
        }).start();
    }

    private static String readAll(InputStream in) throws java.io.IOException {
        try (InputStream i = in; ByteArrayOutputStream o = new ByteArrayOutputStream()) {
            byte[] b = new byte[16384];
            int n;
            while ((n = i.read(b)) > 0) o.write(b, 0, n);
            return o.toString("UTF-8");
        }
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("(window.__mtkBack&&window.__mtkBack())?1:0", v -> {
            if (!"1".equals(v)) finish();
        });
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (lastUpd > 0 && System.currentTimeMillis() - lastUpd > 15 * 60000) {
            updateScript();
            Updater.check(this, VERSION_URL);
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        resumed = false;
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            ((ViewGroup) web.getParent()).removeView(web);
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
