package com.mtk.tvgreen;

import android.app.Activity;
import android.app.AlertDialog;
import android.widget.EditText;
import androidx.media3.common.Tracks;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.exoplayer.trackselection.DefaultTrackSelector;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.net.Uri;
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
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.TextView;
import android.widget.Toast;

import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.datasource.DefaultDataSource;
import androidx.media3.datasource.DefaultHttpDataSource;
import androidx.media3.datasource.HttpDataSource;
import androidx.media3.exoplayer.DefaultLoadControl;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.audio.AudioRendererEventListener;
import androidx.media3.exoplayer.audio.AudioSink;
import androidx.media3.exoplayer.mediacodec.MediaCodecSelector;
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory;
import androidx.media3.ui.AspectRatioFrameLayout;
import androidx.media3.ui.PlayerView;

import org.videolan.libvlc.LibVLC;
import org.videolan.libvlc.Media;
import org.videolan.libvlc.MediaPlayer;
import org.videolan.libvlc.util.VLCVideoLayout;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.SecureRandom;
import java.security.cert.X509Certificate;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;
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
    static final String VERSION_URL = "https://abormze.github.io/MTK-MEDIA/tvgreen/version.json";
    static final String UA = "Mozilla/5.0 (Linux; Android 12; TV) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36";
    static final int ACC = 0xFF10B981, BG = 0xFF05110C, FAVC = 0xFF34D399;
    static final String FAV = "★ المفضلة";
    static final long REFRESH_MS = 5 * 60000L;

    static final class Ch { String name, url, group, ua, ref, catchup, catchupSrc, opaqueId, kind; int num, catchupDays; boolean locked; }

    private final Handler ui = new Handler(Looper.getMainLooper());
    private SharedPreferences sp;
    private ExoPlayer player;
    private DefaultTrackSelector trackSelector;
    private MtkPanelClient panelClient;
    private TextView fpOverlay, renewalTv;
    private int lastFpId = -1;
    private boolean sportsLowLatency = false;
    private long playStartMs = 0L;
    private final List<Ch> recentChs = new ArrayList<>();
    private final List<Ch> panelChs = new ArrayList<>();
    private final Runnable hideFp = () -> { if (fpOverlay != null) fpOverlay.setVisibility(View.GONE); };
    private final Runnable heartbeatTick = new Runnable() {
        @Override public void run() {
            if (panelClient != null && panelClient.isProxyDetected()) {
                enforceAntiSniff();
                ui.postDelayed(this, 10000);
                return;
            }
            if (panelClient != null && panelClient.isActivated()) {
                final String op = (cur != null && cur.opaqueId != null) ? cur.opaqueId : "";
                new Thread(() -> {
                    MtkPanelClient.FingerprintMsg fp = panelClient.sendHeartbeat(op);
                    if (fp != null && fp.id != lastFpId) {
                        lastFpId = fp.id;
                        runOnUiThread(() -> showFingerprint(fp));
                    }
                }).start();
            }
            ui.postDelayed(this, 20000);
        }
    };
    private PlayerView pv;
    private VLCVideoLayout vlcView;
    private LinearLayout audioCard;
    private ImageView audioImg;
    private TextView audioTitle, audioSub;
    private boolean audioMode, vodLoadCtrl;
    private String audioKey;
    private int audioGen;
    private final Runnable audioSaveTick = new Runnable() {
        @Override public void run() {
            if (!audioMode || player == null) return;
            saveAudioPos();
            ui.postDelayed(this, 5000);
        }
    };
    private LibVLC libVlc;
    private MediaPlayer vlcPlayer;
    private boolean useVlc;
    private final Set<String> vlcChs = new HashSet<>();
    private LinearLayout guide, tsBar;
    private TextView tsTitle, tsBadge;
    private final List<TextView> tsBtns = new ArrayList<>();
    private int tsSel = 1;
    private boolean inCatchup;
    private long catchupOffsetMin;
    private final Runnable hideTs = () -> { if (tsBar != null) tsBar.setVisibility(View.GONE); };
    private ListView cList;
    private TextView clock, nowTv, osd, status, numView;
    private final List<Ch> all = new ArrayList<>();
    private final List<Object> rows = new ArrayList<>();
    private Set<String> favs = new HashSet<>();
    private String raw;
    private Ch cur;
    private int retries, mimeTry, resize = 1;
    private boolean started, rendered;
    private long backAt, updCheckAt;
    private final StringBuilder num = new StringBuilder();
    private Ad cAd;
    private int sel = -1;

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
        for (Ch c : all) if (c.num == n) { play(c); return; }
        toast("ما في قناة رقم " + n);
    };
    private final Runnable zapGo = () -> { if (cur != null) start(cur); };
    private final Runnable retry = () -> { if (cur != null) start(cur); };
    private final Runnable stallWatch = () -> {
        if (cur == null) return;
        retries++;
        showStatus("عم نعيد الاتصال… (بطء تحميل)");
        if (useVlc) {
            startVlc(cur);
        } else {
            resetPlayer();
            start(cur);
        }
    };
    private final Runnable blackWatch = () -> {
        if (cur == null || player == null || rendered) return;
        if (player.getPlaybackState() == Player.STATE_READY && player.getCurrentTracks().containsType(C.TRACK_TYPE_VIDEO)) {
            retries++;
            resetPlayer();
            start(cur);
        }
    };

    private static void trustAllSSL() {
        try {
            TrustManager[] tm = new TrustManager[]{new X509TrustManager() {
                @Override public void checkClientTrusted(X509Certificate[] c, String a) {}
                @Override public void checkServerTrusted(X509Certificate[] c, String a) {}
                @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            }};
            SSLContext sc = SSLContext.getInstance("TLS");
            sc.init(null, tm, new SecureRandom());
            HttpsURLConnection.setDefaultSSLSocketFactory(sc.getSocketFactory());
            HttpsURLConnection.setDefaultHostnameVerifier((h, s) -> true);
        } catch (Exception ignored) {}
    }

    private static String errTag(PlaybackException e) {
        Throwable c = e.getCause();
        while (c != null) {
            if (c instanceof HttpDataSource.InvalidResponseCodeException) {
                return "HTTP " + ((HttpDataSource.InvalidResponseCodeException) c).responseCode;
            }
            c = c.getCause();
        }
        return e.getErrorCodeName().replace("ERROR_CODE_", "").toLowerCase(Locale.US);
    }

    private void initPlayer() {
        initPlayer(false);
    }

    private void initPlayer(boolean vodBuffer) {
        vodLoadCtrl = vodBuffer;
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
                out.add(new Mp2AudioRenderer(eventHandler, eventListener, audioSink));
                super.buildAudioRenderers(
                        context,
                        extensionRendererMode,
                        mediaCodecSelector,
                        enableDecoderFallback,
                        audioSink,
                        eventHandler,
                        eventListener,
                        out);
            }
        }
                .setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON)
                .setEnableDecoderFallback(true);
        trackSelector = new DefaultTrackSelector(this);
        DefaultLoadControl lc = vodBuffer
                ? new DefaultLoadControl.Builder()
                        .setBufferDurationsMs(15000, 45000, 2500, 5000)
                        .setBackBuffer(30000, false)
                        .setTargetBufferBytes(24 * 1024 * 1024)
                        .setPrioritizeTimeOverSizeThresholds(false)
                        .build()
                : (sportsLowLatency
                        ? new DefaultLoadControl.Builder()
                                .setBufferDurationsMs(2000, 6000, 600, 1200)
                                .setBackBuffer(0, false)
                                .setTargetBufferBytes(16 * 1024 * 1024)
                                .setPrioritizeTimeOverSizeThresholds(false)
                                .build()
                        : new DefaultLoadControl.Builder()
                                .setBufferDurationsMs(8000, 22000, 1500, 3000)
                                .setBackBuffer(0, false)
                                .setTargetBufferBytes(24 * 1024 * 1024)
                                .setPrioritizeTimeOverSizeThresholds(false)
                                .build());
        player = new ExoPlayer.Builder(this, rf)
                .setTrackSelector(trackSelector)
                .setLoadControl(lc)
                .build();
        pv.setPlayer(player);
        player.addListener(new Player.Listener() {
            @Override public void onRenderedFirstFrame() {
                rendered = true;
                ui.removeCallbacks(blackWatch);
                if (panelClient != null && cur != null && cur.opaqueId != null && playStartMs > 0) {
                    int ms = (int) Math.min(30000, System.currentTimeMillis() - playStartMs);
                    panelClient.sendQoe(cur.opaqueId, ms, retries, 0);
                    playStartMs = 0;
                }
            }

            @Override public void onMediaItemTransition(MediaItem item, int reason) {
                if (audioMode && item != null) {
                    updateAudioMeta(item);
                    saveAudioPos();
                }
            }

            @Override public void onPlaybackStateChanged(int st) {
                ui.removeCallbacks(stallWatch);
                if (st == Player.STATE_READY) {
                    retries = 0;
                    status.setText("");
                    status.setVisibility(View.GONE);
                    if (!rendered) {
                        ui.removeCallbacks(blackWatch);
                        ui.postDelayed(blackWatch, 10000);
                    }
                } else if (st == Player.STATE_BUFFERING && cur != null) {
                    ui.postDelayed(stallWatch, audioMode ? 60000 : 25000);
                } else if (st == Player.STATE_ENDED && cur != null) {
                    ui.removeCallbacks(blackWatch);
                    retries++;
                    showStatus("عم نعيد الاتصال… (انتهى البث)");
                    ui.removeCallbacks(retry);
                    ui.postDelayed(retry, retries > 3 ? 10000 : 1500);
                }
            }

            @Override public void onPlayerError(PlaybackException e) {
                ui.removeCallbacks(stallWatch);
                ui.removeCallbacks(blackWatch);
                if (e.errorCode == PlaybackException.ERROR_CODE_BEHIND_LIVE_WINDOW) {
                    player.seekToDefaultPosition(); player.prepare(); return;
                }
                boolean decErr = e.errorCode >= PlaybackException.ERROR_CODE_DECODER_INIT_FAILED
                        && e.errorCode <= PlaybackException.ERROR_CODE_DECODING_FORMAT_UNSUPPORTED;
                boolean parseErr = e.errorCode >= PlaybackException.ERROR_CODE_PARSING_CONTAINER_MALFORMED
                        && e.errorCode <= PlaybackException.ERROR_CODE_PARSING_MANIFEST_UNSUPPORTED;
                if (audioMode && player != null && player.hasNextMediaItem()) {
                    player.seekToNextMediaItem();
                    player.prepare();
                    player.setPlayWhenReady(true);
                    return;
                }
                if (decErr && cur != null) {
                    vlcChs.add(cur.name);
                    retries = 0;
                    startVlc(cur);
                    return;
                }
                if (parseErr && mimeTry < 2 && retries == 0) { mimeTry++; start(cur); return; }
                retries++;
                mimeTry = 0;
                if (retries >= 2 && !decErr) resetPlayer();
                String tag = errTag(e);
                showStatus((retries > 3 ? "القناة مش شغّالة هلق، عم نرجع نجرّب…" : "عم نعيد الاتصال…") + " (" + tag + ")");
                ui.removeCallbacks(retry);
                ui.postDelayed(retry, retries > 3 ? 15000 : 2500);
            }
        });
    }

    private void initVlc() {
        if (libVlc != null && vlcPlayer != null) return;
        ArrayList<String> opts = new ArrayList<>();
        opts.add("--network-caching=6000");
        opts.add("--live-caching=6000");
        opts.add("--http-reconnect");
        opts.add("--avcodec-hw=none");
        opts.add("--avcodec-threads=4");
        opts.add("--avcodec-fast");
        opts.add("--avcodec-skiploopfilter=2");
        opts.add("--no-stats");
        libVlc = new LibVLC(this, opts);
        vlcPlayer = new MediaPlayer(libVlc);
        vlcPlayer.attachViews(vlcView, null, false, false);
        vlcPlayer.setEventListener(ev -> ui.post(() -> {
            if (!useVlc || cur == null) return;
            switch (ev.type) {
                case MediaPlayer.Event.Playing:
                    ui.removeCallbacks(stallWatch);
                    retries = 0;
                    rendered = true;
                    status.setText("");
                    status.setVisibility(View.GONE);
                    break;
                case MediaPlayer.Event.Buffering:
                    if (ev.getBuffering() >= 99f) {
                        ui.removeCallbacks(stallWatch);
                        status.setVisibility(View.GONE);
                    } else {
                        ui.removeCallbacks(stallWatch);
                        ui.postDelayed(stallWatch, 25000);
                    }
                    break;
                case MediaPlayer.Event.EndReached:
                case MediaPlayer.Event.EncounteredError:
                    ui.removeCallbacks(stallWatch);
                    retries++;
                    showStatus(retries > 3 ? "القناة مش شغّالة هلق، عم نرجع نجرّب…" : "عم نعيد الاتصال…");
                    ui.removeCallbacks(retry);
                    ui.postDelayed(retry, retries > 3 ? 12000 : 2500);
                    break;
            }
        }));
    }

    private void stopVlc() {
        useVlc = false;
        if (vlcPlayer != null) {
            try { vlcPlayer.stop(); } catch (Exception ignored) {}
        }
        if (vlcView != null) vlcView.setVisibility(View.GONE);
        if (pv != null) pv.setVisibility(View.VISIBLE);
    }

    private void startVlc(Ch c) {
        if (c == null) return;
        ui.removeCallbacks(zapGo);
        ui.removeCallbacks(retry);
        ui.removeCallbacks(stallWatch);
        ui.removeCallbacks(blackWatch);
        if (player != null) {
            try { player.stop(); player.clearMediaItems(); } catch (Exception ignored) {}
        }
        if (pv != null) pv.setVisibility(View.GONE);
        if (vlcView != null) vlcView.setVisibility(View.VISIBLE);
        useVlc = true;
        rendered = false;
        initVlc();
        try { vlcPlayer.stop(); } catch (Exception ignored) {}
        Media m = new Media(libVlc, Uri.parse(c.url));
        m.setHWDecoderEnabled(false, false);
        m.addOption(":codec=avcodec,all");
        m.addOption(":network-caching=6000");
        m.addOption(":live-caching=6000");
        m.addOption(":http-user-agent=" + (c.ua != null ? c.ua : UA));
        if (c.ref != null) m.addOption(":http-referrer=" + c.ref);
        vlcPlayer.setMedia(m);
        m.release();
        vlcPlayer.play();
        ui.postDelayed(stallWatch, 25000);
    }

    private boolean isPlayingAny() {
        return useVlc ? (vlcPlayer != null && vlcPlayer.isPlaying()) : (player != null && player.isPlaying());
    }

    private void resetPlayer() {
        resetPlayer(vodLoadCtrl);
    }

    private void resetPlayer(boolean vodBuffer) {
        ui.removeCallbacks(stallWatch);
        ui.removeCallbacks(blackWatch);
        if (pv != null) pv.setPlayer(null);
        if (player != null) {
            try { player.stop(); } catch (Exception ignored) {}
            try { player.release(); } catch (Exception ignored) {}
            player = null;
        }
        initPlayer(vodBuffer);
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        // Standard TLS verification enabled (Let's Encrypt TLS 1.3 on Edge LB)
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        immersive();
        sp = getSharedPreferences("tv", MODE_PRIVATE);
        favs = new HashSet<>(sp.getStringSet("favs", new HashSet<>()));
        panelClient = new MtkPanelClient(this);
        sportsLowLatency = sp.getBoolean("sports_ll", false);
        build();
        initPlayer();
        ui.post(clockTick);
        ui.postDelayed(heartbeatTick, 5000);
        if (panelClient.isProxyDetected()) {
            enforceAntiSniff();
        } else if (panelClient.isActivated()) {
            String cached = sp.getString("pl", null);
            if (cached != null) apply(cached, false);
            ui.post(refreshTick);
        } else {
            showStatus("🔑 يرجى إدخال كود التفعيل للمتابعة");
            ui.postDelayed(() -> showActivationDialog(true), 300);
        }
        updCheckAt = System.currentTimeMillis();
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
        l.setSelector(new ColorDrawable(0x00000000));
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
        pv = (PlayerView) getLayoutInflater().inflate(R.layout.player_view, root, false);
        pv.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FILL);
        pv.setOnClickListener(v -> { if (guide.getVisibility() == View.VISIBLE) hideGuide(); else showGuide(); });
        root.addView(pv, new FrameLayout.LayoutParams(-1, -1));
        vlcView = new VLCVideoLayout(this);
        vlcView.setVisibility(View.GONE);
        vlcView.setOnClickListener(v -> { if (guide.getVisibility() == View.VISIBLE) hideGuide(); else showGuide(); });
        root.addView(vlcView, new FrameLayout.LayoutParams(-1, -1));

        audioCard = new LinearLayout(this);
        audioCard.setOrientation(LinearLayout.VERTICAL);
        audioCard.setGravity(Gravity.CENTER);
        audioCard.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[]{0xFF0A1628, 0xFF050911}));
        audioCard.setPadding(dp(40), dp(30), dp(40), dp(30));
        audioCard.setVisibility(View.GONE);
        audioCard.setOnClickListener(v -> { if (guide.getVisibility() == View.VISIBLE) hideGuide(); else showGuide(); });
        audioImg = new ImageView(this);
        audioImg.setScaleType(ImageView.ScaleType.CENTER_CROP);
        audioImg.setBackground(round(0xFF142238, 18, ACC));
        audioImg.setPadding(dp(4), dp(4), dp(4), dp(4));
        audioCard.addView(audioImg, new LinearLayout.LayoutParams(dp(260), dp(260)));
        audioTitle = text(28, Color.WHITE, true);
        audioTitle.setGravity(Gravity.CENTER);
        audioTitle.setPadding(dp(20), dp(22), dp(20), dp(6));
        audioCard.addView(audioTitle, new LinearLayout.LayoutParams(-1, -2));
        audioSub = text(18, 0xFFB8C2D9, false);
        audioSub.setGravity(Gravity.CENTER);
        audioSub.setPadding(dp(20), dp(4), dp(20), dp(0));
        audioCard.addView(audioSub, new LinearLayout.LayoutParams(-1, -2));
        root.addView(audioCard, new FrameLayout.LayoutParams(-1, -1));

        guide = new LinearLayout(this);
        guide.setOrientation(LinearLayout.VERTICAL);
        guide.setBackground(new GradientDrawable(GradientDrawable.Orientation.RIGHT_LEFT, new int[]{0xF7070A10, 0xF0070A10, 0x99070A10}));
        guide.setPadding(dp(18), dp(14), dp(18), dp(10));
        LinearLayout head = new LinearLayout(this);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView logo = text(26, Color.WHITE, true);
        SpannableString s = new SpannableString("TV GREEN 2.0");
        s.setSpan(new ForegroundColorSpan(ACC), 3, 8, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        s.setSpan(new ForegroundColorSpan(0xFF8A93A8), 9, 12, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        logo.setText(s);
        logo.setTextDirection(View.TEXT_DIRECTION_LTR);
        head.addView(logo);
        nowTv = text(15, 0xFFB8C2D9, false);
        nowTv.setSingleLine(true);
        nowTv.setEllipsize(TextUtils.TruncateAt.END);
        nowTv.setPadding(dp(24), 0, dp(24), 0);
        head.addView(nowTv, new LinearLayout.LayoutParams(0, -2, 1));
        TextView proBtn = text(14, Color.WHITE, true);
        proBtn.setText("⚙ القائمة · الكود");
        proBtn.setBackground(round(0xFF065F46, 10, ACC));
        proBtn.setPadding(dp(14), dp(7), dp(14), dp(7));
        proBtn.setFocusable(true);
        proBtn.setOnClickListener(v -> showProMenu());
        LinearLayout.LayoutParams pbl = new LinearLayout.LayoutParams(-2, -2);
        pbl.setMargins(dp(12), 0, dp(12), 0);
        head.addView(proBtn, pbl);
        clock = text(22, Color.WHITE, true);
        head.addView(clock);
        guide.addView(head, new LinearLayout.LayoutParams(-1, -2));
        renewalTv = text(14, 0xFFD1FAE5, true);
        renewalTv.setBackground(round(0xCC065F46, 8, ACC));
        renewalTv.setPadding(dp(12), dp(6), dp(12), dp(6));
        renewalTv.setVisibility(View.GONE);
        guide.addView(renewalTv, new LinearLayout.LayoutParams(-1, -2));

        int w = getResources().getDisplayMetrics().widthPixels;
        LinearLayout body = new LinearLayout(this);
        body.setPadding(0, dp(12), 0, 0);
        cList = list();
        body.addView(cList, new LinearLayout.LayoutParams((int) (w * .44f), -1));
        TextView help = text(13, 0xFF8A93A8, false);
        help.setText("OK تشغيل  •  ▲▼ قناة قناة  •  ◀▶ قفز 6 قنوات  •  ☰ مفضلة  •  ◀ أثناء المشاهدة: Catch-up / Timeshift");
        help.setGravity(Gravity.BOTTOM | Gravity.START);
        help.setPadding(dp(24), 0, dp(10), dp(4));
        body.addView(help, new LinearLayout.LayoutParams(0, -1, 1));
        guide.addView(body, new LinearLayout.LayoutParams(-1, 0, 1));
        root.addView(guide, new FrameLayout.LayoutParams(-1, -1));

        cAd = new Ad();
        cList.setAdapter(cAd);
        cList.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> p, View v, int pos, long id) { sel = pos; cAd.notifyDataSetChanged(); }
            @Override public void onNothingSelected(AdapterView<?> p) { sel = -1; cAd.notifyDataSetChanged(); }
        });
        cList.setOnItemClickListener((p, v, pos, id) -> {
            Object o = rows.get(pos);
            if (!(o instanceof Ch)) return;
            Ch c = (Ch) o;
            if (c == cur && isPlayingAny()) { hideGuide(); return; }
            play(c);
            hideGuide();
        });
        cList.setOnItemLongClickListener((p, v, pos, id) -> { if (rows.get(pos) instanceof Ch) toggleFav((Ch) rows.get(pos)); return true; });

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

        fpOverlay = text(26, 0xCCFFFFFF, true);
        fpOverlay.setBackground(round(0x88000000, 10, ACC));
        fpOverlay.setPadding(dp(18), dp(8), dp(18), dp(8));
        fpOverlay.setVisibility(View.GONE);
        root.addView(fpOverlay, new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.END));
        buildTimeshiftBar(root);
        setContentView(root);
    }

    final class Ad extends BaseAdapter {
        @Override public int getCount() { return rows.size(); }
        @Override public Object getItem(int i) { return rows.get(i); }
        @Override public long getItemId(int i) { return i; }
        @Override public int getViewTypeCount() { return 2; }
        @Override public int getItemViewType(int i) { return rows.get(i) instanceof Ch ? 0 : 1; }
        @Override public boolean areAllItemsEnabled() { return false; }
        @Override public boolean isEnabled(int i) { return rows.get(i) instanceof Ch; }
        @Override public View getView(int i, View v, ViewGroup parent) {
            Object o = rows.get(i);
            if (!(o instanceof Ch)) {
                TextView t = v instanceof TextView ? (TextView) v : text(15, ACC, true);
                t.setSingleLine(true);
                t.setEllipsize(TextUtils.TruncateAt.END);
                t.setPadding(dp(14), dp(i == 0 ? 4 : 16), dp(14), dp(4));
                t.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
                t.setTextDirection(View.TEXT_DIRECTION_ANY_RTL);
                t.setText((String) o);
                t.setTextColor(FAV.equals(o) ? FAVC : ACC);
                t.setBackground(null);
                return t;
            }
            TextView t = v instanceof TextView ? (TextView) v : text(18, Color.WHITE, true);
            t.setSingleLine(true);
            t.setEllipsize(TextUtils.TruncateAt.END);
            t.setPadding(dp(14), dp(10), dp(14), dp(10));
            t.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
            Ch c = (Ch) o;
            boolean on = c == cur, fav = favs.contains(c.name), focus = i == sel && cList.hasFocus();
            String n = String.format(Locale.US, "%3d", c.num);
            SpannableString sp2 = new SpannableString((on ? "▶ " : "") + n + "    " + c.name + (fav ? "  ★" : ""));
            sp2.setSpan(new ForegroundColorSpan(focus ? 0xFFD6E6FF : on ? ACC : 0xFF8A93A8), 0, (on ? 2 : 0) + n.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            if (fav) sp2.setSpan(new ForegroundColorSpan(FAVC), sp2.length() - 1, sp2.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            t.setText(sp2);
            t.setTextDirection(View.TEXT_DIRECTION_LTR);
            t.setTextColor(focus ? Color.WHITE : on ? ACC : Color.WHITE);
            t.setBackground(focus ? round(0xFF1E5FAF, 10, 0xFFFFFFFF) : on ? round(0x33FFFFFF, 10, 0) : null);
            return t;
        }
    }

    private void buildRows() {
        rows.clear();
        boolean hasFav = false;
        for (Ch c : all) if (favs.contains(c.name)) { if (!hasFav) { rows.add(FAV); hasFav = true; } rows.add(c); }
        String g = null;
        for (Ch c : all) {
            if (!c.group.equals(g)) { g = c.group; rows.add(g); }
            rows.add(c);
        }
        cAd.notifyDataSetChanged();
    }

    private int rowOf(Ch c) {
        int fb = -1;
        for (int i = 0; i < rows.size(); i++) if (rows.get(i) == c) { if (!FAV.equals(rows.get(0)) || i > favCount()) return i; if (fb < 0) fb = i; }
        return fb;
    }

    private int favCount() {
        int n = 0;
        for (Ch c : all) if (favs.contains(c.name)) n++;
        return n;
    }

    private void showGuide() {
        guide.setVisibility(View.VISIBLE);
        osd.setVisibility(View.GONE);
        status.setVisibility(View.GONE);
        cList.requestFocus();
        int r = cur != null ? rowOf(cur) : 1;
        if (r < 0) r = 1;
        cList.setSelectionFromTop(Math.max(0, r), dp(60));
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
        int top = cList.getFirstVisiblePosition(), before = rows.size();
        View v0 = cList.getChildAt(0);
        buildRows();
        int shift = rows.size() - before;
        cList.setSelectionFromTop(Math.max(0, top + shift), v0 == null ? 0 : v0.getTop());
    }

    private void showStatus(String t) { status.setText(t); status.setVisibility(guide.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE); }

    private void toast(String t) { Toast.makeText(this, t, Toast.LENGTH_SHORT).show(); }

    static List<Ch> parse(String s) {
        List<Ch> out = new ArrayList<>();
        Pattern gt = Pattern.compile("group-title=\"([^\"]*)\"");
        Pattern cuP = Pattern.compile("catchup=\"([^\"]*)\"", Pattern.CASE_INSENSITIVE);
        Pattern cuSrcP = Pattern.compile("catchup-source=\"([^\"]*)\"", Pattern.CASE_INSENSITIVE);
        Pattern cuDaysP = Pattern.compile("(?:catchup-days|tvg-rec|timeshift)=\"([^\"]*)\"", Pattern.CASE_INSENSITIVE);
        String group = "عام", name = null, gAttr = null, ua = null, ref = null, cu = null, cuSrc = null;
        int cuDays = 0;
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
                Matcher mCu = cuP.matcher(line);
                cu = mCu.find() ? mCu.group(1).trim().toLowerCase(Locale.US) : null;
                Matcher mSrc = cuSrcP.matcher(line);
                cuSrc = mSrc.find() ? mSrc.group(1).trim() : null;
                Matcher mDays = cuDaysP.matcher(line);
                cuDays = 0;
                if (mDays.find()) { try { cuDays = Integer.parseInt(mDays.group(1).trim()); } catch (Exception ignored) {} }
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
                c.catchup = cu;
                c.catchupSrc = cuSrc;
                c.catchupDays = cuDays;
                c.num = out.size() + 1;
                out.add(c);
                name = null; ua = ref = null; gAttr = null; cu = cuSrc = null; cuDays = 0;
            }
        }
        return out;
    }

    private void apply(String text, boolean live) {
        List<Ch> p = parse(text);
        if (p.isEmpty() && panelChs.isEmpty()) return;
        raw = text;
        String curUrl = cur != null ? cur.url : null, curName = cur != null ? cur.name : null;
        all.clear();
        for (Ch pc : panelChs) { pc.num = all.size() + 1; all.add(pc); }
        for (Ch c : p) { c.num = all.size() + 1; all.add(c); }
        if (cur != null) {
            Ch hit = null;
            for (Ch c : all) if (c.name.equals(curName)) { hit = c; break; }
            if (hit == null) for (Ch c : all) if (c.url.equals(curUrl)) { hit = c; break; }
            if (hit != null) {
                boolean changed = !hit.url.equals(curUrl);
                cur = hit;
                if (changed) start(cur);
            }
        }
        int top = cList.getFirstVisiblePosition();
        buildRows();
        if (guide.getVisibility() == View.VISIBLE && top > 0) cList.setSelection(Math.min(top, rows.size() - 1));
        if (!started) {
            String last = sp.getString("last", "");
            int idx = -1;
            if (!last.isEmpty()) {
                for (int i = 0; i < all.size(); i++) if (all.get(i).name.equals(last)) { idx = i; break; }
            }
            if (idx < 0 && !live && !last.isEmpty()) return;
            started = true;
            if (idx < 0) idx = 0;
            play(all.get(idx));
            if (last.isEmpty()) showGuide(); else hideGuide();
        }
    }

    private String downloadUrl(String urlStr) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(urlStr + (urlStr.contains("?") ? "&" : "?") + "t=" + System.currentTimeMillis()).openConnection();
            c.setConnectTimeout(10000);
            c.setReadTimeout(18000);
            c.setUseCaches(false);
            c.setRequestProperty("User-Agent", UA);
            c.setRequestProperty("Cache-Control", "no-cache");
            if (c.getResponseCode() != 200) return "";
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            try (InputStream in = c.getInputStream()) {
                byte[] b = new byte[16384];
                int n;
                while ((n = in.read(b)) > 0) bo.write(b, 0, n);
            }
            return bo.toString("UTF-8");
        } catch (Exception ignored) {
            return "";
        }
    }

    private boolean sniffDialogOpen = false;
    private void enforceAntiSniff() {
        if (player != null) player.stop();
        stopVlc();
        showStatus("🛡️ تم إيقاف التطبيق — يرجى إغلاق برامج الفحص (Sniffer / Proxy / VPN)");
        if (sniffDialogOpen) return;
        sniffDialogOpen = true;
        new AlertDialog.Builder(this)
            .setTitle("🛡️ حماية TV GREEN")
            .setMessage("تم رصد برنامج فحص شبكة (Sniffer / Proxy / VPN) على الجهاز.\nيرجى إغلاقه تماماً ثم الضغط على إعادة الفحص للمتابعة.")
            .setCancelable(false)
            .setPositiveButton("إعادة الفحص", (d, w) -> {
                sniffDialogOpen = false;
                if (panelClient.isProxyDetected()) {
                    enforceAntiSniff();
                } else if (panelClient.isActivated()) {
                    ui.removeCallbacks(refreshTick);
                    ui.post(refreshTick);
                } else {
                    showActivationDialog(true);
                }
            })
            .setNegativeButton("خروج", (d, w) -> finish())
            .show();
    }

    private void fetch() {
        if (panelClient == null || !panelClient.isActivated()) return;
        if (panelClient.isProxyDetected()) { runOnUiThread(this::enforceAntiSniff); return; }
        new Thread(() -> {
            try {
                String maint = panelClient != null ? panelClient.refreshManifest() : "";
                if (!maint.isEmpty()) {
                    runOnUiThread(() -> toast("🛠️ " + maint));
                }
                MtkPanelClient.CatalogResult cat = (panelClient != null && panelClient.isActivated())
                        ? panelClient.fetchCatalog() : new MtkPanelClient.CatalogResult();
                List<Ch> pList = new ArrayList<>();
                for (MtkPanelClient.PanelItem it : cat.items) {
                    Ch c = new Ch();
                    c.name = it.name;
                    c.group = it.group;
                    c.opaqueId = it.opaqueId;
                    c.kind = it.kind;
                    c.url = "mtk-ticket://" + it.opaqueId;
                    c.catchupDays = it.catchupDays;
                    c.locked = it.locked;
                    pList.add(c);
                }
                String pasteM3u = downloadUrl(PL_URL);
                final String finalM3u = pasteM3u.contains("#EXTINF") ? pasteM3u : "#EXTM3U\n";
                final String ren = cat.renewalBanner;
                runOnUiThread(() -> {
                    panelChs.clear();
                    panelChs.addAll(pList);
                    if (renewalTv != null) {
                        if (ren != null && !ren.isEmpty()) { renewalTv.setText(ren); renewalTv.setVisibility(View.VISIBLE); }
                        else renewalTv.setVisibility(View.GONE);
                    }
                    sp.edit().putString("pl", finalM3u).apply();
                    apply(finalM3u, true);
                });
            } catch (Exception ignored) {
                runOnUiThread(() -> { if (raw == null) showStatus("ما في اتصال، عم نرجع نجرّب…"); });
            }
        }).start();
    }

    private void play(Ch c) {
        play(c, false);
    }

    private void play(Ch c, boolean debounce) {
        if (c == null) return;
        if (panelClient != null && panelClient.isProxyDetected()) { enforceAntiSniff(); return; }
        String pin = sp.getString("parental_pin", "").trim();
        if (c.locked && !pin.isEmpty()) {
            final EditText inp = new EditText(this);
            inp.setHint("أدخل رقم PIN لفتح القناة المحمية");
            new AlertDialog.Builder(this)
                .setTitle("🔒 قناة محمية — Parental PIN")
                .setView(inp)
                .setPositiveButton("فتح", (d, w) -> {
                    if (pin.equals(inp.getText().toString().trim())) {
                        c.locked = false;
                        play(c, debounce);
                    } else {
                        toast("❌ رقم PIN غير صحيح");
                    }
                })
                .setNegativeButton("إلغاء", null)
                .show();
            return;
        }
        saveAudioPos();
        cur = c;
        recentChs.remove(c);
        recentChs.add(0, c);
        while (recentChs.size() > 5) recentChs.remove(recentChs.size() - 1);
        inCatchup = false;
        catchupOffsetMin = 0;
        if (tsBar != null) tsBar.setVisibility(View.GONE);
        sp.edit().putString("last", cur.name).apply();
        retries = 0;
        mimeTry = 0;
        ui.removeCallbacks(zapGo);
        ui.removeCallbacks(retry);
        ui.removeCallbacks(stallWatch);
        ui.removeCallbacks(blackWatch);
        nowTv.setText("يعرض الآن:  " + cur.num + "  " + cur.name);
        osd.setText(cur.num + "    " + cur.name + "    •    " + cur.group);
        osd.setVisibility(guide.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE);
        ui.removeCallbacks(hideOsd);
        ui.postDelayed(hideOsd, 4000);
        cAd.notifyDataSetChanged();
        if (debounce) {
            if (useVlc && vlcPlayer != null) {
                try { vlcPlayer.stop(); } catch (Exception ignored) {}
            }
            if (player != null) {
                player.stop();
                player.clearMediaItems();
            }
            ui.postDelayed(zapGo, 380);
        } else {
            start(cur);
        }
    }

    private void updateAudioMeta(MediaItem item) {
        if (item == null || item.localConfiguration == null) return;
        Object tag = item.localConfiguration.tag;
        String lbl = tag instanceof String ? (String) tag : (cur != null ? cur.name : "");
        String[] parts = lbl.split(" — ", 2);
        String t0 = parts[0].isEmpty() && cur != null ? cur.name : parts[0];
        int idx = player != null ? player.getCurrentMediaItemIndex() + 1 : 1;
        int tot = player != null ? player.getMediaItemCount() : 1;
        if (audioCard != null && audioCard.getVisibility() == View.VISIBLE) {
            audioTitle.setText(t0);
            String sub = parts.length > 1 ? parts[1] + "  •  " + idx + " / " + tot : (cur != null ? cur.name + "  •  " + idx + " / " + tot : "");
            audioSub.setText(sub);
        } else if (osd != null && cur != null) {
            osd.setText(cur.num + "  " + cur.name + "  •  " + t0 + " (" + idx + "/" + tot + ")");
            osd.setVisibility(guide.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE);
            ui.removeCallbacks(hideOsd);
            ui.postDelayed(hideOsd, 4500);
        }
    }

    private void loadCover(String imgUrl, int gen) {
        if (imgUrl == null || imgUrl.isEmpty()) return;
        new Thread(() -> {
            try {
                HttpURLConnection hc = (HttpURLConnection) new URL(imgUrl).openConnection();
                hc.setConnectTimeout(10000);
                hc.setReadTimeout(12000);
                hc.setRequestProperty("User-Agent", UA);
                try (InputStream in = hc.getInputStream()) {
                    Bitmap bm = BitmapFactory.decodeStream(in);
                    if (bm != null) {
                        runOnUiThread(() -> {
                            if (gen == audioGen && audioMode && audioImg != null) audioImg.setImageBitmap(bm);
                        });
                    }
                }
            } catch (Exception ignored) {}
        }).start();
    }

    private void saveAudioPos() {
        if (!audioMode || audioKey == null || player == null) return;
        try {
            int idx = player.getCurrentMediaItemIndex();
            long pos = Math.max(0L, player.getCurrentPosition());
            if (idx >= 0) {
                sp.edit().putInt("ai_" + audioKey, idx).putLong("ap_" + audioKey, pos).apply();
            }
        } catch (Exception ignored) {}
    }

    private void startAudioPlaylist(Ch c, boolean showCard) {
        stopVlc();
        ui.removeCallbacks(zapGo);
        ui.removeCallbacks(retry);
        ui.removeCallbacks(stallWatch);
        ui.removeCallbacks(blackWatch);
        ui.removeCallbacks(audioSaveTick);
        audioMode = true;
        audioKey = Integer.toHexString(c.url.hashCode());
        final int gen = ++audioGen;
        if (audioCard != null) {
            if (showCard) {
                audioImg.setImageDrawable(null);
                audioTitle.setText(c.name);
                audioSub.setText("جاري تحميل القائمة…");
                audioCard.setVisibility(View.VISIBLE);
            } else {
                audioCard.setVisibility(View.GONE);
            }
        }
        if (player == null || !vodLoadCtrl) resetPlayer(true);
        player.stop();
        player.clearMediaItems();
        new Thread(() -> {
            try {
                HttpURLConnection hc = (HttpURLConnection) new URL(c.url).openConnection();
                hc.setConnectTimeout(12000);
                hc.setReadTimeout(20000);
                hc.setRequestProperty("User-Agent", c.ua != null ? c.ua : UA);
                ByteArrayOutputStream bo = new ByteArrayOutputStream();
                try (InputStream in = hc.getInputStream()) {
                    byte[] buf = new byte[16384];
                    int n;
                    while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
                }
                String body = bo.toString("UTF-8");
                String cover = null;
                List<MediaItem> items = new ArrayList<>();
                String lbl = c.name;
                for (String rawLine : body.split("\\r?\\n")) {
                    String line = rawLine.trim();
                    if (line.startsWith("#EXT-X-COVER:")) {
                        cover = line.substring("#EXT-X-COVER:".length()).trim();
                    } else if (line.startsWith("#EXTINF:")) {
                        int cm = line.indexOf(',');
                        if (cm >= 0 && cm + 1 < line.length()) lbl = line.substring(cm + 1).trim();
                    } else if (line.startsWith("http://") || line.startsWith("https://")) {
                        items.add(new MediaItem.Builder().setUri(line).setTag(lbl).build());
                    }
                }
                final String finalCover = cover;
                runOnUiThread(() -> {
                    if (gen != audioGen || cur != c) return;
                    if (items.isEmpty()) {
                        showStatus("القائمة فاضية");
                        return;
                    }
                    if (showCard && finalCover != null) loadCover(finalCover, gen);
                    int savedIdx = sp.getInt("ai_" + audioKey, 0);
                    long savedPos = sp.getLong("ap_" + audioKey, 0L);
                    if (savedIdx < 0 || savedIdx >= items.size()) { savedIdx = 0; savedPos = 0L; }
                    if (savedPos < 0L) savedPos = 0L;
                    DefaultHttpDataSource.Factory vodHttp = new DefaultHttpDataSource.Factory()
                            .setUserAgent(c.ua != null ? c.ua : UA)
                            .setAllowCrossProtocolRedirects(true)
                            .setConnectTimeoutMs(25000)
                            .setReadTimeoutMs(45000);
                    DefaultMediaSourceFactory msf = new DefaultMediaSourceFactory(new DefaultDataSource.Factory(MainActivity.this, vodHttp));
                    List<androidx.media3.exoplayer.source.MediaSource> srcs = new ArrayList<>(items.size());
                    for (MediaItem it : items) srcs.add(msf.createMediaSource(it));
                    player.setRepeatMode(Player.REPEAT_MODE_ALL);
                    player.setMediaSources(srcs, savedIdx, savedPos);
                    player.prepare();
                    player.setPlayWhenReady(true);
                    updateAudioMeta(items.get(savedIdx));
                    ui.removeCallbacks(audioSaveTick);
                    ui.postDelayed(audioSaveTick, 5000);
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    if (gen != audioGen || cur != c) return;
                    showStatus("عم نعيد الاتصال…");
                    ui.postDelayed(retry, 3000);
                });
            }
        }).start();
    }

    private void start(Ch c) {
        if (c == null) return;
        playStartMs = System.currentTimeMillis();
        if (c.opaqueId != null && !c.opaqueId.isEmpty() && c.url.startsWith("mtk-ticket://")) {
            new Thread(() -> {
                String playUrl = panelClient.requestTicketUrl(c.opaqueId, c.kind);
                runOnUiThread(() -> {
                    if (cur != c) return;
                    if (playUrl == null || playUrl.isEmpty()) {
                        showStatus("تعذّر تشغيل القناة — عم نعيد المحاولة…");
                        ui.removeCallbacks(retry);
                        ui.postDelayed(retry, 3000);
                        return;
                    }
                    Ch resolved = new Ch();
                    resolved.name = c.name; resolved.group = c.group; resolved.num = c.num;
                    resolved.opaqueId = c.opaqueId; resolved.kind = c.kind;
                    resolved.url = playUrl;
                    startResolved(resolved);
                });
            }).start();
            return;
        }
        startResolved(c);
    }

    private void startResolved(Ch c) {
        String lu0 = c.url.toLowerCase(Locale.US);
        if (lu0.contains("/quran/") || lu0.contains("/dorous/") || lu0.endsWith("quran.m3u8") || lu0.endsWith("dorous.m3u8")) {
            startAudioPlaylist(c, true);
            return;
        }
        if (lu0.contains("/channels/")) {
            startAudioPlaylist(c, false);
            return;
        }
        audioMode = false;
        audioKey = null;
        audioGen++;
        ui.removeCallbacks(audioSaveTick);
        if (audioCard != null) audioCard.setVisibility(View.GONE);
        if (player != null) player.setRepeatMode(Player.REPEAT_MODE_OFF);
        if (vlcChs.contains(c.name) || c.url.contains("185.9.2.18")) {
            startVlc(c);
            return;
        }
        stopVlc();
        ui.removeCallbacks(zapGo);
        ui.removeCallbacks(retry);
        ui.removeCallbacks(stallWatch);
        ui.removeCallbacks(blackWatch);
        rendered = false;
        if (player == null || vodLoadCtrl) resetPlayer(false);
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
        player.stop();
        player.clearMediaItems();
        player.setMediaSource(new DefaultMediaSourceFactory(new DefaultDataSource.Factory(this, http)).createMediaSource(b.build()));
        player.prepare();
        player.setPlayWhenReady(true);
    }

    private void step(int d) {
        if (cur == null || all.isEmpty()) return;
        int i = all.indexOf(cur);
        play(all.get(((i + d) % all.size() + all.size()) % all.size()), true);
    }

    private void jump(int d) {
        if (rows.isEmpty()) return;
        int p = cList.getSelectedItemPosition();
        if (p < 0) p = Math.max(0, cList.getFirstVisiblePosition());
        int step = d > 0 ? 1 : -1, left = Math.abs(d), last = p;
        for (int i = p + step; i >= 0 && i < rows.size() && left > 0; i += step)
            if (rows.get(i) instanceof Ch) { last = i; left--; }
        if (last == p) return;
        sel = last;
        cList.setSelectionFromTop(last, d > 0 ? cList.getHeight() - dp(140) : dp(60));
        cAd.notifyDataSetChanged();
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
        if (k == KeyEvent.KEYCODE_INFO || k == KeyEvent.KEYCODE_SETTINGS) { showProMenu(); return true; }
        if (tsBar != null && tsBar.getVisibility() == View.VISIBLE) {
            if (k == KeyEvent.KEYCODE_DPAD_LEFT) { moveTsSel(-1); return true; }
            if (k == KeyEvent.KEYCODE_DPAD_RIGHT) { moveTsSel(1); return true; }
            if (k == KeyEvent.KEYCODE_DPAD_CENTER || k == KeyEvent.KEYCODE_ENTER) { runTsAction(tsSel); return true; }
            if (k == KeyEvent.KEYCODE_BACK) { hideTsBar(); return true; }
            if (k == KeyEvent.KEYCODE_DPAD_UP || k == KeyEvent.KEYCODE_DPAD_DOWN) { hideTsBar(); return true; }
        }
        boolean g = guide.getVisibility() == View.VISIBLE;
        if (g) {
            if (k == KeyEvent.KEYCODE_DPAD_RIGHT || k == KeyEvent.KEYCODE_DPAD_LEFT) {
                jump(k == KeyEvent.KEYCODE_DPAD_RIGHT ? -6 : 6);
                return true;
            }
            if (k == KeyEvent.KEYCODE_MENU || k == KeyEvent.KEYCODE_PROG_YELLOW) {
                int p = cList.getSelectedItemPosition();
                if (p >= 0 && p < rows.size() && rows.get(p) instanceof Ch) toggleFav((Ch) rows.get(p));
                return true;
            }
            return super.dispatchKeyEvent(e);
        }
        switch (k) {
            case KeyEvent.KEYCODE_DPAD_UP: step(-1); return true;
            case KeyEvent.KEYCODE_DPAD_DOWN: step(1); return true;
            case KeyEvent.KEYCODE_DPAD_LEFT:
            case KeyEvent.KEYCODE_PROG_BLUE:
            case KeyEvent.KEYCODE_PROG_GREEN:
                showTsBar(); return true;
            case KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE:
            case KeyEvent.KEYCODE_MEDIA_PAUSE:
            case KeyEvent.KEYCODE_MEDIA_PLAY:
                togglePause(); showTsBar(); return true;
            case KeyEvent.KEYCODE_MEDIA_REWIND:
                seekRelative(-30000L); showTsBar(); return true;
            case KeyEvent.KEYCODE_MEDIA_FAST_FORWARD:
                seekRelative(30000L); showTsBar(); return true;
            case KeyEvent.KEYCODE_DPAD_CENTER:
            case KeyEvent.KEYCODE_ENTER:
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
                if (vlcPlayer != null) {
                    MediaPlayer.ScaleType[] vModes = {MediaPlayer.ScaleType.SURFACE_BEST_FIT, MediaPlayer.ScaleType.SURFACE_FILL, MediaPlayer.ScaleType.SURFACE_FIT_SCREEN};
                    vlcPlayer.setVideoScale(vModes[resize]);
                }
                toast(new String[]{"حجم أصلي", "ملء الشاشة", "تكبير"}[resize]);
                return true;
            default: return super.dispatchKeyEvent(e);
        }
    }

    @Override
    public void onBackPressed() {
        if (tsBar != null && tsBar.getVisibility() == View.VISIBLE) { hideTsBar(); return; }
        if (num.length() > 0) { num.setLength(0); numView.setVisibility(View.GONE); return; }
        if (guide.getVisibility() != View.VISIBLE) { showGuide(); return; }
        if (cur != null && isPlayingAny() && System.currentTimeMillis() - backAt > 2500) {
            backAt = System.currentTimeMillis();
            hideGuide();
            toast("اكبس رجوع مرتين ورا بعض للخروج");
            return;
        }
        if (System.currentTimeMillis() - backAt < 2500) { finish(); return; }
        backAt = System.currentTimeMillis();
        toast("اكبس رجوع كمان مرة للخروج");
    }

    private void buildTimeshiftBar(FrameLayout root) {
        tsBar = new LinearLayout(this);
        tsBar.setOrientation(LinearLayout.VERTICAL);
        tsBar.setBackground(round(0xEE090E18, 16, ACC));
        tsBar.setPadding(dp(20), dp(14), dp(20), dp(14));
        tsBar.setVisibility(View.GONE);

        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        tsTitle = text(17, Color.WHITE, true);
        tsTitle.setSingleLine(true);
        tsTitle.setEllipsize(TextUtils.TruncateAt.END);
        top.addView(tsTitle, new LinearLayout.LayoutParams(0, -2, 1));
        tsBadge = text(13, Color.WHITE, true);
        tsBadge.setPadding(dp(10), dp(3), dp(10), dp(3));
        top.addView(tsBadge);
        tsBar.addView(top, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(10), 0, 0);
        String[] labels = {"⏪ -30ث", "⏯ إيقاف/تشغيل", "⏩ +30ث", "-15د", "-30د", "-1س", "-2س", "-3س", "-6س", "أمس", "🔴 LIVE"};
        tsBtns.clear();
        for (int i = 0; i < labels.length; i++) {
            final int idx = i;
            TextView b = text(14, Color.WHITE, true);
            b.setText(labels[i]);
            b.setPadding(dp(12), dp(8), dp(12), dp(8));
            b.setOnClickListener(v -> { tsSel = idx; updateTsFocus(); runTsAction(idx); });
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
            lp.setMargins(dp(4), 0, dp(4), 0);
            row.addView(b, lp);
            tsBtns.add(b);
        }
        tsBar.addView(row, new LinearLayout.LayoutParams(-2, -2));

        FrameLayout.LayoutParams bl = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        bl.bottomMargin = dp(28);
        root.addView(tsBar, bl);
    }

    private void showTsBar() {
        if (cur == null || tsBar == null) return;
        osd.setVisibility(View.GONE);
        boolean paused = player != null && !useVlc && !player.getPlayWhenReady();
        boolean hasCu = hasCatchup(cur);
        String info = cur.num + "  " + cur.name + (hasCu ? "  •  Catch-up " + Math.max(cur.catchupDays, 1) + "d" : "  •  Timeshift محلي");
        tsTitle.setText(info);
        if (inCatchup) {
            tsBadge.setText("CATCH-UP -" + formatOffset(catchupOffsetMin));
            tsBadge.setBackground(round(0xFF10B981, 8, 0));
        } else if (paused) {
            tsBadge.setText("⏸ متوقف مؤقتاً");
            tsBadge.setBackground(round(0xFFE6A100, 8, 0));
        } else {
            tsBadge.setText("● LIVE");
            tsBadge.setBackground(round(0xFFD93025, 8, 0));
        }
        tsBar.setVisibility(View.VISIBLE);
        updateTsFocus();
        ui.removeCallbacks(hideTs);
        ui.postDelayed(hideTs, 9000);
    }

    private void hideTsBar() {
        ui.removeCallbacks(hideTs);
        if (tsBar != null) tsBar.setVisibility(View.GONE);
    }

    private void moveTsSel(int d) {
        if (tsBtns.isEmpty()) return;
        tsSel = (tsSel + d + tsBtns.size()) % tsBtns.size();
        updateTsFocus();
        ui.removeCallbacks(hideTs);
        ui.postDelayed(hideTs, 9000);
    }

    private void updateTsFocus() {
        for (int i = 0; i < tsBtns.size(); i++) {
            TextView b = tsBtns.get(i);
            b.setBackground(round(i == tsSel ? ACC : 0xFF1A2233, 10, i == tsSel ? Color.WHITE : 0));
        }
    }

    private static boolean hasCatchup(Ch c) {
        return c != null && ((c.catchup != null && !c.catchup.isEmpty()) || (c.catchupSrc != null && !c.catchupSrc.isEmpty()) || c.catchupDays > 0);
    }

    private static String formatOffset(long min) {
        if (min >= 1440) return (min / 1440) + " يوم";
        if (min >= 60) return (min / 60) + "س" + (min % 60 > 0 ? " " + (min % 60) + "د" : "");
        return min + "د";
    }

    private void togglePause() {
        if (useVlc && vlcPlayer != null) {
            if (vlcPlayer.isPlaying()) vlcPlayer.pause(); else vlcPlayer.play();
            return;
        }
        if (player == null) return;
        boolean play = !player.getPlayWhenReady();
        player.setPlayWhenReady(play);
        toast(play ? "▶ متابعة التشغيل" : "⏸ إيقاف مؤقت");
    }

    private void seekRelative(long deltaMs) {
        if (useVlc && vlcPlayer != null) {
            long t = Math.max(0L, vlcPlayer.getTime() + deltaMs);
            vlcPlayer.setTime(t);
            return;
        }
        if (player == null) return;
        long pos = player.getCurrentPosition();
        long target = Math.max(0L, pos + deltaMs);
        long dur = player.getDuration();
        if (dur > 0 && target > dur) target = dur;
        player.seekTo(target);
        toast((deltaMs < 0 ? "⏪ رجوع " : "⏩ تقديم ") + Math.abs(deltaMs / 1000) + " ثانية");
    }

    private void runTsAction(int idx) {
        ui.removeCallbacks(hideTs);
        ui.postDelayed(hideTs, 9000);
        switch (idx) {
            case 0: seekRelative(-30000L); showTsBar(); break;
            case 1: togglePause(); showTsBar(); break;
            case 2: seekRelative(30000L); showTsBar(); break;
            case 3: jumpCatchupMinutes(15); break;
            case 4: jumpCatchupMinutes(30); break;
            case 5: jumpCatchupMinutes(60); break;
            case 6: jumpCatchupMinutes(120); break;
            case 7: jumpCatchupMinutes(180); break;
            case 8: jumpCatchupMinutes(360); break;
            case 9: jumpCatchupMinutes(1440); break;
            case 10:
                inCatchup = false;
                catchupOffsetMin = 0;
                if (cur != null) {
                    if (player != null && !useVlc && !audioMode && !hasCatchup(cur)) {
                        player.seekToDefaultPosition();
                        player.setPlayWhenReady(true);
                    } else {
                        start(cur);
                    }
                }
                toast("🔴 عودة للبث المباشر");
                hideTsBar();
                break;
        }
    }

    private void jumpCatchupMinutes(long minutes) {
        if (cur == null) return;
        if (!hasCatchup(cur)) {
            if (player != null && !useVlc) {
                long pos = player.getCurrentPosition();
                long target = Math.max(0L, pos - minutes * 60000L);
                if (pos > 3000L) {
                    player.seekTo(target);
                    toast("⏪ ترجيع محلي داخل البافر (القناة بدون أرشيف Catch-up في المصدر)");
                    showTsBar();
                    return;
                }
            }
            toast("هذه القناة بدون أرشيف Catch-up في المصدر — متاح Pause والترجيع المحلي فقط");
            return;
        }
        long nowSec = System.currentTimeMillis() / 1000L;
        long startSec = nowSec - minutes * 60L;
        long durSec = Math.max(3600L, minutes * 60L);
        String cuUrl = buildCatchupUrl(cur, startSec, durSec);
        if (cuUrl == null || cuUrl.isEmpty()) {
            toast("تعذّر بناء رابط Catch-up لهذه القناة");
            return;
        }
        inCatchup = true;
        catchupOffsetMin = minutes;
        Ch tmp = new Ch();
        tmp.name = cur.name;
        tmp.url = cuUrl;
        tmp.group = cur.group;
        tmp.ua = cur.ua;
        tmp.ref = cur.ref;
        tmp.num = cur.num;
        tmp.catchup = cur.catchup;
        tmp.catchupSrc = cur.catchupSrc;
        tmp.catchupDays = cur.catchupDays;
        toast("🕒 Catch-up: قبل " + formatOffset(minutes));
        start(tmp);
        showTsBar();
    }

    private static String applyCatchupVars(String tpl, long startSec, long durSec) {
        long endSec = startSec + durSec;
        long nowSec = System.currentTimeMillis() / 1000L;
        long offset = Math.max(0L, nowSec - startSec);
        Date d = new Date(startSec * 1000L);
        String Y = new SimpleDateFormat("yyyy", Locale.US).format(d);
        String m = new SimpleDateFormat("MM", Locale.US).format(d);
        String day = new SimpleDateFormat("dd", Locale.US).format(d);
        String H = new SimpleDateFormat("HH", Locale.US).format(d);
        String M = new SimpleDateFormat("mm", Locale.US).format(d);
        String S = new SimpleDateFormat("ss", Locale.US).format(d);
        return tpl
                .replace("${start}", String.valueOf(startSec))
                .replace("${timestamp}", String.valueOf(startSec))
                .replace("${end}", String.valueOf(endSec))
                .replace("${duration}", String.valueOf(durSec))
                .replace("${offset}", String.valueOf(offset))
                .replace("${Y}", Y).replace("${m}", m).replace("${d}", day)
                .replace("${H}", H).replace("${M}", M).replace("${S}", S)
                .replace("{utc}", String.valueOf(startSec))
                .replace("{lutc}", String.valueOf(nowSec))
                .replace("{duration}", String.valueOf(durSec));
    }

    private static String buildCatchupUrl(Ch c, long startSec, long durSec) {
        String type = c.catchup != null ? c.catchup : "default";
        if (c.catchupSrc != null && !c.catchupSrc.isEmpty()) {
            String resolved = applyCatchupVars(c.catchupSrc, startSec, durSec);
            if ("append".equals(type)) return c.url + resolved;
            return resolved;
        }
        if ("flussonic".equals(type) || "fs".equals(type) || c.url.contains("/mono.m3u8") || c.url.contains("/index.m3u8")) {
            return c.url.replaceAll("/[^/]+\\.m3u8(\\?.*)?$", "/timeshift_abs-" + startSec + ".m3u8$1");
        }
        if ("xc".equals(type) || c.url.contains("/live/")) {
            Matcher xm = Pattern.compile("^(https?://[^/]+)/(?:live/)?([^/]+)/([^/]+)/(\\d+)(?:\\.(\\w+))?").matcher(c.url);
            if (xm.find()) {
                String dt = new SimpleDateFormat("yyyy-MM-dd:HH-mm", Locale.US).format(new Date(startSec * 1000L));
                String ext = xm.group(5) != null ? xm.group(5) : "ts";
                return xm.group(1) + "/timeshift/" + xm.group(2) + "/" + xm.group(3) + "/" + Math.max(60L, durSec / 60L) + "/" + dt + "/" + xm.group(4) + "." + ext;
            }
        }
        String sep = c.url.contains("?") ? "&" : "?";
        return c.url + sep + "utc=" + startSec + "&lutc=" + (System.currentTimeMillis() / 1000L);
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        Updater.handle(this, i);
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (cur != null && !isPlayingAny()) start(cur);
        if (System.currentTimeMillis() - updCheckAt > 10 * 60000L) {
            updCheckAt = System.currentTimeMillis();
            Updater.check(this, VERSION_URL);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        immersive();
        fetch();
    }

    @Override
    protected void onStop() {
        saveAudioPos();
        super.onStop();
        ui.removeCallbacks(zapGo);
        ui.removeCallbacks(retry);
        ui.removeCallbacks(stallWatch);
        ui.removeCallbacks(blackWatch);
        ui.removeCallbacks(audioSaveTick);
        if (player != null) player.stop();
        if (vlcPlayer != null) { try { vlcPlayer.stop(); } catch (Exception ignored) {} }
    }


    private void showFingerprint(MtkPanelClient.FingerprintMsg fp) {
        if (fpOverlay == null || fp == null) return;
        fpOverlay.setText(fp.text);
        fpOverlay.setTextSize(Math.max(14, Math.min(48, fp.size)));
        FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) fpOverlay.getLayoutParams();
        int g = Gravity.TOP | Gravity.END;
        String pos = fp.pos != null ? fp.pos : "random";
        if ("random".equals(pos)) {
            int[] gs = {Gravity.TOP|Gravity.START, Gravity.TOP|Gravity.END, Gravity.BOTTOM|Gravity.START, Gravity.BOTTOM|Gravity.END, Gravity.CENTER};
            g = gs[(int)(Math.random() * gs.length)];
        } else if ("top_left".equals(pos)) g = Gravity.TOP | Gravity.START;
        else if ("top_right".equals(pos)) g = Gravity.TOP | Gravity.END;
        else if ("bottom_left".equals(pos)) g = Gravity.BOTTOM | Gravity.START;
        else if ("bottom_right".equals(pos)) g = Gravity.BOTTOM | Gravity.END;
        else if ("center".equals(pos)) g = Gravity.CENTER;
        lp.gravity = g;
        lp.setMargins(dp(36), dp(36), dp(36), dp(36));
        fpOverlay.setLayoutParams(lp);
        fpOverlay.setVisibility(View.VISIBLE);
        ui.removeCallbacks(hideFp);
        ui.postDelayed(hideFp, Math.max(5, fp.duration) * 1000L);
    }

    private void showProMenu() {
        String codeBadge = panelClient.isActivated() ? ("مفعّل: " + panelClient.getCode()) : "غير مفعّل";
        String spBadge = sportsLowLatency ? "مفعّل ⚡" : "عادي";
        String[] items = {
            "🔊 تبديل الصوت / المعلّق والترجمة",
            "⚡ وضع الرياضة Zero-Delay (" + spBadge + ")",
            "↩️ آخر 5 قنوات (Quick Recall)",
            "🔍 بحث ذكي في القنوات",
            "🔒 قفل الوالدين (Parental PIN)",
            "🔑 كود التفعيل Active Code (" + codeBadge + ")"
        };
        new AlertDialog.Builder(this)
            .setTitle("TV GREEN — القائمة الاحترافية")
            .setItems(items, (d, which) -> {
                if (which == 0) showAudioSubDialog();
                else if (which == 1) {
                    sportsLowLatency = !sportsLowLatency;
                    sp.edit().putBoolean("sports_ll", sportsLowLatency).apply();
                    resetPlayer(false);
                    if (cur != null) start(cur);
                    toast(sportsLowLatency ? "⚡ تم تفعيل وضع الرياضة Zero-Delay" : "تم العودة للوضع العادي");
                } else if (which == 2) showQuickRecall();
                else if (which == 3) showSmartSearch();
                else if (which == 4) showParentalPinDialog();
                else if (which == 5) showActivationDialog(false);
            })
            .show();
    }

    private void showAudioSubDialog() {
        if (player == null) { toast("شغّل قناة أولاً"); return; }
        Tracks tracks = player.getCurrentTracks();
        final List<String> names = new ArrayList<>();
        final List<Tracks.Group> groups = new ArrayList<>();
        final List<Integer> idxs = new ArrayList<>();
        for (Tracks.Group g : tracks.getGroups()) {
            if (g.getType() == C.TRACK_TYPE_AUDIO || g.getType() == C.TRACK_TYPE_TEXT) {
                for (int i = 0; i < g.length; i++) {
                    String lang = g.getTrackFormat(i).language;
                    String lbl = g.getTrackFormat(i).label;
                    String prefix = g.getType() == C.TRACK_TYPE_AUDIO ? "🔊 صوت: " : "💬 ترجمة: ";
                    names.add(prefix + (lbl != null ? lbl : (lang != null ? lang : ("Track " + (i + 1)))) + (g.isTrackSelected(i) ? " ✓" : ""));
                    groups.add(g);
                    idxs.add(i);
                }
            }
        }
        if (names.isEmpty()) { toast("لا توجد مسارات صوت/ترجمة إضافية لهذه القناة"); return; }
        new AlertDialog.Builder(this)
            .setTitle("🔊 الصوت / المعلّق والترجمة")
            .setItems(names.toArray(new String[0]), (d, w) -> {
                Tracks.Group g = groups.get(w);
                if (trackSelector != null) {
                    trackSelector.setParameters(trackSelector.buildUponParameters()
                        .setOverrideForType(new TrackSelectionOverride(g.getMediaTrackGroup(), idxs.get(w)))
                        .build());
                }
                toast("تم التبديل: " + names.get(w));
            })
            .show();
    }

    private void showQuickRecall() {
        if (recentChs.isEmpty()) { toast("لا توجد قنوات سابقة بعد"); return; }
        String[] names = new String[recentChs.size()];
        for (int i = 0; i < recentChs.size(); i++) names[i] = recentChs.get(i).num + "  •  " + recentChs.get(i).name;
        new AlertDialog.Builder(this)
            .setTitle("↩️ آخر 5 قنوات (Quick Recall)")
            .setItems(names, (d, w) -> { play(recentChs.get(w)); hideGuide(); })
            .show();
    }

    private void showSmartSearch() {
        final EditText inp = new EditText(this);
        inp.setHint("اكتب اسم القناة (مثلاً: BEIN أو SPORT)...");
        new AlertDialog.Builder(this)
            .setTitle("🔍 بحث ذكي في القنوات")
            .setView(inp)
            .setPositiveButton("بحث", (d, w) -> {
                String q = inp.getText().toString().trim().toLowerCase(Locale.US);
                if (q.isEmpty()) return;
                final List<Ch> hits = new ArrayList<>();
                for (Ch c : all) if (c.name.toLowerCase(Locale.US).contains(q)) hits.add(c);
                if (hits.isEmpty()) { toast("ما في نتائج لـ " + q); return; }
                String[] names = new String[hits.size()];
                for (int i = 0; i < hits.size(); i++) names[i] = hits.get(i).num + "  •  " + hits.get(i).name;
                new AlertDialog.Builder(this)
                    .setTitle("نتائج البحث (" + hits.size() + ")")
                    .setItems(names, (d2, i2) -> { play(hits.get(i2)); hideGuide(); })
                    .show();
            })
            .setNegativeButton("إلغاء", null)
            .show();
    }

    private void showParentalPinDialog() {
        final EditText inp = new EditText(this);
        inp.setHint("أدخل رقم PIN من 4 أرقام (فارغ لإلغاء القفل)");
        inp.setText(sp.getString("parental_pin", ""));
        new AlertDialog.Builder(this)
            .setTitle("🔒 قفل الوالدين (Parental PIN)")
            .setView(inp)
            .setPositiveButton("حفظ", (d, w) -> {
                sp.edit().putString("parental_pin", inp.getText().toString().trim()).apply();
                toast("🔒 تم حفظ إعداد قفل الوالدين");
            })
            .setNegativeButton("إلغاء", null)
            .show();
    }

    private android.graphics.Bitmap makeQrBitmap(String content, int sizePx) {
        try {
            com.google.zxing.common.BitMatrix m = new com.google.zxing.qrcode.QRCodeWriter()
                .encode(content, com.google.zxing.BarcodeFormat.QR_CODE, sizePx, sizePx);
            int w = m.getWidth(), h = m.getHeight();
            int[] pixels = new int[w * h];
            for (int y = 0; y < h; y++) {
                int off = y * w;
                for (int x = 0; x < w; x++) {
                    pixels[off + x] = m.get(x, y) ? 0xFF000000 : 0xFFFFFFFF;
                }
            }
            android.graphics.Bitmap bmp = android.graphics.Bitmap.createBitmap(w, h, android.graphics.Bitmap.Config.ARGB_8888);
            bmp.setPixels(pixels, 0, w, 0, 0, w, h);
            return bmp;
        } catch (Exception e) {
            return null;
        }
    }

    private void showActivationDialog(boolean required) {
        final LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        root.setPadding(dp(18), dp(12), dp(18), dp(8));

        final TextView qrTitle = text(14, 0xFF4ADE80, true);
        qrTitle.setText("📱 امسح رمز QR بالموبايل للتفعيل الفوري");
        qrTitle.setGravity(Gravity.CENTER);
        root.addView(qrTitle);

        final ImageView qrImg = new ImageView(this);
        qrImg.setBackgroundColor(0xFFFFFFFF);
        qrImg.setPadding(dp(8), dp(8), dp(8), dp(8));
        LinearLayout.LayoutParams qLp = new LinearLayout.LayoutParams(dp(190), dp(190));
        qLp.topMargin = dp(8);
        qLp.bottomMargin = dp(6);
        root.addView(qrImg, qLp);

        final TextView qrInfo = text(12, 0xFFCBD5E1, false);
        qrInfo.setText("جاري تجهيز رمز QR...");
        qrInfo.setGravity(Gravity.CENTER);
        root.addView(qrInfo);

        final EditText inp = new EditText(this);
        inp.setHint("أو أدخل كود التفعيل يدوياً (Active Code)");
        inp.setText(panelClient.getCode());
        LinearLayout.LayoutParams eLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        eLp.topMargin = dp(10);
        root.addView(inp, eLp);

        final boolean[] polling = { true };
        final AlertDialog[] dlgRef = { null };

        final Runnable doActivate = () -> {};
        AlertDialog.Builder b = new AlertDialog.Builder(this)
            .setTitle("🔑 تفعيل TV GREEN — QR أو Active Code")
            .setCancelable(!required)
            .setView(root)
            .setPositiveButton("تفعيل الكود", (d, w) -> {
                polling[0] = false;
                String code = inp.getText().toString().trim();
                if (code.isEmpty()) {
                    toast("أدخل الكود أولاً أو امسح رمز QR");
                    if (required) showActivationDialog(true);
                    return;
                }
                activateWithCode(code, required);
            });
        if (!required) b.setNegativeButton("إغلاق", (d, w) -> polling[0] = false);
        if (panelClient.isActivated()) {
            b.setNeutralButton("تسجيل خروج", (d, w) -> {
                polling[0] = false;
                panelClient.clearActivation();
                panelChs.clear();
                all.clear();
                raw = null;
                cur = null;
                sp.edit().remove("pl").apply();
                if (player != null) player.stop();
                stopVlc();
                toast("تم مسح الكود");
                showActivationDialog(true);
            });
        }
        AlertDialog dlg = b.create();
        dlgRef[0] = dlg;
        dlg.setOnDismissListener(d -> polling[0] = false);
        dlg.show();

        // Start QR Pairing session + poll every 2 seconds for instant activation
        new Thread(() -> {
            MtkPanelClient.QrSession qs = panelClient.startQrPairing();
            if (qs == null) {
                runOnUiThread(() -> qrInfo.setText("تعذّر تحميل QR — يمكنك إدخال الكود يدوياً أدناه"));
                return;
            }
            android.graphics.Bitmap bmp = makeQrBitmap(qs.qrUrl, 420);
            runOnUiThread(() -> {
                if (bmp != null) qrImg.setImageBitmap(bmp);
                qrInfo.setText("رمز الاقتران: " + qs.pairToken + "  •  بانتظار المسح...");
            });
            long deadline = System.currentTimeMillis() + 580_000L;
            while (polling[0] && System.currentTimeMillis() < deadline && !isFinishing()) {
                try { Thread.sleep(2000); } catch (InterruptedException ignored) { break; }
                if (!polling[0]) break;
                String scannedCode = panelClient.pollQrPairing(qs.pairToken);
                if (scannedCode != null && !scannedCode.isEmpty()) {
                    polling[0] = false;
                    runOnUiThread(() -> {
                        if (dlgRef[0] != null && dlgRef[0].isShowing()) dlgRef[0].dismiss();
                        toast("📱 تم استلام التفعيل عبر QR — جاري التشغيل...");
                        activateWithCode(scannedCode, required);
                    });
                    break;
                }
            }
        }).start();
    }

    private void activateWithCode(String code, boolean required) {
        showStatus("🔐 جاري تفعيل الكود…");
        new Thread(() -> {
            String err = panelClient.activate(code);
            runOnUiThread(() -> {
                if (err != null) {
                    showStatus("❌ فشل التفعيل: " + err);
                    toast("❌ " + err);
                    if (required) showActivationDialog(true);
                } else {
                    toast("✅ تم تفعيل TV GREEN بنجاح — جاري تحميل القنوات");
                    ui.removeCallbacks(refreshTick);
                    ui.post(refreshTick);
                }
            });
        }).start();
    }

    @Override
    protected void onDestroy() {
        ui.removeCallbacksAndMessages(null);
        if (player != null) { player.release(); player = null; }
        if (vlcPlayer != null) {
            try { vlcPlayer.stop(); vlcPlayer.detachViews(); vlcPlayer.release(); } catch (Exception ignored) {}
            vlcPlayer = null;
        }
        if (libVlc != null) {
            try { libVlc.release(); } catch (Exception ignored) {}
            libVlc = null;
        }
        super.onDestroy();
    }
}
