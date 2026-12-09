using System;
using System.IO;
using System.Net.Http;
using System.Threading;
using System.Threading.Tasks;

namespace AwesomeInterview.NativeDemo.Data;

public sealed partial class NativeApi
{
    static readonly NoteImageDiskCache diskNoteImages = new();
    ScheduleNoteImageCache noteImages = new();
    internal bool CacheNoteImages { get; set; } = true;
    volatile bool disposed;

    internal Task<ScheduleNoteImage> LoadNoteImageAsync(string path)
    {
        ObjectDisposedException.ThrowIf(disposed, this);
        var format = ScheduleNoteImages.Format(path);
        var owner = Session?.UserId ?? throw new ApiFailure(401, "请先登录后查看备注图片。");
        return noteImages.GetAsync(path, async () =>
        {
            if (disposed || Session?.UserId != owner)
                throw new ApiFailure(401, "请重新打开日程详情。");
            if (CacheNoteImages && diskNoteImages.TryRead(Server.AbsoluteUri, owner, path, out var cached))
                return await Task.Run(() => ScheduleNoteImages.Decode(cached, format)).ConfigureAwait(false);

            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(15));
            var cancellation = timeout.Token;
            using var request = new HttpRequestMessage(HttpMethod.Get, path);
            var traceId = BeginTrace(request);
            var download = WindowsDiagnostics.Measure("note_image", "request", this, traceId);
            byte[] bytes;
            try
            {
                using var response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellation)
                    .ConfigureAwait(false);
                if (!response.IsSuccessStatusCode)
                    throw Failure((int)response.StatusCode);
                if (response.Content.Headers.ContentType?.MediaType != "image/" + format)
                    throw new InvalidDataException("服务没有返回预期的备注图片。");

                // Include streaming the response, not just its headers, in request latency.
                await response.Content.LoadIntoBufferAsync(8 * 1024 * 1024, cancellation).ConfigureAwait(false);
                bytes = await response.Content.ReadAsByteArrayAsync(cancellation).ConfigureAwait(false);
                download.Complete((int)response.StatusCode);
            }
            catch (Exception error) { download.Fail(error); throw; }

            var decode = WindowsDiagnostics.Measure("note_image", "image_decode", this, traceId);
            try
            {
                var result = await Task.Run(() => ScheduleNoteImages.Decode(bytes, format), cancellation).ConfigureAwait(false);
                if (disposed || Session?.UserId != owner)
                    throw new ApiFailure(401, "请重新打开日程详情。");
                CacheNoteImage(owner, path, bytes);
                decode.Complete();
                return result;
            }
            catch (Exception error) { decode.Fail(error); throw; }
        });
    }

    void CacheNoteImage(string owner, string url, byte[] bytes)
    {
        if (CacheNoteImages && !disposed && Session?.UserId == owner)
            diskNoteImages.Write(Server.AbsoluteUri, owner, url, bytes);
    }

    void ClearNoteImages()
    {
        noteImages = new ScheduleNoteImageCache();
    }
}
