using System;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using Velopack;
using Velopack.Logging;
using Velopack.Sources;
using AwesomeInterview.NativeDemo.Data;

namespace AwesomeInterview.NativeDemo;

internal sealed class SignedWindowsUpdateSource : IUpdateSource
{
    internal const string PackageId = "AwesomeInterviewWindows";
    const string Feed = "releases.win.json";
    static readonly Regex PackageName = new(@"^AwesomeInterviewWindows-[0-9A-Za-z.-]+-(?:full|delta)\.nupkg\z");
    readonly HttpClient http;
    readonly Uri directory;
    readonly byte[] key;

    internal SignedWindowsUpdateSource(HttpClient http, Uri directory, byte[] key)
    {
        if (directory.Scheme != Uri.UriSchemeHttps || directory.UserInfo.Length != 0 ||
            directory.Query.Length != 0 || directory.Fragment.Length != 0 || !directory.AbsolutePath.EndsWith('/'))
            throw new ArgumentException("更新源必须是 HTTPS 目录。", nameof(directory));
        this.http = http;
        this.directory = directory;
        this.key = key;
    }

    public async Task<VelopackAssetFeed> GetReleaseFeed(IVelopackLogger logger, string? appId, string channel,
        Guid? stagingId = null, VelopackAsset? latestLocalRelease = null)
    {
        if (OfflineNetwork.IsOffline) throw new UpdatePreparationException("纯离线模式已开启，不会检查更新。");
        if (appId != PackageId || channel != "win")
            throw new InvalidDataException("更新源与当前安装渠道不匹配。");
        var manifestTask = ReadSmallFileAsync(Feed, 2 * 1024 * 1024);
        var signatureTask = ReadSmallFileAsync(Feed + ".sig", 1024);
        await Task.WhenAll(manifestTask, signatureTask);
        byte[] manifest = await manifestTask;
        using var signer = RSA.Create();
        signer.ImportSubjectPublicKeyInfo(key, out int consumed);
        if (consumed != key.Length ||
            !signer.VerifyData(manifest, await signatureTask, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1))
            throw new CryptographicException("更新清单签名校验失败。");

        var feed = VelopackAssetFeed.FromJson(Encoding.UTF8.GetString(manifest));
        foreach (var asset in feed.Assets) ValidateAsset(asset);
        return feed;
    }

    async Task<byte[]> ReadSmallFileAsync(string filename, int limit)
    {
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(20));
        using var response = await http.GetAsync(new Uri(directory, filename), HttpCompletionOption.ResponseHeadersRead, timeout.Token);
        response.EnsureSuccessStatusCode();
        using var stream = await response.Content.ReadAsStreamAsync(timeout.Token);
        using var result = new MemoryStream();
        var buffer = new byte[8192];
        for (int count; (count = await stream.ReadAsync(buffer, timeout.Token)) > 0;)
        {
            if (result.Length + count > limit) throw new InvalidDataException("更新清单超过大小限制。");
            result.Write(buffer, 0, count);
        }
        return result.ToArray();
    }

    static void ValidateAsset(VelopackAsset entry)
    {
        if (entry.PackageId != PackageId || entry.FileName is null || !PackageName.IsMatch(entry.FileName) ||
            entry.SHA256 is not { Length: 64 } || !Regex.IsMatch(entry.SHA256, @"\A[0-9a-fA-F]{64}\z") ||
            entry.Size <= 0)
            throw new InvalidDataException("更新清单中的安装包信息无效。");
    }

    public async Task DownloadReleaseEntry(IVelopackLogger logger, VelopackAsset entry, string localFile,
        Action<int> progress, CancellationToken cancelToken = default)
    {
        if (OfflineNetwork.IsOffline) throw new UpdatePreparationException("纯离线模式已开启，不会下载更新。");
        ValidateAsset(entry);
        await using var output = File.Create(localFile);
        var buffer = new byte[128 * 1024];
        int previous = -1;
        for (int attempt = 0; ; attempt++)
        {
            cancelToken.ThrowIfCancellationRequested();
            // Only our production CDN has a trusted mirror. Both use the same signed feed.
            var root = attempt >= 2 && attempt % 2 == 0 && directory.AbsoluteUri == "https://cfr2.hunaochufang.xyz/win/"
                ? new Uri("https://schedule.hunaochufang.xyz/download/windows/updates/") : directory;
            try
            {
                using var request = new HttpRequestMessage(HttpMethod.Get, new Uri(root, entry.FileName));
                if (output.Position > 0) request.Headers.Range = new RangeHeaderValue(output.Position, null);
                using var response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancelToken);
                response.EnsureSuccessStatusCode();
                if (response.StatusCode == HttpStatusCode.PartialContent)
                {
                    var range = response.Content.Headers.ContentRange;
                    if (range?.Unit != "bytes" || range.From != output.Position ||
                        range.Length != entry.Size || range.To != entry.Size - 1)
                        throw new InvalidDataException("更新包续传范围不匹配。");
                }
                else if (response.StatusCode == HttpStatusCode.OK)
                {
                    // A proxy may ignore Range and return the full file.
                    output.SetLength(0);
                    output.Position = 0;
                }
                else throw new InvalidDataException("更新包响应无效。");

                if (response.Content.Headers.ContentLength is long length && length > entry.Size - output.Position)
                    throw new InvalidDataException("更新包超过清单标注大小。");
                await using var input = await response.Content.ReadAsStreamAsync(cancelToken);
                using var idle = CancellationTokenSource.CreateLinkedTokenSource(cancelToken);
                while (output.Position < entry.Size)
                {
                    idle.CancelAfter(TimeSpan.FromSeconds(45));
                    int count = await input.ReadAsync(buffer, idle.Token);
                    idle.CancelAfter(Timeout.InfiniteTimeSpan);
                    if (count == 0) throw new EndOfStreamException("更新包下载中断。");
                    if (output.Position + count > entry.Size)
                        throw new InvalidDataException("更新包超过清单标注大小。");
                    await output.WriteAsync(buffer.AsMemory(0, count), cancelToken);
                    int percent = (int)(output.Position * 99.0 / entry.Size);
                    if (percent > previous) progress(previous = percent);
                }
                if (response.Content.Headers.ContentLength == null)
                {
                    idle.CancelAfter(TimeSpan.FromSeconds(45));
                    if (await input.ReadAsync(buffer, idle.Token) != 0)
                        throw new InvalidDataException("更新包超过清单标注大小。");
                }
                break;
            }
            catch (Exception error) when (attempt < 4 && !cancelToken.IsCancellationRequested &&
                output.Position < entry.Size && error is IOException or HttpRequestException or OperationCanceledException)
            {
                await Task.Delay(TimeSpan.FromMilliseconds(400 * (attempt + 1)), cancelToken);
            }
        }
        output.Position = 0;
        byte[] digest = await SHA256.HashDataAsync(output, cancelToken);
        if (!CryptographicOperations.FixedTimeEquals(digest, Convert.FromHexString(entry.SHA256)))
            throw new CryptographicException("更新包 SHA-256 校验失败。");
        progress(100);
    }
}
