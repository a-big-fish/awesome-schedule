using System;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using SkiaSharp;

namespace AwesomeInterview.NativeDemo.Data;

internal static class ScheduleNoteImages
{
    // Keep this marker in sync with app/static/js/personal_note_images.js.
    const string ImagePath = @"/my-schedule/note-images/[0-9a-f]{64}\.(?:png|jpeg|gif|webp)";
    static readonly Regex Marker = new(@"!\[备注图片\]\((" + ImagePath + @")\)", RegexOptions.CultureInvariant);
    static readonly Regex Path = new(@"\A" + ImagePath + @"\z", RegexOptions.CultureInvariant);

    internal readonly record struct Part(string Value, bool IsImage);

    internal static IEnumerable<Part> Parts(string note)
    {
        int start = 0;
        foreach (Match match in Marker.Matches(note))
        {
            if (match.Index > start)
                yield return new Part(note[start..match.Index], false);
            yield return new Part(match.Groups[1].Value, true);
            start = match.Index + match.Length;
        }
        if (start < note.Length)
            yield return new Part(note[start..], false);
    }

    internal static string TextPreview(string note) => Marker.Replace(note, "［图片］");

    internal static string Format(string path)
    {
        if (!Path.IsMatch(path))
            throw new ArgumentException("备注图片地址无效。", nameof(path));
        return path[(path.LastIndexOf('.') + 1)..];
    }

    internal static BitmapSource Decode(byte[] bytes, string format)
    {
        using var data = SKData.CreateCopy(bytes);
        using var codec = SKCodec.Create(data);
        var expectedFormat = format switch
        {
            "png" => SKEncodedImageFormat.Png,
            "jpeg" => SKEncodedImageFormat.Jpeg,
            "gif" => SKEncodedImageFormat.Gif,
            "webp" => SKEncodedImageFormat.Webp,
            _ => throw new InvalidDataException("备注图片格式无效。")
        };
        if (codec == null || codec.EncodedFormat != expectedFormat ||
            (long)codec.Info.Width * codec.Info.Height is <= 0 or > 24_000_000)
            throw new InvalidDataException("备注图片格式或尺寸无效。");

        const int maxSide = 1440;
        var original = codec.Info;
        var scale = Math.Min(1f, (float)maxSide / Math.Max(original.Width, original.Height));
        var size = scale == 1 ? new SKSizeI(original.Width, original.Height) : codec.GetScaledDimensions(scale);
        using var colorSpace = SKColorSpace.CreateSrgb();
        var info = new SKImageInfo(size.Width, size.Height, SKColorType.Bgra8888, SKAlphaType.Premul, colorSpace);
        using var bitmap = new SKBitmap(info);
        if (codec.GetPixels(info, bitmap.GetPixels()) != SKCodecResult.Success)
            throw new InvalidDataException("备注图片无法解码。");

        var thumbnailInfo = new SKImageInfo(Math.Max(1, (int)Math.Round(original.Width * scale)),
            Math.Max(1, (int)Math.Round(original.Height * scale)), info.ColorType, info.AlphaType, colorSpace);
        using var thumbnail = size.Width > maxSide || size.Height > maxSide ? new SKBitmap(thumbnailInfo) : null;
        if (thumbnail != null && !bitmap.ScalePixels(thumbnail, new SKSamplingOptions(SKFilterMode.Linear)))
            throw new InvalidDataException("备注图片无法缩放。");

        var pixels = thumbnail ?? bitmap;
        BitmapSource image = BitmapSource.Create(pixels.Width, pixels.Height, 96, 96, PixelFormats.Pbgra32,
            null, pixels.GetPixels(), pixels.ByteCount, pixels.RowBytes);
        image.Freeze();
        return image;
    }
}

internal sealed class ScheduleNoteImageCache
{
    const int MaxBytes = 32 * 1024 * 1024;
    const int MaxEntries = 12;
    readonly object gate = new();
    readonly Dictionary<string, BitmapSource> images = new(StringComparer.Ordinal);
    readonly Dictionary<string, Task<BitmapSource>> pending = new(StringComparer.Ordinal);
    readonly Queue<string> loaded = new();
    readonly SemaphoreSlim slots = new(2);
    int cachedBytes;

    internal Task<BitmapSource> GetAsync(string path, Func<Task<BitmapSource>> load)
    {
        TaskCompletionSource<BitmapSource> completion;
        lock (gate)
        {
            if (images.TryGetValue(path, out var image))
                return Task.FromResult(image);
            if (pending.TryGetValue(path, out var task))
                return task;
            completion = new(TaskCreationOptions.RunContinuationsAsynchronously);
            pending.Add(path, completion.Task);
        }
        _ = LoadAsync(path, load, completion);
        return completion.Task;
    }

    async Task LoadAsync(string path, Func<Task<BitmapSource>> load, TaskCompletionSource<BitmapSource> completion)
    {
        await slots.WaitAsync().ConfigureAwait(false);
        try
        {
            var image = await load().ConfigureAwait(false);
            lock (gate)
            {
                var bytes = Bytes(image);
                while (images.Count >= MaxEntries || cachedBytes + bytes > MaxBytes)
                {
                    var expired = loaded.Dequeue();
                    cachedBytes -= Bytes(images[expired]);
                    images.Remove(expired);
                }
                loaded.Enqueue(path);
                images.Add(path, image);
                cachedBytes += bytes;
                pending.Remove(path);
                completion.SetResult(image);
            }
        }
        catch (Exception error)
        {
            lock (gate)
            {
                pending.Remove(path);
                completion.SetException(error);
            }
        }
        finally { slots.Release(); }
    }

    static int Bytes(BitmapSource image) => image.PixelWidth * image.PixelHeight * 4;
}
