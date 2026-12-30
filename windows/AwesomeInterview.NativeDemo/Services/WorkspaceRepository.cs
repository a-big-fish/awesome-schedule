using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace AwesomeInterview.NativeDemo.Data;

public sealed partial class WorkspaceRepository : IDisposable
{
    readonly SemaphoreSlim syncGate = new(1, 1);
    readonly SemaphoreSlim offlineGate = new(1, 1);
    readonly AccountCache cache;
    internal AccountCache BaguCache => cache;
    readonly Func<string,NativeApi> apiFactory;
    Task persistTail = Task.CompletedTask;
    Task syncTail = Task.CompletedTask;
    Exception? queuePersistenceError;
    bool cachePersistenceFailed;
    bool outboxUnavailable;
    bool signingOut;
    bool resumingOffline;
    const string OfflineQueuedNotice = "已保存到本机，联网后自动同步。";
    const string PureOfflineNotice = "纯离线模式已开启：仅使用本机缓存与本地队列，关闭并联网后自动同步。";
    const string PureOfflineQueuedNotice = "已保存到本机，关闭纯离线模式并联网后自动同步。";
    const string PureOfflineLoginNotice = "纯离线模式已开启，请先关闭纯离线模式再登录。";
    const string PureOfflineResumingNotice = "正在关闭纯离线模式并连接服务器…";
    const string ExpiredSyncNotice = "登录已过期，请用同一账号重新登录后自动同步。";
    const string ExpiredQueuedNotice = "登录已过期，已保存到本机；请用同一账号重新登录后自动同步。";
    SavedConnection? identity;
    int epoch;
    SyncOutbox outbox = new() { UserId = "" };
    List<IdeaData> confirmedIdeas = new();
    List<EventData> confirmedEvents = new();
    List<TodoData> confirmedTodos = new();
    public NativeApi? Api { get; private set; }
    public Snapshot? Current { get; private set; }
    public bool OfflineMode { get; private set; }
    public bool Online { get; private set; }
    public bool RequiresSignIn { get; private set; }
    public bool Busy { get; private set; }
    public bool SyncBusy { get; private set; }
    internal bool BackgroundRefresh { get; private set; }
    internal NativeApi? CalendarSubscriptionApi
    {
        get
        {
            if (signingOut || OfflineMode || OfflineNetwork.IsOffline || RequiresSignIn || Current == null || Api is not { } api) return null;
            // A restored cookie can reconnect as soon as networking returns. The canonical read
            // checks the cookie's owner before it can replace any cached projection.
            return (api.Session?.UserId ?? identity?.UserId) == Current.UserId ? api : null;
        }
    }
    public string Message { get; private set; } = "登录后查看你的日程与面经。";
    public event Action? Changed;
    public event Action<string>? EditOverlapSaved;
    public WorkspaceRepository(AccountCache? cache = null, Func<string,NativeApi>? apiFactory = null)
    { this.cache = cache ?? new(); this.apiFactory = apiFactory ?? (server => new NativeApi(server)); }

    public int PendingSyncCount => outbox.Items.Count;
    public bool HasPendingSync => outbox.Items.Count > 0;
    public IReadOnlyList<SyncQueueItem> SyncItems => outbox.Items;
    public int FailedSyncCount => outbox.Items.Count(item => item.State == SyncStates.Failed);
    // Pending commands are projected into the visible list; a failed one stays in the status strip.
    public string? IdeaSyncState(string ideaId) => outbox.Items.FirstOrDefault(item => item.EntityId == ideaId)?.State;
    public string? EventSyncState(string eventId) => outbox.Items.FirstOrDefault(item => item.EntityId == eventId)?.State;
    public string? TodoSyncState(string todoId) =>
        outbox.Items.FirstOrDefault(item => item.Endpoint == SyncQueueRules.TodoEndpoint && item.EntityId == todoId)?.State;
    public SyncQueueItem? FailedSyncItem(string entityId) =>
        outbox.Items.FirstOrDefault(item => item.EntityId == entityId && item.State == SyncStates.Failed);

    // Startup wiring runs before RestoreAsync: it only flips the local switch, never a request.
    public void ConfigureOfflineMode(bool enabled)
    {
        OfflineMode = enabled;
        OfflineNetwork.Set(enabled);
        if (enabled) { Online = false; RequiresSignIn = false; }
    }

    public async Task SetOfflineModeAsync(bool enabled)
    {
        await offlineGate.WaitAsync();
        try
        {
            if (enabled)
            {
                await syncGate.WaitAsync(); Busy = true;
                try
                {
                    if (Current == null) throw new ApiFailure(409, "纯离线模式需要先登录一次并缓存本机数据。");
                    OfflineMode = true;
                    OfflineNetwork.Set(true);
                    Online = false;
                    RequiresSignIn = false;
                    Message = PureOfflineNotice;
                }
                finally { Busy = false; syncGate.Release(); Changed?.Invoke(); }
                return;
            }
            await syncGate.WaitAsync();
            try
            {
                resumingOffline = true;
                OfflineMode = false;
                OfflineNetwork.Set(false);
                Online = false;
                Message = PureOfflineResumingNotice;
                ResetPendingBackoffLocked();
                QueuePersist();
            }
            finally { syncGate.Release(); Changed?.Invoke(); }
            try
            {
                if (Current == null)
                {
                    Message = "纯离线模式已关闭，登录后继续同步。";
                    Changed?.Invoke();
                    return;
                }
                // Validate or restore the session first. A 401/403 keeps the cached workspace and
                // asks for the same account; a full snapshot refresh follows only for a usable session.
                await ValidateSessionAsync();
                if (!RequiresSignIn) await SynchronizeAsync();
                // A 401/403 from the snapshot refresh expires the session before the queue is sent.
                if (RequiresSignIn) return;
                resumingOffline = false;
                await syncGate.WaitAsync();
                try
                {
                    ResetPendingBackoffLocked(includeAuth: true);
                    QueuePersist();
                }
                finally { syncGate.Release(); }
                await SyncNowAsync();
            }
            finally { resumingOffline = false; }
        }
        finally { offlineGate.Release(); }
    }

    void ResetPendingBackoffLocked(bool includeAuth = false)
    {
        foreach (var item in outbox.Items.Where(item => item.State == SyncStates.Pending ||
            (includeAuth && item.State == SyncStates.Auth)))
        {
            item.State = SyncStates.Pending;
            item.NextAttempt = 0;
            item.Error = null;
        }
    }

