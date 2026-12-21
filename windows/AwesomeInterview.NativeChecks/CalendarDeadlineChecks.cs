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
        foreach (var (remaining, expected) in new (TimeSpan, int?)[]
        {
            (TimeSpan.FromHours(73), null),
            (TimeSpan.FromHours(72), 21),
            (TimeSpan.FromHours(48) + TimeSpan.FromSeconds(1), 21),
            (TimeSpan.FromHours(48), 22),
            (TimeSpan.FromHours(36) + TimeSpan.FromSeconds(1), 22),
            (TimeSpan.FromHours(36), 23),
            (TimeSpan.FromHours(24) + TimeSpan.FromSeconds(1), 23),
            (TimeSpan.FromHours(24), 24),
            (TimeSpan.FromHours(18) + TimeSpan.FromSeconds(1), 24),
            (TimeSpan.FromHours(18), 25),
            (TimeSpan.FromHours(12) + TimeSpan.FromSeconds(1), 25),
            (TimeSpan.FromHours(12), 26),
            (TimeSpan.FromHours(6) + TimeSpan.FromSeconds(1), 26),
            (TimeSpan.FromHours(6), 27),
            (TimeSpan.FromHours(3) + TimeSpan.FromSeconds(1), 27),
            (TimeSpan.FromHours(3), 28),
            (TimeSpan.FromHours(2) + TimeSpan.FromSeconds(1), 28),
            (TimeSpan.FromHours(2), 29),
            (TimeSpan.FromHours(1) + TimeSpan.FromSeconds(1), 29),
            (TimeSpan.FromHours(1), 30),
            (TimeSpan.Zero, 30),
            (TimeSpan.FromHours(-10), 30)
        })
        {
            var due = task with { EndAt = now + remaining };
            check(CalendarAutoPriority.For(due, now) == expected &&
                CalendarAutoPriority.Effective(due, now) == (expected ?? 17),
                $"auto priority at {remaining}");
        }
        check(CalendarAutoPriority.For(task with { EndAt = now.AddDays(5) }, now) == null &&
            CalendarAutoPriority.Effective(task with { EndAt = now.AddDays(5) }, now) == 17 &&
            CalendarAutoPriority.Effective(overdue, now) == 30 && overdue.Priority == 17,
            "auto priority falls back to manual priority beyond 72h and never rewrites it");
        check(CalendarAutoPriority.For(overdue with { CompletedAt = now }, now) == null &&
            CalendarAutoPriority.For(overdue with { CancelledAt = now }, now) == null &&
            CalendarAutoPriority.For(overdue with { RepeatWeekdays = [0, 1] }, now) == null &&
            CalendarAutoPriority.For(overdue with { Id = "test~2026-12-18" }, now) == null &&
            CalendarAutoPriority.Effective(overdue with { CompletedAt = now }, now) == 17 &&
            CalendarAutoPriority.Effective(overdue with { CancelledAt = now }, now) == 17 &&
            CalendarAutoPriority.Effective(overdue with { RepeatWeekdays = [0, 1] }, now) == 17 &&
            CalendarAutoPriority.Effective(overdue with { Id = "test~2026-12-18" }, now) == 17,
            "completed, cancelled and repeating events keep manual priority");
        var dueSoon = task with { EndAt = now.AddHours(10) };
        var dueLater = task with { EndAt = now.AddHours(30) };
        var completedSoon = overdue with { CompletedAt = now, EndAt = now.AddHours(10) };
        check(CalendarAutoPriority.Signature(new[] { dueSoon }, now) == CalendarAutoPriority.Signature(new[] { dueSoon }, now) &&
            CalendarAutoPriority.Signature(new[] { dueSoon }, now) != CalendarAutoPriority.Signature(new[] { dueLater }, now) &&
            CalendarAutoPriority.Signature(new[] { dueSoon, dueLater }, now) == CalendarAutoPriority.Signature(new[] { dueLater, dueSoon }, now) &&
            CalendarAutoPriority.Signature(new[] { completedSoon }, now) == CalendarAutoPriority.Signature(new[] { overdue with { CompletedAt = now } }, now),
            "auto priority signature is stable, order-independent and changes only at a threshold");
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
