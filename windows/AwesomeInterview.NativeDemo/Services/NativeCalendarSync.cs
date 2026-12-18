using System;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace AwesomeInterview.NativeDemo.Data;

public sealed partial class NativeApi
{
    internal async Task ReadCalendarEventsAsync(Action<string> onRevision, CancellationToken cancellation)
    {
        if (OfflineNetwork.IsOffline) throw OfflineNetwork.Failure();
        using var offline = CancellationTokenSource.CreateLinkedTokenSource(cancellation, OfflineNetwork.OfflineToken);
        var token = offline.Token;
        using var request = new HttpRequestMessage(HttpMethod.Get, "api/mobile/v1/sync/events");
        request.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("text/event-stream"));
        using var connect = CancellationTokenSource.CreateLinkedTokenSource(token);
        connect.CancelAfter(TimeSpan.FromSeconds(10));
        using var response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, connect.Token)
            .ConfigureAwait(false);
        connect.CancelAfter(Timeout.InfiniteTimeSpan);
        if (!response.IsSuccessStatusCode) throw Failure((int)response.StatusCode);
        if (response.Content.Headers.ContentType?.MediaType != "text/event-stream")
            throw new InvalidDataException("服务端未返回日程更新事件流。");

        using var body = await response.Content.ReadAsStreamAsync(token).ConfigureAwait(false);
        using var reader = new StreamReader(body);
        using var heartbeat = CancellationTokenSource.CreateLinkedTokenSource(token);
        string? kind = null;
        string? data = null;
        while (true)
        {
            heartbeat.CancelAfter(TimeSpan.FromSeconds(55));
            var line = await reader.ReadLineAsync(heartbeat.Token).ConfigureAwait(false);
            if (line == null) return;
            if (line.Length == 0)
            {
                if (kind == "calendar" && data != null) onRevision(ParseCalendarRevision(data));
                kind = data = null;
            }
            else if (line.StartsWith("event:", StringComparison.Ordinal)) kind = line[6..].TrimStart(' ');
            else if (line.StartsWith("data:", StringComparison.Ordinal))
            {
                var value = line[5..].TrimStart(' ');
                data = data == null ? value : data + "\n" + value;
                if (data.Length > 1024) throw new InvalidDataException("日程更新事件超出长度限制。");
            }
        }
    }

    internal async Task<string?> ReadCalendarVersionAsync(CancellationToken cancellation)
    {
        if (OfflineNetwork.IsOffline) throw OfflineNetwork.Failure();
        using var offline = CancellationTokenSource.CreateLinkedTokenSource(cancellation, OfflineNetwork.OfflineToken);
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(offline.Token);
        deadline.CancelAfter(TimeSpan.FromSeconds(8));
        using var request = new HttpRequestMessage(HttpMethod.Get, "api/mobile/v1/sync/version");
        using var response = await http.SendAsync(request, deadline.Token).ConfigureAwait(false);
        if (response.StatusCode == HttpStatusCode.NotFound) return null;
        if (!response.IsSuccessStatusCode) throw Failure((int)response.StatusCode);
        if (response.Content.Headers.ContentType?.MediaType != "application/json")
            throw new InvalidDataException("服务端未返回日程版本。");
        return ParseCalendarRevision(await response.Content.ReadAsStringAsync(deadline.Token).ConfigureAwait(false));
    }

    static string ParseCalendarRevision(string json)
    {
        using var envelope = JsonDocument.Parse(json);
        if (envelope.RootElement.ValueKind == JsonValueKind.Object &&
            envelope.RootElement.TryGetProperty("revision", out var field) && field.ValueKind == JsonValueKind.String &&
            ulong.TryParse(field.GetString(), NumberStyles.None, CultureInfo.InvariantCulture, out var revision))
            return revision.ToString(CultureInfo.InvariantCulture);
        throw new InvalidDataException("日程版本无效。");
    }
}
