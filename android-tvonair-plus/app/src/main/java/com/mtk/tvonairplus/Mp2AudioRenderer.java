package com.mtk.tvonairplus;

import android.os.Handler;

import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.decoder.CryptoConfig;
import androidx.media3.decoder.DecoderException;
import androidx.media3.decoder.DecoderInputBuffer;
import androidx.media3.decoder.SimpleDecoder;
import androidx.media3.decoder.SimpleDecoderOutputBuffer;
import androidx.media3.exoplayer.audio.AudioRendererEventListener;
import androidx.media3.exoplayer.audio.AudioSink;
import androidx.media3.exoplayer.audio.DecoderAudioRenderer;

import java.io.ByteArrayInputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

import javazoom.jl.decoder.Bitstream;
import javazoom.jl.decoder.Decoder;
import javazoom.jl.decoder.Header;
import javazoom.jl.decoder.SampleBuffer;

public final class Mp2AudioRenderer extends DecoderAudioRenderer<Mp2AudioRenderer.Mp2Decoder> {

    public Mp2AudioRenderer(
            Handler eventHandler,
            AudioRendererEventListener eventListener,
            AudioSink audioSink) {
        super(eventHandler, eventListener, audioSink);
    }

    @Override
    public String getName() {
        return "Mp2AudioRenderer";
    }

    @Override
    protected int supportsFormatInternal(Format format) {
        String mime = format.sampleMimeType;
        if (!MimeTypes.AUDIO_MPEG_L1.equals(mime) && !MimeTypes.AUDIO_MPEG_L2.equals(mime)) {
            return C.FORMAT_UNSUPPORTED_TYPE;
        }
        if (format.cryptoType != C.CRYPTO_TYPE_NONE) {
            return C.FORMAT_UNSUPPORTED_DRM;
        }
        return C.FORMAT_HANDLED;
    }

    @Override
    protected Mp2Decoder createDecoder(Format format, CryptoConfig cryptoConfig) {
        return new Mp2Decoder(format);
    }

    @Override
    protected Format getOutputFormat(Mp2Decoder decoder) {
        return new Format.Builder()
                .setSampleMimeType(MimeTypes.AUDIO_RAW)
                .setChannelCount(decoder.channels)
                .setSampleRate(decoder.sampleRate)
                .setPcmEncoding(C.ENCODING_PCM_16BIT)
                .build();
    }

    public static final class Mp2DecoderException extends DecoderException {
        public Mp2DecoderException(String message, Throwable cause) {
            super(message, cause);
        }
    }

    public static final class Mp2Decoder
            extends SimpleDecoder<DecoderInputBuffer, SimpleDecoderOutputBuffer, Mp2DecoderException> {

        private final Decoder jlDecoder = new Decoder();
        final int channels;
        final int sampleRate;

        Mp2Decoder(Format format) {
            super(new DecoderInputBuffer[16], new SimpleDecoderOutputBuffer[16]);
            this.channels = format.channelCount > 0 ? format.channelCount : 2;
            this.sampleRate = format.sampleRate > 0 ? format.sampleRate : 48000;
            setInitialInputBufferSize(8192);
        }

        @Override
        public String getName() {
            return "JLayerMp2Decoder";
        }

        @Override
        protected DecoderInputBuffer createInputBuffer() {
            return new DecoderInputBuffer(DecoderInputBuffer.BUFFER_REPLACEMENT_MODE_NORMAL);
        }

        @Override
        protected SimpleDecoderOutputBuffer createOutputBuffer() {
            return new SimpleDecoderOutputBuffer(this::releaseOutputBuffer);
        }

        @Override
        protected Mp2DecoderException createUnexpectedDecodeException(Throwable error) {
            return new Mp2DecoderException("MP2 decode error", error);
        }

                @Override
        protected Mp2DecoderException decode(
                DecoderInputBuffer inputBuffer,
                SimpleDecoderOutputBuffer outputBuffer,
                boolean reset) {
            ByteBuffer in = inputBuffer.data;
            if (in == null || !in.hasRemaining()) {
                outputBuffer.init(inputBuffer.timeUs, 0);
                return null;
            }
            byte[] data = new byte[in.remaining()];
            in.get(data);
            try {
                Bitstream bs = new Bitstream(new ByteArrayInputStream(data));
                Header h = bs.readFrame();
                if (h == null) {
                    outputBuffer.init(inputBuffer.timeUs, 0);
                    return null;
                }
                SampleBuffer sb = (SampleBuffer) jlDecoder.decodeFrame(h, bs);
                short[] pcm = sb.getBuffer();
                int len = sb.getBufferLength();
                ByteBuffer out = outputBuffer.init(inputBuffer.timeUs, len * 2);
                out.order(ByteOrder.LITTLE_ENDIAN);
                for (int i = 0; i < len; i++) {
                    out.putShort(pcm[i]);
                }
                out.flip();
                bs.closeFrame();
                bs.close();
            } catch (Throwable ignored) {
                outputBuffer.init(inputBuffer.timeUs, 0);
            }
            return null;
        }
    }
}
