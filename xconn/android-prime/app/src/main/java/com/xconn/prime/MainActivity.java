package com.xconn.prime;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.pm.ActivityInfo;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JsPromptResult;
import android.webkit.JsResult;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Pattern;

public class MainActivity extends Activity {
    private static final String HOME = "https://moviztime.boats/";
    private static final String SCRIPT_URL = "https://abormze.github.io/MTK-MEDIA/mtk-prime.user.js";
    private static final Pattern AD_HOSTS = Pattern.compile(
            "(agl006|magsrv|bancadeltempoidea|adexchangerapid|usrpubtrk|ouijarapper|^a2?\\.cineflix\\.st$|ijarwjciakkmj|nxsha\\.app|cloudflareinsights|madurird|acscdn|aclib|cchud|d23uh58cc2jksn|adcash|doubleclick|googlesyndication|googleadservices|googletagservices|adservice|adnxs|popads|popcash|propellerads|"
            + "adsterra|exoclick|juicyads|hilltopads|onclicka|onclickads|monetag|a-ads|adcash|clickadu|trafficjunky|mgid|"
            + "taboola|outbrain|revcontent|admaven|ad-maven|richpush|pushhouse|realsrv|profitabledisplay|highperformanceformat|"
            + "effectivegatecpm|displayvertising|toprevenuegate|adskeeper|zeydoo|galaksion|popunder|pushame|onesignal|"
            + "histats|yandex\\.ru/ads|adform|criteo|pubmatic|rubiconproject|amazon-adsystem|smartadserver|inmobi)",
            Pattern.CASE_INSENSITIVE);

