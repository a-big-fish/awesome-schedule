package xyz.hunaochufang.awesomeinterview;

/**
 * Pure routing, result classification and cooldown policy for the direct personal ASR path.
 * HTTP transport stays in {@link NativeGlmVoice}; Android preferences stay in
 * {@link NativeGlmSettings}. Only an actual upload that ends in an HTTP error, timeout or empty
 * result arms the cooldown. User cancellation, invalid/overlong input and a missing key never do.
 */
final class PersonalAsrPolicy {
    enum Kind { SUCCESS, FAILURE, CANCELLED, INVALID_INPUT }

    /** Which recognizer the next capture is allowed to use. */
    enum Route { CLOUD_DISABLED, COOLING, PERSONAL, BAIDU, LOCAL_SIGNED_OUT }

    static final int MAX_PCM_BYTES = 16_000 * 2 * 30;
    static final long COOLDOWN_MS = 30 * 60_000L;
    static final int CONNECT_TIMEOUT_MS = 1500;
    static final int READ_TIMEOUT_MS = 4500;

    record Outcome(Kind kind, String text, int status) {
        boolean success() { return kind == Kind.SUCCESS; }

        boolean triggersCooldown() { return kind == Kind.FAILURE; }

        boolean fallbackToLocal() { return kind == Kind.FAILURE || kind == Kind.INVALID_INPUT; }
    }

    private PersonalAsrPolicy() { }

    static Outcome success(String text) {
        return new Outcome(Kind.SUCCESS, text == null ? "" : text, 200);
    }

    static Outcome failure(int status) { return new Outcome(Kind.FAILURE, "", status); }

    static Outcome cancelled() { return new Outcome(Kind.CANCELLED, "", 0); }

    static Outcome invalid(int status) { return new Outcome(Kind.INVALID_INPUT, "", status); }

    /**
     * Validate everything that must be known before opening an upload. Returns {@code null} when
     * the request may proceed.
     */
    static Outcome precheck(String key, byte[] pcm, boolean cancelled) {
        if (cancelled) return cancelled();
        if (!PersonalKey.valid(key)) return invalid(400);
        if (pcm == null || pcm.length == 0 || (pcm.length & 1) != 0) return invalid(400);
        if (pcm.length > MAX_PCM_BYTES) return invalid(413);
        return null;
    }

    /** Classify a completed HTTP exchange. Cancellation always wins so a cancelled sentence stays clean. */
    static Outcome response(int httpStatus, String text, boolean cancelled) {
        if (cancelled) return cancelled();
        if (httpStatus != 200) return failure(httpStatus);
        String value = text == null ? "" : text.trim();
        if (value.isEmpty()) return failure(422);
        return success(value);
    }

    /** A request was actually attempted and failed; an exception after user cancellation still maps to cancelled. */
    static Outcome transportFailure(boolean cancelled, int status) {
        return cancelled ? cancelled() : failure(status);
    }

    static boolean cooling(long untilMillis, long nowMillis) { return untilMillis > nowMillis; }

    static long cooldownUntil(long nowMillis) { return nowMillis + COOLDOWN_MS; }

    /**
     * Decide the recognizer for a capture. A configured personal key that is cooling falls back to the
     * on-device model; updating the key clears the cooldown marker so the next capture goes direct again.
     */
    static Route route(boolean cloudAsr, boolean personalConfigured, boolean cooling, boolean signedIn) {
        if (!cloudAsr) return Route.CLOUD_DISABLED;
        if (personalConfigured) return cooling ? Route.COOLING : Route.PERSONAL;
        return signedIn ? Route.BAIDU : Route.LOCAL_SIGNED_OUT;
    }
}
