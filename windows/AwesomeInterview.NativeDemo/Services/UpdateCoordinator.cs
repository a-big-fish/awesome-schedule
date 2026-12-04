using System;
using System.Threading;
using System.Threading.Tasks;
using Velopack;

namespace AwesomeInterview.NativeDemo;

/// <summary>
/// Owns the single update check/download state so navigation does not lose progress.
/// Checks run on a worker thread; UI subscribers are notified through the dispatcher.
/// </summary>
internal sealed class UpdateCoordinator : IDisposable
{
    readonly WindowsUpdater updater = new();
    readonly Action<Action> dispatch;
    readonly Timer? timer;
    int checking;
    int downloading;

    internal UpdateInfo? Available { get; private set; }
    internal bool Checking { get; private set; }
    internal bool Downloading { get; private set; }
    internal int Progress { get; private set; }
    internal bool Downloaded { get; private set; }
    internal string Message { get; private set; } = "";
    internal bool UpdateAvailable => Available != null;
    internal string? UnavailableReason => updater.UnavailableReason;
    internal string DownloadPage => updater.DownloadPage;
    internal event Action? Changed;

    internal UpdateCoordinator(Action<Action> dispatch)
    {
        this.dispatch = dispatch;
        if (updater.UnavailableReason != null)
        {
            Message = updater.UnavailableReason;
            return;
        }
        // The window triggers the first check when it is loaded; a second check runs
        // once the app has been open for 30 minutes.
        timer = new Timer(_ => _ = CheckAsync(manual: false), null,
            TimeSpan.FromMinutes(30), Timeout.InfiniteTimeSpan);
    }

    internal async Task CheckAsync(bool manual)
    {
        if (updater.UnavailableReason != null || Interlocked.Exchange(ref checking, 1) == 1)
            return;
        Checking = true;
        Message = "正在检查更新…";
        Notify();
        try
        {
            UpdateInfo? update;
            try
            {
                update = await Task.Run(async () => await updater.CheckAsync()).ConfigureAwait(false);
            }
            catch (Exception error) when (WindowsUpdater.IsExpected(error))
            {
                Message = manual ? WindowsUpdater.ErrorMessage(error) : "暂时无法检查更新，可手动重试。";
                return;
            }
            catch (Exception)
            {
                Message = "更新检查失败，请稍后重试。";
                return;
            }
            Available = update;
            Downloaded = false;
            Progress = 0;
            Message = update == null ? "已是当前渠道的最新版本。" : $"新版本 {update.TargetFullRelease.Version} 可用。";
        }
        finally
        {
            Checking = false;
            Interlocked.Exchange(ref checking, 0);
            Notify();
        }
    }

    internal async Task DownloadAsync()
    {
        if (Available is not { } update || Interlocked.Exchange(ref downloading, 1) == 1)
            return;
        Downloading = true;
        Progress = 0;
        Message = "正在后台下载更新…";
        Notify();
        try
        {
            IProgress<int> progress = new Progress<int>(value =>
            {
                Progress = value;
                Notify();
            });
            using var deadline = new CancellationTokenSource(TimeSpan.FromMinutes(10));
            await Task.Run(async () => await updater.DownloadAsync(update, progress.Report, deadline.Token))
                .ConfigureAwait(false);
            Downloaded = true;
            Progress = 100;
            Message = "更新已下载，重启后安装。";
        }
        catch (Exception error) when (WindowsUpdater.IsExpected(error))
        {
            Message = WindowsUpdater.ErrorMessage(error);
        }
        catch (Exception)
        {
            Message = "更新下载失败，请稍后重试。";
        }
        finally
        {
            Downloading = false;
            Interlocked.Exchange(ref downloading, 0);
            Notify();
        }
    }

    internal void Apply()
    {
        if (Available is { } update && Downloaded)
            updater.Apply(update);
    }

    void Notify() => dispatch(() => Changed?.Invoke());

    public void Dispose() => timer?.Dispose();
}