    private FrameLayout root;
    private WebView web;
    private View customView;
    private WebChromeClient.CustomViewCallback customCb;
    private boolean docStart;
    private String script;
    private static final String HOSTS_URL = "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts";
    private static final Pattern KEEP = Pattern.compile("(^|\\.)(moviztime\\.[a-z]+|vidhls\\.com|vidsrcprime\\.site|cinesrc\\.st|bright67\\.online|themoviedb\\.org|tmdb\\.org|theintrodb\\.org|tailwindcss\\.com|unpkg\\.com|googleapis\\.com|gstatic\\.com|googleusercontent\\.com|github\\.io|githubusercontent\\.com)$");
    private static final String MOVIZ_JS = "(function(){if(window.__mtkMv)return;window.__mtkMv=true;"
            + "try{window.open=function(){return null};}catch(e){}"
            + "function injectCss(){if(document.getElementById('mtk-mv-css'))return;var h=document.head||document.documentElement;if(!h)return;"
            + "var st=document.createElement('style');st.id='mtk-mv-css';"
            + "st.textContent='.player-overroll,iframe[src*=\"agl006\"],iframe[src*=\"a-ads\"],iframe[src*=\"doubleclick\"],ins.adsbygoogle,a[href*=\"t.me\"],a[href*=\"x.com\"],a[href*=\"twitter.com\"],a[href*=\"login\"],a[href*=\"register\"],a[href*=\"profile\"],a[href*=\"account\"],a[href*=\"contact\"],.login,.user-menu,.profile,.social,.social-links,#comments,.comments-area,.comment-respond,.share-buttons,.social-share{display:none!important;height:0!important}"
            + "a:focus,button:focus,input:focus,[tabindex]:focus{outline:3px solid #eab308!important;outline-offset:2px!important;border-radius:8px!important}"
            + ".ep-items{display:grid!important;grid-template-columns:repeat(auto-fill,minmax(132px,1fr))!important;gap:12px!important;direction:rtl!important;padding:12px 0!important}"
            + ".ep-items .ep-item{background:linear-gradient(145deg,#181826,#11111c)!important;color:#f8fafc!important;border:1.5px solid rgba(250,204,21,.28)!important;border-radius:12px!important;padding:14px 10px!important;font-size:16px!important;font-weight:800!important;cursor:pointer!important;text-align:center!important;transition:transform .12s ease,border-color .12s ease!important}"
            + ".ep-items .ep-item:hover,.ep-items .ep-item:focus,.ep-items .ep-item.selected{background:linear-gradient(135deg,#eab308,#f59e0b)!important;color:#09090b!important;border-color:#fde047!important;transform:scale(1.04)!important}"
            + ".iframe_area_class{position:fixed!important;right:0!important;bottom:0!important;width:16px!important;height:16px!important;opacity:0!important;pointer-events:none!important;z-index:-1!important}';"
            + "h.appendChild(st);}"
            + "function epNum(el){var m=(el.textContent||'').match(/\\d+/);return m?parseInt(m[0],10):99999;}"
            + "function sortEps(){document.querySelectorAll('.ep-items').forEach(function(box){if(box.dataset.mtkSorted)return;var items=Array.prototype.slice.call(box.querySelectorAll('.ep-item'));if(items.length<2)return;box.dataset.mtkSorted='1';items.sort(function(a,b){return epNum(a)-epNum(b);});items.forEach(function(it){box.appendChild(it);});if(!window.__mtkEpFoc){window.__mtkEpFoc=1;setTimeout(function(){try{items[0].focus();}catch(e){}},200);}});}"
            + "function movieLoader(){if(document.querySelector('.ep-item'))return;var ifr=document.querySelector('iframe[src*=\"vidhls\"]');if(!ifr||document.getElementById('mtk-ld'))return;var d=document.createElement('div');d.id='mtk-ld';d.style.cssText='position:fixed;inset:0;z-index:99999;background:#0a0a10;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;color:#facc15;font-family:sans-serif;font-size:20px;font-weight:800';d.innerHTML='<div style=\"width:44px;height:44px;border:4px solid rgba(250,204,21,.25);border-top-color:#facc15;border-radius:50%;animation:mtkSp .8s linear infinite\"></div><div>جاري فتح المشغّل...</div><style>@keyframes mtkSp{to{transform:rotate(360deg)}}</style>';document.body.appendChild(d);setTimeout(function(){var x=document.getElementById('mtk-ld');if(x)x.remove();},9000);}"
            + "function clean(){try{injectCss();"
            + "document.querySelectorAll('.player-overroll,iframe[src*=\"agl006\"],iframe[src*=\"a-ads\"],iframe[src*=\"doubleclick\"],ins.adsbygoogle,a[href*=\"t.me\"],a[href*=\"x.com\"],a[href*=\"twitter.com\"],a[href*=\"contact\"]').forEach(function(e){e.remove();});"
            + "document.querySelectorAll('a,button').forEach(function(el){var t=(el.textContent||'').trim();if(/^(تسجيل الدخول|دخول|حساب جديد|تسجيل|بروفايل|حسابي|الملف الشخصي|اتصل بنا|تواصل معنا|Login|Sign in|Register|Contact us|Contact)$/i.test(t))el.style.display='none';});"
            + "document.querySelectorAll('img[src*=\"IMG_1144\"],img[alt*=\"وقت الافلام\"],img[alt*=\"وقت الأفلام\"]').forEach(function(img){"
            + "if(img.dataset.mtkBr)return;img.dataset.mtkBr='1';"
            + "var p=img.parentElement;if(p&&p.querySelector('.mtk-br')){img.remove();return;}"
            + "var b=document.createElement('span');b.className='mtk-br';b.textContent='XCONN PRIME';"
            + "b.style.cssText='font-weight:900;font-size:20px;letter-spacing:.7px;background:linear-gradient(135deg,#facc15,#f59e0b);-webkit-background-clip:text;-webkit-text-fill-color:transparent;padding:2px 8px;white-space:nowrap';"
            + "img.replaceWith(b);});"
            + "if(document.title&&/وقت ال[اأ]فلام/.test(document.title))document.title=document.title.replace(/وقت ال[اأ]فلام/g,'XCONN PRIME');"
            + "sortEps();movieLoader();"
            + "}catch(e){}}"
            + "function start(){clean();if(document.documentElement)new MutationObserver(clean).observe(document.documentElement,{childList:true,subtree:true});}"
            + "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();"
            + "setInterval(clean,700);})();";
    private volatile Set<String> adHosts = new HashSet<>();
    private boolean tv;
    private volatile String subUrl;
    private volatile long subAt, nativeAt;
    private volatile String nativeUrl;

    private volatile boolean subAr;

