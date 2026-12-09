using System.IO;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using AwesomeInterview.NativeDemo.Data;
using SkiaSharp;
using System.Windows.Media;
using System.Windows.Media.Imaging;

internal static class ScheduleNoteImageChecks
{
    internal static async Task RunAsync(Action<bool, string> check)
    {
        using var picture = new SKBitmap(5, 3);
        picture.Erase(SKColors.CornflowerBlue);
        using var png = picture.Encode(SKEncodedImageFormat.Png, 100);
        using var jpeg = picture.Encode(SKEncodedImageFormat.Jpeg, 90);
        using var webp = picture.Encode(SKEncodedImageFormat.Webp, 90);
        var gif = Convert.FromBase64String("R0lGODdhAQABAIEAAP8AAAAAAAAAAAAAACwAAAAAAQABAAAIBAABBAQAOw==");
        var fixtures = new Dictionary<string, byte[]>
        {
            ["png"] = png.ToArray(),
            ["jpeg"] = jpeg.ToArray(),
            ["gif"] = gif,
            ["webp"] = webp.ToArray(),
        };
        var paths = fixtures.ToDictionary(pair => pair.Key, pair =>
            "/my-schedule/note-images/" + Convert.ToHexStringLower(SHA256.HashData(pair.Value)) + "." + pair.Key);
        var discardedAlpha = BitmapSource.Create(2, 1, 96, 96, PixelFormats.Bgra32, null,
            new byte[] { 0, 0, 255, 0, 255, 0, 0, 0 }, 8);
        var restored = ScheduleNoteImages.Decode(ScheduleNoteImages.EncodeClipboard(discardedAlpha), "png").Preview;
        var colors = new byte[8];
        restored.CopyPixels(colors, 8, 0);
        check(colors[2] == 255 && colors[3] == 255 && colors[4] == 255 && colors[7] == 255,
            "clipboard PNG recovers varying RGB when all alpha bytes are zero");

        var partialAlpha = BitmapSource.Create(2, 1, 96, 96, PixelFormats.Bgra32, null,
            new byte[] { 0, 0, 255, 0, 255, 0, 0, 96 }, 8);
        ScheduleNoteImages.Decode(ScheduleNoteImages.EncodeClipboard(partialAlpha), "png").Preview.CopyPixels(colors, 8, 0);
        check(colors[3] == 0 && colors[7] == 96, "clipboard PNG preserves partial transparency");
        var webpPath = paths["webp"];
        var cacheDirectory = Directory.CreateTempSubdirectory("schedule-note-cache-");
        try
        {
            var cache = new NoteImageDiskCache(cacheDirectory.FullName);
            var bytes = fixtures["webp"];
            cache.Write("https://fixture.test/", "first", webpPath, bytes);
            check(cache.TryRead("https://fixture.test/", "first", webpPath, out var cached) &&
                cached.SequenceEqual(bytes), "note image disk cache is reusable by the original account");
            check(!cache.TryRead("https://fixture.test/", "second", webpPath, out _) &&
                !cache.TryRead("https://other.test/", "first", webpPath, out _),
                "note image disk cache is independent of other accounts and servers");
            check(!File.ReadAllBytes(cacheDirectory.GetFiles("*.bin").Single().FullName).SequenceEqual(bytes),
                "cached note images are encrypted at rest");
        }
        finally
        {
            foreach (var file in cacheDirectory.GetFiles()) file.Delete();
            cacheDirectory.Delete();
        }
        var marker = "![备注图片](" + webpPath + ")";
        var note = "图片前\n" + marker + "图片后";
        check(ScheduleNoteImages.Parts(note).SequenceEqual(new ScheduleNoteImages.Part[]
        {
            new("图片前\n", false), new(webpPath, true), new("图片后", false)
        }), "Web note image marker preserves surrounding text and order");
        check(ScheduleNoteImages.TextPreview(note) == "图片前\n［图片］图片后", "calendar hint hides the private image path");
        var external = "![备注图片](https://elsewhere.test" + webpPath + ")";
        check(ScheduleNoteImages.Parts(external).Single() == new ScheduleNoteImages.Part(external, false) &&
            ScheduleNoteImages.Parts(marker.Replace(".webp", ".svg")).All(part => !part.IsImage) &&
            ScheduleNoteImages.Parts(marker.Replace(".webp", ".webp?x=1")).All(part => !part.IsImage),
            "only the exact same-site raster note marker is recognized");

        var firstFetch = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        int requests = 0;
        string user = "first";
        using var api = new NativeApi("https://fixture.test/", new Routing(async request =>
        {
            var path = request.RequestUri!.AbsolutePath;
            if (path.EndsWith("/session", StringComparison.Ordinal))
                return new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new StringContent(System.Text.Json.JsonSerializer.Serialize(new SessionInfo(user, "csrf"), Wire.Json), System.Text.Encoding.UTF8, "application/json")
                };

            Interlocked.Increment(ref requests);
            await firstFetch.Task;
            var extension = path[(path.LastIndexOf('.') + 1)..];
            return user == "first"
                ? ImageResponse(fixtures[extension], extension)
                : new HttpResponseMessage(HttpStatusCode.NotFound);
        }));

