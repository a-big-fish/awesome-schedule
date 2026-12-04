using System;
using System.IO;
using System.Net.Http;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Media.Imaging;

namespace AwesomeInterview.NativeDemo.Data;

public sealed partial class NativeApi
{
    ScheduleNoteImageCache noteImages = new();
    volatile bool disposed;

    internal Task<BitmapSource> LoadNoteImageAsync(string path)
    {
        ObjectDisposedException.ThrowIf(disposed, this);
        var format = ScheduleNoteImages.Format(path);
        var owner = Session?.UserId ?? throw new ApiFailure(401, "请先登录后查看备注图片。");
        return noteImages.GetAsync(path, async () =>
        {
            if (disposed || Session?.UserId != owner)
                throw new ApiFailure(401, "请重新打开日程详情。");

            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(15));
            var cancellation = timeout.Token;
            using var response = await http.GetAsync(path, HttpCompletionOption.ResponseHeadersRead, cancellation)
                .ConfigureAwait(false);
            if (!response.IsSuccessStatusCode)
                throw Failure((int)response.StatusCode);
            if (response.Content.Headers.ContentType?.MediaType != "image/" + format)
                throw new InvalidDataException("服务没有返回预期的备注图片。");

            // The Web upload endpoint accepts at most 8 MiB, including responses with no Content-Length.
            await response.Content.LoadIntoBufferAsync(8 * 1024 * 1024, cancellation).ConfigureAwait(false);
            var bytes = await response.Content.ReadAsByteArrayAsync(cancellation).ConfigureAwait(false);
            return await Task.Run(() => ScheduleNoteImages.Decode(bytes, format), cancellation).ConfigureAwait(false);
        });
    }

    void ClearNoteImages() => noteImages = new ScheduleNoteImageCache();
}
