using System.IO;
using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text.Json;
using AwesomeInterview.NativeDemo;
using Velopack;
using Velopack.Locators;

internal static class WindowsUpdateChecks
{
    internal static async Task RunAsync(Action<bool, string> check)
    {
        using var signer = RSA.Create(2048);
        var payload = "simulated full package"u8.ToArray();
        const string name = "AwesomeInterviewWindows-1.6.0-preview.32-full.nupkg";
        byte[] manifest = JsonSerializer.SerializeToUtf8Bytes(new
        {
            Assets = new[] { new
            {
                SignedWindowsUpdateSource.PackageId,
                Version = "1.6.0-preview.32",
                Type = "Full",
                FileName = name,
                SHA256 = Convert.ToHexString(SHA256.HashData(payload)),
                Size = payload.Length,
                NotesMarkdown = "修复日程同步"
            } }
        });
        byte[] signature = signer.SignData(manifest, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        byte[] responseManifest = manifest;
        byte[] responseBody = payload;
        using var client = new HttpClient(new Routing(request => Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
        {
            Content = new ByteArrayContent(request.RequestUri!.Segments[^1] switch
            {
                "releases.win.json" => responseManifest,
                "releases.win.json.sig" => signature,
                name => responseBody,
                _ => throw new InvalidOperationException("Unexpected update request")
            })
        })));
        var source = new SignedWindowsUpdateSource(client, new("https://updates.example.test/updates/"),
            signer.ExportSubjectPublicKeyInfo());

        var entry = (await source.GetReleaseFeed(null!, SignedWindowsUpdateSource.PackageId, "win")).Assets.Single();
        check(entry.FileName == name && entry.NotesMarkdown == "修复日程同步", "signed Windows feed preserves version and release notes");
        responseManifest = [..manifest, 0x20];
        check(await RejectsAsync(() => source.GetReleaseFeed(null!, SignedWindowsUpdateSource.PackageId, "win")),
            "tampered Windows feed is rejected before package download");

        var target = Path.GetTempFileName();
        try
        {
            int progress = 0;
            await source.DownloadReleaseEntry(null!, entry, target, value => progress = value);
            check(progress == 100 && File.ReadAllBytes(target).SequenceEqual(payload), "full Windows download verifies size and checksum");
            foreach (bool ignoresRange in new[] { false, true })
            {
                int calls = 0;
                using var interrupted = new HttpClient(new Routing(request =>
                {
                    calls++;
                    if (calls == 1) return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
                        { Content = new ByteArrayContent(payload[..7]) });
                    check(request.Headers.Range?.Ranges.Single().From == 7, "retry resumes from received bytes");
                    if (calls == 2) return Task.FromResult(new HttpResponseMessage(HttpStatusCode.ServiceUnavailable));
                    check(request.RequestUri!.Host == "schedule.hunaochufang.xyz", "retry switches to the site mirror");
                    if (ignoresRange) return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
                        { Content = new ByteArrayContent(payload) });
                    var content = new ByteArrayContent(payload[7..]);
                    content.Headers.ContentRange = new System.Net.Http.Headers.ContentRangeHeaderValue(7, payload.Length - 1, payload.Length);
                    return Task.FromResult(new HttpResponseMessage(HttpStatusCode.PartialContent) { Content = content });
                }));
                var retry = new SignedWindowsUpdateSource(interrupted, new("https://cfr2.hunaochufang.xyz/win/"),
                    signer.ExportSubjectPublicKeyInfo());
                await retry.DownloadReleaseEntry(null!, entry, target, value => progress = value);
                check(calls == 3 && progress == 100 && File.ReadAllBytes(target).SequenceEqual(payload),
                    "interrupted update verifies final bytes even when Range is ignored");
            }
            responseBody = (byte[])payload.Clone();
            responseBody[0] ^= 1;
            check(await RejectsAsync(() => source.DownloadReleaseEntry(null!, entry, target, _ => { })),
                "tampered Windows package with an unchanged size is rejected");
        }
        finally { File.Delete(target); }

        await CheckCoordinatorAsync(source, () => responseManifest = manifest, check);
    }

    static async Task CheckCoordinatorAsync(SignedWindowsUpdateSource source, Action restoreManifest, Action<bool, string> check)
    {
        var folder = Directory.CreateTempSubdirectory("awesome-update-check-");
        try
        {
            var clock = new UpdateClock();
            var locator = new TestVelopackLocator(SignedWindowsUpdateSource.PackageId, "1.6.0-preview.31", folder.FullName);
            var manager = new UpdateManager(source, new UpdateOptions { ExplicitChannel = "win" }, locator);
            using var coordinator = new UpdateCoordinator(action => action(), new WindowsUpdater(manager), clock);
            var finished = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            coordinator.Changed += () => { if (!coordinator.Checking) finished.TrySetResult(); };

            coordinator.Start();
            coordinator.Start();
            check(clock.Timer.Due == TimeSpan.Zero && clock.Timer.Changes == 1,
                "loading the main window schedules exactly one immediate update check");
            clock.Timer.Fire();
            await finished.Task.WaitAsync(TimeSpan.FromSeconds(8));
            check(!coordinator.UpdateAvailable && clock.Timer.Due == TimeSpan.FromMinutes(2),
                "a failed startup check schedules a retry and leaves the update dot hidden");

            restoreManifest();
            finished = new(TaskCreationOptions.RunContinuationsAsynchronously);
            clock.Timer.Fire();
            await finished.Task.WaitAsync(TimeSpan.FromSeconds(8));
            check(coordinator.UpdateAvailable && clock.Timer.Due == TimeSpan.FromMinutes(30),
                "the background retry publishes update availability and schedules regular checks");
        }
        finally { folder.Delete(recursive: true); }
    }

    sealed class UpdateClock : TimeProvider
    {
        internal CheckTimer Timer { get; private set; } = null!;
        public override ITimer CreateTimer(TimerCallback callback, object? state, TimeSpan dueTime, TimeSpan period) =>
            Timer = new(callback, state, dueTime);

        internal sealed class CheckTimer(TimerCallback callback, object? state, TimeSpan initialDelay) : ITimer
        {
            internal TimeSpan Due { get; private set; } = initialDelay;
            internal int Changes { get; private set; }
            internal void Fire() => callback(state);
            public bool Change(TimeSpan dueTime, TimeSpan period) { Due = dueTime; Changes++; return true; }
            public void Dispose() { }
            public ValueTask DisposeAsync() => ValueTask.CompletedTask;
        }
    }

    static async Task<bool> RejectsAsync(Func<Task> work)
    {
        try { await work(); }
        catch (CryptographicException) { return true; }
        return false;
    }
}
