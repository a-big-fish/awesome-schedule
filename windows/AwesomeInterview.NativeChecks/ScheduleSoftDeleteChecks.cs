using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;

internal static class ScheduleSoftDeleteChecks
{
    public static async Task Run(Action<bool, string> check)
    {
        var workStart = TimeSpan.FromHours(8);
        var workEnd = TimeSpan.FromHours(18);
        var day = new DateTime(2026, 12, 23);
        var deleted = Wire.Read<EventData>("""
            {"id":"series","owner_id":"a","type":"personal","title":"合成重复任务",
             "start_at":"2026-12-23T09:00:00+08:00","end_at":"2026-12-23T10:00:00+08:00",
             "timezone":"Asia/Shanghai","repeat_weekdays":[2],
             "repeat_completions":{"2026-12-23":"2026-12-23T10:00:00+08:00"},
             "deleted_at":"2026-12-23T11:00:00+08:00"}
            """);
        check(deleted.DeletedAt != null && deleted.RepeatCompletions.ContainsKey("2026-12-23"),
            "deleted_at deserializes and keeps repeat completions");
        check(!CalendarProjection.EventsForDay(new[] { deleted }, day, workStart, workEnd).Any(),
            "active calendar hides a soft-deleted repeat series");
        var history = CalendarProjection.EventsForDay(new[] { deleted }, day, workStart, workEnd, includeDeleted: true).ToList();
        check(history.Count == 1 && history[0].Id == "series~2026-12-23" && history[0].CompletedAt != null,
            "completed history keeps the deleted occurrence");

        check(ScheduleAvailability.Slots(new[] { deleted }, day, workStart, workEnd).Count == 0,
            "availability preview ignores deleted series");
        var active = deleted with { DeletedAt = null };
        var slots = ScheduleAvailability.Slots(new[] { active }, day, workStart, workEnd);
        var window = ScheduleAvailability.Window(day, new TimeSpan(9, 30, 0), false, false, workStart, workEnd);
        check(slots.Count == 1 && ScheduleAvailability.Conflicts(slots[0], window.Start, window.End),
            "availability flags an overlapping event");
        check(ScheduleAvailability.FreeMinutes(slots, day + workStart, day + workEnd) == 9 * 60 &&
              ScheduleAvailability.FreeMinutes(slots, day + new TimeSpan(9, 0, 0), day + new TimeSpan(10, 0, 0)) == 0,
            "free minutes subtract busy spans");
        var endWindow = ScheduleAvailability.Window(day, new TimeSpan(10, 30, 0), true, false, workStart, workEnd);
        check(endWindow.Start == day + new TimeSpan(9, 30, 0) && endWindow.End == day + new TimeSpan(10, 30, 0) &&
              ScheduleAvailability.Conflicts(slots[0], endWindow.Start, endWindow.End),
            "end picker reserves the hour before the chosen time");
        var dateOnlyWindow = ScheduleAvailability.Window(day, new TimeSpan(23, 0, 0), false, true, workStart, workEnd);
        check(dateOnlyWindow.Start == day + workStart && dateOnlyWindow.End == day + workEnd,
            "date-only picks preview the account workday");

        var dir = Path.Combine(Path.GetTempPath(), "awesome-soft-delete-" + Guid.NewGuid());
        var cache = new AccountCache(dir);
        try
        {
            EventData Repeat(string id, string title) => new()
            {
                Id = id, OwnerId = "a", Type = "personal", Title = title,
                StartAt = DateTimeOffset.Parse("2026-12-23T09:00:00+08:00"),
                EndAt = DateTimeOffset.Parse("2026-12-23T10:00:00+08:00"),
                Timezone = "Asia/Shanghai", RepeatWeekdays = new() { 2 },
                RepeatCompletions = new() { ["2026-12-23"] = DateTimeOffset.Parse("2026-12-23T10:00:00+08:00") }
            };
            EventData Plain(string id, string title) => new()
            {
                Id = id, OwnerId = "a", Type = "personal", Title = title,
                StartAt = DateTimeOffset.Parse("2026-12-23T13:00:00+08:00"),
                EndAt = DateTimeOffset.Parse("2026-12-23T14:00:00+08:00"),
                Timezone = "Asia/Shanghai"
            };
            var snapshot = new Snapshot
            {
                SchemaVersion = 1, UserId = "a", ServerTime = DateTimeOffset.UtcNow,
                Events = new() { Repeat("series", "合成每周复盘"), Repeat("series2", "合成每周打卡"), Plain("plain", "合成单次日程"), Plain("plain2", "合成待确认删除") },
                Experiences = new(), Todos = new()
            };
            await cache.SaveConnectionAsync(new("https://example.test/", "a", "fixture-session"));
            await cache.SaveSnapshotAsync("https://example.test/", snapshot);
            var mode = "soft";
            var transport = new Routing(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                if (path.EndsWith("/session")) return Json(new SessionInfo("a", "fixture"));
                if (path.EndsWith("/snapshot")) return Json(snapshot);
                if (path.EndsWith("/calendar")) return Json(new CalendarState(1, "a", DateTimeOffset.UtcNow, snapshot.Events, new(), new(), null));
                if (path.Contains("/calendar-sync/"))
                {
                    var operation = path[(path.LastIndexOf('/') + 1)..];
                    var body = request.Content!.ReadAsStringAsync().GetAwaiter().GetResult();
                    var command = JsonSerializer.Deserialize<CalendarSyncCommand>(body, Wire.Json)!;
                    const string stamp = "2026-12-23T11:00:00+08:00";
                    if (command.Action == "delete")
                    {
                        if (mode == "soft")
                        {
                            var target = snapshot.Events.Single(e => e.Id == command.EventId);
                            return Json(new
                            {
                                schema_version = 1, user_id = "a", operation_id = operation, server_time = stamp,
                                @event = target with { DeletedAt = DateTimeOffset.Parse(stamp) }
                            });
                        }
                        if (mode == "legacy")
                            return Json(new { schema_version = 1, user_id = "a", operation_id = operation, server_time = stamp, deleted_id = command.EventId });
                        return Json(new { schema_version = 1, user_id = "a", operation_id = operation, server_time = stamp });
                    }
                    return Json(new { schema_version = 1, user_id = "a", operation_id = operation, server_time = stamp });
                }
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            });
            using var repo = new WorkspaceRepository(cache, address => new NativeApi(address, transport));
            await repo.RestoreAsync();
            check(repo.Current!.Events.Count == 4, "synthetic snapshot with repeat and plain events restored");

            var series = repo.Current.Events.Single(e => e.Id == "series");
            await repo.DeleteEventQueuedAsync(series);
            var projected = repo.Current!.Events.SingleOrDefault(e => e.Id == "series");
            check(projected?.DeletedAt != null && projected.RepeatCompletions.ContainsKey("2026-12-23"),
                "queued repeat delete soft-deletes locally and keeps completions");
            check(!CalendarProjection.EventsForDay(repo.Current.Events, day, workStart, workEnd)
                    .Any(e => e.Id == "series" || e.Id.StartsWith("series~", StringComparison.Ordinal)),
                "queued delete hides the series from the active calendar");
            check(CalendarProjection.EventsForDay(repo.Current.Events, day, workStart, workEnd, includeDeleted: true)
                    .Any(e => e.Id == "series~2026-12-23" && e.CompletedAt != null),
                "queued delete keeps the completed occurrence in history");
            await repo.FlushSyncAsync();
            var confirmed = repo.Current!.Events.SingleOrDefault(e => e.Id == "series");
            check(repo.PendingSyncCount == 0 && confirmed?.DeletedAt != null && confirmed.RepeatCompletions.ContainsKey("2026-12-23"),
                "soft-delete receipt keeps the series and its completions");

            mode = "legacy";
            await repo.DeleteEventQueuedAsync(repo.Current.Events.Single(e => e.Id == "series2"));
            await repo.FlushSyncAsync();
            var legacy = repo.Current!.Events.SingleOrDefault(e => e.Id == "series2");
            check(repo.PendingSyncCount == 0 && legacy?.DeletedAt != null && legacy.RepeatCompletions.ContainsKey("2026-12-23"),
                "legacy deleted_id receipt still soft-deletes a repeat series locally");

            mode = "legacy";
            await repo.DeleteEventQueuedAsync(repo.Current.Events.Single(e => e.Id == "plain"));
            check(repo.Current.Events.All(e => e.Id != "plain"), "queued plain delete removes the event immediately");
            await repo.FlushSyncAsync();
            check(repo.Current.Events.All(e => e.Id != "plain") && repo.PendingSyncCount == 0,
                "plain delete receipt keeps the event removed");

            mode = "bad";
            await repo.DeleteEventQueuedAsync(repo.Current.Events.Single(e => e.Id == "plain2"));
            await repo.FlushSyncAsync();
            check(repo.PendingSyncCount == 1 && repo.Current.Events.All(e => e.Id != "plain2"),
                "an incomplete delete receipt keeps the command queued and the event hidden");
            await repo.LogoutAsync();
        }
        finally
        {
            for (int attempt = 0; attempt < 5; attempt++)
            {
                try { Directory.Delete(dir, true); break; }
                catch (IOException) { System.Threading.Thread.Sleep(100); }
            }
        }
    }

    static HttpResponseMessage Json<T>(T value) => new(HttpStatusCode.OK)
    {
        Content = new StringContent(JsonSerializer.Serialize(value, Wire.Json), Encoding.UTF8, "application/json")
    };

    sealed class Routing(Func<HttpRequestMessage, Task<HttpResponseMessage>> callback) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken) =>
            callback(request);
    }
}
