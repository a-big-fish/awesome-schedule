package xyz.hunaochufang.awesomeinterview;

import android.annotation.SuppressLint;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;

import java.util.concurrent.CompletableFuture;
import java.util.function.Consumer;

/** Captures a bounded, in-memory stream of 16 kHz mono samples. */
final class PcmRecorder {
    static final int RATE = 16_000;
    private static final int MAX_SAMPLES = RATE * 60;
    private static final int CHUNK_SAMPLES = RATE / 10;

    final CompletableFuture<Integer> finished = new CompletableFuture<>();
    private final AudioRecord record;
    private volatile boolean stopping;
    private volatile float level;

    private PcmRecorder(AudioRecord record) {
        this.record = record;
    }

    @SuppressLint("MissingPermission")
    static PcmRecorder start(Consumer<float[]> consumer) {
        int minimum = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT);
        if (minimum <= 0) throw new IllegalStateException("麦克风不支持此录音格式");
        AudioRecord device = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
                Math.max(minimum, CHUNK_SAMPLES * 8));
        try {
            if (device.getState() != AudioRecord.STATE_INITIALIZED) {
                throw new IllegalStateException("无法打开麦克风");
            }
            device.startRecording();
            if (device.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) {
                throw new IllegalStateException("麦克风未开始录音");
            }
            PcmRecorder recorder = new PcmRecorder(device);
            new Thread(() -> recorder.read(consumer), "voice-pcm").start();
            return recorder;
        } catch (RuntimeException error) {
            device.release();
            throw error;
        }
    }

    private void read(Consumer<float[]> consumer) {
        int captured = 0;
        RuntimeException failure = null;
        try {
            short[] pcm = new short[CHUNK_SAMPLES];
            while (!stopping && captured < MAX_SAMPLES) {
                int count = record.read(pcm, 0, Math.min(pcm.length, MAX_SAMPLES - captured));
                if (count <= 0) {
                    if (stopping) break;
                    throw new IllegalStateException("读取麦克风失败: " + count);
                }
                float[] samples = new float[count];
                double squares = 0;
                for (int i = 0; i < count; i++) {
                    samples[i] = pcm[i] / 32768f;
                    squares += samples[i] * samples[i];
                }
                level = Math.min(1f, (float) Math.sqrt(squares / count) * 9f);
                captured += count;
                consumer.accept(samples);
            }
        } catch (RuntimeException error) {
            failure = error;
        } finally {
            synchronized (this) {
                stopping = true;
                record.release();
            }
            level = 0f;
        }
        if (failure == null) finished.complete(captured);
        else finished.completeExceptionally(failure);
    }

    synchronized void stop() {
        if (stopping) return;
        stopping = true;
        try {
            record.stop();
        } catch (IllegalStateException ignored) { }
    }

    float level() {
        return level;
    }
}
