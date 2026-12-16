package com.mtk.tvonair;

import android.app.Activity;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputType;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.OptIn;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.datasource.DefaultHttpDataSource;
import androidx.media3.exoplayer.DefaultLoadControl;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.hls.HlsMediaSource;
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory;
import androidx.media3.ui.AspectRatioFrameLayout;
import androidx.media3.ui.PlayerView;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@OptIn(markerClass = UnstableApi.class)
public class MainActivity extends Activity {

    private static final String VERSION_URL = "https://abormze.github.io/MTK-MEDIA/tvonair/version.json";
    private static final String PASTEBIN_URL = "https://pastebin.com/raw/H9bMsVb5";
    private static final String PLAYER_UA = "MTK-TV-GREEN/2.0 (Android; TVonair 3+)";

    // TVonair 3+ Purple / Midnight Indigo Palette
    private static final int C_BG       = 0xFF090814;
    private static final int C_SURFACE  = 0xFF131126;
    private static final int C_CARD     = 0xFF1A1633;
    private static final int C_CARD_ON  = 0xFF2B2152;
    private static final int C_PURPLE   = 0xFF8B5CF6;
    private static final int C_PURPLE2  = 0xFFA855F7;
    private static final int C_LAVENDER = 0xFFC4B5FD;
    private static final int C_TEXT     = 0xFFF8FAFC;
    private static final int C_MUTED    = 0xFF94A3B8;
    private static final int C_BORDER   = 0x338B5CF6;

    private static final class Channel {
        int num;
        String id;      // opaqueId for panel, or "pb_N"
        String name;
        String group;
        String kind;    // live | movie | episode | radio
        String directUrl; // non-null for pastebin
        boolean fromPanel;
    }

    private MtkPanelClient panel;
    private SharedPreferences prefs;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService bg = Executors.newCachedThreadPool();

    private final List<Channel> allLive = new ArrayList<>();
    private final List<Channel> allMovies = new ArrayList<>();
    private final List<Channel> allSeries = new ArrayList<>();
    private final List<Channel> filtered = new ArrayList<>();
    private final List<String> categories = new ArrayList<>();
    private final Set<String> favNames = new HashSet<>();
    private final List<String> recentNames = new ArrayList<>();

    private String activeTab = "live"; // home | live | movies | series | fav | settings
    private String activeCategory = "الكل";
    private String searchQuery = "";
    private Channel currentChannel = null;
    private boolean isFullscreen = false;
    private int aspectIdx = 0;
    private int retryCount = 0;

    // Views
    private FrameLayout root;
    private View loginOverlay;
    private LinearLayout mainShell;
    private LinearLayout navRail;
    private FrameLayout contentArea;
    private FrameLayout previewHost;
    private FrameLayout fullscreenHost;
    private PlayerView playerView;
    private ExoPlayer player;
    private TextView fpView;

    // Fullscreen HUD
    private LinearLayout fsHud;
    private TextView fsTitle;
    private TextView fsStatus;
    private Button fsFavBtn;
    private Button fsAspectBtn;
    private final Runnable hideHudTask = () -> { if (fsHud != null) fsHud.setVisibility(View.GONE); };

    // Live TV pane views
    private LinearLayout catContainer;
    private ListView chListView;
    private ChannelAdapter chAdapter;
    private TextView previewTitle;
    private TextView previewStatus;
    private Button previewFavBtn;
    private EditText searchBox;

