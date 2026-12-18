package xyz.hunaochufang.awesomeinterview;

import android.os.SystemClock;
import android.webkit.CookieManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.Executors;

/** In-memory, bounded, best-effort timings identified only by fixed node and metric. */
final class NativePerformance {
    private final String origin;
    private final ArrayDeque<JSONObject> samples = new ArrayDeque<>();
    private final ScheduledExecutorService sender = Executors.newSingleThreadScheduledExecutor();
    private ScheduledFuture<?> scheduled;
    private boolean sending;
    private long nextAllowed;

    NativePerformance(String origin) {this.origin = origin;}

    synchronized void record(String node, String metric, long started, int status) {
        record(node, metric, started, status, null);
    }

    synchronized void record(String node, String metric, long started, int status, String trace) {
        recordDuration(node, metric, SystemClock.elapsedRealtime() - started, status, trace);
    }

    synchronized void recordDuration(String node, String metric, double duration, int status, String trace) {
        JSONObject sample = NativeWorkspace.object("node", node, "metric", metric, "status", status,
                "duration", Math.max(0, Math.min(120_000, duration)));
        if (trace != null) try { sample.put("trace_id", trace); }
        catch (org.json.JSONException failure) { return; }
        add(sample);
    }

    static String traceId() {
        return java.util.UUID.randomUUID().toString().replace("-", "");
    }

    static void attachTrace(HttpURLConnection connection, String trace) {
        connection.setRequestProperty("X-Awesome-Trace-ID", trace);
    }

    static String workspaceNode(String path, String method) {
        String base = path.split("\\?", 2)[0];
        boolean get = "GET".equals(method);
        if (base.startsWith("/api/mobile/v1/")) {
            String tail = base.substring("/api/mobile/v1".length());
            if (tail.equals("/sync/version")) return "mobile_version";
            if (tail.equals("/sync/events")) return "mobile_stream";
            if (tail.equals("/snapshot")) return "mobile_snapshot";
            if (tail.equals("/session")) return "mobile_session";
            if (tail.equals("/events/parse")) return "event_parse";
            if (tail.equals("/events/interpret")) return "event_interpret";
            if (tail.equals("/speech/transcribe")) return "speech";
            if (tail.equals("/bagu/plaza")) return "bagu";
            if (tail.startsWith("/bagu/plaza/")) return "bagu_detail";
            if (tail.equals("/bagu/favorites/sync")) return "bagu_favorite";
            if (tail.startsWith("/bagu/") && tail.endsWith("/annotation")) return "bagu_annotation";
            if (tail.startsWith("/bagu/") && tail.endsWith("/review")) return "bagu_review";
            if (tail.startsWith("/todo-sync/")) return "todo_sync";
            if (tail.equals("/workspace/interviews")) return "interviews";
            if (tail.equals("/workspace/resume/document")) return "resume_file";
            if (tail.equals("/workspace/resume")) return get ? "resume_state" : "resume_upload";
            if (tail.startsWith("/workspace/experiences/")) {
                if (tail.endsWith("/draft")) return "draft";
                if (tail.endsWith("/document")) return "pdf";
                return "experience_write";
            }
            if (tail.equals("/experiences/publish-note")) return "experience_write";
            if (tail.equals("/experiences")) return get ? "experiences" : "experience_write";
            if (tail.startsWith("/experiences/")) return get ? "editor" : "experience_write";
            if (tail.equals("/plaza")) return plazaSearch(path) ? "plaza_search" : "plaza";
            if (tail.startsWith("/plaza/")) return "plaza_detail";
            if (tail.equals("/calendar")) return "calendar";
            if (tail.startsWith("/todos")) return "calendar";
            if (tail.startsWith("/ideas")) return "ideas";
            if (tail.equals("/profile")) return "profile";
            if (tail.equals("/resume")) return get ? "resume_state" : "resume_upload";
            if (tail.startsWith("/events")) return get ? "calendar" : "event_write";
            return "mobile";
        }
        if (base.startsWith("/my-schedule/bagu/plaza/")) return "bagu_detail";
        if (base.equals("/my-schedule/bagu/plaza")) return "bagu";
        if (base.startsWith("/my-schedule/bagu/") && base.endsWith("/annotation")) return "bagu_annotation";
        if (base.startsWith("/my-schedule/resume/assistant/mock/") || base.equals("/my-schedule/resume/review"))
            return "resume_assistant";
        if (base.endsWith("/plaza")) return plazaSearch(path) ? "plaza_search" : "plaza";
        if (base.contains("/plaza/")) return "plaza_detail";
        if (base.endsWith("/calendar")) return "calendar";
        if (base.contains("/todo-sync/")) return "todo_sync";
        if (base.contains("/calendar-sync/")) return "event_write";
        if (base.contains("/idea-sync/")) return "ideas";
        if (base.endsWith("/profile")) return "profile";
        if (base.endsWith("/resume") || base.endsWith("/parse-file"))
            return base.endsWith("/parse-file") ? "parse" : get ? "resume_state" : "resume_upload";
        if (base.endsWith("/experiences")) return "experiences";
        if (base.contains("/experiences/")) return get ? "editor" : "experience_write";
        return "mobile";
    }

