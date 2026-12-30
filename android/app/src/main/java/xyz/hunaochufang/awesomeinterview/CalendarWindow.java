package xyz.hunaochufang.awesomeinterview;

import java.time.LocalDate;
import java.time.DayOfWeek;
import java.time.temporal.TemporalAdjusters;

/** Pure paging rules for the week view: three days by default, seven after pinch-out. */
final class CalendarWindow {
    static final int DEFAULT_WEEK_DAYS = 3;
    static final int FULL_WEEK_DAYS = 7;

    private CalendarWindow() { }

    /** The default three days shown for a selected date; the selected date is always first. */
    static LocalDate[] week(LocalDate selected) {
        return week(selected, DEFAULT_WEEK_DAYS);
    }

    /** Three days start at the selected date; seven days keep the original Sunday-first week. */
    static LocalDate[] week(LocalDate selected, int span) {
        if (span == FULL_WEEK_DAYS) {
            LocalDate sunday = selected.with(TemporalAdjusters.previousOrSame(DayOfWeek.SUNDAY));
            LocalDate[] days = new LocalDate[FULL_WEEK_DAYS];
            for (int i = 0; i < days.length; i++) days[i] = sunday.plusDays(i);
            return days;
        }
        return new LocalDate[]{selected, selected.plusDays(1), selected.plusDays(2)};
    }

    /** Moves the window by whole pages: three days, or a full week. */
    static LocalDate moveWeek(LocalDate selected, int direction) {
        return moveWeek(selected, direction, DEFAULT_WEEK_DAYS);
    }

    static LocalDate moveWeek(LocalDate selected, int direction, int span) {
        return selected.plusDays((long) direction * (span == FULL_WEEK_DAYS ? FULL_WEEK_DAYS : DEFAULT_WEEK_DAYS));
    }

    /** True when the date falls inside the current three-day or seven-day window. */
    static boolean contains(LocalDate selected, LocalDate day) {
        return contains(selected, day, DEFAULT_WEEK_DAYS);
    }

    static boolean contains(LocalDate selected, LocalDate day, int span) {
        LocalDate[] days = week(selected, span);
        return !day.isBefore(days[0]) && day.isBefore(days[0].plusDays(days.length));
    }
}
