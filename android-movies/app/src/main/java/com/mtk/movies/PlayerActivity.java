package com.mtk.movies;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.pm.ActivityInfo;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.widget.Toast;

import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.datasource.DefaultHttpDataSource;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.ui.PlayerView;
import androidx.media3.ui.SubtitleView;

import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

public class PlayerActivity extends Activity {
    private ExoPlayer player;
    private PlayerView view;
    private WebView webFallback;
    private String streamUrl, streamRef, streamUa, streamCookie, streamSub;
    private int retries;
    private boolean ended;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        if (!getPackageManager().hasSystemFeature(android.content.pm.PackageManager.FEATURE_LEANBACK)) {
            setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
        }

        streamUrl = getIntent().getStringExtra("url");
        streamSub = getIntent().getStringExtra("sub");
        streamUa = getIntent().getStringExtra("ua");
        streamRef = getIntent().getStringExtra("ref");
        streamCookie = getIntent().getStringExtra("cookie");
        if (streamUrl == null || streamUrl.isEmpty()) { finish(); return; }
        if (streamRef == null || streamRef.isEmpty()) streamRef = "https://egybestvid.com/";

        startExo(true);
    }

    private void startExo(boolean withRef) {
        if (player != null) { player.release(); player = null; }
        Map<String, String> hdr = new HashMap<>();
        if (withRef) hdr.put("Referer", streamRef);
        if (streamCookie != null && !streamCookie.isEmpty()) hdr.put("Cookie", streamCookie);
        hdr.put("Accept", "*/*");
        DefaultHttpDataSource.Factory http = new DefaultHttpDataSource.Factory()
                .setAllowCrossProtocolRedirects(true)
                .setConnectTimeoutMs(15000)
                .setReadTimeoutMs(20000)
                .setDefaultRequestProperties(hdr);
        if (streamUa != null && !streamUa.isEmpty()) http.setUserAgent(streamUa);

        androidx.media3.exoplayer.DefaultLoadControl lc = new androidx.media3.exoplayer.DefaultLoadControl.Builder()
                .setBufferDurationsMs(8000, 22000, 1500, 3000)
                .setBackBuffer(0, false)
                .setTargetBufferBytes(24 * 1024 * 1024)
                .setPrioritizeTimeOverSizeThresholds(false)
                .build();
        DefaultRenderersFactory rf = new DefaultRenderersFactory(this).setEnableDecoderFallback(true);
        player = new ExoPlayer.Builder(this, rf)
                .setLoadControl(lc)
                .setMediaSourceFactory(new androidx.media3.exoplayer.hls.HlsMediaSource.Factory(http).setAllowChunklessPreparation(true))
                .setSeekBackIncrementMs(10000)
                .setSeekForwardIncrementMs(10000)
                .build();
        player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon()
                .setPreferredTextLanguage("ar")
                .setSelectUndeterminedTextLanguage(true)
                .build());

        MediaItem.Builder mb = new MediaItem.Builder().setUri(streamUrl).setMimeType(MimeTypes.APPLICATION_M3U8);
        if (streamSub != null && !streamSub.isEmpty()) {
            mb.setSubtitleConfigurations(Collections.singletonList(
                    new MediaItem.SubtitleConfiguration.Builder(Uri.parse(streamSub))
                            .setMimeType(MimeTypes.APPLICATION_SUBRIP)
                            .setLanguage("ar")
                            .setLabel("العربية")
                            .setSelectionFlags(C.SELECTION_FLAG_DEFAULT | C.SELECTION_FLAG_FORCED)
                            .build()));
        }

        view = new PlayerView(this);
        view.setKeepScreenOn(true);
        view.setControllerShowTimeoutMs(3000);
        view.setShowSubtitleButton(true);
        view.setShowNextButton(false);
        view.setShowPreviousButton(false);
        view.setPlayer(player);
        SubtitleView sv = view.getSubtitleView();
        if (sv != null) sv.setFractionalTextSize(SubtitleView.DEFAULT_TEXT_SIZE_FRACTION * 1.25f);
        setContentView(view);

        player.addListener(new Player.Listener() {
            @Override
            public void onPlaybackStateChanged(int st) {
                if (st == Player.STATE_ENDED) { ended = true; finish(); }
            }

            @Override
            public void onPlayerError(PlaybackException e) {
                android.util.Log.e("MTKMovies", "Exo error #" + retries + ": " + e.getErrorCodeName(), e);
                if (retries == 0) {
                    retries++;
                    startExo(false);
                } else if (retries == 1) {
                    retries++;
                    startWebFallback();
                } else {
                    Toast.makeText(PlayerActivity.this, "تعذّر تشغيل الفيديو (" + e.getErrorCodeName() + ")", Toast.LENGTH_LONG).show();
                    finish();
                }
            }
        });
        long start = getIntent().getLongExtra("start", 0);
        if (start > 30) player.setMediaItem(mb.build(), start * 1000); else player.setMediaItem(mb.build());
        player.prepare();
        player.setPlayWhenReady(true);
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void startWebFallback() {
        if (player != null) { player.release(); player = null; }
        webFallback = new WebView(this);
        webFallback.setBackgroundColor(Color.BLACK);
        WebSettings s = webFallback.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(webFallback, true);
        setContentView(webFallback);

        String quotedUrl = org.json.JSONObject.quote(streamUrl);
        String html = "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
                + "<style>*{margin:0;padding:0;box-sizing:border-box}html,body{width:100%;height:100%;background:#000;overflow:hidden}"
                + "video{width:100vw;height:100vh;object-fit:contain;background:#000}</style>"
                + "<script src='https://cdn.jsdelivr.net/npm/hls.js@1.5.15/dist/hls.min.js'></script></head>"
                + "<body><video id='v' controls autoplay playsinline></video><script>"
                + "var v=document.getElementById('v'),u=" + quotedUrl + ";"
                + "if(window.Hls&&Hls.isSupported()){var h=new Hls({maxBufferLength:20,maxMaxBufferLength:30});h.loadSource(u);h.attachMedia(v);h.on(Hls.Events.MANIFEST_PARSED,function(){v.play().catch(function(){});});}"
                + "else{v.src=u;v.play().catch(function(){});}"
                + "window.__seek=function(d){try{v.currentTime=Math.max(0,(v.currentTime||0)+d);}catch(e){}};"
                + "window.__toggle=function(){try{if(v.paused)v.play();else v.pause();}catch(e){}};"
                + "</script></body></html>";
        webFallback.loadDataWithBaseURL(streamRef, html, "text/html", "UTF-8", null);
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent e) {
        if (e.getAction() == KeyEvent.ACTION_DOWN) {
            if (webFallback != null) {
                switch (e.getKeyCode()) {
                    case KeyEvent.KEYCODE_DPAD_LEFT: webFallback.evaluateJavascript("window.__seek&&__seek(-10)", null); return true;
                    case KeyEvent.KEYCODE_DPAD_RIGHT: webFallback.evaluateJavascript("window.__seek&&__seek(10)", null); return true;
                    case KeyEvent.KEYCODE_DPAD_CENTER:
                    case KeyEvent.KEYCODE_ENTER: webFallback.evaluateJavascript("window.__toggle&&__toggle()", null); return true;
                    default: break;
                }
            } else if (player != null && !view.isControllerFullyVisible()) {
                switch (e.getKeyCode()) {
                    case KeyEvent.KEYCODE_DPAD_LEFT: player.seekBack(); view.showController(); return true;
                    case KeyEvent.KEYCODE_DPAD_RIGHT: player.seekForward(); view.showController(); return true;
                    case KeyEvent.KEYCODE_DPAD_CENTER:
                    case KeyEvent.KEYCODE_ENTER:
                        if (player.isPlaying()) player.pause(); else player.play();
                        view.showController();
                        return true;
                    default: break;
                }
            }
        }
        return super.dispatchKeyEvent(e);
    }

    @Override
    public void finish() {
        if (player != null) {
            long d = player.getDuration();
            long p = ended && d > 0 ? d : player.getCurrentPosition();
            setResult(RESULT_OK, new android.content.Intent()
                    .putExtra("key", getIntent().getStringExtra("key"))
                    .putExtra("pos", p / 1000)
                    .putExtra("dur", d > 0 ? d / 1000 : 0));
        }
        super.finish();
    }

    @Override
    protected void onStop() {
        super.onStop();
        if (player != null) player.pause();
    }

    @Override
    protected void onDestroy() {
        if (player != null) { player.release(); player = null; }
        if (webFallback != null) { webFallback.destroy(); webFallback = null; }
        super.onDestroy();
    }
}
