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

// Synthetic acceptance for the Windows time picker: right-hand timeline/list interaction,
// the resizable window and the repeat-task time-only mode. Every account, event and image
// is synthetic; the mock transport never contacts a server.
static class Program
{
    const BindingFlags All = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
    static readonly Assembly Demo = typeof(MainWindow).Assembly;
    static readonly Type PickerType = Demo.GetType("AwesomeInterview.NativeDemo.ScheduleTimePicker")!;
    static int passed;

    [STAThread]
    static int Main(string[] args)
    {
        var output = Path.GetFullPath(args.Length > 0 ? args[0] : "acceptance-output");
        Directory.CreateDirectory(output);
        // Load the real App.xaml resources so buttons, combo boxes and the picker's local
        // styles render exactly as they do in the app.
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
        var cacheDirectory = Directory.CreateTempSubdirectory("win-picker-interaction-");
        try
        {
            var snapshot = BuildSnapshot();
            var transport = new Routing(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                if (path.EndsWith("/session", StringComparison.Ordinal)) return Json(new SessionInfo("fixture", "csrf"));
                if (path.EndsWith("/snapshot", StringComparison.Ordinal)) return Json(snapshot);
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

            // 1. Window: resizable, larger default, sane minimum, maximize/restore.
            var view = CreateView(picker, "结束时间", new DateTime(2026, 12, 23, 14, 15, 0), true, "Asia/Shanghai", true, false, null);
            var window = ViewWindow(view);
            window.ShowActivated = false;
            window.Show();
            Flush();
            var workArea = SystemParameters.WorkArea;
            Console.WriteLine($"work area {workArea.Width:0}x{workArea.Height:0}; window {window.ActualWidth:0}x{window.ActualHeight:0}");
            Check(window.ResizeMode is ResizeMode.CanResize or ResizeMode.CanResizeWithGrip, "picker window can be resized");
            Check(window.SizeToContent == SizeToContent.Manual, "picker window uses an explicit size instead of SizeToContent");
            Check(window.MinWidth >= 860 && window.MinHeight >= 560, "picker window keeps a usable minimum size");
            Check(window.Width >= Math.Min(1200, workArea.Width - 80), "picker window opens wider than the old 786px dialog");
            Check(window.Height >= Math.Min(840, workArea.Height - 60), "picker window opens taller than the old 701px dialog");
            Check(window.Width > 786 || workArea.Width < 900, "default width leaves room for the right-hand preview");

            // 2. Default layout: the right preview gets real space and nothing overlaps.
            var content = (FrameworkElement)window.Content;
            var timelineBlocks = (Canvas)Field(view, "timelineBlocks")!;
            var timelineHost = (Border)Field(view, "timelineHost")!;
            var listScroll = (ScrollViewer)Field(view, "listScroll")!;
            var eventList = (StackPanel)Field(view, "eventList")!;
            var leftCard = (Border)Field(view, "calendarCard")!;
            double rightWidth = timelineBlocks.ActualWidth;
            Console.WriteLine($"default: timeline {timelineBlocks.ActualWidth:0}x{timelineBlocks.ActualHeight:0}, list {listScroll.ActualWidth:0}x{listScroll.ActualHeight:0}, left {leftCard.ActualWidth:0}");
            Check(rightWidth >= 420, "default timeline column is wide enough for event blocks");
            Check(timelineBlocks.ActualHeight >= 170, "default timeline is tall enough for the workday");
            Check(listScroll.ActualHeight >= 120, "default event list has room for several rows");
            var rows = eventList.Children.OfType<Button>().ToList();
            Check(rows.Count >= 6, "synthetic day lists every active event");
            Check(rows.All(row => row.ActualHeight >= 40), "event rows keep a readable height");
            Check(rows.All(row => row.ActualWidth >= 240), "event rows keep a readable width");
            double timelineBottom = timelineHost.TranslatePoint(new Point(0, timelineHost.ActualHeight), content).Y;
            double listTop = listScroll.TranslatePoint(new Point(0, 0), content).Y;
            Check(listTop >= timelineBottom - 1, "timeline and event list do not overlap");
            SaveVisual(content, Path.Combine(output, "01-picker-default.png"));

            // 3. Maximize and restore.
            window.WindowState = WindowState.Maximized;
            Flush();
            Check(window.WindowState == WindowState.Maximized, "picker window can be maximized");
            double maximizedWidth = window.ActualWidth;
            SaveVisual((FrameworkElement)window.Content, Path.Combine(output, "02-picker-maximized.png"));
            window.WindowState = WindowState.Normal;
            Flush();
            Check(window.WindowState == WindowState.Normal && window.ActualWidth < maximizedWidth,
                "picker window restores from maximized");

            // 4. Minimum size: still usable, no squeezing or overlap.
            window.Width = window.MinWidth;
            window.Height = window.MinHeight;
            Flush();
            Console.WriteLine($"min: timeline {timelineBlocks.ActualWidth:0}x{timelineBlocks.ActualHeight:0}, list {listScroll.ActualWidth:0}x{listScroll.ActualHeight:0}");
            Check(timelineBlocks.ActualWidth >= 300, "minimum-size timeline stays wide enough");
            Check(timelineBlocks.ActualHeight >= 170, "minimum-size timeline keeps its minimum height");
            Check(listScroll.ActualHeight >= 100, "minimum-size event list stays usable");
            Check(eventList.Children.OfType<Button>().All(row => row.ActualHeight >= 40 && row.ActualWidth >= 200),
                "minimum-size event rows stay readable");
            Check(timelineHost.TranslatePoint(new Point(0, timelineHost.ActualHeight), content).Y <=
                  listScroll.TranslatePoint(new Point(0, 0), content).Y + 1, "minimum-size timeline and list do not overlap");
            var confirm = (Button)Field(view, "confirm")!;
            Check(confirm.TranslatePoint(new Point(0, confirm.ActualHeight), content).Y <= content.ActualHeight + 1,
                "minimum-size confirm button stays inside the window");
            SaveVisual(content, Path.Combine(output, "03-picker-min-size.png"));

            // 5. Large size: the extra room goes to the right preview.
            window.Width = Math.Min(1500, workArea.Width - 80);
            window.Height = Math.Min(1000, workArea.Height - 60);
            Flush();
            Check(timelineBlocks.ActualWidth > rightWidth, "growing the window widens the timeline column");
            SaveVisual((FrameworkElement)window.Content, Path.Combine(output, "04-picker-large.png"));
            window.Width = Math.Min(1320, Math.Max(window.MinWidth, workArea.Width - 80));
            window.Height = Math.Min(920, Math.Max(window.MinHeight, workArea.Height - 60));
            Flush();

            // 6. Right-hand interaction: hit tests land on real controls and clicks change the time.
            var hours = (ComboBox)Field(view, "hours")!;
            var minutes = (ComboBox)Field(view, "minutes")!;
            var timeCard = (Border)Field(view, "timeCard")!;
            string Time() => $"{hours.SelectedIndex:00}:{minutes.SelectedIndex:00}";

            var block = timelineBlocks.Children.OfType<Button>()
                .First(b => AutomationProperties.GetName(b).StartsWith("合成评审", StringComparison.Ordinal));
            var blockHit = Hit(window, block, new Point(block.ActualWidth / 2, block.ActualHeight / 2));
            var blockButton = FindAncestor<Button>(blockHit);
            Check(ReferenceEquals(blockButton, block), "timeline block is the hit target under the pointer");
            Check(block.IsTabStop && block.Focusable && block.IsEnabled, "timeline block is keyboard reachable");
            Check(!string.IsNullOrWhiteSpace(AutomationProperties.GetName(block)), "timeline block has an accessible name");
            Click(blockButton!);
            Flush();
            Check(Time() == "15:30", "clicking a timeline block sets the end picker to that event's end");
            Check(((TextBlock)Field(view, "availabilityText")!).Text == "所选时段空闲" ||
                  ((TextBlock)Field(view, "availabilityText")!).Text.StartsWith("与 ", StringComparison.Ordinal),
                "clicking a timeline block refreshes the availability pill");

            var row = eventList.Children.OfType<Button>()
                .First(b => AutomationProperties.GetName(b).StartsWith("合成晨会", StringComparison.Ordinal));
            var rowHit = Hit(window, row, new Point(row.ActualWidth / 2, row.ActualHeight / 2));
            var rowButton = FindAncestor<Button>(rowHit);
            Check(ReferenceEquals(rowButton, row), "event list row is the hit target under the pointer");
            Check(row.IsTabStop && row.Focusable, "event list row is keyboard reachable");
            Click(rowButton!);
            Flush();
            Check(Time() == "10:00", "clicking an event list row sets the end picker to that event's end");

            // 7. Timeline background: click/drag picks a time. The hit test proves the surface
            // receives the pointer; SelectTimelineY proves the mapping and handler logic.
            var timelineSurface = (Border)Field(view, "timelineSurface")!;
            double startHour = (double)Field(view, "timelineStartHour")!;
            double endHour = (double)Field(view, "timelineEndHour")!;
            double height = timelineBlocks.ActualHeight;
            double yAtNoon = (12 - startHour) / (endHour - startHour) * height;
            var surfaceHit = window.InputHitTest(timelineBlocks.TranslatePoint(new Point(timelineBlocks.ActualWidth / 2, yAtNoon), window)) as DependencyObject;
            Check(ReferenceEquals(surfaceHit, timelineSurface), "empty timeline area is a click target");
            Call(view, "SelectTimelineY", yAtNoon);
            Flush();
            Check(Time() == "12:00", "clicking the timeline background sets the chosen time");
            Call(view, "SelectTimelineY", (12.5 - startHour) / (endHour - startHour) * height);
            Flush();
            Check(Time() == "12:30", "dragging the timeline moves the chosen time");
            SetField(view, "hoverY", yAtNoon);
            Call(view, "DrawTimelineHover");
            Flush();
            Check(timelineBlocks.Children.OfType<Border>().Any(b => b.Child is TextBlock t && t.Text == "12:00"),
                "hovering the timeline shows the snapped time under the pointer");
            SetField(view, "hoverY", double.NaN);
            Call(view, "DrawTimelineHover");
            Flush();

            // 8. Conflict filter: toggles and refreshes both views immediately.
            var filter = (CheckBox)Field(view, "conflictFilter")!;
            var filterHit = Hit(window, filter, new Point(filter.ActualWidth / 2, filter.ActualHeight / 2));
            Check(ReferenceEquals(FindAncestor<CheckBox>(filterHit), filter), "conflict filter is the hit target under the pointer");
            Check(filter.IsEnabled && filter.Focusable, "conflict filter is enabled and keyboard reachable");
            int allRows = eventList.Children.Count;
            Toggle(filter);
            Flush();
            Check(filter.IsChecked == true && eventList.Children.Count < allRows,
                "toggling the conflict filter narrows the event list");
            Check(eventList.Children.Count == 0 || eventList.Children.OfType<Button>().All(b => b.ActualHeight >= 40),
                "filtered rows keep a readable height");
            SaveVisual(content, Path.Combine(output, "05-picker-conflict-filter.png"));
            Toggle(filter);
            Flush();
            Check(filter.IsChecked == false && eventList.Children.Count == allRows,
                "toggling the conflict filter off restores every event");

            // 9. Date-only picker (new events): the preview stays interactive and a click
            // switches to a concrete time instead of silently changing hidden boxes.
            var dateOnlyView = CreateView(picker, "结束时间", new DateTime(2026, 12, 23, 18, 0, 0), true, "Asia/Shanghai", false, false, null);
            var dateOnlyWindow = ViewWindow(dateOnlyView);
            dateOnlyWindow.ShowActivated = false;
            dateOnlyWindow.Show();
            Flush();
            var dateOnlyContent = (FrameworkElement)dateOnlyWindow.Content;
            var dateOnlyTimeCard = (Border)Field(dateOnlyView, "timeCard")!;
            var dateOnlyFilter = (CheckBox)Field(dateOnlyView, "conflictFilter")!;
            var dateOnlyHours = (ComboBox)Field(dateOnlyView, "hours")!;
            var dateOnlyMinutes = (ComboBox)Field(dateOnlyView, "minutes")!;
            Check(dateOnlyTimeCard.Visibility == Visibility.Collapsed, "date-only picker hides the time card");
            Check(((TextBlock)Field(dateOnlyView, "availabilityText")!).Text == "选择具体时间查看空闲",
                "date-only picker explains that a time is needed for free/busy");
            Check(!dateOnlyFilter.IsEnabled && dateOnlyFilter.IsChecked == false,
                "date-only picker disables the conflict filter instead of leaving a dead checkbox");
            Check(dateOnlyFilter.Content?.ToString() == "仅显示冲突日程", "date-only filter drops the misleading conflict count");
            SaveVisual(dateOnlyContent, Path.Combine(output, "06-picker-date-only.png"));
            var dateOnlyBlocks = (Canvas)Field(dateOnlyView, "timelineBlocks")!;
            var dateOnlyBlock = dateOnlyBlocks.Children.OfType<Button>()
                .First(b => AutomationProperties.GetName(b).StartsWith("合成晨会", StringComparison.Ordinal));
            Click(dateOnlyBlock);
            Flush();
            Check(dateOnlyTimeCard.Visibility == Visibility.Visible,
                "clicking a timeline block in date-only mode switches to the time inputs");
            Check($"{dateOnlyHours.SelectedIndex:00}:{dateOnlyMinutes.SelectedIndex:00}" == "10:00",
                "clicking a timeline block in date-only mode applies the event's end time");
            Check(((Button)Field(dateOnlyView, "confirm")!).Content?.ToString() == "确认时间",
                "date-only picker relabels confirm after a block click");
            Check(((TextBlock)Field(dateOnlyView, "subtitle")!).Text.Contains("选择日期与时间", StringComparison.Ordinal),
                "date-only picker subtitle follows the mode switch");
            var dateOnlyChoice = (ScheduleTimeChoice?)Call(dateOnlyView, "Confirm");
            Check(dateOnlyChoice?.Value == new DateTime(2026, 12, 23, 10, 0, 0) && dateOnlyChoice?.DateOnly == false,
                "confirm returns the clicked event time instead of the workday default");
            SaveVisual(dateOnlyContent, Path.Combine(output, "07-picker-date-only-after-click.png"));
            dateOnlyWindow.Close();

            // 10. Repeat task: time-only mode still works, including the preview.
            var repeatView = CreateView(picker, "开始时间", new DateTime(2026, 12, 23, 9, 30, 0), false, "Asia/Shanghai", true, true, new DateTime(2026, 12, 23));
            var repeatWindow = ViewWindow(repeatView);
            repeatWindow.ShowActivated = false;
            repeatWindow.Show();
            Flush();
            Check(((Border)Field(repeatView, "calendarCard")!).Visibility == Visibility.Collapsed,
                "repeat picker hides the calendar");
            Check(Field(repeatView, "dateOnlyTab") == null && Field(repeatView, "specifiedTab") == null,
                "repeat picker has no date-only/specified tabs");
            Check(((TextBlock)Field(repeatView, "repeatHint")!).Visibility == Visibility.Visible,
                "repeat picker explains the fixed series date");
            Check(((Button)Field(repeatView, "confirm")!).Content?.ToString() == "确认时间",
                "repeat picker confirms a time only");
            var repeatBlocks = (Canvas)Field(repeatView, "timelineBlocks")!;
            var repeatBlock = repeatBlocks.Children.OfType<Button>()
                .First(b => AutomationProperties.GetName(b).StartsWith("合成评审", StringComparison.Ordinal));
            Click(repeatBlock);
            Flush();
            var repeatHours = (ComboBox)Field(repeatView, "hours")!;
            var repeatMinutes = (ComboBox)Field(repeatView, "minutes")!;
            Check($"{repeatHours.SelectedIndex:00}:{repeatMinutes.SelectedIndex:00}" == "14:00",
                "repeat picker takes a start time from the timeline block");
            var repeatChoice = (ScheduleTimeChoice?)Call(repeatView, "Confirm");
            Check(repeatChoice?.Value == new DateTime(2026, 12, 23, 14, 0, 0) && repeatChoice?.DateOnly == false,
                "repeat picker returns the fixed series date with the clicked time");
            SaveVisual((FrameworkElement)repeatWindow.Content, Path.Combine(output, "08-picker-repeat.png"));
            repeatWindow.Close();

            // 11. Keyboard: the right-hand controls are ordinary tab stops with names.
            var focusable = Descendants<Button>(content).Where(b => b.IsTabStop && b.Focusable).ToList();
            Check(focusable.Count >= 8, "timeline blocks, list rows and actions are tab stops");
            Check(focusable.All(b => !string.IsNullOrWhiteSpace(AutomationProperties.GetName(b)) ||
                                     b.Content is string s && !string.IsNullOrWhiteSpace(s)),
                "tab stops expose an accessible name");
            Check(Descendants<CheckBox>(content).Any(c => c.Focusable && c.IsTabStop), "conflict filter is a tab stop");

            window.Close();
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
            DateTimeOffset? deletedAt = null) => new()
        {
            Id = id, OwnerId = "fixture", Type = "personal", Title = title,
            StartAt = DateTimeOffset.Parse(start, CultureInfo.InvariantCulture),
            EndAt = DateTimeOffset.Parse(end, CultureInfo.InvariantCulture),
            Timezone = "Asia/Shanghai", RepeatWeekdays = repeat ?? new(), RepeatCompletions = new(),
            DeletedAt = deletedAt, ReminderOffsetsMinutes = new()
        };
        return new Snapshot
        {
            SchemaVersion = 1, UserId = "fixture", ServerTime = DateTimeOffset.UtcNow,
            Events = new()
            {
                Event("series", "合成每周复盘", "2026-12-23T09:00:00+08:00", "2026-12-23T10:00:00+08:00",
                    repeat: new() { 2 }, deletedAt: DateTimeOffset.Parse("2026-12-23T11:00:00+08:00", CultureInfo.InvariantCulture)),
                Event("standup", "合成站会", "2026-12-23T08:30:00+08:00", "2026-12-23T09:00:00+08:00"),
                Event("morning", "合成晨会", "2026-12-23T09:00:00+08:00", "2026-12-23T10:00:00+08:00"),
                Event("sync", "合成同步", "2026-12-23T11:00:00+08:00", "2026-12-23T11:30:00+08:00"),
                Event("lunch", "合成午餐会", "2026-12-23T13:00:00+08:00", "2026-12-23T13:30:00+08:00"),
                Event("meeting", "合成评审", "2026-12-23T14:00:00+08:00", "2026-12-23T15:30:00+08:00"),
                Event("call", "合成电话", "2026-12-23T14:30:00+08:00", "2026-12-23T15:00:00+08:00"),
                Event("review", "合成复盘", "2026-12-23T16:00:00+08:00", "2026-12-23T17:00:00+08:00"),
                Event("wrap", "合成总结", "2026-12-23T17:00:00+08:00", "2026-12-23T17:30:00+08:00"),
                Event("tomorrow", "合成明日面试", "2026-12-24T10:00:00+08:00", "2026-12-24T11:00:00+08:00")
            },
            Experiences = new(), Todos = new(),
            Profile = new ProfileData("fixture", "合成用户", "fixture@example.test", "08:00", "18:00")
        };
    }

    static object CreateView(object picker, string caption, DateTime initial, bool end, string timezone,
        bool precise, bool timeOnly, DateTime? fixedDate) =>
        PickerType.GetMethod("CreateView", All)!.Invoke(picker,
            new object?[] { caption, initial, end, timezone, precise, timeOnly, fixedDate })!;

    static Window ViewWindow(object view) => (Window)view.GetType().GetProperty("Window", All)!.GetValue(view)!;

    static object? Field(object target, string name) => target.GetType().GetField(name, All)!.GetValue(target);

    static void SetField(object target, string name, object? value) =>
        target.GetType().GetField(name, All)!.SetValue(target, value);

    static object? Call(object target, string name, params object?[] args) =>
        target.GetType().GetMethod(name, All)!.Invoke(target, args);

    static DependencyObject? Hit(Window window, FrameworkElement element, Point local) =>
        window.InputHitTest(element.TranslatePoint(local, window)) as DependencyObject;

    static T? FindAncestor<T>(DependencyObject? node) where T : DependencyObject
    {
        for (; node != null; node = VisualTreeHelper.GetParent(node))
            if (node is T match) return match;
        return null;
    }

    static void Click(Button button) => button.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));

    static void Toggle(CheckBox check)
    {
        // Mirrors ToggleButton.OnClick: flip the state, then raise Click for the handler.
        check.IsChecked = check.IsChecked != true;
        check.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
    }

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
