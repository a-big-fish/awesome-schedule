using System;
using System.Collections.Generic;
using System.Linq;

namespace AwesomeInterview.NativeDemo.Data;

public sealed record InterviewGroups(
    IReadOnlyList<EventData> Upcoming,
    IReadOnlyList<EventData> Finished,
    IReadOnlyList<EventData> AllDay);

/// <summary>
/// Pure projection for the interview list: hides deleted rows, searches the same fields as
/// before, separates all-day/zero-duration events from timed interviews, and splits timed
/// interviews into upcoming and finished groups.
/// </summary>
public static class InterviewListProjection
{
    public static bool IsAllDayOrZeroDuration(EventData item)
    {
        if (item.AllDay) return true;
        var start = item.Local(item.StartAt);
        var end = item.Local(item.EndAt);
        if (end <= start) return true;
        // Legacy all-day rows and Android drafts use local midnight on both bounds.
        return start.TimeOfDay == TimeSpan.Zero && end.TimeOfDay == TimeSpan.Zero;
    }

    public static bool IsFinished(EventData item, DateTimeOffset now) =>
        item.CompletedAt != null || item.CancelledAt != null || item.EndAt <= now;

    public static InterviewGroups Select(IEnumerable<EventData> events, string query, string status, DateTimeOffset now)
    {
        var matched = events
            .Where(e => e.Type == "interview" && e.DeletedAt == null)
            .Where(e => string.IsNullOrEmpty(query) ||
                        $"{e.Title} {e.Position} {e.Note}".Contains(query, StringComparison.OrdinalIgnoreCase))
            .ToList();
        var allDay = matched.Where(IsAllDayOrZeroDuration)
            .Where(e => status switch
            {
                "upcoming" => !IsFinished(e, now),
                "finished" => IsFinished(e, now),
                _ => true
            })
            .OrderByDescending(e => e.StartAt).ThenBy(e => e.Id, StringComparer.Ordinal).ToList();
        var timed = matched.Where(e => !IsAllDayOrZeroDuration(e)).ToList();
        var upcoming = timed.Where(e => !IsFinished(e, now))
            .OrderBy(e => e.StartAt).ThenBy(e => e.Id, StringComparer.Ordinal).ToList();
        var finished = timed.Where(e => IsFinished(e, now))
            .OrderByDescending(e => e.StartAt).ThenBy(e => e.Id, StringComparer.Ordinal).ToList();
        if (status == "upcoming") finished = new();
        else if (status == "finished") upcoming = new();
        return new(upcoming, finished, allDay);
    }

    public static string WhenText(EventData item)
    {
        var start = item.Local(item.StartAt);
        var end = item.Local(item.EndAt);
        if (IsAllDayOrZeroDuration(item))
        {
            if (end <= start && start.TimeOfDay != TimeSpan.Zero)
                return $"{start:yyyy-MM-dd HH:mm} · 无具体时段";
            var last = end.TimeOfDay == TimeSpan.Zero ? end.Date.AddDays(-1) : end.Date;
            return last <= start.Date
                ? $"{start:yyyy-MM-dd} · 全天"
                : $"{start:yyyy-MM-dd} 至 {last:yyyy-MM-dd} · 全天";
        }
        return end.Date == start.Date
            ? $"{start:yyyy-MM-dd HH:mm} — {end:HH:mm}"
            : $"{start:yyyy-MM-dd HH:mm} — {end:MM-dd HH:mm}";
    }
}
