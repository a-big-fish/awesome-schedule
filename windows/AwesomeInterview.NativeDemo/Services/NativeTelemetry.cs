using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace AwesomeInterview.NativeDemo.Data;

public sealed partial class NativeApi
{
    const int TelemetryBatchSize = 20;
    const int TelemetryBufferSize = 120;
    readonly object telemetryGate = new();
    readonly Queue<WindowsSample> timings = new();
    readonly Timer flushTimer;
    int flushing;
    int lostSamples;

    internal void EnqueueTelemetry(WindowsSample sample)
    {
        lock (telemetryGate)
        {
            // Pure offline mode is a hard stop for telemetry: never queue or send samples.
            if (Session == null || disposed || OfflineNetwork.IsOffline) return;
            if (timings.Count < TelemetryBufferSize) timings.Enqueue(sample);
            else lostSamples++;
        }
    }

    void ClearTelemetry()
    {
        lock (telemetryGate)
        {
            timings.Clear();
            lostSamples = 0;
        }
    }

    internal async Task FlushTelemetryAsync()
    {
        if (OfflineNetwork.IsOffline)
        {
            // Samples collected before the switch are dropped instead of leaving the device later.
            ClearTelemetry();
            return;
        }
        if (Session is not { } session || disposed || Interlocked.Exchange(ref flushing, 1) != 0) return;
        var started = Stopwatch.StartNew();
        try
        {
            using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(15));
            for (int i = 0; i < 6 && Session == session && !disposed; i++)
            {
                WindowsSample[] batch;
                int lost;
                lock (telemetryGate)
                {
                    if (Session != session || disposed) break;
                    batch = timings.Take(TelemetryBatchSize).ToArray();
                    lost = lostSamples;
                    lostSamples = 0;
                }
                if (lost > 0) WindowsDiagnostics.RecordOverflow(lost);
                if (batch.Length == 0) break;
                var status = await PostTelemetryAsync(batch, session, deadline.Token).ConfigureAwait(false);
                if (OfflineNetwork.IsOffline)
                {
                    // The switch flipped while a batch was in flight; never retain it for later.
                    ClearTelemetry();
                    break;
                }
                if (status == HttpStatusCode.UnprocessableEntity)
                {
                    // Older servers may reject new metric names. Preserve their existing coverage.
                    var legacy = batch.Where(row => (row.Metric is "request" or "cache_render") &&
                        !row.Node.StartsWith("windows_", StringComparison.Ordinal))
                        .Select(row => row.Node is "mobile_session" or "mobile_snapshot" ? row with { Node = "mobile" } : row)
                        .ToArray();
                    if (legacy.Length > 0 && !legacy.SequenceEqual(batch))
                    {
                        var fallback = await PostTelemetryAsync(legacy, session, deadline.Token).ConfigureAwait(false);
                        if (IsRetryable(fallback)) break;
                    }
                }
                if (IsRetryable(status)) break;
                lock (telemetryGate)
                {
                    if (timings.TryPeek(out var first) && ReferenceEquals(first, batch[0]))
                        for (int j = 0; j < batch.Length; j++) timings.Dequeue();
                }
            }
        }
        catch (Exception error) when (error is HttpRequestException or OperationCanceledException or ObjectDisposedException)
        {
            if (!disposed) WindowsDiagnostics.Record("windows_telemetry", "telemetry_send", started.Elapsed.TotalMilliseconds, 0, error: error);
        }
        finally { Interlocked.Exchange(ref flushing, 0); }
    }

    async Task<HttpStatusCode> PostTelemetryAsync(WindowsSample[] batch, SessionInfo session, CancellationToken token)
    {
        if (OfflineNetwork.IsOffline) return HttpStatusCode.ServiceUnavailable;
        using var request = new HttpRequestMessage(HttpMethod.Post, "my-schedule/telemetry")
        {
            Content = new FormUrlEncodedContent(new Dictionary<string, string>
            {
                ["payload"] = JsonSerializer.Serialize(new { samples = batch }, Wire.Json)
            })
        };
        request.Headers.Add("X-CSRF-Token", session.CsrfToken);
        var started = Stopwatch.StartNew();
        using var response = await http.SendAsync(request, token).ConfigureAwait(false);
        int status = (int)response.StatusCode;
        if (status != 204) WindowsDiagnostics.Record("windows_telemetry", "telemetry_send", started.Elapsed.TotalMilliseconds, status >= 400 ? status : 0);
        return response.StatusCode;
    }

    static bool IsRetryable(HttpStatusCode status) =>
        status is HttpStatusCode.Unauthorized or HttpStatusCode.Forbidden or HttpStatusCode.RequestTimeout or HttpStatusCode.TooManyRequests ||
        (int)status is >= 300 and < 400 or >= 500;
}
