package xyz.hunaochufang.awesomeinterview;

import org.json.JSONObject;
import java.time.OffsetDateTime;

/** Deadline highlighting is presentation-only and never changes the saved priority. */
final class CalendarPriority {
    private static final long[] LIMITS = {72 * 3600L, 24 * 3600L, 6 * 3600L, 3600L};
    private static final int[] FILLS = {0xfffff7e7, 0xfffff0d5, 0xfffce4dc, 0xfffbe1e5};
    /** Remaining-time upper bounds that grant display-only priorities 21–30. */
    private static final long[] AUTO_LIMITS = {72 * 3600L, 48 * 3600L, 36 * 3600L, 24 * 3600L,
            18 * 3600L, 12 * 3600L, 6 * 3600L, 3 * 3600L, 2 * 3600L, 3600L};

    record State(int level, int effective, int deadlineFill, long nextChange) { }

    private CalendarPriority() { }

    static int deadlineFillAt(int index) { return FILLS[index]; }

    static int base(JSONObject event) {
        return clamp(event.optInt("priority", 10));
    }

    static int clamp(int priority) { return Math.min(20, Math.max(1, priority)); }

    /** Display-only priority 21–30 for a deadline, or 0 when the manual priority applies. */
    static int autoPriority(long remaining) {
        if (remaining > AUTO_LIMITS[0]) return 0;
        for (int index = AUTO_LIMITS.length - 1; index >= 0; index--)
            if (remaining <= AUTO_LIMITS[index]) return 21 + index;
        return 0;
    }

    /** Next moment the automatic priority changes, or Long.MAX_VALUE when it stays put. */
    static long nextAutoChange(long end, long remaining) {
        if (remaining > AUTO_LIMITS[0]) return end - AUTO_LIMITS[0];
        for (int index = 0; index < AUTO_LIMITS.length; index++)
            if (remaining > AUTO_LIMITS[index]) return end - AUTO_LIMITS[index];
        return Long.MAX_VALUE;
    }

    static State at(CalendarProjection.Segment segment, long now) {
        return at(segment.event, segment.endsAt.getEpochSecond(), now);
    }

    static State at(JSONObject event, long now) {
        try {
            return at(event, OffsetDateTime.parse(event.optString("end_at")).toEpochSecond(), now);
        } catch (java.time.DateTimeException invalid) {
            int manual = base(event);
            return new State(manual, manual, 0, Long.MAX_VALUE);
        }
    }

    static boolean isRepeating(JSONObject event) {
        var weekdays = event.optJSONArray("repeat_weekdays");
        return (weekdays != null && weekdays.length() > 0) || event.optString("id").contains("~");
    }

    private static State at(JSONObject event, long end, long now) {
        boolean repeated = isRepeating(event);
        boolean inactive = !event.isNull("completed_at") || !event.isNull("cancelled_at")
                || CalendarProjection.isDeleted(event);
        return at(base(event), repeated, inactive, end, now);
    }

    static State at(int base, boolean repeated, boolean inactive, long end, long now) {
        base = clamp(base);
        if (repeated || inactive) return new State(base, base, 0, Long.MAX_VALUE);
        long remaining = end - now;
        int fill = 0;
        long next = Long.MAX_VALUE;
        for (int index = 0; index < LIMITS.length; index++) {
            if (remaining > LIMITS[index]) {
                next = end - LIMITS[index];
                break;
            }
            fill = FILLS[index];
        }
        int auto = autoPriority(remaining);
        int effective = auto == 0 ? base : auto;
        long autoNext = nextAutoChange(end, remaining);
        return new State(base, effective, fill, Math.min(next, autoNext));
    }
}
