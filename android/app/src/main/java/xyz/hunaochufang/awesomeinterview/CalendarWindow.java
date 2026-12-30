package xyz.hunaochufang.awesomeinterview;

import java.time.LocalDate;

/** Pure paging rules for the three-day week view. */
final class CalendarWindow {
    static final int WEEK_DAYS = 3;

    private CalendarWindow() { }

    /** The three days shown for a selected date; the selected date is always first. */
    static LocalDate[] week(LocalDate selected) {
        return new LocalDate[]{selected, selected.plusDays(1), selected.plusDays(2)};
    }

    /** Moves the three-day window by whole pages. */
    static LocalDate moveWeek(LocalDate selected, int direction) {
        return selected.plusDays((long) direction * WEEK_DAYS);
    }

    /** True when the date falls inside the three-day window. */
    static boolean contains(LocalDate selected, LocalDate day) {
        return !day.isBefore(selected) && day.isBefore(selected.plusDays(WEEK_DAYS));
    }
}
