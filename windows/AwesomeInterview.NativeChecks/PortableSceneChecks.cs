using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;

internal static class PortableSceneChecks
{
    internal static void Run(Action<bool, string> check)
    {
        check(PortableSceneKinds.Normalize("today") == "today" && PortableSceneKinds.Normalize("week") == "week" &&
              PortableSceneKinds.Normalize("unknown") == "timeline" && PortableSceneKinds.Normalize(null) == "timeline",
            "portable scene names normalize to timeline, today or week");
        check(new DesktopPreferences().PortableScene == "timeline" &&
              (new DesktopPreferences(PortableScene: "week") with { OfflineMode = true }) is
                  { PortableScene: "week", OfflineMode: true },
            "portable scene preference defaults to timeline and survives record updates");

        var today = new DateTime(2026, 12, 16);
        var openEvent = Event("event-open", "模拟面试", "2026-12-16T14:00:00+08:00", "2026-12-16T15:00:00+08:00");
        var doneEvent = Event("event-done", "整理周报", "2026-12-16T09:00:00+08:00", "2026-12-16T10:00:00+08:00",
            completed: "2026-12-16T10:01:00+08:00");
        var cancelled = Event("event-cancelled", "已废除", "2026-12-16T11:00:00+08:00", "2026-12-16T12:00:00+08:00",
            cancelled: "2026-12-16T08:00:00+08:00");
        var tomorrow = Event("event-tomorrow", "明天的事", "2026-12-17T09:00:00+08:00", "2026-12-17T10:00:00+08:00");
        var todos = new[]
        {
            Todo("todo-open", "回复设计评审意见", new DateOnly(2026, 12, 16), null),
            Todo("todo-done", "预约体检", new DateOnly(2026, 12, 16), "2026-12-16T08:30:00+08:00"),
            Todo("todo-other-day", "其他日期的待办", new DateOnly(2026, 12, 17), null)
        };
        var view = PortableTodayProjection.Build(new[] { openEvent, doneEvent, cancelled, tomorrow }, todos, today,
            TimeSpan.FromHours(8), TimeSpan.FromHours(18));
        check(view.Items.Count == 4 && view.Pending == 2 && view.Completed == 2 &&
              view.Items[0].Kind == "event" && view.Items[1].Kind == "todo" &&
              view.Items[0].Title == "模拟面试" && view.Items[0].Detail == "14:00–15:00" &&
              view.Items[1].Title == "回复设计评审意见" && view.Items[1].Detail == "待办" &&
              view.Items[2].Completed && view.Items[3].Completed &&
              view.Items.Any(item => item.Title == "已废除") == false &&
              view.Items.Any(item => item.Title == "明天的事") == false &&
              view.Items.Any(item => item.Title == "其他日期的待办") == false,
            "today checklist merges today's events and due todos, hides cancelled and other days, and puts pending first");

        var repeat = Event("repeat", "晨间阅读", "2026-12-14T07:00:00+08:00", "2026-12-14T07:30:00+08:00",
            repeat: [0, 2, 4], repeatCompletions: new() { ["2026-12-14"] = DateTimeOffset.Parse("2026-12-14T07:31:00+08:00") });
        var closed = Event("closed", "已结束习惯", "2026-12-14T08:00:00+08:00", "2026-12-14T08:30:00+08:00",
            repeat: [0], repeatClosedOn: "2026-12-14");
        var cancelledRepeat = Event("cancelled-repeat", "取消的重复", "2026-12-14T09:00:00+08:00", "2026-12-14T09:30:00+08:00",
            repeat: [0], cancelled: "2026-12-13T09:00:00+08:00");
        var week = PortableWeekProjection.Build(new[] { repeat, closed, cancelledRepeat }, today);
        check(week.WeekStart == new DateTime(2026, 12, 14) && week.Days.Count == 7 &&
              week.Days[0] == new DateTime(2026, 12, 14) && week.Days[6] == new DateTime(2026, 12, 20) &&
              week.Habits.Count == 1 && week.Planned == 3 && week.Completed == 1,
            "week check-in starts on Monday and only expands active repeating series");
        var habit = week.Habits[0];
        check(habit.Title == "晨间阅读" && habit.Cells[0] is { Occurrence: not null, Completed: true, IsToday: false } &&
              habit.Cells[1] is { Occurrence: null, IsFuture: false } &&
              habit.Cells[2] is { Completed: false, IsFuture: false, IsToday: true } &&
              habit.Cells[4] is { Completed: false, IsFuture: true } &&
              habit.Cells[6] is { Occurrence: null } &&
              habit.Cells[0].Occurrence?.Id == "repeat~2026-12-14" &&
              habit.Cells[2].Occurrence?.Id == "repeat~2026-12-16",
            "weekly cells show completed, pending, future and non-plan days with occurrence ids");

        var closedWeek = PortableWeekProjection.Build(new[] { closed }, today);
        check(closedWeek.Habits.Count == 0 && closedWeek.Planned == 0,
            "a repeat series closed before the week contributes no check-in rows");

        var ny = Event("ny", "纽约习惯", "2026-11-12T18:00:00-05:00", "2026-11-12T18:30:00-05:00",
            timezone: "America/New_York", repeat: [3],
            repeatCompletions: new() { ["2026-11-12"] = DateTimeOffset.Parse("2026-11-13T07:31:00+08:00") });
        var nyWeek = PortableWeekProjection.Build(new[] { ny }, new DateTime(2026, 11, 13));
        var nyCell = nyWeek.Habits.SingleOrDefault()?.Cells[4];
        check(nyCell is { Occurrence.Id: "ny~2026-11-12", Completed: true, IsToday: true } &&
              nyWeek.Habits[0].Cells.Count(cell => cell.Occurrence != null) == 1,
            "cross-timezone repeats are placed on the Shanghai display day while completion keys stay in the series day");
    }

    static EventData Event(string id, string title, string start, string end, string? completed = null,
        string? cancelled = null, string timezone = "Asia/Shanghai", List<int>? repeat = null,
        Dictionary<string, DateTimeOffset>? repeatCompletions = null, string? repeatClosedOn = null) => new()
    {
        Id = id, OwnerId = "fixture", Type = "personal", Title = title,
        StartAt = DateTimeOffset.Parse(start), EndAt = DateTimeOffset.Parse(end), Timezone = timezone,
        RepeatWeekdays = repeat ?? new(), RepeatClosedOn = repeatClosedOn, RepeatCompletions = repeatCompletions ?? new(),
        CompletedAt = completed == null ? null : DateTimeOffset.Parse(completed),
        CancelledAt = cancelled == null ? null : DateTimeOffset.Parse(cancelled)
    };

    static TodoData Todo(string id, string title, DateOnly day, string? completed) => new(
        id, "fixture", title, day, completed == null ? null : DateTimeOffset.Parse(completed),
        DateTimeOffset.Parse("2026-12-16T08:00:00+08:00"), DateTimeOffset.Parse("2026-12-16T08:00:00+08:00"));
}
