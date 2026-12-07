package xyz.hunaochufang.awesomeinterview;

import org.json.JSONObject;

/** The persisted priority is the base; a deadline boost only affects local presentation. */
final class CalendarPriority {
    private static final int[] LIMITS = {6 * 3600, 24 * 3600, 3 * 86400, 7 * 86400};
    private static final int[] BOOSTS = {0, 4, 2, 1};

    record State(int level, boolean urgent, long nextChange) { }

    private CalendarPriority() { }

    static int base(JSONObject event) {
        int priority = event.optInt("priority", 10);
        return clamp(priority);
    }

    static int clamp(int priority) { return Math.min(20, Math.max(1, priority)); }

    static State at(CalendarProjection.Segment segment, long now) {
        JSONObject event = segment.event;
        return at(base(event), segment.before || segment.after || segment.durationSeconds() >= 86400,
                !event.isNull("completed_at") || !event.isNull("cancelled_at"),
                segment.endsAt.getEpochSecond(), now);
    }

    static State at(int base, boolean spansDays, boolean inactive, long end, long now) {
        base = clamp(base);
        long remaining = end - now;
        if (!spansDays || inactive || remaining <= 0)
            return new State(base, false, Long.MAX_VALUE);
        if (remaining <= LIMITS[0]) return new State(20, true, end);
        int level = base;
        long next = end - LIMITS[0];
        for (int i = LIMITS.length - 1; i > 0; i--) {
            int boosted = clamp(base + BOOSTS[i]);
            if (remaining <= LIMITS[i]) level = boosted;
            else if (boosted > level && next == end - LIMITS[0]) {
                next = end - LIMITS[i];
            }
        }
        return new State(level, false, next);
    }
}
