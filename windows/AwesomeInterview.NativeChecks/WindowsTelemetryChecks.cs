using System.IO;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using AwesomeInterview.NativeDemo.Data;

internal static class WindowsTelemetryChecks
{
    internal static async Task RunAsync(Action<bool, string> check)
    {
        var batches = new List<string>();
        string? trace = null;
        using var api = new NativeApi("https://telemetry.test/", new Routing(async (request, token) =>
        {
            switch (request.RequestUri!.AbsolutePath)
            {
                case "/api/mobile/v1/session":
                    return Json("""{"user_id":"fixture","csrf_token":"test-csrf"}""");
                case "/api/mobile/v1/plaza":
                    trace = request.Headers.GetValues("X-Awesome-Trace-ID").Single();
                    return Json("{}");
                case "/my-schedule/telemetry":
                    string form = await request.Content!.ReadAsStringAsync(token);
                    batches.Add(WebUtility.UrlDecode(form["payload=".Length..]));
                    return new HttpResponseMessage(batches.Count switch
                    {
                        1 => HttpStatusCode.ServiceUnavailable,
                        2 => HttpStatusCode.RequestTimeout,
                        _ => HttpStatusCode.NoContent
                    });
                default:
                    throw new InvalidOperationException("Unexpected fixture endpoint");
            }
        }));

        await api.ConnectAsync();
        await api.GetAsync<JsonElement>("api/mobile/v1/plaza?company=fixture-company");
        await api.FlushTelemetryAsync();
        await api.FlushTelemetryAsync();
        await api.FlushTelemetryAsync();

        await api.FlushTelemetryAsync();
        check(batches.Count == 3 && batches.All(batch => batch == batches[0]), "Windows telemetry retries the same batch and dequeues after success");
        using var payload = JsonDocument.Parse(batches[0]);
        var samples = payload.RootElement.GetProperty("samples").EnumerateArray().ToArray();
        check(Guid.TryParseExact(trace, "N", out _) && samples.Length == 2 &&
            samples.All(row => row.GetProperty("trace_id").GetString() == trace &&
                               row.GetProperty("node").GetString() == "plaza_search") &&
            samples.Select(row => row.GetProperty("metric").GetString()).SequenceEqual(new[] { "request", "response_decode" }) &&
            !batches[0].Contains("fixture-company", StringComparison.Ordinal),
            "Windows timings correlate client stages without sending the search terms");
        check(NativeApi.Node("api/mobile/v1/plaza?company=&page=1") == "plaza",
            "An unfiltered plaza load keeps its own percentile group");
        var directory = Path.Combine(Path.GetTempPath(), "awesome-diagnostic-check-" + Guid.NewGuid().ToString("N"));
        try
        {
            using (var log = new WindowsDiagnosticLog(directory))
                log.Write(new WindowsSample("plaza_search", "request", 50, 0, trace),
                          new HttpRequestException("secret-fixture-message"));
            string line = File.ReadAllText(Path.Combine(directory, "diagnostics.jsonl"));
            using var entry = JsonDocument.Parse(line);
            check(entry.RootElement.GetProperty("trace_id").GetString() == trace &&
                entry.RootElement.GetProperty("error_type").GetString() == "HttpRequestException" &&
                !line.Contains("secret-fixture-message", StringComparison.Ordinal),
                "Windows diagnostic log retains the trace and exception type without raw error text");
        }
        finally
        {
            if (Directory.Exists(directory))
            {
                File.Delete(Path.Combine(directory, "diagnostics.jsonl"));
                Directory.Delete(directory);
            }
        }
    }

    static HttpResponseMessage Json(string body) => new(HttpStatusCode.OK)
    {
        Content = new StringContent(body, Encoding.UTF8, "application/json")
    };

    sealed class Routing(Func<HttpRequestMessage, CancellationToken, Task<HttpResponseMessage>> route) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken) =>
            route(request, cancellationToken);
    }
}
