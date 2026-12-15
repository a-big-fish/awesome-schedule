package xyz.hunaochufang.awesomeinterview;

import java.util.Arrays;

/**
 * Host regression test for the direct personal ASR classification and cooldown policy (#13).
 * Compile with PersonalAsrPolicy.java and PersonalKey.java.
 */
public final class PersonalAsrPolicyTest {
    private static final String KEY = "synthetic-personal-key";
    private static final byte[] ONE_SECOND = new byte[16_000 * 2];

    public static void main(String[] args) {
        keyValidation();
        prechecksNeverCoolDown();
        responsesClassifyFailures();
        cancellationWins();
        cooldownWindow();
        routingBlocksSubsequentSentences();
        System.out.println("PASS: 48 personal ASR classification, cooldown and routing checks");
    }

    private static void keyValidation() {
        check(PersonalKey.valid(KEY), "regular key is valid");
        check(!PersonalKey.valid(null), "null key is invalid");
        check(!PersonalKey.valid(""), "empty key is invalid");
        check(!PersonalKey.valid("has space"), "space is invalid");
        check(!PersonalKey.valid("中文key"), "non-ASCII key is invalid");
        check(PersonalKey.valid("!".repeat(512)), "512 printable ASCII characters are valid");
        check(!PersonalKey.valid("!".repeat(513)), "513 characters are invalid");
    }

    private static void prechecksNeverCoolDown() {
        PersonalAsrPolicy.Outcome cancelled = PersonalAsrPolicy.precheck(KEY, ONE_SECOND, true);
        check(cancelled.kind() == PersonalAsrPolicy.Kind.CANCELLED, "cancelled before upload is CANCELLED");
        check(!cancelled.triggersCooldown(), "cancellation does not arm the cooldown");

        PersonalAsrPolicy.Outcome badKey = PersonalAsrPolicy.precheck("bad key", ONE_SECOND, false);
        check(badKey.kind() == PersonalAsrPolicy.Kind.INVALID_INPUT, "invalid key is INVALID_INPUT");
        check(!badKey.triggersCooldown(), "invalid key does not arm the cooldown");
        check(badKey.fallbackToLocal(), "invalid key still falls back locally");

        check(PersonalAsrPolicy.precheck(KEY, null, false).kind() == PersonalAsrPolicy.Kind.INVALID_INPUT,
                "null PCM is INVALID_INPUT");
        check(PersonalAsrPolicy.precheck(KEY, new byte[0], false).kind() == PersonalAsrPolicy.Kind.INVALID_INPUT,
                "empty PCM is INVALID_INPUT");
        check(PersonalAsrPolicy.precheck(KEY, new byte[3], false).kind() == PersonalAsrPolicy.Kind.INVALID_INPUT,
                "odd PCM is INVALID_INPUT");
        check(PersonalAsrPolicy.precheck(KEY, new byte[PersonalAsrPolicy.MAX_PCM_BYTES], false) == null,
                "30 second PCM may upload");
        PersonalAsrPolicy.Outcome tooLong = PersonalAsrPolicy.precheck(
                KEY, new byte[PersonalAsrPolicy.MAX_PCM_BYTES + 2], false);
        check(tooLong.kind() == PersonalAsrPolicy.Kind.INVALID_INPUT, "over-30-second PCM is INVALID_INPUT");
        check(!tooLong.triggersCooldown(), "overlong PCM does not arm the cooldown");
    }

    private static void responsesClassifyFailures() {
        PersonalAsrPolicy.Outcome ok = PersonalAsrPolicy.response(200, "  明天上午九点讨论香蕉  ", false);
        check(ok.kind() == PersonalAsrPolicy.Kind.SUCCESS && "明天上午九点讨论香蕉".equals(ok.text()),
                "HTTP 200 with text is SUCCESS and trimmed");
        check(!ok.triggersCooldown(), "success never arms the cooldown");

        PersonalAsrPolicy.Outcome empty = PersonalAsrPolicy.response(200, "   ", false);
        check(empty.kind() == PersonalAsrPolicy.Kind.FAILURE && empty.status() == 422,
                "empty text is a failure (422)");
        check(empty.triggersCooldown(), "empty result arms the cooldown");
        check(empty.fallbackToLocal(), "empty result falls back locally");

        for (int status : new int[]{301, 400, 401, 429, 500, 503}) {
            PersonalAsrPolicy.Outcome failed = PersonalAsrPolicy.response(status, "", false);
            check(failed.kind() == PersonalAsrPolicy.Kind.FAILURE && failed.status() == status,
                    "HTTP " + status + " is a failure");
            check(failed.triggersCooldown(), "HTTP " + status + " arms the cooldown");
        }

        PersonalAsrPolicy.Outcome timeout = PersonalAsrPolicy.transportFailure(false, 408);
        check(timeout.kind() == PersonalAsrPolicy.Kind.FAILURE && timeout.status() == 408,
                "timeout is a failure (408)");
        check(timeout.triggersCooldown(), "timeout arms the cooldown");
        PersonalAsrPolicy.Outcome io = PersonalAsrPolicy.transportFailure(false, 0);
        check(io.triggersCooldown(), "transport exception after an attempted upload arms the cooldown");
    }

