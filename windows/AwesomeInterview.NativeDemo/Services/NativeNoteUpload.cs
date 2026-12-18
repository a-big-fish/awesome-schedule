using System;
using System.IO;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace AwesomeInterview.NativeDemo.Data;

public sealed partial class NativeApi
{
    internal async Task<string> UploadNoteImageAsync(byte[] bytes, CancellationToken cancellation = default)
    {
        if (OfflineNetwork.IsOffline) throw OfflineNetwork.Failure();
        if (bytes.Length == 0 || bytes.Length > 8 * 1024 * 1024)
            throw new ApiFailure(413, "单张备注图片不能超过 8 MB。");
        using var offline = CancellationTokenSource.CreateLinkedTokenSource(cancellation, OfflineNetwork.OfflineToken);
        cancellation = offline.Token;
        using var content = new ByteArrayContent(bytes);
        content.Headers.ContentType = new MediaTypeHeaderValue("application/octet-stream");
        using var request = new HttpRequestMessage(HttpMethod.Post, "my-schedule/note-images") { Content = content };
        var session = Session ?? throw new ApiFailure(401, "请先登录。");
        request.Headers.Add("X-CSRF-Token", session.CsrfToken);
        request.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
        HttpResponseMessage response;
        try
        {
            response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellation)
                .ConfigureAwait(false);
        }
        catch (OperationCanceledException) when (OfflineNetwork.IsOffline) { throw OfflineNetwork.Failure(); }
        using var responseLifetime = response;
        if (!response.IsSuccessStatusCode) throw Failure((int)response.StatusCode);
        using var payload = JsonDocument.Parse(await response.Content.ReadAsStringAsync(cancellation).ConfigureAwait(false));
        string? url = payload.RootElement.TryGetProperty("url", out var value) ? value.GetString() : null;
        if (string.IsNullOrWhiteSpace(url)) throw new InvalidDataException("服务没有返回图片地址。");
        string extension;
        try { extension = ScheduleNoteImages.Format(url); }
        catch (ArgumentException ex) { throw new InvalidDataException("服务返回的图片地址无效。", ex); }
        var digest = Convert.ToHexStringLower(SHA256.HashData(bytes));
        if (url.EndsWith($"/{digest}.{extension}", StringComparison.Ordinal))
            CacheNoteImage(session.UserId, url, bytes);
        return url;
    }
}
