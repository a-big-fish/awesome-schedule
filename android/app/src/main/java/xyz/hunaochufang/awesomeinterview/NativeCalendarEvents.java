package xyz.hunaochufang.awesomeinterview;

import android.os.Handler;
import android.os.SystemClock;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.BiConsumer;

/** Foreground calendar invalidations. Lifecycle and callbacks belong to the main thread. */
final class NativeCalendarEvents {
    private static final long INITIAL_RETRY_MS = 1_000;
    private static final long MAX_RETRY_MS = 60_000;

    private final String origin;
    private final Handler handler;
    private final BiConsumer<String, String> onRevision;
    // A socket can be disconnected off the main thread, including while the reader is blocked.
    private final ExecutorService network = Executors.newCachedThreadPool();
    private volatile boolean closed;
    private Subscription active;

    NativeCalendarEvents(String origin, Handler handler, BiConsumer<String, String> onRevision) {
        this.origin = origin;
        this.handler = handler;
        this.onRevision = onRevision;
    }

    void start(String cookie) {
        if (closed || network.isShutdown()) return;
        if (active != null && active.cookie.equals(cookie)) return;
        stop();
        active = new Subscription(cookie);
        active.reconnect.run();
    }

    boolean isLive() {
        return active != null && active.live;
    }

    void stop() {
        Subscription previous = active;
        if (previous == null) return;
        active = null;
        handler.removeCallbacks(previous.reconnect);
        previous.stopped = true;
        HttpURLConnection request = previous.connection;
        if (request != null && !network.isShutdown()) {
            try {
                network.execute(request::disconnect);
            } catch (java.util.concurrent.RejectedExecutionException ignored) {
                // The pool is already closed; the socket dies with the process.
            }
        }
    }

    void close() {
        if (closed) return;
        stop();
        closed = true;
        network.shutdown();
    }

    private final class Subscription {
        final String cookie;
        final Runnable reconnect;
        volatile boolean stopped;
        volatile boolean live;
        volatile boolean authFailed;
        volatile HttpURLConnection connection;
        long retryMs = INITIAL_RETRY_MS;

        Subscription(String cookie) {
            this.cookie = cookie;
            reconnect = () -> {
                if (closed || network.isShutdown()) return;
                try {
                    network.execute(() -> read(this));
                } catch (java.util.concurrent.RejectedExecutionException ignored) {
                    // A closed pool simply stops reconnecting.
                }
            };
        }
    }

    private void read(Subscription subscription) {
        HttpURLConnection request = null;
        long connectedAt = 0;
        try {
            request = (HttpURLConnection) new URL(origin + "/api/mobile/v1/sync/events").openConnection();
            subscription.connection = request;
            if (subscription.stopped) return;
            request.setInstanceFollowRedirects(false);
            request.setConnectTimeout(8_000);
            request.setReadTimeout(45_000);
            request.setRequestProperty("Cookie", subscription.cookie);
            request.setRequestProperty("Accept", "text/event-stream");
            request.setRequestProperty("X-Awesome-Client", "android");
            int status = request.getResponseCode();
            if (status == HttpURLConnection.HTTP_UNAUTHORIZED || status == HttpURLConnection.HTTP_FORBIDDEN) {
                // The session is expired or revoked. Retrying every minute only creates a 401 storm;
                // wait for a new login to call start() with a fresh cookie.
                subscription.authFailed = true;
                return;
            }
            if (status != HttpURLConnection.HTTP_OK) return;
            String contentType = request.getContentType();
            if (contentType == null || !"text/event-stream".equalsIgnoreCase(contentType.split(";", 2)[0].trim()))
                return;
            connectedAt = SystemClock.elapsedRealtime();
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                    request.getInputStream(), StandardCharsets.UTF_8))) {
                String event = "";
                String id = "";
                String data = "";
                String line;
                while (!subscription.stopped && (line = reader.readLine()) != null) {
                    if (line.isEmpty()) {
                        if ("calendar".equals(event) && isRevision(id, data)) {
                            subscription.live = true;
                            String revision = id;
                            handler.post(() -> {
                                if (active == subscription) onRevision.accept(subscription.cookie, revision);
                            });
                        }
                        event = id = data = "";
                    } else if (line.startsWith("event:")) {
                        event = line.substring(6).trim();
                    } else if (line.startsWith("id:")) {
                        id = line.substring(3).trim();
                    } else if (line.startsWith("data:")) {
                        data = line.substring(5).trim();
                    }
                }
            }
        } catch (IOException ignored) {
            // Regular calendar synchronization still works while notifications reconnect.
        } finally {
            subscription.live = false;
            if (request != null) request.disconnect();
            subscription.connection = null;
            boolean sustained = connectedAt != 0 && SystemClock.elapsedRealtime() - connectedAt >= 10_000;
            handler.post(() -> {
                if (active != subscription) return;
                if (subscription.authFailed) {
                    active = null;
                    return;
                }
                if (sustained) subscription.retryMs = INITIAL_RETRY_MS;
                handler.postDelayed(subscription.reconnect, subscription.retryMs);
                subscription.retryMs = Math.min(MAX_RETRY_MS, subscription.retryMs * 2);
            });
        }
    }

    private static boolean isRevision(String id, String data) {
        if (!id.matches("[0-9]{1,20}") || data.isEmpty()) return false;
        try {
            return id.equals(new JSONObject(data).optString("revision"));
        } catch (JSONException ignored) {
            return false;
        }
    }
}
