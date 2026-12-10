using System.IO;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using AwesomeInterview.NativeDemo.Data;

internal static class CalendarLiveSyncChecks
{
    internal static async Task RunAsync(Action<bool, string> check)
    {
        var revisions = new List<string>();
        using (var api = new NativeApi("https://example.test/", new Routing(request =>
        {
            check(request.RequestUri == new Uri("https://example.test/api/mobile/v1/sync/events") &&
                request.Headers.Accept.Single().MediaType == "text/event-stream", "live sync uses the configured origin and SSE media type");
            return Task.FromResult(EventStream(": heartbeat\r\n\r\n" + Frame("0") +
                "event: unrelated\ndata: ignored\n\n" + Frame("42") + "event: calendar\ndata: {\"revision\":\"43\"}"));
        })))
            await api.ReadCalendarEventsAsync(revisions.Add, CancellationToken.None);
        check(revisions.SequenceEqual(new[] { "0", "42" }), "SSE dispatches complete calendar frames and skips heartbeats");

        string directory = Path.Combine(Path.GetTempPath(), "awesome-calendar-live-" + Guid.NewGuid());
        const string Server = "https://example.test/";
        var cache = new AccountCache(directory);
        var now = DateTimeOffset.UtcNow;
        var snapshot = new Snapshot
        {
            SchemaVersion = 1, UserId = "a", ServerTime = now,
            Events = [], Todos = [], Ideas = [], Experiences = [new ExperienceData { Id = "note", OwnerId = "a", Title = "note" }]
        };
        var calendar = new CalendarState(1, "a", now,
            [new EventData { Id = "voice", OwnerId = "a", Title = "Voice schedule", Type = "personal", StartAt = now, EndAt = now.AddHours(1) }],
            [new TodoData("todo", "a", "Todo", DateOnly.FromDateTime(now.Date), null, now, now)],
            [new IdeaData("idea", "a", "Idea", "", [], "pending", now, now)],
            new ProfileData("a", null, null, "08:00", "18:00"));

        try
        {
            await cache.SaveConnectionAsync(new(Server, "a", "fixture-session"));
            await cache.SaveSnapshotAsync(Server, snapshot);
            var enteredSnapshot = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var releaseSnapshot = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var enteredStream = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var projected = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            int calendarReads = 0;
            int attempts = 0;
            var reconnected = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            using var repository = new WorkspaceRepository(cache, address => new NativeApi(address, new Routing(async request =>
            {
                switch (request.RequestUri!.AbsolutePath)
                {
                    case "/api/mobile/v1/session": return Json(new SessionInfo("a", "csrf"));
                    case "/api/mobile/v1/snapshot":
                        enteredSnapshot.TrySetResult();
                        await releaseSnapshot.Task;
                        return Json(snapshot);
                    case "/api/mobile/v1/sync/events":
                        if (Interlocked.Increment(ref attempts) > 1) reconnected.TrySetResult();
                        enteredStream.TrySetResult();
                        return EventStream(Frame("0") + Frame("41") + Frame("42"));
                    case "/api/mobile/v1/calendar":
                        Interlocked.Increment(ref calendarReads);
                        return Json(calendar);
                    default: return new HttpResponseMessage(HttpStatusCode.NoContent);
                }
            })));
            repository.Changed += () =>
            {
                if (!repository.Busy && repository.Current?.Events.SingleOrDefault()?.Id == "voice") projected.TrySetResult();
            };
            await repository.RestoreAsync();
            var owner = repository.CalendarSubscriptionApi!;
            var snapshotWork = repository.SynchronizeInBackgroundAsync();
            await enteredSnapshot.Task.WaitAsync(TimeSpan.FromSeconds(5));
            using var cancel = new CancellationTokenSource(TimeSpan.FromSeconds(10));
            var work = new CalendarLiveSync(repository, owner, () => true).RunAsync(cancel.Token);
            try
            {
                await enteredStream.Task.WaitAsync(TimeSpan.FromSeconds(5));
                check(repository.Busy && calendarReads == 0, "live subscription starts during a full sync and waits to apply its invalidation");
                releaseSnapshot.SetResult();
                await snapshotWork;
                await projected.Task.WaitAsync(TimeSpan.FromSeconds(5));
                check(repository.Current is { } updated && updated.Todos.Single().Id == "todo" && updated.Ideas.Single().Id == "idea" &&
                    updated.Experiences.Single().Id == "note", "calendar hint reloads events, todos and ideas while retaining notes");
                await reconnected.Task.WaitAsync(TimeSpan.FromSeconds(5));
                await Task.Delay(400);
                check(calendarReads == 1, "a burst and reconnect with the same revision share one calendar read");
            }
            finally
            {
                releaseSnapshot.TrySetResult();
                await cancel.CancelAsync();
                await work.WaitAsync(TimeSpan.FromSeconds(5));
            }
            await repository.LogoutAsync();
            check(repository.CalendarSubscriptionApi == null &&
                !await repository.RevalidateCalendarAsync(owner, CancellationToken.None) && calendarReads == 1,
                "retired account hints cannot refresh after logout");

            foreach (bool supportsRevision in new[] { true, false })
            {
                await cache.SaveConnectionAsync(new(Server, "a", "fixture-session"));
                await cache.SaveSnapshotAsync(Server, snapshot);
                int versionReads = 0;
                int sessionReads = 0;
                using var fallback = new WorkspaceRepository(cache, address => new NativeApi(address, new Routing(request =>
                {
                    var path = request.RequestUri!.AbsolutePath;
                    if (path == "/api/mobile/v1/sync/version")
                    {
                        Interlocked.Increment(ref versionReads);
                        return Task.FromResult(supportsRevision ? Json(new { revision = "42" }) : new HttpResponseMessage(HttpStatusCode.NotFound));
                    }
                    return Task.FromResult(path switch
                    {
                        "/api/mobile/v1/session" when supportsRevision && Interlocked.Increment(ref sessionReads) == 1 =>
                            new HttpResponseMessage(HttpStatusCode.ServiceUnavailable),
                        "/api/mobile/v1/session" => Json(new SessionInfo("a", "csrf")),
                        "/api/mobile/v1/sync/events" => new HttpResponseMessage(supportsRevision ? HttpStatusCode.ServiceUnavailable : HttpStatusCode.NotFound),
                        "/api/mobile/v1/calendar" => Json(calendar),
                        _ => new HttpResponseMessage(HttpStatusCode.NoContent)
                    });
                })));
                await fallback.RestoreAsync();
                if (supportsRevision)
                    check(!fallback.Online && fallback.Api!.Session == null && fallback.CalendarSubscriptionApi == fallback.Api,
                        "restored offline cache can subscribe with its saved cookie before waiting for a full refresh");
                var received = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
                fallback.Changed += () =>
                {
                    if (!fallback.Busy && fallback.Current?.Events.Count == 1) received.TrySetResult();
                };
                using var lifetime = new CancellationTokenSource(TimeSpan.FromSeconds(10));
                var live = new CalendarLiveSync(fallback, fallback.CalendarSubscriptionApi!, () => !supportsRevision).RunAsync(lifetime.Token);
                try
                {
                    await received.Task.WaitAsync(TimeSpan.FromSeconds(5));
                    check(versionReads == 1, supportsRevision ? "tray falls back to a lightweight version probe when SSE is unavailable" :
                        "visible schedule on a legacy server falls back to a targeted calendar read");
                    if (supportsRevision)
                        check(sessionReads == 2 && fallback.Online && fallback.Api!.Session?.UserId == "a",
                            "fallback revalidates the restored cookie owner before applying the calendar");
                }
                finally
                {
                    await lifetime.CancelAsync();
                    await live.WaitAsync(TimeSpan.FromSeconds(5));
                    await fallback.LogoutAsync();
                }
            }
        }
        finally
        {
            foreach (var file in Directory.GetFiles(directory)) File.Delete(file);
            Directory.Delete(directory);
        }
    }

    static string Frame(string revision) => $"event: calendar\nid: {revision}\ndata: {{\"revision\":\"{revision}\"}}\n\n";
    static HttpResponseMessage EventStream(string body) => new(HttpStatusCode.OK)
    {
        Content = new StringContent(body, Encoding.UTF8, "text/event-stream")
    };
    static HttpResponseMessage Json<T>(T value) => new(HttpStatusCode.OK)
    {
        Content = new StringContent(JsonSerializer.Serialize(value, Wire.Json), Encoding.UTF8, "application/json")
    };
}