    public async Task RestoreAsync()
    {
        await syncGate.WaitAsync(); Busy = true;
        try {
            if (OfflineMode || OfflineNetwork.IsOffline) { Online = false; RequiresSignIn = false; }
            identity = await cache.ReadConnectionAsync(); if(identity == null) return;
            Api = apiFactory(identity.Server); Api.RestoreCookie(identity.Cookie);
            Api.CachedNoteOwner = () => Current?.UserId ?? identity?.UserId;
            var read = WindowsDiagnostics.Measure("windows_cache", "local_read", Api);
            try
            {
                Current = await cache.ReadSnapshotAsync(Api.Server.AbsoluteUri, identity.UserId);
                read.Complete();
            }
            catch(Exception error) when(Expected(error)) { read.Fail(error); Current = null; Message = "本机快照不可用，正在重新读取；仍可退出并清理账号。"; }
            await LoadOutboxAsync(identity);
            if (OfflineMode || OfflineNetwork.IsOffline)
            {
                Online = false; RequiresSignIn = false;
                Message = outboxUnavailable
                    ? "纯离线模式已开启，但本机同步队列无法读取；已保留原文件，暂时不能新增离线更改。"
                    : Current != null
                        ? PureOfflineNotice + (outbox.Items.Count > 0 ? $" 有 {outbox.Items.Count} 项本机修改待同步。" : "")
                        : "纯离线模式已开启，但本机缓存不可用；请关闭纯离线模式并联网登录一次。";
                return;
            }
            if(Current != null) Message = $"已显示本机缓存，更新于 {Current.ServerTime:MM-dd HH:mm}。";
        }
        catch(Exception error) when(Expected(error))
        {
            WindowsDiagnostics.Record("windows_cache", "local_read", 0, WindowsDiagnostics.FailureStatus(error), error: error);
            Message = Explain(error);
        }
        finally { Busy=false; syncGate.Release(); Changed?.Invoke(); }
        // Pure offline startup reads only connection/snapshot/outbox: no validation, refresh or flush.
        if (OfflineMode || OfflineNetwork.IsOffline) return;
        if(Current!=null && DateTimeOffset.UtcNow-Current.ServerTime<TimeSpan.FromHours(18))
            await ValidateSessionAsync();
        else await SynchronizeAsync();
        await SyncNowAsync();
    }
    async Task LoadOutboxAsync(SavedConnection saved)
    {
        outboxUnavailable=false;
        var read = WindowsDiagnostics.Measure("windows_outbox", "local_read", Api);
        try
        {
            outbox = await cache.ReadOutboxAsync(saved.Server, saved.UserId) ?? new SyncOutbox { UserId = saved.UserId };
            read.Complete();
        }
        catch(Exception error) when(Expected(error)) { read.Fail(error); outboxUnavailable=true;outbox = new SyncOutbox { UserId = saved.UserId };Message="本机同步队列无法读取，已保留原文件；暂停新增离线更改。"; }
        foreach(var item in outbox.Items.Where(item=>item.State==SyncStates.Sending))item.State=SyncStates.Pending;
        confirmedIdeas = outbox.ConfirmedIdeas?.ToList() ?? Current?.Ideas.ToList() ?? new();
        confirmedEvents = outbox.ConfirmedEvents?.ToList() ?? Current?.Events.ToList() ?? new();
        confirmedTodos = outbox.ConfirmedTodos?.ToList() ?? Current?.Todos.ToList() ?? new();
        if(confirmedIdeas.Any(item=>item.OwnerId!=saved.UserId)||confirmedEvents.Any(item=>item.OwnerId!=saved.UserId)||
            confirmedTodos.Any(item=>item.OwnerId!=saved.UserId))throw new InvalidDataException("同步缓存账号不匹配。");
        RebuildProjection();
    }
    async Task ValidateSessionAsync()
    {
        if (OfflineMode || OfflineNetwork.IsOffline) return;
        await syncGate.WaitAsync();Busy=true;
        try {
            await Api!.ConnectAsync();
            if(Api.Session!.UserId!=identity?.UserId)throw new ApiFailure(401,"会话账号已变化，请重新登录。");
            foreach(var item in outbox.Items.Where(item=>item.State==SyncStates.Auth)){item.State=SyncStates.Pending;item.NextAttempt=0;}
            Online=true;RequiresSignIn=false;Message="已加载本机缓存，后台正在检查日程更新。";
        }
        catch(Exception error)when(Expected(error)){OnConnectionFailure(error);}
        finally{Busy=false;syncGate.Release();Changed?.Invoke();}
    }
    internal async Task<RememberedLogin?> ReadRememberedLoginAsync()
    {
        var saved = await cache.ReadLoginAsync();
        return IsMatchingLogin(saved) ? new RememberedLogin(saved!.Server, saved.Identifier) : null;
    }

    bool IsMatchingLogin(SavedLogin? saved) => saved != null &&
        (identity == null || (identity.UserId == saved.UserId && identity.Server == saved.Server)) &&
        (Current == null || (Current.UserId == saved.UserId && Api?.Server.AbsoluteUri == saved.Server));

    internal async Task ForgetRememberedLoginAsync()
    {
        await syncGate.WaitAsync();
        try { cache.ForgetLogin(); }
        finally { syncGate.Release(); }
    }

    internal async Task LoginRememberedAsync()
    {
        if (OfflineMode || OfflineNetwork.IsOffline) throw new ApiFailure(503, PureOfflineLoginNotice);
        await syncGate.WaitAsync();
        try
        {
            var saved = await cache.ReadLoginAsync();
            if (!IsMatchingLogin(saved)) throw new ApiFailure(401, "当前账号没有保存的密码，请手动登录。");
            await LoginCoreAsync(saved!.Server, saved.Identifier, saved.Password, true, saved.UserId);
        }
        finally
        {
            Busy = false;
            syncGate.Release();
            Changed?.Invoke();
        }
        await FlushAfterLoginAsync();
    }

    public async Task LoginAsync(string server, string name, string password, bool rememberPassword = false)
    {
        if (OfflineMode || OfflineNetwork.IsOffline) throw new ApiFailure(503, PureOfflineLoginNotice);
        await syncGate.WaitAsync();
        try { await LoginCoreAsync(server, name, password, rememberPassword); }
        finally
        {
            Busy = false;
            syncGate.Release();
            Changed?.Invoke();
        }
        await FlushAfterLoginAsync();
    }

    // A re-login to the same account resumes queued edits immediately instead of waiting for a timer.
    async Task FlushAfterLoginAsync()
    {
        if (OfflineMode || OfflineNetwork.IsOffline || !Online || RequiresSignIn || !HasPendingSync) return;
        syncTail = SyncNowAsync();
        await syncTail;
    }

    async Task LoginCoreAsync(string server, string name, string password, bool rememberPassword, string? expectedUser = null)
    {
        var candidate = apiFactory(server);
        Busy = true;
        Changed?.Invoke();
        try
        {
            await candidate.LoginAsync(name.Trim(), password);
            if (expectedUser != null && candidate.Session?.UserId != expectedUser)
                throw new ApiFailure(401, "已保存凭据对应的账号发生变化，请手动登录。");
            var snapshot = await candidate.SnapshotAsync();
            var saved = candidate.SessionCookie is string cookie
                ? new SavedConnection(candidate.Server.AbsoluteUri, snapshot.UserId, cookie) : null;
            await FlushCacheAsync();
            var queue = saved != null
                ? await cache.ReadOutboxAsync(saved.Server, saved.UserId) ?? new SyncOutbox { UserId = saved.UserId }
                : new SyncOutbox { UserId = snapshot.UserId };

            ++epoch;
            Api?.Dispose();
            Api = candidate;
            Api.CachedNoteOwner = () => Current?.UserId ?? identity?.UserId;
            Current = snapshot;
            Online = true;
            RequiresSignIn = false;
            identity = saved;
            outbox = queue;
            outboxUnavailable = false;
            // An explicit sign-in retries every non-failed queued edit immediately, including
            // items that were waiting on an offline retry backoff before the session expired.
            foreach (var item in outbox.Items.Where(item => item.State != SyncStates.Failed))
            {
                item.State = SyncStates.Pending;
                item.NextAttempt = 0;
            }
            confirmedIdeas = snapshot.Ideas.ToList();
            confirmedEvents = snapshot.Events.ToList();
            confirmedTodos = snapshot.Todos.ToList();
            RebuildProjection();
            Message = outbox.Items.Count > 0 ? $"已连接 · {outbox.Items.Count} 项本机修改待同步。" : "已连接，数据与 Web 账号同步。";
            QueuePersist();
            try
            {
                if (rememberPassword)
                    await cache.SaveLoginAsync(new SavedLogin(candidate.Server.AbsoluteUri, snapshot.UserId, name.Trim(), password));
                else
                    cache.ForgetLogin();
            }
            catch (Exception error) when (Expected(error))
            {
                Message = rememberPassword ? "已登录，但密码未能保存。" : "已登录，但旧凭据未能删除，请在账号页重试。";
            }
        }
        catch
        {
            if (Api != candidate) candidate.Dispose();
            throw;
        }
    }

