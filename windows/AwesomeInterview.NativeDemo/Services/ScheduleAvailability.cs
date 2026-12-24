using System;
using System.Collections.Generic;
using System.Linq;

namespace AwesomeInterview.NativeDemo.Data;

public sealed record ScheduleDaySlot(EventData Item, DateTime Start, DateTime End);

// Shared by the time picker's right-hand preview and NativeChecks. Deleted series are
// hidden here; the today page asks CalendarProjection for them explicitly when it keeps
// completed history.
public static class ScheduleAvailability
{
    // The timeline snaps pointer picks to five minutes, matching the picker's time boxes.
    public const int TimelineSnapMinutes = 5;

    public static IReadOnlyList<ScheduleDaySlot> Slots(IEnumerable<EventData> events, DateTime day,
        TimeSpan workStart, TimeSpan workEnd)
    {
        day = day.Date;
        var slots = new List<ScheduleDaySlot>();
        foreach (var item in CalendarProjection.EventsForDay(events, day, workStart, workEnd))
        {
            if (CalendarProjection.Segment(item, day, workStart, workEnd) is not { } segment) continue;
            slots.Add(new ScheduleDaySlot(item, segment.Start, segment.End));
        }
        return slots.OrderBy(slot => slot.Start).ThenBy(slot => slot.Item.Id, StringComparer.Ordinal).ToList();
    }

    // A start picker reserves the default one hour after the chosen time; an end picker
    // reserves the hour before it. Date-only picks cover the account workday.
    public static (DateTime Start, DateTime End) Window(DateTime day, TimeSpan time, bool end, bool dateOnly,
        TimeSpan workStart, TimeSpan workEnd)
    {
        day = day.Date;
        if (dateOnly) return (day + workStart, day + workEnd);
        var at = day + time;
        return end ? (at.AddHours(-1), at) : (at, at.AddHours(1));
    }

    public static bool Conflicts(ScheduleDaySlot slot, DateTime start, DateTime end) =>
        slot.Item.CancelledAt == null && slot.Start < end && slot.End > start;

    // The right-hand list and timeline show every event on the day unless the user asks
    // for conflicts only. Date-only picks never filter: the whole workday is the window.
    public static IReadOnlyList<ScheduleDaySlot> Visible(IReadOnlyList<ScheduleDaySlot> slots,
        DateTime windowStart, DateTime windowEnd, bool conflictsOnly, bool dateOnly)
    {
        if (dateOnly || !conflictsOnly) return slots;
        return slots.Where(slot => Conflicts(slot, windowStart, windowEnd)).ToList();
    }

    // The timeline covers the account workday plus any event outside it, rounded to whole
    // hours and at least six hours tall so an empty day still reads as a day.
    public static (double StartHour, double EndHour) TimelineRange(IReadOnlyList<ScheduleDaySlot> slots,
        DateTime day, TimeSpan workStart, TimeSpan workEnd)
    {
        day = day.Date;
        double start = workStart.TotalHours;
        double end = workEnd.TotalHours;
        foreach (var slot in slots)
        {
            start = Math.Min(start, (slot.Start - day).TotalHours);
            end = Math.Max(end, (slot.End - day).TotalHours);
        }
        start = Math.Max(0, Math.Floor(start));
        end = Math.Min(24, Math.Ceiling(end));
        if (end - start < 6) end = Math.Min(24, start + 6);
        if (end <= start) end = Math.Min(24, start + 1);
        return (start, end);
    }

    // Maps a vertical offset inside the timeline to a snapped clock time. The picker uses
    // this for click and drag selection so the pointer and the time boxes cannot disagree.
    public static TimeSpan TimelineTime(double y, double height, double startHour, double endHour,
        int snapMinutes = TimelineSnapMinutes)
    {
        if (height <= 0 || endHour <= startHour) return TimeSpan.Zero;
        double fraction = Math.Clamp(y / height, 0, 1);
        double minutes = (startHour + fraction * (endHour - startHour)) * 60;
        int snap = Math.Max(1, snapMinutes);
        int snapped = (int)Math.Round(minutes / snap, MidpointRounding.AwayFromZero) * snap;
        snapped = Math.Clamp(snapped, 0, 24 * 60 - 1);
        return new TimeSpan(snapped / 60, snapped % 60, 0);
    }

    // Inverse of TimelineTime: where a clock time sits inside the timeline.
    public static double TimelineOffset(TimeSpan time, double height, double startHour, double endHour)
    {
        if (height <= 0 || endHour <= startHour) return 0;
        double fraction = Math.Clamp((time.TotalHours - startHour) / (endHour - startHour), 0, 1);
        return fraction * height;
    }

    public static int FreeMinutes(IReadOnlyList<ScheduleDaySlot> slots, DateTime start, DateTime end)
    {
        if (end <= start) return 0;
        int busy = 0;
        DateTime? cursor = null;
        foreach (var span in slots.Where(slot => slot.Item.CancelledAt == null)
                     .Select(slot => (Start: slot.Start > start ? slot.Start : start, End: slot.End < end ? slot.End : end))
                     .Where(span => span.End > span.Start)
                     .OrderBy(span => span.Start))
        {
            if (cursor == null || span.Start >= cursor)
            {
                busy += (int)(span.End - span.Start).TotalMinutes;
                cursor = span.End;
            }
            else if (span.End > cursor)
            {
                busy += (int)(span.End - cursor.Value).TotalMinutes;
                cursor = span.End;
            }
        }
        return Math.Max(0, (int)(end - start).TotalMinutes - busy);
    }
}
