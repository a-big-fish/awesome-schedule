using System;
using System.Threading;
using System.Threading.Tasks;
using Velopack;
using AwesomeInterview.NativeDemo.Data;

namespace AwesomeInterview.NativeDemo;

/// <summary>
/// Owns the single update check/download state so navigation does not lose progress.
/// Checks run on a worker thread; UI subscribers are notified through the dispatcher.
/// </summary>
internal sealed class UpdateCoordinator : IDisposable
{
    static readonly TimeSpan RegularInterval = TimeSpan.FromMinutes(30);
    static readonly TimeSpan RetryInterval = TimeSpan.FromMinutes(2);

    readonly CancellationTokenSource lifetime = new();
    readonly WindowsUpdater updater;
    readonly Func<NativeApi?>? sessionApi;
    readonly Action<Action> dispatch;
    readonly ITimer? timer;
    readonly object timerGate = new();
    bool started;
    bool disposed;
    int operation;

    internal UpdateInfo? Available { get; private set; }
    internal bool Checking { get; private set; }
    internal bool Downloading { get; private set; }
    internal int Progress { get; private set; }
    internal bool Downloaded { get; private set; }
    internal string Message { get; private set; } = "";
    internal bool UpdateAvailable => Available != null;
    internal string? UnavailableReason => OfflineNetwork.IsOffline ? "纯离线模式已开启，不会检查更新。" : updater.UnavailableReason;
    internal string DownloadPage => updater.DownloadPage;
    internal event Action? Changed;

    internal UpdateCoordinator(Action<Action> dispatch, WindowsUpdater? updater = null, TimeProvider? time = null, Func<NativeApi?>? sessionApi = null)
    {
        this.dispatch = dispatch;
        this.sessionApi = sessionApi;
        this.updater = updater ?? new();
        if (this.updater.UnavailableReason is { } reason)
        {
            Message = reason;
            return;
        }
        timer = (time ?? TimeProvider.System).CreateTimer(_ => _ = CheckAsync(manual: false), null,
            Timeout.InfiniteTimeSpan, Timeout.InfiniteTimeSpan);
    }

    internal void Start()
    {
        // While pure offline mode is on no timer is armed at all; a later online switch calls
        // Start again (or CheckAsync) and schedules the first check immediately.
        if (OfflineNetwork.IsOffline) return;
        lock (timerGate)
        {
            if (timer == null || started || disposed) return;
            started = true;
            timer.Change(TimeSpan.Zero, RegularInterval);
        }
    }

    internal async Task CheckAsync(bool manual)
    {
        if (OfflineNetwork.IsOffline)
        {
            // Leave the previous online message untouched: the settings page renders its own
            // pure-offline notice, and a stale "offline" message must not survive the next switch.
            return;
        }
        if (updater.UnavailableReason != null || Volatile.Read(ref disposed) ||
            Interlocked.CompareExchange(ref operation, 1, 0) != 0)
            return;
        var measure = WindowsDiagnostics.Measure("windows_update", "update_check", sessionApi?.Invoke());
        TimeSpan nextCheck = RegularInterval;
        Checking = true;
        Message = "正在检查更新…";
        Notify();
        try
        {
            UpdateInfo? update;
            try
            {
                update = await Task.Run(updater.CheckAsync).ConfigureAwait(false);
            }
            catch (Exception error) when (WindowsUpdater.IsExpected(error))
            {
                measure.Fail(error);
                nextCheck = RetryInterval;
                Message = manual ? WindowsUpdater.ErrorMessage(error) : "暂时无法检查更新，稍后会自动重试。";
                return;
            }
            catch (Exception error)
            {
                measure.Fail(error);
                nextCheck = RetryInterval;
                Message = "更新检查失败，请稍后重试。";
                return;
            }
            if (!Equals(Available?.TargetFullRelease.Version, update?.TargetFullRelease.Version))
            {
                Downloaded = false;
                Progress = 0;
            }
            measure.Complete();
            Available = update;
            Message = update == null ? "已是当前渠道的最新版本。"
                : Downloaded ? "更新已下载，重启后安装。" : $"新版本 {update.TargetFullRelease.Version} 可用。";
        }
        finally
        {
            Checking = false;
            lock (timerGate)
            {
                if (started && !disposed) timer!.Change(nextCheck, RegularInterval);
            }
            Interlocked.Exchange(ref operation, 0);
            Notify();
        }
    }

    internal async Task DownloadAsync()
    {
        if (OfflineNetwork.IsOffline)
        {
            // Downloading is hidden offline; stop silently without touching the last online state.
            return;
        }
        if (Volatile.Read(ref disposed) || Interlocked.CompareExchange(ref operation, 1, 0) != 0)
            return;
        if (Available is not { } update || Downloaded)
        {
            Interlocked.Exchange(ref operation, 0);
            return;
        }
        var measure = WindowsDiagnostics.Measure("windows_update", "update_download", sessionApi?.Invoke());
        Downloading = true;
        Progress = 0;
        Message = "正在后台下载更新…";
        Notify();
        try
        {
            void ReportProgress(int value)
            {
                Progress = value;
                Notify();
            }
            // The download source times out stalled reads, not a slow transfer making progress.
            await Task.Run(() => updater.DownloadAsync(update, ReportProgress, lifetime.Token))
                .ConfigureAwait(false);
            measure.Complete();
            Downloaded = true;
            Progress = 100;
            Message = "更新已下载，重启后安装。";
        }
        catch (Exception error) when (WindowsUpdater.IsExpected(error))
        {
            measure.Fail(error);
            Message = WindowsUpdater.ErrorMessage(error);
        }
        catch (Exception error)
        {
            measure.Fail(error);
            Message = "更新下载失败，请稍后重试。";
        }
        finally
        {
            Downloading = false;
            Interlocked.Exchange(ref operation, 0);
            Notify();
        }
    }

    internal void Apply()
    {
        if (Available is not { } update || !Downloaded) return;
        var measure = WindowsDiagnostics.Measure("windows_update", "update_apply", sessionApi?.Invoke());
        try { updater.Apply(update); measure.Complete(); }
        catch (Exception error) { measure.Fail(error); throw; }
    }

    void Notify()
    {
        if (!Volatile.Read(ref disposed)) dispatch(() => { if (!disposed) Changed?.Invoke(); });
    }

    public void Dispose()
    {
        lock (timerGate)
        {
            disposed = true;
            timer?.Dispose();
        }
        lifetime.Cancel();
    }
}
