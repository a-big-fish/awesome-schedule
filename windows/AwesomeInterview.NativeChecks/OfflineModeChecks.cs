using System.IO;
using System.Net;
using System.Net.Http;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;
using SkiaSharp;
using Velopack;
using Velopack.Locators;

static class OfflineModeChecks
{
    const string Server = "https://offline-mode.test/";
    const string UserId = "fixture";
    const string LoginName = "fixture@example.test";
    const string Password = "dummy-check-value-offline";
    const string StampText = "2026-12-15T10:00:00+08:00";
    const string SeedTodoId = "6b1f1e2a-3c4d-5e6f-8a9b-0c1d2e3f4a5b";
    const string OfflineFailure = "纯离线模式已开启，不会连接网络。";
    const string PureOfflineNotice = "纯离线模式已开启：仅使用本机缓存与本地队列，关闭并联网后自动同步。";
    const string PureOfflineQueued = "已保存到本机，关闭纯离线模式并联网后自动同步。";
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
        OfflineNetwork.Set(false);
        try
        {
            check(DeterministicIds.TodoCreate("u1", "00000000-0000-0000-0000-000000000001") ==
                  "133c1a1b-80f2-57b9-99d9-c3636c235776",
                "uuid5 todo create id matches the server's todo:{owner}:{operation} vector");
            await OnlineTodoQueueAndReceipts(check);
            await TodoReceiptValidationRetries(check);
            await TodoFailureRetryAndDiscard(check);
            await TodoCascadeAndDiscard(check);
            await OfflineRestoreLegacyAndNoIdentity(check);
            await OfflineBlocksNetworkAndQueues(check);
            await DisableOfflineResetsBackoffAndSyncsOnce(check);
            await DisableOfflineAuthFailureKeepsCache(check);
            await OfflineLogoutClearsLocalAndResetsGate(check);
            await OfflineNoteImageColdStart(check);
            await OfflineStopsTelemetryAndUpdates(check);
        }
        finally { OfflineNetwork.Set(false); }
    }

    static Snapshot SeedSnapshot() => new()
    {
        SchemaVersion = 1, UserId = UserId, ServerTime = DateTimeOffset.UtcNow,
        Events = new() { SeedEvent }, Experiences = new(),
        Todos = new() { SeedTodo }, Ideas = new() { SeedIdea }
    };

    static string NewDirectory(string purpose) =>
        Path.Combine(Path.GetTempPath(), $"awesome-offline-{purpose}-{Guid.NewGuid():N}");

    static void Cleanup(string directory)
    {
        for (int attempt = 0; attempt < 20; attempt++)
        {
            try
            {
                if (!Directory.Exists(directory)) return;
                foreach (var file in Directory.GetFiles(directory)) File.Delete(file);
                Directory.Delete(directory);
                return;
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException) { Thread.Sleep(50); }
        }
    }

    static NativeApi CreateApi(string address, HttpMessageHandler transport)
    {
        var api = new NativeApi(address, transport);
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

    static bool HasBodyProperty(string body, string name)
    {
        using var document = JsonDocument.Parse(body);
        return document.RootElement.TryGetProperty(name, out _);
    }

    static async Task<ApiFailure?> Failure(Func<Task> action)
    {
        try { await action(); return null; }
        catch (ApiFailure failure) { return failure; }
    }

    static async Task<Exception?> Error(Func<Task> action)
    {
        try { await action(); return null; }
        catch (Exception failure) { return failure; }
    }

    static bool IsExpiredNotice(string message) =>
        message.Contains("同一账号重新登录后自动同步") && !message.Contains("联网后自动同步");

    // A pure offline environment starts from a clean network gate and must end that way too.
    static void OnlineCheckpoint(Action<bool, string> check, string name) =>
        check(!OfflineNetwork.IsOffline, name);

    // --- Online todo outbox: deterministic ids, exact todo-sync payloads and confirmed receipts ---
    static async Task OnlineTodoQueueAndReceipts(Action<bool, string> check)
    {
        var directory = NewDirectory("todo-online");
        var cache = new AccountCache(directory);
        var todos = new TodoSyncServer(UserId, Stamp).Seed(SeedTodoId, SeedTodo.Title, SeedTodo.DueDate);
        var requests = new List<string>();
        try
        {
            await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
            using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                requests.Add(path);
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
            OnlineCheckpoint(check, "online todo fixture restores a connected workspace");

            var created = await repo.SaveTodoAsync("在线新建待办", new DateOnly(2026, 12, 19));
            await repo.FlushSyncAsync();
            var create = todos.Calls.Single();
            check(create.Command.Action == "create" && create.Command.Title == "在线新建待办" &&
                  create.Command.DueDate == new DateOnly(2026, 12, 19) && create.Command.Completed == null &&
                  requests[^1] == "/api/mobile/v1/todo-sync/" + create.Operation,
                "an online todo create posts the command to todo-sync with title and due date");
            check(created.Id == DeterministicIds.TodoCreate(UserId, create.Operation) &&
                  create.Command.TodoId == created.Id && HasBodyProperty(create.Body, "todo_id") &&
                  HasBodyProperty(create.Body, "title") && HasBodyProperty(create.Body, "due_date") &&
                  !HasBodyProperty(create.Body, "completed"),
                "todo create uses the deterministic uuid5 id, snake_case fields and omits irrelevant fields");
            check(repo.PendingSyncCount == 0 && todos.Todos.ContainsKey(created.Id) &&
                  repo.Current!.Todos.Any(item => item.Id == created.Id && item.Title == "在线新建待办" && item.CompletedAt == null),
                "the create receipt confirms the todo in the projection");
            var done = await repo.CompleteTodoAsync(repo.Current!.Todos.Single(item => item.Id == created.Id));
            await repo.FlushSyncAsync();
            var completion = todos.Calls[^1];
            check(completion.Command.Action == "completion" && completion.Command.TodoId == created.Id &&
                  completion.Command.Completed == true && !HasBodyProperty(completion.Body, "title") &&
                  !HasBodyProperty(completion.Body, "due_date") && done.CompletedAt != null &&
                  repo.Current.Todos.Single(item => item.Id == created.Id).CompletedAt != null && repo.PendingSyncCount == 0,
                "an online todo completion sends completed=true and confirms the receipt timestamp");
            var restored = await repo.CompleteTodoAsync(repo.Current.Todos.Single(item => item.Id == created.Id));
            await repo.FlushSyncAsync();
            check(todos.Calls[^1].Command.Action == "completion" && todos.Calls[^1].Command.Completed == false &&
                  restored.CompletedAt == null && repo.Current.Todos.Single(item => item.Id == created.Id).CompletedAt == null,
                "restoring an online todo sends completed=false and clears the projection");
            await repo.DeleteTodoAsync(repo.Current.Todos.Single(item => item.Id == created.Id));
            await repo.FlushSyncAsync();
            var delete = todos.Calls[^1];
            check(delete.Command.Action == "delete" && delete.Command.TodoId == created.Id &&
                  !HasBodyProperty(delete.Body, "title") && !HasBodyProperty(delete.Body, "due_date") &&
                  !HasBodyProperty(delete.Body, "completed") && !todos.Todos.ContainsKey(created.Id) &&
                  repo.Current!.Todos.All(item => item.Id != created.Id) && repo.PendingSyncCount == 0 &&
                  repo.Current.Todos.Any(item => item.Id == SeedTodoId),
                "an online todo delete confirms deleted_id and removes only the acknowledged row");
            check(requests.Count(path => path == "/api/mobile/v1/session") == 1 &&
                  requests.Count(path => path == "/api/mobile/v1/snapshot") == 0 &&
                  requests.Count(path => path.Contains("/todo-sync/")) == 4 &&
                  requests.All(path => !path.Contains("idea-sync")),
                "todo writes never fall through to idea-sync or repeat the session/snapshot handshake");
            await repo.FlushCacheAsync();
            var persisted = await cache.ReadOutboxAsync(Server, UserId);
            check(persisted?.ConfirmedTodos != null && persisted.ConfirmedTodos.Any(item => item.Id == SeedTodoId) &&
                  persisted.ConfirmedTodos.All(item => item.Id != created.Id) && persisted.Items.Count == 0,
                "confirmed todos persist separately from acknowledged commands and the optimistic snapshot");
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }
    }

    // --- Receipt validation: incomplete/wrong todo receipts stay queued; unknown endpoints are not ideas ---
    static async Task TodoReceiptValidationRetries(Action<bool, string> check)
    {
        var directory = NewDirectory("todo-receipts");
        var cache = new AccountCache(directory);
        var todos = new TodoSyncServer(UserId, Stamp).Seed(SeedTodoId, SeedTodo.Title, SeedTodo.DueDate);
        try
        {
            await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
            using (var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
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
            }))))
            {
                await repo.RestoreAsync();
                todos.ReceiptMode = "wrong-operation";
                var created = await repo.SaveTodoAsync("待核对回执", new DateOnly(2026, 12, 19));
                await repo.FlushSyncAsync();
                var item = repo.SyncItems.Single();
                check(item.State == SyncStates.Pending && item.Attempts == 1 && repo.PendingSyncCount == 1 &&
                      repo.Current!.Todos.Any(todo => todo.Id == created.Id),
                    "a receipt with a mismatched operation id is retried instead of acknowledged");
                foreach (var mode in new[] { "wrong-todo", "wrong-owner", "missing-body", "blank-title" })
                {
                    todos.ReceiptMode = mode;
                    await repo.RetrySyncAsync(item);
                    check(repo.SyncItems.Contains(item) && item.State == SyncStates.Pending && repo.PendingSyncCount == 1,
                        $"a {mode} todo receipt keeps the operation id and optimistic row for retry");
                }
                todos.ReceiptMode = "valid";
                await repo.RetrySyncAsync(item);
                check(repo.PendingSyncCount == 0 && todos.Todos.ContainsKey(created.Id) &&
                      repo.Current!.Todos.Any(todo => todo.Id == created.Id && todo.Title == "待核对回执"),
                    "a valid todo create receipt acknowledges the same operation exactly once");

                var confirmed = repo.Current!.Todos.Single(todo => todo.Id == created.Id);
                todos.ReceiptMode = "wrong-completed";
                var optimisticDone = await repo.CompleteTodoAsync(confirmed);
                await repo.FlushSyncAsync();
                var completionItem = repo.SyncItems.Single();
                check(optimisticDone.CompletedAt != null && completionItem.State == SyncStates.Pending &&
                      repo.Current.Todos.Single(todo => todo.Id == created.Id).CompletedAt != null,
                    "a completion receipt with the wrong completed state keeps the optimistic completion queued");
                todos.ReceiptMode = "valid";
                await repo.RetrySyncAsync(completionItem);
                check(repo.PendingSyncCount == 0 && repo.Current.Todos.Single(todo => todo.Id == created.Id).CompletedAt != null,
                    "a corrected completion receipt confirms the todo");
                todos.ReceiptMode = "wrong-deleted";
                var target = repo.Current.Todos.Single(todo => todo.Id == created.Id);
                await repo.DeleteTodoAsync(target);
                await repo.FlushSyncAsync();
                var deleteItem = repo.SyncItems.Single();
                check(deleteItem.State == SyncStates.Pending && repo.Current.Todos.All(todo => todo.Id != created.Id) &&
                      repo.PendingSyncCount == 1,
                    "a delete receipt with the wrong deleted_id is not acknowledged and keeps the optimistic removal queued");
                todos.ReceiptMode = "valid";
                await repo.RetrySyncAsync(deleteItem);
                check(repo.PendingSyncCount == 0 && repo.Current.Todos.All(todo => todo.Id != created.Id) &&
                      !todos.Todos.ContainsKey(created.Id),
                    "a corrected delete receipt removes the confirmed todo");
                await repo.LogoutAsync();
            }
        }
        finally { Cleanup(directory); }

        // An unknown endpoint must never be acknowledged by a legacy idea-shaped receipt.
        var unknownDir = NewDirectory("unknown-endpoint");
        var unknownCache = new AccountCache(unknownDir);
        try
        {
            await unknownCache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await unknownCache.SaveSnapshotAsync(Server, SeedSnapshot());
            await unknownCache.SaveOutboxAsync(Server, UserId, new SyncOutbox
            {
                UserId = UserId,
                Items = new()
                {
                    new SyncQueueItem
                    {
                        Id = "00000000-0000-4000-8000-000000000001",
                        Endpoint = "my-schedule/other-sync",
                        EntityId = "ghost",
                        Title = "未知队列项",
                        Command = JsonSerializer.SerializeToElement(new
                        {
                            action = "create", idea_id = "ghost", title = "未知队列项", note = "", reference_links = Array.Empty<object>()
                        }, Wire.Json),
                        CreatedAt = StampText
                    }
                },
                ConfirmedIdeas = new() { SeedIdea }, ConfirmedEvents = new() { SeedEvent }
            });
            int writes = 0;
            using var repo = new WorkspaceRepository(unknownCache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                if (path.Contains("other-sync/"))
                {
                    writes++;
                    var operation = path[(path.LastIndexOf('/') + 1)..];
                    return Json(new
                    {
                        schema_version = 1, user_id = UserId, operation_id = operation, server_time = StampText,
                        idea = new
                        {
                            id = "ghost", title = "未知队列项", note = "", reference_links = Array.Empty<object>(),
                            status = "pending", created_at = StampText, updated_at = StampText
                        }
                    });
                }
                if (path.EndsWith("/session")) return Json(new SessionInfo(UserId, "fixture"));
                if (path.EndsWith("/snapshot")) return Json(SeedSnapshot());
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            })));
            await repo.RestoreAsync();
            check(writes == 1 && repo.PendingSyncCount == 1 && repo.SyncItems.Single().State == SyncStates.Pending &&
                  repo.Current!.Ideas.All(idea => idea.Id != "ghost"),
                "an unknown queue endpoint is not acknowledged with an idea-shaped receipt");
            await repo.LogoutAsync();
        }
        finally { Cleanup(unknownDir); }
    }

    // --- Permanent todo rejection rolls the optimistic row back; retry and discard stay honest ---
    static async Task TodoFailureRetryAndDiscard(Action<bool, string> check)
    {
        var directory = NewDirectory("todo-failure");
        var cache = new AccountCache(directory);
        var todos = new TodoSyncServer(UserId, Stamp).Seed(SeedTodoId, SeedTodo.Title, SeedTodo.DueDate);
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

            todos.RejectMessage = "服务端拒绝待办";
            todos.RejectStatus = 422;
            var created = await repo.SaveTodoAsync("被拒绝的待办", new DateOnly(2026, 12, 19));
            await repo.FlushSyncAsync();
            var failed = repo.SyncItems.Single();
            check(failed.State == SyncStates.Failed && failed.Status == 422 && failed.Error == "服务端拒绝待办" &&
                  repo.FailedSyncCount == 1 && repo.PendingSyncCount == 1 && repo.Current!.Todos.All(todo => todo.Id != created.Id),
                "a permanent create rejection rolls back the optimistic todo and keeps it for retry or discard");
            check(repo.Message.Contains("被服务器拒绝") && repo.Message.Contains("待办"),
                "a rejected todo reports the retry/discard hint including the todo page");
            todos.RejectStatus = null;
            await repo.RetrySyncAsync(failed);
            check(repo.PendingSyncCount == 0 && repo.FailedSyncCount == 0 &&
                  repo.Current!.Todos.Any(todo => todo.Id == created.Id && todo.Title == "被拒绝的待办"),
                "retrying a rejected todo create replays the same operation and confirms it");

            todos.RejectStatus = 422;
            await repo.DeleteTodoAsync(repo.Current.Todos.Single(todo => todo.Id == SeedTodoId));
            await repo.FlushSyncAsync();
            var failedDelete = repo.SyncItems.Single();
            check(failedDelete.State == SyncStates.Failed &&
                  repo.Current!.Todos.Any(todo => todo.Id == SeedTodoId && todo.Title == "既有待办"),
                "a rejected todo delete restores the confirmed row in the projection");
            await repo.DiscardSyncAsync(failedDelete);
            check(repo.PendingSyncCount == 0 && repo.FailedSyncCount == 0 &&
                  repo.Current!.Todos.Any(todo => todo.Id == SeedTodoId) && todos.Todos.ContainsKey(SeedTodoId),
                "discarding a rejected todo delete keeps the confirmed row and clears the failed command");
            todos.RejectStatus = null;
            await repo.DeleteTodoAsync(repo.Current.Todos.Single(todo => todo.Id == SeedTodoId));
            await repo.FlushSyncAsync();
            check(repo.PendingSyncCount == 0 && repo.Current!.Todos.All(todo => todo.Id != SeedTodoId) &&
                  !todos.Todos.ContainsKey(SeedTodoId),
                "a later accepted todo delete removes the confirmed row");
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }
    }

    // A failed create rejects its dependent completion in the same outbox and discard clears both.
    static async Task TodoCascadeAndDiscard(Action<bool, string> check)
    {
        var directory = NewDirectory("todo-cascade");
        var cache = new AccountCache(directory);
        var todos = new TodoSyncServer(UserId, Stamp).Seed(SeedTodoId, SeedTodo.Title, SeedTodo.DueDate);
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
            await repo.SetOfflineModeAsync(true);
            var created = await repo.SaveTodoAsync("级联待办", new DateOnly(2026, 12, 19));
            await repo.CompleteTodoAsync(created);
            await repo.FlushSyncAsync();
            check(repo.PendingSyncCount == 2 && repo.OfflineMode && OfflineNetwork.IsOffline &&
                  repo.Current!.Todos.Any(todo => todo.Id == created.Id && todo.CompletedAt != null),
                "pure offline mode queues an optimistic create and its dependent completion");

            todos.RejectStatus = 422;
            await repo.SetOfflineModeAsync(false);
            check(repo.FailedSyncCount == 2 && repo.PendingSyncCount == 2 && !repo.OfflineMode &&
                  repo.SyncItems.All(item => item.State == SyncStates.Failed && item.Status == 422) &&
                  repo.Current!.Todos.All(todo => todo.Id != created.Id) && todos.Calls.Count == 1,
                "a rejected create fails its dependent todo completion and rolls both out of the projection");
            var failed = repo.SyncItems.First(item => item.Command.GetProperty("action").GetString() == "create");
            await repo.DiscardSyncAsync(failed);
            check(repo.PendingSyncCount == 0 && repo.FailedSyncCount == 0 &&
                  repo.Current!.Todos.Any(todo => todo.Id == SeedTodoId),
                "discarding a failed todo create clears all of its dependent commands");
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }
    }

    // --- Offline startup: connection/snapshot/outbox only, no session validation, refresh or flush ---
    static async Task OfflineRestoreLegacyAndNoIdentity(Action<bool, string> check)
    {
        // A legacy outbox without ConfirmedTodos falls back to the cached snapshot's todos.
        var directory = NewDirectory("restore-legacy");
        var cache = new AccountCache(directory);
        var todos = new TodoSyncServer(UserId, Stamp).Seed(SeedTodoId, SeedTodo.Title, SeedTodo.DueDate);
        int requests = 0;
        var paths = new List<string>();
        try
        {
            await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
            var legacyItem = new SyncQueueItem
            {
                Id = "00000000-0000-4000-8000-000000000010",
                Endpoint = SyncQueueRules.TodoEndpoint,
                EntityId = SeedTodoId,
                Title = SeedTodo.Title,
                Command = JsonSerializer.SerializeToElement(new TodoSyncCommand("completion", SeedTodoId, Completed: true), Wire.Json),
                CreatedAt = StampText
            };
            await cache.SaveOutboxAsync(Server, UserId, new SyncOutbox
            {
                UserId = UserId, Items = new() { legacyItem },
                ConfirmedIdeas = new() { SeedIdea }, ConfirmedEvents = new() { SeedEvent }
            });
            using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                requests++; paths.Add(path);
                if (path.Contains("/todo-sync/")) return todos.Handle(request);
                if (path.EndsWith("/session")) return Json(new SessionInfo(UserId, "fixture"));
                if (path.EndsWith("/snapshot")) return Json(SeedSnapshot());
                if (path.EndsWith("/calendar"))
                    return Json(new CalendarState(1, UserId, DateTimeOffset.UtcNow,
                        new() { SeedEvent }, new() { SeedTodo }, new() { SeedIdea }, SeedProfile));
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            })));
            repo.ConfigureOfflineMode(true);
            check(repo.OfflineMode && OfflineNetwork.IsOffline && !repo.Online && !repo.RequiresSignIn,
                "ConfigureOfflineMode synchronizes the repository and process network gate before restore");
            await repo.RestoreAsync();
            check(requests == 0 && repo.Current?.UserId == UserId && repo.Current.Todos.Any(todo => todo.Id == SeedTodoId && todo.CompletedAt == Stamp) &&
                  repo.PendingSyncCount == 1 && repo.SyncItems.Single().State == SyncStates.Pending,
                "offline startup replays a legacy outbox against the cached todos without a network request");
            check(!repo.Online && !repo.RequiresSignIn && repo.OfflineMode && OfflineNetwork.IsOffline &&
                  repo.Message.Contains("纯离线模式") && repo.Message.Contains("本机缓存") &&
                  repo.Message.Contains("关闭") && repo.Message.Contains("同步") &&
                  repo.Api?.Session == null && repo.CalendarSubscriptionApi == null,
                "offline startup reports the pure offline state, keeps the cache and hides calendar subscriptions");

            await repo.SetOfflineModeAsync(false);
            check(paths.SequenceEqual(new[]
                  {
                      "/api/mobile/v1/session", "/api/mobile/v1/snapshot",
                      "/api/mobile/v1/todo-sync/" + legacyItem.Id
                  }) && !repo.OfflineMode && !OfflineNetwork.IsOffline && repo.Online && !repo.RequiresSignIn &&
                  repo.PendingSyncCount == 0 && repo.Current!.Todos.Single(todo => todo.Id == SeedTodoId).CompletedAt == Stamp,
                "closing pure offline mode validates the session, syncs the full snapshot once and flushes the legacy todo once");
            await repo.FlushCacheAsync();
            var persisted = await cache.ReadOutboxAsync(Server, UserId);
            check(persisted?.ConfirmedTodos != null &&
                  persisted.ConfirmedTodos.Single(todo => todo.Id == SeedTodoId).CompletedAt == Stamp &&
                  persisted.Items.Count == 0 && todos.Todos[SeedTodoId].CompletedAt == Stamp,
                "the legacy outbox is upgraded with confirmed todos after restart and receipt replay");
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }

        // No saved identity: pure offline keeps the signed-out prompt, and enabling offline is rejected.
        var emptyDir = NewDirectory("restore-empty");
        var emptyCache = new AccountCache(emptyDir);
        int emptyRequests = 0;
        try
        {
            using var repo = new WorkspaceRepository(emptyCache, address => CreateApi(address, new Handler(request =>
            {
                emptyRequests++;
                return Task.FromResult(new HttpResponseMessage(HttpStatusCode.NoContent));
            })));
            repo.ConfigureOfflineMode(true);
            await repo.RestoreAsync();
            check(emptyRequests == 0 && repo.OfflineMode && OfflineNetwork.IsOffline && !repo.Online && !repo.RequiresSignIn &&
                  repo.Current == null && repo.Message == "登录后查看你的日程与面经。" &&
                  repo.CalendarSubscriptionApi == null,
                "offline startup without a saved identity keeps the signed-out prompt and makes no request");
            var rejected = await Failure(() => repo.SetOfflineModeAsync(true));
            check(rejected?.Status == 409 && rejected.Message == "纯离线模式需要先登录一次并缓存本机数据。" &&
                  emptyRequests == 0 && repo.Current == null,
                "enabling pure offline mode without cached account data is rejected with the documented 409");
            await repo.SetOfflineModeAsync(false);
            check(!repo.OfflineMode && !OfflineNetwork.IsOffline && !repo.Online && !repo.RequiresSignIn &&
                  emptyRequests == 0 && repo.Message.Contains("纯离线模式已关闭"),
                "closing pure offline mode without an account clears the gate without touching the network");
            await repo.LogoutAsync();
        }
        finally { Cleanup(emptyDir); }

        // A saved identity without a readable snapshot stays local and explains the missing cache.
        var brokenDir = NewDirectory("restore-nosnapshot");
        var brokenCache = new AccountCache(brokenDir);
        int brokenRequests = 0;
        try
        {
            await brokenCache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            using var repo = new WorkspaceRepository(brokenCache, address => CreateApi(address, new Handler(request =>
            {
                brokenRequests++;
                return Task.FromResult(new HttpResponseMessage(HttpStatusCode.NoContent));
            })));
            repo.ConfigureOfflineMode(true);
            await repo.RestoreAsync();
            check(brokenRequests == 0 && repo.Current == null && !repo.Online && !repo.RequiresSignIn &&
                  repo.OfflineMode && OfflineNetwork.IsOffline &&
                  repo.Message.Contains("纯离线模式") && repo.Message.Contains("本机缓存不可用"),
                "offline startup with a connection but no cached snapshot stays local and explains the missing cache");
            await repo.LogoutAsync();
            check(await brokenCache.ReadConnectionAsync() == null && !repo.OfflineMode && !OfflineNetwork.IsOffline,
                "offline logout from a cache-less state still clears the saved connection and resets the gate");
        }
        finally { Cleanup(brokenDir); }
    }

    // --- Pure offline runtime: every repository path rejects, todos queue optimistically, 0 requests ---
    static async Task OfflineBlocksNetworkAndQueues(Action<bool, string> check)
    {
        var directory = NewDirectory("blocks-network");
        var cache = new AccountCache(directory);
        var todos = new TodoSyncServer(UserId, Stamp).Seed(SeedTodoId, SeedTodo.Title, SeedTodo.DueDate);
        var requests = new List<string>();
        try
        {
            await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
            using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                requests.Add(path);
                if (path.Contains("/todo-sync/")) return todos.Handle(request);
                if (path.Contains("/calendar-sync/"))
                {
                    var operation = path[(path.LastIndexOf('/') + 1)..];
                    return AckCalendar(operation, await request.Content!.ReadAsStringAsync());
                }
                if (path.Contains("/idea-sync/"))
                {
                    var operation = path[(path.LastIndexOf('/') + 1)..];
                    return AckIdea(operation, await request.Content!.ReadAsStringAsync());
                }
                if (path.EndsWith("/session")) return Json(new SessionInfo(UserId, "fixture"));
                if (path.EndsWith("/snapshot")) return Json(SeedSnapshot());
                if (path.EndsWith("/calendar"))
                    return Json(new CalendarState(1, UserId, DateTimeOffset.UtcNow,
                        new() { SeedEvent }, new() { SeedTodo }, new() { SeedIdea }, SeedProfile));
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            })));
            await repo.RestoreAsync();
            int changed = 0;
            repo.Changed += () => changed++;
            await repo.SetOfflineModeAsync(true);
            check(repo.OfflineMode && OfflineNetwork.IsOffline && !repo.Online && !repo.RequiresSignIn &&
                  changed > 0 && repo.Message == PureOfflineNotice && repo.CalendarSubscriptionApi == null &&
                  repo.Api?.Session != null,
                "enabling pure offline mode flips the flags, notifies listeners and hides calendar subscriptions");
            var before = requests.Count;

            await repo.SynchronizeAsync();
            await repo.RefreshCalendarAsync();
            await repo.SynchronizeInBackgroundAsync();
            await repo.SyncNowAsync();
            check(!await repo.RevalidateCalendarAsync(repo.Api!, CancellationToken.None) &&
                  requests.Count == before,
                "offline sync, refresh and calendar revalidation return early without a request");
            var loginFailure = await Failure(() => repo.LoginAsync(Server, LoginName, Password));
            var rememberedFailure = await Failure(() => repo.LoginRememberedAsync());
            check(loginFailure?.Status == 503 && rememberedFailure?.Status == 503 &&
                  loginFailure.Message.Contains("纯离线模式") && rememberedFailure.Message.Contains("纯离线模式") &&
                  requests.Count == before,
                "offline login and remembered login are rejected locally with a clear pure offline message");

            var created = await repo.SaveTodoAsync("离线待办", new DateOnly(2026, 12, 18));
            await repo.FlushSyncAsync();
            var createItem = repo.SyncItems.Single();
            check(created.Id == DeterministicIds.TodoCreate(UserId, createItem.Id) && created.Title == "离线待办" &&
                  created.DueDate == new DateOnly(2026, 12, 18) && created.CompletedAt == null &&
                  repo.Current!.Todos.Any(todo => todo.Id == created.Id) && repo.PendingSyncCount == 1 &&
                  repo.Message == PureOfflineQueued && requests.Count == before,
                "an offline todo create returns an optimistic deterministic record and a close-to-sync notice with 0 requests");
            var done = await repo.CompleteTodoAsync(created);
            await repo.FlushSyncAsync();
            check(done.CompletedAt != null && repo.Current!.Todos.Single(todo => todo.Id == created.Id).CompletedAt != null &&
                  repo.PendingSyncCount == 2 && repo.Message == PureOfflineQueued && requests.Count == before,
                "an offline todo completion updates the projection and queues one command");
            await repo.DeleteTodoAsync(done);
            await repo.FlushSyncAsync();
            check(repo.Current!.Todos.All(todo => todo.Id != created.Id) && repo.Current.Todos.Any(todo => todo.Id == SeedTodoId) &&
                  repo.PendingSyncCount == 3 && repo.Message == PureOfflineQueued && requests.Count == before,
                "an offline todo delete removes only the optimistic row and keeps other todos");
            var eventId = await repo.SaveEventQueuedAsync(new CalendarEventPayload
            {
                Title = "离线新建日程", Type = "personal",
                StartAt = DateTimeOffset.Parse("2026-12-17T09:00:00+08:00"),
                EndAt = DateTimeOffset.Parse("2026-12-17T10:00:00+08:00")
            }, null);
            await repo.FlushSyncAsync();
            var ideaId = await repo.SaveIdeaQueuedAsync("离线点子", "备注", new());
            await repo.FlushSyncAsync();
            check(repo.PendingSyncCount == 5 && repo.Current!.Events.Any(item => item.Id == eventId) &&
                  repo.Current.Ideas.Any(item => item.Id == ideaId) && repo.Message == PureOfflineQueued &&
                  requests.Count == before,
                "offline calendar and idea edits queue with the same pure offline notice and 0 requests");

            var todoState = repo.SyncItems.Where(item => item.Endpoint == SyncQueueRules.TodoEndpoint)
                .Select(item => item.Command.GetProperty("action").GetString()).ToArray();
            check(todoState.SequenceEqual(new[] { "create", "completion", "delete" }) &&
                  repo.SyncItems.Where(item => item.Endpoint == SyncQueueRules.TodoEndpoint).All(item => item.EntityId == created.Id) &&
                  repo.SyncItems.First(item => item.Command.GetProperty("action").GetString() == "create").Command.GetProperty("todo_id").GetString() == created.Id,
                "the offline todo outbox keeps create/completion/delete order on the deterministic todo id");

            var offlineApi = repo.Api!;
            var getFailure = await Failure(() => offlineApi.GetAsync<JsonElement>("api/mobile/v1/calendar"));
            var connectFailure = await Failure(() => offlineApi.ConnectAsync());
            var writeFailure = await Failure(() => offlineApi.WriteAsync<JsonElement>(HttpMethod.Post, "api/mobile/v1/todos",
                new { title = "不应发送", due_date = "2026-12-18" }));
            var apiLoginFailure = await Failure(() => offlineApi.LoginAsync(LoginName, Password));
            var uploadFailure = await Failure(() => offlineApi.UploadNoteImageAsync(new byte[] { 1, 2, 3 }));
            var sseFailure = await Failure(() => offlineApi.ReadCalendarEventsAsync(_ => { }, CancellationToken.None));
            var versionFailure = await Failure(() => offlineApi.ReadCalendarVersionAsync(CancellationToken.None));
            check(getFailure?.Status == 503 && connectFailure?.Status == 503 && writeFailure?.Status == 503 &&
                  apiLoginFailure?.Status == 503 && uploadFailure?.Status == 503 &&
                  sseFailure?.Status == 503 && versionFailure?.Status == 503 &&
                  new[] { getFailure, connectFailure, writeFailure, apiLoginFailure, uploadFailure, sseFailure, versionFailure }
                      .All(failure => failure!.Message == OfflineFailure),
                "every NativeApi HTTP path rejects offline with the documented 503 before touching the transport");
            offlineApi.EnqueueTelemetry(new WindowsSample("plaza", "request", 10, 200));
            await offlineApi.FlushTelemetryAsync();
            check(requests.Count == before, "offline telemetry neither sends nor leaks a request");
            await offlineApi.LogoutAsync();
            check(offlineApi.Session == null && requests.Count == before,
                "direct NativeApi logout while offline skips auth/logout and still clears the session");

            var queued = repo.SyncItems.Select(item => (item.Id, item.Endpoint)).ToArray();
            await repo.SetOfflineModeAsync(false);
            var after = requests.Skip(before).ToArray();
            var expected = new[] { "/api/mobile/v1/session", "/api/mobile/v1/snapshot" }
                .Concat(queued.Select(item => "/" + item.Endpoint + "/" + item.Id)).ToArray();
            check(after.SequenceEqual(expected) && after.Length == 7 &&
                  queued.Select(item => item.Endpoint).SequenceEqual(new[]
                  {
                      SyncQueueRules.TodoEndpoint, SyncQueueRules.TodoEndpoint, SyncQueueRules.TodoEndpoint,
                      SyncQueueRules.EventEndpoint, SyncQueueRules.IdeaEndpoint
                  }),
                "closing pure offline mode performs one validation, one snapshot sync and one flush per queued command");
            check(after[0] == "/api/mobile/v1/session" && after[1] == "/api/mobile/v1/snapshot",
                "closing pure offline mode validates the session before the full snapshot and queue replay");
            check(!repo.OfflineMode && !OfflineNetwork.IsOffline && repo.Online && !repo.RequiresSignIn &&
                  repo.PendingSyncCount == 0 && repo.Message.Contains("同步") &&
                  repo.Current!.Todos.All(todo => todo.Id != created.Id) &&
                  repo.Current.Todos.Any(todo => todo.Id == SeedTodoId) &&
                  repo.Current.Events.Any(item => item.Id == eventId) &&
                  repo.Current.Ideas.Any(item => item.Id == ideaId && item.Title == "离线点子"),
                "closing pure offline mode converges the todo, event and idea projections with the receipts");
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }
    }

    // --- Closing offline resets retry backoff and flushes once without duplicate handshakes ---
    static async Task DisableOfflineResetsBackoffAndSyncsOnce(Action<bool, string> check)
    {
        var directory = NewDirectory("disable-backoff");
        var cache = new AccountCache(directory);
        var todos = new TodoSyncServer(UserId, Stamp).Seed(SeedTodoId, SeedTodo.Title, SeedTodo.DueDate);
        var paths = new List<string>();
        try
        {
            await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
            using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                paths.Add(path);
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
            var beforeOffline = paths.Count;
            await repo.SetOfflineModeAsync(true);
            var created = await repo.SaveTodoAsync("关闭后补传", new DateOnly(2026, 12, 18));
            await repo.FlushSyncAsync();
            var item = repo.SyncItems.Single();
            item.NextAttempt = DateTimeOffset.UtcNow.AddMinutes(10).ToUnixTimeMilliseconds();
            item.Attempts = 3;
            check(paths.Count == beforeOffline && repo.PendingSyncCount == 1 && repo.OfflineMode,
                "queuing while pure offline remains local and can carry a stale retry backoff");
            await repo.SetOfflineModeAsync(false);
            var after = paths.Skip(beforeOffline).ToArray();
            check(after.SequenceEqual(new[]
                  {
                      "/api/mobile/v1/session", "/api/mobile/v1/snapshot",
                      "/api/mobile/v1/todo-sync/" + item.Id
                  }) && todos.Calls.Count == 1 && repo.PendingSyncCount == 0 && repo.FailedSyncCount == 0,
                "closing pure offline mode resets the pending backoff and flushes the todo once after one session/snapshot handshake");
            check(repo.Online && !repo.RequiresSignIn && !repo.OfflineMode && !OfflineNetwork.IsOffline &&
                  repo.CalendarSubscriptionApi != null && repo.Current!.Todos.Any(todo => todo.Id == created.Id) &&
                  repo.Message.Contains("同步"),
                "a clean offline reset restores the online subscription and confirmed todo projection");
            await repo.LogoutAsync();
        }
        finally { Cleanup(directory); }
    }

    // --- 401/403 while closing offline keeps the cache and asks for the same account ---
    static async Task DisableOfflineAuthFailureKeepsCache(Action<bool, string> check)
    {
        foreach (var status in new[] { HttpStatusCode.Unauthorized, HttpStatusCode.Forbidden })
            foreach (var failAt in new[] { "session", "snapshot" })
            {
                var directory = NewDirectory($"disable-{(int)status}-{failAt}");
                var cache = new AccountCache(directory);
                var todos = new TodoSyncServer(UserId, Stamp).Seed(SeedTodoId, SeedTodo.Title, SeedTodo.DueDate);
                bool failing = true;
                var paths = new List<string>();
                try
                {
                    await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
                    await cache.SaveSnapshotAsync(Server, SeedSnapshot());
                    using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
                    {
                        var path = request.RequestUri!.AbsolutePath;
                        paths.Add(path);
                        if (path == "/auth/login" && request.Method == HttpMethod.Get)
                            return new HttpResponseMessage(HttpStatusCode.OK);
                        if (path == "/auth/login")
                        {
                            failing = false;
                            return new HttpResponseMessage(HttpStatusCode.SeeOther);
                        }
                        if (path.Contains("/todo-sync/")) return todos.Handle(request);
                        if (path.EndsWith("/session"))
                            return failing && failAt == "session"
                                ? new HttpResponseMessage(status)
                                : Json(new SessionInfo(UserId, "fixture"));
                        if (path.EndsWith("/snapshot"))
                            return failing && failAt == "snapshot"
                                ? new HttpResponseMessage(status)
                                : Json(SeedSnapshot());
                        if (path.EndsWith("/calendar"))
                            return Json(new CalendarState(1, UserId, DateTimeOffset.UtcNow,
                                new() { SeedEvent }, new() { SeedTodo }, new() { SeedIdea }, SeedProfile));
                        await Task.Yield();
                        return new HttpResponseMessage(HttpStatusCode.NoContent);
                    })));
                    await repo.RestoreAsync();
                    await repo.SetOfflineModeAsync(true);
                    var created = await repo.SaveTodoAsync("恢复时过期", new DateOnly(2026, 12, 18));
                    await repo.FlushSyncAsync();
                    var item = repo.SyncItems.Single();
                    var before = paths.Count;
                    await repo.SetOfflineModeAsync(false);
                    check(!repo.OfflineMode && !OfflineNetwork.IsOffline && repo.RequiresSignIn && !repo.Online &&
                          repo.Current?.UserId == UserId && repo.Current.Todos.Any(todo => todo.Id == created.Id) &&
                          item.State == SyncStates.Pending && item.NextAttempt == 0 && repo.PendingSyncCount == 1 &&
                          todos.Calls.Count == 0 && IsExpiredNotice(repo.Message) && repo.CalendarSubscriptionApi == null,
                        $"HTTP {(int)status} on {failAt} while closing offline keeps the cached todo and asks for the same-account login");
                    var after = paths.Skip(before).ToArray();
                    check(after.All(path => !path.Contains("/todo-sync/")) &&
                          repo.Message != "已退出，账号缓存与待同步队列已清除。",
                        $"HTTP {(int)status} on {failAt} does not send or drop the queued todo before the session is restored");

                    await repo.LoginAsync(Server, LoginName, Password);
                    check(repo.Online && !repo.RequiresSignIn && repo.PendingSyncCount == 0 &&
                          todos.Calls.Count == 1 && todos.Calls[0].Operation == item.Id &&
                          repo.Current!.Todos.Any(todo => todo.Id == created.Id && todo.Title == "恢复时过期"),
                        $"signing in after the {(int)status} {failAt} failure flushes the kept todo exactly once");
                    await repo.LogoutAsync();
                }
                finally { Cleanup(directory); }
            }
    }

    // --- Logout: offline skips auth/logout and clears cache/queue, then resets pure offline mode ---
    static async Task OfflineLogoutClearsLocalAndResetsGate(Action<bool, string> check)
    {
        // Online logout still calls auth/logout.
        var onlineDir = NewDirectory("logout-online");
        var onlineCache = new AccountCache(onlineDir);
        int onlineLogout = 0;
        try
        {
            await onlineCache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await onlineCache.SaveSnapshotAsync(Server, SeedSnapshot());
            using var repo = new WorkspaceRepository(onlineCache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                if (path.EndsWith("/logout")) { onlineLogout++; return new HttpResponseMessage(HttpStatusCode.NoContent); }
                if (path.EndsWith("/session")) return Json(new SessionInfo(UserId, "fixture"));
                if (path.EndsWith("/snapshot")) return Json(SeedSnapshot());
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            })));
            await repo.RestoreAsync();
            await repo.LogoutAsync();
            check(onlineLogout == 1 && await onlineCache.ReadConnectionAsync() == null && !repo.OfflineMode &&
                  !OfflineNetwork.IsOffline && repo.Current == null,
                "online logout still sends auth/logout before clearing local state");
        }
        finally { Cleanup(onlineDir); }

        var offlineDir = NewDirectory("logout-offline");
        var offlineCache = new AccountCache(offlineDir);
        var requests = new List<string>();
        try
        {
            await offlineCache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
            await offlineCache.SaveSnapshotAsync(Server, SeedSnapshot());
            using var repo = new WorkspaceRepository(offlineCache, address => CreateApi(address, new Handler(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                requests.Add(path);
                if (path.EndsWith("/session")) return Json(new SessionInfo(UserId, "fixture"));
                if (path.EndsWith("/snapshot")) return Json(SeedSnapshot());
                if (path.Contains("/todo-sync/")) return Json(new { detail = "unexpected" });
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            })));
            await repo.RestoreAsync();
            await repo.SetOfflineModeAsync(true);
            await repo.SaveTodoAsync("退出前离线待办", new DateOnly(2026, 12, 18));
            await repo.FlushSyncAsync();
            var before = requests.Count;
            await repo.LogoutAsync();
            check(requests.Count == before && repo.Current == null && repo.Api == null &&
                  !repo.OfflineMode && !OfflineNetwork.IsOffline && !repo.Online && !repo.RequiresSignIn &&
                  repo.PendingSyncCount == 0 && repo.CalendarSubscriptionApi == null &&
                  repo.Message.Contains("已退出") && repo.Message.Contains("纯离线模式已关闭"),
                "offline logout skips auth/logout, clears the queue and resets pure offline mode so no account-less lock remains");
            check(await offlineCache.ReadConnectionAsync() == null && await offlineCache.ReadSnapshotAsync(Server, UserId) == null &&
                  await offlineCache.ReadOutboxAsync(Server, UserId) == null,
                "offline logout removes the encrypted snapshot, outbox and saved identity");
        }
        finally { Cleanup(offlineDir); }
    }

    // --- Note images: cached reads work from a cold start without a session; misses/offline never fetch ---
    static async Task OfflineNoteImageColdStart(Action<bool, string> check)
    {
        var imageDir = NewDirectory("note-cache");
        var imageCache = new NoteImageDiskCache(imageDir);
        var previousCache = NativeApi.DiskNoteImages;
        NativeApi.DiskNoteImages = imageCache;
        try
        {
            using var picture = new SKBitmap(5, 3);
            picture.Erase(SKColors.CornflowerBlue);
            using var png = picture.Encode(SKEncodedImageFormat.Png, 100);
            var bytes = png.ToArray();
            var path = "/my-schedule/note-images/" + Convert.ToHexStringLower(SHA256.HashData(bytes)) + ".png";
            var missing = "/my-schedule/note-images/" + new string('a', 64) + ".png";
            imageCache.Write("https://offline-image.test/", UserId, path, bytes);
            imageCache.Write(Server, UserId, path, bytes);

            // Cold start with no session but a cached owner: cache hit needs no network, cache miss keeps
            // the original unauthenticated guard (401) and also makes no request.
            int coldRequests = 0;
            using (var cold = new NativeApi("https://offline-image.test/", new Handler(request =>
            {
                coldRequests++;
                return Task.FromResult(new HttpResponseMessage(HttpStatusCode.InternalServerError));
            })))
            {
                cold.CachedNoteOwner = () => UserId;
                check(cold.Session == null, "cold note-image fixture starts without a session");
                var image = await cold.LoadNoteImageAsync(path);
                check(image.Preview.PixelWidth == 5 && image.Preview.PixelHeight == 3 && coldRequests == 0,
                    "a cold start with no session reads the encrypted image cache without a network request");
                var guard = await Failure(() => cold.LoadNoteImageAsync(missing));
                check(guard?.Status == 401 && coldRequests == 0,
                    "a cold-start cache miss without a session keeps the original unauthenticated guard and sends nothing");
            }
            using (var other = new NativeApi("https://offline-image.test/", new Handler(request =>
            {
                coldRequests++;
                return Task.FromResult(new HttpResponseMessage(HttpStatusCode.InternalServerError));
            })))
            {
                other.CachedNoteOwner = () => "other";
                var switched = await Failure(() => other.LoadNoteImageAsync(path));
                check(switched?.Status == 401 && coldRequests == 0,
                    "a different cached owner cannot read this account's note image");
            }

            // Pure offline repository cold start: cached image works; misses and uploads fail clearly.
            var directory = NewDirectory("note-repo");
            var cache = new AccountCache(directory);
            int requests = 0;
            try
            {
                await cache.SaveConnectionAsync(new(Server, UserId, "fixture-session"));
                await cache.SaveSnapshotAsync(Server, SeedSnapshot());
                using var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(request =>
                {
                    requests++;
                    return Task.FromResult(new HttpResponseMessage(HttpStatusCode.InternalServerError));
                })));
                repo.ConfigureOfflineMode(true);
                await repo.RestoreAsync();
                var offlineImage = await repo.Api!.LoadNoteImageAsync(path);
                check(repo.Api.Session == null && offlineImage.Preview.PixelWidth == 5 && requests == 0,
                    "offline repository cold start reads a cached note image with no session and no request");
                var miss = await Failure(() => repo.Api!.LoadNoteImageAsync(missing));
                var upload = await Failure(() => repo.Api!.UploadNoteImageAsync(bytes));
                check(miss?.Status == 503 && miss.Message == OfflineFailure &&
                      upload?.Status == 503 && upload.Message == OfflineFailure && requests == 0,
                    "offline note-image cache miss and upload fail with the documented 503 and make no request");
                await repo.LogoutAsync();
            }
            finally { Cleanup(directory); }
        }
        finally
        {
            NativeApi.DiskNoteImages = previousCache;
            Cleanup(imageDir);
        }
    }

    // --- Pure offline mode also stops telemetry and both update layers ---
    static async Task OfflineStopsTelemetryAndUpdates(Action<bool, string> check)
    {
        // Telemetry stops while the process gate is on and does not leak buffered samples later.
        int telemetryRequests = 0;
        using (var api = new NativeApi("https://telemetry-offline.test/", new Handler(request =>
        {
            telemetryRequests++;
            var path = request.RequestUri!.AbsolutePath;
            if (path.EndsWith("/session"))
                return Task.FromResult(Json(new SessionInfo(UserId, "csrf")));
            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.NoContent));
        })))
        {
            await api.ConnectAsync();
            api.EnqueueTelemetry(new WindowsSample("plaza", "request", 10, 200));
            OfflineNetwork.Set(true);
            await api.FlushTelemetryAsync();
            api.EnqueueTelemetry(new WindowsSample("plaza", "request", 12, 200));
            await api.FlushTelemetryAsync();
            check(telemetryRequests == 1, "telemetry stops and drops buffered samples while pure offline mode is on");
        }
        OfflineNetwork.Set(false);

        // Update checks never fetch, Start arms no timer, and both coordinator and updater refuse locally.
        var folder = Directory.CreateTempSubdirectory("awesome-offline-update-");
        try
        {
            using var signer = RSA.Create(2048);
            int feedRequests = 0;
            using var client = new HttpClient(new Handler(request =>
            {
                feedRequests++;
                return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new ByteArrayContent(Encoding.UTF8.GetBytes("{}"))
                });
            }));
            var source = new SignedWindowsUpdateSource(client, new("https://updates.example.test/updates/"),
                signer.ExportSubjectPublicKeyInfo());
            var locator = new TestVelopackLocator(SignedWindowsUpdateSource.PackageId, "1.6.0", folder.FullName);
            var manager = new UpdateManager(source, new UpdateOptions { ExplicitChannel = "win" }, locator);
            var updater = new WindowsUpdater(manager);
            var clock = new UpdateClock();
            using var coordinator = new UpdateCoordinator(action => action(), updater, clock);
            OfflineNetwork.Set(true);
            try
            {
                check(coordinator.UnavailableReason != null && coordinator.UnavailableReason.Contains("纯离线模式"),
                    "the update coordinator reports the pure offline reason");
                coordinator.Start();
                check(clock.Timer.Changes == 0, "pure offline mode does not arm the automatic update timer");
                await coordinator.CheckAsync(manual: true);
                await coordinator.DownloadAsync();
                check(feedRequests == 0 && !coordinator.Checking && !coordinator.Downloading &&
                      coordinator.Message == "" && !coordinator.UpdateAvailable,
                    "manual update check and download stop locally without any feed/package request or stale offline message");
                var updaterError = await Error(() => updater.CheckAsync());
                var sourceError = await Error(() => source.GetReleaseFeed(null!, SignedWindowsUpdateSource.PackageId, "win"));
                check(updaterError is UpdatePreparationException && updaterError.Message.Contains("纯离线模式") &&
                      sourceError is UpdatePreparationException && sourceError.Message.Contains("纯离线模式") &&
                      feedRequests == 0,
                    "both the Windows updater and its signed feed source refuse to fetch while pure offline mode is on");
            }
            finally { OfflineNetwork.Set(false); }
            coordinator.Start();
            check(clock.Timer.Changes == 1 && clock.Timer.Due == TimeSpan.Zero,
                "closing pure offline mode lets the update timer arm its immediate check again");
        }
        finally { folder.Delete(recursive: true); }
    }

    sealed class Handler(Func<HttpRequestMessage, Task<HttpResponseMessage>> respond) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellation) => respond(request);
    }

    sealed class UpdateClock : TimeProvider
    {
        internal CheckTimer Timer { get; private set; } = null!;
        public override ITimer CreateTimer(TimerCallback callback, object? state, TimeSpan dueTime, TimeSpan period) =>
            Timer = new(callback, state, dueTime);

        internal sealed class CheckTimer(TimerCallback callback, object? state, TimeSpan initialDelay) : ITimer
        {
            internal TimeSpan Due { get; private set; } = initialDelay;
            internal int Changes { get; private set; }
            public bool Change(TimeSpan dueTime, TimeSpan period) { Due = dueTime; Changes++; return true; }
            public void Dispose() { }
            public ValueTask DisposeAsync() => ValueTask.CompletedTask;
        }
    }
}