    void OnConnectionFailure(Exception error)
    {
        Online = false;
        if (error is ApiFailure { Status: 401 or 403 }) RequiresSignIn = true;
        Message = (RequiresSignIn ? ExpiredSyncNotice : Explain(error)) +
            (Current != null ? " 当前可查看本机缓存。" : "");
    }
    // Capture record lists before serializing off the dispatcher. Writes stay ordered.
    void QueuePersist()
    {
        if(Api == null || Current == null) return;
        var value = Current with { Events = new(Current.Events), Experiences = new(Current.Experiences), Todos = new(Current.Todos), Ideas = new(Current.Ideas) };
        var saved = identity; string server=Api.Server.AbsoluteUri; int version=epoch;
        if(saved!=null&&!outboxUnavailable){
            // Confirmed bases and commands share one atomic encrypted file. Restart must
            // not mistake an optimistic snapshot for an acknowledged server value.
            var queue = new SyncOutbox { SchemaVersion = 1, UserId = outbox.UserId,
                Items = outbox.Items.Select(item => item.Clone()).ToList(),ConfirmedEvents=new(confirmedEvents),
                ConfirmedIdeas=new(confirmedIdeas),ConfirmedTodos=new(confirmedTodos) };
            persistTail = PersistOutboxAfterAsync(persistTail,queue,saved,server,version);
        }
        persistTail = PersistAfterAsync(persistTail,value,saved,server,version);
    }
    async Task PersistAfterAsync(Task previous, Snapshot value, SavedConnection? saved, string server, int version)
    {
        await previous;
        var write = WindowsDiagnostics.Measure("windows_cache", "local_write", version == epoch ? Api : null);
        try
        {
            await cache.SaveSnapshotAsync(server, value);
            if (saved != null) await cache.SaveConnectionAsync(saved);
            if (version == epoch) cachePersistenceFailed = false;
            write.Complete();
        }
        catch (Exception error) when (Expected(error))
        {
            write.Fail(error);
            if (version == epoch)
            {
                cachePersistenceFailed = true;
                Message = "服务端操作已成功，但本机缓存保存失败，请检查磁盘权限或空间。";
                Changed?.Invoke();
            }
        }
    }
    async Task PersistOutboxAfterAsync(Task previous, SyncOutbox value, SavedConnection saved, string server, int version)
    {
        await previous;
        var write = WindowsDiagnostics.Measure("windows_outbox", "local_write", version == epoch ? Api : null);
        try { await cache.SaveOutboxAsync(server,value.UserId,value);if(version==epoch)queuePersistenceError=null; write.Complete(); }
        catch(Exception error) when(Expected(error)) { write.Fail(error); if(version == epoch) { queuePersistenceError=error;Message="待同步修改尚未写入磁盘，仅保留在内存；请勿退出。"; Changed?.Invoke(); } }
    }
    public Task FlushCacheAsync() => persistTail;

    internal async Task FlushForUpdateAsync(CancellationToken token)
    {
        await syncGate.WaitAsync(token);
        try
        {
            if (Current != null && (cachePersistenceFailed || queuePersistenceError != null))
                QueuePersist();
            await persistTail.WaitAsync(token);
            if (Current != null && (cachePersistenceFailed || queuePersistenceError != null || outboxUnavailable))
                throw new UpdatePreparationException("本机缓存或待同步队列尚未安全写盘，请处理同步提示后重试。");
        }
        finally
        {
            syncGate.Release();
        }
    }

    public async Task SynchronizeAsync() => await RefreshAsync(true);
    public async Task RefreshCalendarAsync() => await RefreshAsync(false);
    internal Task SynchronizeInBackgroundAsync() => OfflineMode || OfflineNetwork.IsOffline || resumingOffline ||
        Current == null || RequiresSignIn || Busy || SyncBusy
        ? Task.CompletedTask : RefreshAsync(full: true, background: true);

    internal async Task<bool> RevalidateCalendarAsync(NativeApi owner, CancellationToken cancellation)
    {
        if (OfflineMode || OfflineNetwork.IsOffline) return false;
        var refreshed = await RefreshAsync(full: false, background: true, owner, cancellation);
        if (refreshed && !cancellation.IsCancellationRequested && CalendarSubscriptionApi == owner &&
            outbox.Items.Any(item => item.State == SyncStates.Pending &&
                item.NextAttempt <= DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()))
            await SyncNowAsync();
        return refreshed;
    }

    async Task<bool> RefreshAsync(bool full, bool background = false, NativeApi? expectedApi = null,
        CancellationToken cancellation = default)
    {
        if (OfflineMode || OfflineNetwork.IsOffline) return false;
        if (expectedApi == null && (Api == null || !await syncGate.WaitAsync(0, cancellation))) return false;
        if (expectedApi != null)
        {
            // Keep an invalidation queued during account changes and durable outbox activity.
            await syncGate.WaitAsync(cancellation);
            if (CalendarSubscriptionApi != expectedApi || cancellation.IsCancellationRequested)
            {
                syncGate.Release();
                return false;
            }
        }
        var sync = WindowsDiagnostics.Measure("windows_sync",
            full ? (background ? "sync_background" : "sync_manual") : "sync_calendar", Api);
        Busy=true; BackgroundRefresh=background;
        try {
            Changed?.Invoke();
            var api = Api!;
            if (api.Session == null) await api.ConnectAsync(cancellation);
            if((Current?.UserId ?? identity?.UserId) is string owner && owner != api.Session!.UserId)
                throw new ApiFailure(401,"会话账号已变化，请重新登录。");
            if (full || Current == null)
            {
                var snapshot = Current == null ? await api.SnapshotAsync(cancellation) : await api.RefreshSnapshotAsync(cancellation);
                cancellation.ThrowIfCancellationRequested();
                if (snapshot == null)
                {
                    Online = true;
                    RequiresSignIn = false;
                    Message = $"已检查更新 · {CalendarProjection.Now:HH:mm} · 当前数据已是最新";
                    sync.Complete(304);
                    return true;
                }
                Current = snapshot;
            }
            else {
                var state=await api.GetAsync<CalendarState>("api/mobile/v1/calendar", cancellation);
                cancellation.ThrowIfCancellationRequested();
                if (!string.IsNullOrEmpty(state.UserId) && state.UserId != api.Session!.UserId)
                    throw new ApiFailure(401, "会话账号已变化，请重新登录。");
                // ServerTime tracks the full snapshot's freshness, including experiences.
                // A calendar-only refresh must not extend the lifetime of untouched notes.
                var next=Current with { SchemaVersion=state.SchemaVersion, UserId=state.UserId,
                    Events=state.Events, Todos=state.Todos, Ideas=state.Ideas, Profile=state.Profile };
                next.Validate(api.Session!.UserId);
                api.UpdateAdminCapability(state.IsAdmin);
                // The validator describes the prior full response, not this mix of full and partial data.
                api.InvalidateSnapshotRevision();
                Current=next;
            }
            confirmedIdeas = Current.Ideas.ToList(); confirmedEvents = Current.Events.ToList();
            confirmedTodos = Current.Todos.ToList(); RebuildProjection();
            Online=true; RequiresSignIn=false; Message=$"已同步 · {CalendarProjection.Now:HH:mm} · {Current.Events.Count(item=>item.DeletedAt==null)} 条日程 / {Current.Experiences.Count} 份面经"+
                (outbox.Items.Count > 0 ? $" · {outbox.Items.Count} 项待同步" : ""); QueuePersist();
            sync.Complete();
            return true;
        }
        catch (OperationCanceledException) when (cancellation.IsCancellationRequested) { return false; }
        catch (Exception error) when (Expected(error)) { sync.Fail(error); OnConnectionFailure(error); return false; }
        finally
        {
            Busy=false; syncGate.Release();
            try { Changed?.Invoke(); }
            finally { BackgroundRefresh=false; }
        }
    }
    // Calendar writes use the same encrypted queue and the Web's operation-id receipts.
    public async Task<string> SaveEventQueuedAsync(CalendarEventPayload payload,string? eventId,CalendarEventPayload? baseEvent=null)
    {
        string entity;
        await syncGate.WaitAsync();
        try {
            RequireLoaded();
            var draftId = eventId;
            if (eventId != null && eventId.Contains('~'))
                (eventId, payload, baseEvent) = SeriesEdit(eventId, payload, baseEvent);
            // A failed create keeps its operation id: the entity id was derived from it.
            var failedCreate = string.IsNullOrWhiteSpace(eventId) ? null
                : outbox.Items.FirstOrDefault(item => item.State == SyncStates.Failed && item.EntityId == eventId &&
                    ReadEventCommand(item)?.Action == "create");
            if(!string.IsNullOrWhiteSpace(eventId)) outbox.Items.RemoveAll(item => item.State == SyncStates.Failed && item.EntityId == draftId);
            var operation = failedCreate?.Id ?? Guid.NewGuid().ToString();
            var action = failedCreate != null || string.IsNullOrWhiteSpace(eventId) ? "create" : "edit";
            entity = !string.IsNullOrWhiteSpace(eventId) ? eventId!
                : payload.SourceIdeaId is string ideaId && !string.IsNullOrWhiteSpace(ideaId)
                    ? DeterministicIds.IdeaEvent(OwnerId,ideaId)
                    : DeterministicIds.CalendarCreate(OwnerId,operation);
            QueueEventLocked(action,entity,operation,payload,null,null,null,false,
                baseEvent:action=="edit" ? baseEvent : null);
        }
        finally { syncGate.Release(); Changed?.Invoke(); }
        syncTail = SyncNowAsync();
        return entity;
    }
    // An occurrence is a projection. Move the wall-clock times back to the original
    // series date, but retain the draft's baseline so concurrent edits still conflict.
    (string, CalendarEventPayload, CalendarEventPayload) SeriesEdit(
        string id, CalendarEventPayload payload, CalendarEventPayload? baseline)
    {
        var (parent, day) = SyncQueueRules.SplitOccurrence(id);
        var series = Current?.Events.FirstOrDefault(e => e.Id == parent);
        if (series == null || series.RepeatWeekdays.Count == 0 || baseline == null ||
            !DateTime.TryParseExact(day, "yyyy-MM-dd", System.Globalization.CultureInfo.InvariantCulture,
                System.Globalization.DateTimeStyles.None, out var date) ||
            series.OnDay(date) == null || series.Timezone != baseline.Timezone)
            throw new ApiFailure(412, "重复系列已变化，请从最新日历核对该系列再编辑。原草稿已保留。");
        var anchor = series.Local(series.StartAt).Date;
        DateTimeOffset Rebase(DateTimeOffset input) => series.At(anchor + (series.Local(input) - date));
        if (series.Local(baseline.StartAt).Date != date || series.Local(payload.StartAt).Date != date ||
            series.Local(payload.EndAt).Date != date)
            throw new ApiFailure(422, "重复任务须在当天结束。请在草稿中调整起止时间，或从日历编辑整个系列。");
        return (parent, payload with { StartAt = Rebase(payload.StartAt), EndAt = Rebase(payload.EndAt) },
            baseline with { StartAt = Rebase(baseline.StartAt), EndAt = Rebase(baseline.EndAt) });
    }

