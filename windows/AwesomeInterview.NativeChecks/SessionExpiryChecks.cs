using System.IO;
using System.Net;
using System.Net.Http;
using System.Reflection;
using System.Text;
using System.Text.Json;
using AwesomeInterview.NativeDemo.Data;

static class SessionExpiryChecks
{
    const string Server = "https://issue12.test/";
    const string UserId = "fixture";
    const string LoginName = "fixture@example.test";
    const string Password = "dummy-check-value-1207";
    const string StampText = "2026-12-15T10:00:00+08:00";
    const string SeedTodoId = "6b1f1e2a-3c4d-5e6f-8a9b-0c1d2e3f4a5b";
    static readonly DateTimeOffset Stamp = DateTimeOffset.Parse(StampText);

    static readonly EventData SeedEvent = new()
    {
        Id = "seed-event", OwnerId = UserId, Type = "personal", Title = "既有日程",
        StartAt = DateTimeOffset.Parse("2026-12-16T09:00:00+08:00"),
        EndAt = DateTimeOffset.Parse("2026-12-16T10:00:00+08:00"),
        Timezone = "Asia/Shanghai", Priority = 10, PriorityScale = 20,
        CreatedAt = Stamp, UpdatedAt = Stamp
    };
    static readonly TodoData SeedTodo = new(SeedTodoId, UserId, "既有待办", new DateOnly(2026, 12, 16), null, Stamp, Stamp);
    static readonly IdeaData SeedIdea = new("seed-idea", UserId, "既有点子", "备注", new(), "pending", Stamp, Stamp);
    static readonly ProfileData SeedProfile = new(UserId, "合成用户", "fixture@example.test", "08:00", "18:00");

    public static async Task Run(Action<bool, string> check)
    {
        await OfflineQueueNoticeAndRecovery(check);
        await ExpiredQueueNoticeAndRelogin(check, remembered: false);
        await ExpiredQueueNoticeAndRelogin(check, remembered: true);
        await QueueWriteUnauthorizedThenRelogin(check);
        await OfflineTodoKeepsSession(check);
        await ServerAuthFailureDuringTodo(check);
        await NonAuthServerFailureDuringTodoKeepsSession(check);
    }

    static Snapshot SeedSnapshot() => new()
    {
        SchemaVersion = 1, UserId = UserId, ServerTime = DateTimeOffset.UtcNow,
        Events = new() { SeedEvent }, Experiences = new(),
        Todos = new() { SeedTodo }, Ideas = new() { SeedIdea }
    };

    static string NewDirectory(string purpose) =>
        Path.Combine(Path.GetTempPath(), $"awesome-session-{purpose}-{Guid.NewGuid():N}");

    static void Cleanup(string directory)
    {
        // A failed assertion can escape while the repository still persists its queue, so
        // cleanup must not replace the real failure with a transient "directory not empty".
        for (int attempt = 0; attempt < 20; attempt++)
        {
            try
            {
                if (!Directory.Exists(directory)) return;
                foreach (var file in Directory.GetFiles(directory)) File.Delete(file);
                Directory.Delete(directory);
                return;
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
                Thread.Sleep(50);
            }
        }
    }

    static NativeApi CreateApi(string address, HttpMessageHandler transport)
    {
        var api = new NativeApi(address, transport);
        // The injected handler bypasses HttpClientHandler's cookie jar; stand in for the guest
        // CSRF and session cookies a real server sets during login.
        var cookies = (CookieContainer)typeof(NativeApi)
            .GetField("cookies", BindingFlags.Instance | BindingFlags.NonPublic)!.GetValue(api)!;
        cookies.Add(api.Server, new Cookie("schedule_guest_csrf", "test"));
        api.RestoreCookie("fixture-session");
        return api;
    }

    static HttpResponseMessage Json<T>(T value) => new(HttpStatusCode.OK)
    {
        Content = new StringContent(JsonSerializer.Serialize(value, Wire.Json), Encoding.UTF8, "application/json")
    };

