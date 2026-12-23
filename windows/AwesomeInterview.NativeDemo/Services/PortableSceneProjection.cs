using System;
using System.Collections.Generic;
using System.Linq;

namespace AwesomeInterview.NativeDemo.Data;

internal static class PortableSceneKinds
{
    public const string Timeline = "timeline";
    public const string Today = "today";
    public const string Week = "week";

    public static string Normalize(string? value) => value switch
    {
        Today => Today,
        Week => Week,
        _ => Timeline
    };
}

internal sealed record PortableTodayItem(
    string Kind, string Title, string Detail, bool Completed, EventData? Event, TodoData? Todo);

internal sealed record PortableTodayView(
    IReadOnlyList<PortableTodayItem> Items, int Pending, int Completed);

internal static class PortableTodayProjection
{
    public static PortableTodayView Build(IEnumerable<EventData> events, IEnumerable<TodoData> todos,
        DateTime today, TimeSpan workStart, TimeSpan workEnd)
    {
        today = today.Date;
        var items = new List<PortableTodayItem>();
        foreach (var item in CalendarProjection.EventsForDay(events, today, workStart, workEnd)
                     .Where(item => item.CancelledAt == null))
        {
            if (CalendarProjection.Segment(item, today, workStart, workEnd) is not { } segment) continue;
            string detail = $"{segment.Start:HH:mm}–{(segment.End == today.AddDays(1) ? "24:00" : segment.End.ToString("HH:mm"))}";
            items.Add(new("event", item.Title, detail, item.CompletedAt != null, item, null));
        }
        foreach (var item in todos
                     .Where(item => item.DueDate == DateOnly.FromDateTime(today))
                     .OrderBy(item => item.CompletedAt != null).ThenBy(item => item.Title, StringComparer.Ordinal))
            items.Add(new("todo", item.Title, "待办", item.CompletedAt != null, null, item));
        var ordered = items.OrderBy(item => item.Completed).ToList();
        return new(ordered, ordered.Count(item => !item.Completed), ordered.Count(item => item.Completed));
    }
}

internal sealed record PortableWeekCell(
    DateTime Day, EventData? Occurrence, bool Completed, bool IsFuture, bool IsToday);

internal sealed record PortableHabitRow(
    string Id, string Title, IReadOnlyList<PortableWeekCell> Cells, int Planned, int Completed);

internal sealed record PortableWeekView(
    DateTime WeekStart, IReadOnlyList<DateTime> Days, IReadOnlyList<PortableHabitRow> Habits,
    int Planned, int Completed);

internal static class PortableWeekProjection
{
    public static DateTime WeekStart(DateTime today) =>
        today.Date.AddDays(-(((int)today.DayOfWeek + 6) % 7));

    public static PortableWeekView Build(IEnumerable<EventData> events, DateTime today)
    {
        today = today.Date;
        var start = WeekStart(today);
        var days = Enumerable.Range(0, 7).Select(offset => start.AddDays(offset)).ToArray();
        var series = events.Where(item => item.RepeatWeekdays.Count > 0 && item.CancelledAt == null && item.DeletedAt == null).ToList();
        var occurrences = series.ToDictionary(item => item.Id, _ => new EventData?[7]);
        foreach (var day in days)
        {
            foreach (var occurrence in CalendarProjection.EventsForDay(series, day, TimeSpan.Zero, TimeSpan.FromDays(1)))
            {
                if (occurrence.RepeatWeekdays.Count == 0 || occurrence.CancelledAt != null) continue;
                var parent = occurrence.Id.Split('~')[0];
                if (!occurrences.TryGetValue(parent, out var cells)) continue;
                cells[(day - start).Days] = occurrence;
            }
        }
        var rows = new List<PortableHabitRow>();
        foreach (var item in series)
        {
            var cells = occurrences[item.Id];
            if (cells.All(cell => cell == null)) continue;
            var weekCells = new List<PortableWeekCell>(7);
            for (int index = 0; index < 7; index++)
            {
                var day = days[index];
                var occurrence = cells[index];
                weekCells.Add(new(day, occurrence, occurrence?.CompletedAt != null, day > today, day == today));
            }
            rows.Add(new(item.Id, item.Title, weekCells, cells.Count(cell => cell != null),
                cells.Count(cell => cell?.CompletedAt != null)));
        }
        return new(start, days, rows, rows.Sum(row => row.Planned), rows.Sum(row => row.Completed));
    }
}
