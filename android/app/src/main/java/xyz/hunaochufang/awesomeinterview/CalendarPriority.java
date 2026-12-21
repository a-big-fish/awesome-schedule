package xyz.hunaochufang.awesomeinterview;

import org.json.JSONObject;
import java.time.OffsetDateTime;

/** Deadline highlighting is presentation-only and never changes the saved priority. */
final class CalendarPriority {
    private static final long[] LIMITS = {72 * 3600L, 24 * 3600L, 6 * 3600L, 3600L};
    private static final int[] FILLS = {0xfffff7e7, 0xfffff0d5, 0xfffce4dc, 0xfffbe1e5};

    record State(int level, int deadlineFill, long nextChange) { }

    private CalendarPriority() { }

    static int deadlineFillAt(int index) { return FILLS[index]; }

    static int base(JSONObject event) {
        return clamp(event.optInt("priority", 10));
    }

    static int clamp(int priority) { return Math.min(20, Math.max(1, priority)); }

    static State at(CalendarProjection.Segment segment, long now) {
        return at(segment.event, segment.endsAt.getEpochSecond(), now);
    }

    static State at(JSONObject event, long now) {
        try {
            return at(event, OffsetDateTime.parse(event.optString("end_at")).toEpochSecond(), now);
        } catch (java.time.DateTimeException invalid) {
            return new State(base(event), 0, Long.MAX_VALUE);
        }
    }

    static boolean isRepeating(JSONObject event) {
        var weekdays = event.optJSONArray("repeat_weekdays");
        return (weekdays != null && weekdays.length() > 0) || event.optString("id").contains("~");
    }

    private static State at(JSONObject event, long end, long now) {
        boolean repeated = isRepeating(event);
        boolean inactive = !event.isNull("completed_at") || !event.isNull("cancelled_at");
        return at(base(event), repeated, inactive, end, now);
    }

    static State at(int base, boolean repeated, boolean inactive, long end, long now) {
        base = clamp(base);
        if (repeated || inactive) return new State(base, 0, Long.MAX_VALUE);
        long remaining = end - now;
        int fill = 0;
        for (int index = 0; index < LIMITS.length; index++) {
            if (remaining > LIMITS[index])
                return new State(base, fill, end - LIMITS[index]);
            fill = FILLS[index];
        }
        return new State(base, fill, Long.MAX_VALUE);
    }
}