    internal static bool IsRejectedOccurrence(SyncQueueItem item) =>
        item.Endpoint == SyncQueueRules.EventEndpoint && item.Status == 422 && item.EntityId.Contains('~') &&
        ReadEventCommand(item) is { Action: "edit", Event: not null };

    public async Task SetPriorityQueuedAsync(EventData item,int priority,string? order=null)
    {
        await syncGate.WaitAsync();
        try {
            RequireLoaded();
            var (parent,_) = SyncQueueRules.SplitOccurrence(item.Id);
            outbox.Items.RemoveAll(entry => entry.State == SyncStates.Pending &&
                entry.Endpoint == SyncQueueRules.EventEndpoint && entry.EntityId == parent &&
                ReadEventCommand(entry)?.Action == "priority");
            QueueEventLocked("priority",parent,Guid.NewGuid().ToString(),null,null,null,null,false,
                Math.Clamp(priority,1,20),string.IsNullOrWhiteSpace(order)?null:order);
        }
        finally { syncGate.Release(); }
        Changed?.Invoke();
        syncTail = SyncNowAsync();
    }
    internal CalendarSyncCommand? EventCommandFor(SyncQueueItem item) => ReadEventCommand(item);
    public Task CompleteEventQueuedAsync(EventData item, string? completionNote = null) =>
        EnqueueEventMutationAsync("completion",item,null,item.CompletedAt==null,null,
            item.CompletedAt == null ? completionNote?.Trim() : null);
    public Task DeferEventQueuedAsync(EventData item,DateTimeOffset end) =>
        EnqueueEventMutationAsync("defer",item,null,null,end);
    public Task CancelEventQueuedAsync(EventData item) =>
        EnqueueEventMutationAsync("cancel",item,null,null,null);
    public Task CloseRepeatQueuedAsync(EventData item) =>
        EnqueueEventMutationAsync("close_repeat",item,null,null,null);
    public Task DeleteEventQueuedAsync(EventData item) =>
        EnqueueEventMutationAsync("delete",item,null,null,null);
    async Task EnqueueEventMutationAsync(string action,EventData item,CalendarEventPayload? payload,bool? completed,DateTimeOffset? endAt,string? completionNote=null)
    {
        await syncGate.WaitAsync();
        try {
            RequireLoaded();
            var (parent,day) = SyncQueueRules.SplitOccurrence(item.Id);
            QueueEventLocked(action,parent,Guid.NewGuid().ToString(),payload,day,completed,endAt,false,completionNote:completionNote);
        }
        finally { syncGate.Release(); Changed?.Invoke(); }
        syncTail = SyncNowAsync();
    }
    // A 409 wrote no receipt, so the same operation id may be replayed with confirm_overlap.
    public bool CanConfirmOverlap(SyncQueueItem item) =>
        item is { Endpoint: SyncQueueRules.EventEndpoint, State: SyncStates.Failed, Status: 409, ConflictTitles.Count: > 0 }
        && ReadEventCommand(item) is { Action: "create", ConfirmOverlap: false };

    public async Task ConfirmOverlapAsync(SyncQueueItem item)
    {
        await syncGate.WaitAsync();
        try {
            if (!outbox.Items.Contains(item) || !CanConfirmOverlap(item)) return;
            QueueOverlapRetry(item, ReadEventCommand(item)!);
            RebuildProjection(); QueuePersist();
        }
        finally { syncGate.Release(); }
        Changed?.Invoke(); await SyncNowAsync();
    }

    static void QueueOverlapRetry(SyncQueueItem item, CalendarSyncCommand command)
    {
        item.Command = JsonSerializer.SerializeToElement(command with { ConfirmOverlap = true }, Wire.Json);
        item.State = SyncStates.Pending; item.NextAttempt = 0; item.Error = null; item.Status = null;
    }

