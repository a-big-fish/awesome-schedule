package xyz.hunaochufang.awesomeinterview;

import org.json.JSONObject;

/** The persisted priority is the base; a deadline boost only affects local presentation. */
final class CalendarPriority {
    private static final int[] LIMITS = {6 * 3600, 24 * 3600, 3 * 86400, 7 * 86400};
    private static final int[] BOOSTS = {6, 4, 2, 1};

    record State(int level, long nextChange) { }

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
        if (!spansDays || inactive || remaining <= 0 || base == 20)
            return new State(base, Long.MAX_VALUE);
        for (int i = 0; i < LIMITS.length; i++) {
            if (remaining > LIMITS[i]) continue;
            int level = clamp(base + BOOSTS[i]);
            long next = end;
            for (int closer = i - 1; closer >= 0; closer--) {
                if (clamp(base + BOOSTS[closer]) > level) {
                    next = end - LIMITS[closer];
                    break;
                }
            }
            return new State(level, next);
        }
        return new State(base, end - LIMITS[LIMITS.length - 1]);
    }
}
