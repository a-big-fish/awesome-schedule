using System;
using AwesomeInterview.NativeDemo.Data;

// Pure logic behind dragging the selected time band in the picker: the five-minute snap,
// the minimum band length, the timeline/day bounds and the range the editor applies.
internal static class ScheduleBandDragChecks
{
    public static void Run(Action<bool, string> check)
    {
        var day = new DateTime(2026, 12, 23);
        var start = new DateTime(2026, 12, 23, 14, 0, 0);
        var end = new DateTime(2026, 12, 23, 15, 0, 0);

        // The choice keeps the old Value/DateOnly contract and adds an optional range.
        var plain = new ScheduleTimeChoice(start, false);
        check(plain.Value == start && !plain.DateOnly && plain.RangeStart == null && plain.RangeEnd == null,
            "a time choice without a range keeps the original value and date-only contract");
        var ranged = new ScheduleTimeChoice(start, false, start, end);
        check(ranged.Value == start && !ranged.DateOnly && ranged.RangeStart == start && ranged.RangeEnd == end,
            "a time choice carries the selected band's start and end");
        check(new ScheduleTimeChoice(start, true, start, end).DateOnly,
            "a date-only choice can still carry a range without changing its flag");

        // The editor's pure range projection: no range stays null, a normal range keeps its
        // dates, and a repeat task maps both edges onto the series start day.
        check(ScheduleTime.Range(plain, false, day) == null,
            "a choice without a range leaves the editor's existing start/end logic in charge");
        check(ScheduleTime.Range(ranged, false, day) == (start, end),
            "a normal range keeps the band's own dates");
        var seriesDay = new DateTime(2026, 12, 21);
        var repeatRange = ScheduleTime.Range(ranged, true, seriesDay);
        check(repeatRange == (new DateTime(2026, 12, 21, 14, 0, 0), new DateTime(2026, 12, 21, 15, 0, 0)),
            "a repeat task maps both band edges onto the series start day");
        var crossDay = new ScheduleTimeChoice(start, false,
            new DateTime(2026, 12, 23, 23, 30, 0), new DateTime(2026, 12, 24, 0, 30, 0));
        check(ScheduleTime.Range(crossDay, false, day) ==
              (new DateTime(2026, 12, 23, 23, 30, 0), new DateTime(2026, 12, 24, 0, 30, 0)),
            "a cross-midnight band keeps both dates when it is not a repeat task");

        // Snap grid: the same five minutes the timeline uses.
        check(ScheduleAvailability.SnapTime(new TimeSpan(14, 7, 0)) == new TimeSpan(14, 5, 0) &&
              ScheduleAvailability.SnapTime(new TimeSpan(14, 8, 0)) == new TimeSpan(14, 10, 0) &&
              ScheduleAvailability.SnapTime(new TimeSpan(14, 2, 30)) == new TimeSpan(14, 5, 0),
            "band drags snap to five minutes");
        check(ScheduleAvailability.SnapTime(new TimeSpan(24, 0, 0)) == new TimeSpan(23, 59, 0) &&
              ScheduleAvailability.SnapTime(new TimeSpan(-1, 0, 0)) == TimeSpan.Zero,
            "snapping keeps a time inside the day");
        check(ScheduleAvailability.TimelineTime(0, 360, 8, 18) == new TimeSpan(8, 0, 0) &&
              ScheduleAvailability.TimelineTime(360, 360, 8, 18) == new TimeSpan(18, 0, 0) &&
              ScheduleAvailability.TimelineTime(180, 360, 8, 18) == new TimeSpan(13, 0, 0),
            "the timeline pointer mapping still agrees with the snap helper");

        // Top edge moves the start and leaves the end alone; bottom edge moves the end.
        var top = ScheduleAvailability.DragBand(day, start, end, topEdge: true, new TimeSpan(13, 0, 0), 8, 18);
        check(top == (new DateTime(2026, 12, 23, 13, 0, 0), end),
            "dragging the top edge moves the start and keeps the end");
        var bottom = ScheduleAvailability.DragBand(day, start, end, topEdge: false, new TimeSpan(16, 0, 0), 8, 18);
        check(bottom == (start, new DateTime(2026, 12, 23, 16, 0, 0)),
            "dragging the bottom edge moves the end and keeps the start");
        var snappedTop = ScheduleAvailability.DragBand(day, start, end, topEdge: true, new TimeSpan(13, 7, 0), 8, 18);
        check(snappedTop.Start == new DateTime(2026, 12, 23, 13, 5, 0),
            "a dragged top edge snaps to five minutes");
        var snappedBottom = ScheduleAvailability.DragBand(day, start, end, topEdge: false, new TimeSpan(16, 8, 0), 8, 18);
        check(snappedBottom.End == new DateTime(2026, 12, 23, 16, 10, 0),
            "a dragged bottom edge snaps to five minutes");

        // Minimum band length: the dragged edge stops MinBandMinutes away from the other.
        var minTop = ScheduleAvailability.DragBand(day, start, end, topEdge: true, new TimeSpan(14, 55, 0), 8, 18);
        check(minTop == (new DateTime(2026, 12, 23, 14, 45, 0), end),
            "the top edge stops fifteen minutes before the end");
        var minBottom = ScheduleAvailability.DragBand(day, start, end, topEdge: false, new TimeSpan(14, 5, 0), 8, 18);
        check(minBottom == (start, new DateTime(2026, 12, 23, 14, 15, 0)),
            "the bottom edge stops fifteen minutes after the start");
        var minTopPastEnd = ScheduleAvailability.DragBand(day, start, end, topEdge: true, new TimeSpan(17, 0, 0), 8, 18);
        check(minTopPastEnd == (new DateTime(2026, 12, 23, 14, 45, 0), end),
            "dragging the top edge past the end clamps to the minimum band");
        var minBottomBeforeStart = ScheduleAvailability.DragBand(day, start, end, topEdge: false, new TimeSpan(9, 0, 0), 8, 18);
        check(minBottomBeforeStart == (start, new DateTime(2026, 12, 23, 14, 15, 0)),
            "dragging the bottom edge before the start clamps to the minimum band");

        // Timeline bounds: the moved edge stays inside the visible timeline range.
        var topBeforeRange = ScheduleAvailability.DragBand(day, start, end, topEdge: true, new TimeSpan(7, 0, 0), 8, 18);
        check(topBeforeRange == (new DateTime(2026, 12, 23, 8, 0, 0), end),
            "the top edge cannot leave the timeline range");
        var bottomAfterRange = ScheduleAvailability.DragBand(day, start, end, topEdge: false, new TimeSpan(19, 0, 0), 8, 18);
        check(bottomAfterRange == (start, new DateTime(2026, 12, 23, 18, 0, 0)),
            "the bottom edge cannot leave the timeline range");

        // Day bounds: a full-day timeline still keeps the band inside the selected day.
        var lateStart = new DateTime(2026, 12, 23, 22, 0, 0);
        var lateEnd = new DateTime(2026, 12, 23, 23, 0, 0);
        var lateBottom = ScheduleAvailability.DragBand(day, lateStart, lateEnd, topEdge: false, new TimeSpan(23, 59, 0), 0, 24);
        check(lateBottom == (lateStart, new DateTime(2026, 12, 23, 23, 59, 0)),
            "a full-day timeline keeps the bottom edge inside the day");
        var earlyTop = ScheduleAvailability.DragBand(day, lateStart, lateEnd, topEdge: true, new TimeSpan(0, 0, 0), 0, 24);
        check(earlyTop == (new DateTime(2026, 12, 23, 0, 0, 0), lateEnd),
            "a full-day timeline keeps the top edge inside the day");

        // Defensive guards: an invalid or off-timeline band is returned unchanged.
        var invalid = ScheduleAvailability.DragBand(day, end, start, topEdge: true, new TimeSpan(13, 0, 0), 8, 18);
        check(invalid == (end, start), "an invalid band is left unchanged");
        var offTimeline = ScheduleAvailability.DragBand(day, new DateTime(2026, 12, 23, 6, 0, 0),
            new DateTime(2026, 12, 23, 7, 0, 0), topEdge: true, new TimeSpan(13, 0, 0), 8, 18);
        check(offTimeline == (new DateTime(2026, 12, 23, 6, 0, 0), new DateTime(2026, 12, 23, 7, 0, 0)),
            "a band outside the timeline is left unchanged");
        var collapsedRange = ScheduleAvailability.DragBand(day, start, end, topEdge: true, new TimeSpan(13, 0, 0), 18, 18);
        check(collapsedRange == (start, end),
            "a collapsed timeline range leaves an off-range band unchanged");
    }
}