    static HttpResponseMessage AckCalendar(string operation, string body)
    {
        var command = JsonSerializer.Deserialize<CalendarSyncCommand>(body, Wire.Json)!;
        var payload = command.Event;
        var eventBody = new Dictionary<string, object?>
        {
            ["id"] = command.EventId,
            ["type"] = payload?.Type ?? SeedEvent.Type,
            ["title"] = payload?.Title ?? SeedEvent.Title,
            ["start_at"] = payload?.StartAt ?? SeedEvent.StartAt,
            ["end_at"] = payload?.EndAt ?? SeedEvent.EndAt,
            ["timezone"] = payload?.Timezone ?? SeedEvent.Timezone,
            ["priority"] = payload?.Priority ?? command.Priority ?? SeedEvent.Priority,
            ["priority_scale"] = 20
        };
        if (command.Action == "completion" && command.Completed == true) eventBody["completed_at"] = Stamp;
        return Json(new
        {
            schema_version = 1, user_id = UserId, operation_id = operation, server_time = StampText,
            @event = eventBody
        });
    }

    static HttpResponseMessage AckIdea(string operation, string body)
    {
        var command = JsonSerializer.Deserialize<IdeaSyncCommand>(body, Wire.Json)!;
        return Json(new
        {
            schema_version = 1, user_id = UserId, operation_id = operation, server_time = StampText,
            idea = new
            {
                id = command.IdeaId, title = command.Title, note = command.Note,
                reference_links = command.ReferenceLinks,
                status = command.Action == "abandon" ? "abandoned" : "pending",
                created_at = StampText, updated_at = StampText
            }
        });
    }

    static bool IsExpiredNotice(string message) =>
        message.Contains("同一账号重新登录后自动同步") && !message.Contains("联网后自动同步");

