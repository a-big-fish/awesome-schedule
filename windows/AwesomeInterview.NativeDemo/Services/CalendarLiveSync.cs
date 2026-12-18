using System;
using System.Diagnostics;
using System.Threading;
using System.Threading.Channels;
using System.Threading.Tasks;

namespace AwesomeInterview.NativeDemo.Data;

// Owned by the desktop dispatcher. Reading the network stream never holds the workspace gate.
internal sealed class CalendarLiveSync(WorkspaceRepository repository, NativeApi owner, Func<bool> calendarVisible)
{
    readonly Channel<string?> hints = Channel.CreateBounded<string?>(new BoundedChannelOptions(1)
    {
        SingleReader = true, SingleWriter = true, FullMode = BoundedChannelFullMode.DropOldest
    });

    internal async Task RunAsync(CancellationToken cancellation)
    {
        // Pure offline mode cancels the long-lived stream and poll waits through the shared
        // offline token; the desktop resumes the subscription when networking returns.
        using var linked = CancellationTokenSource.CreateLinkedTokenSource(cancellation, OfflineNetwork.OfflineToken);
        try { await Task.WhenAll(ListenAsync(linked.Token), ApplyAsync(linked.Token)); }
        catch (OperationCanceledException) when (cancellation.IsCancellationRequested || OfflineNetwork.IsOffline) { }
        catch (ObjectDisposedException) when (cancellation.IsCancellationRequested || OfflineNetwork.IsOffline) { }
        catch (Exception error) when (!cancellation.IsCancellationRequested && OfflineNetwork.IsOffline &&
            WorkspaceRepository.Expected(error)) { }
    }

    async Task ListenAsync(CancellationToken cancellation)
    {
        var clock = Stopwatch.StartNew();
        TimeSpan nextStream = TimeSpan.Zero;
        TimeSpan? lastProbe = null;
        int failures = 0;
        while (!cancellation.IsCancellationRequested)
        {
            if (OfflineNetwork.IsOffline || repository.CalendarSubscriptionApi != owner) return;
            if (clock.Elapsed >= nextStream)
            {
                bool receivedRevision = false;
                bool unsupported = false;
                try
                {
                    await owner.ReadCalendarEventsAsync(revision =>
                    {
                        receivedRevision = true;
                        hints.Writer.TryWrite(revision);
                    }, cancellation);
                }
                catch (ApiFailure error) when (error.Status == 404) { unsupported = true; }
                catch (Exception error) when (!cancellation.IsCancellationRequested && WorkspaceRepository.Expected(error)) { }

                if (OfflineNetwork.IsOffline || repository.CalendarSubscriptionApi != owner) return;
                failures = receivedRevision ? 0 : Math.Min(failures + 1, 4);
                var delay = unsupported ? TimeSpan.FromMinutes(2) : TimeSpan.FromSeconds(1 << failures) +
                    TimeSpan.FromMilliseconds(Random.Shared.Next(0, 750));
                nextStream = clock.Elapsed + delay;
            }

            // Most sessions stay on the stream. A disconnected client checks the cheap revision;
            // an older server needs a targeted calendar read only while a schedule can be seen.
            var now = clock.Elapsed;
            var visible = calendarVisible();
            var pollInterval = visible ? TimeSpan.FromSeconds(30) : TimeSpan.FromMinutes(2);
            if (failures > 0 && (lastProbe == null || now - lastProbe.Value >= pollInterval))
            {
                lastProbe = now;
                try
                {
                    var revision = await owner.ReadCalendarVersionAsync(cancellation);
                    if (revision != null || visible) hints.Writer.TryWrite(revision);
                }
                catch (ApiFailure error) when (error.Status is 401 or 403 or 301 or 302 or 303 or 307 or 308)
                {
                    // The normal workspace read revalidates the session without trusting a proxy response.
                    hints.Writer.TryWrite(null);
                }
                catch (Exception error) when (!cancellation.IsCancellationRequested && WorkspaceRepository.Expected(error)) { }
            }

            if (OfflineNetwork.IsOffline || repository.CalendarSubscriptionApi != owner) return;
            var next = nextStream - clock.Elapsed;
            if (next > TimeSpan.Zero) await Task.Delay(next < TimeSpan.FromSeconds(5) ? next : TimeSpan.FromSeconds(5), cancellation);
        }
    }

    async Task ApplyAsync(CancellationToken cancellation)
    {
        string? applied = null;
        while (await hints.Reader.WaitToReadAsync(cancellation))
        {
            await Task.Delay(TimeSpan.FromMilliseconds(200), cancellation);
            if (!hints.Reader.TryRead(out var revision)) continue;
            while (revision == null || revision != applied)
            {
                if (await repository.RevalidateCalendarAsync(owner, cancellation))
                {
                    applied = revision;
                    break;
                }
                if (repository.CalendarSubscriptionApi != owner) break;
                // Keep the pending hint after a failed read, even when the stream still looks healthy.
                await Task.Delay(TimeSpan.FromSeconds(5), cancellation);
                if (hints.Reader.TryRead(out var latest)) revision = latest;
            }
        }
    }
}