    void QueueEventLocked(string action,string entity,string operation,CalendarEventPayload? payload,string? occurrenceDay,
                          bool? completed,DateTimeOffset? endAt,bool confirmOverlap,int? priority=null,string? priorityOrder=null,
                          CalendarEventPayload? baseEvent=null,string? completionNote=null)
    {
        if(outbox.Items.Count >= SyncQueueRules.Capacity) throw new ApiFailure(429,"待同步操作较多，请先联网同步。");
        var body = JsonSerializer.SerializeToElement(new CalendarSyncCommand(action, entity, occurrenceDay,
            payload, completed, endAt, confirmOverlap, priority, 20, priorityOrder, baseEvent, completionNote), Wire.Json);
        outbox.Items.Add(new SyncQueueItem { Id = operation, Endpoint = SyncQueueRules.EventEndpoint, EntityId = entity,
            Title = payload?.Title ?? SyncActionLabel(action), Command = body, CreatedAt = SyncQueueRules.CreateStamp() });
        RebuildProjection();
        Message = QueuedNotice();
        QueuePersist();
    }
    string QueuedNotice() => OfflineMode || OfflineNetwork.IsOffline ? PureOfflineQueuedNotice
        : RequiresSignIn ? ExpiredQueuedNotice : Online ? "已保存到本机，正在同步…" : OfflineQueuedNotice;
    static string SyncActionLabel(string action) => action switch {
        "completion" => "完成日程", "defer" => "延期日程", "cancel" => "废除日程",
        "close_repeat" => "结束重复系列", "delete" => "删除日程", "edit" => "修改日程", _ => "新建日程" };
    string OwnerId => Current?.UserId ?? throw new ApiFailure(401,"请先登录并载入一次账号数据。");
    void RequireLoaded() { if(Current == null) throw new ApiFailure(401,"请先登录并载入一次账号数据。");if(outboxUnavailable)throw new ApiFailure(409,"本机同步队列无法读取，已保留原文件，请先恢复队列或明确清理账号缓存。"); }
    // Dated tasks use the same durable, replayable queue as events and ideas: an offline
    // create/completion/delete is projected immediately and replayed by operation id against
    // the idempotent todo-sync endpoint once the device is online again.
    public async Task<TodoData> SaveTodoAsync(string title,DateOnly day)
    {
        var clean = (title ?? "").Trim();
        if (clean.Length == 0) throw new ApiFailure(422, "请输入待办内容。");
        if (clean.Length > 200) throw new ApiFailure(422, "待办内容不能超过 200 字。");
        TodoData? saved = null;
        await syncGate.WaitAsync();
        try {
            RequireLoaded();
            var operation = Guid.NewGuid().ToString();
            var entity = DeterministicIds.TodoCreate(Current!.UserId, operation);
            saved = QueueTodoLocked("create", entity, operation, clean, day, null, out _);
        }
        finally { syncGate.Release(); Changed?.Invoke(); }
        syncTail = SyncNowAsync();
        return saved ?? throw new ApiFailure(503, "待办尚未写入本机队列，请稍后重试。");
    }
    public async Task<TodoData> CompleteTodoAsync(TodoData item)
    {
        TodoData? projected = null;
        var stamp = DateTimeOffset.UtcNow;
        bool completed = item.CompletedAt == null;
        await syncGate.WaitAsync();
        try {
            RequireLoaded();
            RequireTodoOwner(item);
            var operation = Guid.NewGuid().ToString();
            projected = QueueTodoLocked("completion", item.Id, operation, null, null, completed, out stamp);
        }
        finally { syncGate.Release(); Changed?.Invoke(); }
        syncTail = SyncNowAsync();
        return projected ?? item with { CompletedAt = completed ? stamp : null, UpdatedAt = stamp };
    }
    public async Task DeleteTodoAsync(TodoData item)
    {
        await syncGate.WaitAsync();
        try {
            RequireLoaded();
            RequireTodoOwner(item);
            var operation = Guid.NewGuid().ToString();
            QueueTodoLocked("delete", item.Id, operation, null, null, null, out _);
        }
        finally { syncGate.Release(); Changed?.Invoke(); }
        syncTail = SyncNowAsync();
    }
    TodoData? QueueTodoLocked(string action,string entity,string operation,string? title,DateOnly? due,bool? completed,
        out DateTimeOffset stamp)
    {
        stamp = SyncQueueRules.ParseStamp(SyncQueueRules.CreateStamp());
        if(outbox.Items.Count >= SyncQueueRules.Capacity) throw new ApiFailure(429,"待同步操作较多，请先联网同步。");
        var body = JsonSerializer.SerializeToElement(new TodoSyncCommand(action, entity, title, due, completed), Wire.Json);
        outbox.Items.Add(new SyncQueueItem { Id = operation, Endpoint = SyncQueueRules.TodoEndpoint, EntityId = entity,
            Title = title ?? TodoActionLabel(action), Command = body, CreatedAt = SyncQueueRules.CreateStamp(stamp) });
        RebuildProjection();
        Message = QueuedNotice();
        QueuePersist();
        return Current?.Todos.FirstOrDefault(item => item.Id == entity);
    }
    static string TodoActionLabel(string action) => action switch {
        "completion" => "完成待办", "delete" => "删除待办", _ => "新建待办" };
    void RequireTodoOwner(TodoData item)
    {
        if (item.OwnerId != Current!.UserId) throw new InvalidDataException("待办账号不匹配。");
    }
    // Pending ideas are written to the encrypted queue first and replayed by operation id,
    // so a timeout cannot create a second record and offline input is never lost.
    public Task<string> SaveIdeaQueuedAsync(string title,string note,List<ReferenceLink> links,string? id=null) =>
        EnqueueIdeaAsync(id == null ? "create" : "edit", id, title, note, links);
    public Task<string> AbandonIdeaQueuedAsync(IdeaData item) =>
        EnqueueIdeaAsync("abandon", item.Id, item.Title, item.Note, item.ReferenceLinks);
    async Task<string> EnqueueIdeaAsync(string action,string? ideaId,string title,string note,List<ReferenceLink> links)
    {
        string entity;
        await syncGate.WaitAsync();
        try {
            RequireLoaded();
            if(outbox.Items.Count >= SyncQueueRules.Capacity) throw new ApiFailure(429,"待同步操作较多，请先联网同步。");
            // Read the failed create before dropping it: its operation id is the only valid
            // create id for this entity, because the id was derived from that operation.
            var failedCreate = string.IsNullOrWhiteSpace(ideaId) ? null
                : outbox.Items.FirstOrDefault(item => item.State == SyncStates.Failed && item.EntityId == ideaId &&
                    ReadIdeaCommand(item)?.Action == "create");
            if(!string.IsNullOrWhiteSpace(ideaId)) outbox.Items.RemoveAll(item => item.State == SyncStates.Failed && item.EntityId == ideaId);
            var operation = failedCreate?.Id ?? Guid.NewGuid().ToString();
            // A failed create never wrote a receipt, so replaying it with the same operation id
            // (and the same deterministic id) is safe and is the only valid id for that entity.
            if(failedCreate != null) action = "create";
            entity = ideaId ?? DeterministicIds.IdeaCreate(OwnerId, operation);
            var body = JsonSerializer.SerializeToElement(new { action, idea_id = entity, title, note, reference_links = links }, Wire.Json);
            outbox.Items.Add(new SyncQueueItem { Id = operation, Endpoint = SyncQueueRules.IdeaEndpoint,
                EntityId = entity, Title = title, Command = body, CreatedAt = SyncQueueRules.CreateStamp() });
            RebuildProjection();
            Message = QueuedNotice();
            QueuePersist();
        }
        finally { syncGate.Release(); Changed?.Invoke(); }
        syncTail = SyncNowAsync();
        return entity;
    }
    public Task FlushSyncAsync() => syncTail;
    public async Task RetrySyncAsync(SyncQueueItem item)
    {
        await syncGate.WaitAsync();
        try {
            if (!outbox.Items.Contains(item)) return;
            if (IsRejectedOccurrence(item))
            {
                var command = ReadEventCommand(item)!;
                var (parent, payload, baseline) = SeriesEdit(item.EntityId, command.Event!, command.BaseEvent);
                item.Command = JsonSerializer.SerializeToElement(command with
                    { EventId = parent, Event = payload, BaseEvent = baseline }, Wire.Json);
                item.EntityId = parent;
            }
            item.State = SyncStates.Pending; item.NextAttempt = 0; item.Error = null; item.Status = null;
            RebuildProjection(); QueuePersist();
        }
        finally { syncGate.Release(); }
        Changed?.Invoke(); await SyncNowAsync();
    }
    public async Task DiscardSyncAsync(SyncQueueItem item)
    {
        await syncGate.WaitAsync();
        try {
            outbox.Items.RemoveAll(entry => entry.EntityId == item.EntityId && entry.State == SyncStates.Failed);
            RebuildProjection();
            Message = RequiresSignIn ? "已放弃本次本机更改。" + ExpiredSyncNotice : "已放弃本次本机更改。";
            QueuePersist();
        }
        finally { syncGate.Release(); }
        Changed?.Invoke();
    }
    // Arranging needs the idea on the server: waiting for the queue keeps the source id honest.
    public async Task FlushSyncForEntityAsync(string entityId)
    {
        await syncTail;
        if(!await syncGate.WaitAsync(TimeSpan.FromSeconds(5))) throw new ApiFailure(429,"正在同步，请稍候重试。");
        syncGate.Release();
        await SyncNowAsync();
        if(outbox.Items.Any(item => item.EntityId == entityId)) throw new ApiFailure(503,"事项尚未同步，请稍后重试。");
    }
    public async Task SyncNowAsync()
    {
        if (OfflineMode || OfflineNetwork.IsOffline || resumingOffline) return;
        if(!await syncGate.WaitAsync(0)) return;
        var anySuccess = false;
        WindowsMeasurement? flush = null;
        Exception? flushError = null;
        try {
            if(OfflineMode || OfflineNetwork.IsOffline) return;
            if(Api == null || Current == null || outbox.Items.Count == 0 || RequiresSignIn) return;
            if (outbox.Items.Any(entry => entry.State == SyncStates.Pending &&
                entry.NextAttempt <= DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()))
                flush = WindowsDiagnostics.Measure("windows_outbox", "sync_outbox", Api);
            await FlushCacheAsync();if(queuePersistenceError!=null){flushError=queuePersistenceError;Message="本机队列尚未安全写盘，本次不发送，请检查磁盘后重试。";return;}
            if(Api.Session==null){await Api.ConnectAsync();if(Api.Session!.UserId!=Current.UserId)throw new ApiFailure(401,"会话账号已变化，请重新登录。");foreach(var pending in outbox.Items.Where(entry=>entry.State==SyncStates.Auth)){pending.State=SyncStates.Pending;pending.NextAttempt=0;}}
            SyncBusy = true; Changed?.Invoke();
            while(true) {
                var item = outbox.Items.FirstOrDefault(entry => entry.State == SyncStates.Pending);
                if(item == null || item.NextAttempt > DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()) break;
                if (OfflineMode || OfflineNetwork.IsOffline) break;
                var source=ReadEventCommand(item)?.Event?.SourceIdeaId;
                if(source!=null&&outbox.Items.Any(entry=>entry.Endpoint==SyncQueueRules.IdeaEndpoint&&entry.EntityId==source&&entry.State==SyncStates.Failed)){var rejection=new ApiFailure(422,"请先修正来源事项，再重试排期。");flushError=rejection;MarkSyncFailed(item,rejection);continue;}
                item.State = SyncStates.Sending; Changed?.Invoke();
                JsonElement reply;
                try {
                    reply = await Api.WriteAsync<JsonElement>(HttpMethod.Post, item.Endpoint + "/" + item.Id, item.Command);
                    anySuccess = true;
                }
                catch(ApiFailure failure) when(SyncQueueRules.IsPermanentRejection(failure.Status)) {
                    // Persist the exact retry before sending, including creates and edits replayed after going offline.
                    if (failure is { Status: 409, ConflictTitles.Count: > 0 } &&
                        item.Endpoint == SyncQueueRules.EventEndpoint &&
                        ReadEventCommand(item) is { ConfirmOverlap: false } command &&
                        command.Action is "create" or "edit") {
                        item.ConflictTitles = failure.ConflictTitles.ToList();
                        QueueOverlapRetry(item, command);
                        QueuePersist();
                        await FlushCacheAsync();
                        if (queuePersistenceError != null) {
                            flushError = queuePersistenceError;
                            Message = "本机队列尚未安全写盘，本次不发送，请检查磁盘后重试。";
                            break;
                        }
                        continue;
                    }
                    flushError=failure; MarkSyncFailed(item,failure); continue;
                }
                catch(ApiFailure failure) {
                    flushError = failure;
                    item.Attempts++;
                    if(failure.Status is 401 or 403) {
                        item.State = SyncStates.Auth; item.Error = failure.Message; Online = false; RequiresSignIn = true;
                        Message = "登录已过期，本机修改已保留；请用同一账号重新登录后自动同步。";
                        RebuildProjection(); QueuePersist(); break;
                    }
                    RetrySyncLater(item,failure.Message); Online = false;
                    Message = $"{failure.Message} 本机修改已保留，稍后自动重试。";
                    break;
                }
                catch(Exception error) when(error is HttpRequestException or OperationCanceledException) {
                    flushError = error;
                    RetrySyncLater(item,Explain(error)); Online = false;
                    // A save that already promised reconnect sync keeps that exact notice.
                    if (Message != OfflineQueuedNotice) Message = "网络不可用，本机修改仍在队列中；联网后自动同步。";
                    break;
                }
                catch(Exception error) when(Expected(error)) { flushError=error; RetrySyncLater(item,Explain(error)); break; }
                if (!AcknowledgeSync(item, reply))
                    flushError ??= new InvalidDataException("Invalid sync receipt.");
                else if (item.Endpoint == SyncQueueRules.EventEndpoint && item.ConflictTitles.Count > 0 &&
                    ReadEventCommand(item) is { ConfirmOverlap: true } confirmed &&
                    confirmed.Action is "create" or "edit")
                    EditOverlapSaved?.Invoke((confirmed.Action == "create" ? "新建的日程与「" : "修改后的日程与「") +
                        string.Join("」、「", item.ConflictTitles) + "」有所重叠。");
            }
            if(anySuccess && !RequiresSignIn) { Online = true; Message = outbox.Items.Count == 0 ? "本机修改已全部同步。" : $"已同步 · 仍有 {outbox.Items.Count} 项待处理"; }
        }
        catch (Exception error) when (Expected(error))
        {
            flushError = error;
            if (error is ApiFailure { Status: 401 or 403 }) OnConnectionFailure(error);
            else if (error is HttpRequestException or OperationCanceledException) { Online = false; if (Message != OfflineQueuedNotice) Message = "网络不可用，本机修改仍在队列中；联网后自动同步。"; }
            else Message = Explain(error);
        }
        // SyncNowAsync is also fire-and-forget from a save, so it must never surface an exception.
        catch(Exception error) { flushError=error; Message = "同步时出现异常，本机修改已保留；请稍后重试。"; }
        finally
        {
            if (flushError == null) flush?.Complete();
            else if (flush != null) flush.Fail(flushError);
            else WindowsDiagnostics.Record("windows_outbox", "sync_outbox", 0,
                WindowsDiagnostics.FailureStatus(flushError), error: flushError);
            SyncBusy = false; syncGate.Release(); Changed?.Invoke();
        }
    }
    void RetrySyncLater(SyncQueueItem item,string reason)
    {
        item.Attempts++; item.State = SyncStates.Pending; item.Error = reason;
        item.NextAttempt = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() + SyncQueueRules.RetryDelayMilliseconds(item.Attempts);
        RebuildProjection(); QueuePersist();
    }
    void MarkSyncFailed(SyncQueueItem item,ApiFailure failure)
    {
        // Later commands for the same entity depend on this one, so they fail with it.
        var cascade = false;
        foreach(var entry in outbox.Items) {
            if(entry == item) cascade = true;
            if(!cascade || entry.EntityId != item.EntityId) continue;
            entry.State = SyncStates.Failed; entry.Error = failure.Message; entry.Status = failure.Status;
            entry.ConflictTitles = failure.ConflictTitles.ToList();
        }
        if(item.Endpoint==SyncQueueRules.IdeaEndpoint)foreach(var entry in outbox.Items.Where(entry=>entry.Endpoint==SyncQueueRules.EventEndpoint&&ReadEventCommand(entry)?.Event?.SourceIdeaId==item.EntityId)){
            entry.State=SyncStates.Failed;entry.Error="来源事项尚未被服务器接受，请先修正来源事项后重试排期。";entry.Status=422;
        }
        Message = $"有 {FailedSyncCount} 项修改被服务器拒绝，可在日历、新点子或待办页重试或放弃。";
        RebuildProjection(); QueuePersist();
    }
    bool AcknowledgeSync(SyncQueueItem item,JsonElement reply)
    {
        string? operation = null, owner = null;
        JsonElement payload = default;
        var payloadProperty = item.Endpoint switch {
            SyncQueueRules.EventEndpoint => "event",
            SyncQueueRules.TodoEndpoint => "todo",
            SyncQueueRules.IdeaEndpoint => "idea",
            _ => null };
        if(reply.ValueKind == JsonValueKind.Object) {
            if(reply.TryGetProperty("operation_id",out var id) && id.ValueKind == JsonValueKind.String) operation = id.GetString();
            if(reply.TryGetProperty("user_id",out var user) && user.ValueKind == JsonValueKind.String) owner = user.GetString();
            if(payloadProperty != null && reply.TryGetProperty(payloadProperty,out var body) && body.ValueKind == JsonValueKind.Object) payload = body;
        }
        // Anything short of a matching receipt is inconclusive: keep the id and retry.
        if(operation != item.Id || owner != Current?.UserId || !HasValidReceiptBody(item,reply,payload)) { RetrySyncLater(item,"服务端回执不完整，稍后重试。"); return false; }
        outbox.Items.Remove(item);
        switch(item.Endpoint) {
            case SyncQueueRules.EventEndpoint: ApplyEventAck(item,reply,payload); break;
            case SyncQueueRules.TodoEndpoint: ApplyTodoAck(item,reply,payload); break;
            case SyncQueueRules.IdeaEndpoint: ApplyIdeaAck(payload); break;
        }
        RebuildProjection(); QueuePersist();
        return true;
    }
    void ApplyTodoAck(SyncQueueItem item,JsonElement reply,JsonElement payload)
    {
        if(Current == null) return;
        if(reply.ValueKind == JsonValueKind.Object && reply.TryGetProperty("deleted_id",out var deleted) &&
            deleted.ValueKind == JsonValueKind.String && deleted.GetString() is string removed)
        {
            confirmedTodos.RemoveAll(entry => entry.Id == removed);
            return;
        }
        TodoData? parsed = null;
        if(payload.ValueKind == JsonValueKind.Object)
        {
            try { parsed = payload.Deserialize<TodoData>(Wire.Json); } catch(JsonException) { }
        }
        if(parsed == null || parsed.OwnerId != Current.UserId) { Message = "服务端回执格式异常，已保留本机状态，后台会重新检查。"; return; }
        int index = confirmedTodos.FindIndex(entry => entry.Id == parsed.Id);
        if(index < 0) confirmedTodos.Add(parsed); else confirmedTodos[index] = parsed;
    }
    void ApplyIdeaAck(JsonElement payload)
    {
        if(payload.ValueKind != JsonValueKind.Object || Current == null) return;
        IdeaSyncPayload? parsed = null;
        try { parsed = payload.Deserialize<IdeaSyncPayload>(Wire.Json); } catch(JsonException) { }
        if(parsed == null) { Message = "服务端回执格式异常，已保留本机状态，后台会重新检查。"; return; }
        var existing = confirmedIdeas.FirstOrDefault(idea => idea.Id == parsed.Id);
        var value = new IdeaData(parsed.Id,Current.UserId,parsed.Title,parsed.Note,parsed.ReferenceLinks ?? new(),
            parsed.Status,parsed.CreatedAt,parsed.UpdatedAt,existing?.ArrangedEventId);
        int index = confirmedIdeas.FindIndex(idea => idea.Id == value.Id);
        if(index < 0) confirmedIdeas.Add(value); else confirmedIdeas[index] = value;
    }
    void ApplyEventAck(SyncQueueItem item,JsonElement reply,JsonElement payload)
    {
        if(Current == null) return;
        if(reply.ValueKind == JsonValueKind.Object && reply.TryGetProperty("deleted_id",out var deleted) && deleted.ValueKind == JsonValueKind.String) {
            if(deleted.GetString() is string removed) {
                var parent = removed.Split('~')[0];
                var series = confirmedEvents.FirstOrDefault(entry => entry.Id == parent);
                // Older replies only carry deleted_id. A repeat series is still soft-deleted
                // locally so its completion history survives until the next snapshot.
                if(series != null && series.RepeatWeekdays.Count > 0)
                {
                    int index = confirmedEvents.FindIndex(entry => entry.Id == parent);
                    confirmedEvents[index] = series with { DeletedAt = SyncQueueRules.ParseStamp(item.CreatedAt) };
                }
                else confirmedEvents.RemoveAll(entry => entry.Id == parent);
            }
        } else if(payload.ValueKind == JsonValueKind.Object) {
            var parsed = ReadEventPayload(payload,Current.UserId);
        if(parsed == null) Message = "服务端回执格式异常，已保留本机状态，后台会重新检查。";
            else {
                int index = confirmedEvents.FindIndex(entry => entry.Id == parsed.Id);
                if(index < 0) confirmedEvents.Add(parsed); else confirmedEvents[index] = parsed;
            }
        }
        // Arranging an idea links it locally as soon as the server confirms the event.
        var command = ReadEventCommand(item);
        if(command?.Event?.SourceIdeaId is string ideaId && !string.IsNullOrWhiteSpace(ideaId)) {
            int index = confirmedIdeas.FindIndex(idea => idea.Id == ideaId);
            if(index >= 0) confirmedIdeas[index] = confirmedIdeas[index] with {
                ArrangedEventId = command.EventId, UpdatedAt = SyncQueueRules.ParseStamp(item.CreatedAt) };
        }
    }
    // The sync reply omits owner_id, so it is re-injected before the strict EventData read.
    static EventData? ReadEventPayload(JsonElement payload,string owner)
    {
        try {
            using var buffer = new MemoryStream();
            using(var writer = new Utf8JsonWriter(buffer)) {
                writer.WriteStartObject();
                writer.WriteString("owner_id",owner);
                foreach(var property in payload.EnumerateObject())
                    if(property.Name != "owner_id") property.WriteTo(writer);
                writer.WriteEndObject();
            }
            return JsonSerializer.Deserialize<EventData>(buffer.ToArray(),Wire.Json);
        }
        catch(JsonException) { return null; }
    }
    static IdeaSyncCommand? ReadIdeaCommand(SyncQueueItem item)
    {
        try { return item.Command.Deserialize<IdeaSyncCommand>(Wire.Json); }
        catch { return null; }
    }
    static CalendarSyncCommand? ReadEventCommand(SyncQueueItem item)
    {
        try { return item.Command.Deserialize<CalendarSyncCommand>(Wire.Json); }
        catch { return null; }
    }
    static TodoSyncCommand? ReadTodoCommand(SyncQueueItem item)
    {
        try { return item.Command.Deserialize<TodoSyncCommand>(Wire.Json); }
        catch { return null; }
    }
    void RebuildProjection()
    {
        if(Current == null) return;
        var events = new Dictionary<string,EventData>();
        foreach(var item in confirmedEvents) events[item.Id] = item;
        var ideas = new Dictionary<string,IdeaData>();
        foreach(var idea in confirmedIdeas) ideas[idea.Id] = idea;
        var todos = new Dictionary<string,TodoData>();
        foreach(var todo in confirmedTodos) todos[todo.Id] = todo;
        foreach(var entry in outbox.Items) {
            if(entry.State == SyncStates.Failed) continue;
            var stamp = SyncQueueRules.ParseStamp(entry.CreatedAt);
            if(entry.Endpoint == SyncQueueRules.IdeaEndpoint) ProjectIdeaCommand(entry,ideas,stamp);
            else if(entry.Endpoint == SyncQueueRules.EventEndpoint) ProjectEventCommand(entry,events,stamp);
            else if(entry.Endpoint == SyncQueueRules.TodoEndpoint) ProjectTodoCommand(entry,todos,stamp);
        }
        foreach(var entry in outbox.Items.Where(entry=>entry.State!=SyncStates.Failed&&entry.Endpoint==SyncQueueRules.EventEndpoint)){
            var command=ReadEventCommand(entry);if(command?.Event?.SourceIdeaId is string source&&ideas.TryGetValue(source,out var idea)&&events.ContainsKey(command.EventId))ideas[source]=idea with{ArrangedEventId=command.EventId};
        }
        Current = Current with {
            Ideas = ideas.Values.OrderBy(idea => idea.CreatedAt).ThenBy(idea => idea.Id,StringComparer.Ordinal).ToList(),
            Events = events.Values.OrderBy(item => item.StartAt).ThenBy(item => item.Id,StringComparer.Ordinal).ToList(),
            Todos = todos.Values.OrderBy(todo => todo.DueDate).ThenBy(todo => todo.Id,StringComparer.Ordinal).ToList() };
    }
    void ProjectIdeaCommand(SyncQueueItem entry,Dictionary<string,IdeaData> items,DateTimeOffset stamp)
    {
        var command = ReadIdeaCommand(entry); if(command == null) return;
        items.TryGetValue(command.IdeaId,out var existing);
        if(command.Action == "abandon") {
            if(existing != null) items[existing.Id] = existing with { Status = "abandoned", UpdatedAt = stamp };
        } else if(command.Action == "create" || existing != null) {
            items[command.IdeaId] = new IdeaData(command.IdeaId,Current!.UserId,command.Title,command.Note,
                command.ReferenceLinks ?? new(),"pending",existing?.CreatedAt ?? stamp,stamp,existing?.ArrangedEventId);
        }
    }
    void ProjectTodoCommand(SyncQueueItem entry,Dictionary<string,TodoData> items,DateTimeOffset stamp)
    {
        var command = ReadTodoCommand(entry); if(command == null) return;
        if(command.Action == "delete") { items.Remove(command.TodoId); return; }
        items.TryGetValue(command.TodoId,out var existing);
        if(command.Action == "create") {
            // The server only accepts a non-empty title and a due date for create commands.
            if(string.IsNullOrWhiteSpace(command.Title) || command.DueDate is not DateOnly due) return;
            items[command.TodoId] = new TodoData(command.TodoId,Current!.UserId,command.Title,due,null,
                existing?.CreatedAt ?? stamp,stamp);
        }
        else if(command.Action == "completion" && command.Completed is bool completed && existing != null)
            items[command.TodoId] = existing with { CompletedAt = completed ? stamp : null, UpdatedAt = stamp };
    }
    void ProjectEventCommand(SyncQueueItem entry,Dictionary<string,EventData> items,DateTimeOffset stamp)
    {
        var command = ReadEventCommand(entry); if(command == null) return;
        var id = command.EventId;
        items.TryGetValue(id,out var existing);
        if(command.Action == "delete") {
            // Repeat series keep their row so completed occurrences stay in local history;
            // plain events still disappear immediately, matching the server hard delete.
            if(existing != null && existing.RepeatWeekdays.Count > 0)
                items[id] = existing with { DeletedAt = stamp, UpdatedAt = stamp };
            else items.Remove(id);
            return;
        }
        if(command.Action == "create") {
            var payload = command.Event; if(payload == null) return;
            items[id] = new EventData() {
                Id = id, OwnerId = Current!.UserId, Type = payload.Type, Title = payload.Title,
                StartAt = payload.StartAt, EndAt = payload.EndAt, Timezone = payload.Timezone,
                SkipWeekends = payload.SkipWeekends, WorkdayOnly = payload.WorkdayOnly,
                RepeatWeekdays = payload.RepeatWeekdays ?? new(),
                ReminderOffsetsMinutes = payload.ReminderOffsetsMinutes ?? new(),
                ReminderPhoneEnabled = payload.ReminderPhoneEnabled, ReminderWindowsEnabled = payload.ReminderWindowsEnabled,
                LocationText = payload.LocationText, LocationUrl = payload.LocationUrl, Note = payload.Note,
                Position = payload.Position, ReferenceLinks = payload.ReferenceLinks ?? new(), Source = payload.Source,
                Platform = payload.Platform, RoomNumber=payload.RoomNumber, MeetingUrl = payload.MeetingUrl,
                Priority = payload.Priority, PriorityScale = 20, CreatedAt = stamp, UpdatedAt = stamp };
            return;
        }
        if(existing == null) return;
        switch(command.Action) {
            case "edit" when command.Event is CalendarEventPayload payload:
                existing = existing with { Title = payload.Title, Type = payload.Type, StartAt = payload.StartAt,
                    EndAt = payload.EndAt, Timezone = payload.Timezone, SkipWeekends = payload.SkipWeekends,
                    WorkdayOnly = payload.WorkdayOnly, RepeatWeekdays = payload.RepeatWeekdays ?? new(),
                    ReminderOffsetsMinutes = payload.ReminderOffsetsMinutes ?? new(),
                    ReminderPhoneEnabled = payload.ReminderPhoneEnabled, ReminderWindowsEnabled = payload.ReminderWindowsEnabled,
                    LocationText = payload.LocationText,
                    LocationUrl = payload.LocationUrl, Note = payload.Note, Position = payload.Position,
                    ReferenceLinks = payload.ReferenceLinks ?? new(), Platform = payload.Platform, RoomNumber=payload.RoomNumber??existing.RoomNumber, MeetingUrl = payload.MeetingUrl,
                    Priority = payload.Priority, PriorityScale = 20 };
                break;
            case "priority" when command.Priority is int priority:
                existing = existing with { Priority = priority, PriorityScale = command.PriorityScale, PriorityOrder = command.PriorityOrder };
                break;
            case "completion" when existing.RepeatWeekdays.Count > 0 && command.OccurrenceDay is string day:
                var completions = new Dictionary<string,DateTimeOffset>(existing.RepeatCompletions);
                if(command.Completed == true) completions[day] = stamp; else completions.Remove(day);
                var notes = new Dictionary<string,string>(existing.RepeatCompletionNotes);
                if(command.Completed != true) notes.Remove(day);
                else if(command.CompletionNote != null) notes[day] = command.CompletionNote;
                existing = existing with { RepeatCompletions = completions, RepeatCompletionNotes = notes };
                break;
            case "completion":
                existing = existing with { CompletedAt = command.Completed == true ? stamp : null,
                    CompletionNote = command.Completed == true ? command.CompletionNote ?? existing.CompletionNote : null };
                break;
            case "defer" when command.EndAt is DateTimeOffset end:
                existing = existing with { EndAt = end };
                break;
            case "cancel":
                // Cancelling keeps the record but stops reminders, matching the Web projection.
                existing = existing with { CancelledAt = stamp, ReminderOffsetsMinutes = new() };
                break;
            case "close_repeat":
                existing = existing with { RepeatClosedOn = stamp.ToString("yyyy-MM-dd") };
                break;
        }
        items[id] = existing with { UpdatedAt = stamp };
    }
    public void LinkIdea(string ideaId,string eventId)
    {
        if(Current==null)return;
        confirmedIdeas = confirmedIdeas.Select(i=>i.Id==ideaId?i with{ArrangedEventId=eventId}:i).ToList();
        Current=Current with {Ideas=Current.Ideas.Select(i=>i.Id==ideaId?i with{ArrangedEventId=eventId}:i).ToList()};QueuePersist();Changed?.Invoke();
    }
    public void SetProfile(ProfileData profile)
    { if(Current==null||Current.UserId!=profile.UserId)return;if (Current.Profile != profile) Api?.InvalidateSnapshotRevision();Current=Current with{Profile=profile};QueuePersist(); }