    // Valid session plus a dropped network: queued saves keep the reconnect promise and flush
    // automatically once connectivity returns, without asking for another login.
    static async Task OfflineQueueNoticeAndRecovery(Action<bool, string> check)
    {
        var directory = NewDirectory("offline");
        var cache = new AccountCache(directory);
        bool offline = false;
        TaskCompletionSource? heldWrite = null;
        int writes = 0;
        try
        {
            await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
            using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                if (path.EndsWith("/session"))
                {
                    if (offline) throw new HttpRequestException("offline fixture");
                    return Json(new SessionInfo(UserId, "fixture"));
                }
                if (path.EndsWith("/snapshot"))
                {
                    if (offline) throw new HttpRequestException("offline fixture");
                    return Json(SeedSnapshot());
                }
                if (path.EndsWith("/calendar"))
                {
                    if (offline) throw new HttpRequestException("offline fixture");
                    return Json(new CalendarState(1, UserId, DateTimeOffset.UtcNow,
                        new() { SeedEvent }, new() { SeedTodo }, new() { SeedIdea }, SeedProfile));
                }
                if (path.Contains("/calendar-sync/") || path.Contains("/idea-sync/"))
                {
                    if (heldWrite != null) await heldWrite.Task;
                    if (offline) throw new HttpRequestException("offline fixture");
                    var operation = path[(path.LastIndexOf('/') + 1)..];
                    var body = await request.Content!.ReadAsStringAsync();
                    writes++;
                    return path.Contains("/calendar-sync/") ? AckCalendar(operation, body) : AckIdea(operation, body);
                }
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            })));
            await repo.RestoreAsync();
            check(repo.Online && !repo.RequiresSignIn, "offline fixture restores a valid session");

            offline = true;
            await repo.SynchronizeInBackgroundAsync();
            check(!repo.Online && !repo.RequiresSignIn, "a network failure leaves a valid session offline instead of expired");

            heldWrite = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            await repo.SaveEventQueuedAsync(new CalendarEventPayload
            {
                Title = "离线新建日程", Type = "personal",
                StartAt = DateTimeOffset.Parse("2026-12-17T09:00:00+08:00"),
                EndAt = DateTimeOffset.Parse("2026-12-17T10:00:00+08:00")
            }, null);
            check(repo.Message == "已保存到本机，联网后自动同步。" && !repo.RequiresSignIn,
                "an offline event save promises sync after reconnect rather than a new login");
            check(repo.PendingSyncCount == 1, "an offline event save stays in the local queue");
            heldWrite.TrySetResult();
            await repo.FlushSyncAsync();
            check(!repo.Online && !repo.RequiresSignIn && repo.PendingSyncCount == 1 &&
                  repo.Message == "已保存到本机，联网后自动同步。",
                "a failed offline flush keeps the session valid, the queued save and its reconnect notice intact");
            heldWrite = null;

            heldWrite = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            await repo.SetPriorityQueuedAsync(SeedEvent, 15);
            check(repo.Message == "已保存到本机，联网后自动同步。" && repo.PendingSyncCount == 2 && !repo.RequiresSignIn,
                "an offline priority change uses the reconnect message and stays queued");
            heldWrite.TrySetResult();
            await repo.FlushSyncAsync();
            heldWrite = null;

            heldWrite = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            await repo.SaveIdeaQueuedAsync("离线的点子", "备注", new());
            check(repo.Message == "已保存到本机，联网后自动同步。" && repo.PendingSyncCount == 3 && !repo.RequiresSignIn,
                "an offline idea save uses the reconnect message and stays queued");
            heldWrite.TrySetResult();
            await repo.FlushSyncAsync();
            heldWrite = null;

            offline = false;
            foreach (var item in repo.SyncItems) item.NextAttempt = 0;
            await repo.SyncNowAsync();
            check(repo.Online && !repo.RequiresSignIn && repo.PendingSyncCount == 0 && writes == 3,
                "restoring the network flushes offline queued edits once without a new login");
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }
    }

    // Expired session: queued saves must ask for the same account, never promise online-only
    // sync, survive a recovering network, and flush exactly once after that account signs in.
    static async Task ExpiredQueueNoticeAndRelogin(Action<bool, string> check, bool remembered)
    {
        var suffix = remembered ? " (remembered login)" : "";
        var directory = NewDirectory(remembered ? "expired-remembered" : "expired");
        var cache = new AccountCache(directory);
        bool sessionExpired = false;
        var requests = new List<string>();
        var writes = new List<string>();
        try
        {
            await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
            using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                requests.Add(path);
                if (path == "/auth/login" && request.Method == HttpMethod.Get)
                    return new HttpResponseMessage(HttpStatusCode.OK);
                if (path == "/auth/login")
                {
                    var form = await request.Content!.ReadAsStringAsync();
                    if (!form.Contains("identifier=fixture%40example.test") || !form.Contains("password=" + Password))
                        return new HttpResponseMessage(HttpStatusCode.Unauthorized);
                    sessionExpired = false;
                    return new HttpResponseMessage(HttpStatusCode.SeeOther);
                }
                if (path.EndsWith("/session"))
                    return sessionExpired ? new HttpResponseMessage(HttpStatusCode.Unauthorized) : Json(new SessionInfo(UserId, "fixture"));
                if (path.EndsWith("/snapshot"))
                    return sessionExpired ? new HttpResponseMessage(HttpStatusCode.Unauthorized) : Json(SeedSnapshot());
                if (path.EndsWith("/calendar"))
                    return sessionExpired ? new HttpResponseMessage(HttpStatusCode.Unauthorized)
                        : Json(new CalendarState(1, UserId, DateTimeOffset.UtcNow,
                            new() { SeedEvent }, new() { SeedTodo }, new() { SeedIdea }, SeedProfile));
                if (path.Contains("/calendar-sync/") || path.Contains("/idea-sync/"))
                {
                    var operation = path[(path.LastIndexOf('/') + 1)..];
                    var body = request.Content == null ? "" : await request.Content.ReadAsStringAsync();
                    writes.Add(operation);
                    if (sessionExpired) return new HttpResponseMessage(HttpStatusCode.Unauthorized);
                    return path.Contains("/calendar-sync/") ? AckCalendar(operation, body) : AckIdea(operation, body);
                }
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            })));
            await repo.RestoreAsync();
            check(repo.Online && !repo.RequiresSignIn, $"expired fixture restores a valid session{suffix}");
            if (remembered)
            {
                await repo.LoginAsync(Server, LoginName, Password, rememberPassword: true);
                check(repo.Online && await repo.ReadRememberedLoginAsync() != null,
                    $"remembered credentials are saved before the outage{suffix}");
            }

            sessionExpired = true;
            await repo.SynchronizeInBackgroundAsync();
            check(!repo.Online && repo.RequiresSignIn && IsExpiredNotice(repo.Message),
                $"an HTTP 401 background refresh expires the session and requests a same-account login{suffix}");

            var createdEvent = await repo.SaveEventQueuedAsync(new CalendarEventPayload
            {
                Title = "过期时新建日程", Type = "personal",
                StartAt = DateTimeOffset.Parse("2026-12-18T09:00:00+08:00"),
                EndAt = DateTimeOffset.Parse("2026-12-18T10:00:00+08:00")
            }, null);
            check(IsExpiredNotice(repo.Message) && repo.PendingSyncCount == 1,
                $"an expired event save asks for the same account instead of promising online sync{suffix}");
            await repo.SetPriorityQueuedAsync(SeedEvent, 15);
            check(IsExpiredNotice(repo.Message) && repo.PendingSyncCount == 2,
                $"an expired priority change keeps the same-account login notice{suffix}");
            await repo.CompleteEventQueuedAsync(SeedEvent);
            check(IsExpiredNotice(repo.Message) && repo.PendingSyncCount == 3,
                $"an expired completion keeps the same-account login notice{suffix}");
            var createdIdea = await repo.SaveIdeaQueuedAsync("过期时的新点子", "备注", new());
            check(IsExpiredNotice(repo.Message) && repo.PendingSyncCount == 4,
                $"an expired idea save keeps the same-account login notice{suffix}");
            await repo.AbandonIdeaQueuedAsync(SeedIdea);
            check(IsExpiredNotice(repo.Message) && repo.PendingSyncCount == 5,
                $"an expired idea abandon keeps the same-account login notice{suffix}");
            var queued = repo.SyncItems.Select(item => item.Id).ToHashSet();
            check(writes.Count == 0, $"no queue write is sent while the session is expired{suffix}");

            var before = requests.Count;
            await repo.FlushSyncAsync();
            await repo.SynchronizeInBackgroundAsync();
            await repo.SyncNowAsync();
            check(requests.Count == before && writes.Count == 0 && repo.PendingSyncCount == 5 &&
                  repo.RequiresSignIn && IsExpiredNotice(repo.Message),
                $"a recovering network without a new login leaves the queue untouched and the expiry notice intact{suffix}");

            // Even a queued edit carrying a backoff from an earlier offline write must flush
            // as soon as the same account signs in again.
            await repo.FlushCacheAsync();
            var persistedQueue = (await cache.ReadOutboxAsync(Server, UserId))!;
            persistedQueue.Items[0].NextAttempt = DateTimeOffset.UtcNow.AddMinutes(5).ToUnixTimeMilliseconds();
            await cache.SaveOutboxAsync(Server, UserId, persistedQueue);

            if (remembered) await repo.LoginRememberedAsync();
            else await repo.LoginAsync(Server, LoginName, Password);
            check(repo.Online && !repo.RequiresSignIn && repo.PendingSyncCount == 0,
                $"signing in with the same account automatically flushes the queued edits{suffix}");
            check(writes.Count == queued.Count && writes.ToHashSet().SetEquals(queued) && writes.Distinct().Count() == writes.Count,
                $"each queued operation is submitted exactly once after re-login{suffix}");
            check(!IsExpiredNotice(repo.Message) && repo.Message.Contains("同步"),
                $"a successful re-login replaces the expiry notice with the sync result{suffix}");
            check(repo.Current!.Events.Any(e => e.Id == createdEvent) && repo.Current.Events.Any(e => e.Id == SeedEvent.Id) &&
                  repo.Current.Ideas.Any(i => i.Id == createdIdea) && repo.Current.Ideas.Any(i => i.Id == SeedIdea.Id && i.Status == "abandoned"),
                $"re-login projects the queued calendar and idea edits without duplicates{suffix}");

            var afterWrites = writes.Count;
            await repo.SyncNowAsync();
            await repo.FlushSyncAsync();
            await repo.SynchronizeInBackgroundAsync();
            check(writes.Count == afterWrites && repo.PendingSyncCount == 0,
                $"additional sync attempts after the flush do not resubmit acknowledged operations{suffix}");
            await repo.FlushCacheAsync();
            var persisted = await cache.ReadOutboxAsync(Server, UserId);
            check(persisted == null || persisted.Items.Count == 0, $"the acknowledged queue is cleared from disk{suffix}");
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }
    }

    // The 401 can also arrive on the queue write itself; the item stays auth-blocked and the
    // later same-account login replays it exactly once.
    static async Task QueueWriteUnauthorizedThenRelogin(Action<bool, string> check)
    {
        var directory = NewDirectory("write-401");
        var cache = new AccountCache(directory);
        bool sessionExpired = false;
        bool failWrite = false;
        var writes = new List<string>();
        var requests = new List<string>();
        try
        {
            await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
            using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                requests.Add(path);
                if (path == "/auth/login" && request.Method == HttpMethod.Get)
                    return new HttpResponseMessage(HttpStatusCode.OK);
                if (path == "/auth/login")
                {
                    sessionExpired = false;
                    failWrite = false;
                    return new HttpResponseMessage(HttpStatusCode.SeeOther);
                }
                if (path.EndsWith("/session"))
                    return sessionExpired ? new HttpResponseMessage(HttpStatusCode.Unauthorized) : Json(new SessionInfo(UserId, "fixture"));
                if (path.EndsWith("/snapshot"))
                    return sessionExpired ? new HttpResponseMessage(HttpStatusCode.Unauthorized) : Json(SeedSnapshot());
                if (path.EndsWith("/calendar"))
                    return sessionExpired ? new HttpResponseMessage(HttpStatusCode.Unauthorized)
                        : Json(new CalendarState(1, UserId, DateTimeOffset.UtcNow,
                            new() { SeedEvent }, new() { SeedTodo }, new() { SeedIdea }, SeedProfile));
                if (path.Contains("/calendar-sync/") || path.Contains("/idea-sync/"))
                {
                    var operation = path[(path.LastIndexOf('/') + 1)..];
                    var body = await request.Content!.ReadAsStringAsync();
                    writes.Add(operation);
                    if (failWrite || sessionExpired)
                    {
                        sessionExpired = true;
                        return new HttpResponseMessage(HttpStatusCode.Unauthorized);
                    }
                    return path.Contains("/calendar-sync/") ? AckCalendar(operation, body) : AckIdea(operation, body);
                }
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            })));
            await repo.RestoreAsync();
            failWrite = true;
            await repo.SaveEventQueuedAsync(new CalendarEventPayload
            {
                Title = "写入时过期", Type = "personal",
                StartAt = DateTimeOffset.Parse("2026-12-19T09:00:00+08:00"),
                EndAt = DateTimeOffset.Parse("2026-12-19T10:00:00+08:00")
            }, null);
            await repo.FlushSyncAsync();
            check(repo.RequiresSignIn && !repo.Online && repo.PendingSyncCount == 1 &&
                  repo.SyncItems.Single().State == SyncStates.Auth && IsExpiredNotice(repo.Message),
                "a server 401 during queue sync preserves the edit as auth-blocked and requests the same-account login");
            check(writes.Count == 1, "the rejected queue write is attempted once instead of retried immediately");

            await repo.SaveIdeaQueuedAsync("等待重新登录的点子", "", new());
            check(IsExpiredNotice(repo.Message) && repo.PendingSyncCount == 2 && writes.Count == 1,
                "a later save while auth-blocked keeps the expiry notice and does not send the queue");

            var before = requests.Count;
            await repo.SynchronizeInBackgroundAsync();
            await repo.SyncNowAsync();
            await repo.FlushSyncAsync();
            check(requests.Count == before && writes.Count == 1 && repo.PendingSyncCount == 2,
                "a recovering network without a new login leaves the auth-blocked queue untouched");

            var queued = repo.SyncItems.Select(item => item.Id).ToHashSet();
            await repo.LoginAsync(Server, LoginName, Password);
            check(repo.Online && !repo.RequiresSignIn && repo.PendingSyncCount == 0 &&
                  writes.Count == queued.Count + 1 && writes.Skip(1).ToHashSet().SetEquals(queued),
                "re-login with the same account flushes the auth-blocked item and the new save exactly once");
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }
    }

    // Dated tasks now use the durable outbox: network loss or an expired session never drops an
    // edit and never expires a still-valid session; reconnect or re-login replays them once.
    static async Task OfflineTodoKeepsSession(Action<bool, string> check)
    {
        var directory = NewDirectory("todo-offline");
        var cache = new AccountCache(directory);
        bool offline = false;
        bool sessionExpired = false;
        var todos = new TodoSyncServer(UserId, Stamp).Seed(SeedTodo.Id, SeedTodo.Title, SeedTodo.DueDate);
        var requests = new List<string>();
        try
        {
            await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
            using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                requests.Add(path);
                if (path == "/auth/login" && request.Method == HttpMethod.Get)
                    return new HttpResponseMessage(HttpStatusCode.OK);
                if (path == "/auth/login")
                {
                    sessionExpired = false;
                    return new HttpResponseMessage(HttpStatusCode.SeeOther);
                }
                if (path.Contains("/todo-sync/"))
                {
                    if (offline) throw new HttpRequestException("offline fixture");
                    if (sessionExpired) return new HttpResponseMessage(HttpStatusCode.Unauthorized);
                    return todos.Handle(request);
                }
                if (path.EndsWith("/session"))
                {
                    if (offline) throw new HttpRequestException("offline fixture");
                    return sessionExpired ? new HttpResponseMessage(HttpStatusCode.Unauthorized) : Json(new SessionInfo(UserId, "fixture"));
                }
                if (path.EndsWith("/snapshot"))
                {
                    if (offline) throw new HttpRequestException("offline fixture");
                    return sessionExpired ? new HttpResponseMessage(HttpStatusCode.Unauthorized) : Json(SeedSnapshot());
                }
                if (path.EndsWith("/calendar"))
                {
                    if (offline) throw new HttpRequestException("offline fixture");
                    return Json(new CalendarState(1, UserId, DateTimeOffset.UtcNow,
                        new() { SeedEvent }, new() { SeedTodo }, new() { SeedIdea }, SeedProfile));
                }
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            })));
            await repo.RestoreAsync();
            check(repo.Online && repo.Api?.Session != null, "todo fixture holds an authenticated session");

            offline = true;
            await repo.SynchronizeInBackgroundAsync();
            check(!repo.Online && !repo.RequiresSignIn && repo.Api?.Session != null,
                "an offline background refresh keeps the restored cookie without expiring the session");

            var saved = await repo.SaveTodoAsync("离线待办", new DateOnly(2026, 12, 16));
            await repo.FlushSyncAsync();
            var createItem = repo.SyncItems.Single();
            check(saved.Id == DeterministicIds.TodoCreate(UserId, createItem.Id) && saved.Title == "离线待办" &&
                  saved.DueDate == new DateOnly(2026, 12, 16) && saved.CompletedAt == null &&
                  repo.Current!.Todos.Any(item => item.Id == saved.Id && item.Title == "离线待办" && item.CompletedAt == null),
                "an offline todo create returns an optimistic deterministic record and queued projection");
            check(repo.PendingSyncCount == 1 && createItem.State == SyncStates.Pending && createItem.Attempts == 1 &&
                  !repo.RequiresSignIn && !repo.Online && todos.Calls.Count == 0 &&
                  repo.Message == "已保存到本机，联网后自动同步。",
                "a failed offline todo flush keeps the session valid, the queued create and its reconnect notice intact");

            var completed = await repo.CompleteTodoAsync(saved);
            await repo.FlushSyncAsync();
            check(completed.CompletedAt != null && repo.Current!.Todos.Single(item => item.Id == saved.Id).CompletedAt != null &&
                  repo.PendingSyncCount == 2 && !repo.RequiresSignIn && todos.Calls.Count == 0,
                "completing a todo offline toggles the optimistic projection and queues one completion");

            await repo.DeleteTodoAsync(completed);
            await repo.FlushSyncAsync();
            check(repo.Current!.Todos.All(item => item.Id != saved.Id) &&
                  repo.Current.Todos.Any(item => item.Id == SeedTodo.Id) &&
                  repo.PendingSyncCount == 3 && !repo.RequiresSignIn && todos.Calls.Count == 0,
                "deleting a todo offline removes the optimistic row, keeps other todos and queues the delete");
            check(createItem.Command.GetProperty("action").GetString() == "create" &&
                  createItem.Command.GetProperty("todo_id").GetString() == saved.Id &&
                  repo.SyncItems.All(item => item.Endpoint == SyncQueueRules.TodoEndpoint),
                "offline todo commands target todo-sync with the deterministic create id");

            offline = false;
            var queued = repo.SyncItems.Select(item => item.Id).ToArray();
            foreach (var item in repo.SyncItems) item.NextAttempt = 0;
            await repo.SyncNowAsync();
            check(repo.Online && !repo.RequiresSignIn && repo.PendingSyncCount == 0 && todos.Calls.Count == 3 &&
                  todos.Calls.Select(call => call.Operation).SequenceEqual(queued) &&
                  todos.Calls.Select(call => call.Command.Action).SequenceEqual(new[] { "create", "completion", "delete" }),
                "reconnecting flushes the three queued todo commands once and applies their receipts in order");
            check(!todos.Todos.ContainsKey(saved.Id) && repo.Current!.Todos.Any(item => item.Id == SeedTodo.Id),
                "todo receipts keep the confirmed base and remove the acknowledged optimistic row");
            await repo.FlushCacheAsync();
            var cleared = await cache.ReadOutboxAsync(Server, UserId);
            check(cleared == null || cleared.Items.Count == 0, "the acknowledged todo queue is cleared from disk");

            sessionExpired = true;
            await repo.SynchronizeInBackgroundAsync();
            check(repo.RequiresSignIn && !repo.Online && IsExpiredNotice(repo.Message),
                "a later server 401 expires the session");
            var beforeExpired = todos.Calls.Count;
            var expiredSaved = await repo.SaveTodoAsync("过期待办", new DateOnly(2026, 12, 16));
            await repo.FlushSyncAsync();
            check(expiredSaved.Title == "过期待办" &&
                  repo.Current!.Todos.Any(item => item.Id == expiredSaved.Id && item.Title == "过期待办") &&
                  repo.PendingSyncCount == 1 && repo.RequiresSignIn && IsExpiredNotice(repo.Message) &&
                  todos.Calls.Count == beforeExpired,
                "an expired-session todo save stays optimistic and local until the same account signs in");
            var expiredItem = repo.SyncItems.Single();
            sessionExpired = false;
            await repo.LoginAsync(Server, LoginName, Password);
            check(repo.Online && !repo.RequiresSignIn && repo.PendingSyncCount == 0 &&
                  todos.Calls.Count == beforeExpired + 1 && todos.Calls[^1].Operation == expiredItem.Id &&
                  todos.Calls[^1].Command.Action == "create" &&
                  repo.Current!.Todos.Any(item => item.Id == expiredSaved.Id && item.Title == "过期待办"),
                "signing in with the same account flushes the expired-session todo create exactly once");
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }
    }

    static async Task ServerAuthFailureDuringTodo(Action<bool, string> check)
    {
        foreach (var status in new[] { HttpStatusCode.Unauthorized, HttpStatusCode.Forbidden })
            foreach (var operation in new[] { "save", "complete", "delete" })
                await RunTodoServerFailure(check, status, operation, expectExpired: true);
    }

    static async Task NonAuthServerFailureDuringTodoKeepsSession(Action<bool, string> check) =>
        await RunTodoServerFailure(check, HttpStatusCode.ServiceUnavailable, "save", expectExpired: false);

    static async Task RunTodoServerFailure(Action<bool, string> check, HttpStatusCode status, string operation, bool expectExpired)
    {
        var directory = NewDirectory($"todo-{(int)status}-{operation}");
        var cache = new AccountCache(directory);
        var todos = new TodoSyncServer(UserId, Stamp).Seed(SeedTodo.Id, SeedTodo.Title, SeedTodo.DueDate);
        todos.RejectStatus = (int)status;
        todos.RejectMessage = "服务端拒绝待办";
        try
        {
            await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
            using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                if (path.Contains("/todo-sync/")) return todos.Handle(request);
                if (path.EndsWith("/session")) return Json(new SessionInfo(UserId, "fixture"));
                if (path.EndsWith("/snapshot")) return Json(SeedSnapshot());
                if (path.EndsWith("/calendar"))
                    return Json(new CalendarState(1, UserId, DateTimeOffset.UtcNow,
                        new() { SeedEvent }, new() { SeedTodo }, new() { SeedIdea }, SeedProfile));
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            })));
            await repo.RestoreAsync();
            check(repo.Online && !repo.RequiresSignIn,
                $"todo server failure fixture restores a valid session ({operation}/{(int)status})");
            TodoData? created = null;
            if (operation == "save") created = await repo.SaveTodoAsync("服务端拒绝", new DateOnly(2026, 12, 16));
            else if (operation == "complete") await repo.CompleteTodoAsync(SeedTodo);
            else await repo.DeleteTodoAsync(SeedTodo);
            var queued = repo.SyncItems.Single();
            await repo.FlushSyncAsync();
            check(todos.Calls.Count == 1 && todos.Calls[0].Operation == queued.Id,
                $"todo {operation} sends the queued command to todo-sync exactly once");
            if (expectExpired)
            {
                check(queued.State == SyncStates.Auth && repo.RequiresSignIn && !repo.Online && IsExpiredNotice(repo.Message),
                    $"server {(int)status} during todo {operation} auth-blocks the change and requests the same-account login");
                var preserved = operation switch
                {
                    "save" => repo.Current!.Todos.Any(item => item.Id == created!.Id && item.Title == "服务端拒绝"),
                    "complete" => repo.Current!.Todos.Single(item => item.Id == SeedTodo.Id).CompletedAt != null,
                    _ => repo.Current!.Todos.All(item => item.Id != SeedTodo.Id)
                };
                check(preserved, $"the optimistic todo {operation} projection is kept while auth-blocked");
                var before = todos.Calls.Count;
                var followUp = await repo.SaveTodoAsync("过期后待办", new DateOnly(2026, 12, 16));
                await repo.FlushSyncAsync();
                check(repo.PendingSyncCount == 2 && followUp.Title == "过期后待办" &&
                      repo.Current!.Todos.Any(item => item.Id == followUp.Id) && todos.Calls.Count == before &&
                      repo.RequiresSignIn && IsExpiredNotice(repo.Message),
                    $"a follow-up todo call after the {(int)status} expiry stays local and keeps the login notice");
            }
            else
            {
                check(queued.State == SyncStates.Pending && queued.Attempts >= 1 && queued.NextAttempt > 0 &&
                      repo.PendingSyncCount == 1 && !repo.RequiresSignIn && !repo.Online &&
                      repo.Message.Contains("数据库暂时不可用") && !repo.Message.Contains("登录已过期") &&
                      created != null && repo.Current!.Todos.Any(item => item.Id == created.Id),
                    "a non-auth todo server failure keeps the session valid, retries later and reports the outage");
            }
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }
    }

    static async Task<ApiFailure?> TodoFailure(Func<Task> action)
    {
        try { await action(); return null; }
        catch (ApiFailure failure) { return failure; }
    }

    sealed class Handler(Func<HttpRequestMessage, Task<HttpResponseMessage>> respond) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellation) => respond(request);
    }
}
