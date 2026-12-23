using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;
using Path = System.IO.Path;

// Synthetic acceptance for the Windows time picker, schedule editor action placement,
// soft-deleted repeat history, the settings category layout and the slider thumb.
// Every account, event and image is synthetic; the mock transport never contacts a server.
static class Program
{
    const BindingFlags All = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
    static readonly Assembly Demo = typeof(MainWindow).Assembly;
    static readonly Type ScheduleType = Demo.GetType("AwesomeInterview.NativeDemo.SchedulePages")!;
    static readonly Type PickerType = Demo.GetType("AwesomeInterview.NativeDemo.ScheduleTimePicker")!;
    static readonly Type SettingsType = Demo.GetType("AwesomeInterview.NativeDemo.SettingsPage")!;
    static readonly Type DesktopType = Demo.GetType("AwesomeInterview.NativeDemo.DesktopIntegration")!;
    static readonly Type IdeaBubbleType = Demo.GetType("AwesomeInterview.NativeDemo.IdeaBubble")!;
    static readonly Type UpdateType = Demo.GetType("AwesomeInterview.NativeDemo.UpdateCoordinator")!;
    static readonly Type RouteType = Demo.GetType("AwesomeInterview.NativeDemo.PageRoute")!;
    static int passed;

    [STAThread]
    static int Main(string[] args)
    {
        var output = Path.GetFullPath(args.Length > 0 ? args[0] : "acceptance-output");
        Directory.CreateDirectory(output);
        // Load the real App.xaml resources so buttons, combo boxes and the new slider
        // template render exactly as they do in the app. A plain Application avoids the
        // real App.OnStartup opening a main window during the offscreen run.
        var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown, Resources = LoadAppResources() };
        var dispatcher = Dispatcher.CurrentDispatcher;
        SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext(dispatcher));
        var task = Run(output);
        var frame = new DispatcherFrame();
        task.ContinueWith(_ => dispatcher.BeginInvoke(new Action(() => frame.Continue = false)), TaskScheduler.Default);
        Dispatcher.PushFrame(frame);
        try
        {
            task.GetAwaiter().GetResult();
            Console.WriteLine($"Synthetic acceptance passed ({passed} checks); screenshots written to {output}");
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
        var cacheDirectory = Directory.CreateTempSubdirectory("win-picker-editor-");
        var preferencesPath = Path.Combine(cacheDirectory.FullName, "desktop-settings.json");
        try
        {
            var snapshot = BuildSnapshot();
            var transport = new Routing(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                if (path.EndsWith("/session", StringComparison.Ordinal))
                    return Json(new SessionInfo("fixture", "csrf"));
                if (path.EndsWith("/snapshot", StringComparison.Ordinal))
                    return Json(snapshot);
                if (path.EndsWith("/calendar", StringComparison.Ordinal))
                    return Json(new CalendarState(1, "fixture", DateTimeOffset.UtcNow, snapshot.Events, new(), new(), snapshot.Profile!));
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            });
            var cache = new AccountCache(cacheDirectory.FullName);
            await cache.SaveConnectionAsync(new SavedConnection("https://fixture.test/", "fixture", "fixture-session"));
            await cache.SaveSnapshotAsync("https://fixture.test/", snapshot);
            using var repository = new WorkspaceRepository(cache, address => new NativeApi(address, transport));
            await repository.RestoreAsync();
            if (repository.Current?.UserId != "fixture") throw new InvalidOperationException("synthetic repository did not connect");
            var profile = Activator.CreateInstance(
                Demo.GetType("AwesomeInterview.NativeDemo.WorkspaceProfile")!, All, null, new object[] { repository }, null)!;
            profile.GetType().GetMethod("UpdateFromRepository", All)!.Invoke(profile, null);
            var events = snapshot.Events;

            var host = new Window
            {
                ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = 1, Height = 1,
                Left = -10000, Top = -10000, ShowActivated = false,
                FontFamily = new FontFamily("Microsoft YaHei UI")
            };
            host.Show();

            Func<IReadOnlyList<EventData>> provider = () => events;
            var picker = Activator.CreateInstance(PickerType, All, null, new object[] { host, profile, provider }, null)!;

            // 1. Repeat task picker: time only, fixed series date, no calendar or date-only tab.
            var repeatView = CreateView(picker, "开始时间", new DateTime(2026, 12, 23, 9, 30, 0), false, "Asia/Shanghai", true, true, new DateTime(2026, 12, 23));
            ShowView(repeatView);
            Check(VisibilityOf(repeatView, "calendarCard") == Visibility.Collapsed, "repeat picker hides the calendar");
            Check(Field(repeatView, "dateOnlyTab") == null && Field(repeatView, "specifiedTab") == null,
                "repeat picker has no date-only/specified tabs");
            Check(((TextBlock)Field(repeatView, "repeatHint")!).Visibility == Visibility.Visible,
                "repeat picker explains the fixed series date");
            Check(((Button)Field(repeatView, "confirm")!).Content?.ToString() == "确认时间",
                "repeat picker confirms a time only");
            Check(((TextBlock)Field(repeatView, "availabilityText")!).Text == "与 1 项日程冲突",
                "preview counts only the active event as a conflict");
            Check(((TextBlock)Field(repeatView, "availabilitySummary")!).Text == "当天 3 项日程 · 工作时段空闲 6 小时 30 分钟",
                "preview hides the deleted series and summarizes the day");
            Check(((CheckBox)Field(repeatView, "conflictFilter")!).Content?.ToString() == "仅显示冲突日程（1）",
                "conflict filter shows the conflict count");
            SaveVisual((FrameworkElement)ViewWindow(repeatView).Content, Path.Combine(output, "repeat-time-picker.png"));
            Call(repeatView, "SetFilter", true);
            Flush();
            Check(((StackPanel)Field(repeatView, "eventList")!).Children.Count == 1,
                "conflict filter lists only the conflicting event");
            Call(repeatView, "SetFilter", false);
            Call(repeatView, "SetTime", 11, 0);
            Flush();
            Check(((TextBlock)Field(repeatView, "availabilityText")!).Text == "所选时段空闲",
                "preview reports a free selected time");
            SaveVisual((FrameworkElement)ViewWindow(repeatView).Content, Path.Combine(output, "repeat-time-picker-free.png"));
            var repeatChoice = (ScheduleTimeChoice?)Call(repeatView, "Confirm");
            Check(repeatChoice?.Value == new DateTime(2026, 12, 23, 11, 0, 0) && repeatChoice?.DateOnly == false,
                "repeat picker returns the fixed series date with the chosen time");
            ViewWindow(repeatView).Close();

            // 2. Non-repeat picker: date and time stay available.
            var dateTimeView = CreateView(picker, "开始时间", new DateTime(2026, 12, 23, 14, 15, 0), false, "Asia/Shanghai", true, false, null);
            ShowView(dateTimeView);
            Check(VisibilityOf(dateTimeView, "calendarCard") == Visibility.Visible, "non-repeat picker shows the calendar");
            Check(VisibilityOf(dateTimeView, "timeCard") == Visibility.Visible, "non-repeat picker shows the time inputs");
            Check(Field(dateTimeView, "dateOnlyTab") != null && Field(dateTimeView, "specifiedTab") != null,
                "non-repeat picker keeps both mode tabs");
            Check(((TextBlock)Field(dateTimeView, "availabilityText")!).Text == "与 1 项日程冲突",
                "date and time preview flags the meeting conflict");
            SaveVisual((FrameworkElement)ViewWindow(dateTimeView).Content, Path.Combine(output, "date-time-picker.png"));
            Call(dateTimeView, "SetFilter", true);
            Flush();
            Check(((StackPanel)Field(dateTimeView, "eventList")!).Children.Count == 1,
                "date and time filter lists only the conflicting event");
            Call(dateTimeView, "SetFilter", false);
            Call(dateTimeView, "SelectDate", new DateTime(2026, 12, 24));
            Flush();
            Check(((TextBlock)Field(dateTimeView, "availabilitySummary")!).Text == "当天 1 项日程 · 工作时段空闲 9 小时",
                "preview follows the selected date");
            SaveVisual((FrameworkElement)ViewWindow(dateTimeView).Content, Path.Combine(output, "date-time-picker-tomorrow.png"));
            Call(dateTimeView, "SetMode", false);
            Flush();
            var dateOnlyChoice = (ScheduleTimeChoice?)Call(dateTimeView, "Confirm");
            Check(dateOnlyChoice?.DateOnly == true && dateOnlyChoice?.Value == new DateTime(2026, 12, 24, 8, 0, 0),
                "date-only mode still returns the account workday default time");
            ViewWindow(dateTimeView).Close();

            // 3. Schedule editor: save/cancel at the bottom of the form, wide and narrow dialogs.
            var dialogShell = CreateShell(repository);
            var dialogSchedule = Activator.CreateInstance(ScheduleType, All, null, new object[] { dialogShell, profile, picker }, null)!;
            SetField(dialogSchedule, "selected", new DateTime(2026, 12, 23));
            foreach (var (width, name) in new[] { (1140d, "editor-wide.png"), (700d, "editor-narrow.png") })
            {
                var dialog = CreateEditorDialog(host, width);
                ScheduleType.GetMethod("ShowEditorForm", All)!.Invoke(dialogSchedule,
                    new object?[] { null, null, "personal", dialog, null, null, null });
                dialog.ShowActivated = false;
                dialog.Show();
                Flush();
                var content = (FrameworkElement)dialog.Content;
                SaveVisual(content, Path.Combine(output, name));
                var save = Descendants<Button>(content).First(button => button.Content?.ToString() == "保存日程");
                var cancel = Descendants<Button>(content).First(button => button.Content?.ToString() == "取消");
                double saveY = save.TranslatePoint(new Point(0, 0), content).Y;
                double cancelY = cancel.TranslatePoint(new Point(0, 0), content).Y;
                Check(saveY > content.ActualHeight * 0.5 && cancelY > content.ActualHeight * 0.5,
                    $"editor at {width:0}px keeps save and cancel at the bottom of the form");
                dialog.Close();
            }

            // 4. Full-screen editor page: actions scroll with the form instead of sitting in the page header.
            var pageShell = CreateShell(repository);
            var pageSchedule = Activator.CreateInstance(ScheduleType, All, null, new object[] { pageShell, profile, picker }, null)!;
            SetField(pageSchedule, "selected", new DateTime(2026, 12, 23));
            ScheduleType.GetMethod("ShowEditorForm", All)!.Invoke(pageSchedule,
                new object?[] { null, null, "personal", null, null, null, null });
            var pageViewport = (ScrollViewer)Property(pageShell, "Viewport")!;
            var pageHost = CreateHostWindow(1280, 550);
            pageHost.Content = pageViewport;
            pageHost.Show();
            Flush();
            SaveVisual(pageViewport, Path.Combine(output, "editor-page-top.png"));
            var pageSave = Descendants<Button>((DependencyObject)pageViewport.Content).First(button => button.Content?.ToString() == "保存日程");
            double topY = pageSave.TranslatePoint(new Point(0, 0), pageViewport).Y;
            var pageContent = (FrameworkElement)pageViewport.Content;
            double formY = pageSave.TranslatePoint(new Point(0, 0), pageContent).Y;
            Check(formY > pageContent.ActualHeight * 0.5 && topY > pageViewport.ActualHeight * 0.25,
                "full-screen editor keeps save at the bottom of the form instead of the page header");
            pageViewport.ScrollToEnd();
            Flush();
            SaveVisual(pageViewport, Path.Combine(output, "editor-page-bottom.png"));
            double bottomY = pageSave.TranslatePoint(new Point(0, 0), pageViewport).Y;
            Check(bottomY >= 0 && bottomY <= pageViewport.ActualHeight,
                "scrolling the full-screen editor reaches the bottom action bar");
            pageHost.Close();

            // 5. Deleted repeat series: completed occurrence stays in the today page history.
            var todayShell = CreateShell(repository);
            var todaySchedule = Activator.CreateInstance(ScheduleType, All, null, new object[] { todayShell, profile, picker }, null)!;
            SetField(todaySchedule, "selected", new DateTime(2026, 12, 23));
            ScheduleType.GetMethod("ShowTasks", All)!.Invoke(todaySchedule, new object[] { true });
            var todayViewport = (ScrollViewer)Property(todayShell, "Viewport")!;
            var todayHost = CreateHostWindow(1100, 900);
            todayHost.Content = todayViewport;
            todayHost.Show();
            Flush();
            var todayContent = (FrameworkElement)todayViewport.Content;
            var expander = Descendants<Expander>(todayContent)
                .First(e => e.Header?.ToString()?.StartsWith("今日已完成", StringComparison.Ordinal) == true);
            expander.IsExpanded = true;
            Flush();
            Check(Descendants<TextBlock>(expander).Count(t => t.Text == "合成每周复盘") == 1,
                "completed history keeps the deleted repeat occurrence");
            Check(Descendants<TextBlock>(expander).Any(t => t.Text.Contains("系列已删除", StringComparison.Ordinal)),
                "completed history marks the deleted series");
            Check(!Descendants<TextBlock>(todayContent).Where(t => !t.IsDescendantOf(expander))
                    .Any(t => t.Text == "合成每周复盘"),
                "the deleted series stays out of the active list");
            SaveVisual(todayContent, Path.Combine(output, "today-completed-history.png"));
            todayHost.Close();

            // 6. Settings: left category switches the right panel; slider thumb is circular.
            var settingsShell = CreateShell(repository);
            var desktop = Activator.CreateInstance(DesktopType, All, null,
                new object?[] { settingsShell, todaySchedule, null, preferencesPath }, null)!;
            var updates = RuntimeHelpers.GetUninitializedObject(UpdateType);
            var settings = Activator.CreateInstance(SettingsType, All, null,
                new object[] { settingsShell, profile, desktop, updates, (Action)(() => { }) }, null)!;
            SettingsType.GetMethod("ShowSettings", All, null, Type.EmptyTypes, null)!.Invoke(settings, null);
            var settingsViewport = (ScrollViewer)Property(settingsShell, "Viewport")!;
            var settingsHost = CreateHostWindow(1100, 900);
            settingsHost.Content = settingsViewport;
            settingsHost.Show();
            Flush();
            var settingsContent = (FrameworkElement)settingsViewport.Content;
            Check(Descendants<TextBlock>(settingsContent).Any(t => t.Text == "邮箱（不可修改）"),
                "settings opens on the account category");
            Check(!Descendants<TextBlock>(settingsContent).Any(t => t.Text == "随身日程外观"),
                "settings no longer stacks the desktop category on the account page");
            SaveVisual(settingsContent, Path.Combine(output, "settings-account.png"));
            var desktopNav = Descendants<Button>(settingsContent).First(button => button.Content is string label && label == "桌面行为");
            desktopNav.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
            Flush();
            settingsContent = (FrameworkElement)settingsViewport.Content;
            Check(Descendants<TextBlock>(settingsContent).Any(t => t.Text == "随身日程外观"),
                "clicking a category shows only that category");
            Check(!Descendants<TextBlock>(settingsContent).Any(t => t.Text == "邮箱（不可修改）"),
                "the account category is replaced by the clicked category");
            SaveVisual(settingsContent, Path.Combine(output, "settings-desktop.png"));
            var slider = Descendants<Slider>(settingsContent)
                .First(s => AutomationProperties.GetName(s) == "整体透明度");
            var track = (Track)slider.Template.FindName("PART_Track", slider);
            var thumb = track.Thumb;
            var circle = thumb.Template.FindName("ThumbCircle", thumb) as Ellipse;
            Check(circle != null && thumb.Width == 18 && thumb.Height == 18,
                "transparency slider thumb is circular");
            SaveVisual(slider, Path.Combine(output, "slider-thumb.png"), scale: 3);
            settingsHost.Close();

            host.Close();
        }
        finally
        {
            for (int attempt = 0; attempt < 5; attempt++)
            {
                try { Directory.Delete(cacheDirectory.FullName, true); break; }
                catch (IOException) { Thread.Sleep(100); }
            }
        }
    }

    static Snapshot BuildSnapshot()
    {
        EventData Event(string id, string title, string start, string end, List<int>? repeat = null,
            Dictionary<string, DateTimeOffset>? completions = null, DateTimeOffset? deletedAt = null) => new()
        {
            Id = id, OwnerId = "fixture", Type = "personal", Title = title,
            StartAt = DateTimeOffset.Parse(start, CultureInfo.InvariantCulture),
            EndAt = DateTimeOffset.Parse(end, CultureInfo.InvariantCulture),
            Timezone = "Asia/Shanghai", RepeatWeekdays = repeat ?? new(), RepeatCompletions = completions ?? new(),
            DeletedAt = deletedAt, ReminderOffsetsMinutes = new()
        };
        return new Snapshot
        {
            SchemaVersion = 1,
            UserId = "fixture",
            ServerTime = DateTimeOffset.UtcNow,
            Events = new()
            {
                Event("series", "合成每周复盘", "2026-12-23T09:00:00+08:00", "2026-12-23T10:00:00+08:00",
                    repeat: new() { 2 },
                    completions: new() { ["2026-12-23"] = DateTimeOffset.Parse("2026-12-23T10:00:00+08:00", CultureInfo.InvariantCulture) },
                    deletedAt: DateTimeOffset.Parse("2026-12-23T11:00:00+08:00", CultureInfo.InvariantCulture)),
                Event("standup", "合成晨会", "2026-12-23T09:00:00+08:00", "2026-12-23T10:00:00+08:00"),
                Event("meeting", "合成评审", "2026-12-23T14:00:00+08:00", "2026-12-23T15:30:00+08:00"),
                Event("review", "合成复盘", "2026-12-23T16:00:00+08:00", "2026-12-23T17:00:00+08:00"),
                Event("tomorrow", "合成明日面试", "2026-12-24T10:00:00+08:00", "2026-12-24T11:00:00+08:00")
            },
            Experiences = new(),
            Todos = new(),
            Profile = new ProfileData("fixture", "合成用户", "fixture@example.test", "08:00", "18:00")
        };
    }

    static MainWindow CreateShell(WorkspaceRepository repository)
    {
        var shell = (MainWindow)RuntimeHelpers.GetUninitializedObject(typeof(MainWindow));
        typeof(DispatcherObject).GetFields(All).FirstOrDefault(field => field.FieldType == typeof(Dispatcher))
            ?.SetValue(shell, Dispatcher.CurrentDispatcher);
        SetField(shell, "<Repository>k__BackingField", repository);
        SetField(shell, "<Viewport>k__BackingField", new ScrollViewer
        {
            VerticalScrollBarVisibility = ScrollBarVisibility.Hidden,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, CanContentScroll = false
        });
        SetField(shell, "<Status>k__BackingField", new TextBlock());
        SetField(shell, "<Route>k__BackingField", Enum.Parse(RouteType, "Today"));
        SetField(shell, "<FormDirty>k__BackingField", false);
        SetField(shell, "heading", new TextBlock());
        SetField(shell, "subtitle", new TextBlock());
        SetField(shell, "pageActions", new ContentControl());
        SetField(shell, "nav", new List<Button>());
        SetField(shell, "EventPanel", new Border());
        SetField(shell, "ideaBubble", Activator.CreateInstance(IdeaBubbleType, All, null,
            new object[] { (Action)(() => { }), (Action<IdeaData>)(_ => { }), (Action<IdeaData>)(_ => { }), (Action)(() => { }) }, null));
        SetField(shell, "<Updates>k__BackingField", RuntimeHelpers.GetUninitializedObject(UpdateType));
        return shell;
    }

    static Window CreateEditorDialog(Window owner, double width) => new()
    {
        Title = "编辑日程", Owner = owner, Width = width, Height = double.NaN, MinWidth = 640, MinHeight = 450,
        MaxHeight = SystemParameters.WorkArea.Height - 40, SizeToContent = SizeToContent.Height,
        FontFamily = new FontFamily("Microsoft YaHei UI"), Background = Brush("#F6F8FC"),
        WindowStartupLocation = WindowStartupLocation.CenterOwner, ShowInTaskbar = false, UseLayoutRounding = true
    };

    static Window CreateHostWindow(double width, double height) => new()
    {
        Width = width, Height = height, Left = -10000, Top = -10000, ShowInTaskbar = false,
        WindowStyle = WindowStyle.None, ShowActivated = false,
        FontFamily = new FontFamily("Microsoft YaHei UI"), FontSize = 14,
        Foreground = Brush("#192C46"), Background = Brush("#F6F8FC")
    };

    static object CreateView(object picker, string caption, DateTime initial, bool end, string timezone,
        bool precise, bool timeOnly, DateTime? fixedDate) =>
        PickerType.GetMethod("CreateView", All)!.Invoke(picker,
            new object?[] { caption, initial, end, timezone, precise, timeOnly, fixedDate })!;

    static Window ViewWindow(object view) => (Window)view.GetType().GetProperty("Window", All)!.GetValue(view)!;

    static void ShowView(object view)
    {
        var window = ViewWindow(view);
        window.ShowActivated = false;
        window.Show();
        Flush();
    }

    static Visibility VisibilityOf(object view, string field) => ((Border)Field(view, field)!).Visibility;

    static object? Field(object target, string name) => target.GetType().GetField(name, All)!.GetValue(target);

    static void SetField(object target, string name, object? value) =>
        target.GetType().GetField(name, All)!.SetValue(target, value);

    static object? Property(object target, string name) =>
        target.GetType().GetProperty(name, All)!.GetValue(target);

    static object? Call(object target, string name, params object?[] args) =>
        target.GetType().GetMethod(name, All)!.Invoke(target, args);

    static T[] Descendants<T>(DependencyObject root) where T : DependencyObject
    {
        var found = new List<T>();
        Walk(root, found);
        return found.ToArray();
    }

    static void Walk<T>(DependencyObject node, List<T> found) where T : DependencyObject
    {
        int count = VisualTreeHelper.GetChildrenCount(node);
        for (int index = 0; index < count; index++)
        {
            var child = VisualTreeHelper.GetChild(node, index);
            if (child is T match) found.Add(match);
            Walk(child, found);
        }
    }

    static void Check(bool condition, string name)
    {
        if (!condition) throw new InvalidOperationException(name);
        Console.WriteLine("PASS " + name);
        passed++;
    }

    static void Flush()
    {
        var frame = new DispatcherFrame();
        var timer = new DispatcherTimer(DispatcherPriority.ApplicationIdle) { Interval = TimeSpan.FromMilliseconds(40) };
        timer.Tick += (_, _) => { timer.Stop(); frame.Continue = false; };
        timer.Start();
        Dispatcher.PushFrame(frame);
    }

    static void SaveVisual(FrameworkElement element, string path, double scale = 1)
    {
        if (!element.IsLoaded)
        {
            element.Measure(new Size(1024, double.PositiveInfinity));
            element.Arrange(new Rect(0, 0, 1024, element.DesiredSize.Height));
            element.UpdateLayout();
        }
        double width = element.ActualWidth > 0 ? element.ActualWidth : element.DesiredSize.Width;
        double height = element.ActualHeight > 0 ? element.ActualHeight : element.DesiredSize.Height;
        var bitmap = new RenderTargetBitmap((int)Math.Ceiling(width * scale), (int)Math.Ceiling(Math.Max(1, height * scale)),
            96 * scale, 96 * scale, PixelFormats.Pbgra32);
        bitmap.Render(element);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(bitmap));
        using var file = File.Create(path);
        encoder.Save(file);
    }

    static SolidColorBrush Brush(string value) => (SolidColorBrush)new BrushConverter().ConvertFromString(value)!;

    static HttpResponseMessage Json<T>(T value) => new(HttpStatusCode.OK)
    {
        Content = new StringContent(System.Text.Json.JsonSerializer.Serialize(value, Wire.Json), Encoding.UTF8, "application/json")
    };

    static ResourceDictionary LoadAppResources()
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory != null && !File.Exists(Path.Combine(directory.FullName, "windows", "AwesomeInterview.NativeDemo", "App.xaml")))
            directory = directory.Parent;
        if (directory == null) throw new InvalidOperationException("could not locate windows/AwesomeInterview.NativeDemo/App.xaml");
        var xaml = File.ReadAllText(Path.Combine(directory.FullName, "windows", "AwesomeInterview.NativeDemo", "App.xaml"));
        const string open = "<Application.Resources>";
        const string close = "</Application.Resources>";
        int start = xaml.IndexOf(open, StringComparison.Ordinal);
        int end = xaml.IndexOf(close, StringComparison.Ordinal);
        if (start < 0 || end < start) throw new InvalidOperationException("App.xaml has no Application.Resources block");
        var inner = xaml[(start + open.Length)..end];
        var wrapped = "<ResourceDictionary xmlns=\"http://schemas.microsoft.com/winfx/2006/xaml/presentation\" " +
            "xmlns:x=\"http://schemas.microsoft.com/winfx/2006/xaml\">" + inner + "</ResourceDictionary>";
        return (ResourceDictionary)System.Windows.Markup.XamlReader.Parse(wrapped);
    }
}

sealed class Routing(Func<HttpRequestMessage, Task<HttpResponseMessage>> callback) : HttpMessageHandler
{
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken) =>
        callback(request);
}
