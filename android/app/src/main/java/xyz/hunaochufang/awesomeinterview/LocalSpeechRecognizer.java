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
import java.util.function.BiConsumer;

/** One CPU recognizer shared across recordings. Native objects stay on the ASR worker. */
final class LocalSpeechRecognizer {
    private static final String ASSET_DIR = "asr/zipformer/";
    private static final String TAG = "LocalSpeechRecognizer";
    private final AssetManager assets;
    private final ExecutorService worker = Executors.newSingleThreadExecutor(
            task -> new Thread(task, "voice-asr"));
    private OnlineRecognizer recognizer;
    private Session current;

    record PhaseTimes(long modelInitNs, long streamDecodeNs, long finalDecodeNs) {}

    LocalSpeechRecognizer(AssetManager assets) {
        this.assets = assets;
    }

    Session start() {
        cancel();
        Session session = new Session();
        session.capture = PcmRecorder.start(session::accept);
        current = session;
        return session;
    }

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

    void cancel() {
        if (current != null) {
            current.cancel();
            current = null;
        }
    }

    void close() {
        cancel();
        worker.execute(() -> {
            if (recognizer != null) {
                recognizer.release();
                recognizer = null;
            }
        });
        worker.shutdown();
    }

    final class Session {
        private volatile boolean cancelled;
        private volatile Throwable failure;
        private PcmRecorder capture;
        private OnlineStream stream;
        private long modelInitNs, streamDecodeNs, finalDecodeNs;

        PhaseTimes phaseTimes() { return new PhaseTimes(modelInitNs, streamDecodeNs, finalDecodeNs); }

        float level() {
            return capture.level();
        }

        boolean recording() {
            return !capture.finished.isDone();
        }

        private void accept(float[] samples) {
            if (cancelled || failure != null) return;
            worker.execute(() -> {
                if (cancelled || failure != null) return;
                try {
                    if (recognizer == null) {
                        long started = SystemClock.elapsedRealtimeNanos();
                        try { engine(); }
                        finally { modelInitNs += SystemClock.elapsedRealtimeNanos() - started; }
                    }
                    long started = SystemClock.elapsedRealtimeNanos();
                    try {
                        if (stream == null) stream = recognizer.createStream("");
                        stream.acceptWaveform(samples, PcmRecorder.RATE);
                        decodeAvailable();
                    } finally {
                        streamDecodeNs += SystemClock.elapsedRealtimeNanos() - started;
                    }
                } catch (RuntimeException | LinkageError error) {
                    failure = error;
                    Log.w(TAG, "Local speech decoding failed", error);
                }
            });
        }

        void finish(BiConsumer<String, String> result) {
            capture.stop();
            capture.finished.whenComplete((samples, readError) -> {
                if (cancelled) return;
                worker.execute(() -> {
                    if (cancelled) return;
                    String text = "";
                    String error = null;
                    try {
                        if (readError != null) {
                            error = "录音中断，请重试或改用键盘。";
                        } else if (failure != null) {
                            error = "本机语音识别暂不可用，请改用键盘。";
                        } else if (stream != null && samples >= PcmRecorder.RATE / 5) {
                            long started = SystemClock.elapsedRealtimeNanos();
                            try {
                                stream.acceptWaveform(new float[PcmRecorder.RATE / 2], PcmRecorder.RATE);
                                stream.inputFinished();
                                decodeAvailable();
                                text = recognizer.getResult(stream).getText().trim();
                            } finally {
                                finalDecodeNs += SystemClock.elapsedRealtimeNanos() - started;
                            }
                        }
                    } catch (RuntimeException | LinkageError decodeError) {
                        Log.w(TAG, "Local speech finalization failed", decodeError);
                        error = "本机语音识别暂不可用，请重试或改用键盘。";
                    } finally {
                        releaseStream();
                    }
                    if (!cancelled) result.accept(text, error);
                });
            });
        }

        private void decodeAvailable() {
            while (!cancelled && recognizer.isReady(stream)) recognizer.decode(stream);
        }

        private void cancel() {
            cancelled = true;
            capture.stop();
            worker.execute(this::releaseStream);
        }

        private void releaseStream() {
            if (stream != null) {
                stream.release();
                stream = null;
            }
        }
    }
}