    private final Runnable hbTask = new Runnable() {
        @Override public void run() {
            if (panel != null && panel.isActivated()) {
                final String op = (currentChannel != null && currentChannel.fromPanel) ? currentChannel.id : "";
                bg.execute(() -> {
                    MtkPanelClient.FingerprintMsg fp = panel.sendHeartbeat(op);
                    if (fp != null && fp.text != null && !fp.text.isEmpty()) {
                        ui.post(() -> showFingerprint(fp));
                    }
                });
            }
            ui.postDelayed(this, 20000);
        }
    };

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    private GradientDrawable box(int fill, int stroke, int radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(radiusDp));
        if (stroke != 0) d.setStroke(dp(1), stroke);
        return d;
    }

    private GradientDrawable gradBox(int c1, int c2, int radiusDp) {
        GradientDrawable d = new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT, new int[]{c1, c2});
        d.setCornerRadius(dp(radiusDp));
        return d;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        prefs = getSharedPreferences("tvonair_prefs", MODE_PRIVATE);
        panel = new MtkPanelClient(this);
        aspectIdx = prefs.getInt("aspect_idx", 0);
        favNames.addAll(prefs.getStringSet("favs", Collections.emptySet()));
        String rec = prefs.getString("recents", "");
        if (!rec.isEmpty()) {
            for (String s : rec.split("\n")) if (!s.trim().isEmpty()) recentNames.add(s.trim());
        }

        buildRootUi();
        setContentView(root);
        initPlayer();
        Updater.check(this, VERSION_URL);

        if (panel.isActivated()) {
            showMainShell();
            loadAllContent(false);
        } else {
            showLoginOverlay();
        }
        ui.postDelayed(hbTask, 8000);
    }

    private void buildRootUi() {
        root = new FrameLayout(this);
        root.setBackgroundColor(C_BG);
        root.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        root.setFitsSystemWindows(true);

        // Main shell
        mainShell = new LinearLayout(this);
        mainShell.setOrientation(LinearLayout.VERTICAL);
        mainShell.setVisibility(View.GONE);

        // Top Riva-style header + navigation rail
        LinearLayout topBar = new LinearLayout(this);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setBackgroundColor(C_SURFACE);
        topBar.setPadding(dp(14), dp(8), dp(14), dp(8));

        // Brand badge: [TV] onair 3+
        LinearLayout brand = new LinearLayout(this);
        brand.setOrientation(LinearLayout.HORIZONTAL);
        brand.setGravity(Gravity.CENTER_VERTICAL);
        TextView tvBadge = new TextView(this);
        tvBadge.setText("TV");
        tvBadge.setTextColor(Color.WHITE);
        tvBadge.setTextSize(13);
        tvBadge.setTypeface(Typeface.DEFAULT_BOLD);
        tvBadge.setPadding(dp(8), dp(3), dp(8), dp(3));
        tvBadge.setBackground(gradBox(C_PURPLE, C_PURPLE2, 7));
        brand.addView(tvBadge);

        TextView brandTxt = new TextView(this);
        brandTxt.setText("  onair 3+");
        brandTxt.setTextColor(Color.WHITE);
        brandTxt.setTextSize(18);
        brandTxt.setTypeface(Typeface.DEFAULT_BOLD);
        brand.addView(brandTxt);
        topBar.addView(brand);

        HorizontalScrollView navScroll = new HorizontalScrollView(this);
        navScroll.setHorizontalScrollBarEnabled(false);
        LinearLayout.LayoutParams nsp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        nsp.setMarginStart(dp(14));
        navScroll.setLayoutParams(nsp);

        navRail = new LinearLayout(this);
        navRail.setOrientation(LinearLayout.HORIZONTAL);
        navRail.setGravity(Gravity.CENTER_VERTICAL);
        navScroll.addView(navRail);
        topBar.addView(navScroll);

        mainShell.addView(topBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        contentArea = new FrameLayout(this);
        mainShell.addView(contentArea, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        root.addView(mainShell, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // Fullscreen host
        fullscreenHost = new FrameLayout(this);
        fullscreenHost.setBackgroundColor(Color.BLACK);
        fullscreenHost.setVisibility(View.GONE);
        root.addView(fullscreenHost, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // Fullscreen HUD overlay
        buildFullscreenHud();
        fullscreenHost.addView(fsHud);

        // Watermark Fingerprint OSD
        fpView = new TextView(this);
        fpView.setTextColor(0xFFFDE047);
        fpView.setTextSize(13);
        fpView.setTypeface(Typeface.DEFAULT_BOLD);
        fpView.setBackground(box(0xB8000000, 0, 8));
        fpView.setPadding(dp(10), dp(4), dp(10), dp(4));
        fpView.setVisibility(View.GONE);
        FrameLayout.LayoutParams fpp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.START);
        fpp.setMargins(dp(16), dp(16), dp(16), dp(16));
        root.addView(fpView, fpp);

        // Shared PlayerView
        playerView = new PlayerView(this);
        playerView.setUseController(false);
        playerView.setKeepScreenOn(true);
        playerView.setShutterBackgroundColor(Color.BLACK);
        playerView.setOnClickListener(v -> {
            if (isFullscreen) toggleFsHud();
            else enterFullscreen();
        });
    }

    private void buildFullscreenHud() {
        fsHud = new LinearLayout(this);
        fsHud.setOrientation(LinearLayout.VERTICAL);
        fsHud.setGravity(Gravity.BOTTOM);
        fsHud.setVisibility(View.GONE);
        fsHud.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.VERTICAL);
        bar.setBackgroundColor(0xD8090814);
        bar.setPadding(dp(18), dp(14), dp(18), dp(16));

        LinearLayout topRow = new LinearLayout(this);
        topRow.setOrientation(LinearLayout.HORIZONTAL);
        topRow.setGravity(Gravity.CENTER_VERTICAL);

        fsTitle = new TextView(this);
        fsTitle.setTextColor(Color.WHITE);
        fsTitle.setTextSize(18);
        fsTitle.setTypeface(Typeface.DEFAULT_BOLD);
        fsTitle.setSingleLine(true);
        fsTitle.setEllipsize(TextUtils.TruncateAt.END);
        topRow.addView(fsTitle, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        fsStatus = new TextView(this);
        fsStatus.setTextColor(C_LAVENDER);
        fsStatus.setTextSize(13);
        fsStatus.setTypeface(Typeface.DEFAULT_BOLD);
        topRow.addView(fsStatus);
        bar.addView(topRow);

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams ap = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ap.topMargin = dp(10);
        actions.setLayoutParams(ap);

        Button prevBtn = hudBtn("◀ السابقة", v -> zapChannel(-1));
        Button nextBtn = hudBtn("التالية ▶", v -> zapChannel(1));
        fsAspectBtn = hudBtn("الأبعاد: " + aspectLabel(), v -> cycleAspect());
        fsFavBtn = hudBtn("★ مفضلة", v -> toggleFavorite(currentChannel));
        Button exitBtn = hudBtn("القائمة", v -> exitFullscreen());

        actions.addView(prevBtn);
        actions.addView(nextBtn);
        actions.addView(fsAspectBtn);
        actions.addView(fsFavBtn);
        actions.addView(exitBtn);
        bar.addView(actions);

        fsHud.addView(bar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
    }

    private Button hudBtn(String label, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setTextSize(13);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setBackground(box(C_CARD_ON, C_PURPLE, 10));
        b.setPadding(dp(12), dp(6), dp(12), dp(6));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.setMarginEnd(dp(8));
        b.setLayoutParams(lp);
        b.setOnClickListener(v -> {
            click.onClick(v);
            showFsHudBrief();
        });
        return b;
    }

    private void showLoginOverlay() {
        mainShell.setVisibility(View.GONE);
        if (loginOverlay != null) root.removeView(loginOverlay);

        FrameLayout wrap = new FrameLayout(this);
        wrap.setBackgroundColor(C_BG);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        card.setBackground(box(C_SURFACE, C_PURPLE, 18));
        card.setPadding(dp(26), dp(28), dp(26), dp(26));

        // Logo header
        LinearLayout logoRow = new LinearLayout(this);
        logoRow.setOrientation(LinearLayout.HORIZONTAL);
        logoRow.setGravity(Gravity.CENTER);
        TextView tvB = new TextView(this);
        tvB.setText("TV");
        tvB.setTextColor(Color.WHITE);
        tvB.setTextSize(20);
        tvB.setTypeface(Typeface.DEFAULT_BOLD);
        tvB.setPadding(dp(12), dp(5), dp(12), dp(5));
        tvB.setBackground(gradBox(C_PURPLE, C_PURPLE2, 10));
        logoRow.addView(tvB);

        TextView title = new TextView(this);
        title.setText("  onair 3+");
        title.setTextColor(Color.WHITE);
        title.setTextSize(26);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        logoRow.addView(title);
        card.addView(logoRow);

        TextView sub = new TextView(this);
        sub.setText("أدخل كود التفعيل للاتصال بسيرفر MTK Panel");
        sub.setTextColor(C_LAVENDER);
        sub.setTextSize(14);
        sub.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sp.topMargin = dp(10);
        sp.bottomMargin = dp(18);
        card.addView(sub, sp);

        EditText codeInput = new EditText(this);
        codeInput.setHint("Active Code");
        codeInput.setHintTextColor(C_MUTED);
        codeInput.setTextColor(Color.WHITE);
        codeInput.setTextSize(20);
        codeInput.setGravity(Gravity.CENTER);
        codeInput.setInputType(InputType.TYPE_CLASS_NUMBER);
        codeInput.setImeOptions(EditorInfo.IME_ACTION_DONE);
        codeInput.setBackground(box(C_BG, C_PURPLE, 12));
        codeInput.setPadding(dp(14), dp(14), dp(14), dp(14));
        card.addView(codeInput, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView errTxt = new TextView(this);
        errTxt.setTextColor(0xFFFBBF24);
        errTxt.setTextSize(13);
        errTxt.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams ep = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ep.topMargin = dp(10);
        card.addView(errTxt, ep);

        Button actBtn = new Button(this);
        actBtn.setText("تفعيل الآن");
        actBtn.setAllCaps(false);
        actBtn.setTextColor(Color.WHITE);
        actBtn.setTextSize(16);
        actBtn.setTypeface(Typeface.DEFAULT_BOLD);
        actBtn.setBackground(gradBox(C_PURPLE, C_PURPLE2, 12));
        actBtn.setPadding(dp(16), dp(14), dp(16), dp(14));
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        bp.topMargin = dp(12);
        card.addView(actBtn, bp);

        View.OnClickListener doActivate = v -> {
            String code = codeInput.getText().toString().trim();
            if (code.isEmpty()) {
                errTxt.setText("يرجى إدخال كود التفعيل");
                return;
            }
            actBtn.setEnabled(false);
            errTxt.setText("جاري التفعيل...");
            bg.execute(() -> {
                String res = panel.activate(code);
                ui.post(() -> {
                    if (res == null) {
                        if (loginOverlay != null) {
                            root.removeView(loginOverlay);
                            loginOverlay = null;
                        }
                        showMainShell();
                        loadAllContent(false);
                    } else {
                        errTxt.setText("❌ " + res);
                        actBtn.setEnabled(true);
                    }
                });
            });
        };
        actBtn.setOnClickListener(doActivate);
        codeInput.setOnEditorActionListener((v, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_DONE) {
                doActivate.onClick(actBtn);
                return true;
            }
            return false;
        });

        FrameLayout.LayoutParams cp = new FrameLayout.LayoutParams(dp(380), ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        cp.setMargins(dp(16), dp(16), dp(16), dp(16));
        wrap.addView(card, cp);
        loginOverlay = wrap;
        root.addView(loginOverlay, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        codeInput.requestFocus();
    }

    private void showMainShell() {
        mainShell.setVisibility(View.VISIBLE);
        renderNavRail();
        renderActiveTab();
    }

    private void renderNavRail() {
        navRail.removeAllViews();
        String[][] tabs = {
                {"home", "الرئيسية"},
                {"live", "البث المباشر"},
                {"movies", "الأفلام"},
                {"series", "المسلسلات"},
                {"fav", "المفضلة"},
                {"settings", "الإعدادات"}
        };
        for (String[] t : tabs) {
            final String id = t[0];
            boolean on = id.equals(activeTab);
            Button b = new Button(this);
            b.setText(t[1]);
            b.setAllCaps(false);
            b.setTextSize(13);
            b.setTypeface(Typeface.DEFAULT_BOLD);
            b.setTextColor(on ? Color.WHITE : C_MUTED);
            b.setBackground(on ? gradBox(C_PURPLE, C_PURPLE2, 18) : box(C_CARD, C_BORDER, 18));
            b.setPadding(dp(14), dp(6), dp(14), dp(6));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, dp(36));
            lp.setMarginEnd(dp(8));
            b.setLayoutParams(lp);
            b.setOnClickListener(v -> {
                activeTab = id;
                renderNavRail();
                renderActiveTab();
            });
            navRail.addView(b);
        }
    }

    private void renderActiveTab() {
        detachPlayerView();
        contentArea.removeAllViews();
        switch (activeTab) {
            case "home":
                buildHomeTab();
                break;
            case "live":
                buildLiveTab(allLive, true);
                break;
            case "movies":
                buildLiveTab(allMovies, false);
                break;
            case "series":
                buildLiveTab(allSeries, false);
                break;
            case "fav":
                List<Channel> favs = new ArrayList<>();
                for (Channel c : allLive) if (favNames.contains(c.name)) favs.add(c);
                for (Channel c : allMovies) if (favNames.contains(c.name)) favs.add(c);
                for (Channel c : allSeries) if (favNames.contains(c.name)) favs.add(c);
                buildLiveTab(favs, false);
                break;
            case "settings":
                buildSettingsTab();
                break;
        }
    }

    private void buildHomeTab() {
        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(C_BG);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(16), dp(14), dp(16), dp(24));

        // Hero Banner Card
        LinearLayout hero = new LinearLayout(this);
        hero.setOrientation(LinearLayout.VERTICAL);
        hero.setBackground(gradBox(0xFF2E1065, 0xFF131126, 16));
        hero.setPadding(dp(20), dp(18), dp(20), dp(18));

        TextView hTitle = new TextView(this);
        hTitle.setText("TVonair 3+  •  MTK Panel");
        hTitle.setTextColor(Color.WHITE);
        hTitle.setTextSize(22);
        hTitle.setTypeface(Typeface.DEFAULT_BOLD);
        hero.addView(hTitle);

        TextView hSub = new TextView(this);
        hSub.setText("البث المباشر (" + allLive.size() + " قناة)  •  الأفلام (" + allMovies.size() + ")  •  المسلسلات (" + allSeries.size() + ")");
        hSub.setTextColor(C_LAVENDER);
        hSub.setTextSize(14);
        LinearLayout.LayoutParams hsp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hsp.topMargin = dp(6);
        hero.addView(hSub, hsp);

        Button resumeBtn = new Button(this);
        String last = prefs.getString("last_ch", "");
        resumeBtn.setText(last.isEmpty() ? "▶ ابدأ المشاهدة الآن" : "▶ متابعة: " + last);
        resumeBtn.setAllCaps(false);
        resumeBtn.setTextColor(Color.WHITE);
        resumeBtn.setTextSize(14);
        resumeBtn.setTypeface(Typeface.DEFAULT_BOLD);
        resumeBtn.setBackground(gradBox(C_PURPLE, C_PURPLE2, 12));
        resumeBtn.setPadding(dp(18), dp(10), dp(18), dp(10));
        LinearLayout.LayoutParams rbp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rbp.topMargin = dp(12);
        resumeBtn.setLayoutParams(rbp);
        resumeBtn.setOnClickListener(v -> {
            activeTab = "live";
            renderNavRail();
            renderActiveTab();
            if (currentChannel != null) enterFullscreen();
            else if (!allLive.isEmpty()) {
                playChannel(findLastOrFirst());
                enterFullscreen();
            }
        });
        hero.addView(resumeBtn);
        body.addView(hero);

        // Quick-access Riva tiles
        LinearLayout tiles = new LinearLayout(this);
        tiles.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        tp.topMargin = dp(14);
        tiles.setLayoutParams(tp);

        tiles.addView(homeTile("البث المباشر", allLive.size() + " قناة", "live"));
        tiles.addView(homeTile("الأفلام", allMovies.size() + " فيلم", "movies"));
        tiles.addView(homeTile("المسلسلات", allSeries.size() + " مسلسل", "series"));
        tiles.addView(homeTile("المفضلة", favNames.size() + " محفوظة", "fav"));
        body.addView(tiles);

        // Continue Watching / Recent Channels
        if (!recentNames.isEmpty()) {
            TextView rLbl = new TextView(this);
            rLbl.setText("آخر القنوات المشاهَدة");
            rLbl.setTextColor(Color.WHITE);
            rLbl.setTextSize(16);
            rLbl.setTypeface(Typeface.DEFAULT_BOLD);
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            rlp.topMargin = dp(18);
            rlp.bottomMargin = dp(8);
            body.addView(rLbl, rlp);

            HorizontalScrollView hs = new HorizontalScrollView(this);
            hs.setHorizontalScrollBarEnabled(false);
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            for (String rn : recentNames) {
                Channel hit = findByName(rn);
                if (hit == null) continue;
                Button cb = new Button(this);
                cb.setText(hit.num + "  •  " + hit.name);
                cb.setAllCaps(false);
                cb.setTextColor(Color.WHITE);
                cb.setTextSize(13);
                cb.setBackground(box(C_CARD, C_PURPLE, 12));
                cb.setPadding(dp(14), dp(12), dp(14), dp(12));
                LinearLayout.LayoutParams cbp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                cbp.setMarginEnd(dp(10));
                cb.setLayoutParams(cbp);
                cb.setOnClickListener(v -> {
                    activeTab = "live";
                    renderNavRail();
                    renderActiveTab();
                    playChannel(hit);
                });
                row.addView(cb);
            }
            hs.addView(row);
            body.addView(hs);
        }

        sv.addView(body);
        contentArea.addView(sv, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private View homeTile(String title, String sub, String targetTab) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER);
        card.setBackground(box(C_CARD, C_BORDER, 14));
        card.setPadding(dp(10), dp(18), dp(10), dp(18));
        card.setFocusable(true);
        card.setClickable(true);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        lp.setMarginEnd(dp(8));
        card.setLayoutParams(lp);

        TextView t = new TextView(this);
        t.setText(title);
        t.setTextColor(Color.WHITE);
        t.setTextSize(15);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setGravity(Gravity.CENTER);
        card.addView(t);

        TextView s = new TextView(this);
        s.setText(sub);
        s.setTextColor(C_LAVENDER);
        s.setTextSize(12);
        s.setGravity(Gravity.CENTER);
        card.addView(s);

        card.setOnClickListener(v -> {
            activeTab = targetTab;
            renderNavRail();
            renderActiveTab();
        });
        return card;
    }

    private void buildLiveTab(List<Channel> source, boolean allowPreview) {
        boolean wide = getResources().getConfiguration().screenWidthDp >= 720;

        LinearLayout container = new LinearLayout(this);
        container.setOrientation(wide ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        container.setBackgroundColor(C_BG);

        // Left/Top: Categories + Search + Channel List
        LinearLayout listPane = new LinearLayout(this);
        listPane.setOrientation(LinearLayout.VERTICAL);
        listPane.setBackgroundColor(C_BG);

        // Search input
        searchBox = new EditText(this);
        searchBox.setHint("ابحث عن قناة...");
        searchBox.setHintTextColor(C_MUTED);
        searchBox.setTextColor(Color.WHITE);
        searchBox.setTextSize(14);
        searchBox.setSingleLine(true);
        searchBox.setBackground(box(C_SURFACE, C_BORDER, 10));
        searchBox.setPadding(dp(12), dp(8), dp(12), dp(8));
        searchBox.setText(searchQuery);
        LinearLayout.LayoutParams sbp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sbp.setMargins(dp(10), dp(8), dp(10), dp(6));
        listPane.addView(searchBox, sbp);

        // Category pills
        HorizontalScrollView catScroll = new HorizontalScrollView(this);
        catScroll.setHorizontalScrollBarEnabled(false);
        catContainer = new LinearLayout(this);
        catContainer.setOrientation(LinearLayout.HORIZONTAL);
        catContainer.setPadding(dp(10), dp(2), dp(10), dp(6));
        catScroll.addView(catContainer);
        listPane.addView(catScroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // Channel list
        chListView = new ListView(this);
        chListView.setDivider(null);
        chListView.setDividerHeight(dp(6));
        chListView.setPadding(dp(10), dp(4), dp(10), dp(16));
        chListView.setClipToPadding(false);
        chAdapter = new ChannelAdapter();
        chListView.setAdapter(chAdapter);
        chListView.setOnItemClickListener((parent, view, position, id) -> {
            if (position < 0 || position >= filtered.size()) return;
            Channel clicked = filtered.get(position);
            if (currentChannel != null && currentChannel.id.equals(clicked.id)) {
                enterFullscreen();
            } else {
                playChannel(clicked);
                if (!allowPreview) enterFullscreen();
            }
        });
        listPane.addView(chListView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        // Preview pane
        LinearLayout previewPane = new LinearLayout(this);
        previewPane.setOrientation(LinearLayout.VERTICAL);
        previewPane.setBackgroundColor(C_SURFACE);
        previewPane.setPadding(dp(10), dp(10), dp(10), dp(10));

        previewHost = new FrameLayout(this);
        previewHost.setBackgroundColor(Color.BLACK);
        if (wide) {
            previewPane.addView(previewHost, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        } else {
            previewPane.addView(previewHost, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, dp(210)));
        }

        LinearLayout infoBar = new LinearLayout(this);
        infoBar.setOrientation(LinearLayout.HORIZONTAL);
        infoBar.setGravity(Gravity.CENTER_VERTICAL);
        infoBar.setPadding(dp(4), dp(8), dp(4), dp(4));

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        previewTitle = new TextView(this);
        previewTitle.setText(currentChannel != null ? (currentChannel.num + "  •  " + currentChannel.name) : "اختر قناة للمشاهدة");
        previewTitle.setTextColor(Color.WHITE);
        previewTitle.setTextSize(15);
        previewTitle.setTypeface(Typeface.DEFAULT_BOLD);
        previewTitle.setSingleLine(true);
        titles.addView(previewTitle);

        previewStatus = new TextView(this);
        previewStatus.setText(source.size() + " عنصر");
        previewStatus.setTextColor(C_LAVENDER);
        previewStatus.setTextSize(12);
        titles.addView(previewStatus);
        infoBar.addView(titles, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        previewFavBtn = hudBtn("★", v -> toggleFavorite(currentChannel));
        Button fsBtn = hudBtn("ملء الشاشة", v -> enterFullscreen());
        infoBar.addView(previewFavBtn);
        infoBar.addView(fsBtn);
        previewPane.addView(infoBar);

        if (wide) {
            container.addView(listPane, new LinearLayout.LayoutParams(dp(410), ViewGroup.LayoutParams.MATCH_PARENT));
            container.addView(previewPane, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
        } else {
            if (allowPreview) {
                container.addView(previewPane, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            }
            container.addView(listPane, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        }

        contentArea.addView(container, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        if (!isFullscreen && allowPreview) {
            attachPlayerView(previewHost);
        }

        // Populate categories & filtered items
        rebuildCategories(source);
        applyFilter(source);

        searchBox.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                searchQuery = s == null ? "" : s.toString().trim().toLowerCase();
                applyFilter(source);
            }
            @Override public void afterTextChanged(Editable s) {}
        });
    }

    private void rebuildCategories(List<Channel> source) {
        categories.clear();
        LinkedHashSet<String> set = new LinkedHashSet<>();
        set.add("الكل");
        for (Channel c : source) set.add(c.group);
        categories.addAll(set);
        if (!set.contains(activeCategory)) activeCategory = "الكل";

        if (catContainer == null) return;
        catContainer.removeAllViews();
        for (String g : categories) {
            boolean on = g.equals(activeCategory);
            Button b = new Button(this);
            b.setText(g);
            b.setAllCaps(false);
            b.setTextSize(12);
            b.setTypeface(Typeface.DEFAULT_BOLD);
            b.setTextColor(on ? Color.WHITE : C_MUTED);
            b.setBackground(on ? gradBox(C_PURPLE, C_PURPLE2, 16) : box(C_CARD, C_BORDER, 16));
            b.setPadding(dp(12), dp(4), dp(12), dp(4));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, dp(32));
            lp.setMarginEnd(dp(6));
            b.setLayoutParams(lp);
            b.setOnClickListener(v -> {
                activeCategory = g;
                rebuildCategories(source);
                applyFilter(source);
            });
            catContainer.addView(b);
        }
    }

    private void applyFilter(List<Channel> source) {
        filtered.clear();
        for (Channel c : source) {
            if (!"الكل".equals(activeCategory) && !activeCategory.equals(c.group)) continue;
            if (!searchQuery.isEmpty() && !c.name.toLowerCase().contains(searchQuery)) continue;
            filtered.add(c);
        }
        if (chAdapter != null) chAdapter.notifyDataSetChanged();
    }

    private void buildSettingsTab() {
        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(C_BG);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(18), dp(16), dp(18), dp(24));

        body.addView(settingCard("حساب الاشتراك (MTK Panel)",
                "كود التفعيل: " + panel.getCode() + "\nتاريخ الانتهاء: " + (panel.getExpires().isEmpty() ? "فعّال" : panel.getExpires())
                        + "\nالقنوات المحمّلة: " + allLive.size() + " قناة"));

        Button aspectBtn = settingActionBtn("نسبة العرض الافتراضية: " + aspectLabel(), v -> {
            cycleAspect();
            renderActiveTab();
        });
        Button refreshBtn = settingActionBtn("تحديث قائمة القنوات الآن", v -> {
            Toast.makeText(this, "جاري تحديث القنوات...", Toast.LENGTH_SHORT).show();
            loadAllContent(true);
        });
        Button updateBtn = settingActionBtn("فحص تحديثات التطبيق (TVonair 3+ v1.0)", v -> {
            Updater.check(this, VERSION_URL);
            Toast.makeText(this, "جاري فحص التحديثات...", Toast.LENGTH_SHORT).show();
        });
        Button logoutBtn = settingActionBtn("تبديل كود التفعيل / تسجيل الخروج", v -> {
            if (player != null) player.stop();
            panel.clearActivation();
            currentChannel = null;
            allLive.clear();
            allMovies.clear();
            allSeries.clear();
            showLoginOverlay();
        });

        body.addView(aspectBtn);
        body.addView(refreshBtn);
        body.addView(updateBtn);
        body.addView(logoutBtn);

        sv.addView(body);
        contentArea.addView(sv, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private View settingCard(String title, String detail) {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setBackground(box(C_SURFACE, C_PURPLE, 14));
        c.setPadding(dp(16), dp(14), dp(16), dp(14));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(12);
        c.setLayoutParams(lp);

        TextView t = new TextView(this);
        t.setText(title);
        t.setTextColor(C_LAVENDER);
        t.setTextSize(15);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        c.addView(t);

        TextView d = new TextView(this);
        d.setText(detail);
        d.setTextColor(Color.WHITE);
        d.setTextSize(14);
        d.setPadding(0, dp(6), 0, 0);
        c.addView(d);
        return c;
    }

    private Button settingActionBtn(String label, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setTextSize(14);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        b.setBackground(box(C_CARD, C_BORDER, 12));
        b.setPadding(dp(16), dp(14), dp(16), dp(14));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(10);
        b.setLayoutParams(lp);
        b.setOnClickListener(click);
        return b;
    }

    private void initPlayer() {
        DefaultRenderersFactory rf = new DefaultRenderersFactory(this)
                .setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_PREFER)
                .setEnableDecoderFallback(true);
        DefaultLoadControl lc = new DefaultLoadControl.Builder()
                .setBufferDurationsMs(4000, 20000, 1200, 2500)
                .build();
        player = new ExoPlayer.Builder(this, rf)
                .setLoadControl(lc)
                .build();
        playerView.setPlayer(player);
        applyAspectMode();

        player.addListener(new Player.Listener() {
            @Override public void onPlaybackStateChanged(int state) {
                if (state == Player.STATE_READY) {
                    retryCount = 0;
                    setStatusText("مباشر");
                } else if (state == Player.STATE_BUFFERING) {
                    setStatusText("جاري التحميل...");
                }
            }
            @Override public void onPlayerError(PlaybackException error) {
                if (currentChannel != null && retryCount < 3) {
                    retryCount++;
                    setStatusText("إعادة الاتصال (" + retryCount + ")...");
                    final Channel target = currentChannel;
                    ui.postDelayed(() -> {
                        if (currentChannel == target) playChannel(target);
                    }, 1800);
                } else {
                    setStatusText("تعذّر التشغيل");
                }
            }
        });
    }

    private void loadAllContent(boolean silent) {
        bg.execute(() -> {
            panel.refreshManifest();
            MtkPanelClient.CatalogResult cat = panel.fetchCatalog();
            List<Channel> live = new ArrayList<>();
            List<Channel> movies = new ArrayList<>();
            List<Channel> series = new ArrayList<>();

            int nextNum = 1;
            if (cat != null) {
                for (MtkPanelClient.PanelItem it : cat.items) {
                    Channel c = new Channel();
                    c.id = it.opaqueId;
                    c.name = it.name;
                    c.group = (it.group == null || it.group.isEmpty()) ? "قنوات" : it.group;
                    c.kind = (it.kind == null || it.kind.isEmpty()) ? "live" : it.kind;
                    c.fromPanel = true;
                    if ("movie".equalsIgnoreCase(c.kind)) {
                        c.num = movies.size() + 1;
                        movies.add(c);
                    } else if ("series".equalsIgnoreCase(c.kind) || "episode".equalsIgnoreCase(c.kind)) {
                        c.num = series.size() + 1;
                        series.add(c);
                    } else {
                        c.num = nextNum++;
                        live.add(c);
                    }
                }
            }

            // Append Pastebin channels sequentially after panel channels
            List<Channel> pb = fetchPastebinChannels(nextNum);
            live.addAll(pb);

            ui.post(() -> {
                allLive.clear();
                allLive.addAll(live);
                allMovies.clear();
                allMovies.addAll(movies);
                allSeries.clear();
                allSeries.addAll(series);
                renderActiveTab();
                if (!silent && currentChannel == null && !allLive.isEmpty()) {
                    playChannel(findLastOrFirst());
                }
            });
        });
    }

    private List<Channel> fetchPastebinChannels(int startNum) {
        List<Channel> out = new ArrayList<>();
        try {
            HttpURLConnection hc = (HttpURLConnection) new URL(PASTEBIN_URL).openConnection();
            hc.setConnectTimeout(9000);
            hc.setReadTimeout(12000);
            hc.setRequestProperty("User-Agent", "Mozilla/5.0");
            if (hc.getResponseCode() != 200) return out;
            BufferedReader br = new BufferedReader(new InputStreamReader(hc.getInputStream(), StandardCharsets.UTF_8));
            String line, curName = "", curGrp = "متنوع";
            Pattern grpPat = Pattern.compile("group-title=\"([^\"]*)\"");
            int num = startNum;
            int idx = 0;
            while ((line = br.readLine()) != null) {
                String s = line.trim();
                if (s.isEmpty() || s.startsWith("#EXTM3U")) continue;
                if (s.startsWith("#EXTINF")) {
                    Matcher m = grpPat.matcher(s);
                    curGrp = (m.find() && !m.group(1).trim().isEmpty()) ? m.group(1).trim() : "متنوع";
                    int comma = s.indexOf(',');
                    curName = comma >= 0 ? s.substring(comma + 1).trim() : "قناة";
                } else if (s.startsWith("http")) {
                    Channel c = new Channel();
                    c.num = num++;
                    c.id = "pb_" + (idx++);
                    c.name = curName.isEmpty() ? "قناة" : curName;
                    c.group = curGrp;
                    c.kind = "live";
                    c.directUrl = s;
                    c.fromPanel = false;
                    out.add(c);
                    curName = "";
                    curGrp = "متنوع";
                }
            }
            br.close();
        } catch (Exception ignored) {}
        return out;
    }

    private Channel findLastOrFirst() {
        String last = prefs.getString("last_ch", "");
        Channel hit = findByName(last);
        return hit != null ? hit : (allLive.isEmpty() ? null : allLive.get(0));
    }

    private Channel findByName(String name) {
        if (name == null || name.isEmpty()) return null;
        for (Channel c : allLive) if (name.equals(c.name)) return c;
        return null;
    }

    private void playChannel(Channel c) {
        if (c == null) return;
        currentChannel = c;
        retryCount = 0;
        prefs.edit().putString("last_ch", c.name).apply();
        recentNames.remove(c.name);
        recentNames.add(0, c.name);
        while (recentNames.size() > 10) recentNames.remove(recentNames.size() - 1);
        prefs.edit().putString("recents", TextUtils.join("\n", recentNames)).apply();

        String title = c.num + "  •  " + c.name;
        if (previewTitle != null) previewTitle.setText(title);
        if (fsTitle != null) fsTitle.setText(title);
        updateFavButtons();
        setStatusText("جاري الاتصال...");
        if (chAdapter != null) chAdapter.notifyDataSetChanged();

        bg.execute(() -> {
            String streamUrl = c.directUrl;
            if (c.fromPanel) {
                streamUrl = panel.requestTicketUrl(c.id, c.kind);
            }
            final String finalUrl = streamUrl;
            ui.post(() -> {
                if (currentChannel != c) return;
                if (finalUrl == null || finalUrl.isEmpty()) {
                    setStatusText("تعذّر جلب البث");
                    return;
                }
                startExoUrl(finalUrl);
            });
        });
    }

    private void startExoUrl(String url) {
        if (player == null) return;
        Map<String, String> hdrs = new HashMap<>();
        hdrs.put("User-Agent", PLAYER_UA);
        hdrs.put("Accept", "*/*");
        DefaultHttpDataSource.Factory dsf = new DefaultHttpDataSource.Factory()
                .setUserAgent(PLAYER_UA)
                .setAllowCrossProtocolRedirects(true)
                .setConnectTimeoutMs(10000)
                .setReadTimeoutMs(15000)
                .setDefaultRequestProperties(hdrs);

        MediaItem item = MediaItem.fromUri(Uri.parse(url));
        if (url.contains(".m3u8") || url.contains("/api/v1/edge/play/")) {
            HlsMediaSource hls = new HlsMediaSource.Factory(dsf)
                    .setAllowChunklessPreparation(true)
                    .createMediaSource(item);
            player.setMediaSource(hls);
        } else {
            player.setMediaSource(new DefaultMediaSourceFactory(dsf).createMediaSource(item));
        }
        player.prepare();
        player.setPlayWhenReady(true);
    }

    private void zapChannel(int delta) {
        List<Channel> pool = filtered.isEmpty() ? allLive : filtered;
        if (pool.isEmpty()) return;
        int idx = 0;
        for (int i = 0; i < pool.size(); i++) {
            if (currentChannel != null && pool.get(i).id.equals(currentChannel.id)) {
                idx = i;
                break;
            }
        }
        int next = (idx + delta + pool.size()) % pool.size();
        playChannel(pool.get(next));
        showFsHudBrief();
    }

    private void toggleFavorite(Channel c) {
        if (c == null) return;
        if (favNames.contains(c.name)) favNames.remove(c.name);
        else favNames.add(c.name);
        prefs.edit().putStringSet("favs", new HashSet<>(favNames)).apply();
        updateFavButtons();
        if (chAdapter != null) chAdapter.notifyDataSetChanged();
    }

    private void updateFavButtons() {
        boolean isFav = currentChannel != null && favNames.contains(currentChannel.name);
        if (previewFavBtn != null) previewFavBtn.setText(isFav ? "★ محفوظة" : "☆ مفضلة");
        if (fsFavBtn != null) fsFavBtn.setText(isFav ? "★ محفوظة" : "☆ مفضلة");
    }

    private String aspectLabel() {
        switch (aspectIdx % 4) {
            case 1: return "ملء";
            case 2: return "تكبير";
            case 3: return "عرض كامل";
            default: return "ملاءمة";
        }
    }

    private void cycleAspect() {
        aspectIdx = (aspectIdx + 1) % 4;
        prefs.edit().putInt("aspect_idx", aspectIdx).apply();
        applyAspectMode();
        if (fsAspectBtn != null) fsAspectBtn.setText("الأبعاد: " + aspectLabel());
    }

    private void applyAspectMode() {
        if (playerView == null) return;
        switch (aspectIdx % 4) {
            case 1: playerView.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FILL); break;
            case 2: playerView.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_ZOOM); break;
            case 3: playerView.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FIXED_WIDTH); break;
            default: playerView.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FIT); break;
        }
    }

    private void setStatusText(String s) {
        if (previewStatus != null) previewStatus.setText(s);
        if (fsStatus != null) fsStatus.setText(s);
    }

    private void detachPlayerView() {
        ViewGroup p = (ViewGroup) playerView.getParent();
        if (p != null) p.removeView(playerView);
    }

    private void attachPlayerView(ViewGroup host) {
        if (host == null) return;
        detachPlayerView();
        host.addView(playerView, 0, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void enterFullscreen() {
        if (isFullscreen) return;
        isFullscreen = true;
        attachPlayerView(fullscreenHost);
        fullscreenHost.setVisibility(View.VISIBLE);
        showFsHudBrief();
    }

    private void exitFullscreen() {
        if (!isFullscreen) return;
        isFullscreen = false;
        fullscreenHost.setVisibility(View.GONE);
        fsHud.setVisibility(View.GONE);
        if (previewHost != null) attachPlayerView(previewHost);
    }

    private void toggleFsHud() {
        if (fsHud.getVisibility() == View.VISIBLE) {
            fsHud.setVisibility(View.GONE);
            ui.removeCallbacks(hideHudTask);
        } else {
            showFsHudBrief();
        }
    }

    private void showFsHudBrief() {
        if (!isFullscreen) return;
        fsHud.setVisibility(View.VISIBLE);
        ui.removeCallbacks(hideHudTask);
        ui.postDelayed(hideHudTask, 5000);
    }

    private void showFingerprint(MtkPanelClient.FingerprintMsg fp) {
        fpView.setText(fp.text);
        fpView.setVisibility(View.VISIBLE);
        ui.postDelayed(() -> fpView.setVisibility(View.GONE), Math.max(4, fp.duration) * 1000L);
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (isFullscreen && event.getAction() == KeyEvent.ACTION_DOWN) {
            int code = event.getKeyCode();
            if (code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_CHANNEL_UP) {
                zapChannel(-1);
                return true;
            }
            if (code == KeyEvent.KEYCODE_DPAD_DOWN || code == KeyEvent.KEYCODE_CHANNEL_DOWN) {
                zapChannel(1);
                return true;
            }
            if (code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER) {
                if (fsHud.getVisibility() != View.VISIBLE) {
                    showFsHudBrief();
                    return true;
                }
            }
            if (code == KeyEvent.KEYCODE_BACK) {
                exitFullscreen();
                return true;
            }
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    protected void onDestroy() {
        ui.removeCallbacks(hbTask);
        ui.removeCallbacks(hideHudTask);
        if (player != null) {
            player.release();
            player = null;
        }
        bg.shutdownNow();
        super.onDestroy();
    }

    private final class ChannelAdapter extends BaseAdapter {
        @Override public int getCount() { return filtered.size(); }
        @Override public Object getItem(int position) { return filtered.get(position); }
        @Override public long getItemId(int position) { return position; }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            Channel c = filtered.get(position);
            boolean on = currentChannel != null && currentChannel.id.equals(c.id);
            LinearLayout row = new LinearLayout(MainActivity.this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setBackground(box(on ? C_CARD_ON : C_CARD, on ? C_PURPLE2 : C_BORDER, 12));
            row.setPadding(dp(10), dp(10), dp(10), dp(10));

            TextView num = new TextView(MainActivity.this);
            num.setText(String.valueOf(c.num));
            num.setTextColor(on ? Color.WHITE : C_LAVENDER);
            num.setTextSize(12);
            num.setTypeface(Typeface.DEFAULT_BOLD);
            num.setGravity(Gravity.CENTER);
            num.setBackground(box(on ? C_PURPLE : 0x268B5CF6, 0, 8));
            num.setMinWidth(dp(34));
            num.setMinHeight(dp(28));
            row.addView(num);

            LinearLayout mid = new LinearLayout(MainActivity.this);
            mid.setOrientation(LinearLayout.VERTICAL);
            LinearLayout.LayoutParams mp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            mp.setMarginStart(dp(10));
            mp.setMarginEnd(dp(8));
            mid.setLayoutParams(mp);

            TextView name = new TextView(MainActivity.this);
            name.setText(c.name);
            name.setTextColor(Color.WHITE);
            name.setTextSize(15);
            name.setTypeface(Typeface.DEFAULT_BOLD);
            name.setSingleLine(true);
            name.setEllipsize(TextUtils.TruncateAt.END);
            mid.addView(name);

            TextView grp = new TextView(MainActivity.this);
            grp.setText(c.group);
            grp.setTextColor(C_MUTED);
            grp.setTextSize(11);
            grp.setSingleLine(true);
            mid.addView(grp);
            row.addView(mid);

            if (favNames.contains(c.name)) {
                TextView star = new TextView(MainActivity.this);
                star.setText("★");
                star.setTextColor(0xFFFACC15);
                star.setTextSize(15);
                row.addView(star);
            }
            return row;
        }
    }
}
