package com.mtk.tv;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.TextUtils;
import android.text.style.ForegroundColorSpan;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.AdapterView;
import android.widget.BaseAdapter;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.TextView;
import android.widget.Toast;

import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.datasource.DefaultDataSource;
import androidx.media3.datasource.DefaultHttpDataSource;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory;
import androidx.media3.ui.AspectRatioFrameLayout;
import androidx.media3.ui.PlayerView;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class MainActivity extends Activity {
    static final String PL_URL = "https://pastebin.com/raw/H9bMsVb5";
    static final String VERSION_URL = "https://abormze.github.io/MTK-MEDIA/tv/version.json";
    static final String UA = "Mozilla/5.0 (Linux; Android 12; TV) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36";
    static final int ACC = 0xFF1E9BFF, BG = 0xFF070A10, FAVC = 0xFFFFC53D;
    static final String FAV = "★ المفضلة", ALL = "كل القنوات";
    static final long REFRESH_MS = 5 * 60000L;

    static final class Ch { String name, url, group, ua, ref; int num; }

    private final Handler ui = new Handler(Looper.getMainLooper());
    private SharedPreferences sp;
    private ExoPlayer player;
    private PlayerView pv;
    private LinearLayout guide;
    private ListView gList, cList;
    private TextView clock, nowTv, groupTitle, osd, status, numView;
    private final List<Ch> all = new ArrayList<>();
    private final List<String> groups = new ArrayList<>();
    private final Map<String, List<Ch>> byGroup = new HashMap<>();
    private Set<String> favs = new HashSet<>();
    private List<Ch> shown = new ArrayList<>(), zap = new ArrayList<>();
    private String raw, shownGroup = ALL;
    private Ch cur;
    private int retries, mimeTry, resize;
    private boolean started;
    private long backAt;
    private final StringBuilder num = new StringBuilder();
    private Ad gAd, cAd;

    private int dp(float v) { return (int) (v * getResources().getDisplayMetrics().density + .5f); }

    private final Runnable clockTick = new Runnable() {
        @Override public void run() {
            clock.setText(new SimpleDateFormat("HH:mm", Locale.US).format(new Date()));
            ui.postDelayed(this, 20000);
        }
    };
    private final Runnable refreshTick = new Runnable() {
        @Override public void run() { fetch(); ui.postDelayed(this, REFRESH_MS); }
    };
    private final Runnable hideOsd = () -> osd.setVisibility(View.GONE);
    private final Runnable numGo = () -> {
        if (num.length() == 0) return;
        int n = Integer.parseInt(num.toString());
        num.setLength(0);
        numView.setVisibility(View.GONE);
        for (int i = 0; i < all.size(); i++) if (all.get(i).num == n) { play(all, i); return; }
        toast("ما في قناة رقم " + n);
    };
    private final Runnable retry = () -> { if (cur != null) start(cur); };

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        immersive();
        sp = getSharedPreferences("tv", MODE_PRIVATE);
        favs = new HashSet<>(sp.getStringSet("favs", new HashSet<>()));
        build();
        player = new ExoPlayer.Builder(this, new DefaultRenderersFactory(this).setEnableDecoderFallback(true)).build();
        pv.setPlayer(player);
        player.addListener(new Player.Listener() {
            @Override public void onPlaybackStateChanged(int st) {
                if (st == Player.STATE_READY) { retries = 0; status.setVisibility(View.GONE); }
                else if (st == Player.STATE_BUFFERING) showStatus("جاري التحميل…");
            }

            @Override public void onPlayerError(PlaybackException e) {
                if (e.errorCode == PlaybackException.ERROR_CODE_BEHIND_LIVE_WINDOW) {
                    player.seekToDefaultPosition(); player.prepare(); return;
                }
                if (mimeTry < 2 && retries == 0) { mimeTry++; start(cur); return; }
                retries++;
                mimeTry = 0;
                showStatus(retries > 3 ? "القناة مش شغّالة هلق، عم نرجع نجرّب…" : "عم نعيد الاتصال…");
                ui.removeCallbacks(retry);
                ui.postDelayed(retry, retries > 3 ? 20000 : 3000);
            }
        });
        String cached = sp.getString("pl", null);
        if (cached != null) apply(cached, false);
        ui.post(clockTick);
        ui.post(refreshTick);
        Updater.check(this, VERSION_URL);
    }

    private void immersive() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
    }

    private TextView text(float size, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setTextSize(size);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    private GradientDrawable round(int color, float r, int stroke) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(r));
        if (stroke != 0) g.setStroke(dp(2), stroke);
        return g;
    }

    private ListView list() {
        ListView l = new ListView(this);
        l.setDivider(new ColorDrawable(0x00000000));
        l.setDividerHeight(dp(2));
        l.setSelector(round(0xFF243B5E, 10, ACC));
        l.setDrawSelectorOnTop(false);
        l.setCacheColorHint(0);
        l.setVerticalScrollBarEnabled(false);
        l.setItemsCanFocus(false);
        l.setFocusable(true);
        l.setPadding(dp(6), dp(4), dp(6), dp(4));
        l.setClipToPadding(false);
        return l;
    }

    private void build() {
        FrameLayout root = new FrameLayout(this);
        root.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        root.setBackgroundColor(Color.BLACK);
        pv = new PlayerView(this);
        pv.setUseController(false);
        pv.setKeepScreenOn(true);
        pv.setShutterBackgroundColor(Color.BLACK);
        pv.setOnClickListener(v -> { if (guide.getVisibility() == View.VISIBLE) hideGuide(); else showGuide(); });
        root.addView(pv, new FrameLayout.LayoutParams(-1, -1));

        guide = new LinearLayout(this);
        guide.setOrientation(LinearLayout.VERTICAL);
        guide.setBackground(new GradientDrawable(GradientDrawable.Orientation.RIGHT_LEFT, new int[]{0xF7070A10, 0xF0070A10, 0x99070A10}));
        guide.setPadding(dp(18), dp(14), dp(18), dp(10));
        LinearLayout head = new LinearLayout(this);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView logo = text(26, Color.WHITE, true);
        SpannableString s = new SpannableString("MTK TV");
        s.setSpan(new ForegroundColorSpan(ACC), 4, 6, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        logo.setText(s);
        logo.setTextDirection(View.TEXT_DIRECTION_LTR);
        head.addView(logo);
        nowTv = text(15, 0xFFB8C2D9, false);
        nowTv.setSingleLine(true);
        nowTv.setEllipsize(TextUtils.TruncateAt.END);
        nowTv.setPadding(dp(24), 0, dp(24), 0);
        head.addView(nowTv, new LinearLayout.LayoutParams(0, -2, 1));
        clock = text(22, Color.WHITE, true);
        head.addView(clock);
        guide.addView(head, new LinearLayout.LayoutParams(-1, -2));

        int w = getResources().getDisplayMetrics().widthPixels;
        LinearLayout body = new LinearLayout(this);
        body.setPadding(0, dp(12), 0, 0);
        gList = list();
        gList.setLayoutParams(new LinearLayout.LayoutParams((int) (w * .24f), -1));
        body.addView(gList);
        View sep = new View(this);
        sep.setBackgroundColor(0x33FFFFFF);
        LinearLayout.LayoutParams sl = new LinearLayout.LayoutParams(dp(1), -1);
        sl.setMargins(dp(10), dp(6), dp(10), dp(6));
        body.addView(sep, sl);
        LinearLayout cCol = new LinearLayout(this);
        cCol.setOrientation(LinearLayout.VERTICAL);
        groupTitle = text(15, ACC, true);
        groupTitle.setPadding(dp(10), 0, dp(10), dp(6));
        cCol.addView(groupTitle);
        cList = list();
        cCol.addView(cList, new LinearLayout.LayoutParams(-1, 0, 1));
        body.addView(cCol, new LinearLayout.LayoutParams((int) (w * .36f), -1));
        TextView help = text(13, 0xFF8A93A8, false);
        help.setText("OK تشغيل  •  ☰ مفضلة  •  ▲▼ تقليب القنوات  •  أرقام للانتقال");
        help.setGravity(Gravity.BOTTOM | Gravity.START);
        help.setPadding(dp(20), 0, dp(10), dp(4));
        body.addView(help, new LinearLayout.LayoutParams(0, -1, 1));
        guide.addView(body, new LinearLayout.LayoutParams(-1, 0, 1));
        root.addView(guide, new FrameLayout.LayoutParams(-1, -1));

        gAd = new Ad(false);
        cAd = new Ad(true);
        gList.setAdapter(gAd);
        cList.setAdapter(cAd);
        gList.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> p, View v, int pos, long id) { if (gList.hasFocus()) showGroup(groups.get(pos), -1); }
            @Override public void onNothingSelected(AdapterView<?> p) { }
        });
        gList.setOnItemClickListener((p, v, pos, id) -> { showGroup(groups.get(pos), -1); cList.requestFocus(); cList.setSelection(0); });
        cList.setOnItemClickListener((p, v, pos, id) -> {
            if (cur != null && shown.get(pos) == cur && player.isPlaying()) { hideGuide(); return; }
            play(new ArrayList<>(shown), pos);
            hideGuide();
        });
        cList.setOnItemLongClickListener((p, v, pos, id) -> { toggleFav(shown.get(pos)); return true; });

        osd = text(18, Color.WHITE, true);
        osd.setBackground(round(0xE6070A10, 14, ACC));
        osd.setPadding(dp(22), dp(12), dp(22), dp(12));
        osd.setVisibility(View.GONE);
        FrameLayout.LayoutParams ol = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        ol.bottomMargin = dp(36);
        root.addView(osd, ol);
        status = text(17, Color.WHITE, false);
        status.setBackground(round(0xCC000000, 12, 0));
        status.setPadding(dp(20), dp(10), dp(20), dp(10));
        status.setVisibility(View.GONE);
        root.addView(status, new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER));
        numView = text(44, Color.WHITE, true);
        numView.setBackground(round(0xE6070A10, 14, ACC));
        numView.setPadding(dp(22), dp(6), dp(22), dp(6));
        numView.setVisibility(View.GONE);
        FrameLayout.LayoutParams nl = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START);
        nl.setMargins(dp(30), dp(30), dp(30), dp(30));
        root.addView(numView, nl);
        setContentView(root);
    }

    final class Ad extends BaseAdapter {
        final boolean chan;
        Ad(boolean chan) { this.chan = chan; }
        @Override public int getCount() { return chan ? shown.size() : groups.size(); }
        @Override public Object getItem(int i) { return chan ? shown.get(i) : groups.get(i); }
        @Override public long getItemId(int i) { return i; }
        @Override public View getView(int i, View v, ViewGroup parent) {
            TextView t = v instanceof TextView ? (TextView) v : text(chan ? 18 : 17, Color.WHITE, true);
            t.setSingleLine(true);
            t.setEllipsize(TextUtils.TruncateAt.END);
            t.setPadding(dp(14), dp(11), dp(14), dp(11));
            t.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
            if (chan) {
                Ch c = shown.get(i);
                boolean on = c == cur, fav = favs.contains(c.name);
                String n = String.format(Locale.US, "%3d", c.num);
                SpannableString s = new SpannableString((on ? "▶ " : "") + n + "    " + c.name + (fav ? "  ★" : ""));
                s.setSpan(new ForegroundColorSpan(on ? ACC : 0xFF8A93A8), 0, (on ? 2 : 0) + n.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                if (fav) s.setSpan(new ForegroundColorSpan(FAVC), s.length() - 1, s.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                t.setText(s);
                t.setTextDirection(View.TEXT_DIRECTION_LTR);
                t.setTextColor(on ? ACC : Color.WHITE);
            } else {
                String g = groups.get(i);
                List<Ch> l = list(g);
                t.setText(g + "  (" + l.size() + ")");
                t.setTextDirection(View.TEXT_DIRECTION_ANY_RTL);
                t.setTextColor(g.equals(shownGroup) ? ACC : Color.WHITE);
            }
            return t;
        }
    }

    private List<Ch> list(String g) {
        if (ALL.equals(g)) return all;
        if (FAV.equals(g)) {
            List<Ch> l = new ArrayList<>();
            for (Ch c : all) if (favs.contains(c.name)) l.add(c);
            return l;
        }
        List<Ch> l = byGroup.get(g);
        return l == null ? new ArrayList<>() : l;
    }

    private void showGroup(String g, int sel) {
        shownGroup = g;
        shown = new ArrayList<>(list(g));
        groupTitle.setText(g);
        cAd.notifyDataSetChanged();
        gAd.notifyDataSetChanged();
        if (sel >= 0) cList.setSelection(sel);
    }

    private void showGuide() {
        guide.setVisibility(View.VISIBLE);
        osd.setVisibility(View.GONE);
        status.setVisibility(View.GONE);
        String g = cur != null && shown.contains(cur) ? shownGroup : (cur != null ? cur.group : shownGroup);
        if (!groups.contains(g)) g = ALL;
        int gi = groups.indexOf(g);
        showGroup(g, Math.max(0, shown.indexOf(cur)));
        gList.setSelection(Math.max(0, gi));
        cList.requestFocus();
        cList.setSelection(Math.max(0, shown.indexOf(cur)));
    }

    private void hideGuide() {
        if (cur == null) return;
        guide.setVisibility(View.GONE);
        if (player.getPlaybackState() != Player.STATE_READY && status.getText().length() > 0) status.setVisibility(View.VISIBLE);
        pv.requestFocus();
        immersive();
    }

    private void toggleFav(Ch c) {
        if (!favs.remove(c.name)) { favs.add(c.name); toast("انضافت للمفضلة: " + c.name); }
        else toast("انشالت من المفضلة: " + c.name);
        sp.edit().putStringSet("favs", new HashSet<>(favs)).apply();
        rebuildGroups();
        if (FAV.equals(shownGroup)) showGroup(FAV, -1); else { cAd.notifyDataSetChanged(); gAd.notifyDataSetChanged(); }
    }

    private void rebuildGroups() {
        String keep = shownGroup;
        groups.clear();
        boolean hasFav = false;
        for (Ch c : all) if (favs.contains(c.name)) { hasFav = true; break; }
        if (hasFav) groups.add(FAV);
        groups.add(ALL);
        groups.addAll(byGroup.keySet());
        if (!groups.contains(keep)) keep = ALL;
        shownGroup = keep;
        gAd.notifyDataSetChanged();
    }

    private void showStatus(String t) { status.setText(t); status.setVisibility(guide.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE); }

    private void toast(String t) { Toast.makeText(this, t, Toast.LENGTH_SHORT).show(); }

    static List<Ch> parse(String s) {
        List<Ch> out = new ArrayList<>();
        Pattern gt = Pattern.compile("group-title=\"([^\"]*)\"");
        String group = "عام", name = null, gAttr = null, ua = null, ref = null;
        boolean header = false;
        s = s.replaceAll("(?<=\\S)[ \\t]*#EXTINF", "\n#EXTINF");
        for (String line : s.split("\\r?\\n")) {
            line = line.trim();
            if (line.isEmpty() || line.startsWith("#EXTM3U")) continue;
            if (line.startsWith("#EXTINF")) {
                int comma = -1;
                boolean q = false;
                for (int i = 0; i < line.length(); i++) {
                    char ch = line.charAt(i);
                    if (ch == '"') q = !q;
                    else if (ch == ',' && !q) { comma = i; break; }
                }
                name = comma >= 0 ? line.substring(comma + 1).trim() : "";
                Matcher m = gt.matcher(line);
                gAttr = m.find() ? m.group(1).trim() : null;
                header = name.matches("^\\|{2,}.*") || name.matches(".*\\|{3,}$");
                if (header) {
                    String g = name.replaceAll("\\|", " ").replaceAll("\\s+", " ").trim();
                    if (!g.isEmpty()) group = g;
                }
            } else if (line.startsWith("#EXTVLCOPT:http-user-agent=")) {
                ua = line.substring(27).trim();
            } else if (line.startsWith("#EXTVLCOPT:http-referrer=")) {
                ref = line.substring(25).trim();
            } else if (!line.startsWith("#")) {
                if (name == null || header) { name = null; header = false; ua = ref = null; continue; }
                Ch c = new Ch();
                String u = line;
                int bar = u.indexOf('|');
                if (bar > 0) {
                    for (String kv : u.substring(bar + 1).split("&")) {
                        int e = kv.indexOf('=');
                        if (e <= 0) continue;
                        String k = kv.substring(0, e).trim().toLowerCase(Locale.US), v = kv.substring(e + 1).trim();
                        if (k.equals("user-agent")) ua = v;
                        else if (k.equals("referer") || k.equals("referrer")) ref = v;
                    }
                    u = u.substring(0, bar);
                }
                c.url = u;
                c.name = name.isEmpty() ? "قناة " + (out.size() + 1) : name;
                c.group = gAttr != null && !gAttr.isEmpty() ? gAttr : group;
                c.ua = ua;
                c.ref = ref;
                c.num = out.size() + 1;
                out.add(c);
                name = null; ua = ref = null; gAttr = null;
            }
        }
        return out;
    }

    private void apply(String text, boolean live) {
        List<Ch> p = parse(text);
        if (p.isEmpty()) return;
        boolean first = raw == null;
        int before = all.size();
        raw = text;
        String curUrl = cur != null ? cur.url : null, curName = cur != null ? cur.name : null;
        all.clear();
        all.addAll(p);
        byGroup.clear();
        for (Ch c : all) {
            List<Ch> l = byGroup.get(c.group);
            if (l == null) byGroup.put(c.group, l = new ArrayList<>());
            l.add(c);
        }
        if (cur != null) {
            Ch hit = null;
            for (Ch c : all) if (c.name.equals(curName)) { hit = c; break; }
            if (hit == null) for (Ch c : all) if (c.url.equals(curUrl)) { hit = c; break; }
            if (hit != null) {
                boolean changed = !hit.url.equals(curUrl);
                cur = hit;
                zap = list(cur.group);
                if (changed) start(cur);
            }
        }
        rebuildGroups();
        showGroup(shownGroup, -1);
        if (live && !first) toast("تحدّثت القنوات: " + all.size() + " قناة" + (all.size() > before ? " (+" + (all.size() - before) + ")" : ""));
        if (!started) {
            started = true;
            String last = sp.getString("last", "");
            int idx = 0;
            for (int i = 0; i < all.size(); i++) if (all.get(i).name.equals(last)) { idx = i; break; }
            Ch c = all.get(idx);
            List<Ch> g = list(c.group);
            play(g, g.indexOf(c));
            if (last.isEmpty()) showGuide(); else hideGuide();
        }
    }

    private void fetch() {
        new Thread(() -> {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(PL_URL + "?t=" + System.currentTimeMillis()).openConnection();
                c.setConnectTimeout(12000);
                c.setReadTimeout(20000);
                c.setUseCaches(false);
                c.setRequestProperty("User-Agent", UA);
                c.setRequestProperty("Cache-Control", "no-cache");
                if (c.getResponseCode() != 200) return;
                ByteArrayOutputStream bo = new ByteArrayOutputStream();
                try (InputStream in = c.getInputStream()) {
                    byte[] b = new byte[16384];
                    int n;
                    while ((n = in.read(b)) > 0) bo.write(b, 0, n);
                }
                String t = bo.toString("UTF-8");
                if (!t.contains("#EXTINF")) return;
                android.util.Log.i("MTKTV", "playlist " + t.length());
                runOnUiThread(() -> {
                    if (t.equals(raw)) return;
                    sp.edit().putString("pl", t).apply();
                    apply(t, true);
                });
            } catch (Exception ignored) {
                runOnUiThread(() -> { if (raw == null) showStatus("ما في اتصال، عم نرجع نجرّب…"); });
            }
        }).start();
    }

    private void play(List<Ch> list, int pos) {
        if (list.isEmpty()) return;
        pos = ((pos % list.size()) + list.size()) % list.size();
        zap = list;
        cur = list.get(pos);
        sp.edit().putString("last", cur.name).apply();
        retries = 0;
        mimeTry = 0;
        start(cur);
        nowTv.setText("يعرض الآن:  " + cur.num + "  " + cur.name);
        osd.setText(cur.num + "    " + cur.name + "    •    " + cur.group);
        osd.setVisibility(guide.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE);
        ui.removeCallbacks(hideOsd);
        ui.postDelayed(hideOsd, 4000);
        cAd.notifyDataSetChanged();
    }

    private void start(Ch c) {
        ui.removeCallbacks(retry);
        DefaultHttpDataSource.Factory http = new DefaultHttpDataSource.Factory()
                .setUserAgent(c.ua != null ? c.ua : UA)
                .setAllowCrossProtocolRedirects(true)
                .setConnectTimeoutMs(12000)
                .setReadTimeoutMs(15000);
        if (c.ref != null) {
            Map<String, String> h = new LinkedHashMap<>();
            h.put("Referer", c.ref);
            http.setDefaultRequestProperties(h);
        }
        MediaItem.Builder b = new MediaItem.Builder().setUri(c.url);
        String lu = c.url.toLowerCase(Locale.US);
        boolean hls = lu.contains(".m3u8") || lu.contains("m3u8");
        if (mimeTry == 1) b.setMimeType(hls ? MimeTypes.VIDEO_MP2T : MimeTypes.APPLICATION_M3U8);
        else if (mimeTry == 2) b.setMimeType(null);
        else if (hls) b.setMimeType(MimeTypes.APPLICATION_M3U8);
        b.setLiveConfiguration(new MediaItem.LiveConfiguration.Builder().setTargetOffsetMs(8000).build());
        player.setMediaSource(new DefaultMediaSourceFactory(new DefaultDataSource.Factory(this, http)).createMediaSource(b.build()));
        player.prepare();
        player.setPlayWhenReady(true);
        showStatus("جاري التحميل…");
    }

    private void step(int d) {
        if (cur == null) return;
        int i = zap.indexOf(cur);
        if (i < 0) { zap = all; i = all.indexOf(cur); }
        play(zap, i + d);
    }

    private void digit(int d) {
        if (num.length() >= 4) num.setLength(0);
        num.append(d);
        numView.setText(num);
        numView.setVisibility(View.VISIBLE);
        ui.removeCallbacks(numGo);
        ui.postDelayed(numGo, 1600);
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent e) {
        int k = e.getKeyCode();
        if (e.getAction() != KeyEvent.ACTION_DOWN) return super.dispatchKeyEvent(e);
        if (k >= KeyEvent.KEYCODE_0 && k <= KeyEvent.KEYCODE_9) { digit(k - KeyEvent.KEYCODE_0); return true; }
        if (k >= KeyEvent.KEYCODE_NUMPAD_0 && k <= KeyEvent.KEYCODE_NUMPAD_9) { digit(k - KeyEvent.KEYCODE_NUMPAD_0); return true; }
        if (k == KeyEvent.KEYCODE_CHANNEL_UP) { step(1); return true; }
        if (k == KeyEvent.KEYCODE_CHANNEL_DOWN) { step(-1); return true; }
        boolean g = guide.getVisibility() == View.VISIBLE;
        if (g) {
            if ((k == KeyEvent.KEYCODE_MENU || k == KeyEvent.KEYCODE_PROG_YELLOW) && cList.hasFocus()) {
                int p = cList.getSelectedItemPosition();
                if (p >= 0 && p < shown.size()) toggleFav(shown.get(p));
                return true;
            }
            return super.dispatchKeyEvent(e);
        }
        switch (k) {
            case KeyEvent.KEYCODE_DPAD_UP: step(-1); return true;
            case KeyEvent.KEYCODE_DPAD_DOWN: step(1); return true;
            case KeyEvent.KEYCODE_DPAD_CENTER:
            case KeyEvent.KEYCODE_ENTER:
            case KeyEvent.KEYCODE_DPAD_LEFT:
            case KeyEvent.KEYCODE_DPAD_RIGHT:
            case KeyEvent.KEYCODE_GUIDE:
                showGuide(); return true;
            case KeyEvent.KEYCODE_INFO:
                if (cur != null) { osd.setVisibility(View.VISIBLE); ui.removeCallbacks(hideOsd); ui.postDelayed(hideOsd, 4000); }
                return true;
            case KeyEvent.KEYCODE_MENU:
            case KeyEvent.KEYCODE_PROG_RED:
                resize = (resize + 1) % 3;
                int[] modes = {AspectRatioFrameLayout.RESIZE_MODE_FIT, AspectRatioFrameLayout.RESIZE_MODE_FILL, AspectRatioFrameLayout.RESIZE_MODE_ZOOM};
                pv.setResizeMode(modes[resize]);
                toast(new String[]{"حجم أصلي", "ملء الشاشة", "تكبير"}[resize]);
                return true;
            default: return super.dispatchKeyEvent(e);
        }
    }

    @Override
    public void onBackPressed() {
        if (num.length() > 0) { num.setLength(0); numView.setVisibility(View.GONE); return; }
        if (guide.getVisibility() != View.VISIBLE) { showGuide(); return; }
        if (gList.hasFocus()) { cList.requestFocus(); return; }
        if (cur != null && player.isPlaying() && System.currentTimeMillis() - backAt > 2500) {
            backAt = System.currentTimeMillis();
            hideGuide();
            toast("اكبس رجوع مرتين ورا بعض للخروج");
            return;
        }
        if (System.currentTimeMillis() - backAt < 2500) { finish(); return; }
        backAt = System.currentTimeMillis();
        toast("اكبس رجوع كمان مرة للخروج");
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        Updater.handle(this, i);
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (cur != null && player != null && player.getPlaybackState() == Player.STATE_IDLE) start(cur);
    }

    @Override
    protected void onResume() {
        super.onResume();
        immersive();
        fetch();
    }

    @Override
    protected void onStop() {
        super.onStop();
        if (player != null) player.stop();
    }

    @Override
    protected void onDestroy() {
        ui.removeCallbacksAndMessages(null);
        if (player != null) { player.release(); player = null; }
        super.onDestroy();
    }
}
