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

    public static int FreeMinutes(IEnumerable<ScheduleDaySlot> slots, DateTime start, DateTime end)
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
