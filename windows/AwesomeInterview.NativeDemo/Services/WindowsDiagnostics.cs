using System;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Threading;
using System.Threading.Channels;
using System.Threading.Tasks;

namespace AwesomeInterview.NativeDemo.Data;

internal sealed record WindowsSample(string Node, string Metric, double Duration, int Status, string? TraceId = null);

internal static class WindowsDiagnostics
{
    static WindowsDiagnosticLog? log;

    internal static string DirectoryPath => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AwesomeInterviewNative", "logs");

    internal static void Start() => Interlocked.Exchange(ref log, new WindowsDiagnosticLog(DirectoryPath))?.Dispose();

    internal static void Stop()
    {
        Interlocked.Exchange(ref log, null)?.Dispose();
    }

    internal static WindowsMeasurement Measure(string node, string metric, NativeApi? api = null, string? traceId = null) =>
        new(node, metric, api, traceId);

    internal static int FailureStatus(Exception error) => error switch
    {
        ApiFailure { Status: 301 or 302 or 303 or 307 or 308 } => 401,
        ApiFailure failure => failure.Status,
        System.Net.Http.HttpRequestException { StatusCode: { } status } => (int)status,
        _ => 0
    };

    internal static void RecordOverflow(int count) =>
        Volatile.Read(ref log)?.Write(new WindowsSample("windows_telemetry", "telemetry_overflow", 0, 503), dropped: count);

    internal static void Record(string node, string metric, double duration, int status = 200,
        NativeApi? api = null, Exception? error = null, string? traceId = null)
    {
        if (!double.IsFinite(duration)) return;
        var sample = new WindowsSample(node, metric, Math.Clamp(duration, 0, metric == "update_download" ? 600000 : 120000), status, traceId);
        api?.EnqueueTelemetry(sample);
        if (status == 0 || status >= 400 || duration >= 1000 || metric is "startup_render" or "update_check" or "update_download" or "update_apply" or "update_prepare")
            Volatile.Read(ref log)?.Write(sample, error);
    }
}

internal sealed class WindowsMeasurement(string node, string metric, NativeApi? api, string? traceId)
{
    readonly Stopwatch stopwatch = Stopwatch.StartNew();

    internal void Complete(int status = 200) =>
        WindowsDiagnostics.Record(node, metric, stopwatch.Elapsed.TotalMilliseconds, status, api, traceId: traceId);

    internal void Fail(Exception error) =>
        WindowsDiagnostics.Record(node, metric, stopwatch.Elapsed.TotalMilliseconds,
            WindowsDiagnostics.FailureStatus(error), api, error, traceId);
}

internal sealed class WindowsDiagnosticLog : IDisposable
{
    const long MaxBytes = 1024 * 1024;
    readonly Channel<string> pending = Channel.CreateBounded<string>(new BoundedChannelOptions(128)
    {
        SingleReader = true, FullMode = BoundedChannelFullMode.DropOldest
    });
    readonly Task writer;

    internal WindowsDiagnosticLog(string directory)
    {
        writer = Task.Run(() => WriteAsync(directory));
    }

    internal void Write(WindowsSample sample, Exception? error = null, int? dropped = null)
    {
        pending.Writer.TryWrite(JsonSerializer.Serialize(new
        {
            time = DateTimeOffset.UtcNow,
            version = WindowsUpdater.Version,
            sample.Node,
            sample.Metric,
            duration_ms = Math.Round(sample.Duration, 1),
            sample.Status,
            sample.TraceId,
            error_type = error?.GetType().Name,
            dropped_samples = dropped
        }, Wire.Json));
    }

    async Task WriteAsync(string directory)
    {
        string path = Path.Combine(directory, "diagnostics.jsonl");
        await foreach (string entry in pending.Reader.ReadAllAsync().ConfigureAwait(false))
        {
            try
            {
                Directory.CreateDirectory(directory);
                if (new FileInfo(path) is { Exists: true, Length: >= MaxBytes })
                    File.Move(path, path + ".1", overwrite: true);
                await File.AppendAllTextAsync(path, entry + Environment.NewLine).ConfigureAwait(false);
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
        }
    }

    public void Dispose()
    {
        pending.Writer.TryComplete();
        writer.Wait(TimeSpan.FromMilliseconds(750));
    }
}