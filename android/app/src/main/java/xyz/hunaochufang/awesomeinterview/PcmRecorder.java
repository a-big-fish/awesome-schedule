package xyz.hunaochufang.awesomeinterview;

import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;

import java.io.ByteArrayOutputStream;

/** Small 16 kHz / 16-bit / mono PCM recorder for the one-shot ASR proxy. */
final class PcmRecorder {
    private static final int RATE = 16000;
    private static final int MAX_BYTES = RATE * 2 * 60;

    private AudioRecord record;
    private Thread reader;
    private ByteArrayOutputStream output;
    private volatile boolean running;
    private volatile float level;

    boolean start() {
        stop();
        level = 0f;
        int minimum = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT);
        if (minimum <= 0) return false;
        int buffer = Math.max(minimum, RATE / 5);
        try {
            record = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE,
                    AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, buffer * 2);
            if (record.getState() != AudioRecord.STATE_INITIALIZED) {
                stop();
                return false;
            }
            output = new ByteArrayOutputStream();
            running = true;
            record.startRecording();
            reader = new Thread(() -> {
                byte[] chunk = new byte[buffer];
                while (running && output.size() < MAX_BYTES) {
                    int read = record.read(chunk, 0, chunk.length);
                    if (read > 0) {
                        output.write(chunk, 0, Math.min(read, MAX_BYTES - output.size()));
                        double sum = 0;
                        int samples = read / 2;
                        for (int i = 0; i + 1 < read; i += 2) {
                            int sample = (short) ((chunk[i] & 0xFF) | (chunk[i + 1] << 8));
                            sum += (double) sample * sample;
                        }
                        float rms = samples == 0 ? 0f : (float) Math.sqrt(sum / samples) / 32768f;
                        level = Math.min(1f, rms * 9f);
                    } else if (read < 0) break;
                }
                running = false;
            }, "voice-pcm-reader");
            reader.start();
            return true;
        } catch (SecurityException | IllegalStateException | IllegalArgumentException error) {
            stop();
            return false;
        }
    }

    byte[] stop() {
        running = false;
        level = 0f;
        AudioRecord current = record;
        record = null;
        if (current != null) {
            try { current.stop(); } catch (IllegalStateException ignored) { }
        }
        Thread thread = reader;
        reader = null;
        if (thread != null && thread != Thread.currentThread()) {
            try { thread.join(800); } catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
        }
        if (current != null) {
            try { current.release(); } catch (RuntimeException ignored) { }
        }
        ByteArrayOutputStream bytes = output;
        output = null;
        return bytes == null ? new byte[0] : bytes.toByteArray();
    }

    void cancel() {
        stop();
    }

    boolean isRecording() {
        return running;
    }

    float level() {
        return level;
    }
}