    private void noteSub(Uri u) {
        boolean ar = false;
        try {
            String m = u.getQueryParameter("m");
            if (m != null) ar = new String(android.util.Base64.decode(m, android.util.Base64.URL_SAFE | android.util.Base64.NO_PADDING | android.util.Base64.NO_WRAP), StandardCharsets.UTF_8).contains("\"lang\":\"ar\"");
        } catch (Exception ignored) {}
        if (ar || !subAr || subUrl == null) { subUrl = u.toString(); subAr = ar; subAt = System.currentTimeMillis(); }
    }

    private void launchExo(String url, java.util.Map<String, String> reqHdr) {
        long now = System.currentTimeMillis();
        if (url.equals(nativeUrl) && now - nativeAt < 3500) return;
        nativeUrl = url;
        nativeAt = now;
        String ref = "https://vidhls.com/";
        String orig = "https://vidhls.com";
        if (reqHdr != null) {
            for (java.util.Map.Entry<String, String> e : reqHdr.entrySet()) {
                if ("referer".equalsIgnoreCase(e.getKey()) && e.getValue() != null && !e.getValue().isEmpty()) ref = e.getValue();
                if ("origin".equalsIgnoreCase(e.getKey()) && e.getValue() != null && !e.getValue().isEmpty()) orig = e.getValue();
            }
        }
        final String fRef = ref, fOrig = orig;
        runOnUiThread(() -> {
            if (isFinishing()) return;
            String cur = web.getUrl();
            boolean isSeries = cur != null && cur.contains("/series/");
            android.content.Intent i = new android.content.Intent(this, PlayerActivity.class)
                    .putExtra("url", url)
                    .putExtra("ref", fRef)
                    .putExtra("origin", fOrig)
                    .putExtra("ua", web.getSettings().getUserAgentString());
            startActivityForResult(i, 7);
            if (!isSeries && web.canGoBack()) {
                web.goBack();
            } else if (isSeries) {
                web.evaluateJavascript("try{if(window.iframe_area)iframe_area.location.href='about:blank';}catch(e){}", null);
            }
        });
    }

    private void native_(String url) {
        long now = System.currentTimeMillis();
        if (url.equals(nativeUrl) && now - nativeAt < 15000) return;
        nativeUrl = url;
        nativeAt = now;
        if (now - subAt > 5000) { subUrl = null; subAr = false; }
        runOnUiThread(() -> web.postDelayed(() -> waitSub(url, 0), 800));
    }

    private void waitSub(String url, int n) {
        if (!url.equals(nativeUrl) || isFinishing()) return;
        if (!subAr && n < 14) { web.postDelayed(() -> waitSub(url, n + 1), 500); return; }
        web.evaluateJavascript("window.__mtkCur?__mtkCur():''", v -> {
            String key = "";
            long start = 0;
            try {
                org.json.JSONObject o = new org.json.JSONObject(new org.json.JSONArray("[" + v + "]").getString(0));
                key = o.optString("k");
                start = o.optLong("p");
            } catch (Exception ignored) {}
            android.util.Log.i("MTK", "native key=" + key + " start=" + start + " sub=" + subUrl);
            android.content.Intent i = new android.content.Intent(this, PlayerActivity.class)
                    .putExtra("url", url)
                    .putExtra("sub", subUrl)
                    .putExtra("key", key)
                    .putExtra("start", start)
                    .putExtra("ua", web.getSettings().getUserAgentString());
            startActivityForResult(i, 7);
            web.evaluateJavascript("window.__mtkBack&&window.__mtkBack()", null);
        });
    }

    @Override
    protected void onActivityResult(int req, int res, android.content.Intent data) {
        super.onActivityResult(req, res, data);
        if (req != 7 || data == null) return;
        String key = data.getStringExtra("key");
        if (key == null || key.isEmpty()) return;
        web.evaluateJavascript("window.__mtkSetPos&&__mtkSetPos(" + org.json.JSONObject.quote(key) + "," + data.getLongExtra("pos", 0) + "," + data.getLongExtra("dur", 0) + ")", null);
    }

    private boolean isAd(String host) {
        if (host == null || host.isEmpty()) return false;
        host = host.toLowerCase();
        if (AD_HOSTS.matcher(host).find()) return true;
        if (KEEP.matcher(host).find()) return false;
        Set<String> set = adHosts;
        String h = host;
        while (true) {
            if (set.contains(h)) return true;
            int i = h.indexOf('.');
            if (i < 0 || h.indexOf('.', i + 1) < 0) return false;
            h = h.substring(i + 1);
        }
    }

