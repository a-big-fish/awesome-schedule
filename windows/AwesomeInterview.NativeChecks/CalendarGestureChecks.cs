using AwesomeInterview.NativeDemo.Data;

internal static class CalendarGestureChecks
{
    internal static void Run(Action<bool,string> check)
    {
        var day = new DateTime(2026,12,18);
        var start = day.AddHours(8);
        var end = day.AddHours(10);
        check(CalendarGesture.Slot(day, 719, 1440) == day.AddHours(11).AddMinutes(45), "preview snaps to quarter hour");
        check(CalendarGesture.Slot(day, 1440, 1440) == day.AddHours(23).AddMinutes(45), "preview never shifts to next day");
        check(CalendarGesture.Adjust(start,end,CalendarAction.Start,30,false) == (start.AddMinutes(30),end), "resize start only");
        check(CalendarGesture.Adjust(start,end,CalendarAction.End,-20,false) == (start,end.AddMinutes(-20)), "resize end only");
        check(CalendarGesture.Adjust(start,end,CalendarAction.Start,999,false) == (end.AddMinutes(-5),end), "handles never invert");
        check(CalendarGesture.Adjust(start,end,CalendarAction.Move,-700,true) == (day,day.AddHours(2)), "repeat stays on same date");
        check(CalendarGesture.Adjust(start,end,CalendarAction.Move,1440,false) == (start.AddDays(1),end.AddDays(1)), "move preserves duration");
        check(CalendarGesture.Adjust(start,end,CalendarAction.Priority,100,false) == (start,end), "priority keeps times");
    }
}
