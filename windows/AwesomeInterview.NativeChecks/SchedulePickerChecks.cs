using System;
using System.Linq;
using AwesomeInterview.NativeDemo.Data;

// Pure projection behind the time picker's right-hand preview: the timeline range, the
// pointer-to-time mapping and the conflict filter. The WPF view calls these directly, so
// the checks cover the same numbers the dialog renders.
internal static class SchedulePickerChecks
{
    public static void Run(Action<bool, string> check)
    {
        var workStart = TimeSpan.FromHours(8);
        var workEnd = TimeSpan.FromHours(18);
        var day = new DateTime(2026, 12, 23);
        EventData Event(string id, string title, string start, string end) => new()
        {
            Id = id, OwnerId = "a", Type = "personal", Title = title,
            StartAt = DateTimeOffset.Parse(start),
            EndAt = DateTimeOffset.Parse(end),
            Timezone = "Asia/Shanghai"
        };
        var events = new[]
        {
            Event("morning", "合成晨会", "2026-12-23T09:00:00+08:00", "2026-12-23T10:00:00+08:00"),
            Event("meeting", "合成评审", "2026-12-23T14:00:00+08:00", "2026-12-23T15:30:00+08:00"),
            Event("call", "合成电话", "2026-12-23T14:30:00+08:00", "2026-12-23T15:00:00+08:00"),
            Event("early", "合成早班", "2026-12-23T06:30:00+08:00", "2026-12-23T07:00:00+08:00")
        };
        var slots = ScheduleAvailability.Slots(events, day, workStart, workEnd);
        check(slots.Count == 4, "preview lists every active event on the day");

        // The timeline spans the workday plus anything outside it, rounded to whole hours.
        var range = ScheduleAvailability.TimelineRange(slots, day, workStart, workEnd);
        check(range.StartHour == 6 && range.EndHour == 18,
            "timeline range covers events outside the workday");
        var emptyRange = ScheduleAvailability.TimelineRange(Array.Empty<ScheduleDaySlot>(), day, workStart, workEnd);
        check(emptyRange.StartHour == 8 && emptyRange.EndHour == 18,
            "an empty day still shows the account workday");
        var shortRange = ScheduleAvailability.TimelineRange(Array.Empty<ScheduleDaySlot>(), day,
            new TimeSpan(9, 0, 0), new TimeSpan(11, 0, 0));
        check(shortRange.EndHour - shortRange.StartHour >= 6,
            "a short workday still leaves a six-hour timeline");

        // Pointer mapping: top is the range start, bottom is the range end, five-minute snap.
        const double height = 360;
        check(ScheduleAvailability.TimelineTime(0, height, 8, 18) == new TimeSpan(8, 0, 0),
            "the top of the timeline is the range start");
        check(ScheduleAvailability.TimelineTime(height, height, 8, 18) == new TimeSpan(18, 0, 0),
            "the bottom of the timeline is the range end");
        check(ScheduleAvailability.TimelineTime(height / 2, height, 8, 18) == new TimeSpan(13, 0, 0),
            "the middle of the timeline is the middle of the range");
        check(ScheduleAvailability.TimelineTime(height * 0.25, height, 8, 18) == new TimeSpan(10, 30, 0),
            "a quarter down the timeline is a quarter through the range");
        check(ScheduleAvailability.TimelineTime(0.5, height, 8, 18) == new TimeSpan(8, 0, 0) &&
              ScheduleAvailability.TimelineTime(height * 0.25 + 0.4, height, 8, 18) == new TimeSpan(10, 30, 0),
            "pointer picks snap to five minutes");
        check(ScheduleAvailability.TimelineTime(0, 0, 8, 18) == TimeSpan.Zero &&
              ScheduleAvailability.TimelineTime(10, height, 18, 18) == TimeSpan.Zero,
            "a collapsed timeline never produces an invalid time");
        check(ScheduleAvailability.TimelineOffset(new TimeSpan(13, 0, 0), height, 8, 18) == height / 2 &&
              ScheduleAvailability.TimelineOffset(new TimeSpan(6, 0, 0), height, 8, 18) == 0 &&
              ScheduleAvailability.TimelineOffset(new TimeSpan(23, 0, 0), height, 8, 18) == height,
            "event blocks use the same mapping and clamp to the timeline");
        check(ScheduleAvailability.TimelineOffset(new TimeSpan(10, 30, 0), height, 8, 18) ==
              ScheduleAvailability.TimelineOffset(ScheduleAvailability.TimelineTime(height * 0.25, height, 8, 18), height, 8, 18),
            "a pointer pick and its block position agree");

        // Conflict filter: applies to the list and the timeline, never in date-only mode.
        var window = ScheduleAvailability.Window(day, new TimeSpan(14, 15, 0), true, false, workStart, workEnd);
        var conflicts = ScheduleAvailability.Visible(slots, window.Start, window.End, conflictsOnly: true, dateOnly: false);
        check(conflicts.Count == 1 && conflicts[0].Item.Id == "meeting",
            "the conflict filter keeps only overlapping events");
        var overlapWindow = ScheduleAvailability.Window(day, new TimeSpan(14, 30, 0), false, false, workStart, workEnd);
        var overlapping = ScheduleAvailability.Visible(slots, overlapWindow.Start, overlapWindow.End, conflictsOnly: true, dateOnly: false);
        check(overlapping.Count == 2 && overlapping.All(slot => slot.Item.Id is "meeting" or "call"),
            "overlapping events all count as conflicts");
        var all = ScheduleAvailability.Visible(slots, window.Start, window.End, conflictsOnly: false, dateOnly: false);
        check(all.Count == 4, "the unfiltered preview keeps every event");
        check(ScheduleAvailability.Visible(slots, window.Start, window.End, conflictsOnly: true, dateOnly: true).Count == 4,
            "a date-only pick ignores the conflict filter");
        var freeWindow = ScheduleAvailability.Window(day, new TimeSpan(12, 0, 0), false, false, workStart, workEnd);
        check(ScheduleAvailability.Visible(slots, freeWindow.Start, freeWindow.End, conflictsOnly: true, dateOnly: false).Count == 0,
            "a free slot has no conflicting events to list");
        check(!ScheduleAvailability.Conflicts(slots.First(slot => slot.Item.Id == "morning"), window.Start, window.End),
            "events outside the chosen window are not conflicts");
    }
}