    async Task<T> MutateAsync<T>(Func<Task<T>> write,Action<T> patch)
    {
        if (OfflineMode || OfflineNetwork.IsOffline) throw new ApiFailure(503, "纯离线模式已开启，不会连接网络。");
        if(!await syncGate.WaitAsync(0))throw new ApiFailure(429,"正在同步或保存，请稍候。");
        bool offline = false;
        try {
            offline = !Online || Api?.Session == null;
            RequireOnline(); Busy=true;
            var value=await write(); patch(value); Message="已保存到服务器。"; QueuePersist(); return value;
        }
        catch(Exception error) when(Expected(error)) {
            if(error is HttpRequestException or OperationCanceledException || error is ApiFailure{Status:401 or 403 or 503}) Online=false;
            // RequireOnline's local 401 only reports that this device is offline. Only an
            // authoritative server 401/403 expires the session, and a prior expiry notice must
            // not be replaced by a later offline rejection.
            if (RequiresSignIn || (!offline && error is ApiFailure { Status: 401 or 403 })) {
                RequiresSignIn = true;
                Message = ExpiredSyncNotice;
            }
            else Message = Explain(error);
            throw;
        }
        finally { Busy=false;syncGate.Release();Changed?.Invoke(); }
        // No snapshot reload or automatic retry after an authoritative write response.
    }
    public async Task LogoutAsync()
    {
        await syncGate.WaitAsync();Busy=true;
        signingOut = true;
        var wasOffline = OfflineMode || OfflineNetwork.IsOffline;
        var server=Api?.Server.AbsoluteUri ?? identity?.Server;var owner=identity?.UserId ?? Current?.UserId;
        // Offline logout must never touch auth/logout; the local cache and queue are still cleared.
        try { Changed?.Invoke(); if(Api!=null && !wasOffline)await Api.LogoutAsync(); }
        finally {
            await FlushCacheAsync();++epoch;
            try
            {
                try { cache.ForgetLogin(); }
                finally { if(server!=null&&owner!=null)cache.Forget(server,owner);else cache.ForgetConnection(); }
            }
            finally {Api?.Dispose();Api=null;Current=null;identity=null;Online=false;RequiresSignIn=false;Busy=false;signingOut=false;
                outbox=new SyncOutbox{UserId=""};confirmedIdeas=new();confirmedEvents=new();confirmedTodos=new();
                // Never leave the device stuck in an account-less offline mode after signing out.
                OfflineMode=false;OfflineNetwork.Set(false);
                Message=wasOffline?"已退出，账号缓存与待同步队列已清除，纯离线模式已关闭。":"已退出，账号缓存与待同步队列已清除。";
                syncGate.Release();Changed?.Invoke();}
        }
    }
    void RequireOnline(){
        if(OfflineMode||OfflineNetwork.IsOffline)throw new ApiFailure(503,"纯离线模式已开启，不会连接网络。");
        if(!Online||Api?.Session==null)throw new ApiFailure(401,RequiresSignIn?ExpiredSyncNotice:"离线状态仅能查看缓存，请连接后重试。");
    }
    public static bool Expected(Exception error)=>error is ApiFailure or HttpRequestException or System.IO.IOException or System.IO.InvalidDataException or System.Text.Json.JsonException or OperationCanceledException or System.Security.Cryptography.CryptographicException or UnauthorizedAccessException or ArgumentException or TimeZoneNotFoundException or InvalidTimeZoneException;
    public static string Explain(Exception error)=>error switch{ApiFailure=>error.Message,ArgumentException=>error.Message,OperationCanceledException=>"连接超时，请等待状态更新后再检查操作结果。",HttpRequestException=>"无法连接服务器，请检查网络或 VPN。",_=>"数据格式或本机缓存异常，已保留现有内容。需要时可重新登录。"};
    public void Dispose(){Api?.Dispose();}
}
