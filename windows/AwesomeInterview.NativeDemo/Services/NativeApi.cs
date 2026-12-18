using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace AwesomeInterview.NativeDemo.Data;

public sealed class ApiFailure : Exception
{
    public int Status { get; }
    public IReadOnlyList<string> ConflictTitles { get; init; } = Array.Empty<string>();
    public ApiFailure(int status, string message) : base(message) => Status = status;
}

public sealed partial class NativeApi : IDisposable
{
    readonly CookieContainer cookies = new();
    EntityTagHeaderValue? snapshotRevision;
    internal static string? Node(string path, string method = "GET")
    {
        // HttpClient resolves relative requests in place before the decode phase.
        if (Uri.TryCreate(path, UriKind.Absolute, out var uri) && uri.Scheme is "https" or "http")
            path = uri.PathAndQuery;
        var parts = path.Split('?', 2);
        path = parts[0].Trim('/');
        if (path.StartsWith("my-schedule/admin", StringComparison.Ordinal)) return null;
        if (path.StartsWith("my-schedule/note-images/", StringComparison.Ordinal)) return "note_image";
        if (path.StartsWith("api/mobile/v1/", StringComparison.Ordinal))
        {
            var resource = path["api/mobile/v1/".Length..];
            if (resource == "session") return "mobile_session";
            if (resource == "snapshot") return "mobile_snapshot";
            if (resource == "sync/version") return "mobile_version";
            if (resource == "sync/events") return "mobile_stream";
            if (resource == "speech/transcribe") return "speech";
            if (resource == "workspace/interviews") return "interviews";
            if (resource == "workspace/resume/document") return "resume_file";
            if (resource == "workspace/resume") return method == "GET" ? "resume_state" : "resume_upload";
            if (resource.StartsWith("workspace/experiences/", StringComparison.Ordinal))
            {
                if (resource.EndsWith("/draft", StringComparison.Ordinal)) return "draft";
                if (resource.EndsWith("/document", StringComparison.Ordinal)) return "pdf";
                return "experience_write";
            }
            if (resource == "bagu/plaza") return "bagu";
            if (resource.StartsWith("bagu/plaza/", StringComparison.Ordinal)) return "bagu_detail";
            if (resource == "bagu/favorites/sync") return "bagu_favorite";
            if (resource.StartsWith("bagu/", StringComparison.Ordinal) && resource.EndsWith("/annotation", StringComparison.Ordinal)) return "bagu_annotation";
            if (resource.StartsWith("bagu/", StringComparison.Ordinal) && resource.EndsWith("/review", StringComparison.Ordinal)) return "bagu_review";
            if (resource.StartsWith("todo-sync/", StringComparison.Ordinal)) return "todo_sync";
            if (resource == "profile") return "profile";
            if (resource == "calendar" || resource.StartsWith("todos", StringComparison.Ordinal)) return "calendar";
            if (resource.StartsWith("ideas", StringComparison.Ordinal)) return "ideas";
            if (resource == "experiences") return method == "GET" ? "experiences" : "experience_write";
            if (resource.StartsWith("experiences/", StringComparison.Ordinal)) return method == "GET" ? "editor" : "experience_write";
            if (resource == "resume") return method == "GET" ? "resume_state" : "resume_upload";
            if (resource == "plaza")
            {
                bool search = parts.Length == 2 && parts[1].Split('&').Any(field =>
                    field.StartsWith("company=", StringComparison.Ordinal) && field.Length > "company=".Length);
                return search ? "plaza_search" : "plaza";
            }
            if (resource.StartsWith("plaza/", StringComparison.Ordinal)) return "plaza_detail";
            if (resource == "events/parse") return "event_parse";
            if (resource == "events/interpret") return "event_interpret";
            if (resource.StartsWith("events", StringComparison.Ordinal)) return method == "GET" ? "calendar" : "event_write";
        }
        if (path.Contains("/workspace/experiences/", StringComparison.Ordinal) || path.Contains("/experiences/", StringComparison.Ordinal))
            return path[(path.LastIndexOf('/') + 1)..] switch
            {
                "draft" => "draft", "parse" or "parse-file" => "parse",
                "document" or "export.pdf" => "pdf", "export.md" => "markdown",
                _ => method == "GET" ? "editor" : "experience_write"
            };
        if (path.Contains("idea-sync", StringComparison.Ordinal) || path.Contains("/ideas", StringComparison.Ordinal)) return "ideas";
        if (path.Contains("calendar-sync", StringComparison.Ordinal)) return "event_write";
        if (path.EndsWith("/experiences", StringComparison.Ordinal)) return method == "GET" ? "experiences" : "experience_write";
        return path switch { "auth/login" => "login", "auth/logout" => "logout", _ => "mobile" };
    }

