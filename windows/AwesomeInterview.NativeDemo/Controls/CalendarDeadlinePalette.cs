using System;
using AwesomeInterview.NativeDemo.Data;

namespace AwesomeInterview.NativeDemo;

// Fixed sRGB equivalents shared with Web and Android. The pale warm fills
// leave the priority border and text contrast intact.
internal static class CalendarDeadlinePalette
{
    internal const string Approaching = "#FFF7E7";
    internal const string Soon = "#FFF0D5";
    internal const string Urgent = "#FCE4DC";
    internal const string Critical = "#FBE1E5";

    internal static bool IsRepeating(EventData item) =>
        item.RepeatWeekdays.Count != 0 || item.Id.Contains('~');

    internal static bool AppliesTo(EventData item) =>
        item.CompletedAt == null && item.CancelledAt == null && !IsRepeating(item);

    internal static string? For(EventData item, DateTimeOffset now)
    {
        if (!AppliesTo(item)) return null;
        var hours = (item.EndAt - now).TotalHours;
        if (hours <= 1) return Critical;
        if (hours <= 6) return Urgent;
        if (hours <= 24) return Soon;
        if (hours <= 72) return Approaching;
        return null;
    }

    internal static string ForDark(string color) => color switch
    {
        Approaching => "#332D22",
        Soon => "#3D3021",
        Urgent => "#412B29",
        Critical => "#422A33",
        _ => color
    };
}
