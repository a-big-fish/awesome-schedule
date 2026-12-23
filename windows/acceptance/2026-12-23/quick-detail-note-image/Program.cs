using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;

// Synthetic acceptance for the quick-detail note image. It drives the real
// SchedulePages.AddNoteContent method with a real WPF window that is already loaded
// (the docked quick-detail panel reuses the main window) and with a window that is
// shown afterwards (the full note window). All data, the account and the image are
// synthetic; the mock transport never contacts a real server.
static class Program
{
    const BindingFlags All = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
    static readonly Assembly Demo = typeof(MainWindow).Assembly;

    [STAThread]
    static int Main(string[] args)
    {
        var output = Path.GetFullPath(args.Length > 0 ? args[0] : "acceptance-output");
        Directory.CreateDirectory(output);
        var dispatcher = Dispatcher.CurrentDispatcher;
        SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext(dispatcher));
        var task = Run(output);
        var frame = new DispatcherFrame();
        task.ContinueWith(_ => dispatcher.BeginInvoke(new Action(() => frame.Continue = false)), TaskScheduler.Default);
        Dispatcher.PushFrame(frame);
        try
        {
            task.GetAwaiter().GetResult();
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error);
            return 1;
        }
    }

    static async Task Run(string output)
    {
        var cacheDirectory = Directory.CreateTempSubdirectory("quick-detail-note-image-");
        try
        {
            var png = SyntheticPng();
            var path = "/my-schedule/note-images/" + Convert.ToHexStringLower(SHA256.HashData(png)) + ".png";
            var note = "合成备注：图片前文字\n![备注图片](" + path + ")\n图片后文字";
            var secondPath = "/my-schedule/note-images/" +
                Convert.ToHexStringLower(SHA256.HashData(png.Concat(new byte[] { 1 }).ToArray())) + ".png";
            var secondNote = "合成备注：完整备注\n![备注图片](" + secondPath + ")\n图片后文字";
            var imageGate = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            int imageRequests = 0;
            var snapshot = "{\"schema_version\":1,\"user_id\":\"fixture\",\"server_time\":\"" +
                DateTimeOffset.UtcNow.ToString("O", CultureInfo.InvariantCulture) +
                "\",\"events\":[],\"experiences\":[],\"todos\":[]}";
            var transport = new Routing(async request =>
            {
                var requestPath = request.RequestUri!.AbsolutePath;
                if (requestPath.EndsWith("/session", StringComparison.Ordinal))
                    return Json("{\"user_id\":\"fixture\",\"csrf_token\":\"csrf\"}");
                if (requestPath.EndsWith("/snapshot", StringComparison.Ordinal))
                    return Json(snapshot);
                if (requestPath == path || requestPath == secondPath)
                {
                    Interlocked.Increment(ref imageRequests);
                    await imageGate.Task;
                    return new HttpResponseMessage(HttpStatusCode.OK)
                    {
                        Content = new ByteArrayContent(png)
                        {
                            Headers = { ContentType = new MediaTypeHeaderValue("image/png") }
                        }
                    };
                }
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            });
            var cache = new AccountCache(cacheDirectory.FullName);
            await cache.SaveConnectionAsync(new SavedConnection("https://fixture.test/", "fixture", "fixture-session"));
            await cache.SaveSnapshotAsync("https://fixture.test/", Wire.Read<Snapshot>(snapshot));
            using var repository = new WorkspaceRepository(cache, address => new NativeApi(address, transport));
            await repository.RestoreAsync();
            if (repository.Api == null || repository.Current?.UserId != "fixture")
                throw new InvalidOperationException("synthetic repository did not connect");
            typeof(NativeApi).GetProperty("CacheNoteImages", All)!.SetValue(repository.Api, false);

            var schedule = BuildSchedule(repository);
            var addNote = Demo.GetType("AwesomeInterview.NativeDemo.SchedulePages")!
                .GetMethod("AddNoteContent", All)!;
            var partsMethod = Demo.GetType("AwesomeInterview.NativeDemo.Data.ScheduleNoteImages")!
                .GetMethod("Parts", All)!;

            // Quick detail: the host window is already loaded, so no Loaded event will arrive.
            var host = new Window
            {
                ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = 1, Height = 1,
                Left = -10000, Top = -10000, ShowActivated = false
            };
            host.Show();
            if (!host.IsLoaded) throw new InvalidOperationException("quick-detail host is not loaded");
            var quickBody = new StackPanel();
            addNote.Invoke(schedule, new object[] { quickBody, partsMethod.Invoke(null, new object[] { note })!, host, 156.0 });
            var quickSlot = Slot(quickBody);
            Check(StatusText(quickSlot) == "正在加载图片…", "quick detail starts on the loading placeholder");
            Pump(() => Volatile.Read(ref imageRequests) == 1, TimeSpan.FromSeconds(5),
                "quick detail did not start the image request on the already loaded window");
            Check(StatusText(quickSlot) == "正在加载图片…", "quick detail shows the loading placeholder while the request is pending");
            SaveVisual(quickBody, Path.Combine(output, "quick-detail-loading.png"), 360);
            imageGate.SetResult();
            Pump(() => ImageOf(quickSlot) != null, TimeSpan.FromSeconds(5),
                "quick detail never replaced the placeholder with the image");
            var quickImage = ImageOf(quickSlot)!;
            Check(quickImage.Source is BitmapSource { PixelWidth: 320, PixelHeight: 180 },
                "quick detail renders the decoded note image");
            SaveVisual(quickBody, Path.Combine(output, "quick-detail-loaded.png"), 360);
            host.Close();

            // Full note: the window is built first and shown afterwards, so it must wait for Loaded.
            var full = new Window
            {
                ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = 392, Height = 420,
                Left = -10000, Top = -10000, ShowActivated = false
            };
            var fullBody = new StackPanel();
            addNote.Invoke(schedule, new object[] { fullBody, partsMethod.Invoke(null, new object[] { secondNote })!, full, 360.0 });
            var fullSlot = Slot(fullBody);
            Check(StatusText(fullSlot) == "正在加载图片…", "full note starts on the loading placeholder");
            Check(Volatile.Read(ref imageRequests) == 1, "full note waits for its window to load before requesting the image");
            full.Content = new Border { Background = Brushes.White, Padding = new Thickness(16), Child = fullBody };
            full.Show();
            Pump(() => ImageOf(fullSlot) != null && Volatile.Read(ref imageRequests) == 2, TimeSpan.FromSeconds(5),
                "full note never replaced the placeholder with the image");
            var fullImage = ImageOf(fullSlot)!;
            Check(fullImage.Source is BitmapSource { PixelWidth: 320, PixelHeight: 180 },
                "full note renders the decoded note image");
            SaveVisual((FrameworkElement)full.Content, Path.Combine(output, "full-note-loaded.png"), 360);
            full.Close();

            Console.WriteLine("PASS quick detail loads a note image on an already loaded window");
            Console.WriteLine("PASS full note still loads a note image after its window is shown");
            Console.WriteLine("Synthetic acceptance passed; screenshots written to " + output);
        }
        finally
        {
            foreach (var file in cacheDirectory.GetFiles()) file.Delete();
            cacheDirectory.Delete();
        }
    }

    static object BuildSchedule(WorkspaceRepository repository)
    {
        var main = (MainWindow)RuntimeHelpers.GetUninitializedObject(typeof(MainWindow));
        var repositoryField = typeof(MainWindow).GetFields(All)
            .Single(field => field.FieldType == typeof(WorkspaceRepository));
        repositoryField.SetValue(main, repository);
        var scheduleType = Demo.GetType("AwesomeInterview.NativeDemo.SchedulePages")!;
        var schedule = RuntimeHelpers.GetUninitializedObject(scheduleType);
        foreach (var type in new[] { scheduleType, Demo.GetType("AwesomeInterview.NativeDemo.WorkspacePage")! })
            foreach (var field in type.GetFields(All).Where(field => field.FieldType == typeof(MainWindow)))
                field.SetValue(schedule, main);
        return schedule;
    }

    static Border Slot(StackPanel body)
    {
        var slots = body.Children.OfType<Border>().ToArray();
        if (slots.Length != 1)
            throw new InvalidOperationException("note body did not contain the image slot");
        return slots[0];
    }

    static string? StatusText(Border slot) => (slot.Child as TextBlock)?.Text;

    static Image? ImageOf(Border slot) => (slot.Child as Button)?.Content as Image;

    static void Check(bool condition, string name)
    {
        if (!condition) throw new InvalidOperationException(name);
        Console.WriteLine("PASS " + name);
    }

    static void Pump(Func<bool> until, TimeSpan timeout, string failure)
    {
        var deadline = DateTime.UtcNow + timeout;
        while (!until())
        {
            if (DateTime.UtcNow > deadline) throw new TimeoutException(failure);
            var frame = new DispatcherFrame();
            var timer = new DispatcherTimer(DispatcherPriority.Background) { Interval = TimeSpan.FromMilliseconds(15) };
            timer.Tick += (_, _) => { timer.Stop(); frame.Continue = false; };
            timer.Start();
            Dispatcher.PushFrame(frame);
        }
    }

    static void SaveVisual(FrameworkElement element, string path, double width)
    {
        if (element.Parent == null)
        {
            element.Measure(new Size(width, double.PositiveInfinity));
            element.Arrange(new Rect(0, 0, width, element.DesiredSize.Height));
            element.UpdateLayout();
        }
        var actualWidth = element.ActualWidth > 0 ? element.ActualWidth : width;
        var actualHeight = element.ActualHeight > 0 ? element.ActualHeight : element.DesiredSize.Height;
        var bitmap = new RenderTargetBitmap((int)Math.Ceiling(actualWidth),
            (int)Math.Ceiling(Math.Max(1, actualHeight)), 96, 96, PixelFormats.Pbgra32);
        bitmap.Render(element);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(bitmap));
        using var file = File.Create(path);
        encoder.Save(file);
    }

    static byte[] SyntheticPng()
    {
        const int width = 320, height = 180;
        var visual = new DrawingVisual();
        using (var dc = visual.RenderOpen())
        {
            dc.DrawRectangle(new LinearGradientBrush(Color.FromRgb(40, 93, 221), Color.FromRgb(19, 116, 92), 0),
                null, new Rect(0, 0, width, height));
            dc.DrawRectangle(Brushes.White, null, new Rect(24, 24, 120, 60));
            dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(245, 166, 35)), null, new Rect(170, 90, 120, 60));
            var text = new FormattedText("合成备注图片", CultureInfo.InvariantCulture, FlowDirection.LeftToRight,
                new Typeface("Microsoft YaHei UI"), 28, Brushes.White, 1.0);
            dc.DrawText(text, new Point(24, 120));
        }
        var bitmap = new RenderTargetBitmap(width, height, 96, 96, PixelFormats.Pbgra32);
        bitmap.Render(visual);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(bitmap));
        using var stream = new MemoryStream();
        encoder.Save(stream);
        return stream.ToArray();
    }

    static HttpResponseMessage Json(string body) => new(HttpStatusCode.OK)
    {
        Content = new StringContent(body, Encoding.UTF8, "application/json")
    };
}

sealed class Routing(Func<HttpRequestMessage, Task<HttpResponseMessage>> callback) : HttpMessageHandler
{
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken) =>
        callback(request);
}
