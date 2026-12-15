using System;
namespace AwesomeInterview.NativeDemo.Data;

public readonly record struct ScheduleTimeChoice(DateTime Value,bool DateOnly);
public static class ScheduleTime
{
    public static DateTime Select(DateTime day,bool dateOnly,TimeSpan time,TimeSpan workTime)
        => DateTime.SpecifyKind(day.Date.Add(dateOnly?workTime:time),DateTimeKind.Unspecified);
    public static DateTime SuggestedEnd(ScheduleTimeChoice start,TimeSpan workEnd)
        => start.DateOnly?start.Value.Date.Add(workEnd):start.Value.AddHours(1);
    // Wall-clock comparison: editor text is event-local and the workday is the account's local window.
    // Endpoints are inclusive; start>workEnd and end<workStart cover tasks that cross midnight.
    public static bool OutsideWorkday(DateTime start,DateTime end,TimeSpan workStart,TimeSpan workEnd)
        => start.TimeOfDay<workStart||start.TimeOfDay>workEnd||end.TimeOfDay<workStart||end.TimeOfDay>workEnd;
}
