using System;
using System.Collections.Generic;
using System.Linq;
using AwesomeInterview.NativeDemo.Data;

namespace AwesomeInterview.NativeDemo;

// Deadline-driven display priority 21-30. It only orders cards on screen and is
// never written to the API or local database; manual priority 1-20 stays stored.
internal static class CalendarAutoPriority
{
    internal const int Minimum = 21;
    internal const int Maximum = 30;

    internal static int? For(EventData item, DateTimeOffset now)
    {
        if (!CalendarDeadlinePalette.AppliesTo(item)) return null;
        var hours = (item.EndAt - now).TotalHours;
        if (hours <= 1) return 30;
        if (hours <= 2) return 29;
        if (hours <= 3) return 28;
        if (hours <= 6) return 27;
        if (hours <= 12) return 26;
        if (hours <= 18) return 25;
        if (hours <= 24) return 24;
        if (hours <= 36) return 23;
        if (hours <= 48) return 22;
        if (hours <= 72) return 21;
        return null;
    }

    internal static int Effective(EventData item, DateTimeOffset now) => For(item, now) ?? item.Priority;

    // Stable fingerprint of the deadline-driven values currently on screen. The hourly
    // tick and foreground activation compare it to decide whether a re-render is needed.
    internal static string Signature(IEnumerable<EventData> items, DateTimeOffset now) =>
        string.Join("|", items
            .Select(item => $"{item.Id}:{For(item, now)?.ToString() ?? "-"}")
            .OrderBy(text => text, StringComparer.Ordinal));
}