    public void RecordPage(string node, double duration) =>
        WindowsDiagnostics.Record(node, "cache_render", duration, api: this);

    const string TraceHeader = "X-Awesome-Trace-ID";

    static string BeginTrace(HttpRequestMessage request)
    {
        string traceId = Guid.NewGuid().ToString("N");
        request.Headers.Add(TraceHeader, traceId);
        return traceId;
    }

    static string? TraceId(HttpRequestMessage request) =>
        request.Headers.TryGetValues(TraceHeader, out var values) ? values.FirstOrDefault() : null;

    async Task<HttpResponseMessage> SendMeasuredAsync(HttpRequestMessage request, CancellationToken cancellation = default)
    {
        if (OfflineNetwork.IsOffline) throw OfflineNetwork.Failure();
        // In-flight requests are abandoned when the offline switch turns on; new requests
        // never reach the transport because of the check above.
        using var offline = CancellationTokenSource.CreateLinkedTokenSource(cancellation, OfflineNetwork.OfflineToken);
        cancellation = offline.Token;
        string? node = Node(request.RequestUri?.ToString() ?? "", request.Method.Method);
        if (node == null) return await http.SendAsync(request, cancellation).ConfigureAwait(false);
        var measure = WindowsDiagnostics.Measure(node, "request", this, BeginTrace(request));
        try
        {
            var response = await http.SendAsync(request, cancellation).ConfigureAwait(false);
            measure.Complete((int)response.StatusCode);
            return response;
        }
        catch (Exception error) { measure.Fail(error); throw; }
    }

    readonly HttpClient http;
    public Uri Server { get; }
    public SessionInfo? Session { get; private set; }
    public NativeApi(string address, HttpMessageHandler? transport = null)
    {
        var uri = new Uri(address.Trim());
        if (uri.Scheme != "https" && !(uri.Scheme == "http" && uri.IsLoopback)) throw new ArgumentException("服务地址必须使用 HTTPS；本机调试可用 HTTP。");
        if (!string.IsNullOrEmpty(uri.UserInfo) || uri.AbsolutePath != "/" || uri.Query != "" || uri.Fragment != "") throw new ArgumentException("请填写网站根地址，不包含路径、参数或账号。");
        Server = uri;
        http = new HttpClient(transport ?? new HttpClientHandler
        {
            CookieContainer = cookies, AllowAutoRedirect = false, AutomaticDecompression = DecompressionMethods.GZip
        }) { BaseAddress = uri, Timeout = TimeSpan.FromSeconds(180) };
        http.DefaultRequestHeaders.Add("X-Awesome-Client","windows");
        flushTimer=new Timer(_=>{_ = FlushTelemetryAsync();},null,TimeSpan.FromMinutes(1),TimeSpan.FromMinutes(1));
    }
    public string? SessionCookie => cookies.GetCookies(Server)["schedule_session"]?.Value;
    public void RestoreCookie(string value) => cookies.Add(Server, new Cookie("schedule_session", value, "/") { Secure = Server.Scheme == "https", HttpOnly = true });
    public async Task LoginAsync(string identifier, string password, CancellationToken cancellation = default)
    {
        var measure = WindowsDiagnostics.Measure("login", "login_flow", this);
        try
        {
            using var loginPage = new HttpRequestMessage(HttpMethod.Get, "auth/login");
            using var page = await SendMeasuredAsync(loginPage, cancellation);
            if (page.StatusCode != HttpStatusCode.OK && page.StatusCode != HttpStatusCode.SeeOther) throw Failure((int)page.StatusCode);
            var csrf = cookies.GetCookies(Server)["schedule_guest_csrf"]?.Value;
            if (csrf == null) throw new ApiFailure(403, "无法建立登录会话，请重试。");
            using var request = new HttpRequestMessage(HttpMethod.Post, "auth/login")
            {
                Content = new FormUrlEncodedContent(new Dictionary<string, string>
                {
                    ["identifier"] = identifier, ["password"] = password, ["csrf_token"] = csrf, ["next"] = "/my-schedule"
                })
            };
            using var response = await SendMeasuredAsync(request, cancellation);
            if (response.StatusCode != HttpStatusCode.SeeOther) throw Failure((int)response.StatusCode);
            await ConnectAsync(cancellation);
            measure.Complete();
        }
        catch (Exception error) { measure.Fail(error); throw; }
    }
    public async Task ConnectAsync(CancellationToken cancellation = default)
    {
        var session = await GetAsync<SessionInfo>("api/mobile/v1/session", cancellation);
        if (string.IsNullOrWhiteSpace(session.UserId) || string.IsNullOrWhiteSpace(session.CsrfToken)) throw new InvalidDataException("服务端会话格式无效。");
        if (Session?.UserId != session.UserId)
        {
            ClearNoteImages();
            ClearTelemetry();
            snapshotRevision = null;
        }
        Session = session;
    }
    public async Task<Snapshot> SnapshotAsync(CancellationToken cancellation = default) =>
        await ReadSnapshotAsync(revalidate: false, cancellation) ??
        throw new InvalidDataException("服务未返回工作区快照。");

