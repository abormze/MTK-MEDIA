package com.xconn.turkish;

import org.schabi.newpipe.extractor.NewPipe;
import org.schabi.newpipe.extractor.ServiceList;
import org.schabi.newpipe.extractor.downloader.Downloader;
import org.schabi.newpipe.extractor.downloader.Request;
import org.schabi.newpipe.extractor.downloader.Response;
import org.schabi.newpipe.extractor.exceptions.ReCaptchaException;
import org.schabi.newpipe.extractor.localization.ContentCountry;
import org.schabi.newpipe.extractor.localization.Localization;
import org.schabi.newpipe.extractor.services.youtube.dashmanifestcreators.YoutubeProgressiveDashManifestCreator;
import org.schabi.newpipe.extractor.stream.AudioStream;
import org.schabi.newpipe.extractor.stream.DeliveryMethod;
import org.schabi.newpipe.extractor.stream.StreamInfo;
import org.schabi.newpipe.extractor.stream.VideoStream;

import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;

import okhttp3.OkHttpClient;
import okhttp3.RequestBody;

final class Yt extends Downloader {
    static final String UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0";
    static final OkHttpClient client = new OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS).readTimeout(30, TimeUnit.SECONDS).build();
    private static boolean inited;

    static final class Res {
        String video, audio, vman, aman;
        int height;
    }

    static synchronized void init() {
        if (inited) return;
        NewPipe.init(new Yt(), new Localization("ar"), new ContentCountry("AE"));
        inited = true;
    }

    @Override
    public Response execute(Request r) throws IOException, ReCaptchaException {
        byte[] data = r.dataToSend();
        okhttp3.Request.Builder b = new okhttp3.Request.Builder()
                .method(r.httpMethod(), data == null ? null : RequestBody.create(data))
                .url(r.url())
                .header("User-Agent", UA);
        for (Map.Entry<String, List<String>> e : r.headers().entrySet()) {
            b.removeHeader(e.getKey());
            for (String v : e.getValue()) b.addHeader(e.getKey(), v);
        }
        try (okhttp3.Response res = client.newCall(b.build()).execute()) {
            if (res.code() == 429) throw new ReCaptchaException("reCaptcha", r.url());
            String body = res.body() == null ? null : res.body().string();
            return new Response(res.code(), res.message(), res.headers().toMultimap(), body, res.request().url().toString());
        }
    }

    private static int vScore(VideoStream v) {
        int h = v.getHeight();
        if (h <= 0 || h > 1080) return -1;
        String c = v.getCodec() == null ? "" : v.getCodec();
        return h * 10 + (c.startsWith("avc") ? 5 : c.startsWith("vp9") ? 2 : 0);
    }

    static Res resolve(String id) throws Exception {
        init();
        StreamInfo i = StreamInfo.getInfo(ServiceList.YouTube, "https://www.youtube.com/watch?v=" + id);
        long dur = i.getDuration();
        Res r = new Res();
        VideoStream bv = null;
        for (VideoStream v : i.getVideoOnlyStreams()) {
            if (v.getDeliveryMethod() != DeliveryMethod.PROGRESSIVE_HTTP || !v.isUrl()) continue;
            String c = v.getCodec() == null ? "" : v.getCodec();
            if (c.startsWith("av01")) continue;
            if (vScore(v) > (bv == null ? -1 : vScore(bv))) bv = v;
        }
        AudioStream ba = null;
        for (AudioStream a : i.getAudioStreams()) {
            if (a.getDeliveryMethod() != DeliveryMethod.PROGRESSIVE_HTTP || !a.isUrl()) continue;
            boolean m4a = a.getFormat() != null && "m4a".equals(a.getFormat().getSuffix());
            int s = a.getAverageBitrate() + (m4a ? 100000 : 0);
            int bs = ba == null ? -1 : ba.getAverageBitrate() + (ba.getFormat() != null && "m4a".equals(ba.getFormat().getSuffix()) ? 100000 : 0);
            if (s > bs) ba = a;
        }
        if (bv != null && ba != null) {
            r.video = bv.getContent();
            r.audio = ba.getContent();
            r.height = bv.getHeight();
            try {
                if (bv.getItagItem() != null) r.vman = YoutubeProgressiveDashManifestCreator.fromProgressiveStreamingUrl(bv.getContent(), bv.getItagItem(), dur);
                if (ba.getItagItem() != null) r.aman = YoutubeProgressiveDashManifestCreator.fromProgressiveStreamingUrl(ba.getContent(), ba.getItagItem(), dur);
            } catch (Exception e) {
                r.vman = r.aman = null;
            }
            if (r.vman == null || r.aman == null) r.vman = r.aman = null;
            return r;
        }
        VideoStream bm = null;
        for (VideoStream v : i.getVideoStreams()) {
            if (v.getDeliveryMethod() != DeliveryMethod.PROGRESSIVE_HTTP || !v.isUrl()) continue;
            if (vScore(v) > (bm == null ? -1 : vScore(bm))) bm = v;
        }
        if (bm == null) throw new IOException("no stream");
        r.video = bm.getContent();
        r.height = bm.getHeight();
        return r;
    }
}
