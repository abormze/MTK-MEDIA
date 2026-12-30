package com.mtk.tvgreen;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.Dialog;
import android.app.UiModeManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ActivityInfo;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.OptIn;
import androidx.webkit.WebSettingsCompat;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.datasource.DefaultHttpDataSource;
import androidx.media3.exoplayer.DefaultLoadControl;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.audio.AudioRendererEventListener;
import androidx.media3.exoplayer.audio.AudioSink;
import androidx.media3.exoplayer.mediacodec.MediaCodecSelector;
import androidx.media3.exoplayer.hls.HlsMediaSource;
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.exoplayer.source.MergingMediaSource;
import androidx.media3.exoplayer.upstream.DefaultLoadErrorHandlingPolicy;
import androidx.media3.ui.AspectRatioFrameLayout;
import androidx.media3.ui.CaptionStyleCompat;
import androidx.media3.ui.PlayerView;
import androidx.media3.ui.SubtitleView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.ByteArrayInputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@OptIn(markerClass = UnstableApi.class)
public class MainActivity extends Activity {

    private static final String VERSION_URL = "https://abormze.github.io/MTK-MEDIA/tvgreen/version.json";
    private static final String UI_URL = "https://abormze.github.io/MTK-MEDIA/tvgreen/ui.html";
    private static final String PASTEBIN_URL = "https://pastebin.com/raw/H9bMsVb5";
    private static final String PLAYER_UA = "MTK-TV-GREEN/3.0 (Android; TV GREEN)";
    private static final String WEB_UA = "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36";
    private static final String ANTI_WV_JS =
            "(function(){try{"
            + "var _b=[{brand:'Not_A Brand',version:'8'},{brand:'Chromium',version:'120'},{brand:'Google Chrome',version:'120'}];"
            + "var _uad={brands:_b,mobile:true,platform:'Android',"
            + "getHighEntropyValues:function(h){return Promise.resolve({brands:_b,fullVersionList:_b,mobile:true,platform:'Android',platformVersion:'13.0.0',uaFullVersion:'120.0.6099.230',model:'',architecture:'',bitness:'64',wow64:false});},"
            + "toJSON:function(){return {brands:_b,mobile:true,platform:'Android'};}};"
            + "Object.defineProperty(Navigator.prototype,'userAgentData',{get:function(){return _uad;},configurable:true});"
            + "}catch(e){}})();";

    private static void applyAntiWebViewDetection(WebView wv) {
        if (wv == null) return;
        try {
            WebSettings s = wv.getSettings();
            s.setUserAgentString(WEB_UA);
            if (WebViewFeature.isFeatureSupported(WebViewFeature.REQUESTED_WITH_HEADER_ALLOW_LIST)) {
                WebSettingsCompat.setRequestedWithHeaderOriginAllowList(s, java.util.Collections.emptySet());
            }
            if (WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
                WebViewCompat.addDocumentStartJavaScript(wv, ANTI_WV_JS, java.util.Collections.singleton("*"));
            }
        } catch (Throwable ignored) {}
    }

    private static final class Channel {
        int num;
        String id;
        String name;
        String group;
        String kind; // live | movie | series
        String directUrl;
        String poster;
        String backdrop;
        String pageUrl;
        String badge;
        boolean fromPanel;
    }

    private MtkPanelClient panel;
    private SharedPreferences prefs;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService bg = Executors.newCachedThreadPool();

    private final List<Channel> allLive = new ArrayList<>();
    private final List<Channel> allMovies = new ArrayList<>();
    private final List<Channel> allSeries = new ArrayList<>();
    private final Set<String> favNames = new HashSet<>();
    private final List<String> recentNames = new ArrayList<>();

    private Channel currentChannel = null;
    private boolean isFullscreen = false;
    private int aspectIdx = 1;
    private int retryCount = 0;
    private int stallCount = 0;
    private final List<String[]> currentEpisodes = new ArrayList<>();
    private int currentEpisodeIdx = -1;
    private final Runnable bufferWatchdog = new Runnable() {
        @Override public void run() {
            if (player == null || currentChannel == null) return;
            if (player.getPlaybackState() == Player.STATE_BUFFERING && player.getPlayWhenReady()) {
                stallCount++;
                if (stallCount == 1) {
                    player.seekToDefaultPosition();
                    player.prepare();
                    player.setPlayWhenReady(true);
                    ui.postDelayed(this, 6500);
                } else {
                    final Channel target = currentChannel;
                    stallCount = 0;
                    playChannel(target);
                }
            }
        }
    };
    private volatile boolean vodResolving = false;
    private volatile String pendingVodTitle = "";
    private volatile String pendingVodSource = "";
    private volatile String pendingSubUrl = "";
    private volatile boolean pendingVodForceHe = false;
    private volatile String currentVodUrl = "";
    private volatile String currentVodTitle = "";
    private volatile String currentVodPoster = "";
    private volatile String currentVodGroup = "";
    private volatile long pendingResumeMs = 0;
    private int cwTickCount = 0;
    private boolean subsEnabled = true;

    private FrameLayout root;
    private FrameLayout videoLayer;
    private PlayerView playerView;
    private ExoPlayer player;
    private WebView webView;
    private LinearLayout vodWebLayer;
    private TextView vodWebTitle;
    private WebView vodResolver;
    private LinearLayout fsHud;
    private HorizontalScrollView fsHudScroll;
    private final List<Button> fsHudBtns = new ArrayList<>();
    private int fsHudIdx = 0;
    private TextView fsTitle;
    private TextView fsStatus;
    private Button fsFavBtn;
    private Button fsAspectBtn;
    private Button fsPlayBtn;
    private SeekBar fsSeek;
    private TextView fsPosTxt;
    private TextView fsDurTxt;
    private LinearLayout fsSeekRow;
    private boolean userSeeking = false;
    private TextView fpView;

    private int lastPx, lastPy, lastPw, lastPh;

    private final Runnable hideHudTask = () -> { if (fsHud != null && !userSeeking) fsHud.setVisibility(View.GONE); };

    private final Runnable seekTick = new Runnable() {
        @Override public void run() {
            if (isFullscreen && player != null && fsSeek != null) {
                long dur = player.getDuration();
                long pos = player.getCurrentPosition();
                boolean seekable = dur > 0 && !player.isCurrentMediaItemLive();
                if (fsSeekRow != null) fsSeekRow.setVisibility(seekable ? View.VISIBLE : View.GONE);
                if (seekable && !userSeeking) {
                    fsSeek.setMax((int) Math.min(dur, Integer.MAX_VALUE));
                    fsSeek.setProgress((int) Math.min(pos, Integer.MAX_VALUE));
                    if (fsPosTxt != null) fsPosTxt.setText(fmtTime(pos));
                    if (fsDurTxt != null) fsDurTxt.setText(fmtTime(dur));
                    if (++cwTickCount >= 6) {
                        cwTickCount = 0;
                        saveContinueWatching(false);
                    }
                }
                if (fsPlayBtn != null) fsPlayBtn.setText(player.isPlaying() ? "⏸" : "▶");
            }
            ui.postDelayed(this, 800);
        }
    };

    private String fmtTime(long ms) {
        long s = Math.max(0, ms / 1000);
        long h = s / 3600, m = (s % 3600) / 60, sec = s % 60;
        return h > 0 ? String.format("%d:%02d:%02d", h, m, sec) : String.format("%02d:%02d", m, sec);
    }

    private void seekBy(long deltaMs) {
        if (player == null) return;
        long dur = player.getDuration();
        if (dur <= 0) return;
        long target = Math.max(0, Math.min(dur, player.getCurrentPosition() + deltaMs));
        player.seekTo(target);
        showFsHudBrief();
    }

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

    private final Runnable secWatchdog = new Runnable() {
        @Override public void run() {
            if (SecurityGuard.enforceOrKill(MainActivity.this)) return;
            ui.postDelayed(this, 1500);
        }
    };

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (SecurityGuard.enforceOrKill(this)) return;
        try {
            UiModeManager umm = (UiModeManager) getSystemService(UI_MODE_SERVICE);
            boolean isTv = (umm != null && umm.getCurrentModeType() == Configuration.UI_MODE_TYPE_TELEVISION)
                    || (getPackageManager().hasSystemFeature("android.software.leanback")
                        && !getPackageManager().hasSystemFeature("android.hardware.touchscreen"));
            setRequestedOrientation(isTv
                    ? ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                    : ActivityInfo.SCREEN_ORIENTATION_FULL_USER);
        } catch (Throwable ignored) {}
        ui.postDelayed(secWatchdog, 1500);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        prefs = getSharedPreferences("tvonair_prefs", MODE_PRIVATE);
        panel = new MtkPanelClient(this);
        aspectIdx = prefs.getInt("aspect_idx", 1);
        favNames.addAll(prefs.getStringSet("favs", Collections.emptySet()));
        String rec = prefs.getString("recents", "");
        if (!rec.isEmpty()) {
            for (String s : rec.split("\n")) if (!s.trim().isEmpty()) recentNames.add(s.trim());
        }

        root = new FrameLayout(this);
        root.setBackgroundColor(0xFF0A0B0E);
        root.setFitsSystemWindows(true);

