using System;
using System.Windows.Media;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;

internal static class CalendarDeadlineChecks
{
    internal static void Run(Action<bool, string> check)
    {
        var now = new DateTimeOffset(2026, 12, 18, 8, 0, 0, TimeSpan.FromHours(8));
        var task = new EventData
        {
            Id = "test", OwnerId = "synthetic", Title = "Deadline", Type = "personal",
            StartAt = now.AddDays(-2), EndAt = now.AddDays(4), Priority = 17
        };
        foreach (var (remaining, expected) in new (TimeSpan, string?)[]
        {
            (TimeSpan.FromHours(73), null),
            (TimeSpan.FromHours(72), CalendarDeadlinePalette.Approaching),
            (TimeSpan.FromHours(24) + TimeSpan.FromSeconds(1), CalendarDeadlinePalette.Approaching),
            (TimeSpan.FromHours(24), CalendarDeadlinePalette.Soon),
            (TimeSpan.FromHours(6), CalendarDeadlinePalette.Urgent),
            (TimeSpan.FromHours(1), CalendarDeadlinePalette.Critical),
            (TimeSpan.Zero, CalendarDeadlinePalette.Critical),
            (TimeSpan.FromHours(-10), CalendarDeadlinePalette.Critical)
        })
        {
            check(CalendarDeadlinePalette.For(task with { EndAt = now + remaining }, now) == expected,
                $"deadline band at {remaining}");
        }
        var overdue = task with { EndAt = now.AddMinutes(-10) };
        check(CalendarDeadlinePalette.For(overdue with { CompletedAt = now }, now) == null, "completed deadline excluded");
        check(CalendarDeadlinePalette.For(overdue with { CancelledAt = now }, now) == null, "cancelled deadline excluded");
        check(CalendarDeadlinePalette.For(overdue with { RepeatWeekdays = [0, 1] }, now) == null, "repeating deadline excluded");
        check(CalendarDeadlinePalette.For(overdue with { Id = "test~2026-12-18" }, now) == null, "repeat occurrence deadline excluded");
        check(CalendarDeadlinePalette.For(overdue with { EndAt = now.AddDays(5) }, now) == null &&
            CalendarDeadlinePalette.For(overdue, now) == CalendarDeadlinePalette.Critical && overdue.Priority == 17,
            "restored overdue and extended deadline are recomputed without changing priority");
        foreach (var shade in new[] { CalendarDeadlinePalette.Approaching, CalendarDeadlinePalette.Soon,
                                     CalendarDeadlinePalette.Urgent, CalendarDeadlinePalette.Critical })
        {
            check(Contrast(shade, "#52647D") >= 4.5 && Contrast(CalendarDeadlinePalette.ForDark(shade), "#A7B0BE") >= 4.5,
                $"deadline {shade} light and dark secondary text contrast");
        }
    }

    static double Contrast(string first, string second)
    {
        static double Luminance(string hex)
        {
            var color = (Color)ColorConverter.ConvertFromString(hex);
            return .2126 * PortableOklch.Linearize(color.R / 255d) +
                .7152 * PortableOklch.Linearize(color.G / 255d) +
                .0722 * PortableOklch.Linearize(color.B / 255d);
        }
        var a = Luminance(first);
        var b = Luminance(second);
        return (Math.Max(a, b) + .05) / (Math.Min(a, b) + .05);
    }
}
