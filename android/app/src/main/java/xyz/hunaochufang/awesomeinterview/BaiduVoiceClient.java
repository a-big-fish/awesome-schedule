package xyz.hunaochufang.awesomeinterview;

import android.os.SystemClock;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.function.BooleanSupplier;

/** One authenticated, time-bounded cloud attempt. Credentials stay behind the application API. */
final class BaiduVoiceClient {
    interface Session {
        String csrf(String cookie, String trace) throws Exception;
    }

    private final String origin;
    private final Session session;
    private final NativePerformance performance;

    BaiduVoiceClient(String origin, Session session, NativePerformance performance) {
        this.origin = origin;
        this.session = session;
        this.performance = performance;
    }

    String transcribe(byte[] pcm, String cookie, String trace, BooleanSupplier cancelled) {
        long started = SystemClock.elapsedRealtime(), stepStarted = 0;
        String step = null;
        int status = 0;
        HttpURLConnection connection = null;
        try {
            String csrf = session.csrf(cookie, trace);
            if (cancelled.getAsBoolean()) return "";
            if (csrf == null) { status = 401; return ""; }

            stepStarted = SystemClock.elapsedRealtime();
            step = "asr_baidu_upload";
            connection = (HttpURLConnection) new URL(origin + "/api/mobile/v1/speech/transcribe?engine=baidu").openConnection();
            connection.setRequestMethod("POST");
            connection.setRequestProperty("Cookie", cookie);
            connection.setRequestProperty("X-CSRF-Token", csrf);
            connection.setRequestProperty("X-Awesome-Client", "android");
            NativePerformance.attachTrace(connection, trace);
            connection.setRequestProperty("Content-Type", "application/octet-stream");
            connection.setRequestProperty("Accept", "application/json");
            connection.setConnectTimeout(1500);
            connection.setReadTimeout(5200);
            connection.setInstanceFollowRedirects(false);
            connection.setFixedLengthStreamingMode(pcm.length);
            connection.setDoOutput(true);
            try (var output = connection.getOutputStream()) {
                if (cancelled.getAsBoolean()) return "";
                output.write(pcm);
            }
            performance.record("speech", step, stepStarted, 200, trace);

            stepStarted = SystemClock.elapsedRealtime();
            step = "asr_baidu_response";
            status = connection.getResponseCode();
            if (status != 200) return "";
            JSONObject result = new JSONObject(readText(connection.getInputStream()));
            String text = NativeWorkspace.value(result, "text").trim();
            if (!"baidu".equals(result.optString("engine")) || text.isEmpty()) {
                status = 422;
                return "";
            }
            return text;
        } catch (SocketTimeoutException timeout) {
            status = 408;
            return "";
        } catch (Exception failure) {
            if (status == 200) status = 422;
            return "";
        } finally {
            if (connection != null) connection.disconnect();
            if (step != null) performance.record("speech", step, stepStarted, status, trace);
            performance.record("speech", "asr_baidu_http", started, status, trace);
        }
    }

    private static String readText(InputStream input) throws IOException {
        try (input) {
            ByteArrayOutputStream result = new ByteArrayOutputStream();
            byte[] buffer = new byte[1024];
            int count;
            while ((count = input.read(buffer)) != -1) {
                if (result.size() + count > 32768) throw new IOException("Invalid ASR response size");
                result.write(buffer, 0, count);
            }
            return result.toString(StandardCharsets.UTF_8.name());
        }
    }
}
