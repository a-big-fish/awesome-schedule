package xyz.hunaochufang.awesomeinterview;

/** Pure rules for the day-view drag-to-create selection box. */
final class CalendarDraft {
    static final int SNAP = 15;
    static final int MIN = 30;
    static final int DEFAULT = 60;

    private CalendarDraft() { }

    /** Snaps a raw minute to the nearest step and keeps the selection inside the day. */
    static int snap(int minute, int step) {
        int snapped = Math.round(minute / (float) step) * step;
        return Math.max(0, Math.min(1440 - MIN, snapped));
    }

    /** Default one-hour selection starting at the tapped minute. */
    static int[] initial(int minute) {
        int start = snap(minute, SNAP);
        return new int[]{start, Math.min(1440, start + DEFAULT)};
    }

    /** Moves the start handle; the end stays fixed and the minimum duration is kept. */
    static int moveStart(int baseStart, int delta, int end) {
        return Math.max(0, Math.min(end - MIN, baseStart + delta));
    }

    /** Moves the end handle; the start stays fixed and the minimum duration is kept. */
    static int moveEnd(int baseEnd, int delta, int start) {
        return Math.max(start + MIN, Math.min(1440, baseEnd + delta));
    }

    /** Snaps a vertical drag distance in minutes to the selection step. */
    static int delta(int minutes) {
        return Math.round(minutes / (float) SNAP) * SNAP;
    }
}
