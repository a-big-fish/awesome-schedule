package xyz.hunaochufang.awesomeinterview;

import java.time.LocalTime;
import java.time.ZonedDateTime;

/**
 * Wall-clock rule behind the event editor's "仅工作时间显示" switch.
 *
 * <p>Both the start and the end time-of-day are compared in
 * {@link CalendarProjection#DISPLAY_ZONE}, the zone where the calendar clips workday-only
 * events. A time is outside when it is strictly before the workday start or strictly after the
 * workday end, so boundary equality stays inside and a cross-midnight range is outside when
 * either of its two wall times is outside (for example 23:00 or next-day 00:30).</p>
 */
final class WorkdayWindow {
    private WorkdayWindow() { }

    static boolean outside(LocalTime time, LocalTime workdayStart, LocalTime workdayEnd) {
        return time.isBefore(workdayStart) || time.isAfter(workdayEnd);
    }

    /**
     * True when the editor should uncheck workday-only. All-day and date-only forms keep their
     * existing behavior because their bounds come from the workday itself, not a picked clock
     * time; the caller only asks for active time edits or newly interpreted/parsed forms.
     */
    static boolean shouldClear(boolean workdayOnly, boolean allDay, boolean dateOnly,
                               ZonedDateTime start, ZonedDateTime end,
                               LocalTime workdayStart, LocalTime workdayEnd) {
        if (!workdayOnly || allDay || dateOnly || start == null || end == null
                || workdayStart == null || workdayEnd == null) return false;
        LocalTime startTime = start.withZoneSameInstant(CalendarProjection.DISPLAY_ZONE).toLocalTime();
        LocalTime endTime = end.withZoneSameInstant(CalendarProjection.DISPLAY_ZONE).toLocalTime();
        return outside(startTime, workdayStart, workdayEnd) || outside(endTime, workdayStart, workdayEnd);
    }
}