        // 1) Native Video Layer
        videoLayer = new FrameLayout(this);
        videoLayer.setBackgroundColor(Color.BLACK);
        videoLayer.setVisibility(View.GONE);
        playerView = new PlayerView(this);
        playerView.setUseController(false);
        playerView.setKeepScreenOn(true);
        playerView.setShutterBackgroundColor(Color.BLACK);
        playerView.setOnClickListener(v -> {
            if (isFullscreen) toggleFsHud();
            else enterFullscreen();
        });
        videoLayer.addView(playerView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        root.addView(videoLayer, new FrameLayout.LayoutParams(0, 0));

        // 2) Transparent Hardware-Accelerated Riva/Netflix WebView
        webView = new WebView(this);
        webView.setBackgroundColor(Color.TRANSPARENT);
        webView.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setAllowFileAccess(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        applyAntiWebViewDetection(webView);
        webView.addJavascriptInterface(new Bridge(), "Native");
        webView.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onCreateWindow(WebView view, boolean isDialog, boolean isUserGesture, android.os.Message resultMsg) {
                return false;
            }
        });
        webView.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                String scheme = req.getUrl().getScheme() != null ? req.getUrl().getScheme().toLowerCase() : "";
                if (!scheme.equals("http") && !scheme.equals("https") && !scheme.equals("file")) return true;
                String host = req.getUrl().getHost() != null ? req.getUrl().getHost().toLowerCase() : "";
                if (req.isForMainFrame() && !scheme.equals("file")
                        && !host.endsWith("abormze.github.io") && !host.endsWith("panel.greentv.uk")) {
                    return true;
                }
                return isBlockedAdHost(host);
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                String host = req.getUrl().getHost() != null ? req.getUrl().getHost().toLowerCase() : "";
                if (isBlockedAdHost(host)) {
                    return new WebResourceResponse("text/plain", "utf-8", new ByteArrayInputStream(new byte[0]));
                }
                return null;
            }
            @Override public void onPageFinished(WebView view, String url) {
                pushInitState();
                if (panel.isActivated()) {
                    loadAllContent(false);
                } else {
                    bg.execute(() -> {
                        if (panel.tryAutoRebind()) {
                            ui.post(() -> {
                                pushInitState();
                                loadAllContent(false);
                            });
                        }
                    });
                }
            }
        });
        root.addView(webView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // 3) ALWAYS-HIDDEN Background VOD Extractor WebView (NEVER shown to user!)
        vodWebLayer = new LinearLayout(this);
        vodWebLayer.setOrientation(LinearLayout.VERTICAL);
        vodWebLayer.setVisibility(View.INVISIBLE);
        vodWebLayer.setAlpha(0f);
        vodWebLayer.setClickable(false);
        vodWebLayer.setFocusable(false);
        vodWebTitle = new TextView(this);

        vodResolver = new WebView(this);
        WebSettings rws = vodResolver.getSettings();
        rws.setJavaScriptEnabled(true);
        rws.setDomStorageEnabled(true);
        rws.setMediaPlaybackRequiresUserGesture(false);
        rws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        applyAntiWebViewDetection(vodResolver);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(vodResolver, true);
        vodResolver.addJavascriptInterface(new Object() {
            @JavascriptInterface
            public void onIwaatchFiles(String videoUrl, String subUrl) {
                if (!vodResolving || videoUrl == null || videoUrl.isEmpty()) return;
                vodResolving = false;
                if (subUrl != null && !subUrl.isEmpty()) pendingSubUrl = subUrl;
                android.util.Log.i("TVONAIR_SUB", "onIwaatchFiles video=" + videoUrl + " sub=" + pendingSubUrl);
                Map<String, String> hdrs = new HashMap<>();
                hdrs.put("Referer", "https://iwaatch.com/");
                hdrs.put("Origin", "https://iwaatch.com");
                hdrs.put("Accept", "*/*");
                String ck = CookieManager.getInstance().getCookie(videoUrl);
                if (ck != null && !ck.isEmpty()) hdrs.put("Cookie", ck);
                String effSub = pendingSubUrl;
                if (pendingVodForceHe && effSub != null && !effSub.isEmpty()) {
                    try {
                        effSub = "https://panel.greentv.uk/api/v1/subtitles/he.vtt?src=" + java.net.URLEncoder.encode(effSub, "UTF-8");
                    } catch (Exception ignored) {}
                }
                final String finalSub = effSub;
                ui.post(() -> {
                    closeVodWeb();
                    evalJs("showToast('')");
                    currentChannel = null;
                    if (fsTitle != null) fsTitle.setText(pendingVodTitle);
                    enterFullscreen();
                    startExoUrl(videoUrl, WEB_UA, hdrs, finalSub);
                });
            }
        }, "VodBridge");
        final String fetchHookJs = "(function(){if(window.__mtkHooked)return;window.__mtkHooked=1;"
                + "var of=window.fetch;window.fetch=function(u,o){return of.apply(this,arguments).then(function(r){"
                + "try{var url=typeof u==='string'?u:(u&&u.url||'');"
                + "if(url.indexOf('/files')>=0){r.clone().json().then(function(j){"
                + "var d=j&&j.data&&j.data.urls;if(!d)return;"
                + "var st=d.stream||{};var v=st['1080p']||st['720p']||st['480p']||Object.values(st)[0]||'';"
                + "var sb=d.subtitles||{};var s=sb['ar']||sb['ar2']||Object.values(sb)[0]||'';"
                + "if(v&&window.VodBridge)VodBridge.onIwaatchFiles(v,s);"
                + "}).catch(function(){});}}catch(e){}return r;});};})();";
        vodResolver.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onCreateWindow(WebView view, boolean isDialog, boolean isUserGesture, android.os.Message resultMsg) {
                return false;
            }
        });
        vodResolver.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                view.evaluateJavascript(fetchHookJs, null);
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                view.evaluateJavascript(fetchHookJs, null);
                view.evaluateJavascript(
                        "(function(){try{if(window.jwplayer)jwplayer().play(true);}catch(e){}"
                                + "try{document.querySelectorAll('#player,.jw-icon-display,.vjs-big-play-button,video').forEach(function(el){el.click();if(el.play)el.play().catch(function(){});});}catch(e){}})()",
                        null);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                String scheme = req.getUrl().getScheme() != null ? req.getUrl().getScheme().toLowerCase() : "";
                if (!scheme.equals("http") && !scheme.equals("https")) return true;
                String host = req.getUrl().getHost() != null ? req.getUrl().getHost().toLowerCase() : "";
                if (isBlockedAdHost(host)) return true;
                if (!req.isForMainFrame()) return false;
                if ("3isk".equals(pendingVodSource)) {
                    return isBlockedAdHost(host);
                }
                if ("plus".equals(pendingVodSource)) {
                    return !(host.contains("vidlink") || host.contains("vidfast") || host.contains("vidsrc")
                            || host.contains("primesrc") || host.contains("cinesrc") || host.contains("hakunaymatata")
                            || host.contains("cloudflare") || host.contains("jwplayer"));
                }
                return !(host.contains("vidhls") || host.contains("iwaatch") || host.contains("shoofmax")
                        || host.contains("dimakids") || host.contains("moviztime") || host.contains("fasel")
                        || host.contains("arabic-toons") || host.contains("hamml") || host.contains("imovietime")
                        || host.contains("3isk") || host.contains("miravd") || host.contains("mwdy") || host.contains("ukrcdn"));
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                String u = req.getUrl().toString();
                String low = u.toLowerCase();
                String host = req.getUrl().getHost() != null ? req.getUrl().getHost().toLowerCase() : "";
                if (isBlockedAdHost(host)) {
                    return new WebResourceResponse("text/plain", "utf-8", new ByteArrayInputStream(new byte[0]));
                }
                String path = req.getUrl().getPath() != null ? req.getUrl().getPath().toLowerCase() : "";
                if (!"plus".equals(pendingVodSource) && (path.endsWith(".vtt") || path.endsWith(".srt") || low.contains(".vtt?") || low.contains(".srt?"))) {
                    if (pendingSubUrl.isEmpty() || low.contains("ar") || low.contains("arab")) {
                        pendingSubUrl = u;
                    }
                }
                boolean isMediaReq = path.endsWith("/master.txt") || path.endsWith(".m3u8") || low.contains(".m3u8?")
                        || path.endsWith(".mp4") || ("plus".equals(pendingVodSource) && (low.contains(".mp4?") || low.contains("/playlist") || low.contains("master.m3u8")));
                if (vodResolving && "GET".equals(req.getMethod()) && isMediaReq) {
                    vodResolving = false;
                    Map<String, String> hdrs = new HashMap<>();
                    Map<String, String> orig = req.getRequestHeaders();
                    String ref = "";
                    String org = "";
                    if ("iwaatch".equals(pendingVodSource)) {
                        ref = "https://iwaatch.com/";
                        org = "https://iwaatch.com";
                    } else if ("vidhls".equals(pendingVodSource) || u.contains("vidhls")) {
                        ref = "https://vidhls.com/";
                        org = "https://vidhls.com";
                    } else if ("shoofmax".equals(pendingVodSource)) {
                        ref = "https://shoofmax.com/";
                        org = "https://shoofmax.com";
                    }
                    if (orig != null) {
                        for (Map.Entry<String, String> e : orig.entrySet()) {
                            if ("referer".equalsIgnoreCase(e.getKey()) && e.getValue() != null && !e.getValue().isEmpty()) ref = e.getValue();
                            if ("origin".equalsIgnoreCase(e.getKey()) && e.getValue() != null && !e.getValue().isEmpty()) org = e.getValue();
                        }
                    }
                    if (!ref.isEmpty()) hdrs.put("Referer", ref);
                    if (!org.isEmpty()) hdrs.put("Origin", org);
                    hdrs.put("Accept", "*/*");
                    String ck = CookieManager.getInstance().getCookie(u);
                    if (ck != null && !ck.isEmpty()) hdrs.put("Cookie", ck);
                    final String sub = pendingSubUrl;
                    final boolean isPlus = "plus".equals(pendingVodSource);
                    ui.postDelayed(() -> {
                        if (isPlus) {
                            android.util.Log.i("TVONAIR_SUB", "plus intercept video=" + u + " sub=" + sub);
                            closeVodWeb();
                            evalJs("showToast('')");
                            currentChannel = null;
                            if (fsTitle != null) fsTitle.setText(pendingVodTitle);
                            enterFullscreen();
                            startExoUrl(u, WEB_UA, hdrs, sub);
                            return;
                        }
                        vodResolver.evaluateJavascript(
                                "(function(){var t=document.querySelector('track[srclang=\"ar\"],track[src*=\"caption_ar\"],track[src*=\"ar.vtt\"],track[kind=\"subtitles\"],track[src]');return t?t.src:'';})()",
                                val -> {
                                    String domSub = "";
                                    if (val != null && val.length() > 2 && !"null".equals(val)) {
                                        try { domSub = new JSONArray("[" + val + "]").optString(0, ""); } catch (Exception ignored) {}
                                    }
                                    String finalSub = !domSub.isEmpty() ? domSub : (!pendingSubUrl.isEmpty() ? pendingSubUrl : sub);
                                    android.util.Log.i("TVONAIR_SUB", "intercept video=" + u + " sub=" + finalSub);
                                    closeVodWeb();
                                    evalJs("showToast('')");
                                    currentChannel = null;
                                    if (fsTitle != null) fsTitle.setText(pendingVodTitle);
                                    enterFullscreen();
                                    startExoUrl(u, WEB_UA, hdrs, finalSub);
                                }
                        );
                    }, 500);
                    return new WebResourceResponse("text/plain", "utf-8", new ByteArrayInputStream(new byte[0]));
                }
                return null;
            }
        });
        vodWebLayer.addView(vodResolver, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        root.addView(vodWebLayer, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        webView.bringToFront();

        // 4) Fullscreen Crimson-on-Black HUD
        buildFullscreenHud();
        root.addView(fsHud);

        // 5) Fingerprint OSD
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

        setContentView(root);
        initPlayer();
        loadUiHtml();
        Updater.handle(this, getIntent());
        Updater.check(this, VERSION_URL);
        ui.postDelayed(hbTask, 8000);
        ui.postDelayed(seekTick, 1000);
    }

    private void loadUiHtml() {
        final java.io.File cacheFile = new java.io.File(getFilesDir(), "ui_remote.html");
        bg.execute(() -> {
            String remote = null;
            HttpURLConnection c = null;
            try {
                c = (HttpURLConnection) new URL(UI_URL + "?t=" + System.currentTimeMillis()).openConnection();
                c.setConnectTimeout(3000);
                c.setReadTimeout(4000);
                c.setRequestProperty("User-Agent", PLAYER_UA);
                c.setRequestProperty("Cache-Control", "no-cache");
                if (c.getResponseCode() == 200) {
                    try (BufferedReader br = new BufferedReader(new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8))) {
                        StringBuilder sb = new StringBuilder();
                        String line;
                        while ((line = br.readLine()) != null) sb.append(line).append('\n');
                        String s = sb.toString();
                        if (s.length() > 5000 && s.contains("</html>") && s.contains("Native")) {
                            remote = s;
                            try (java.io.FileOutputStream fos = new java.io.FileOutputStream(cacheFile)) {
                                fos.write(s.getBytes(StandardCharsets.UTF_8));
                            } catch (Exception ignored) {}
                        }
                    }
                }
            } catch (Exception ignored) {
            } finally {
                if (c != null) try { c.disconnect(); } catch (Exception ignored) {}
            }
            if (remote == null && cacheFile.exists() && cacheFile.length() > 5000) {
                try (java.io.FileInputStream fis = new java.io.FileInputStream(cacheFile);
                     BufferedReader br = new BufferedReader(new InputStreamReader(fis, StandardCharsets.UTF_8))) {
                    StringBuilder sb = new StringBuilder();
                    String line;
                    while ((line = br.readLine()) != null) sb.append(line).append('\n');
                    String s = sb.toString();
                    if (s.contains("</html>") && s.contains("Native")) remote = s;
                } catch (Exception ignored) {}
            }
            final String htmlToLoad = remote;
            ui.post(() -> {
                if (isFinishing() || isDestroyed()) return;
                if (htmlToLoad != null) {
                    webView.loadDataWithBaseURL("file:///android_asset/", htmlToLoad, "text/html", "UTF-8", null);
                } else {
                    webView.loadUrl("file:///android_asset/tvgreen.html");
                }
            });
        });
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        Updater.handle(this, intent);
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
        bar.setBackgroundColor(0xE00A0B0E);
        bar.setPadding(dp(20), dp(14), dp(20), dp(16));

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
        fsStatus.setTextColor(0xFF10B981);
        fsStatus.setTextSize(13);
        fsStatus.setTypeface(Typeface.DEFAULT_BOLD);
        topRow.addView(fsStatus);
        bar.addView(topRow);

        // VOD SeekBar Row (auto-visible for Movies & Series!)
        fsSeekRow = new LinearLayout(this);
        fsSeekRow.setOrientation(LinearLayout.HORIZONTAL);
        fsSeekRow.setGravity(Gravity.CENTER_VERTICAL);
        fsSeekRow.setVisibility(View.GONE);
        LinearLayout.LayoutParams srp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        srp.topMargin = dp(8);
        fsSeekRow.setLayoutParams(srp);

        fsPosTxt = new TextView(this);
        fsPosTxt.setText("00:00");
        fsPosTxt.setTextColor(0xFFD1D5DB);
        fsPosTxt.setTextSize(12);
        fsSeekRow.addView(fsPosTxt);

        fsSeek = new SeekBar(this);
        fsSeek.setPadding(dp(10), 0, dp(10), 0);
        fsSeek.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar sb, int prog, boolean fromUser) {
                if (fromUser && fsPosTxt != null) fsPosTxt.setText(fmtTime(prog));
            }
            @Override public void onStartTrackingTouch(SeekBar sb) { userSeeking = true; ui.removeCallbacks(hideHudTask); }
            @Override public void onStopTrackingTouch(SeekBar sb) {
                userSeeking = false;
                if (player != null) player.seekTo(sb.getProgress());
                showFsHudBrief();
            }
        });
        fsSeekRow.addView(fsSeek, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        fsDurTxt = new TextView(this);
        fsDurTxt.setText("00:00");
        fsDurTxt.setTextColor(0xFFD1D5DB);
        fsDurTxt.setTextSize(12);
        fsSeekRow.addView(fsDurTxt);
        bar.addView(fsSeekRow);

        HorizontalScrollView hsv = new HorizontalScrollView(this);
        fsHudScroll = hsv;
        fsHudBtns.clear();
        hsv.setHorizontalScrollBarEnabled(false);
        LinearLayout.LayoutParams ap = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ap.topMargin = dp(10);
        hsv.setLayoutParams(ap);

        LinearLayout acts = new LinearLayout(this);
        acts.setOrientation(LinearLayout.HORIZONTAL);
        acts.addView(hudBtn("⏪ -15s", false, v -> seekBy(-15000)));
        fsPlayBtn = hudBtn("⏸", false, v -> { if (player != null) { if (player.isPlaying()) player.pause(); else player.play(); } });
        acts.addView(fsPlayBtn);
        acts.addView(hudBtn("+15s ⏩", false, v -> seekBy(15000)));
        acts.addView(hudBtn("◀ Prev", false, v -> zapChannel(-1)));
        acts.addView(hudBtn("Next ▶", false, v -> zapChannel(1)));
        acts.addView(hudBtn("🔊 Audio & Subs", false, v -> showAudioSubDialog()));
        fsAspectBtn = hudBtn("Aspect: " + aspectLabel(), false, v -> cycleAspect());
        fsFavBtn = hudBtn("☆ Fav", false, v -> toggleFavoriteByName(currentChannel != null ? currentChannel.name : ""));
        acts.addView(fsAspectBtn);
        acts.addView(fsFavBtn);
        acts.addView(hudBtn("Back", true, v -> exitFullscreen()));
        hsv.addView(acts);
        bar.addView(hsv);

        fsHud.addView(bar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        fsHudIdx = Math.max(0, fsHudBtns.indexOf(fsPlayBtn));
        updateFsHudFocus();
    }

    private Button hudBtn(String label, boolean isBack, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setTextSize(13);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setTag(isBack);
        b.setBackground(box(isBack ? 0xFF7F1D1D : 0xFF1C1E28, isBack ? 0x88EF4444 : 0x33FFFFFF, 10));
        b.setPadding(dp(14), dp(6), dp(14), dp(6));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.setMarginEnd(dp(8));
        b.setLayoutParams(lp);
        final int myIdx = fsHudBtns.size();
        fsHudBtns.add(b);
        b.setOnClickListener(v -> {
            fsHudIdx = myIdx;
            updateFsHudFocus();
            click.onClick(v);
            showFsHudBrief();
        });
        return b;
    }

    private void updateFsHudFocus() {
        if (fsHudBtns.isEmpty()) return;
        if (fsHudIdx < 0) fsHudIdx = 0;
        if (fsHudIdx >= fsHudBtns.size()) fsHudIdx = fsHudBtns.size() - 1;
        for (int i = 0; i < fsHudBtns.size(); i++) {
            Button b = fsHudBtns.get(i);
            boolean sel = (i == fsHudIdx);
            boolean isBack = Boolean.TRUE.equals(b.getTag());
            if (sel) {
                GradientDrawable d = new GradientDrawable();
                d.setColor(0xFF10B981);
                d.setCornerRadius(dp(10));
                d.setStroke(dp(2), 0xFFFFFFFF);
                b.setBackground(d);
                b.setTextColor(0xFF04140D);
            } else if (isBack) {
                b.setBackground(box(0xFF7F1D1D, 0x88EF4444, 10));
                b.setTextColor(Color.WHITE);
            } else {
                b.setBackground(box(0xFF1C1E28, 0x33FFFFFF, 10));
                b.setTextColor(Color.WHITE);
            }
        }
        final Button cur = fsHudBtns.get(fsHudIdx);
        if (fsHudScroll != null) {
            fsHudScroll.post(() -> {
                int x = cur.getLeft() - (fsHudScroll.getWidth() - cur.getWidth()) / 2;
                fsHudScroll.scrollTo(Math.max(0, x), 0);
            });
        }
    }

    private void initPlayer() {
        DefaultRenderersFactory rf = new DefaultRenderersFactory(this) {
            @Override
            protected void buildAudioRenderers(
                    android.content.Context context,
                    int extensionRendererMode,
                    MediaCodecSelector mediaCodecSelector,
                    boolean enableDecoderFallback,
                    AudioSink audioSink,
                    Handler eventHandler,
                    AudioRendererEventListener eventListener,
                    ArrayList<Renderer> out) {
                super.buildAudioRenderers(context, EXTENSION_RENDERER_MODE_OFF, mediaCodecSelector,
                        enableDecoderFallback, audioSink, eventHandler, eventListener, out);
                out.add(0, new androidx.media3.decoder.ffmpeg.FfmpegAudioRenderer(eventHandler, eventListener, audioSink));
            }
        };
        rf.setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON)
                .setEnableDecoderFallback(true);
        player = new ExoPlayer.Builder(this, rf).build();
        playerView.setPlayer(player);
        applyAspectMode();

        player.addListener(new Player.Listener() {
            @Override public void onTracksChanged(Tracks tracks) {
                if (autoArTrackApplied || player == null || tracks == null) return;
                boolean hasAnyAudio = false;
                Tracks.Group prefAudioGroup = null;
                int prefAudioIdx = -1;
                Tracks.Group targetSubGroup = null;
                int targetSubIdx = -1;
                boolean targetSubIsForced = true;
                String wantLang = pendingVodForceHe ? "he" : "ar";
                for (Tracks.Group g : tracks.getGroups()) {
                    if (g.getType() == C.TRACK_TYPE_AUDIO) {
                        for (int i = 0; i < g.length; i++) {
                            if (!g.isTrackSupported(i)) continue;
                            hasAnyAudio = true;
                            Format f = g.getTrackFormat(i);
                            String lg = f.language == null ? "" : f.language.trim().toLowerCase();
                            String lb = f.label == null ? "" : f.label.trim().toLowerCase();
                            boolean audioMatch = pendingVodForceHe
                                    ? (lg.startsWith("he") || lg.startsWith("iw") || lb.contains("hebr") || lb.contains("עבר"))
                                    : (lg.startsWith("ar") || lb.contains("arab") || lb.contains("عرب"));
                            if (prefAudioGroup == null && audioMatch) {
                                prefAudioGroup = g;
                                prefAudioIdx = i;
                            }
                        }
                    } else if (g.getType() == C.TRACK_TYPE_TEXT) {
                        for (int i = 0; i < g.length; i++) {
                            if (!g.isTrackSupported(i)) continue;
                            Format f = g.getTrackFormat(i);
                            String lg = f.language == null ? "" : f.language.trim().toLowerCase();
                            String lb = f.label == null ? "" : f.label.trim().toLowerCase();
                            boolean match = pendingVodForceHe
                                    ? (lg.startsWith("he") || lg.startsWith("iw") || lb.contains("hebr") || lb.contains("עבר"))
                                    : (lg.startsWith("ar") || lb.contains("arab") || lb.contains("عرب"));
                            if (match) {
                                boolean forced = lb.contains("forced") || (f.selectionFlags & C.SELECTION_FLAG_FORCED) != 0;
                                if (targetSubGroup == null || (targetSubIsForced && !forced)) {
                                    targetSubGroup = g;
                                    targetSubIdx = i;
                                    targetSubIsForced = forced;
                                }
                            }
                        }
                    }
                }
                if (!hasAnyAudio) return;
                if (prefAudioGroup != null) {
                    autoArTrackApplied = true;
                    subsEnabled = false;
                    player.setTrackSelectionParameters(player.getTrackSelectionParameters()
                            .buildUpon()
                            .setOverrideForType(new TrackSelectionOverride(prefAudioGroup.getMediaTrackGroup(), prefAudioIdx))
                            .setTrackTypeDisabled(C.TRACK_TYPE_AUDIO, false)
                            .clearOverridesOfType(C.TRACK_TYPE_TEXT)
                            .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true)
                            .build());
                } else if (targetSubGroup != null) {
                    autoArTrackApplied = true;
                    subsEnabled = true;
                    player.setTrackSelectionParameters(player.getTrackSelectionParameters()
                            .buildUpon()
                            .setOverrideForType(new TrackSelectionOverride(targetSubGroup.getMediaTrackGroup(), targetSubIdx))
                            .setPreferredTextLanguage(wantLang)
                            .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, false)
                            .build());
                } else {
                    subsEnabled = true;
                    player.setTrackSelectionParameters(player.getTrackSelectionParameters()
                            .buildUpon()
                            .setPreferredTextLanguage(wantLang)
                            .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, false)
                            .build());
                }
            }
            @Override public void onPlaybackStateChanged(int state) {
                if (state == Player.STATE_READY) {
                    retryCount = 0;
                    stallCount = 0;
                    ui.removeCallbacks(bufferWatchdog);
                    pushStatus(currentChannel != null ? "LIVE" : "HD");
                    if (pendingResumeMs > 0 && currentChannel == null && !player.isCurrentMediaItemLive()) {
                        long resumeAt = pendingResumeMs;
                        pendingResumeMs = 0;
                        long dur = player.getDuration();
                        if (dur <= 0 || resumeAt < dur - 5000) {
                            player.seekTo(resumeAt);
                            evalJs("showToast('استئناف من " + fmtTime(resumeAt) + "')");
                        }
                    }
                } else if (state == Player.STATE_BUFFERING) {
                    pushStatus("Buffering...");
                    if (currentChannel != null) {
                        ui.removeCallbacks(bufferWatchdog);
                        ui.postDelayed(bufferWatchdog, 7000);
                    }
                } else if (state == Player.STATE_ENDED && currentChannel != null) {
                    final Channel target = currentChannel;
                    ui.postDelayed(() -> {
                        if (currentChannel == target) playChannel(target);
                    }, 1200);
                } else if (state == Player.STATE_ENDED && currentChannel == null) {
                    startAutoNextCountdown();
                }
            }
            @Override public void onPlayerError(PlaybackException error) {
                ui.removeCallbacks(bufferWatchdog);
                if (currentChannel != null) {
                    if (error.errorCode == PlaybackException.ERROR_CODE_BEHIND_LIVE_WINDOW && player != null) {
                        player.seekToDefaultPosition();
                        player.prepare();
                        player.setPlayWhenReady(true);
                        return;
                    }
                    retryCount++;
                    long delay = Math.min(5000L, 1200L * retryCount);
                    pushStatus("Reconnecting...");
                    final Channel target = currentChannel;
                    ui.postDelayed(() -> {
                        if (currentChannel == target) playChannel(target);
                    }, delay);
                } else {
                    pushStatus("Stream unavailable");
                }
            }
        });
    }

    private void evalJs(String js) {
        ui.post(() -> {
            if (webView != null) webView.evaluateJavascript(js, null);
        });
    }

    private void pushInitState() {
        try {
            String aid = Settings.Secure.getString(getContentResolver(), Settings.Secure.ANDROID_ID);
            if (aid == null) aid = Build.MODEL;
            JSONObject o = new JSONObject();
            o.put("activated", panel.isActivated());
            o.put("code", panel.getCode());
            o.put("expires", panel.getExpires());
            o.put("aspect", aspectLabel());
            o.put("mac", "02:00:00:00:00:00");
            o.put("sn", aid.toUpperCase());
            o.put("ver", getPackageManager().getPackageInfo(getPackageName(), 0).versionName);
            evalJs("onInit(" + JSONObject.quote(o.toString()) + ")");
        } catch (Exception ignored) {}
    }

    private void pushStatus(String s) {
        if (fsStatus != null) fsStatus.setText(s);
        evalJs("onStatus(" + JSONObject.quote(s) + ")");
    }

    private String cleanGroupName(String raw) {
        if (raw == null) return "Live TV";
        String g = raw.replaceAll("(?i)★?\\s*MTK\\s*PANEL\\s*[·•\\-|]*\\s*", "")
                .replaceAll("(?i)\\bMTK\\b", "").trim();
        return g.isEmpty() ? "Live TV" : g;
    }

    private String httpGet(String urlStr) {
        return httpGetWithRef(urlStr, null);
    }

    private String httpGetWithRef(String urlStr, String referer) {
        try {
            String cur = urlStr;
            HttpURLConnection hc = null;
            for (int hop = 0; hop < 4; hop++) {
                hc = (HttpURLConnection) new URL(cur).openConnection();
                hc.setInstanceFollowRedirects(true);
                hc.setConnectTimeout(9000);
                hc.setReadTimeout(12000);
                hc.setUseCaches(false);
                if (referer != null && !referer.isEmpty()) hc.setRequestProperty("Referer", referer);
                hc.setRequestProperty("Cache-Control", "no-cache");
                hc.setRequestProperty("Pragma", "no-cache");
                hc.setRequestProperty("User-Agent", WEB_UA);
                int code = hc.getResponseCode();
                if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
                    String loc = hc.getHeaderField("Location");
                    hc.disconnect();
                    if (loc == null || loc.isEmpty()) return "";
                    cur = new URL(new URL(cur), loc).toString();
                    continue;
                }
                if (code != 200) return "";
                break;
            }
            if (hc == null) return "";
            BufferedReader br = new BufferedReader(new InputStreamReader(hc.getInputStream(), StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) sb.append(line).append('\n');
            br.close();
            return sb.toString();
        } catch (Exception e) {
            return "";
        }
    }

    private String httpPostForm(String urlStr, String referer, String body) {
        try {
            HttpURLConnection hc = (HttpURLConnection) new URL(urlStr).openConnection();
            hc.setRequestMethod("POST");
            hc.setDoOutput(true);
            hc.setConnectTimeout(9000);
            hc.setReadTimeout(12000);
            hc.setUseCaches(false);
            hc.setRequestProperty("User-Agent", WEB_UA);
            hc.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
            if (referer != null && !referer.isEmpty()) hc.setRequestProperty("Referer", referer);
            byte[] out = body.getBytes(StandardCharsets.UTF_8);
            hc.getOutputStream().write(out);
            if (hc.getResponseCode() != 200) return "";
            BufferedReader br = new BufferedReader(new InputStreamReader(hc.getInputStream(), StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) sb.append(line).append('\n');
            br.close();
            return sb.toString();
        } catch (Exception e) {
            return "";
        }
    }

    private volatile long lastLiveRefreshMs = 0;
    private final Runnable autoLiveRefreshTask = new Runnable() {
        @Override public void run() {
            if (panel != null && panel.isActivated() && !isFullscreen) {
                refreshLiveOnly();
                fetchMatchesAsync();
            }
            ui.postDelayed(this, 60_000L);
        }
    };

    private long parseTodayHmMs(String hm, String tzId) {
        try {
            String[] p = hm.trim().split(":");
            if (p.length < 2) return 0;
            java.util.Calendar cal = java.util.Calendar.getInstance(java.util.TimeZone.getTimeZone(tzId));
            cal.set(java.util.Calendar.HOUR_OF_DAY, Integer.parseInt(p[0].trim()));
            cal.set(java.util.Calendar.MINUTE, Integer.parseInt(p[1].trim()));
            cal.set(java.util.Calendar.SECOND, 0);
            cal.set(java.util.Calendar.MILLISECOND, 0);
            return cal.getTimeInMillis();
        } catch (Exception e) { return 0; }
    }

    private void fetchMatchesAsync() {
        bg.execute(() -> {
            List<JSONObject> liveList = new ArrayList<>();
            List<JSONObject> preList = new ArrayList<>();
            long now = System.currentTimeMillis();

            // 0) Remote external schedule override (zero APK update needed when populated)
            try {
                String rem = httpGet("https://abormze.github.io/MTK-MEDIA/vod/matches.json?t=" + now);
                if (rem != null && rem.trim().startsWith("[")) {
                    JSONArray rArr = new JSONArray(rem);
                    if (rArr.length() > 0) {
                        evalJs("if(window.onMatches) onMatches(" + JSONObject.quote(rArr.toString()) + ")");
                        return;
                    }
                }
            } catch (Exception ignored) {}

            // 1) Official MENA Match Center (beIN SPORTS 1-5, Thamanya 1-3 Saudi, AD 1-2 / StarzPlay Serie A)
            try {
                String yk = httpGet("https://www.yallakora.com/match-center?_t=" + now);
                if (yk != null && yk.length() > 500) {
                    Matcher mi = Pattern.compile("<div[^>]+liveScoreMatchId=\"\\d+\"[^>]+class=\"([^\"]+)\"[^>]*>([\\s\\S]*?)</a>\\s*</div>").matcher(yk);
                    while (mi.find()) {
                        String cls = mi.group(1);
                        String blk = mi.group(2);
                        Matcher mCh = Pattern.compile("class=\"channel[^\"]*\">([^<]+)<").matcher(blk);
                        String rawCh = mCh.find() ? unescapeHtml(mCh.group(1)).trim() : "";
                        String chKey = "";
                        String chLabel = rawCh;
                        String lc = rawCh.toLowerCase();
                        Matcher mb = Pattern.compile("bein\\s*sports?\\s*(?:hd\\s*)?([1-5])\\b").matcher(lc);
                        Matcher mt = Pattern.compile("(?:ثمانية|thamanya|th)\\s*([1-3])").matcher(rawCh);
                        Matcher ma = Pattern.compile("(?:أبوظبي|ابوظبي|ad\\s*sports?|starzplay)\\s*([1-2])?").matcher(lc);
                        if (mb.find()) {
                            chKey = "bein" + mb.group(1);
                            chLabel = "beIN SPORTS " + mb.group(1);
                        } else if (mt.find()) {
                            chKey = "th" + mt.group(1);
                            chLabel = "TH " + mt.group(1);
                        } else if (ma.find()) {
                            String n = ma.group(1) != null ? ma.group(1) : "1";
                            chKey = "ad" + n;
                            chLabel = "AD " + n;
                        } else {
                            continue;
                        }
                        Matcher mA = Pattern.compile("class=\"teams teamA\"[\\s\\S]*?<img[^>]+src=\"([^\"]+)\"[\\s\\S]*?<p>([^<]+)</p>").matcher(blk);
                        Matcher mB = Pattern.compile("class=\"teams teamB\"[\\s\\S]*?<img[^>]+src=\"([^\"]+)\"[\\s\\S]*?<p>([^<]+)</p>").matcher(blk);
                        if (!mA.find() || !mB.find()) continue;
                        String homeLogo = mA.group(1).replace("\\", "/");
                        String home = unescapeHtml(mA.group(2)).trim();
                        String awayLogo = mB.group(1).replace("\\", "/");
                        String away = unescapeHtml(mB.group(2)).trim();
                        Matcher mSc = Pattern.compile("class=\"score\">([^<]*)<").matcher(blk);
                        String s1 = mSc.find() ? mSc.group(1).trim() : "0";
                        String s2 = mSc.find() ? mSc.group(1).trim() : "0";
                        if (s1.isEmpty() || "-".equals(s1)) s1 = "0";
                        if (s2.isEmpty() || "-".equals(s2)) s2 = "0";
                        Matcher mTm = Pattern.compile("class=\"time\">([^<]+)<").matcher(blk);
                        String timeStr = mTm.find() ? mTm.group(1).trim() : "";
                        Matcher mSt = Pattern.compile("class=\"matchStatus\"[\\s\\S]*?<span>([^<]+)<").matcher(blk);
                        String detail = mSt.find() ? unescapeHtml(mSt.group(1)).trim() : "";
                        Matcher mDt = Pattern.compile("class=\"date\">([^<]+)<").matcher(blk);
                        String round = mDt.find() ? unescapeHtml(mDt.group(1)).trim() : "";
                        long koMs = parseTodayHmMs(timeStr, "Asia/Jerusalem");
                        String state = cls.contains("now") ? "in" : (cls.contains("finish") ? "post" : "pre");
                        if ("post".equals(state)) continue;
                        JSONObject o = new JSONObject();
                        o.put("home", home);
                        o.put("away", away);
                        o.put("homeLogo", homeLogo);
                        o.put("awayLogo", awayLogo);
                        o.put("homeScore", s1);
                        o.put("awayScore", s2);
                        o.put("state", state);
                        o.put("detail", detail.isEmpty() ? timeStr : detail);
                        o.put("timeStr", timeStr);
                        o.put("kickoffMs", koMs);
                        o.put("league", round.isEmpty() ? chLabel : round);
                        o.put("chKey", chKey);
                        o.put("chLabel", chLabel);
                        if ("in".equals(state)) liveList.add(o); else preList.add(o);
                    }
                }
            } catch (Exception ignored) {}

            // 2) Official Sport 1-4 Broadcast Schedule (sport1.maariv.co.il/broadcast-schedule/)
            try {
                String s1 = httpGet("https://sport1.maariv.co.il/broadcast-schedule/");
                if (s1 != null && s1.length() > 500) {
                    java.text.SimpleDateFormat df = new java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US);
                    df.setTimeZone(java.util.TimeZone.getTimeZone("Asia/Jerusalem"));
                    String today = df.format(new java.util.Date(now));
                    String[][] chMap = new String[][] {
                        {"sport1-1-channel-logo", "sport1", "Sport 1"},
                        {"sport1-3-channel-logo", "sport2", "Sport 2"},
                        {"sport1-4-channel-logo", "sport3", "Sport 3"},
                        {"sport1-5-channel-logo", "sport4", "Sport 4"}
                    };
                    for (String[] cm : chMap) {
                        int idx = s1.indexOf(cm[0]);
                        if (idx < 0) continue;
                        int dIdx = s1.indexOf("shows-container-for-" + today, idx);
                        if (dIdx < 0 || dIdx - idx > 2500) continue;
                        int endIdx = s1.indexOf("shows-container-for-", dIdx + 30);
                        if (endIdx < 0 || endIdx - dIdx > 12000) endIdx = Math.min(s1.length(), dIdx + 8000);
                        String sub = s1.substring(dIdx, endIdx);
                        Matcher ms = Pattern.compile("show-starting-time\">\\s*([0-2]\\d:[0-5]\\d)\\s*</p>([\\s\\S]*?)show-name\">([^<]+)</p>(?:\\s*<p class=\"show-description\">([^<]*)</p>)?").matcher(sub);
                        while (ms.find()) {
                            String hm = ms.group(1).trim();
                            String mid = ms.group(2);
                            if (!mid.contains("ישיר")) continue;
                            String title = unescapeHtml(ms.group(3)).trim();
                            String desc = ms.group(4) != null ? unescapeHtml(ms.group(4)).trim() : cm[2];
                            long koMs = parseTodayHmMs(hm, "Asia/Jerusalem");
                            if (koMs == 0 || now > koMs + 125 * 60_000L) continue;
                            boolean isLive = now >= koMs;
                            JSONObject o = new JSONObject();
                            String[] parts = title.split("\\s+-\\s+");
                            if (parts.length == 2) { o.put("home", parts[0].trim()); o.put("away", parts[1].trim()); }
                            else { o.put("home", title); o.put("away", ""); }
                            o.put("homeLogo", ""); o.put("awayLogo", "");
                            o.put("homeScore", ""); o.put("awayScore", "");
                            o.put("state", isLive ? "in" : "pre");
                            o.put("detail", isLive ? "" : hm);
                            o.put("timeStr", hm);
                            o.put("kickoffMs", koMs);
                            o.put("league", desc.isEmpty() ? cm[2] : desc);
                            o.put("chKey", cm[1]);
                            o.put("chLabel", cm[2]);
                            if (isLive) liveList.add(o); else preList.add(o);
                        }
                    }
                }
            } catch (Exception ignored) {}

            // 3) Official Sport 5 Broadcast Sheet (m.sport5.co.il/Ajax/GetBroadcastSheetData.aspx)
            try {
                java.text.SimpleDateFormat df5 = new java.text.SimpleDateFormat("dd/MM/yyyy", java.util.Locale.US);
                df5.setTimeZone(java.util.TimeZone.getTimeZone("Asia/Jerusalem"));
                String s5 = httpGet("https://m.sport5.co.il/Ajax/GetBroadcastSheetData.aspx?date=" + df5.format(new java.util.Date(now)) + "&channel=");
                if (s5 != null && s5.length() > 200) {
                    String[] sections = s5.split("<tr class=\"tr-header\">");
                    for (int i = 1; i < sections.length; i++) {
                        String sec = sections[i];
                        String head = sec.substring(0, Math.min(sec.length(), 300)).toLowerCase();
                        String chKey = "", chLabel = "";
                        if (head.contains("sport5_channel")) { chKey = "5sport"; chLabel = "Sport 5"; }
                        else if (head.contains("5plus")) { chKey = "5plus"; chLabel = "5 Plus"; }
                        else if (head.contains("5live")) { chKey = "5live"; chLabel = "5 Live"; }
                        else if (head.contains("5_gold") || head.contains("5gold")) { chKey = "5gold"; chLabel = "5 Gold"; }
                        else if (head.contains("5_stars") || head.contains("5stars")) { chKey = "5stars"; chLabel = "5 Stars"; }
                        else { continue; }
                        Matcher mr = Pattern.compile("<td class=\"date\">\\s*([0-2]\\d:[0-5]\\d)([\\s\\S]*?)<td class=\"text\">([^<]+)</td>").matcher(sec);
                        while (mr.find()) {
                            String hm = mr.group(1).trim();
                            String mid = mr.group(2);
                            String title = unescapeHtml(mr.group(3)).trim();
                            if (!mid.contains("ישיר") || title.contains("מוקלט")
                                    || title.contains("חדשות הספורט") || title.contains("מגרש פתוח")
                                    || title.contains("יציע העיתונות") || title.contains("חמישיות")) continue;
                            long koMs = parseTodayHmMs(hm, "Asia/Jerusalem");
                            if (koMs == 0 || now > koMs + 125 * 60_000L) continue;
                            boolean isLive = now >= koMs;
                            JSONObject o = new JSONObject();
                            o.put("home", title); o.put("away", "");
                            o.put("homeLogo", ""); o.put("awayLogo", "");
                            o.put("homeScore", ""); o.put("awayScore", "");
                            o.put("state", isLive ? "in" : "pre");
                            o.put("detail", isLive ? "" : hm);
                            o.put("timeStr", hm);
                            o.put("kickoffMs", koMs);
                            o.put("league", chLabel);
                            o.put("chKey", chKey);
                            o.put("chLabel", chLabel);
                            if (isLive) liveList.add(o); else preList.add(o);
                        }
                    }
                }
            } catch (Exception ignored) {}

            List<JSONObject> allM = new ArrayList<>(liveList);
            allM.addAll(preList);
            java.util.Collections.sort(allM, (a, b) -> {
                String ka = a.optString("chKey", "").toLowerCase();
                String kb = b.optString("chKey", "").toLowerCase();
                int ta = ka.startsWith("bein") ? 0 : (ka.startsWith("th") ? 1 : (ka.startsWith("ad") ? 2 : 3));
                int tb = kb.startsWith("bein") ? 0 : (kb.startsWith("th") ? 1 : (kb.startsWith("ad") ? 2 : 3));
                if (ta != tb) return Integer.compare(ta, tb);
                int sa = "in".equals(a.optString("state")) ? 0 : 1;
                int sb = "in".equals(b.optString("state")) ? 0 : 1;
                if (sa != sb) return Integer.compare(sa, sb);
                return Long.compare(a.optLong("kickoffMs", 0), b.optLong("kickoffMs", 0));
            });
            JSONArray out = new JSONArray();
            Set<String> seenMatch = new HashSet<>();
            Set<String> seenChannel = new HashSet<>();
            for (JSONObject o : allM) {
                String ck = o.optString("chKey", "").toLowerCase();
                if (!ck.isEmpty() && !seenChannel.add(ck)) continue;
                String dk = (ck + "|" + o.optString("timeStr", "") + "|" + o.optString("home", "") + "|" + o.optString("away", "")).toLowerCase().replaceAll("\\s+", " ").trim();
                if (!seenMatch.add(dk)) continue;
                if (out.length() < 36) out.put(o);
            }
            evalJs("if(window.onMatches) onMatches(" + JSONObject.quote(out.toString()) + ")");
        });
    }

    private void refreshLiveOnly() {
        lastLiveRefreshMs = System.currentTimeMillis();
        bg.execute(() -> {
            panel.refreshManifest();
            MtkPanelClient.CatalogResult cat = panel.fetchCatalog();
            if (cat == null || cat.items.isEmpty()) {
                if (panel.tryAutoRebind()) {
                    cat = panel.fetchCatalog();
                }
            }
            List<Channel> live = new ArrayList<>();
            int nextNum = 1;
            if (cat != null) {
                for (MtkPanelClient.PanelItem it : cat.items) {
                    if ("live".equalsIgnoreCase(it.kind) || it.kind == null || it.kind.isEmpty()) {
                        Channel c = new Channel();
                        c.num = nextNum++;
                        c.id = it.opaqueId;
                        c.name = it.name;
                        c.group = cleanGroupName(it.group);
                        c.kind = "live";
                        c.fromPanel = true;
                        live.add(c);
                    }
                }
            }
            live.addAll(fetchPastebinChannels(nextNum));
            if (live.isEmpty()) return;
            ui.post(() -> {
                allLive.clear();
                allLive.addAll(live);
                pushCatalogJson();
            });
        });
    }

    private void loadAllContent(boolean silent) {
        // 1) Fast Live TV load (Panel + Pastebin) + periodic live auto-sync every 3 min
        refreshLiveOnly();
        fetchMatchesAsync();
        ui.removeCallbacks(autoLiveRefreshTask);
        ui.postDelayed(autoLiveRefreshTask, 60_000L);

        // 2) Parallel VOD & Series load — Stage 1 (instant) then Stage 2 (full verified database)
        bg.execute(() -> {
            List<Channel> movies = new ArrayList<>();
            List<Channel> series = new ArrayList<>();
            Set<String> seenMov = new HashSet<>();
            Set<String> seenSer = new HashSet<>();

            // Stage 1: Server-managed VOD FIRST (Akwam 2026 + MySeed/Netflix) + iWaatch clean 1080p + MovizTime fallback
            fetchDynamicVodSources(movies, series, seenMov, seenSer);
            fetchIwaatchApiRange(movies, seenMov, 0, 200);
            fetchMovizTime("https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-2025/", "أفلام 2025", "movie", movies, seenMov);
            fetchMovizTime("https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-2024/", "أفلام 2024", "movie", movies, seenMov);
            fetchMovizTime("https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-%d8%a3%d8%ac%d9%86%d8%a8%d9%8a%d8%a9/action/", "أفلام أكشن", "movie", movies, seenMov);
            fetchMovizTime("https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-%d8%a3%d8%ac%d9%86%d8%a8%d9%8a%d8%a9/%d8%b1%d8%b9%d8%a8-%d9%85%d8%aa%d8%b1%d8%ac%d9%85/", "أفلام رعب", "movie", movies, seenMov);
            fetchMovizTime("https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-%d8%a3%d8%ac%d9%86%d8%a8%d9%8a%d8%a9/comedy/", "أفلام كوميدي", "movie", movies, seenMov);
            fetchMovizTime("https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-%d8%a3%d8%ac%d9%86%d8%a8%d9%8a%d8%a9/drama/", "أفلام دراما", "movie", movies, seenMov);
            fetchMovizTime("https://moviztime.shop/series/", "مسلسلات أجنبية", "series", series, seenSer);

            // Full Classic, Kids, Arabic, Turkish, Wadi, Documentaries (no caps)
            fetchShoofMaxClassic(movies);
            fetchKidsCatalog(movies, series);
            fetchGhSeries("https://abormze.github.io/MTK-MEDIA/syria/cat.json", "syria", "مسلسلات عربية", series, 5000);
            fetchGhSeries("https://abormze.github.io/MTK-MEDIA/turkish/cat.json", "turkish", "مسلسلات تركية", series, 5000);
            fetchWadiSeries(series);
            fetchGhSeries("https://abormze.github.io/MTK-MEDIA/doc/cat.json", "doc", "وثائقي", series, 5000);

            pushVodLists(new ArrayList<>(movies), new ArrayList<>(series));

            // Stage 2: Load remaining full iWaatch database (all ~1,731 movies) + MovizTime pages 2..5
            fetchIwaatchApiRange(movies, seenMov, 200, 2000);
            String[][] mtCats = new String[][] {
                    {"https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-2026/", "أحدث الأفلام 2026", "movie"},
                    {"https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-2025/", "أفلام 2025", "movie"},
                    {"https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-2024/", "أفلام 2024", "movie"},
                    {"https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-%d8%a3%d8%ac%d9%86%d8%a8%d9%8a%d8%a9/action/", "أفلام أكشن", "movie"},
                    {"https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-%d8%a3%d8%ac%d9%86%d8%a8%d9%8a%d8%a9/%d8%b1%d8%b9%d8%a8-%d9%85%d8%aa%d8%b1%d8%ac%d9%85/", "أفلام رعب", "movie"},
                    {"https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-%d8%a3%d8%ac%d9%86%d8%a8%d9%8a%d8%a9/comedy/", "أفلام كوميدي", "movie"},
                    {"https://moviztime.shop/category/%d8%a3%d9%81%d9%84%d8%a7%d9%85-%d8%a3%d8%ac%d9%86%d8%a8%d9%8a%d8%a9/drama/", "أفلام دراما", "movie"},
                    {"https://moviztime.shop/series/", "مسلسلات أجنبية", "series"}
            };
            for (int pg = 2; pg <= 5; pg++) {
                for (String[] mc : mtCats) {
                    boolean isSer = "series".equals(mc[2]);
                    fetchMovizTime(mc[0] + "page/" + pg + "/", mc[1], mc[2], isSer ? series : movies, isSer ? seenSer : seenMov);
                }
            }
            pushVodLists(new ArrayList<>(movies), new ArrayList<>(series));
        });
    }

    private void pushVodLists(List<Channel> movies, List<Channel> series) {
        ui.post(() -> {
            allMovies.clear();
            allMovies.addAll(movies);
            allSeries.clear();
            allSeries.addAll(series);
            try {
                JSONObject o = new JSONObject();
                o.put("movies", toJsonArray(allMovies));
                o.put("series", toJsonArray(allSeries));
                evalJs("onVodLoaded(" + JSONObject.quote(o.toString()) + ")");
            } catch (Exception ignored) {}
        });
    }

    private void fetchIwaatchApiRange(List<Channel> out, Set<String> seen, int startOffset, int endOffset) {
        for (int off = startOffset; off < endOffset; off += 100) {
            String body = httpGet("https://iwaatch.com/api/v1/movie?offset=" + off + "&limit=100");
            if (body.isEmpty()) break;
            try {
                JSONObject root = new JSONObject(body);
                JSONArray arr = root.optJSONArray("data");
                if (arr == null || arr.length() == 0) break;
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject m = arr.optJSONObject(i);
                    if (m == null) continue;
                    JSONArray qs = m.optJSONArray("qualities");
                    if (qs == null || qs.length() == 0) continue;
                    String slug = m.optString("slug", "").trim();
                    if (slug.isEmpty() || !seen.add("iw:" + slug)) continue;
                    String title = m.optString("title_en", "").trim();
                    if (title.isEmpty()) title = m.optString("title_ar", slug.replace('-', ' ')).trim();
                    String cover = m.optString("cover", "");
                    if (cover.isEmpty()) continue;
                    String bgImg = m.optString("background", "");
                    String grp = "أحدث الأفلام";
                    JSONArray cats = m.optJSONArray("categories");
                    if (off >= 100 && cats != null && cats.length() > 0) {
                        JSONObject c0 = cats.optJSONObject(0);
                        String ar = c0 != null ? c0.optString("title_ar", "").trim() : "";
                        if (!ar.isEmpty()) {
                            if (ar.contains("اكشن") || ar.contains("أكشن")) grp = "أفلام أكشن";
                            else if (ar.contains("رعب")) grp = "أفلام رعب";
                            else if (ar.contains("كوميد")) grp = "أفلام كوميدي";
                            else if (ar.contains("درام")) grp = "أفلام دراما";
                            else grp = "أفلام " + ar;
                        }
                    }
                    boolean hasArSub = false;
                    JSONArray subs = m.optJSONArray("subtitles");
                    if (subs != null) {
                        for (int s = 0; s < subs.length(); s++) {
                            if ("ar".equalsIgnoreCase(subs.optString(s))) { hasArSub = true; break; }
                        }
                    }
                    Channel c = new Channel();
                    c.num = out.size() + 1;
                    c.id = "iw_" + out.size();
                    c.name = title;
                    c.group = grp;
                    c.kind = "movie";
                    c.poster = cover.startsWith("http") ? cover : ("https://iwaatch.com" + cover);
                    c.backdrop = !bgImg.isEmpty() ? (bgImg.startsWith("http") ? bgImg : ("https://iwaatch.com" + bgImg)) : c.poster;
                    c.pageUrl = "https://iwaatch.com/ar/view/" + slug;
                    c.badge = hasArSub ? "HD · AR" : "HD";
                    out.add(c);
                }
                JSONObject pg = root.optJSONObject("pagination");
                if (pg != null && !pg.optBoolean("hasMore", false)) break;
            } catch (Exception ignored) {
                break;
            }
        }
    }

    private void fetchMovizTime(String url, String group, String kind, List<Channel> out, Set<String> seen) {
        String html = httpGet(url);
        if (html.isEmpty()) return;
        Matcher ma = Pattern.compile("<article[^>]*class=\"[^\"]*pinbox[^\"]*\"[^>]*>(.*?)</article>", Pattern.DOTALL).matcher(html);
        while (ma.find()) {
            String block = ma.group(1);
            Matcher mh = Pattern.compile("href=\"([^\"]+)\"").matcher(block);
            Matcher mi = Pattern.compile("(?:data-src|src)=\"([^\"]+)\"").matcher(block);
            Matcher mt = Pattern.compile("title=\"([^\"]+)\"").matcher(block);
            if (!mh.find() || !mi.find()) continue;
            String link = mh.group(1);
            if (!seen.add("mt:" + link)) continue;
            String title = mt.find() ? mt.group(1) : "Movie";
            title = unescapeHtml(title).replaceAll("مشاهدة\\s+|مترجم\\s+اون\\s+لاين|اون\\s+لاين|كامل", "").trim();
            Channel c = new Channel();
            c.num = out.size() + 1;
            c.id = "mt_" + out.size();
            c.name = title;
            c.group = group;
            c.kind = kind;
            c.poster = mi.group(1);
            c.backdrop = c.poster;
            c.pageUrl = link;
            c.badge = "movie".equals(kind) ? "HD" : "SERIES";
            out.add(c);
        }
    }

    private void fetchShoofMaxClassic(List<Channel> out) {
        String raw = httpGet("https://shoofmax-static.b-cdn.net/v2/json/home.json");
        if (raw.isEmpty()) return;
        try {
            JSONArray sections = new JSONArray(raw);
            Set<Integer> seen = new HashSet<>();
            for (int s = 0; s < sections.length(); s++) {
                JSONArray lists = sections.optJSONObject(s).optJSONArray("lists");
                if (lists == null) continue;
                for (int l = 0; l < lists.length(); l++) {
                    JSONObject content = lists.optJSONObject(l).optJSONObject("content");
                    if (content == null) continue;
                    JSONArray items = content.optJSONArray("EG");
                    if (items == null && content.keys().hasNext()) items = content.optJSONArray(content.keys().next());
                    if (items == null) continue;
                    for (int i = 0; i < items.length(); i++) {
                        JSONObject it = items.optJSONObject(i);
                        if (it == null) continue;
                        int pid = it.optInt("pid", 0);
                        String title = it.optString("ptitle", "").trim();
                        String base = it.optString("presbase", "").trim();
                        if (pid == 0 || title.isEmpty() || base.isEmpty() || !seen.add(pid)) continue;
                        int eps = it.optInt("pepisodes", 0);
                        Channel c = new Channel();
                        c.num = out.size() + 1;
                        c.id = "cls_" + pid;
                        c.name = title;
                        c.group = "أفلام كلاسيك";
                        c.kind = "movie";
                        c.poster = "https://shoofmax-static.b-cdn.net/v2/img/program/main/" + base + "-2.jpg";
                        c.backdrop = c.poster;
                        c.pageUrl = "https://shoofmax.com/program/" + pid + (eps > 0 ? "?ep=1" : "");
                        c.badge = "CLASSIC";
                        out.add(c);
                    }
                }
            }
        } catch (Exception ignored) {}
    }

    private void fetchKidsCatalog(List<Channel> movies, List<Channel> series) {
        String raw = httpGet("https://abormze.github.io/MTK-MEDIA/kids/cat.json");
        if (raw.isEmpty()) return;
        try {
            JSONObject obj = new JSONObject(raw);
            JSONObject src = obj.optJSONObject("src");
            if (src == null) return;
            JSONArray dArr = src.optJSONArray("d");
            if (dArr == null) return;
            for (int i = 0; i < dArr.length(); i++) {
                JSONObject it = dArr.optJSONObject(i);
                if (it == null) continue;
                boolean isMv = it.optBoolean("mv", false);
                Channel c = new Channel();
                c.num = (isMv ? movies.size() : series.size()) + 1;
                c.id = "kid_" + i;
                c.name = it.optString("t", "Kids");
                c.group = isMv ? "أفلام أطفال" : "أطفال (Kids)";
                c.kind = isMv ? "movie" : "series";
                c.poster = it.optString("img", "");
                c.backdrop = c.poster;
                String u = it.optString("u", "");
                c.pageUrl = u.startsWith("http") ? u : ("https://arabic-toons.com/" + u);
                c.badge = "KIDS";
                if (isMv) movies.add(c); else series.add(c);
            }
        } catch (Exception ignored) {}
    }

    private void fetchGhSeries(String catUrl, String key, String group, List<Channel> out, int limit) {
        String raw = httpGet(catUrl);
        if (raw.isEmpty()) return;
        try {
            JSONObject obj = new JSONObject(raw);
            JSONArray arr = obj.optJSONArray("series");
            if (arr == null) return;
            for (int i = 0; i < Math.min(arr.length(), limit); i++) {
                JSONObject it = arr.optJSONObject(i);
                if (it == null) continue;
                String sid = it.optString("id", "");
                String img = it.optString("img", "");
                Channel c = new Channel();
                c.num = out.size() + 1;
                c.id = key + "_" + sid;
                c.name = it.optString("name", group);
                c.group = group;
                c.kind = "series";
                c.poster = img.startsWith("http") ? img : ("https://i.ytimg.com/vi/" + img + "/hqdefault.jpg");
                c.backdrop = c.poster;
                c.pageUrl = "gh:" + key + ":" + sid;
                c.badge = it.optInt("ne", 0) + " EP";
                out.add(c);
            }
        } catch (Exception ignored) {}
    }

    private void fetchDynamicVodSources(List<Channel> movies, List<Channel> series, Set<String> seenMov, Set<String> seenSer) {
        try {
            String raw = httpGet("https://abormze.github.io/MTK-MEDIA/vod/sources.json?t=" + System.currentTimeMillis());
            if (raw == null || raw.length() < 5) return;
            JSONArray srcs = new JSONArray(raw);
            for (int s = 0; s < srcs.length(); s++) {
                JSONObject src = srcs.optJSONObject(s);
                if (src == null) continue;
                String idPrefix = src.optString("id", "dyn");
                String group = src.optString("group", "مسلسلات");
                String kind = src.optString("kind", "series");
                List<Channel> target = "movie".equalsIgnoreCase(kind) ? movies : series;
                Set<String> seen = "movie".equalsIgnoreCase(kind) ? seenMov : seenSer;

                // 1) Live sync newest pages directly from source site (e.g. 3iskk.xyz) so new series appear immediately!
                String liveUrl = src.optString("liveUrl", "");
                int livePages = src.optInt("livePages", 0);
                if (!liveUrl.isEmpty() && livePages > 0) {
                    for (int p = 1; p <= livePages; p++) {
                        String pageU = (p == 1) ? liveUrl : (liveUrl + "page/" + p + "/");
                        String html = httpGet(pageU);
                        if (html == null || html.isEmpty()) break;
                        Matcher mb = Pattern.compile("<li class=\"type_item_box\">([\\s\\S]*?)</li>").matcher(html);
                        while (mb.find()) {
                            String blk = mb.group(1);
                            Matcher mh = Pattern.compile("href=\"(https?://[^\"]+/watch/tvshows/[^\"]+)\"").matcher(blk);
                            if (!mh.find()) continue;
                            String link = mh.group(1);
                            if (!seen.add(idPrefix + ":" + link)) continue;
                            Matcher mt = Pattern.compile("title=\"([^\"]+)\"").matcher(blk);
                            Matcher mi = Pattern.compile("data-image=\"([^\"]+)\"").matcher(blk);
                            String title = mt.find() ? unescapeHtml(mt.group(1)).trim() : group;
                            String img = mi.find() ? mi.group(1) : "";
                            Channel c = new Channel();
                            c.num = target.size() + 1;
                            c.id = idPrefix + "_" + target.size();
                            c.name = title;
                            c.group = group;
                            c.kind = kind;
                            c.poster = img;
                            c.backdrop = img;
                            c.pageUrl = link;
                            c.badge = "NEW · LIVE";
                            target.add(c);
                        }
                    }
                }

                // 2) Full catalog JSON (no APK update needed when updated on GitHub Pages)
                String catUrl = src.optString("catUrl", "");
                if (!catUrl.isEmpty()) {
                    String cRaw = httpGet(catUrl + "?t=" + System.currentTimeMillis());
                    if (cRaw != null && cRaw.length() > 10) {
                        JSONObject root = new JSONObject(cRaw);
                        JSONArray items = root.optJSONArray("items");
                        if (items != null) {
                            for (int i = 0; i < items.length(); i++) {
                                JSONObject it = items.optJSONObject(i);
                                if (it == null) continue;
                                String link = it.optString("url", "");
                                if (link.isEmpty() || !seen.add(idPrefix + ":" + link)) continue;
                                Channel c = new Channel();
                                c.num = target.size() + 1;
                                c.id = idPrefix + "_" + target.size();
                                c.name = it.optString("name", group);
                                c.group = group;
                                c.kind = kind;
                                c.poster = it.optString("img", "");
                                c.backdrop = c.poster;
                                c.pageUrl = link;
                                String b = it.optString("badge", "");
                                c.badge = !b.isEmpty() ? b : ("movie".equalsIgnoreCase(kind) ? "HD" : "SERIES");
                                target.add(c);
                            }
                        }
                    }
                }
            }
        } catch (Exception ignored) {}
    }

    private void fetchWadiSeries(List<Channel> out) {
        String raw = httpGet("https://abormze.github.io/MTK-MEDIA/wadi/cat.json");
        if (raw.isEmpty()) return;
        try {
            JSONObject obj = new JSONObject(raw);
            JSONArray eps = obj.optJSONArray("eps");
            if (eps == null || eps.length() == 0) return;
            String firstVid = eps.optJSONObject(0).optString("id", "");
            Channel c = new Channel();
            c.num = out.size() + 1;
            c.id = "wadi_main";
            c.name = "وادي الذئاب — جميع الأجزاء";
            c.group = "وادي الذئاب";
            c.kind = "series";
            c.poster = "https://i.ytimg.com/vi/" + firstVid + "/hqdefault.jpg";
            c.backdrop = c.poster;
            c.pageUrl = "wadi:all";
            c.badge = eps.length() + " EP";
            out.add(0, c);
        } catch (Exception ignored) {}
    }

    private void loadEpisodesForSeries(String title, String pageUrl) {
        bg.execute(() -> {
            JSONArray arr = new JSONArray();
            try {
                if ("wadi:all".equals(pageUrl)) {
                    JSONObject obj = new JSONObject(httpGet("https://abormze.github.io/MTK-MEDIA/wadi/cat.json"));
                    JSONArray eps = obj.optJSONArray("eps");
                    if (eps != null) {
                        for (int i = 0; i < eps.length(); i++) {
                            JSONObject e = eps.optJSONObject(i);
                            JSONObject o = new JSONObject();
                            o.put("label", "الحلقة " + (i + 1));
                            o.put("title", title + " - الحلقة " + (i + 1));
                            o.put("url", "yt:" + e.optString("id", ""));
                            arr.put(o);
                        }
                    }
                } else if (pageUrl.startsWith("json:")) {
                    String raw = httpGet(pageUrl.substring(5));
                    JSONObject obj = new JSONObject(raw);
                    JSONArray eps = obj.optJSONArray("episodes");
                    if (eps != null) {
                        for (int i = 0; i < eps.length(); i++) {
                            JSONObject e = eps.optJSONObject(i);
                            if (e == null) continue;
                            String u = e.optString("url", "");
                            if (u.isEmpty()) continue;
                            JSONObject o = new JSONObject();
                            o.put("label", e.optString("label", "الحلقة " + (i + 1)));
                            o.put("title", e.optString("title", title + " - الحلقة " + (i + 1)));
                            o.put("url", u);
                            arr.put(o);
                        }
                    }
                } else if (pageUrl.startsWith("gh:")) {
                    String[] parts = pageUrl.split(":");
                    String key = parts[1], sid = parts[2];
                    String raw = httpGet("https://abormze.github.io/MTK-MEDIA/" + key + "/s/" + sid + ".json");
                    JSONObject obj = new JSONObject(raw);
                    JSONArray seasons = obj.optJSONArray("seasons");
                    if (seasons != null) {
                        int n = 1;
                        for (int s = 0; s < seasons.length(); s++) {
                            JSONObject se = seasons.optJSONObject(s);
                            JSONArray eps = se != null ? se.optJSONArray("eps") : null;
                            if (eps == null) continue;
                            for (int i = 0; i < eps.length(); i++) {
                                JSONObject e = eps.optJSONObject(i);
                                String vid = e.optString("id", "");
                                if (vid.isEmpty()) continue;
                                JSONObject o = new JSONObject();
                                o.put("label", "الحلقة " + n);
                                o.put("title", title + " - الحلقة " + n);
                                o.put("url", "yt:" + vid);
                                arr.put(o);
                                n++;
                            }
                        }
                    }
                } else if (pageUrl.contains("3iskk.xyz")) {
                    String html = httpGet(pageUrl);
                    Set<String> seen = new HashSet<>();
                    int n = 1;
                    Matcher me = Pattern.compile("<a[^>]+class=['\"]ep-num['\"][^>]+href=['\"](https?://3iskk\\.xyz/watch/episodes/[^'\"]+)['\"][^>]*>([\\s\\S]*?)</a>").matcher(html);
                    List<String[]> found = new ArrayList<>();
                    while (me.find()) {
                        String epU = me.group(1);
                        if (!seen.add(epU)) continue;
                        Matcher mn = Pattern.compile("<b>(\\d+)</b>").matcher(me.group(2));
                        String epNum = mn.find() ? mn.group(1) : String.valueOf(n);
                        found.add(new String[]{epNum, epU});
                        n++;
                    }
                    // Reverse if descending so Episode 1 is first
                    if (found.size() > 1) {
                        try {
                            if (Integer.parseInt(found.get(0)[0]) > Integer.parseInt(found.get(found.size() - 1)[0])) {
                                Collections.reverse(found);
                            }
                        } catch (Exception ignored) {}
                    }
                    for (int i = 0; i < found.size(); i++) {
                        String epNum = found.get(i)[0];
                        JSONObject o = new JSONObject();
                        o.put("label", "الحلقة " + epNum);
                        o.put("title", title + " - الحلقة " + epNum);
                        o.put("url", found.get(i)[1]);
                        arr.put(o);
                    }
                } else {
                    // MovizTime (vidhls onclick) or DimaKids / Arabic-Toons (.episodes-grid + data-episode-id)
                    String actualUrl = pageUrl;
                    String html = httpGet(actualUrl);
                    if (!html.contains("episodes-grid") && actualUrl.contains("arabic-toons.com/")) {
                        actualUrl = actualUrl.replace("https://arabic-toons.com/", "https://www.dimakids.com/");
                        html = httpGet(actualUrl);
                    } else if (!html.contains("episodes-grid") && actualUrl.contains("dimakids.com/")) {
                        actualUrl = actualUrl.replace("https://www.dimakids.com/", "https://arabic-toons.com/");
                        html = httpGet(actualUrl);
                    }
                    String baseHost = actualUrl.substring(0, actualUrl.indexOf('/', 8));
                    Set<String> seen = new HashSet<>();
                    int idx = 1;
                    // 1) DimaKids / Arabic-Toons episodes-grid
                    int gIdx = html.indexOf("episodes-grid");
                    if (gIdx >= 0) {
                        Matcher mk = Pattern.compile("<a[^>]+href=\"([^\"]+)\"[^>]*>.*?data-episode-id=\"(\\d+)\"", Pattern.DOTALL).matcher(html.substring(gIdx));
                        while (mk.find()) {
                            String rawU = mk.group(1).replaceAll("#.*$", "");
                            String u = rawU.startsWith("http") ? rawU : (baseHost + (rawU.startsWith("/") ? rawU : ("/" + rawU)));
                            if (!seen.add(u)) continue;
                            JSONObject o = new JSONObject();
                            o.put("label", "الحلقة " + idx);
                            o.put("title", title + " - الحلقة " + idx);
                            o.put("url", u);
                            arr.put(o);
                            idx++;
                        }
                    }
                    // 2) MovizTime vidhls onclick episodes
                    if (arr.length() == 0) {
                        Matcher mv = Pattern.compile("onclick=\"[^\"]*(https?://[^'\"\\s]*vidhls\\.com/player/index\\.php\\?[^'\"\\s]+)[^\"]*\"[^>]*>([^<]{1,40})<", Pattern.CASE_INSENSITIVE).matcher(html);
                        while (mv.find()) {
                            String u = mv.group(1);
                            if (!seen.add(u)) continue;
                            String lbl = unescapeHtml(mv.group(2).trim());
                            JSONObject o = new JSONObject();
                            o.put("label", lbl.isEmpty() ? ("الحلقة " + idx) : lbl);
                            o.put("title", title + " - " + (lbl.isEmpty() ? ("الحلقة " + idx) : lbl));
                            o.put("url", u);
                            arr.put(o);
                            idx++;
                        }
                    }
                    // 3) Generic fallback
                    if (arr.length() == 0) {
                        Matcher m = Pattern.compile("href=\"([^\"]+(?:episode|الحلقة|ep)[^\"]*)\"[^>]*>([^<]{1,40})<", Pattern.CASE_INSENSITIVE).matcher(html);
                        while (m.find()) {
                            String u = m.group(1);
                            if (!seen.add(u)) continue;
                            if (!u.startsWith("http")) u = baseHost + (u.startsWith("/") ? u : ("/" + u));
                            JSONObject o = new JSONObject();
                            String lbl = unescapeHtml(m.group(2).trim());
                            o.put("label", lbl.isEmpty() ? ("الحلقة " + idx) : lbl);
                            o.put("title", title + " - " + (lbl.isEmpty() ? ("الحلقة " + idx) : lbl));
                            o.put("url", u);
                            arr.put(o);
                            idx++;
                        }
                    }
                }
            } catch (Exception ignored) {}
            final List<String[]> epList = new ArrayList<>();
            for (int i = 0; i < arr.length(); i++) {
                JSONObject eo = arr.optJSONObject(i);
                if (eo != null) epList.add(new String[]{eo.optString("title", title), eo.optString("url", "")});
            }
            ui.post(() -> {
                currentEpisodes.clear();
                currentEpisodes.addAll(epList);
                currentEpisodeIdx = -1;
                evalJs("showToast('')");
                evalJs("onEpisodes(" + JSONObject.quote(title) + "," + JSONObject.quote(arr.toString()) + ")");
            });
        });
    }

    private String unescapeHtml(String s) {
        if (s == null) return "";
        return s.replace("&#038;", "&").replace("&amp;", "&")
                .replace("&#8211;", "-").replace("&#8217;", "'")
                .replace("&quot;", "\"").replace("&#039;", "'");
    }

    private void closeVodWeb() {
        vodResolving = false;
        if (vodResolver != null) {
            vodResolver.stopLoading();
            vodResolver.loadUrl("about:blank");
        }
    }

    private void resolveAndPlayVod(String title, String pageUrl) {
        pendingVodTitle = title;
        pendingSubUrl = "";
        pendingVodSource = "";
        if (pageUrl == null || pageUrl.isEmpty()) return;
        currentEpisodeIdx = -1;
        for (int i = 0; i < currentEpisodes.size(); i++) {
            if (pageUrl.equals(currentEpisodes.get(i)[1])) {
                currentEpisodeIdx = i;
                break;
            }
        }
        if (currentEpisodeIdx >= 0) {
            evalJs("if(window.onActiveEp) onActiveEp(" + currentEpisodeIdx + ")");
        }
        ui.post(() -> {
            if (playerView != null) {
                playerView.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FILL);
                playerView.requestLayout();
            }
        });
        recordVodStart(title, pageUrl);

        // 0) Direct Native Video Stream (.mp4 / .mkv / .m3u8 / direct:) -> Instant Native ExoPlayer 16:9!
        if (pageUrl.startsWith("direct:") || pageUrl.matches("(?i).*\\.(?:mp4|mkv|m3u8|m4v|webm|avi)(?:\\?.*)?$")) {
            String rawMedia = pageUrl.startsWith("direct:") ? pageUrl.substring(7) : pageUrl;
            String coverSub = "";
            boolean coverMode = false;
            int scIdx = rawMedia.indexOf("#sub_cover=");
            if (scIdx >= 0) {
                coverMode = true;
                try {
                    coverSub = java.net.URLDecoder.decode(rawMedia.substring(scIdx + 11), "UTF-8");
                } catch (Exception ignored) {}
                rawMedia = rawMedia.substring(0, scIdx);
            } else {
                int subsIdx = rawMedia.indexOf("#subs=");
                if (subsIdx >= 0) {
                    String rawSubTail = rawMedia.substring(subsIdx + 6);
                    boolean hadHeFlag = rawSubTail.contains("&he_sub=1") || rawSubTail.contains("#he_sub");
                    rawSubTail = rawSubTail.replace("&he_sub=1", "").replace("#he_sub=1", "").replace("#he_sub", "");
                    try {
                        coverSub = java.net.URLDecoder.decode(rawSubTail, "UTF-8");
                    } catch (Exception ignored) {}
                    rawMedia = rawMedia.substring(0, subsIdx);
                    pendingVodForceHe = hadHeFlag || coverSub.contains("lang=he") || (title != null && title.matches(".*[\\u0590-\\u05FF].*"));
                } else {
                    boolean hadHeFlag = rawMedia.contains("#he_sub");
                    rawMedia = rawMedia.replace("#he_sub=1", "").replace("#he_sub", "");
                    pendingVodForceHe = hadHeFlag || (title != null && title.matches(".*[\\u0590-\\u05FF].*"));
                }
            }
            final String mediaUrl = rawMedia;
            final String finalCoverSub = coverSub;
            final boolean isCover = coverMode;
            ui.post(() -> {
                evalJs("showToast('')");
                currentChannel = null;
                if (fsTitle != null) fsTitle.setText(title);
                enterFullscreen();
                startExoUrl(mediaUrl, WEB_UA, new HashMap<>(), finalCoverSub);
                if (isCover && playerView != null && playerView.getSubtitleView() != null) {
                    SubtitleView sv = playerView.getSubtitleView();
                    sv.setStyle(new CaptionStyleCompat(Color.WHITE, 0xFF000000, 0xFF000000,
                            CaptionStyleCompat.EDGE_TYPE_NONE, 0, Typeface.DEFAULT_BOLD));
                    sv.setFractionalTextSize(SubtitleView.DEFAULT_TEXT_SIZE_FRACTION * 1.48f);
                    sv.setBottomPaddingFraction(0.11f);
                }
            });
            return;
        }

        // 0.5) Plus+ (VidLink / VidFast / VidSrc) Hidden Ad-Free Native ExoPlayer Extractor!
        if (pageUrl.startsWith("plus:")) {
            String rest = pageUrl.substring(5);
            final boolean forceHe = rest.contains("#he_sub");
            rest = rest.replace("#he_sub", "");
            String extSub = "";
            int subI = rest.indexOf("#sub=");
            if (subI >= 0) {
                String tail = rest.substring(subI + 5);
                int nh = tail.indexOf('#');
                if (nh >= 0) tail = tail.substring(0, nh);
                try { extSub = java.net.URLDecoder.decode(tail, "UTF-8"); } catch (Exception ignored) {}
                rest = rest.substring(0, subI) + (nh >= 0 ? rest.substring(subI + 5 + nh) : "");
            }
            String fbEmb = "";
            int fbI = rest.indexOf("#fb=");
            if (fbI >= 0) {
                String tail = rest.substring(fbI + 4);
                int nh = tail.indexOf('#');
                if (nh >= 0) tail = tail.substring(0, nh);
                try { fbEmb = java.net.URLDecoder.decode(tail, "UTF-8"); } catch (Exception ignored) {}
                rest = rest.substring(0, fbI);
            }
            final String primaryEmb = rest;
            final String secondaryEmb = fbEmb;
            final String finalExtSub = extSub;
            ui.post(() -> {
                if (player != null) player.pause();
                pendingVodSource = "plus";
                pendingVodTitle = title;
                pendingVodForceHe = forceHe;
                pendingSubUrl = finalExtSub;
                vodResolving = true;
                Map<String, String> h = new HashMap<>();
                h.put("Referer", "https://vidsrc.win/");
                vodResolver.loadUrl(primaryEmb, h);
                if (!secondaryEmb.isEmpty()) {
                    ui.postDelayed(() -> {
                        if (vodResolving && "plus".equals(pendingVodSource) && title.equals(pendingVodTitle)) {
                            Map<String, String> h2 = new HashMap<>();
                            h2.put("Referer", "https://vidsrc.win/");
                            vodResolver.loadUrl(secondaryEmb, h2);
                        }
                    }, 7000);
                }
                ui.postDelayed(() -> {
                    if (vodResolving && "plus".equals(pendingVodSource) && title.equals(pendingVodTitle)) {
                        closeVodWeb();
                        evalJs("showToast('Stream unavailable — try another title')");
                    }
                }, 17000);
            });
            return;
        }

        // 1) Ad-Free Native YouTube Extractor (Arabic / Turkish / Wadi / Doc / Hebrew VIP) -> Native ExoPlayer!
        if (pageUrl.startsWith("yt:")) {
            final boolean forceHe = pageUrl.contains("#he_sub") || (title != null && title.matches(".*[\\u0590-\\u05FF].*"));
            final String rawId = pageUrl.substring(3).split("#")[0];
            final String vid = rawId.replaceAll("[^A-Za-z0-9_-]", "");
            String srvSub = "";
            int subIdx = pageUrl.indexOf("#sub=");
            if (subIdx >= 0) {
                String tail = pageUrl.substring(subIdx + 5);
                int nextHash = tail.indexOf('#');
                if (nextHash >= 0) tail = tail.substring(0, nextHash);
                try { srvSub = java.net.URLDecoder.decode(tail, "UTF-8"); } catch (Exception ignored) {}
            }
            final String serverSub = srvSub;
            String fbUrl = "";
            int fbIdx = pageUrl.indexOf("#fb=");
            if (fbIdx >= 0) {
                String tail = pageUrl.substring(fbIdx + 4);
                int nextHash = tail.indexOf('#');
                if (nextHash >= 0) tail = tail.substring(0, nextHash);
                try { fbUrl = java.net.URLDecoder.decode(tail, "UTF-8"); } catch (Exception ignored) {}
            }
            final String fallbackMedia = fbUrl;
            bg.execute(() -> {
                try {
                    Yt.Res r = Yt.resolve(vid, serverSub == null || serverSub.isEmpty());
                    final String bestSub = (serverSub != null && !serverSub.isEmpty())
                            ? serverSub
                            : ((forceHe && r.subHe != null) ? Yt.downloadHeVtt(MainActivity.this, r.subHe) : null);
                    ui.post(() -> {
                        evalJs("showToast('')");
                        currentChannel = null;
                        if (fsTitle != null) fsTitle.setText(title);
                        enterFullscreen();
                        startExoYt(r.video, r.audio, bestSub != null ? bestSub : (forceHe ? r.subHe : null), forceHe);
                    });
                } catch (Exception e) {
                    if (fallbackMedia != null && !fallbackMedia.isEmpty()) {
                        ui.post(() -> {
                            evalJs("showToast('')");
                            currentChannel = null;
                            if (fsTitle != null) fsTitle.setText(title);
                            enterFullscreen();
                            startExoUrl(fallbackMedia, WEB_UA, new HashMap<>(), serverSub != null ? serverSub : "");
                            if (serverSub != null && !serverSub.isEmpty() && playerView != null && playerView.getSubtitleView() != null) {
                                SubtitleView sv = playerView.getSubtitleView();
                                sv.setStyle(new CaptionStyleCompat(Color.WHITE, 0xFF000000, 0xFF000000,
                                        CaptionStyleCompat.EDGE_TYPE_NONE, 0, Typeface.DEFAULT_BOLD));
                                sv.setFractionalTextSize(SubtitleView.DEFAULT_TEXT_SIZE_FRACTION * 1.48f);
                                sv.setBottomPaddingFraction(0.11f);
                            }
                        });
                    } else {
                        ui.post(() -> evalJs("showToast('Stream unavailable — try another episode')"));
                    }
                }
            });
            return;
        }

        // 1b) Direct Ad-Free Native HLS Extractor for 3iskk.xyz (قصة عشق) -> Native ExoPlayer 16:9!
        if (pageUrl.contains("3iskk.xyz")) {
            bg.execute(() -> {
                try {
                    String ph = "";
                    String pRef = pageUrl;
                    for (int attempt = 0; attempt < 2; attempt++) {
                        String eh = httpGet(pageUrl);
                        String wh = "";
                        String wref = pageUrl;
                        Matcher mw = Pattern.compile("<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>\\s*<i[^>]*></i>\\s*<span>مشاهدة الحلقة</span>").matcher(eh);
                        if (mw.find()) {
                            wref = mw.group(1).replace("&amp;", "&");
                            wh = httpGetWithRef(wref, pageUrl);
                        } else {
                            Matcher mf = Pattern.compile("<form[^>]+method=[\"']post[\"'][^>]+action=[\"']([^\"']+)[\"'][^>]*>([\\s\\S]*?)</form>", Pattern.CASE_INSENSITIVE).matcher(eh);
                            if (mf.find()) {
                                wref = mf.group(1).replace("&amp;", "&");
                                Matcher mNews = Pattern.compile("name=[\"']news[\"'][^>]+value=[\"']([^\"']+)[\"']").matcher(mf.group(2));
                                if (mNews.find()) {
                                    String body1 = "news=" + java.net.URLEncoder.encode(mNews.group(1), "UTF-8") + "&u=&submit=submit";
                                    wh = httpPostForm(wref, pageUrl, body1);
                                }
                            }
                        }
                        if (wh.isEmpty()) continue;
                        ph = wh;
                        pRef = wref;
                        Matcher mUrl = Pattern.compile("var\\s+myUrl\\s*=\\s*[\"']([^\"']+)[\"']").matcher(wh);
                        Matcher mVal = Pattern.compile("myInput\\.value\\s*=\\s*[\"']([^\"']+)[\"']").matcher(wh);
                        if (mUrl.find() && mVal.find()) {
                            String postUrl = mUrl.group(1);
                            String body2 = "news=" + java.net.URLEncoder.encode(mVal.group(1), "UTF-8") + "&u=&submit=submit";
                            ph = httpPostForm(postUrl, wref, body2);
                            pRef = postUrl;
                        }
                        if (ph.contains("<iframe")) break;
                    }
                    List<String> embeds = new ArrayList<>();
                    Matcher mIfr = Pattern.compile("<iframe[^>]+src=[\"'](https?://[^\"']+)[\"']").matcher(ph);
                    String baseEmb = mIfr.find() ? mIfr.group(1) : "";
                    if (baseEmb.contains("3iskk.xyz/embed/")) {
                        Matcher mBase = Pattern.compile("(https?://3iskk\\.xyz/embed/)(\\d+)(/[^\"']+)").matcher(baseEmb);
                        if (mBase.find()) {
                            String pref = mBase.group(1), suff = mBase.group(3);
                            for (int n = 1; n <= 3; n++) {
                                String embHtml = httpGetWithRef(pref + n + suff, pRef);
                                Matcher mIn = Pattern.compile("<iframe[^>]+src=[\"'](https?://[^\"']+)[\"']").matcher(embHtml);
                                if (mIn.find()) {
                                    String u = mIn.group(1);
                                    if (!embeds.contains(u)) embeds.add(u);
                                }
                            }
                        } else {
                            String embHtml = httpGetWithRef(baseEmb, pRef);
                            Matcher mIn = Pattern.compile("<iframe[^>]+src=[\"'](https?://[^\"']+)[\"']").matcher(embHtml);
                            if (mIn.find()) embeds.add(mIn.group(1));
                        }
                    } else if (!baseEmb.isEmpty()) {
                        embeds.add(baseEmb);
                    }
                    // Prioritize direct ukrcdn native HLS if available
                    for (String em : embeds) {
                        if (em.contains("ukrcdn")) {
                            String uh = httpGetWithRef(em, "https://3iskk.xyz/").replace("\\/", "/");
                            Matcher mApi = Pattern.compile("https?://[^\"'\\s<>]+/api/videos/[^\"'\\s<>]+/playback[^\"'\\s<>]*").matcher(uh);
                            if (mApi.find()) {
                                String pj = httpGetWithRef(mApi.group(), em);
                                String m3u8 = new JSONObject(pj).optString("url", "");
                                if (!m3u8.isEmpty()) {
                                    Map<String, String> hdrs = new HashMap<>();
                                    hdrs.put("Referer", "https://ukrcdn.club/");
                                    ui.post(() -> {
                                        evalJs("showToast('')");
                                        currentChannel = null;
                                        if (fsTitle != null) fsTitle.setText(title);
                                        enterFullscreen();
                                        startExoUrl(m3u8, WEB_UA, hdrs, "");
                                    });
                                    return;
                                }
                            }
                        }
                    }
                    if (!embeds.isEmpty()) {
                        final String firstEmb = embeds.get(0);
                        final String secondEmb = embeds.size() > 1 ? embeds.get(1) : "";
                        ui.post(() -> {
                            if (player != null) player.pause();
                            pendingVodSource = "3isk";
                            pendingVodTitle = title;
                            pendingSubUrl = "";
                            vodResolving = true;
                            Map<String, String> h = new HashMap<>();
                            h.put("Referer", "https://3iskk.xyz/");
                            vodResolver.loadUrl(firstEmb, h);
                            if (!secondEmb.isEmpty()) {
                                ui.postDelayed(() -> {
                                    if (vodResolving && "3isk".equals(pendingVodSource) && title.equals(pendingVodTitle)) {
                                        Map<String, String> h2 = new HashMap<>();
                                        h2.put("Referer", "https://3iskk.xyz/");
                                        vodResolver.loadUrl(secondEmb, h2);
                                    }
                                }, 9000);
                            }
                        });
                    } else {
                        ui.post(() -> evalJs("showToast('تعذر جلب رابط التشغيل لهذه الحلقة')"));
                    }
                } catch (Exception e) {
                    ui.post(() -> evalJs("showToast('تعذر تشغيل الحلقة — جرّب حلقة أخرى')"));
                }
            });
            return;
        }

        // 2) Direct MP4 extraction for Kids (Arabic-Toons / DimaKids) -> Native ExoPlayer (ZERO WebView, ZERO Ads!)
        if (pageUrl.contains("dimakids.com") || pageUrl.contains("arabic-toons.com")) {
            bg.execute(() -> {
                String reqUrl = pageUrl;
                String h = httpGet(reqUrl);
                Matcher mp = Pattern.compile("https?://[^\\s'\"<>]+\\.mp4[^\\s'\"<>]*", Pattern.CASE_INSENSITIVE).matcher(h);
                if (!mp.find()) {
                    reqUrl = reqUrl.contains("arabic-toons.com/")
                            ? reqUrl.replace("https://arabic-toons.com/", "https://www.dimakids.com/")
                            : reqUrl.replace("https://www.dimakids.com/", "https://arabic-toons.com/");
                    h = httpGet(reqUrl);
                    mp = Pattern.compile("https?://[^\\s'\"<>]+\\.mp4[^\\s'\"<>]*", Pattern.CASE_INSENSITIVE).matcher(h);
                    if (!mp.find()) {
                        ui.post(() -> evalJs("showToast('Stream unavailable — try another episode')"));
                        return;
                    }
                }
                final String mp4 = mp.group().replace("&amp;", "&");
                final String refHost = reqUrl.contains("dimakids.com") ? "https://www.dimakids.com/" : "https://arabic-toons.com/";
                Map<String, String> hdrs = new HashMap<>();
                hdrs.put("Referer", refHost);
                ui.post(() -> {
                    evalJs("showToast('')");
                    currentChannel = null;
                    if (fsTitle != null) fsTitle.setText(title);
                    enterFullscreen();
                    startExoUrl(mp4, WEB_UA, hdrs, "");
                });
            });
            return;
        }

        // 3) Hidden background extractor for Movies (iWaatch / MovizTime / ShoofMax) -> NEVER visible!
        bg.execute(() -> {
            String target = pageUrl;
            String ref = "";
            if (pageUrl.contains("moviztime.")) {
                pendingVodSource = "vidhls";
                ref = pageUrl;
                String h = httpGet(pageUrl);
                Matcher m = Pattern.compile("https?://[^'\"\\s<>]*(?:vidhls\\.com/player/index\\.php|hamml\\.com/hls/yplayer\\.php|imovietime\\.[^/]+/mail/mplayer\\.php)\\?[^'\"\\s<>]+", Pattern.CASE_INSENSITIVE).matcher(h);
                if (m.find()) {
                    target = m.group();
                } else {
                    ui.post(() -> evalJs("showToast('Stream not available for this title')"));
                    return;
                }
            } else if (pageUrl.contains("vidhls.com")) {
                pendingVodSource = "vidhls";
                ref = "https://moviztime.shop/";
            } else if (pageUrl.contains("iwaatch.com")) {
                pendingVodSource = "iwaatch";
                pendingVodForceHe = pageUrl.contains("#he_sub");
                target = pageUrl.replace("#he_sub", "");
                ref = "https://iwaatch.com/ar";
            } else if (pageUrl.contains("shoofmax.com")) {
                pendingVodForceHe = false;
                pendingVodSource = "shoofmax";
                ref = "https://shoofmax.com/";
            }
            final String loadUrl = target;
            final String fRef = ref;
            ui.post(() -> {
                if (player != null) player.pause();
                vodResolving = true;
                if (!fRef.isEmpty()) {
                    Map<String, String> h = new HashMap<>();
                    h.put("Referer", fRef);
                    vodResolver.loadUrl(loadUrl, h);
                } else {
                    vodResolver.loadUrl(loadUrl);
                }
                ui.postDelayed(() -> {
                    if (vodResolving) {
                        closeVodWeb();
                        evalJs("showToast('Stream unavailable — try another title')");
                    }
                }, 15000);
            });
        });
    }

    private void startExoYt(String videoUrl, String audioUrl, String subUrl, boolean isHe) {
        if (player == null) return;
        if (playerView != null) {
            playerView.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FILL);
            playerView.requestLayout();
        }
        DefaultHttpDataSource.Factory dsf = new DefaultHttpDataSource.Factory()
                .setUserAgent(Yt.UA)
                .setAllowCrossProtocolRedirects(true)
                .setConnectTimeoutMs(12000)
                .setReadTimeoutMs(20000);
        boolean isHls = videoUrl != null && (videoUrl.contains(".m3u8") || videoUrl.contains("hls_variant"));
        DefaultMediaSourceFactory msf = new DefaultMediaSourceFactory(
                new androidx.media3.datasource.DefaultDataSource.Factory(this, isHls ? dsf : Yt.rangeFactory(dsf)));
        MediaItem.Builder vb = new MediaItem.Builder().setUri(Uri.parse(videoUrl));
        if (isHls) {
            vb.setMimeType(MimeTypes.APPLICATION_M3U8);
        }
        if (subUrl != null && !subUrl.isEmpty()) {
            MediaItem.SubtitleConfiguration sc = new MediaItem.SubtitleConfiguration.Builder(Uri.parse(subUrl))
                    .setMimeType(MimeTypes.TEXT_VTT)
                    .setLanguage(isHe ? "he" : "ar")
                    .setLabel(isHe ? "עברית" : "العربية")
                    .setSelectionFlags(C.SELECTION_FLAG_DEFAULT | C.SELECTION_FLAG_FORCED)
                    .build();
            vb.setSubtitleConfigurations(Collections.singletonList(sc));
        }
        MediaSource vs = msf.createMediaSource(vb.build());
        if (audioUrl != null && !audioUrl.isEmpty()) {
            MediaSource as = msf.createMediaSource(MediaItem.fromUri(Uri.parse(audioUrl)));
            player.setMediaSource(new MergingMediaSource(vs, as));
        } else {
            player.setMediaSource(vs);
        }
        SubtitleView sv = playerView != null ? playerView.getSubtitleView() : null;
        if (sv != null) {
            sv.setStyle(new CaptionStyleCompat(Color.WHITE, 0xB8000000, Color.TRANSPARENT,
                    CaptionStyleCompat.EDGE_TYPE_OUTLINE, Color.BLACK, Typeface.DEFAULT_BOLD));
            sv.setFractionalTextSize(SubtitleView.DEFAULT_TEXT_SIZE_FRACTION * 1.25f);
            sv.setBottomPaddingFraction(0.08f);
        }
        if (subUrl != null && !subUrl.isEmpty()) subsEnabled = true;
        player.setTrackSelectionParameters(player.getTrackSelectionParameters()
                .buildUpon()
                .setPreferredTextLanguage(isHe ? "he" : "ar")
                .setSelectUndeterminedTextLanguage(true)
                .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, !subsEnabled)
                .build());
        player.prepare();
        player.setPlayWhenReady(true);
    }

    private void pushCatalogJson() {
        try {
            JSONObject rootObj = new JSONObject();
            rootObj.put("code", panel.getCode());
            rootObj.put("expires", panel.getExpires());
            rootObj.put("live", toJsonArray(allLive));
            rootObj.put("movies", toJsonArray(allMovies));
            rootObj.put("series", toJsonArray(allSeries));
            rootObj.put("favs", new JSONArray(favNames));
            rootObj.put("recents", new JSONArray(recentNames));
            rootObj.put("cw", new JSONArray(prefs.getString("cw_list", "[]")));
            rootObj.put("taste", new JSONObject(prefs.getString("taste_json", "{}")));
            evalJs("onCatalog(" + JSONObject.quote(rootObj.toString()) + ")");
        } catch (Exception ignored) {}
    }

    private void recordVodStart(String title, String pageUrl) {
        String poster = "", group = "";
        for (Channel c : allMovies) {
            if (pageUrl.equals(c.pageUrl) || title.equals(c.name)) { poster = c.poster; group = c.group; break; }
        }
        if (poster.isEmpty()) {
            for (Channel c : allSeries) {
                if (pageUrl.equals(c.pageUrl) || title.startsWith(c.name)) { poster = c.poster; group = c.group; break; }
            }
        }
        currentVodUrl = pageUrl;
        currentVodTitle = title;
        currentVodPoster = poster;
        currentVodGroup = group;
        pendingResumeMs = 0;
        try {
            JSONArray cw = new JSONArray(prefs.getString("cw_list", "[]"));
            for (int i = 0; i < cw.length(); i++) {
                JSONObject it = cw.optJSONObject(i);
                if (it != null && pageUrl.equals(it.optString("pageUrl"))) {
                    long p = it.optLong("posMs", 0);
                    long d = it.optLong("durMs", 0);
                    if (p > 10000 && (d <= 0 || p < d * 95 / 100)) pendingResumeMs = p;
                    if (currentVodPoster.isEmpty()) currentVodPoster = it.optString("poster", "");
                    if (currentVodGroup.isEmpty()) currentVodGroup = it.optString("group", "");
                    break;
                }
            }
            if (currentVodGroup != null && !currentVodGroup.isEmpty()) {
                JSONObject taste = new JSONObject(prefs.getString("taste_json", "{}"));
                taste.put(currentVodGroup, taste.optInt(currentVodGroup, 0) + 1);
                prefs.edit().putString("taste_json", taste.toString()).apply();
            }
        } catch (Exception ignored) {}
    }

    private void saveContinueWatching(boolean pushToUi) {
        if (player == null || currentChannel != null || currentVodUrl == null || currentVodUrl.isEmpty()) return;
        long dur = player.getDuration();
        long pos = player.getCurrentPosition();
        if (dur <= 30000 || pos < 5000) return;
        try {
            JSONArray old = new JSONArray(prefs.getString("cw_list", "[]"));
            JSONArray next = new JSONArray();
            boolean finished = pos >= (dur * 95 / 100);
            if (!finished) {
                JSONObject cur = new JSONObject();
                cur.put("title", currentVodTitle);
                cur.put("pageUrl", currentVodUrl);
                cur.put("poster", currentVodPoster);
                cur.put("group", currentVodGroup);
                cur.put("posMs", pos);
                cur.put("durMs", dur);
                cur.put("posTxt", fmtTime(pos));
                cur.put("durTxt", fmtTime(dur));
                cur.put("pct", Math.max(1, Math.min(99, (int) (pos * 100 / dur))));
                next.put(cur);
            }
            for (int i = 0; i < old.length() && next.length() < 15; i++) {
                JSONObject it = old.optJSONObject(i);
                if (it != null && !currentVodUrl.equals(it.optString("pageUrl"))) next.put(it);
            }
            prefs.edit().putString("cw_list", next.toString()).apply();
            if (pushToUi) {
                String tJson = prefs.getString("taste_json", "{}");
                evalJs("onWatchState(" + JSONObject.quote(next.toString()) + "," + JSONObject.quote(tJson) + ")");
            }
        } catch (Exception ignored) {}
    }

    private JSONArray toJsonArray(List<Channel> list) {
        JSONArray arr = new JSONArray();
        for (Channel c : list) {
            try {
                JSONObject o = new JSONObject();
                o.put("num", c.num);
                o.put("id", c.id);
                o.put("name", c.name);
                o.put("group", c.group);
                o.put("kind", c.kind);
                if (c.poster != null) o.put("poster", c.poster);
                if (c.backdrop != null) o.put("backdrop", c.backdrop);
                if (c.pageUrl != null) o.put("pageUrl", c.pageUrl);
                if (c.badge != null) o.put("badge", c.badge);
                arr.put(o);
            } catch (Exception ignored) {}
        }
        return arr;
    }

    private List<Channel> fetchPastebinChannels(int startNum) {
        List<Channel> out = new ArrayList<>();
        String raw = httpGet(PASTEBIN_URL + "?t=" + System.currentTimeMillis());
        if (raw.isEmpty()) return out;
        String curName = "", explicitGrp = "", sectionGrp = "General";
        boolean skipHeaderUrl = false;
        Pattern grpPat = Pattern.compile("group-title=\"([^\"]*)\"");
        int num = startNum, idx = 0;
        for (String line : raw.split("\n")) {
            String s = line.trim();
            if (s.isEmpty() || s.startsWith("#EXTM3U")) continue;
            if (s.startsWith("#EXTINF")) {
                skipHeaderUrl = false;
                Matcher m = grpPat.matcher(s);
                explicitGrp = (m.find() && !m.group(1).trim().isEmpty()) ? cleanGroupName(m.group(1).trim()) : "";
                int comma = s.indexOf(',');
                curName = comma >= 0 ? s.substring(comma + 1).trim() : "Channel";
                if (curName.contains("||") || curName.contains("===") || curName.contains("***") || curName.contains("---")) {
                    String sec = curName.replaceAll("[|=*]+", " ").replaceAll("^-+|-+$", "").replaceAll("\\s+", " ").trim();
                    if (!sec.isEmpty()) sectionGrp = cleanGroupName(sec);
                    skipHeaderUrl = true;
                    curName = "";
                }
            } else if (s.startsWith("http")) {
                if (skipHeaderUrl) {
                    skipHeaderUrl = false;
                    curName = "";
                    explicitGrp = "";
                    continue;
                }
                Channel c = new Channel();
                c.num = num++;
                c.id = "pb_" + (idx++);
                c.name = curName.isEmpty() ? "Channel" : curName;
                c.group = !explicitGrp.isEmpty() ? explicitGrp : sectionGrp;
                c.kind = "live";
                c.directUrl = s;
                c.fromPanel = false;
                out.add(c);
                curName = "";
                explicitGrp = "";
            }
        }
        return out;
    }

    private Channel findById(String id) {
        for (Channel c : allLive) if (c.id.equals(id)) return c;
        for (Channel c : allMovies) if (c.id.equals(id)) return c;
        for (Channel c : allSeries) if (c.id.equals(id)) return c;
        return null;
    }

    private Channel findLastOrFirst() {
        String last = prefs.getString("last_ch", "");
        for (Channel c : allLive) if (last.equals(c.name)) return c;
        return allLive.isEmpty() ? null : allLive.get(0);
    }

    private void playChannel(Channel c) {
        if (c == null) return;
        currentChannel = c;
        retryCount = 0;
        prefs.edit().putString("last_ch", c.name).apply();
        recentNames.remove(c.name);
        recentNames.add(0, c.name);
        while (recentNames.size() > 12) recentNames.remove(recentNames.size() - 1);
        prefs.edit().putString("recents", TextUtils.join("\n", recentNames)).apply();

        String title = c.num + "  •  " + c.name;
        boolean isFav = favNames.contains(c.name);
        if (fsTitle != null) fsTitle.setText(title);
        if (fsFavBtn != null) fsFavBtn.setText(isFav ? "★ Saved" : "☆ Favorite");
        evalJs("onNowPlaying(" + JSONObject.quote(c.id) + "," + JSONObject.quote(title) + ",'Connecting...'," + isFav + ")");

        bg.execute(() -> {
            String streamUrl = c.directUrl;
            if (c.fromPanel) streamUrl = panel.requestTicketUrl(c.id, c.kind);
            final String finalUrl = streamUrl;
            ui.post(() -> {
                if (currentChannel != c) return;
                if (finalUrl == null || finalUrl.isEmpty()) {
                    pushStatus("Stream unavailable");
                    return;
                }
                Map<String, String> hdrs = new HashMap<>();
                hdrs.put("User-Agent", PLAYER_UA);
                hdrs.put("Accept", "*/*");
                hdrs.put("Connection", "keep-alive");
                startExoUrl(finalUrl, PLAYER_UA, hdrs, "");
            });
        });
    }

    private boolean isBlockedAdHost(String host) {
        if (host == null || host.isEmpty()) return false;
        return host.contains("doubleclick") || host.contains("googlesyndication") || host.contains("popads")
                || host.contains("adsterra") || host.contains("exoclick") || host.contains("propellerads")
                || host.contains("histats") || host.contains("mc.yandex") || host.contains("yamaexchange")
                || host.contains("aliexpress") || host.contains("acscdn") || host.contains("dtscout")
                || host.contains("clickadu") || host.contains("adskeeper") || host.contains("monetag")
                || host.contains("trafficjunky") || host.contains("tsyndicate") || host.contains("realsrv");
    }

    private boolean autoArTrackApplied = false;

    private void startExoUrl(String url, String ua, Map<String, String> hdrs, String subUrl) {
        if (player == null) return;
        autoArTrackApplied = false;
        subsEnabled = true;
        DefaultHttpDataSource.Factory dsf = new DefaultHttpDataSource.Factory()
                .setUserAgent(ua)
                .setAllowCrossProtocolRedirects(true)
                .setConnectTimeoutMs(10000)
                .setReadTimeoutMs(25000)
                .setDefaultRequestProperties(hdrs);

        boolean alreadyPanelVtt = subUrl != null && (subUrl.contains("/subtitles/he.vtt")
                || subUrl.contains("/api/v1/expressdizi/sub")
                || subUrl.contains("/api/v1/vidsrc/vtt"));
        if (pendingVodForceHe && subUrl != null && !subUrl.isEmpty() && !alreadyPanelVtt && !subUrl.trim().startsWith("[")) {
            try {
                subUrl = "https://panel.greentv.uk/api/v1/subtitles/he.vtt?src=" + java.net.URLEncoder.encode(subUrl, "UTF-8");
            } catch (Exception ignored) {}
        }
        boolean isHeSub = pendingVodForceHe || (subUrl != null && (subUrl.contains("/subtitles/he.vtt") || subUrl.contains("lang=he")));
        boolean looksHls = url.contains(".m3u8") || url.contains("master.txt") || url.contains("/api/v1/edge/play/");
        boolean isHlsLive = (subUrl == null || subUrl.isEmpty()) && looksHls;
        MediaItem.Builder mb = new MediaItem.Builder().setUri(Uri.parse(url));
        if (looksHls) mb.setMimeType(MimeTypes.APPLICATION_M3U8);
        if (subUrl != null && !subUrl.isEmpty()) {
            String trimmedSub = subUrl.trim();
            if (trimmedSub.startsWith("[")) {
                try {
                    JSONArray arr = new JSONArray(trimmedSub);
                    List<MediaItem.SubtitleConfiguration> subList = new ArrayList<>();
                    for (int i = 0; i < arr.length(); i++) {
                        JSONObject so = arr.optJSONObject(i);
                        if (so == null) continue;
                        String su = so.optString("url", "").trim();
                        if (su.isEmpty()) continue;
                        String sl = so.optString("lang", "ar").trim();
                        String slbl = so.optString("label", friendlyLang(sl, "")).trim();
                        String mime = su.toLowerCase().contains(".srt") ? MimeTypes.APPLICATION_SUBRIP : MimeTypes.TEXT_VTT;
                        int flags = (i == 0
                                || (isHeSub && ("he".equalsIgnoreCase(sl) || "iw".equalsIgnoreCase(sl)))
                                || (!isHeSub && ("ar".equalsIgnoreCase(sl) || "ara".equalsIgnoreCase(sl))))
                                ? C.SELECTION_FLAG_DEFAULT : 0;
                        subList.add(new MediaItem.SubtitleConfiguration.Builder(Uri.parse(su))
                                .setMimeType(mime)
                                .setLanguage(sl)
                                .setLabel(slbl)
                                .setSelectionFlags(flags)
                                .build());
                    }
                    if (!subList.isEmpty()) mb.setSubtitleConfigurations(subList);
                } catch (Exception ignored) {}
            } else {
                android.util.Log.i("TVONAIR_SUB", "attaching subtitle=" + subUrl);
                String mime = (!isHeSub && !alreadyPanelVtt && subUrl.toLowerCase().contains(".srt")) ? MimeTypes.APPLICATION_SUBRIP : MimeTypes.TEXT_VTT;
                MediaItem.SubtitleConfiguration sc = new MediaItem.SubtitleConfiguration.Builder(Uri.parse(subUrl))
                        .setMimeType(mime)
                        .setLanguage(isHeSub ? "he" : "ar")
                        .setLabel(isHeSub ? "עברית" : "العربية")
                        .setSelectionFlags(C.SELECTION_FLAG_DEFAULT | C.SELECTION_FLAG_FORCED)
                        .build();
                mb.setSubtitleConfigurations(Collections.singletonList(sc));
            }
        }
        MediaItem item = mb.build();
        if (isHlsLive) {
            player.setMediaSource(new HlsMediaSource.Factory(dsf)
                    .setAllowChunklessPreparation(false)
                    .setLoadErrorHandlingPolicy(new DefaultLoadErrorHandlingPolicy(8))
                    .createMediaSource(item));
        } else {
            player.setMediaSource(new DefaultMediaSourceFactory(dsf)
                    .setLoadErrorHandlingPolicy(new DefaultLoadErrorHandlingPolicy(8))
                    .createMediaSource(item));
        }
        SubtitleView sv = playerView != null ? playerView.getSubtitleView() : null;
        if (sv != null) {
            sv.setStyle(new CaptionStyleCompat(Color.WHITE, 0xB8000000, Color.TRANSPARENT,
                    CaptionStyleCompat.EDGE_TYPE_OUTLINE, Color.BLACK, Typeface.DEFAULT_BOLD));
            sv.setFractionalTextSize(SubtitleView.DEFAULT_TEXT_SIZE_FRACTION * 1.25f);
            sv.setBottomPaddingFraction(0.08f);
        }
        player.setTrackSelectionParameters(player.getTrackSelectionParameters()
                .buildUpon()
                .clearOverridesOfType(C.TRACK_TYPE_AUDIO)
                .clearOverridesOfType(C.TRACK_TYPE_TEXT)
                .setPreferredAudioLanguage(isHeSub ? "he" : "ar")
                .setPreferredTextLanguage(isHeSub ? "he" : "ar")
                .setSelectUndeterminedTextLanguage(true)
                .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, !subsEnabled)
                .build());
        player.prepare();
        player.setPlayWhenReady(true);
    }

    private int autoNextSec = 0;
    private String autoNextSavedTitle = null;
    private final Runnable autoNextTick = new Runnable() {
        @Override public void run() {
            if (currentChannel != null || autoNextSec <= 0) {
                cancelAutoNextCountdown();
                return;
            }
            if (fsTitle != null) {
                fsTitle.setText("⏭ الحلقة التالية خلال " + autoNextSec + " ثانية · اضغط أي زر لإلغاء");
            }
            if (isFullscreen && fsHud != null) {
                fsHud.setVisibility(View.VISIBLE);
                ui.removeCallbacks(hideHudTask);
            }
            autoNextSec--;
            if (autoNextSec <= 0) {
                cancelAutoNextCountdown();
                zapChannel(1);
            } else {
                ui.postDelayed(this, 1000);
            }
        }
    };

    private void startAutoNextCountdown() {
        cancelAutoNextCountdown();
        if (currentChannel != null) return;
        autoNextSavedTitle = (fsTitle != null && fsTitle.getText() != null) ? fsTitle.getText().toString() : null;
        autoNextSec = 20;
        ui.post(autoNextTick);
    }

    private void cancelAutoNextCountdown() {
        ui.removeCallbacks(autoNextTick);
        if (autoNextSec > 0 && fsTitle != null && autoNextSavedTitle != null) {
            fsTitle.setText(autoNextSavedTitle);
        }
        autoNextSec = 0;
        autoNextSavedTitle = null;
    }

    private void zapChannel(int delta) {
        cancelAutoNextCountdown();
        if (currentChannel == null) {
            if (!currentEpisodes.isEmpty() && currentEpisodeIdx >= 0) {
                int nextEp = currentEpisodeIdx + delta;
                if (nextEp >= 0 && nextEp < currentEpisodes.size()) {
                    String[] ep = currentEpisodes.get(nextEp);
                    resolveAndPlayVod(ep[0], ep[1]);
                    showFsHudBrief();
                } else {
                    evalJs("showToast(" + JSONObject.quote(delta > 0 ? "هذه آخر حلقة متوفرة" : "هذه أول حلقة") + ")");
                }
            } else {
                evalJs("window._onNativeNextPrev && window._onNativeNextPrev(" + delta + ")");
            }
            return;
        }
        if (allLive.isEmpty()) return;
        int idx = 0;
        for (int i = 0; i < allLive.size(); i++) {
            if (currentChannel != null && allLive.get(i).id.equals(currentChannel.id)) {
                idx = i;
                break;
            }
        }
        int next = (idx + delta + allLive.size()) % allLive.size();
        playChannel(allLive.get(next));
        showFsHudBrief();
    }

    private void toggleFavoriteByName(String name) {
        if (name == null || name.isEmpty()) return;
        if (favNames.contains(name)) favNames.remove(name);
        else favNames.add(name);
        prefs.edit().putStringSet("favs", new HashSet<>(favNames)).apply();
        if (fsFavBtn != null && currentChannel != null) {
            fsFavBtn.setText(favNames.contains(currentChannel.name) ? "★ Saved" : "☆ Favorite");
        }
        evalJs("onFavs(" + JSONObject.quote(new JSONArray(favNames).toString()) + ")");
    }

    private String aspectLabel() {
        switch (aspectIdx % 4) {
            case 1: return "Fill";
            case 2: return "Zoom";
            case 3: return "Full Width";
            default: return "Fit";
        }
    }

    private String friendlyLang(String code, String label) {
        if (label != null && !label.trim().isEmpty() && !label.trim().equalsIgnoreCase(code)) {
            return label.trim();
        }
        String c = (code == null ? "" : code.trim().toLowerCase());
        if (c.startsWith("ar")) return "العربية";
        if (c.startsWith("en")) return "English";
        if (c.startsWith("he") || c.startsWith("iw")) return "עברית";
        if (c.startsWith("fr")) return "Français";
        if (c.startsWith("es") || c.startsWith("sp")) return "Español";
        if (c.startsWith("tr") || c.startsWith("tu")) return "Türkçe";
        if (c.startsWith("de") || c.startsWith("ge")) return "Deutsch";
        if (c.startsWith("it")) return "Italiano";
        if (c.startsWith("pt") || c.startsWith("po")) return "Português";
        if (c.startsWith("hi")) return "हिन्दी";
        if (c.startsWith("ja") || c.startsWith("jp")) return "日本語";
        if (c.startsWith("ko")) return "한국어";
        if (c.startsWith("ru")) return "Русский";
        if (c.startsWith("zh") || c.startsWith("ch")) return "中文";
        if (c.isEmpty() || "und".equals(c)) return "الافتراضي (Original)";
        return c.toUpperCase();
    }

    private void showAudioSubDialog() {
        if (player == null) return;
        final Dialog dlg = new Dialog(this, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        FrameLayout backdrop = new FrameLayout(this);
        backdrop.setBackgroundColor(0xD8080A0F);
        backdrop.setPadding(dp(24), dp(24), dp(24), dp(24));

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(box(0xFF14161F, 0x44FFFFFF, 16));
        card.setPadding(dp(22), dp(18), dp(22), dp(18));
        FrameLayout.LayoutParams cardLp = new FrameLayout.LayoutParams(
                dp(620), ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        card.setLayoutParams(cardLp);

        // Header
        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView titleTv = new TextView(this);
        titleTv.setText("Audio & Subtitles");
        titleTv.setTextColor(Color.WHITE);
        titleTv.setTextSize(17);
        titleTv.setTypeface(Typeface.DEFAULT_BOLD);
        LinearLayout.LayoutParams tLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        titleTv.setLayoutParams(tLp);
        Button closeBtn = new Button(this);
        closeBtn.setText("✕ إغلاق");
        closeBtn.setAllCaps(false);
        closeBtn.setTextColor(Color.WHITE);
        closeBtn.setTextSize(13);
        closeBtn.setBackground(box(0xFF2A2E3D, 0x44FFFFFF, 10));
        closeBtn.setPadding(dp(14), dp(6), dp(14), dp(6));
        closeBtn.setOnClickListener(v -> dlg.dismiss());
        head.addView(titleTv);
        head.addView(closeBtn);
        card.addView(head);

        // 2-Column Netflix Layout (Audio | Subtitles)
        LinearLayout cols = new LinearLayout(this);
        cols.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams colsLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(300));
        colsLp.topMargin = dp(14);
        cols.setLayoutParams(colsLp);

        LinearLayout audioCol = new LinearLayout(this);
        audioCol.setOrientation(LinearLayout.VERTICAL);
        TextView audioHdr = new TextView(this);
        audioHdr.setText("🔊  الصوت (Audio)");
        audioHdr.setTextColor(0xFF34D399);
        audioHdr.setTextSize(14);
        audioHdr.setTypeface(Typeface.DEFAULT_BOLD);
        audioHdr.setPadding(dp(4), 0, dp(4), dp(8));
        audioCol.addView(audioHdr);

        ScrollView audioScroll = new ScrollView(this);
        LinearLayout audioList = new LinearLayout(this);
        audioList.setOrientation(LinearLayout.VERTICAL);
        audioScroll.addView(audioList);
        audioCol.addView(audioScroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        LinearLayout subCol = new LinearLayout(this);
        subCol.setOrientation(LinearLayout.VERTICAL);
        TextView subHdr = new TextView(this);
        subHdr.setText("💬  الترجمة (Subtitles)");
        subHdr.setTextColor(0xFFFBBF24);
        subHdr.setTextSize(14);
        subHdr.setTypeface(Typeface.DEFAULT_BOLD);
        subHdr.setPadding(dp(4), 0, dp(4), dp(8));
        subCol.addView(subHdr);

        ScrollView subScroll = new ScrollView(this);
        LinearLayout subList = new LinearLayout(this);
        subList.setOrientation(LinearLayout.VERTICAL);
        subScroll.addView(subList);
        subCol.addView(subScroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        View divider = new View(this);
        divider.setBackgroundColor(0x22FFFFFF);
        LinearLayout.LayoutParams divLp = new LinearLayout.LayoutParams(dp(1), ViewGroup.LayoutParams.MATCH_PARENT);
        divLp.leftMargin = dp(12);
        divLp.rightMargin = dp(12);

        cols.addView(audioCol, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
        cols.addView(divider, divLp);
        cols.addView(subCol, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
        card.addView(cols);
        backdrop.addView(card);
        dlg.setContentView(backdrop);

        final Runnable[] refreshRef = new Runnable[1];
        refreshRef[0] = () -> {
            if (player == null) return;
            audioList.removeAllViews();
            subList.removeAllViews();
            Tracks tracks = player.getCurrentTracks();
            boolean textDisabled = player.getTrackSelectionParameters().disabledTrackTypes.contains(C.TRACK_TYPE_TEXT);

            // Populate Audio Tracks (Arabic first, then English, then others)
            java.util.List<Object[]> audioEntries = new java.util.ArrayList<>();
            for (Tracks.Group g : tracks.getGroups()) {
                if (g.getType() != C.TRACK_TYPE_AUDIO) continue;
                for (int i = 0; i < g.length; i++) {
                    if (!g.isTrackSupported(i)) continue;
                    Format f = g.getTrackFormat(i);
                    String lg = f.language == null ? "" : f.language.trim().toLowerCase();
                    String lb = f.label == null ? "" : f.label.trim().toLowerCase();
                    int prio = (lg.startsWith("ar") || lb.contains("arab") || lb.contains("عرب")) ? 0
                            : (lg.startsWith("en") || lb.contains("engl")) ? 1 : 2;
                    audioEntries.add(new Object[]{prio, g, i, f});
                }
            }
            java.util.Collections.sort(audioEntries, (a, b) -> Integer.compare((int) a[0], (int) b[0]));
            int audioCount = 0;
            for (Object[] row : audioEntries) {
                final Tracks.Group fg = (Tracks.Group) row[1];
                final int fi = (int) row[2];
                Format f = (Format) row[3];
                boolean sel = fg.isTrackSelected(fi);
                String langName = friendlyLang(f.language, f.label);
                String ch = f.channelCount >= 6 ? " · 5.1" : (f.channelCount == 2 ? " · Stereo" : "");
                Button btn = makeTrackRow((sel ? "✓  " : "     ") + langName + ch, sel, v -> {
                    player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon()
                            .setOverrideForType(new TrackSelectionOverride(fg.getMediaTrackGroup(), fi))
                            .setTrackTypeDisabled(C.TRACK_TYPE_AUDIO, false)
                            .build());
                    Toast.makeText(this, "الصوت: " + langName, Toast.LENGTH_SHORT).show();
                    ui.postDelayed(refreshRef[0], 180);
                });
                audioList.addView(btn);
                audioCount++;
            }
            if (audioCount == 0) {
                TextView emptyA = new TextView(this);
                emptyA.setText("الصوت الافتراضي فقط");
                emptyA.setTextColor(0xFF9CA3AF);
                emptyA.setTextSize(13);
                emptyA.setPadding(dp(8), dp(8), dp(8), dp(8));
                audioList.addView(emptyA);
            }

            // Populate Subtitle Tracks: Arabic 1st, English 2nd, Hebrew 3rd, others below, Off at top
            boolean offSel = textDisabled || !subsEnabled;
            subList.addView(makeTrackRow((offSel ? "✓  " : "     ") + "إيقاف (Off)", offSel, v -> {
                subsEnabled = false;
                player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon()
                        .clearOverridesOfType(C.TRACK_TYPE_TEXT)
                        .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true)
                        .build());
                Toast.makeText(this, "الترجمة: إيقاف", Toast.LENGTH_SHORT).show();
                ui.postDelayed(refreshRef[0], 150);
            }));

            java.util.List<Object[]> subEntries = new java.util.ArrayList<>();
            for (Tracks.Group g : tracks.getGroups()) {
                if (g.getType() != C.TRACK_TYPE_TEXT) continue;
                for (int i = 0; i < g.length; i++) {
                    if (!g.isTrackSupported(i)) continue;
                    Format f = g.getTrackFormat(i);
                    String lg = f.language == null ? "" : f.language.trim().toLowerCase();
                    String lb = f.label == null ? "" : f.label.trim().toLowerCase();
                    boolean forced = lb.contains("forced") || (f.selectionFlags & C.SELECTION_FLAG_FORCED) != 0;
                    boolean isAr = lg.startsWith("ar") || lb.contains("arab") || lb.contains("عرب");
                    boolean isEn = lg.startsWith("en") || lb.contains("engl");
                    boolean isHe = lg.startsWith("he") || lg.startsWith("iw") || lb.contains("hebr") || lb.contains("עבר");
                    int prio = pendingVodForceHe
                            ? (isHe ? 0 : isEn ? 1 : isAr ? 2 : (forced ? 4 : 3))
                            : (isAr ? 0 : isEn ? 1 : isHe ? 2 : (forced ? 4 : 3));
                    subEntries.add(new Object[]{prio, forced ? 1 : 0, g, i, f});
                }
            }
            java.util.Collections.sort(subEntries, (a, b) -> {
                int c = Integer.compare((int) a[0], (int) b[0]);
                return c != 0 ? c : Integer.compare((int) a[1], (int) b[1]);
            });
            int subCount = 0;
            for (Object[] row : subEntries) {
                final Tracks.Group fg = (Tracks.Group) row[2];
                final int fi = (int) row[3];
                Format f = (Format) row[4];
                boolean sel = !offSel && fg.isTrackSelected(fi);
                String langName = friendlyLang(f.language, f.label);
                Button btn = makeTrackRow((sel ? "✓  " : "     ") + langName, sel, v -> {
                    subsEnabled = true;
                    player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon()
                            .setOverrideForType(new TrackSelectionOverride(fg.getMediaTrackGroup(), fi))
                            .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, false)
                            .build());
                    Toast.makeText(this, "الترجمة: " + langName, Toast.LENGTH_SHORT).show();
                    ui.postDelayed(refreshRef[0], 180);
                });
                subList.addView(btn);
                subCount++;
            }
            if (subCount == 0) {
                TextView emptyS = new TextView(this);
                emptyS.setText("لا توجد ترجمة مدمجة لهذا البث");
                emptyS.setTextColor(0xFF9CA3AF);
                emptyS.setTextSize(12);
                emptyS.setPadding(dp(8), dp(8), dp(8), dp(8));
                subList.addView(emptyS);
            }
        };

        refreshRef[0].run();
        dlg.show();
    }

    private Button makeTrackRow(String text, boolean selected, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        b.setTextColor(selected ? 0xFF10B981 : Color.WHITE);
        b.setTextSize(14);
        b.setTypeface(selected ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        b.setBackground(box(selected ? 0xFF122922 : 0xFF1C1F2B, selected ? 0xAA10B981 : 0x22FFFFFF, 10));
        b.setPadding(dp(12), dp(9), dp(12), dp(9));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(6);
        b.setLayoutParams(lp);
        b.setFocusable(true);
        b.setOnFocusChangeListener((v, hasFocus) -> {
            if (hasFocus) {
                b.setBackground(box(0xFF065F46, 0xFF34D399, 10));
            } else {
                b.setBackground(box(selected ? 0xFF122922 : 0xFF1C1F2B, selected ? 0xAA10B981 : 0x22FFFFFF, 10));
            }
        });
        b.setOnClickListener(click);
        return b;
    }

    private void cycleAspect() {
        aspectIdx = (aspectIdx + 1) % 4;
        prefs.edit().putInt("aspect_idx", aspectIdx).apply();
        applyAspectMode();
        String lbl = aspectLabel();
        if (fsAspectBtn != null) fsAspectBtn.setText("Aspect: " + lbl);
        evalJs("onAspect(" + JSONObject.quote(lbl) + ")");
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

    private void positionPreview(int xCss, int yCss, int wCss, int hCss) {
        lastPx = xCss; lastPy = yCss; lastPw = wCss; lastPh = hCss;
        if (isFullscreen) return;
        if (wCss <= 0 || hCss <= 0) {
            videoLayer.setVisibility(View.GONE);
            if (player != null) player.pause();
            return;
        }
        float d = getResources().getDisplayMetrics().density;
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                Math.round(wCss * d), Math.round(hCss * d));
        lp.leftMargin = Math.round(xCss * d);
        lp.topMargin = Math.round(yCss * d);
        videoLayer.setLayoutParams(lp);
        videoLayer.setVisibility(View.VISIBLE);
        if (currentChannel == null && !allLive.isEmpty()) {
            playChannel(findLastOrFirst());
        } else if (player != null && currentChannel != null) {
            player.play();
        }
    }

    private void enterFullscreen() {
        if (isFullscreen) return;
        isFullscreen = true;
        webView.setVisibility(View.GONE);
        videoLayer.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        videoLayer.setVisibility(View.VISIBLE);
        if (playerView != null && currentChannel == null) {
            playerView.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FILL);
            playerView.requestLayout();
        } else {
            applyAspectMode();
        }
        showFsHudBrief();
    }

    private void exitFullscreen() {
        if (!isFullscreen) return;
        saveContinueWatching(true);
        isFullscreen = false;
        fsHud.setVisibility(View.GONE);
        webView.setVisibility(View.VISIBLE);
        if (currentChannel == null && player != null) {
            player.pause();
            videoLayer.setVisibility(View.GONE);
            evalJs("if(window.tvFocusCurEp) tvFocusCurEp();");
        } else {
            positionPreview(lastPx, lastPy, lastPw, lastPh);
            evalJs("if(window.tvFocusCurLive) tvFocusCurLive();");
        }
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
        updateFsHudFocus();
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
        if (event.getAction() == KeyEvent.ACTION_DOWN && autoNextSec > 0) {
            cancelAutoNextCountdown();
        }
        if (event.getAction() == KeyEvent.ACTION_DOWN && event.getKeyCode() == KeyEvent.KEYCODE_BACK
                && vodWebLayer != null && vodWebLayer.getVisibility() == View.VISIBLE) {
            closeVodWeb();
            return true;
        }
        if (isFullscreen) {
            int code = event.getKeyCode();
            boolean isOk = (code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER
                    || code == KeyEvent.KEYCODE_NUMPAD_ENTER || code == KeyEvent.KEYCODE_BUTTON_A);
            boolean isHudOpen = (fsHud != null && fsHud.getVisibility() == View.VISIBLE);
            if (event.getAction() == KeyEvent.ACTION_DOWN) {
                if (code == KeyEvent.KEYCODE_BACK) {
                    exitFullscreen();
                    return true;
                }
                if (code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_CHANNEL_UP) {
                    zapChannel(-1);
                    return true;
                }
                if (code == KeyEvent.KEYCODE_DPAD_DOWN || code == KeyEvent.KEYCODE_CHANNEL_DOWN) {
                    zapChannel(1);
                    return true;
                }
                if (code == KeyEvent.KEYCODE_MEDIA_REWIND) {
                    seekBy(-15000);
                    return true;
                }
                if (code == KeyEvent.KEYCODE_MEDIA_FAST_FORWARD) {
                    seekBy(15000);
                    return true;
                }
                if (isHudOpen) {
                    if (code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT) {
                        boolean rtl = fsHud.getLayoutDirection() == View.LAYOUT_DIRECTION_RTL;
                        int step = (code == KeyEvent.KEYCODE_DPAD_RIGHT) ? (rtl ? -1 : 1) : (rtl ? 1 : -1);
                        if (!fsHudBtns.isEmpty()) {
                            fsHudIdx = (fsHudIdx + step + fsHudBtns.size()) % fsHudBtns.size();
                        }
                        showFsHudBrief();
                        return true;
                    }
                    if (isOk) {
                        if (!fsHudBtns.isEmpty() && fsHudIdx >= 0 && fsHudIdx < fsHudBtns.size()) {
                            fsHudBtns.get(fsHudIdx).performClick();
                        }
                        return true;
                    }
                } else {
                    if (isOk) {
                        showFsHudBrief();
                        return true;
                    }
                    if (code == KeyEvent.KEYCODE_DPAD_LEFT) {
                        seekBy(-15000);
                        return true;
                    }
                    if (code == KeyEvent.KEYCODE_DPAD_RIGHT) {
                        seekBy(15000);
                        return true;
                    }
                }
            } else if (event.getAction() == KeyEvent.ACTION_UP) {
                if (code == KeyEvent.KEYCODE_BACK || isOk
                        || code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN
                        || code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT
                        || code == KeyEvent.KEYCODE_CHANNEL_UP || code == KeyEvent.KEYCODE_CHANNEL_DOWN
                        || code == KeyEvent.KEYCODE_MEDIA_REWIND || code == KeyEvent.KEYCODE_MEDIA_FAST_FORWARD) {
                    return true;
                }
            }
        }
        if (!isFullscreen) {
            int code = event.getKeyCode();
            String dir = null;
            if (code == KeyEvent.KEYCODE_DPAD_UP) dir = "up";
            else if (code == KeyEvent.KEYCODE_DPAD_DOWN) dir = "down";
            else if (code == KeyEvent.KEYCODE_DPAD_LEFT) dir = "left";
            else if (code == KeyEvent.KEYCODE_DPAD_RIGHT) dir = "right";
            else if (code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER || code == KeyEvent.KEYCODE_NUMPAD_ENTER || code == KeyEvent.KEYCODE_BUTTON_A) dir = "ok";
            else if (code == KeyEvent.KEYCODE_BACK) dir = "back";
            if (dir != null) {
                if (event.getAction() == KeyEvent.ACTION_DOWN) {
                    evalJs("if(window.tvNav)tvNav('" + dir + "')");
                }
                return true;
            }
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    protected void onPause() {
        saveContinueWatching(false);
        if (player != null) player.pause();
        if (vodResolver != null) vodResolver.onPause();
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (SecurityGuard.enforceOrKill(this)) return;
        if (vodResolver != null) vodResolver.onResume();
        if (panel != null && panel.isActivated() && System.currentTimeMillis() - lastLiveRefreshMs > 15_000L) {
            refreshLiveOnly();
        }
    }

    @Override
    protected void onDestroy() {
        ui.removeCallbacks(secWatchdog);
        ui.removeCallbacks(hbTask);
        ui.removeCallbacks(seekTick);
        ui.removeCallbacks(hideHudTask);
        if (player != null) {
            player.release();
            player = null;
        }
        bg.shutdownNow();
        super.onDestroy();
    }

    private final class Bridge {
        @JavascriptInterface public void activate(String code) {
            bg.execute(() -> {
                String err = panel.activate(code);
                ui.post(() -> {
                    if (err == null) {
                        evalJs("onActivateResult(true,'')");
                        loadAllContent(false);
                    } else {
                        evalJs("onActivateResult(false," + JSONObject.quote(err) + ")");
                    }
                });
            });
        }

        @JavascriptInterface public void playItem(String id, boolean goFs) {
            ui.post(() -> {
                Channel c = findById(id);
                if (c != null) {
                    playChannel(c);
                    if (goFs) enterFullscreen();
                }
            });
        }

        @JavascriptInterface public void playVod(String title, String pageUrl) {
            resolveAndPlayVod(title, pageUrl);
        }

        @JavascriptInterface public void openSeries(String title, String pageUrl) {
            loadEpisodesForSeries(title, pageUrl);
        }

        @JavascriptInterface public void setPreviewRect(int x, int y, int w, int h) {
            ui.post(() -> positionPreview(x, y, w, h));
        }

        @JavascriptInterface public void enterFullscreen() {
            ui.post(MainActivity.this::enterFullscreen);
        }

        @JavascriptInterface public void toggleFav(String name) {
            ui.post(() -> toggleFavoriteByName(name));
        }

        @JavascriptInterface public void cycleAspect() {
            ui.post(MainActivity.this::cycleAspect);
        }

        @JavascriptInterface public void refreshCatalog() {
            ui.post(() -> {
                Toast.makeText(MainActivity.this, "Refreshing catalog...", Toast.LENGTH_SHORT).show();
                loadAllContent(true);
            });
        }

        @JavascriptInterface public void checkUpdate() {
            ui.post(() -> {
                Updater.check(MainActivity.this, VERSION_URL);
                Toast.makeText(MainActivity.this, "Checking for updates...", Toast.LENGTH_SHORT).show();
            });
        }

        @JavascriptInterface public void logout() {
            ui.post(() -> {
                if (player != null) player.stop();
                panel.clearActivation();
                currentChannel = null;
                allLive.clear();
                allMovies.clear();
                allSeries.clear();
                videoLayer.setVisibility(View.GONE);
                pushInitState();
            });
        }
    }
}
