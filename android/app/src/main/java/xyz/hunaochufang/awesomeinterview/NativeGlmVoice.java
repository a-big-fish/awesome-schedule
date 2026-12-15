package xyz.hunaochufang.awesomeinterview;

import android.os.SystemClock;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.function.BooleanSupplier;

/**
 * A bounded WAV upload directly to the owner's GLM account. The caller receives a classified
 * {@link PersonalAsrPolicy.Outcome} so only a real upload failure arms the 30 minute cooldown.
 */
final class NativeGlmVoice {
    private static final int MAX_PCM = PersonalAsrPolicy.MAX_PCM_BYTES;
    private static final int MAX_RESPONSE = 32 * 1024;
    private NativeGlmVoice() { }

    static PersonalAsrPolicy.Outcome transcribe(byte[] pcm, String key, String trace, NativePerformance performance,
                                                 BooleanSupplier cancelled) {
        PersonalAsrPolicy.Outcome rejected = PersonalAsrPolicy.precheck(key, pcm, stopped(cancelled));
        if (rejected != null) return rejected;
        HttpURLConnection connection = null;
        long started = SystemClock.elapsedRealtime(), stepStarted = started;
        String step = "asr_glm_upload";
        int status = 0;
        try {
            String boundary = "awesome-" + UUID.randomUUID();
            byte[] prefix = ("--" + boundary + "\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n"
                    + "glm-asr-2512\r\n--" + boundary + "\r\nContent-Disposition: form-data; name=\"stream\"\r\n\r\n"
                    + "false\r\n--" + boundary + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"speech.wav\""
                    + "\r\nContent-Type: audio/wav\r\n\r\n").getBytes(StandardCharsets.US_ASCII);
            byte[] tail = ("\r\n--" + boundary + "--\r\n").getBytes(StandardCharsets.US_ASCII);
            byte[] header = wavHeader(pcm.length);
            connection = (HttpURLConnection) new URL(BuildConfig.PERSONAL_ASR_URL).openConnection();
            connection.setRequestMethod("POST");
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(PersonalAsrPolicy.CONNECT_TIMEOUT_MS);
            connection.setReadTimeout(PersonalAsrPolicy.READ_TIMEOUT_MS);
            connection.setRequestProperty("Authorization", "Bearer " + key);
            connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
            connection.setRequestProperty("Accept", "application/json");
            connection.setDoOutput(true);
            connection.setFixedLengthStreamingMode(prefix.length + header.length + pcm.length + tail.length);
            try (var output = connection.getOutputStream()) {
                if (stopped(cancelled)) return PersonalAsrPolicy.cancelled();
                output.write(prefix);
                output.write(header);
                output.write(pcm);
                output.write(tail);
            }
            performance.record("speech", step, stepStarted, 200, trace);
            stepStarted = SystemClock.elapsedRealtime();
            step = "asr_glm_response";
            status = connection.getResponseCode();
            if (stopped(cancelled)) return PersonalAsrPolicy.cancelled();
            if (status != 200) return PersonalAsrPolicy.failure(status);
            ByteArrayOutputStream body = new ByteArrayOutputStream();
            try (var input = connection.getInputStream()) {
                byte[] buffer = new byte[2048];
                for (int n; (n = input.read(buffer)) != -1; ) {
                    if (body.size() + n > MAX_RESPONSE) throw new IOException("ASR response is too large");
                    body.write(buffer, 0, n);
                }
            }
            if (stopped(cancelled)) return PersonalAsrPolicy.cancelled();
            String text = NativeWorkspace.value(new JSONObject(body.toString("UTF-8")), "text").trim();
            if (text.isEmpty()) {
                status = 422;
                return PersonalAsrPolicy.failure(422);
            }
            return PersonalAsrPolicy.success(text);
        } catch (SocketTimeoutException timeout) {
            status = 408;
            return PersonalAsrPolicy.transportFailure(stopped(cancelled), status);
        } catch (Exception failure) {
            if (status == 200) status = 422;
            return PersonalAsrPolicy.transportFailure(stopped(cancelled), status);
        } finally {
            if (connection != null) connection.disconnect();
            performance.record("speech", step, stepStarted, status, trace);
            performance.record("speech", "asr_glm_direct", started, status, trace);
        }
    }

    private static boolean stopped(BooleanSupplier cancelled) {
        return cancelled != null && cancelled.getAsBoolean();
    }

    private static byte[] wavHeader(int size) {
        return ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
                .put("RIFF".getBytes(StandardCharsets.US_ASCII)).putInt(36 + size)
                .put("WAVEfmt ".getBytes(StandardCharsets.US_ASCII)).putInt(16)
                .putShort((short) 1).putShort((short) 1).putInt(PcmRecorder.RATE)
                .putInt(PcmRecorder.RATE * 2).putShort((short) 2).putShort((short) 16)
                .put("data".getBytes(StandardCharsets.US_ASCII)).putInt(size).array();
    }
}
