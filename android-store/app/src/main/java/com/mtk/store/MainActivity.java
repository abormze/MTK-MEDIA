package com.mtk.store;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;

public class MainActivity extends Activity {
    private static final String APPS = "https://abormze.github.io/MTK-MEDIA/store/apps.json";
    private static final String SELF = "https://abormze.github.io/MTK-MEDIA/store/version.json";
    static final String ACTION = "com.mtk.store.INSTALL_STATUS";
    private final Handler ui = new Handler(Looper.getMainLooper());

    static final class App {
        String name, pkg, info, color, apk, vName, notes;
        long remote, local = -1;
        TextView status;
        Button btn;
    }

    private final List<App> apps = new ArrayList<>();
    private final ArrayDeque<App> queue = new ArrayDeque<>();
    private App current;
    private volatile int dlGen = 0;
    private LinearLayout list;
    private TextView head;
    private Button all, sil;
    private volatile Boolean adbOk;
    private Button selAll;
    private boolean phone;
    private final java.util.Set<String> chosen = new java.util.HashSet<>();
    private final ArrayDeque<App> delQ = new ArrayDeque<>();
    private boolean deleting;

    private static String get(String u) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(u + (u.contains("?") ? "&" : "?") + "t=" + System.currentTimeMillis()).openConnection();
        c.setConnectTimeout(10000);
        c.setReadTimeout(15000);
        c.setUseCaches(false);
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        try (InputStream in = c.getInputStream()) {
            byte[] b = new byte[8192];
            int n;
            while ((n = in.read(b)) > 0) bo.write(b, 0, n);
        }
        return new String(bo.toByteArray(), StandardCharsets.UTF_8);
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private GradientDrawable bg(int color, int radius, int stroke) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(radius));
        if (stroke != 0) g.setStroke(dp(3), stroke);
        return g;
    }

    private Button button(String t, int color) {
        Button b = new Button(this);
        b.setText(t);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setTextSize(16);
        b.setPadding(dp(18), dp(8), dp(18), dp(8));
        b.setBackground(bg(color, 10, 0));
        b.setFocusable(true);
        b.setOnFocusChangeListener((v, f) -> v.setBackground(bg(color, 10, f ? Color.WHITE : 0)));
        return b;
    }

    @Override
    protected void onCreate(Bundle s) {
        super.onCreate(s);
        phone = getResources().getConfiguration().screenWidthDp < 600;
        try {
            rikka.shizuku.Shizuku.addRequestPermissionResultListener((code, res) -> ui.post(() -> {
                Runnable r = afterPerm; afterPerm = null;
                if (res == android.content.pm.PackageManager.PERMISSION_GRANTED && r != null) r.run(); else render();
            }));
        } catch (Throwable ignored) {}
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        root.setBackgroundColor(Color.parseColor("#0B0F17"));
        if (phone) root.setPadding(dp(12), dp(12), dp(12), dp(8));
        else root.setPadding(dp(24), dp(20), dp(24), dp(20));
        TextView title = new TextView(this);
        title.setText("MTK STORE");
        title.setTextColor(Color.WHITE);
        title.setTextSize(30);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        root.addView(title);
        head = new TextView(this);
        head.setText("عم جيب التطبيقات...");
        head.setTextColor(Color.parseColor("#9CA3AF"));
        head.setTextSize(15);
        head.setPadding(0, dp(4), 0, dp(12));
        root.addView(head);
        all = button("ثبّت / حدّث الكل", Color.parseColor("#2563EB"));
        all.setTextSize(18);
        all.setOnClickListener(v -> installAll());
        sil = button("التثبيت الصامت", Color.parseColor("#374151"));
        sil.setTextSize(16);
        sil.setOnClickListener(v -> silentHelp());
        selAll = button("تحديد الكل", Color.parseColor("#374151"));
        selAll.setOnClickListener(v -> {
            boolean none = chosen.isEmpty();
            chosen.clear();
            if (none) for (App x : apps) chosen.add(x.pkg);
            render();
        });
        Button insSel = button("ثبّت المحدد", Color.parseColor("#16A34A"));
        insSel.setOnClickListener(v -> installSel());
        Button delSel = button("احذف المحدد", Color.parseColor("#B91C1C"));
        delSel.setOnClickListener(v -> deleteApps(true));
        Button delAll = button("احذف الكل", Color.parseColor("#7F1D1D"));
        delAll.setOnClickListener(v -> deleteApps(false));
        Button chk = button("فحص البوكس", Color.parseColor("#92400E"));
        chk.setOnClickListener(v -> diag());
        if (phone) {
            title.setTextSize(24);
            head.setTextSize(13);
            android.widget.GridLayout g = new android.widget.GridLayout(this);
            g.setColumnCount(2);
            for (Button b : new Button[]{all, selAll, insSel, sil, delSel, delAll, chk}) {
                b.setTextSize(14);
                b.setMinWidth(0); b.setMinimumWidth(0);
                b.setPadding(dp(6), dp(6), dp(6), dp(6));
                android.widget.GridLayout.LayoutParams gp = new android.widget.GridLayout.LayoutParams(
                        android.widget.GridLayout.spec(android.widget.GridLayout.UNDEFINED),
                        android.widget.GridLayout.spec(android.widget.GridLayout.UNDEFINED, 1f));
                gp.width = 0;
                gp.setMargins(dp(4), dp(4), dp(4), dp(4));
                g.addView(b, gp);
            }
            root.addView(g, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        } else {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        for (Button b : new Button[]{all, selAll, insSel, delSel, delAll, sil, chk}) {
            LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            if (b != all) bp.setMarginStart(dp(10));
            bar.addView(b, bp);
        }
        android.widget.HorizontalScrollView hs = new android.widget.HorizontalScrollView(this);
        hs.setHorizontalScrollBarEnabled(false);
        hs.addView(bar);
        root.addView(hs);
        }
        ScrollView sv = new ScrollView(this);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(0, dp(12), 0, 0);
        sv.addView(list);
        root.addView(sv, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        setContentView(root);
        all.requestFocus();
        handle(getIntent());
    }

    private void load() {
        new Thread(() -> {
            try {
                JSONArray a = new JSONArray(get(APPS));
                List<App> l = new ArrayList<>();
                for (int i = 0; i < a.length(); i++) {
                    JSONObject o = a.optJSONObject(i);
                    if (o == null || o.optBoolean("hidden", false) || !o.has("pkg") || !o.has("version")) continue;
                    App x = new App();
                    x.name = o.optString("name", o.getString("pkg"));
                    x.pkg = o.getString("pkg");
                    x.info = o.optString("info", "");
                    x.color = o.optString("color", "#2563EB");
                    try {
                        JSONObject v = new JSONObject(get(o.getString("version")));
                        x.remote = v.getLong("versionCode");
                        x.apk = v.getString("url");
                        x.vName = v.optString("versionName", "");
                        x.notes = v.optString("notes", "");
                    } catch (Exception e) { x.remote = -1; }
                    l.add(x);
                }
                ui.post(() -> { if (current == null) { apps.clear(); apps.addAll(l); render(); } ui.removeCallbacks(tick); ui.postDelayed(tick, 120000); });
                selfUpdate();
            } catch (Exception e) {
                ui.post(() -> head.setText("ما قدرت جيب القائمة. تأكد من الإنترنت وافتح التطبيق كمان مرة."));
            }
        }).start();
    }

    private boolean asked;
    private final Runnable tick = () -> { if (current == null) load(); };

    private void selfUpdate() {
        if (asked) return;
        try {
            JSONObject v = new JSONObject(get(SELF));
            long local = getPackageManager().getPackageInfo(getPackageName(), 0).getLongVersionCode();
            if (v.getLong("versionCode") <= local) return;
            asked = true;
            App me = new App();
            me.name = "MTK STORE";
            me.pkg = getPackageName();
            me.apk = v.getString("url");
            ui.post(() -> new AlertDialog.Builder(this).setTitle("تحديث MTK STORE " + v.optString("versionName", ""))
                    .setPositiveButton("تحديث", (d, w) -> { queue.clear(); queue.add(me); next(); })
                    .setNegativeButton("لاحقاً", null).show());
        } catch (Exception ignored) {
        }
    }

    private long installed(String pkg) {
        try {
            PackageInfo p = getPackageManager().getPackageInfo(pkg, 0);
            return p.getLongVersionCode();
        } catch (Exception e) { return -1; }
    }

    private void render() {
        list.removeAllViews();
        int need = 0;
        for (App x : apps) {
            x.local = installed(x.pkg);
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(dp(16), dp(12), dp(16), dp(12));
            row.setBackground(bg(Color.parseColor("#161C28"), 14, 0));
            LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            rp.bottomMargin = dp(10);
            TextView dot = new TextView(this);
            int c0;
            try { c0 = Color.parseColor(x.color); } catch (Exception e) { c0 = Color.parseColor("#2563EB"); }
            dot.setBackground(bg(c0, 8, 0));
            String ab = x.name.replaceFirst("(?i)^MTK\\s*", "");
            dot.setText(ab.isEmpty() ? "M" : ab.substring(0, 1).toUpperCase());
            dot.setTextColor(Color.WHITE);
            dot.setTextSize(20);
            dot.setTypeface(null, android.graphics.Typeface.BOLD);
            dot.setGravity(Gravity.CENTER);
            Button ck = button(chosen.contains(x.pkg) ? "☑" : "☐", Color.parseColor("#1F2937"));
            ck.setTextSize(20);
            ck.setOnClickListener(v -> {
                if (!chosen.remove(x.pkg)) chosen.add(x.pkg);
                ((Button) v).setText(chosen.contains(x.pkg) ? "☑" : "☐");
                selAll.setText(chosen.isEmpty() ? "تحديد الكل" : "إلغاء التحديد (" + chosen.size() + ")");
            });
            LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            cp.setMarginEnd(dp(12));
            if (phone) {
                ck.setMinWidth(0); ck.setMinimumWidth(0); ck.setMinHeight(0); ck.setMinimumHeight(0);
                ck.setPadding(dp(8), dp(4), dp(8), dp(4));
                ck.setTextSize(18);
                cp.setMarginEnd(dp(8));
                row.setPadding(dp(10), dp(10), dp(10), dp(10));
            }
            row.addView(ck, cp);
            if (phone) dot.setTextSize(16);
            row.addView(dot, new LinearLayout.LayoutParams(dp(phone ? 34 : 42), dp(phone ? 34 : 42)));
            LinearLayout txt = new LinearLayout(this);
            txt.setOrientation(LinearLayout.VERTICAL);
            txt.setPadding(dp(phone ? 8 : 14), 0, dp(phone ? 8 : 14), 0);
            TextView n = new TextView(this);
            n.setText(x.name);
            n.setTextColor(Color.WHITE);
            n.setTextSize(phone ? 16 : 19);
            if (phone) { n.setSingleLine(true); n.setEllipsize(android.text.TextUtils.TruncateAt.END); }
            n.setTypeface(null, android.graphics.Typeface.BOLD);
            txt.addView(n);
            x.status = new TextView(this);
            x.status.setTextColor(Color.parseColor("#9CA3AF"));
            x.status.setTextSize(phone ? 12 : 14);
            txt.addView(x.status);
            row.addView(txt, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
            String label;
            int col;
            if (x.remote < 0) { label = "غير متوفر"; col = Color.parseColor("#374151"); }
            else if (x.local < 0) { label = "تثبيت"; col = Color.parseColor("#2563EB"); need++; }
            else if (x.remote > x.local) { label = "تحديث"; col = Color.parseColor("#16A34A"); need++; }
            else { label = "فتح"; col = Color.parseColor("#374151"); }
            x.status.setText(x.info + "  •  " + (x.local < 0 ? "مش مثبّت" : x.remote > x.local ? "في تحديث " + x.vName : "مثبّت ومحدّث"));
            x.btn = button(label, col);
            x.btn.setOnClickListener(v -> {
                if (x.remote < 0) return;
                if (x.local >= 0 && x.remote <= x.local) {
                    Intent i = getPackageManager().getLeanbackLaunchIntentForPackage(x.pkg);
                    if (i == null) i = getPackageManager().getLaunchIntentForPackage(x.pkg);
                    if (i != null) startActivity(i);
                } else {
                    if (current != null) { head.setText("في تنزيل شغّال حالياً، استنى ليخلص..."); return; }
                    queue.clear(); queue.add(x); next();
                }
            });
            if (phone) {
                x.btn.setTextSize(14);
                x.btn.setMinWidth(0); x.btn.setMinimumWidth(0); x.btn.setMinHeight(0); x.btn.setMinimumHeight(0);
                x.btn.setPadding(dp(12), dp(8), dp(12), dp(8));
            }
            row.addView(x.btn);
            list.addView(row, rp);
        }
        head.setText(need == 0 ? "كل التطبيقات مثبّتة ومحدّثة." : need + " تطبيق بدهم تثبيت أو تحديث." + (silentOk() ? " التثبيت الصامت شغّال: اكبس «ثبّت الكل» وبيتثبّتو لحالهم." : " أندرويد رح يطلب «تثبيت» لكل واحد، إلا إذا شغّلت «التثبيت الصامت»."));
        selAll.setText(chosen.isEmpty() ? "تحديد الكل" : "إلغاء التحديد (" + chosen.size() + ")");
        all.setEnabled(need > 0);
        all.setAlpha(need > 0 ? 1f : .5f);
    }

    private static final String DIAG = "https://ntfy.sh/mtkdiag-rmze-7f3k9q";

    private void diag() {
        head.setText("عم افحص البوكس... (تقريباً دقيقتين، لا تكبس شي)");
        new Thread(() -> {
            final List<App> list = new ArrayList<>(apps);
            StringBuilder o = new StringBuilder();
            o.append("MODEL=").append(Build.MANUFACTURER).append(' ').append(Build.MODEL).append(" DEVICE=").append(Build.DEVICE)
                    .append("\nSDK=").append(Build.VERSION.SDK_INT).append(" RELEASE=").append(Build.VERSION.RELEASE)
                    .append("\nFP=").append(Build.FINGERPRINT)
                    .append("\nABIS=").append(java.util.Arrays.toString(Build.SUPPORTED_ABIS))
                    .append("\nDISPLAY=").append(getResources().getDisplayMetrics().toString());
            try {
                PackageInfo w = android.webkit.WebView.getCurrentWebViewPackage();
                o.append("\nWEBVIEW=").append(w == null ? "none" : w.packageName + " " + w.versionName);
            } catch (Throwable e) { o.append("\nWEBVIEW=err ").append(e); }
            for (App x : list) o.append("\nAPP ").append(x.pkg).append(" local=").append(installed(x.pkg));
            o.append("\nADB=").append(adbOn());
            String js = "";
            try {
                HttpURLConnection c = (HttpURLConnection) new URL("https://abormze.github.io/MTK-MEDIA/mtk-syria.user.js?t=" + System.currentTimeMillis()).openConnection();
                c.setConnectTimeout(15000);
                c.setReadTimeout(30000);
                ByteArrayOutputStream bo = new ByteArrayOutputStream();
                try (InputStream in = c.getInputStream()) { byte[] b = new byte[16384]; int n; while ((n = in.read(b)) > 0) bo.write(b, 0, n); }
                js = bo.toString("UTF-8");
            } catch (Throwable e) { o.append("\nJSERR ").append(e); }
            String simple = "<html><body style='margin:0;background:#c00'><h1 style='color:#fff;font-size:80px'>MTK TEST</h1><div style='background:#0c0;height:200px'></div><script>document.write('<h2 style=color:yellow>JS OK</h2>')</script></body></html>";
            String shell = "<!doctype html><html lang=\"ar\" dir=\"rtl\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"></head><body style=\"background:#0B0B0A;margin:0\"><script>window.__CAT=null;</script><script>" + js + "</script></body></html>";
            List<byte[]> shots = new ArrayList<>();
            webTest(o, "A-simple-hw", simple, false, shots);
            webTest(o, "B-syria-hw", shell, false, shots);
            webTest(o, "C-syria-sw", shell, true, shots);
            try {
                Process pr = Runtime.getRuntime().exec(new String[]{"logcat", "-d", "-v", "time", "-t", "800"});
                ByteArrayOutputStream bo = new ByteArrayOutputStream();
                try (InputStream in = pr.getInputStream()) { byte[] b = new byte[16384]; int n; while ((n = in.read(b)) > 0) bo.write(b, 0, n); }
                o.append("\n\n== own logcat\n").append(bo.toString("UTF-8"));
            } catch (Throwable e) { o.append("\nLOGERR ").append(e); }
            for (int i = 0; i < shots.size(); i++) put("shot" + i + ".jpg", shots.get(i));
            put("web-" + Build.MODEL.replaceAll("[^A-Za-z0-9]", "") + ".txt", o.toString().getBytes(StandardCharsets.UTF_8));
            if (adbOn()) {
                try (dadb.Dadb d = adb()) {
                    o.append("\n\n== props\n").append(d.shell("getprop | grep -E 'version|product|hardware|board|platform|opengl|egl'").getAllOutput());
                    o.append("\n== webview\n").append(d.shell("dumpsys webviewupdate | head -40").getAllOutput());
                    o.append("\n== codecs\n").append(d.shell("cat /vendor/etc/media_codecs*.xml 2>/dev/null | grep -i 'MediaCodec name' | head -60").getAllOutput());
                    for (App x : list) {
                        if (x.pkg.equals(getPackageName()) || installed(x.pkg) < 0) continue;
                        ui.post(() -> head.setText("عم افحص " + x.name + "..."));
                        d.shell("logcat -c; am force-stop " + x.pkg + "; monkey -p " + x.pkg + " -c android.intent.category.LEANBACK_LAUNCHER 1 || monkey -p " + x.pkg + " 1");
                        Thread.sleep(14000);
                        o.append("\n\n==== ").append(x.pkg).append("\n");
                        o.append(d.shell("dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity' | head -3").getAllOutput());
                        o.append(d.shell("pidof " + x.pkg).getAllOutput());
                        o.append(d.shell("logcat -d -v time -t 700 *:I | grep -viE 'wifi|bluetooth|netd|thermal|audit' | tail -350").getAllOutput());
                        d.shell("am force-stop " + x.pkg);
                    }
                    d.shell("am start -n " + getPackageName() + "/.MainActivity");
                } catch (Throwable e) { o.append("\nADBERR ").append(e); }
            }
            boolean ok = false;
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(DIAG).openConnection();
                c.setRequestMethod("PUT");
                c.setDoOutput(true);
                c.setConnectTimeout(15000);
                c.setReadTimeout(30000);
                c.setRequestProperty("Filename", "diag-" + Build.MODEL.replaceAll("[^A-Za-z0-9]", "") + ".txt");
                try (OutputStream out = c.getOutputStream()) { out.write(o.toString().getBytes(StandardCharsets.UTF_8)); }
                ok = c.getResponseCode() == 200;
            } catch (Throwable ignored) {}
            final boolean sent = ok;
            final boolean a = adbOn();
            ui.post(() -> {
                head.setText(sent ? "خلص الفحص وانبعت ✔" : "خلص الفحص بس ما انبعت، تأكد من النت وجرّب مرة تانية");
                new AlertDialog.Builder(this).setTitle("فحص البوكس")
                        .setMessage(sent ? (a ? "انبعت التقرير. قول لـ Devin: خلص الفحص." : "انبعت تقرير ناقص لأنو ADB مسكّر. فعّل USB debugging من خيارات المطوّر وأعد الفحص.") : "ما انبعت التقرير.")
                        .setPositiveButton("تمام", null).show();
            });
        }).start();
    }

    private void put(String name, byte[] data) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(DIAG).openConnection();
            c.setRequestMethod("PUT");
            c.setDoOutput(true);
            c.setConnectTimeout(15000);
            c.setReadTimeout(30000);
            c.setRequestProperty("Filename", name);
            try (OutputStream out = c.getOutputStream()) { out.write(data); }
            c.getResponseCode();
        } catch (Throwable ignored) {}
    }

    private void webTest(StringBuilder o, String tag, String html, boolean sw, List<byte[]> shots) {
        final android.webkit.WebView[] w = new android.webkit.WebView[1];
        final StringBuffer log = new StringBuffer();
        ui.post(() -> {
            head.setText("عم افحص الشاشة " + tag + "...");
            try {
                android.webkit.WebView v = new android.webkit.WebView(this);
                w[0] = v;
                if (sw) v.setLayerType(View.LAYER_TYPE_SOFTWARE, null);
                android.webkit.WebSettings st = v.getSettings();
                st.setJavaScriptEnabled(true);
                st.setDomStorageEnabled(true);
                st.setMixedContentMode(android.webkit.WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
                v.setBackgroundColor(Color.BLUE);
                v.setWebChromeClient(new android.webkit.WebChromeClient() {
                    @Override public boolean onConsoleMessage(android.webkit.ConsoleMessage m) {
                        if (log.length() < 20000) log.append("\nCONSOLE ").append(m.messageLevel()).append(' ').append(m.message()).append(" @").append(m.lineNumber());
                        return true;
                    }
                });
                v.setWebViewClient(new android.webkit.WebViewClient() {
                    @Override public void onPageFinished(android.webkit.WebView x, String u) { log.append("\nFINISHED ").append(u.length() > 60 ? u.substring(0, 60) : u); }
                    @Override public void onReceivedError(android.webkit.WebView x, android.webkit.WebResourceRequest r, android.webkit.WebResourceError e) { log.append("\nNETERR ").append(e.getErrorCode()).append(' ').append(e.getDescription()).append(' ').append(r.getUrl()); }
                    @Override public boolean onRenderProcessGone(android.webkit.WebView x, android.webkit.RenderProcessGoneDetail d) { log.append("\nRENDER_GONE crash=").append(d.didCrash()); return true; }
                });
                ((ViewGroup) findViewById(android.R.id.content)).addView(v, new ViewGroup.LayoutParams(-1, -1));
                v.loadDataWithBaseURL("https://abormze.github.io/MTK-MEDIA/syria/", html, "text/html", "utf-8", null);
            } catch (Throwable e) { log.append("\nWVERR ").append(android.util.Log.getStackTraceString(e)); }
        });
        try { Thread.sleep(14000); } catch (InterruptedException ignored) {}
        final java.util.concurrent.CountDownLatch l = new java.util.concurrent.CountDownLatch(1);
        ui.post(() -> {
            try {
                View root = getWindow().getDecorView();
                android.graphics.Bitmap bm = android.graphics.Bitmap.createBitmap(Math.max(1, root.getWidth()), Math.max(1, root.getHeight()), android.graphics.Bitmap.Config.ARGB_8888);
                android.view.PixelCopy.request(getWindow(), bm, r -> {
                    try {
                        int dark = 0, total = 0;
                        java.util.Map<Integer, Integer> hist = new java.util.HashMap<>();
                        for (int y = 0; y < bm.getHeight(); y += 8) for (int x = 0; x < bm.getWidth(); x += 8) {
                            int p = bm.getPixel(x, y);
                            total++;
                            if (Color.red(p) + Color.green(p) + Color.blue(p) < 45) dark++;
                            int k = p & 0xFFE0E0E0;
                            hist.put(k, hist.getOrDefault(k, 0) + 1);
                        }
                        log.append("\nPIXELCOPY result=").append(r).append(" dark=").append(dark).append('/').append(total).append(" colors=").append(hist.size());
                        android.graphics.Bitmap sm = android.graphics.Bitmap.createScaledBitmap(bm, 640, Math.max(1, bm.getHeight() * 640 / Math.max(1, bm.getWidth())), true);
                        ByteArrayOutputStream bo = new ByteArrayOutputStream();
                        sm.compress(android.graphics.Bitmap.CompressFormat.JPEG, 70, bo);
                        shots.add(bo.toByteArray());
                    } catch (Throwable e) { log.append("\nPCERR ").append(e); }
                    l.countDown();
                }, ui);
            } catch (Throwable e) { log.append("\nPCERR ").append(e); l.countDown(); }
        });
        try { l.await(10, java.util.concurrent.TimeUnit.SECONDS); } catch (InterruptedException ignored) {}
        final java.util.concurrent.CountDownLatch l2 = new java.util.concurrent.CountDownLatch(1);
        ui.post(() -> {
            try { if (w[0] != null) { ((ViewGroup) w[0].getParent()).removeView(w[0]); w[0].destroy(); } } catch (Throwable ignored) {}
            l2.countDown();
        });
        try { l2.await(5, java.util.concurrent.TimeUnit.SECONDS); } catch (InterruptedException ignored) {}
        o.append("\n\n== WEBTEST ").append(tag).append(log);
    }

    private boolean adbOn() {
        try { return Settings.Global.getInt(getContentResolver(), Settings.Global.ADB_ENABLED, 0) == 1; } catch (Exception e) { return false; }
    }

    private void silentHelp() {
        if (shzReady()) {
            new AlertDialog.Builder(this).setTitle("التثبيت الصامت")
                    .setMessage("شغّال ✓ عن طريق Shizuku. اكبس «ثبّت الكل» وكل التطبيقات بتنصّب وبتتحدّث بصمت، والحذف كمان.")
                    .setPositiveButton("ثبّت الكل", (a, b) -> installAll()).setNegativeButton("إغلاق", null).show();
            return;
        }
        if (!isTv()) { phoneHelp(); return; }
        boolean dev = false;
        try { dev = Settings.Global.getInt(getContentResolver(), Settings.Global.DEVELOPMENT_SETTINGS_ENABLED, 0) == 1; } catch (Exception ignored) {}
        final boolean d = dev;
        String msg = adbOn()
                ? "التثبيت الصامت مفعّل. اكبس «ثبّت الكل»، وأول مرة بيطلع سؤال «السماح بتصحيح الأخطاء؟»: علّم «السماح دائماً من هذا الكمبيوتر» واكبس «سماح». بعدها كل التثبيت والتحديث بيصير بصمت."
                : d ? "مرة وحدة بس: شغّل «تصحيح أخطاء USB» (ADB debugging)، وإذا في «تصحيح الأخطاء عبر الشبكة» شغّلو كمان. ارجع عالمتجر واكبس «ثبّت الكل»، ولما يسألك علّم «السماح دائماً» واكبس «سماح»."
                : "مرة وحدة بس: بالصفحة يلي رح تنفتح، اكبس 7 مرات على «رقم الإصدار» (Build) لتنفتح «خيارات المطوّر». بعدين ارجع عالمتجر واكبس «التثبيت الصامت» كمان مرة.";
        AlertDialog.Builder b = new AlertDialog.Builder(this).setTitle("التثبيت الصامت").setMessage(msg).setNegativeButton("إغلاق", null);
        if (!adbOn()) b.setPositiveButton("فتح الإعدادات", (x, w) -> {
            try { startActivity(new Intent(d ? Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS : Settings.ACTION_DEVICE_INFO_SETTINGS)); }
            catch (Exception e) { try { startActivity(new Intent(Settings.ACTION_SETTINGS)); } catch (Exception ignored) {} }
        });
        else b.setPositiveButton("ثبّت الكل", (x, w) -> installAll());
        b.show();
    }

    private dadb.Dadb adb() throws Exception {
        File pv = new File(getFilesDir(), "adbkey"), pb = new File(getFilesDir(), "adbkey.pub");
        if (!pv.exists() || !pb.exists()) dadb.AdbKeyPair.generate(pv, pb);
        return dadb.Dadb.create("127.0.0.1", 5555, dadb.AdbKeyPair.read(pv, pb), 3000, 120000);
    }

    private static final String SHZ = "moe.shizuku.privileged.api";
    private Runnable afterPerm;

    private boolean isTv() { return getPackageManager().hasSystemFeature("android.software.leanback"); }

    private boolean shzRunning() { try { return rikka.shizuku.Shizuku.pingBinder(); } catch (Throwable e) { return false; } }

    private boolean shzReady() {
        try { return shzRunning() && rikka.shizuku.Shizuku.checkSelfPermission() == android.content.pm.PackageManager.PERMISSION_GRANTED; }
        catch (Throwable e) { return false; }
    }

    private boolean silentOk() { return shzReady() || (isTv() && adbOn()); }

    private boolean shzAsk(Runnable then) {
        if (!shzRunning() || shzReady()) return false;
        try { afterPerm = then; rikka.shizuku.Shizuku.requestPermission(7); return true; } catch (Throwable e) { return false; }
    }

    private String shz(File in, String... cmd) {
        try {
            java.lang.reflect.Method m = rikka.shizuku.Shizuku.class.getDeclaredMethod("newProcess", String[].class, String[].class, String.class);
            m.setAccessible(true);
            Process p = (Process) m.invoke(null, cmd, null, null);
            try (OutputStream o = p.getOutputStream()) {
                if (in != null) try (InputStream i = new FileInputStream(in)) { byte[] b = new byte[65536]; int n; while ((n = i.read(b)) > 0) o.write(b, 0, n); }
            }
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            try (InputStream i = p.getInputStream()) { byte[] b = new byte[4096]; int n; while ((n = i.read(b)) > 0) bo.write(b, 0, n); }
            p.waitFor();
            return bo.toString("UTF-8");
        } catch (Throwable e) { return ""; }
    }

    private boolean silent(File f) {
        if (shzReady() && shz(f, "pm", "install", "-r", "-i", getPackageName(), "-S", String.valueOf(f.length())).contains("Success")) return true;
        if (Boolean.FALSE.equals(adbOk) || !adbOn()) return false;
        try (dadb.Dadb d = adb()) { d.install(f); adbOk = true; return true; }
        catch (Throwable e) { if (adbOk == null) adbOk = false; return false; }
    }

    private void installSel() {
        if (current != null) { head.setText("في تنزيل شغّال حالياً، استنى ليخلص..."); return; }
        if (chosen.isEmpty()) { head.setText("حدّد تطبيق أو أكتر بالمربع ☐ يلي جنبو."); return; }
        if (shzAsk(this::installSel)) return;
        adbOk = null;
        queue.clear();
        for (App x : apps) if (chosen.contains(x.pkg) && x.remote >= 0 && (x.local < 0 || x.remote > x.local)) queue.add(x);
        if (queue.isEmpty()) { head.setText("التطبيقات المحدّدة مثبّتة ومحدّثة."); return; }
        next();
    }

    private void deleteApps(boolean onlySel) {
        if (onlySel && chosen.isEmpty()) { head.setText("حدّد تطبيق أو أكتر بالمربع ☐ يلي جنبو."); return; }
        final List<App> l = new ArrayList<>();
        StringBuilder names = new StringBuilder();
        for (App x : apps) if (installed(x.pkg) >= 0 && (!onlySel || chosen.contains(x.pkg))) { l.add(x); names.append("\n• ").append(x.name); }
        if (l.isEmpty()) { head.setText(onlySel ? "التطبيقات المحدّدة مش مثبّتة." : "ما في تطبيقات مثبّتة لتنحذف."); return; }
        new AlertDialog.Builder(this).setTitle("حذف " + l.size() + " تطبيق")
                .setMessage("رح ينحذفو هدول مع بياناتهم:" + names)
                .setPositiveButton("احذف", (d, w) -> startDelete(l))
                .setNegativeButton("إلغاء", null).show();
    }

    private void startDelete(List<App> l) {
        delQ.clear();
        delQ.addAll(l);
        head.setText("عم احذف " + l.size() + " تطبيق...");
        new Thread(() -> {
            if (shzReady()) {
                App x;
                while ((x = delQ.peek()) != null) {
                    final App y = x;
                    ui.post(() -> { if (y.status != null) y.status.setText("عم ينحذف..."); });
                    if (!shz(null, "pm", "uninstall", x.pkg).contains("Success")) break;
                    delQ.poll();
                }
            }
            if (!delQ.isEmpty() && adbOn()) {
                try (dadb.Dadb d = adb()) {
                    App x;
                    while ((x = delQ.peek()) != null) {
                        final App y = x;
                        ui.post(() -> { if (y.status != null) y.status.setText("عم ينحذف..."); });
                        d.uninstall(x.pkg);
                        delQ.poll();
                    }
                } catch (Throwable ignored) {}
            }
            ui.post(() -> { render(); nextDelete(); });
        }).start();
    }

    private void nextDelete() {
        App x = delQ.poll();
        if (x == null) { deleting = false; render(); return; }
        if (installed(x.pkg) < 0) { nextDelete(); return; }
        deleting = true;
        try { startActivity(new Intent(Intent.ACTION_DELETE, Uri.parse("package:" + x.pkg))); }
        catch (Exception e) { nextDelete(); }
    }

    private void phoneHelp() {
        boolean has = installed(SHZ) >= 0, run = shzRunning();
        String msg = !has
                ? "عالموبايل التثبيت الصامت بيشتغل عن طريق تطبيق Shizuku المجاني:\n1. نزّل Shizuku من Play (الزر تحت).\n2. شغّل الواي فاي، وافتح Shizuku واكبس «إقران» واتبع الخطوات (بتفعّل «خيارات المطوّر» ثم «تصحيح الأخطاء اللاسلكي»).\n3. اكبس «بدء» بـ Shizuku.\n4. ارجع عالمتجر واكبس «ثبّت الكل»، واكبس «سماح» لما يسألك."
                : !run
                ? "Shizuku مش شغّال. افتحو واكبس «بدء» (تحت «بدء التشغيل عبر تصحيح الأخطاء اللاسلكي»). إذا أول مرة، اكبس «إقران» قبلها. بعد كل إعادة تشغيل للموبايل لازم تكبس «بدء» مرة."
                : "Shizuku شغّال. اكبس «سماح» للمتجر، وبعدها كل التثبيت بيصير بصمت.";
        AlertDialog.Builder b = new AlertDialog.Builder(this).setTitle("التثبيت الصامت").setMessage(msg).setNegativeButton("إغلاق", null);
        if (!has) b.setPositiveButton("تنزيل Shizuku", (x, w) -> {
            try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=" + SHZ))); }
            catch (Exception e) { try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/apps/details?id=" + SHZ))); } catch (Exception ignored) {} }
        });
        else if (!run) b.setPositiveButton("فتح Shizuku", (x, w) -> {
            Intent i = getPackageManager().getLaunchIntentForPackage(SHZ);
            if (i != null) startActivity(i);
        });
        else b.setPositiveButton("سماح", (x, w) -> shzAsk(this::render));
        b.show();
    }

    private void installAll() {
        if (current != null) { head.setText("في تنزيل شغّال حالياً، استنى ليخلص..."); return; }
        if (shzAsk(this::installAll)) return;
        adbOk = null;
        queue.clear();
        for (App x : apps) if (x.remote >= 0 && (x.local < 0 || x.remote > x.local)) queue.add(x);
        next();
    }

    private boolean canInstall() {
        if (getPackageManager().canRequestPackageInstalls()) return true;
        new AlertDialog.Builder(this).setTitle("اسمح بالتثبيت")
                .setMessage("لازم تسمح لـ MTK STORE يثبّت تطبيقات. فعّلها وارجع اكبس «ثبّت الكل» كمان مرة.")
                .setPositiveButton("فتح الإعدادات", (d, w) -> {
                    try { startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName()))); }
                    catch (Exception e) { startActivity(new Intent(Settings.ACTION_SECURITY_SETTINGS)); }
                })
                .setNegativeButton("إلغاء", null).show();
        return false;
    }

    private void next() {
        current = queue.poll();
        if (current == null) { render(); return; }
        final App x = current;
        final int gen = ++dlGen;
        head.setText("عم نزّل " + x.name + "... " + (queue.isEmpty() ? "" : "(بعدو " + queue.size() + ")"));
        if (x.status != null) x.status.setText("عم ينزل 0%");
        if (x.btn != null) { x.btn.setEnabled(false); x.btn.setAlpha(.5f); }
        new Thread(() -> {
            File f = new File(getCacheDir(), "app_" + gen + ".apk");
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(x.apk + "?t=" + System.currentTimeMillis()).openConnection();
                c.setConnectTimeout(15000);
                c.setReadTimeout(30000);
                long total = c.getContentLengthLong();
                try (InputStream in = c.getInputStream(); OutputStream out = new FileOutputStream(f)) {
                    byte[] b = new byte[65536];
                    long done = 0;
                    int n, last = -1;
                    while ((n = in.read(b)) > 0) {
                        if (gen != dlGen) return;
                        out.write(b, 0, n);
                        done += n;
                        int pc = total > 0 ? (int) (done * 100 / total) : -1;
                        if (pc != last) {
                            last = pc;
                            final int v = pc;
                            ui.post(() -> { if (gen == dlGen && x.status != null) x.status.setText(v >= 0 ? "عم ينزل " + v + "%" : "عم ينزل..."); });
                        }
                    }
                }
            } catch (Exception e) {
                if (gen != dlGen) return;
                ui.post(() -> { if (x.status != null) x.status.setText("فشل التنزيل"); next(); });
                return;
            }
            if (gen != dlGen) return;
            ui.post(() -> { if (x.status != null) x.status.setText("عم يثبّت..."); });
            if (silent(f)) {
                ui.post(() -> { if (x.status != null) x.status.setText("انثبّت ✓"); ui.postDelayed(this::next, 300); });
                return;
            }
            ui.post(() -> {
                if (!canInstall()) { queue.clear(); current = null; return; }
                new Thread(() -> session(x, f)).start();
            });
        }).start();
    }

    private void session(App x, File f) {
        try {
            long total = f.length();
            PackageInstaller pi = getPackageManager().getPackageInstaller();
            PackageInstaller.SessionParams sp = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
            sp.setAppPackageName(x.pkg);
            if (Build.VERSION.SDK_INT >= 31) sp.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
            sp.setSize(total);
            int id = pi.createSession(sp);
            try (PackageInstaller.Session s = pi.openSession(id)) {
                try (InputStream in = new FileInputStream(f); OutputStream out = s.openWrite("app.apk", 0, total)) {
                    byte[] b = new byte[65536];
                    int n;
                    while ((n = in.read(b)) > 0) out.write(b, 0, n);
                    s.fsync(out);
                }
                Intent i = new Intent(this, MainActivity.class).setAction(ACTION).putExtra("pkg", x.pkg);
                PendingIntent pe = PendingIntent.getActivity(this, id, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE);
                s.commit(pe.getIntentSender());
            }
        } catch (Exception e) {
            ui.post(() -> { if (x.status != null) x.status.setText("ما انثبّت"); next(); });
        }
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        handle(i);
    }

    private void handle(Intent i) {
        if (i == null || !ACTION.equals(i.getAction())) return;
        int st = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (st == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirm = i.getParcelableExtra(Intent.EXTRA_INTENT);
            if (confirm != null) {
                confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try { startActivity(confirm); } catch (Exception e) { next(); }
            }
            return;
        }
        if (current != null && current.status != null)
            current.status.setText(st == PackageInstaller.STATUS_SUCCESS ? "انثبّت ✓" : "ما انثبّت");
        ui.postDelayed(this::next, 600);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (deleting) { ui.postDelayed(this::nextDelete, 400); return; }
        if (current == null && !apps.isEmpty()) render();
        if (current == null) load();
    }

    @Override
    protected void onPause() {
        super.onPause();
        ui.removeCallbacks(tick);
    }
}