    private void loadAdHosts() {
        new Thread(() -> {
            try {
                File f = new File(getFilesDir(), "adhosts.txt");
                InputStream in = f.exists() && f.length() > 100000 ? new java.io.FileInputStream(f) : getAssets().open("adhosts.txt");
                Set<String> set = new HashSet<>(100000);
                try (java.io.BufferedReader r = new java.io.BufferedReader(new java.io.InputStreamReader(in, StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = r.readLine()) != null) {
                        int c = line.indexOf('#');
                        if (c >= 0) line = line.substring(0, c);
                        line = line.trim();
                        if (line.isEmpty()) continue;
                        String[] p = line.split("\\s+");
                        String h = p.length > 1 ? p[1] : p[0];
                        if (h.indexOf('.') > 0 && !h.equals("0.0.0.0")) set.add(h.toLowerCase());
                    }
                }
                set.remove("localhost");
                adHosts = set;
                if (!f.exists() || System.currentTimeMillis() - f.lastModified() > 3L * 86400000L) {
                    HttpURLConnection c = (HttpURLConnection) new URL(HOSTS_URL).openConnection();
                    c.setConnectTimeout(10000);
                    c.setReadTimeout(30000);
                    if (c.getResponseCode() == 200) {
                        String body = readAll(c.getInputStream());
                        if (body.length() > 100000) {
                            File tmp = new File(getFilesDir(), "adhosts.tmp");
                            try (FileOutputStream o = new FileOutputStream(tmp)) { o.write(body.getBytes(StandardCharsets.UTF_8)); }
                            tmp.renameTo(f);
                        }
                    }
                }
            } catch (Exception ignored) {
            }
        }).start();
    }

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(Color.parseColor("#0A0A10"));
        getWindow().setNavigationBarColor(Color.parseColor("#0A0A10"));
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#0A0A10"));
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0A0A10"));
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
        setContentView(root);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportMultipleWindows(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);

        web.addJavascriptInterface(new Object() {
            @android.webkit.JavascriptInterface
            public void full(boolean on) {
                runOnUiThread(() -> {
                    if (customView != null) return;
                    immersive(on);
                    if (!isTv()) setRequestedOrientation(on ? ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE : ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED);
                });
            }
        }, "MTKApp");

        if ((getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0) WebView.setWebContentsDebuggingEnabled(true);
        tv = isTv();
        loadAdHosts();
        docStart = WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT);
        if (docStart) WebViewCompat.addDocumentStartJavaScript(web, MOVIZ_JS, Collections.singleton("*"));

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (isAd(u.getHost())) {
                    return new WebResourceResponse("text/plain", "utf-8", new ByteArrayInputStream(new byte[0]));
                }
                if (tv && u.getHost() != null && u.getHost().startsWith("subs.") && u.getHost().endsWith("bright67.online")) noteSub(u);
                String p = u.getPath() == null ? "" : u.getPath().toLowerCase();
                if ("GET".equals(r.getMethod()) && (p.endsWith("/master.txt") || p.endsWith("master.m3u8") || p.endsWith(".m3u8"))) {
                    launchExo(u.toString(), r.getRequestHeaders());
                    return new WebResourceResponse("text/plain", "utf-8", 204, "No Content", Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
                }
                return null;
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (!r.isForMainFrame()) return false;
                Uri u = r.getUrl();
                String scheme = u.getScheme() == null ? "" : u.getScheme();
                String host = u.getHost() == null ? "" : u.getHost();
                if (!scheme.startsWith("http")) return true;
                return !(host.contains("moviztime") || host.contains("vidhls") || host.contains("abormze.github.io"));
            }

            @Override
            public void onPageStarted(WebView v, String url, android.graphics.Bitmap icon) {
                if (!docStart) v.evaluateJavascript(MOVIZ_JS, null);
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onShowCustomView(View view, CustomViewCallback cb) {
                if (customView != null) { cb.onCustomViewHidden(); return; }
                customView = view;
                customCb = cb;
                view.setBackgroundColor(Color.BLACK);
                root.addView(view, new FrameLayout.LayoutParams(-1, -1));
                web.setVisibility(View.INVISIBLE);
                immersive(true);
                if (!isTv()) setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
            }

            @Override
            public void onHideCustomView() {
                if (customView == null) return;
                root.removeView(customView);
                customView = null;
                web.setVisibility(View.VISIBLE);
                immersive(false);
                setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED);
                if (customCb != null) { customCb.onCustomViewHidden(); customCb = null; }
            }

