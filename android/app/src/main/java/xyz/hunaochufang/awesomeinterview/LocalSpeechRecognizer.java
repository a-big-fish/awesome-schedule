package xyz.hunaochufang.awesomeinterview;

import android.content.res.AssetManager;
import android.os.SystemClock;
import android.util.Log;

import com.k2fsa.sherpa.onnx.OnlineModelConfig;
import com.k2fsa.sherpa.onnx.OnlineRecognizer;
import com.k2fsa.sherpa.onnx.OnlineRecognizerConfig;
import com.k2fsa.sherpa.onnx.OnlineStream;
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/** One CPU recognizer shared across recordings. Native objects stay on the ASR worker. */
final class LocalSpeechRecognizer {
    private static final String ASSET_DIR = "asr/zipformer/";
    private static final String TAG = "LocalSpeechRecognizer";
    private final AssetManager assets;
    private final ExecutorService worker = Executors.newSingleThreadExecutor(
            task -> new Thread(task, "voice-asr"));
    private OnlineRecognizer recognizer;
    private volatile boolean closed;

    record PhaseTimes(long modelInitNs, long streamDecodeNs, long finalDecodeNs) {}
    record Result(String text, String error, PhaseTimes phases) {}

    LocalSpeechRecognizer(AssetManager assets) { this.assets = assets; }

    private OnlineRecognizer engine() {
        if (recognizer == null) {
            OnlineTransducerModelConfig transducer = new OnlineTransducerModelConfig();
            transducer.setEncoder(ASSET_DIR + "encoder-epoch-99-avg-1.int8.onnx");
            transducer.setDecoder(ASSET_DIR + "decoder-epoch-99-avg-1.onnx");
            transducer.setJoiner(ASSET_DIR + "joiner-epoch-99-avg-1.int8.onnx");
            OnlineModelConfig model = new OnlineModelConfig();
            model.setTransducer(transducer);
            model.setTokens(ASSET_DIR + "tokens.txt");
            model.setNumThreads(2);
            model.setProvider("cpu");

            OnlineRecognizerConfig config = new OnlineRecognizerConfig();
            config.setModelConfig(model);
            config.setDecodingMethod("greedy_search");
            config.setEnableEndpoint(false); // The user's release ends the utterance.
            recognizer = new OnlineRecognizer(assets, config);
        }
        return recognizer;
    }

    void close() {
        if (closed) return;
        closed = true;
        if (!worker.isShutdown()) {
            try {
                worker.execute(() -> {
                    if (recognizer != null) {
                        recognizer.release();
                        recognizer = null;
                    }
                });
            } catch (java.util.concurrent.RejectedExecutionException ignored) {
                // The pool already stopped; the native engine is released with the process.
            }
        }
        worker.shutdown();
    }

    void transcribe(byte[] pcm, BooleanSupplier cancelled, Consumer<Result> complete) {
        if (closed) {
            complete.accept(new Result("", "本机语音识别已关闭，请重试。", new PhaseTimes(0, 0, 0)));
            return;
        }
        try {
            worker.execute(() -> decode(pcm, cancelled, complete));
        } catch (java.util.concurrent.RejectedExecutionException error) {
            complete.accept(new Result("", "本机语音识别已关闭，请重试。", new PhaseTimes(0, 0, 0)));
        }
    }

    private void decode(byte[] pcm, BooleanSupplier cancelled, Consumer<Result> complete) {
        if (cancelled.getAsBoolean()) return;
        OnlineStream stream = null;
        long initialized = 0, decoded = 0, finalized = 0;
        String text = "", error = null;
        try {
            if (recognizer == null) {
                long started = SystemClock.elapsedRealtimeNanos();
                try { engine(); }
                finally { initialized = SystemClock.elapsedRealtimeNanos() - started; }
            }
            long decoding = SystemClock.elapsedRealtimeNanos();
            try {
                stream = recognizer.createStream("");
                int chunk = PcmRecorder.RATE / 10;
                for (int offset = 0; offset < pcm.length && !cancelled.getAsBoolean(); offset += chunk * 2) {
                    float[] samples = new float[Math.min(chunk, (pcm.length - offset) / 2)];
                    for (int i = 0; i < samples.length; i++) {
                        int index = offset + i * 2;
                        samples[i] = (short) ((pcm[index] & 0xff) | (pcm[index + 1] << 8)) / 32768f;
                    }
                    stream.acceptWaveform(samples, PcmRecorder.RATE);
                    decodeAvailable(stream, cancelled);
                }
            } finally {
                decoded = SystemClock.elapsedRealtimeNanos() - decoding;
            }
            if (cancelled.getAsBoolean()) return;
            long tail = SystemClock.elapsedRealtimeNanos();
            try {
                stream.acceptWaveform(new float[PcmRecorder.RATE / 2], PcmRecorder.RATE);
                stream.inputFinished();
                decodeAvailable(stream, cancelled);
                if (!cancelled.getAsBoolean()) text = recognizer.getResult(stream).getText().trim();
            } finally {
                finalized = SystemClock.elapsedRealtimeNanos() - tail;
            }
        } catch (RuntimeException | LinkageError failure) {
            Log.w(TAG, "Local speech decoding failed", failure);
            error = "本机语音识别暂不可用，请重试或改用键盘。";
        } finally {
            if (stream != null) stream.release();
        }
        if (!cancelled.getAsBoolean()) complete.accept(new Result(text, error, new PhaseTimes(initialized, decoded, finalized)));
    }

    private void decodeAvailable(OnlineStream stream, BooleanSupplier cancelled) {
        while (!cancelled.getAsBoolean() && recognizer.isReady(stream)) recognizer.decode(stream);
    }
}