    private static void cancellationWins() {
        PersonalAsrPolicy.Outcome cancelled = PersonalAsrPolicy.response(503, "", true);
        check(cancelled.kind() == PersonalAsrPolicy.Kind.CANCELLED, "cancelled response is CANCELLED");
        check(!cancelled.triggersCooldown(), "cancelled response does not arm the cooldown");
        PersonalAsrPolicy.Outcome cancelledTransport = PersonalAsrPolicy.transportFailure(true, 408);
        check(cancelledTransport.kind() == PersonalAsrPolicy.Kind.CANCELLED,
                "cancelled transport failure is CANCELLED");
        check(!cancelledTransport.triggersCooldown(), "cancelled transport failure does not arm the cooldown");
    }

    private static void cooldownWindow() {
        long now = 1_800_000_000_000L;
        long until = PersonalAsrPolicy.cooldownUntil(now);
        check(until - now == 30 * 60_000L, "cooldown is exactly 30 minutes");
        check(PersonalAsrPolicy.cooling(until, now), "immediately after failure is cooling");
        check(PersonalAsrPolicy.cooling(until, now + 29 * 60_000L), "29 minutes later is still cooling");
        check(PersonalAsrPolicy.cooling(until, until - 1), "one millisecond before expiry is cooling");
        check(!PersonalAsrPolicy.cooling(until, until), "at expiry the cooldown is over");
        check(!PersonalAsrPolicy.cooling(0L, now), "an unset marker is not cooling");
    }

    private static void routingBlocksSubsequentSentences() {
        check(PersonalAsrPolicy.route(false, true, false, true) == PersonalAsrPolicy.Route.CLOUD_DISABLED,
                "cloud ASR off forces local");
        check(PersonalAsrPolicy.route(true, true, false, true) == PersonalAsrPolicy.Route.PERSONAL,
                "configured personal key without cooldown goes direct");
        check(PersonalAsrPolicy.route(true, false, false, true) == PersonalAsrPolicy.Route.BAIDU,
                "without a personal key a signed-in capture uses the shared route");
        check(PersonalAsrPolicy.route(true, false, false, false) == PersonalAsrPolicy.Route.LOCAL_SIGNED_OUT,
                "without a session the capture stays local");
        check(PersonalAsrPolicy.route(true, true, true, true) == PersonalAsrPolicy.Route.COOLING,
                "a cooling personal key is blocked from the next sentence");

        // Simulated sequence: request 1 fails -> cooldown armed -> request 2 must not go direct.
        PersonalAsrPolicy.Outcome first = PersonalAsrPolicy.response(503, "", false);
        boolean cooling = first.triggersCooldown();
        PersonalAsrPolicy.Route second = PersonalAsrPolicy.route(true, true, cooling, true);
        check(second == PersonalAsrPolicy.Route.COOLING, "subsequent sentence is intercepted by the cooldown");

        // Cancelling/invalidating the next capture must not extend the cooldown or change routing.
        PersonalAsrPolicy.Outcome cancelled = PersonalAsrPolicy.precheck(KEY, ONE_SECOND, true);
        check(!cancelled.triggersCooldown(), "cancelled capture leaves the cooldown state unchanged");
        check(PersonalAsrPolicy.route(true, true, cooling, true) == PersonalAsrPolicy.Route.COOLING,
                "still cooling after a cancelled capture");

        // Updating the key clears the marker; an expired window also restores direct routing.
        check(PersonalAsrPolicy.route(true, true, false, true) == PersonalAsrPolicy.Route.PERSONAL,
                "clearing the cooldown after a key update restores direct routing");
        long now = 1_800_000_000_000L;
        long until = PersonalAsrPolicy.cooldownUntil(now);
        boolean expired = PersonalAsrPolicy.cooling(until, until + 1);
        check(!expired && PersonalAsrPolicy.route(true, true, expired, true) == PersonalAsrPolicy.Route.PERSONAL,
                "an expired cooldown restores direct routing");
    }

    private static void check(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }
}