    internal void InvalidateSnapshotRevision() => snapshotRevision = null;

    internal Task<Snapshot?> RefreshSnapshotAsync(CancellationToken cancellation = default) =>
        ReadSnapshotAsync(revalidate: true, cancellation);

    async Task<Snapshot?> ReadSnapshotAsync(bool revalidate, CancellationToken cancellation)
    {
        var owner = Session?.UserId ?? throw new ApiFailure(401, "请先登录。");
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(cancellation);
        deadline.CancelAfter(TimeSpan.FromSeconds(15));
        using var request = new HttpRequestMessage(HttpMethod.Get, "api/mobile/v1/snapshot?conditional=true");
        var revision = revalidate ? snapshotRevision : null;
        if (revision != null) request.Headers.IfNoneMatch.Add(revision);
        using var response = await SendMeasuredAsync(request, deadline.Token);
        if (response.StatusCode == HttpStatusCode.NotModified && revision != null)
            return null;
        if (!response.IsSuccessStatusCode) throw Failure((int)response.StatusCode);
        var snapshot = await DecodeAsync<Snapshot>(request, response, deadline.Token);
        if (!string.IsNullOrEmpty(snapshot.UserId) && snapshot.UserId != owner)
            throw new ApiFailure(401, "会话账号已变化，请重新登录。");
        snapshot.Validate(owner);
        UpdateAdminCapability(snapshot.IsAdmin);
        snapshotRevision = response.Headers.ETag;
        return snapshot;
    }

    internal void UpdateAdminCapability(bool? isAdmin)
    {
        // A successful authenticated read carries current privileges without a separate session request.
        if (Session is { } session && isAdmin.HasValue && session.IsAdmin != isAdmin.Value)
            Session = session with { IsAdmin = isAdmin.Value };
    }