internal sealed record TodoRecord(string Title, DateOnly DueDate, DateTimeOffset? CompletedAt);
internal sealed record TodoCall(string Operation, string Body, TodoSyncCommand Command);

// Stateful stand-in for the server's idempotent todo-sync endpoint; it mirrors the real receipt
// shape (operation_id, user_id, todo or deleted_id) and never reaches the network.
internal sealed class TodoSyncServer
{
    const string StampText = "2026-12-15T10:00:00+08:00";
    static readonly DateTimeOffset Stamp = DateTimeOffset.Parse(StampText);

    public string Owner { get; }
    public DateTimeOffset Clock { get; }
    public Dictionary<string, TodoRecord> Todos { get; } = new();
    public List<TodoCall> Calls { get; } = new();
    public string ReceiptMode { get; set; } = "valid";
    public int? RejectStatus { get; set; }
    public string RejectMessage { get; set; } = "待办标识、标题或日期无效";

    public TodoSyncServer(string owner, DateTimeOffset? stamp = null) { Owner = owner; Clock = stamp ?? Stamp; }

    public TodoSyncServer Seed(string id, string title, DateOnly due, DateTimeOffset? completed = null)
    {
        Todos[id] = new(title, due, completed);
        return this;
    }

    public HttpResponseMessage Handle(HttpRequestMessage request)
    {
        var path = request.RequestUri!.AbsolutePath;
        var operation = path[(path.LastIndexOf('/') + 1)..];
        var body = request.Content?.ReadAsStringAsync().GetAwaiter().GetResult() ?? "";
        TodoSyncCommand? command = null;
        try { command = JsonSerializer.Deserialize<TodoSyncCommand>(body, Wire.Json); } catch (JsonException) { }
        Calls.Add(new(operation, body, command!));
        if (RejectStatus is int status) return Error(status, RejectMessage);
        if (command == null || string.IsNullOrWhiteSpace(command.TodoId)) return Error(422, "待办命令无效");
        switch (command.Action)
        {
            case "create":
                if (string.IsNullOrWhiteSpace(command.Title) || command.DueDate is not DateOnly due)
                    return Error(422, "待办标识、标题或日期无效");
                // The server derives the todo id from the operation id and rejects any other value.
                if (command.TodoId != DeterministicIds.TodoCreate(Owner, operation))
                    return Error(422, "待办标识、标题或日期无效");
                if (!Todos.ContainsKey(command.TodoId))
                    Todos[command.TodoId] = new(command.Title.Trim(), due, null);
                break;
            case "completion":
                if (command.Completed is not bool completed) return Error(422, "缺少完成状态");
                if (!Todos.TryGetValue(command.TodoId, out var current)) return Error(404, "待办不存在");
                Todos[command.TodoId] = current with { CompletedAt = completed ? Clock : null };
                break;
            case "delete":
                Todos.Remove(command.TodoId);
                break;
            default:
                return Error(422, "待办动作无效");
        }
        var receipt = new Dictionary<string, object?>
        {
            ["operation_id"] = ReceiptMode == "wrong-operation" ? Guid.NewGuid().ToString() : operation,
            ["user_id"] = ReceiptMode == "wrong-owner" ? "other" : Owner,
            ["todo"] = null,
            ["deleted_id"] = null
        };
        if (command.Action == "delete")
        {
            receipt["deleted_id"] = ReceiptMode == "wrong-deleted" ? Guid.NewGuid().ToString() : command.TodoId;
            if (ReceiptMode == "missing-body") receipt.Remove("deleted_id");
        }
        else if (Todos.TryGetValue(command.TodoId, out var record))
        {
            var completed = ReceiptMode == "wrong-completed"
                ? (record.CompletedAt.HasValue ? (DateTimeOffset?)null : Clock)
                : record.CompletedAt;
            var todo = new Dictionary<string, object?>
            {
                ["id"] = ReceiptMode == "wrong-todo" ? Guid.NewGuid().ToString() : command.TodoId,
                ["owner_id"] = ReceiptMode == "wrong-owner" ? "other" : Owner,
                ["title"] = ReceiptMode == "blank-title" ? "" : record.Title,
                ["due_date"] = record.DueDate.ToString("yyyy-MM-dd"),
                ["completed_at"] = completed,
                ["created_at"] = StampText,
                ["updated_at"] = StampText
            };
            if (ReceiptMode != "missing-body") receipt["todo"] = todo;
        }
        return new HttpResponseMessage(HttpStatusCode.OK)
        {
            Content = new StringContent(JsonSerializer.Serialize(receipt, Wire.Json), Encoding.UTF8, "application/json")
        };
    }

    static HttpResponseMessage Error(int status, string message) => new((HttpStatusCode)status)
    {
        Content = new StringContent(JsonSerializer.Serialize(new { detail = message }, Wire.Json), Encoding.UTF8, "application/json")
    };
}
