using System;
using System.Collections.Generic;
using System.Linq;
using AwesomeInterview.NativeDemo.Data;

internal static class InterviewListChecks
{
    public static void Run(Action<bool, string> check)
    {
        var allDayJson = Wire.Read<EventData>("""
            {"id":"ppt","owner_id":"a","type":"interview","title":"开题ppt",
             "start_at":"2026-12-11T00:00:00+08:00","end_at":"2026-12-12T00:00:00+08:00",
             "timezone":"Asia/Shanghai","all_day":true}
            """);
        check(allDayJson.AllDay && InterviewListProjection.IsAllDayOrZeroDuration(allDayJson),
            "all_day flag deserializes and is recognized as all-day");

        EventData Event(string id, string title, string start, string end, string type = "interview",
            string? position = null, string? note = null, DateTimeOffset? completed = null,
            DateTimeOffset? cancelled = null, DateTimeOffset? deleted = null, bool allDay = false) => new()
        {
            Id = id, OwnerId = "a", Type = type, Title = title,
            StartAt = DateTimeOffset.Parse(start), EndAt = DateTimeOffset.Parse(end),
            Timezone = "Asia/Shanghai", Position = position, Note = note,
            CompletedAt = completed, CancelledAt = cancelled, DeletedAt = deleted, AllDay = allDay
        };
        var now = DateTimeOffset.Parse("2026-12-23T12:00:00+08:00");
        var upcoming = Event("upcoming", "合成前端面试", "2026-12-24T10:00:00+08:00", "2026-12-24T11:00:00+08:00",
            position: "前端工程师", note: "合成备注");
        var past = Event("past", "合成已结束面试", "2026-12-20T09:00:00+08:00", "2026-12-20T10:00:00+08:00");
        var completedFuture = Event("completed", "合成已完成面试", "2026-12-26T10:00:00+08:00", "2026-12-26T11:00:00+08:00",
            completed: now);
        var cancelledFuture = Event("cancelled", "合成已取消面试", "2026-12-27T10:00:00+08:00", "2026-12-27T11:00:00+08:00",
            cancelled: now);
        var allDayPast = Event("ppt", "开题ppt", "2026-12-11T00:00:00+08:00", "2026-12-12T00:00:00+08:00", allDay: true);
        var legacyAllDay = Event("legacy", "合成全天宣讲", "2026-12-28T00:00:00+08:00", "2026-12-29T00:00:00+08:00");
        var zero = Event("zero", "合成零时长", "2026-12-29T00:00:00+08:00", "2026-12-29T00:00:00+08:00");
        var deleted = Event("deleted", "合成已删除面试", "2026-12-24T12:00:00+08:00", "2026-12-24T13:00:00+08:00", deleted: now);
        var personal = Event("personal", "合成个人日程", "2026-12-24T14:00:00+08:00", "2026-12-24T15:00:00+08:00", type: "personal");
        var events = new List<EventData> { upcoming, past, completedFuture, cancelledFuture, allDayPast, legacyAllDay, zero, deleted, personal };

        check(InterviewListProjection.IsAllDayOrZeroDuration(allDayPast) &&
              InterviewListProjection.IsAllDayOrZeroDuration(legacyAllDay) &&
              InterviewListProjection.IsAllDayOrZeroDuration(zero),
            "all-day and zero-duration interviews are recognized without the flag");
        check(!InterviewListProjection.IsAllDayOrZeroDuration(upcoming) &&
              !InterviewListProjection.IsAllDayOrZeroDuration(Event("midnight", "合成午夜面试", "2026-12-24T00:00:00+08:00", "2026-12-24T01:00:00+08:00")) &&
              !InterviewListProjection.IsAllDayOrZeroDuration(Event("late", "合成跨午夜面试", "2026-12-24T23:00:00+08:00", "2026-12-25T00:00:00+08:00")),
            "timed interviews that touch midnight stay timed");

        check(InterviewListProjection.IsFinished(past, now) &&
              !InterviewListProjection.IsFinished(upcoming, now) &&
              InterviewListProjection.IsFinished(completedFuture, now) &&
              InterviewListProjection.IsFinished(cancelledFuture, now),
            "finished includes past dates, completions and cancellations");

        var groups = InterviewListProjection.Select(events, "", "all", now);
        check(groups.Upcoming.Select(e => e.Id).SequenceEqual(new[] { "upcoming" }),
            "upcoming group only contains timed, unfinished interviews");
        check(groups.Finished.Select(e => e.Id).SequenceEqual(new[] { "cancelled", "completed", "past" }),
            "finished group sorts timed interviews newest first");
        check(groups.AllDay.Select(e => e.Id).SequenceEqual(new[] { "zero", "legacy", "ppt" }),
            "all-day and zero-duration interviews stay out of the timed groups");
        check(groups.Upcoming.All(e => e.Id != "deleted" && e.Id != "personal") &&
              groups.Finished.All(e => e.Id != "deleted" && e.Id != "personal") &&
              groups.AllDay.All(e => e.Id != "deleted" && e.Id != "personal"),
            "deleted rows and non-interview events are hidden");

        var searched = InterviewListProjection.Select(events, "前端", "all", now);
        check(searched.Upcoming.Select(e => e.Id).SequenceEqual(new[] { "upcoming" }) &&
              searched.Finished.Count == 0 && searched.AllDay.Count == 0,
            "search matches the position field");
        var noted = InterviewListProjection.Select(events, "合成备注", "all", now);
        check(noted.Upcoming.Select(e => e.Id).SequenceEqual(new[] { "upcoming" }),
            "search matches the note field");

        var onlyUpcoming = InterviewListProjection.Select(events, "", "upcoming", now);
        check(onlyUpcoming.Finished.Count == 0 && onlyUpcoming.Upcoming.Count == 1 &&
              onlyUpcoming.AllDay.Select(e => e.Id).SequenceEqual(new[] { "zero", "legacy" }),
            "upcoming filter hides finished timed interviews and past all-day rows");
        var onlyFinished = InterviewListProjection.Select(events, "", "finished", now);
        check(onlyFinished.Upcoming.Count == 0 && onlyFinished.Finished.Count == 3 &&
              onlyFinished.AllDay.Select(e => e.Id).SequenceEqual(new[] { "ppt" }),
            "finished filter hides upcoming timed interviews and future all-day rows");

        check(InterviewListProjection.WhenText(allDayPast) == "2026-12-11 · 全天",
            "all-day events show a single day label instead of 00:00 — 00:00");
        check(InterviewListProjection.WhenText(Event("multi", "合成多日全天", "2026-12-11T00:00:00+08:00", "2026-12-13T00:00:00+08:00", allDay: true)) == "2026-12-11 至 2026-12-12 · 全天",
            "multi-day all-day events show their date range");
        check(InterviewListProjection.WhenText(upcoming) == "2026-12-24 10:00 — 11:00",
            "timed interviews keep the compact time range");
        check(InterviewListProjection.WhenText(Event("cross", "合成跨天面试", "2026-12-24T23:00:00+08:00", "2026-12-25T00:00:00+08:00")) == "2026-12-24 23:00 — 12-25 00:00",
            "cross-midnight interviews show the end date");
        check(InterviewListProjection.WhenText(Event("zero-noon", "合成零时长", "2026-12-11T09:00:00+08:00", "2026-12-11T09:00:00+08:00")) == "2026-12-11 09:00 · 无具体时段",
            "a zero-duration event outside midnight is labelled as having no time slot");
    }
}