    public async Task<T> GetAsync<T>(string path, CancellationToken cancellation = default)
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, path);
        return await SendAsync<T>(request, cancellation);
    }
    public async Task<T> WriteAsync<T>(HttpMethod method, string path, object payload, CancellationToken cancellation = default)
    {
        using var request = new HttpRequestMessage(method, path) { Content = new StringContent(JsonSerializer.Serialize(payload, Wire.Json), Encoding.UTF8, "application/json") };
        request.Headers.Add("X-CSRF-Token", Session?.CsrfToken ?? throw new ApiFailure(401, "请先登录。"));
        return await SendAsync<T>(request, cancellation);
    }
    async Task<T> SendAsync<T>(HttpRequestMessage request, CancellationToken cancellation, int timeoutSeconds = 15)
    {
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellation);timeout.CancelAfter(TimeSpan.FromSeconds(timeoutSeconds));cancellation=timeout.Token;
        using var response = await SendMeasuredAsync(request, cancellation);
        if (!response.IsSuccessStatusCode)
        {
            if (response.StatusCode==HttpStatusCode.Conflict && response.Content.Headers.ContentType?.MediaType=="application/json")
            {
                try {
                    using var data=JsonDocument.Parse(await response.Content.ReadAsStringAsync(cancellation));
                    var root=data.RootElement;
                    if(root.ValueKind==JsonValueKind.Object &&
                       (root.TryGetProperty("conflicts",out var list) ||
                        (root.TryGetProperty("detail",out var detail) && detail.ValueKind==JsonValueKind.Object &&
                         detail.TryGetProperty("conflicts",out list))) && list.ValueKind==JsonValueKind.Array) {
                        var names=new List<string>();foreach(var item in list.EnumerateArray())if(item.ValueKind==JsonValueKind.String && names.Count<20)names.Add((item.GetString()??"")[..Math.Min(200,item.GetString()!.Length)]);
                        throw new ApiFailure(409,"与已有日程重叠，请确认后保存。") { ConflictTitles=names };
                    }
                } catch(JsonException) { }
            }
            if (response.Content.Headers.ContentType?.MediaType == "application/json" &&
                response.StatusCode is HttpStatusCode.UnprocessableEntity or HttpStatusCode.Conflict or HttpStatusCode.PreconditionFailed)
            {
                var status = (int)response.StatusCode;
                var suggestion = SyncFeedback.Describe(status, await response.Content.ReadAsStringAsync(cancellation));
                if (suggestion != null) throw new ApiFailure(status, suggestion);
            }
            throw Failure((int)response.StatusCode);
        }
        if (request.Method != HttpMethod.Get && request.Method != HttpMethod.Head)
            InvalidateSnapshotRevision();
        return await DecodeAsync<T>(request, response, cancellation);
    }

    async Task<T> DecodeAsync<T>(HttpRequestMessage request, HttpResponseMessage response, CancellationToken cancellation)
    {
        var node = Node(request.RequestUri?.ToString() ?? "", request.Method.Method);
        var decode = node == null ? null : WindowsDiagnostics.Measure(node, "response_decode", this, TraceId(request));
        try
        {
            if (response.Content.Headers.ContentType?.MediaType != "application/json")
                throw new ApiFailure(401, "会话失效或服务未返回 JSON，请重新登录。");
            var text = await response.Content.ReadAsStringAsync(cancellation);
            var result = await Task.Run(() => Wire.Read<T>(text), cancellation);
            decode?.Complete();
            return result;
        }
        catch (Exception error) { decode?.Fail(error); throw; }
    }

    public async Task LogoutAsync()
    {
        if (Session != null && !OfflineNetwork.IsOffline)
        {
            using var request = new HttpRequestMessage(HttpMethod.Post, "auth/logout")
            {
                Content = new FormUrlEncodedContent(new Dictionary<string,string> { ["csrf_token"] = Session.CsrfToken })
            };
            using var response = await SendMeasuredAsync(request);
        }
        Session = null;
        snapshotRevision = null;
        ClearTelemetry();
        ClearNoteImages();
    }

    public async Task<byte[]> DownloadAsync(string path, string expectedType)
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, path);
        using var response = await SendMeasuredAsync(request);
        if (!response.IsSuccessStatusCode) throw Failure((int)response.StatusCode);
        if (response.Content.Headers.ContentType?.MediaType != expectedType)
        {
            WindowsDiagnostics.Record(Node(path) ?? "mobile", "response_decode", 0, 401, this, traceId: TraceId(request));
            throw new ApiFailure(401, "下载内容无效或登录已过期。");
        }
        return await response.Content.ReadAsByteArrayAsync();
    }
    public async Task DeleteEventAsync(string id) => await DeleteAsync("api/mobile/v1/events/"+Uri.EscapeDataString(id));
    public async Task DeleteAsync(string path)
    {
        using var request=new HttpRequestMessage(HttpMethod.Delete,path);
        request.Headers.Add("X-CSRF-Token",Session?.CsrfToken??throw new ApiFailure(401,"请先登录。"));
        using var response=await SendMeasuredAsync(request);
        if(response.StatusCode!=HttpStatusCode.NoContent)throw Failure((int)response.StatusCode);
        InvalidateSnapshotRevision();
    }
    static ApiFailure Failure(int status) => new(status, status switch {
        301 or 302 or 303 or 307 or 401 => "登录已过期，请重新登录。", 403 => "会话校验失败，请重新登录。",
        404 => "内容已删除或服务器尚未支持此接口。", 409 => "数据冲突，请重新核对。",
        412 => "其他设备已修改相同字段，本机草稿已保留。请核对最新日程后重新编辑。",
        422 => "提交的数据不符合要求，请检查时间和内容。", 429 => "请求过于频繁，请稍后再试。",
        503 => "数据库暂时不可用，已保留本机缓存。", _ => $"服务请求失败（{status}），请稍后重试。" });
    public void Dispose()
    {
        disposed = true;
        ClearNoteImages();
        ClearTelemetry();
        flushTimer.Dispose();
        http.Dispose();
    }
}