    private static boolean plazaSearch(String path) {
        android.net.Uri uri = android.net.Uri.parse(path);
        for (String key : new String[]{"q", "title", "company", "technology"}) {
            String value = uri.getQueryParameter(key);
            if (value != null && !value.trim().isEmpty()) return true;
        }
        return false;
    }

    synchronized void recordDraftCorrection(String node, int mask) {
        add(NativeWorkspace.object("node", node, "metric", "draft_correction", "status", 200,
                "duration", 0, "correction_mask", mask));
    }

    private void add(JSONObject sample) {
        if (samples.size() == 100) samples.removeFirst();
        samples.addLast(sample);
    }

    synchronized void flush(String cookie, String csrf) {
        if (sending || samples.isEmpty() || csrf == null || sender.isShutdown()) return;
        long delay = nextAllowed - SystemClock.elapsedRealtime();
        if (delay > 0) {
            if (scheduled == null) {
                scheduled = sender.schedule(() -> {
                    synchronized (this) {
                        scheduled = null;
                        if (cookie.equals(CookieManager.getInstance().getCookie(origin))) flush(cookie, csrf);
                    }
                }, delay, TimeUnit.MILLISECONDS);
            }
            return;
        }
        if (scheduled != null) {
            scheduled.cancel(false);
            scheduled = null;
        }
        sending = true;
        JSONArray batch = new JSONArray();
        while (!samples.isEmpty() && batch.length() < 20) batch.put(samples.removeFirst());
        sender.execute(() -> send(cookie, csrf, batch));
    }

    private void send(String cookie, String csrf, JSONArray batch) {
        HttpURLConnection connection = null;
        int status = 0;
        try {
            if (!cookie.equals(CookieManager.getInstance().getCookie(origin))) return;
            connection = (HttpURLConnection) new URL(origin + "/my-schedule/telemetry").openConnection();
            connection.setRequestMethod("POST");
            connection.setRequestProperty("X-Awesome-Client", "android");
            connection.setRequestProperty("Cookie", cookie);
            connection.setRequestProperty("X-CSRF-Token", csrf);
            connection.setRequestProperty("Content-Type", "application/x-www-form-urlencoded; charset=UTF-8");
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(4000);
            connection.setReadTimeout(4000);
            connection.setDoOutput(true);
            String encoded = "payload=" + URLEncoder.encode(NativeWorkspace.object("samples", batch).toString(), "UTF-8");
            try (var output = connection.getOutputStream()) {output.write(encoded.getBytes(StandardCharsets.UTF_8));}
            status = connection.getResponseCode();
        } catch (Exception ignored) {
            // Metrics are disposable and never hold up a user action.
        } finally {
            if (connection != null) connection.disconnect();
            synchronized (this) {
                sending = false;
                nextAllowed = SystemClock.elapsedRealtime() + (status == 429 ? 60_000 : 15_000);
                if (cookie.equals(CookieManager.getInstance().getCookie(origin))) flush(cookie, csrf);
            }
        }
    }

    synchronized void clear() {
        samples.clear();
        if (scheduled != null) {
            scheduled.cancel(false);
            scheduled = null;
        }
    }

    synchronized void close() {clear(); sender.shutdownNow();}
}