            @Override
            public boolean onCreateWindow(WebView v, boolean dialog, boolean user, android.os.Message msg) { return false; }

            @Override
            public boolean onJsAlert(WebView v, String url, String msg, JsResult r) { r.cancel(); return true; }

            @Override
            public boolean onJsConfirm(WebView v, String url, String msg, JsResult r) { r.cancel(); return true; }

            @Override
            public boolean onJsPrompt(WebView v, String url, String msg, String def, JsPromptResult r) { r.cancel(); return true; }

            @Override
            public boolean onJsBeforeUnload(WebView v, String url, String msg, JsResult r) { r.confirm(); return true; }

            @Override
            public void onPermissionRequest(PermissionRequest req) { req.deny(); }
        });

        if (state != null) web.restoreState(state);
        else web.loadUrl(HOME);
        updateScript();
        Updater.check(this, "https://abormze.github.io/MTK-MEDIA/prime/version.json");
    }

    @Override
    protected void onNewIntent(android.content.Intent i) {
        super.onNewIntent(i);
        Updater.handle(this, i);
    }

    private WebResourceResponse liteMaster(String url, java.util.Map<String, String> hdr) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(10000);
            c.setReadTimeout(15000);
            for (java.util.Map.Entry<String, String> e : hdr.entrySet()) c.setRequestProperty(e.getKey(), e.getValue());
            if (c.getResponseCode() != 200) return null;
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            try (InputStream in = c.getInputStream()) {
                byte[] b = new byte[8192];
                int n;
                while ((n = in.read(b)) > 0) bo.write(b, 0, n);
            }
            String[] lines = new String(bo.toByteArray(), StandardCharsets.UTF_8).split("\\r?\\n");
            StringBuilder keep = new StringBuilder();
            int variants = 0, kept = 0;
            for (int i = 0; i < lines.length; i++) {
                String l = lines[i];
                if (l.startsWith("#EXT-X-STREAM-INF")) {
                    variants++;
                    java.util.regex.Matcher m = Pattern.compile("RESOLUTION=\\d+x(\\d+)").matcher(l);
                    boolean big = m.find() && Integer.parseInt(m.group(1)) > 720;
                    String next = i + 1 < lines.length ? lines[i + 1] : "";
                    i++;
                    if (big) continue;
                    kept++;
                    keep.append(l).append('\n').append(next).append('\n');
                } else keep.append(l).append('\n');
            }
            if (variants == 0 || kept == 0) return null;
            java.util.Map<String, String> h = new java.util.HashMap<>();
            h.put("Access-Control-Allow-Origin", "*");
            h.put("Cache-Control", "no-cache");
            return new WebResourceResponse("application/vnd.apple.mpegurl", "utf-8", 200, "OK", h,
                    new ByteArrayInputStream(keep.toString().getBytes(StandardCharsets.UTF_8)));
        } catch (Exception e) {
            return null;
        }
    }

    private boolean isTv() {
        return getPackageManager().hasSystemFeature(android.content.pm.PackageManager.FEATURE_LEANBACK);
    }

    private void immersive(boolean on) {
        View d = getWindow().getDecorView();
        if (on) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            d.setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        } else {
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            d.setSystemUiVisibility(View.SYSTEM_UI_FLAG_VISIBLE);
        }
    }

    private File cacheFile() { return new File(getFilesDir(), "mtk-prime.user.js"); }

    private String loadScript() {
        try {
            File f = cacheFile();
            InputStream in = f.exists() && f.length() > 1000 ? new java.io.FileInputStream(f) : getAssets().open("mtk-prime.user.js");
            return readAll(in);
        } catch (Exception e) {
            return "";
        }
    }

    private void updateScript() {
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
        if (customView != null) {
            web.getWebChromeClient().onHideCustomView();
        } else {
            web.evaluateJavascript("(window.__mtkBack&&window.__mtkBack())?1:0", v -> {
                if ("1".equals(v)) return;
                if (web.canGoBack()) web.goBack();
                else finish();
            });
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            ((ViewGroup) web.getParent()).removeView(web);
            web.destroy();
        }
        super.onDestroy();
    }
}