        api.CacheNoteImages = false;
        await api.ConnectAsync();
        var first = api.LoadNoteImageAsync(webpPath);
        var second = api.LoadNoteImageAsync(webpPath);
        check(ReferenceEquals(first, second) && requests == 1, "concurrent views share a single image request");
        firstFetch.SetResult();
        var loaded = await first;
        var decoded = loaded.Preview;
        check(decoded.IsFrozen && decoded.PixelWidth == 5 && decoded.PixelHeight == 3 &&
            ReferenceEquals(loaded, await api.LoadNoteImageAsync(webpPath)) && requests == 1,
            "WebP renders without a system codec and its decoded image is reused");
        foreach (var extension in new[] { "png", "jpeg", "gif" })
        {
            var image = (await api.LoadNoteImageAsync(paths[extension])).Preview;
            var pixel = new byte[4];
            image.CopyPixels(new System.Windows.Int32Rect(0, 0, 1, 1), pixel, 4, 0);
            check(image.IsFrozen && image.PixelWidth == (extension == "gif" ? 1 : 5) && pixel[3] > 0,
                $"downloaded {extension} displays in a frozen WPF image");
        }

        using var large = new SKBitmap(2000, 1000);
        large.Erase(SKColors.DarkBlue);
        using var largePng = large.Encode(SKEncodedImageFormat.Png, 100);
        var largeNote = ScheduleNoteImages.Decode(largePng.ToArray(), "png");
        var original = await largeNote.LoadOriginalAsync(CancellationToken.None);
        check(largeNote.Preview.PixelWidth == 1440 && original.PixelWidth == 2000 &&
            original.PixelHeight == 1000 && original.IsFrozen,
            "opening a large note image restores the source resolution from the downloaded bytes");

        user = "second";
        await api.ConnectAsync();
        try
        {
            await api.LoadNoteImageAsync(webpPath);
            check(false, "changing accounts clears the decoded image cache");
        }
        catch (ApiFailure error)
        {
            check(error.Status == 404 && requests == 5, "changing accounts clears the decoded image cache");
        }

        foreach (var invalid in new[] { "html", "corrupt", "oversize" })
        {
            int attempts = 0;
            using var retryApi = new NativeApi("https://fixture.test/", new Routing(request =>
            {
                if (request.RequestUri!.AbsolutePath.EndsWith("/session", StringComparison.Ordinal))
                    return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
                    {
                        Content = new StringContent("{\"user_id\":\"fixture\",\"csrf_token\":\"csrf\"}",
                            System.Text.Encoding.UTF8, "application/json")
                    });
                if (++attempts != 1) return Task.FromResult(ImageResponse(fixtures["webp"], "webp"));
                return Task.FromResult(invalid switch
                {
                    "html" => new HttpResponseMessage(HttpStatusCode.OK)
                    {
                        Content = new StringContent("<html>login</html>", System.Text.Encoding.UTF8, "text/html")
                    },
                    "corrupt" => ImageResponse(new byte[] { 1, 2, 3 }, "webp"),
                    _ => ImageResponse(new byte[8 * 1024 * 1024 + 1], "webp")
                });
            }));
            retryApi.CacheNoteImages = false;
            await retryApi.ConnectAsync();
            try
            {
                await retryApi.LoadNoteImageAsync(webpPath);
                check(false, $"reject {invalid} image response");
            }
            catch (Exception error) when (error is InvalidDataException or HttpRequestException)
            {
                check((await retryApi.LoadNoteImageAsync(webpPath)).Preview.PixelWidth == 5 && attempts == 2,
                    $"reject {invalid} image response and retry when the note is reopened");
            }
        }
    }

    static HttpResponseMessage ImageResponse(byte[] bytes, string extension) => new(HttpStatusCode.OK)
    {
        Content = new ByteArrayContent(bytes) { Headers = { ContentType = new MediaTypeHeaderValue("image/" + extension) } }
    };
}
