using System;

namespace AwesomeInterview.NativeDemo.Data;

internal enum CalendarAction { None, Move, Start, End, Priority }

internal static class CalendarGesture
{
    internal static DateTime Slot(DateTime day, double y, double height) =>
        day.Date.AddMinutes(Math.Clamp(Math.Floor(y * 1440 / height / 15) * 15, 0, 1425));

    internal static (DateTime Start, DateTime End) Adjust(
        DateTime start, DateTime end, CalendarAction action, int minutes, bool repeat)
    {
        if (minutes == 0) return (start, end);
        var first = start.Date;
        var last = first.AddDays(1).AddMinutes(-1);
        var minimum = TimeSpan.FromMinutes(Math.Min(5, (end - start).TotalMinutes));
        DateTime from = start, until = end;
        if (action == CalendarAction.Start)
        {
            from = start.AddMinutes(minutes);
            if (from > end - minimum) from = end - minimum;
            if (repeat && from < first) from = first;
        }
        else if (action == CalendarAction.End)
        {
            until = end.AddMinutes(minutes);
            if (until < start + minimum) until = start + minimum;
            if (repeat && until > last) until = last;
        }
        else if (action == CalendarAction.Move)
        {
            from = start.AddMinutes(minutes);
            if (repeat && from < first) from = first;
            if (repeat && from + (end - start) > last) from = last - (end - start);
            until = from + (end - start);
        }
        return (from, until);
    }
}
