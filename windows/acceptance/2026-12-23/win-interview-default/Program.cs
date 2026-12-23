using System;
using System.Collections.Generic;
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
using System.Windows.Threading;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;
using Path = System.IO.Path;

// Synthetic acceptance for the Windows "我的面试" default workspace: the resume + schedule
// timeline + interview plan page, the secondary interview list with upcoming/finished groups,
// the all-day/zero-duration handling and the shared action-button size.
// Every account, event, resume page and image is synthetic; the mock transport never contacts
// a real server.
static class Program
{
    const BindingFlags All = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
    static readonly Assembly Demo = typeof(MainWindow).Assembly;
    static readonly Type InterviewType = Demo.GetType("AwesomeInterview.NativeDemo.InterviewWorkspace")!;
    static readonly Type ScheduleType = Demo.GetType("AwesomeInterview.NativeDemo.SchedulePages")!;
    static readonly Type ExperienceType = Demo.GetType("AwesomeInterview.NativeDemo.ExperienceWorkspace")!;
    static readonly Type PickerType = Demo.GetType("AwesomeInterview.NativeDemo.ScheduleTimePicker")!;
    static readonly Type ProfileType = Demo.GetType("AwesomeInterview.NativeDemo.WorkspaceProfile")!;
    static readonly Type IdeaBubbleType = Demo.GetType("AwesomeInterview.NativeDemo.IdeaBubble")!;
    static readonly Type UpdateType = Demo.GetType("AwesomeInterview.NativeDemo.UpdateCoordinator")!;
    static readonly Type RouteType = Demo.GetType("AwesomeInterview.NativeDemo.PageRoute")!;
    static int passed;

    [STAThread]
    static int Main(string[] args)
    {
        var output = Path.GetFullPath(args.Length > 0 ? args[0] : "acceptance-output");
        Directory.CreateDirectory(output);
        // Load the real App.xaml resources so buttons, combo boxes and text boxes render
        // exactly as they do in the app. A plain Application avoids the real App.OnStartup
        // opening a main window during the offscreen run.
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
        var cacheDirectory = Directory.CreateTempSubdirectory("win-interview-default-");
        try
        {
            var events = BuildEvents();
            var snapshot = BuildSnapshot(events);
            var transport = new Routing(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                if (path.EndsWith("/session", StringComparison.Ordinal))
                    return Json(new SessionInfo("fixture", "csrf"));
                if (path.EndsWith("/snapshot", StringComparison.Ordinal))
                    return Json(snapshot);
                if (path.EndsWith("/workspace/resume", StringComparison.Ordinal))
                    return Json(new ResumeState(new ResumeInfo("fixture-doc", "合成简历 v2.pdf", "v2", "https://fixture.test/resume.pdf")));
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
            // Two synthetic resume versions so the "查看上一版本" action has a previous page.
            await repository.SaveDocumentAsync(new DocumentPages(new() { SyntheticPage("合成简历 v1", "#64748B") }, "fixture-doc", "合成简历 v1.pdf", "v1"));
            await repository.SaveDocumentAsync(new DocumentPages(new() { SyntheticPage("合成简历 v2", "#2357CE") }, "fixture-doc", "合成简历 v2.pdf", "v2"));

            var profile = Activator.CreateInstance(ProfileType, All, null, new object[] { repository }, null)!;
            ProfileType.GetMethod("UpdateFromRepository", All)!.Invoke(profile, null);
            var owner = new Window
            {
                ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = 1, Height = 1,
                Left = -10000, Top = -10000, ShowActivated = false,
                FontFamily = new FontFamily("Microsoft YaHei UI")
            };
            owner.Show();
            var timePicker = Activator.CreateInstance(PickerType, All, null,
                new object?[] { owner, profile, (Func<IReadOnlyList<EventData>>)(() => events) }, null)!;
            var shell = CreateShell(repository);
            var schedule = Activator.CreateInstance(ScheduleType, All, null, new object[] { shell, profile, timePicker }, null)!;
            var experienceWorkspace = Activator.CreateInstance(ExperienceType, All, null, new object[] { shell, timePicker }, null)!;
            var interviews = Activator.CreateInstance(InterviewType, All, null, new object[] { shell, schedule, experienceWorkspace }, null)!;
            var pageHost = CreatePageHost(shell, 1280, 900);
            var viewport = (ScrollViewer)Property(shell, "Viewport")!;

            // 1. The sidebar entry "我的面试" opens the resume + schedule + plan workspace.
            Call(interviews, "ShowInterviewHome");
            Flush();
            Check(Property(shell, "Route")!.ToString() == "Resume", "我的面试 opens the resume/schedule/plan workspace by default");
            Check(((TextBlock)Field(shell, "heading")!).Text == "我的面试", "the default interview page keeps the 我的面试 title");
            Check(((TextBlock)Field(shell, "subtitle")!).Text.StartsWith("简历、日程与面试计划", StringComparison.Ordinal),
                "the default page explains the resume, schedule and plan");
            var defaultContent = (FrameworkElement)viewport.Content;
            Check(Descendants<TextBlock>(defaultContent).Any(t => t.IsVisible && t.Text == "面试计划"),
                "the default page shows the interview plan column");

            // Wait for the cached resume page and the server version check.
            await (Task)InterviewType.GetMethod("ShowResumeAsync", All)!.Invoke(interviews, null)!;
            Flush();
            defaultContent = (FrameworkElement)viewport.Content;
            Check(Descendants<TextBlock>(defaultContent).Any(t => t.IsVisible && t.Text == "已是最新版本 · 合成简历 v2.pdf"),
                "the cached resume preview reports the current server version");
            Check(Descendants<Image>(defaultContent).Any(i => i.Source is BitmapSource),
                "the resume PDF preview renders a page image");
            var resumeButtons = Descendants<Button>(defaultContent).Where(b => b.IsVisible).ToList();
            Check(new[] { "面试列表", "＋ 添加面试", "上传/替换 PDF", "取消上传", "查看上一版本" }
                    .All(name => resumeButtons.Any(b => AutomationProperties.GetName(b) == name)),
                "the resume toolbar exposes list, add, upload, cancel and previous-version actions");

            // The timeline keeps timed interviews and shows all-day rows as a compact strip.
            Check(Descendants<Button>(defaultContent).Any(b => b.IsVisible && AutomationProperties.GetName(b) == "合成全天面试"),
                "the timeline shows an all-day interview as a compact strip");
            Check(Descendants<TextBlock>(defaultContent).Any(t => t.IsVisible && t.Text == "合成今日面试"),
                "the timeline keeps today's timed interview");
            var planAllDay = Descendants<Expander>(defaultContent)
                .FirstOrDefault(e => e.Header?.ToString()?.StartsWith("全天 / 其他", StringComparison.Ordinal) == true);
            Check(planAllDay != null, "the plan separates all-day interviews from today/future groups");
            Check(Descendants<TextBlock>(defaultContent).Any(t => t.IsVisible && t.Text == "今日面试") &&
                  Descendants<TextBlock>(defaultContent).Any(t => t.IsVisible && t.Text == "未来面试"),
                "the plan keeps today and future groups");
            Check(Descendants<Expander>(defaultContent).Any(e => e.Header?.ToString()?.StartsWith("已结束", StringComparison.Ordinal) == true),
                "the plan keeps the finished expander");
            Check(!Descendants<TextBlock>(defaultContent).Any(t => t.IsVisible && t.Text == "合成已删除面试"),
                "the plan hides soft-deleted interviews");
            SaveVisual((FrameworkElement)pageHost.Content, Path.Combine(output, "01-default-interview-home.png"));
            if (planAllDay != null)
            {
                planAllDay.IsExpanded = true;
                Flush();
                defaultContent = (FrameworkElement)viewport.Content;
                Check(Descendants<TextBlock>(defaultContent).Any(t => t.IsVisible && t.Text == "开题ppt"),
                    "the plan's all-day expander contains 开题ppt");
                Check(Descendants<TextBlock>(defaultContent).Any(t => t.IsVisible && t.Text == "12/11 · 全天"),
                    "the plan labels 开题ppt as all-day instead of 00:00 — 00:00");
                var planAllDayNow = Descendants<Expander>(defaultContent)
                    .First(e => e.Header?.ToString()?.StartsWith("全天 / 其他", StringComparison.Ordinal) == true);
                viewport.ScrollToVerticalOffset(Math.Max(0, planAllDayNow.TranslatePoint(new Point(0, 0), defaultContent).Y - 20));
                Flush();
                SaveVisual((FrameworkElement)pageHost.Content, Path.Combine(output, "07-default-plan-allday.png"));
                viewport.ScrollToTop();
                Flush();
            }

            // 2. The previous resume version stays readable.
            var previousButton = Descendants<Button>(defaultContent).First(b => AutomationProperties.GetName(b) == "查看上一版本");
            previousButton.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
            await WaitFor(() => Descendants<TextBlock>(defaultContent).Any(t => t.IsVisible && t.Text == "上一版本 · 合成简历 v1.pdf"),
                "previous resume version");
            Check(Descendants<TextBlock>(defaultContent).Any(t => t.IsVisible && t.Text == "上一版本 · 合成简历 v1.pdf"),
                "the previous resume version is labelled");
            Check(Descendants<Image>(defaultContent).Any(i => i.Source is BitmapSource),
                "the previous resume version renders a page image");
            SaveVisual((FrameworkElement)pageHost.Content, Path.Combine(output, "06-resume-previous-version.png"));

            // 3. The secondary entry opens the interview list.
            var listButton = Descendants<Button>(defaultContent).First(b => AutomationProperties.GetName(b) == "面试列表");
            listButton.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
            Flush();
            Check(Property(shell, "Route")!.ToString() == "Interviews", "the resume workspace opens the interview list");
            Check(((TextBlock)Field(shell, "heading")!).Text == "面试列表", "the list page has its own title");
            var listContent = (FrameworkElement)viewport.Content;
            var expected = InterviewListProjection.Select(events, "", "all", DateTimeOffset.UtcNow);
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == Summary(expected)),
                "the list summary counts upcoming, finished and all-day interviews");
            if (expected.Upcoming.Count > 0)
                Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == $"待进行面试 · 共 {expected.Upcoming.Count} 场"),
                    "the list shows the upcoming group heading with its count");
            if (expected.Finished.Count > 0)
                Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == $"已结束面试 · 共 {expected.Finished.Count} 场"),
                    "the list shows the finished group heading with its count");
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "合成前端面试"),
                "the upcoming group shows a future interview");
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "合成已结束面试"),
                "the finished group shows a past interview");
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "合成已完成面试"),
                "the finished group shows a completed future interview");
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "合成已取消面试"),
                "the finished group shows a cancelled interview");
            Check(!Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "合成已删除面试"),
                "the list hides soft-deleted interviews");
            Check(!Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "合成个人日程"),
                "the list excludes non-interview events");
            var allDayExpander = Descendants<Expander>(listContent)
                .First(e => e.Header?.ToString()?.StartsWith("全天 / 其他", StringComparison.Ordinal) == true);
            Check(allDayExpander.Header?.ToString() == $"全天 / 其他 · {expected.AllDay.Count}",
                "the list shows the all-day/other section with its count");
            Check(!Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "开题ppt"),
                "开题ppt is not mixed into the timed interview groups");
            SaveVisual((FrameworkElement)pageHost.Content, Path.Combine(output, "02-interview-list-upcoming.png"));
            var card = Descendants<Border>(listContent)
                .First(b => b.Child is StackPanel panel &&
                            panel.Children.OfType<WrapPanel>().Any(w => Descendants<Button>(w).Any(x => AutomationProperties.GetName(x) == "查看日程")));
            SaveCrop((FrameworkElement)pageHost.Content, card, Path.Combine(output, "05-card-actions.png"), scale: 2);
            var finishedHeading = Descendants<TextBlock>(listContent)
                .FirstOrDefault(t => t.Text.StartsWith("已结束面试", StringComparison.Ordinal));
            if (finishedHeading != null)
            {
                viewport.ScrollToVerticalOffset(Math.Max(0, finishedHeading.TranslatePoint(new Point(0, 0), listContent).Y - 20));
                Flush();
                SaveVisual((FrameworkElement)pageHost.Content, Path.Combine(output, "03-interview-list-finished.png"));
                viewport.ScrollToTop();
                Flush();
            }

            // Button sizes: every visible list action button shares height, padding and font.
            var listButtons = Descendants<Button>(listContent).Where(b => b.IsVisible).ToList();
            Check(listButtons.Count >= 6 && listButtons.All(b => Math.Abs(b.ActualHeight - 38) < 0.5),
                "all visible list action buttons share the same height");
            Check(listButtons.All(b => b.Padding == new Thickness(14, 0, 14, 0)),
                "all visible list action buttons share the same padding");
            Check(listButtons.All(b => Math.Abs(b.FontSize - 13) < 0.01),
                "all visible list action buttons share the same font size");

            // 4. The all-day section expands to show 开题ppt with a readable date.
            allDayExpander.IsExpanded = true;
            Flush();
            listContent = (FrameworkElement)viewport.Content;
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "开题ppt"),
                "the all-day section contains 开题ppt");
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "2026-12-11 · 全天"),
                "开题ppt shows a date label instead of 00:00 — 00:00");
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "2026-12-28 · 全天"),
                "legacy midnight-to-midnight interviews are also treated as all-day");
            viewport.ScrollToVerticalOffset(Math.Max(0, allDayExpander.TranslatePoint(new Point(0, 0), listContent).Y - 20));
            Flush();
            SaveVisual((FrameworkElement)pageHost.Content, Path.Combine(output, "04-interview-list-allday.png"));

            // 5. Status filter and search keep working with the new grouping.
            viewport.ScrollToTop();
            Flush();
            var statusFilter = Descendants<ComboBox>(listContent).First();
            var searchButton = Descendants<Button>(listContent).First(b => AutomationProperties.GetName(b) == "搜索");
            statusFilter.SelectedIndex = 1;
            searchButton.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
            Flush();
            listContent = (FrameworkElement)viewport.Content;
            var upcomingExpected = InterviewListProjection.Select(events, "", "upcoming", DateTimeOffset.UtcNow);
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == Summary(upcomingExpected)),
                "the 待进行 filter keeps only upcoming timed interviews");
            Check(!Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text.StartsWith("已结束面试", StringComparison.Ordinal)),
                "the 待进行 filter hides the finished group");
            statusFilter = Descendants<ComboBox>(listContent).First();
            searchButton = Descendants<Button>(listContent).First(b => AutomationProperties.GetName(b) == "搜索");
            statusFilter.SelectedIndex = 2;
            searchButton.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
            Flush();
            listContent = (FrameworkElement)viewport.Content;
            var finishedExpected = InterviewListProjection.Select(events, "", "finished", DateTimeOffset.UtcNow);
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == Summary(finishedExpected)),
                "the 已结束 filter keeps only finished timed interviews");
            Check(!Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text.StartsWith("待进行面试", StringComparison.Ordinal)),
                "the 已结束 filter hides the upcoming group");
            SaveVisual((FrameworkElement)pageHost.Content, Path.Combine(output, "08-list-filter-finished.png"));
            statusFilter = Descendants<ComboBox>(listContent).First();
            var queryBox = Descendants<TextBox>(listContent).First();
            searchButton = Descendants<Button>(listContent).First(b => AutomationProperties.GetName(b) == "搜索");
            statusFilter.SelectedIndex = 0;
            queryBox.Text = "前端";
            searchButton.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
            Flush();
            listContent = (FrameworkElement)viewport.Content;
            var searchExpected = InterviewListProjection.Select(events, "前端", "all", DateTimeOffset.UtcNow);
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == Summary(searchExpected)),
                "search narrows the interview list");
            Check(Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "合成前端面试"),
                "search keeps the matching interview");
            Check(!Descendants<TextBlock>(listContent).Any(t => t.IsVisible && t.Text == "合成算法面试"),
                "search hides non-matching interviews");
            SaveVisual((FrameworkElement)pageHost.Content, Path.Combine(output, "09-list-search.png"));
            // Reset the filters for the return check.
            queryBox = Descendants<TextBox>(listContent).First();
            searchButton = Descendants<Button>(listContent).First(b => AutomationProperties.GetName(b) == "搜索");
            queryBox.Text = "";
            searchButton.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
            Flush();
            listContent = (FrameworkElement)viewport.Content;

            // 6. 返回简历 goes back to the default workspace.
            var backButton = Descendants<Button>(listContent).First(b => AutomationProperties.GetName(b) == "返回简历");
            backButton.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
            await (Task)InterviewType.GetMethod("ShowResumeAsync", All)!.Invoke(interviews, null)!;
            Flush();
            Check(Property(shell, "Route")!.ToString() == "Resume", "返回简历 returns to the resume workspace");
            Check(((TextBlock)Field(shell, "heading")!).Text == "我的面试", "the returned page keeps the 我的面试 title");

            // The resume toolbar shares the same button size as the list toolbar.
            defaultContent = (FrameworkElement)viewport.Content;
            var toolbarNames = new[] { "面试列表", "＋ 添加面试", "上传/替换 PDF", "取消上传", "查看上一版本" };
            var toolbarButtons = Descendants<Button>(defaultContent)
                .Where(b => toolbarNames.Contains(AutomationProperties.GetName(b))).ToList();
            Check(toolbarButtons.Count == toolbarNames.Length && toolbarButtons.All(b => Math.Abs(b.ActualHeight - 38) < 0.5),
                "the resume toolbar buttons share the same height");
            Check(toolbarButtons.All(b => b.Padding == new Thickness(14, 0, 14, 0)),
                "the resume toolbar buttons share the same padding");
            Check(toolbarButtons.All(b => Math.Abs(b.FontSize - 13) < 0.01),
                "the resume toolbar buttons share the same font size");

            pageHost.Close();
            owner.Close();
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

    static string Summary(InterviewGroups groups)
    {
        var text = $"共 {groups.Upcoming.Count + groups.Finished.Count} 场面试 · 待进行 {groups.Upcoming.Count} · 已结束 {groups.Finished.Count}";
        if (groups.AllDay.Count > 0) text += $" · 全天/其他 {groups.AllDay.Count}";
        return text;
    }

    static List<EventData> BuildEvents()
    {
        EventData Event(string id, string title, string start, string end, string type = "interview",
            string? position = null, string? note = null, string? meeting = null, DateTimeOffset? completed = null,
            DateTimeOffset? cancelled = null, DateTimeOffset? deleted = null, bool allDay = false) => new()
        {
            Id = id, OwnerId = "fixture", Type = type, Title = title,
            StartAt = DateTimeOffset.Parse(start), EndAt = DateTimeOffset.Parse(end),
            Timezone = "Asia/Shanghai", Position = position, Note = note, MeetingUrl = meeting,
            CompletedAt = completed, CancelledAt = cancelled, DeletedAt = deleted, AllDay = allDay,
            RepeatWeekdays = new(), ReminderOffsetsMinutes = new()
        };
        var completedAt = DateTimeOffset.Parse("2026-12-22T12:00:00+08:00");
        return new()
        {
            Event("upcoming-1", "合成前端面试", "2026-12-24T10:00:00+08:00", "2026-12-24T11:00:00+08:00",
                position: "前端工程师", note: "合成备注", meeting: "https://meeting.example.test/room/1"),
            Event("upcoming-2", "合成算法面试", "2026-12-25T14:00:00+08:00", "2026-12-25T15:00:00+08:00",
                position: "算法工程师"),
            Event("today", "合成今日面试", "2026-12-23T19:00:00+08:00", "2026-12-23T20:00:00+08:00",
                position: "客户端工程师"),
            Event("finished-past", "合成已结束面试", "2026-12-20T09:00:00+08:00", "2026-12-20T10:00:00+08:00",
                position: "后端工程师"),
            Event("finished-completed", "合成已完成面试", "2026-12-26T10:00:00+08:00", "2026-12-26T11:00:00+08:00",
                completed: completedAt),
            Event("cancelled", "合成已取消面试", "2026-12-27T10:00:00+08:00", "2026-12-27T11:00:00+08:00",
                cancelled: completedAt),
            Event("allday-past", "开题ppt", "2026-12-11T00:00:00+08:00", "2026-12-12T00:00:00+08:00", allDay: true),
            Event("allday-future", "合成全天宣讲", "2026-12-28T00:00:00+08:00", "2026-12-29T00:00:00+08:00"),
            Event("allday-today", "合成全天面试", "2026-12-23T00:00:00+08:00", "2026-12-24T00:00:00+08:00", allDay: true),
            Event("deleted", "合成已删除面试", "2026-12-24T12:00:00+08:00", "2026-12-24T13:00:00+08:00", deleted: completedAt),
            Event("personal", "合成个人日程", "2026-12-24T14:00:00+08:00", "2026-12-24T15:00:00+08:00", type: "personal")
        };
    }

    static Snapshot BuildSnapshot(List<EventData> events) => new()
    {
        SchemaVersion = 1,
        UserId = "fixture",
        ServerTime = DateTimeOffset.UtcNow,
        Events = events,
        Experiences = new()
        {
            new ExperienceData { Id = "note-1", OwnerId = "fixture", Title = "合成面经", LinkedEventId = "upcoming-1", Questions = new() }
        },
        Todos = new(),
        Profile = new ProfileData("fixture", "合成用户", "fixture@example.test", "08:00", "18:00")
    };

    static byte[] SyntheticPage(string label, string color)
    {
        var page = new Border
        {
            Width = 420, Height = 594, Background = Brushes.White,
            Child = new TextBlock
            {
                Text = label, FontSize = 32, Foreground = Brush(color),
                HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center
            }
        };
        page.Measure(new Size(420, 594));
        page.Arrange(new Rect(0, 0, 420, 594));
        page.UpdateLayout();
        var bitmap = new RenderTargetBitmap(420, 594, 96, 96, PixelFormats.Pbgra32);
        bitmap.Render(page);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(bitmap));
        using var stream = new MemoryStream();
        encoder.Save(stream);
        return stream.ToArray();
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

    static Window CreatePageHost(MainWindow shell, double width, double height)
    {
        var viewport = (ScrollViewer)Property(shell, "Viewport")!;
        var root = new Grid { Background = Brush("#F6F8FC") };
        var panel = new DockPanel { Margin = new Thickness(32, 28, 32, 18) };
        var titles = new StackPanel();
        titles.Children.Add((TextBlock)Field(shell, "heading")!);
        titles.Children.Add((TextBlock)Field(shell, "subtitle")!);
        DockPanel.SetDock(titles, Dock.Top);
        panel.Children.Add(titles);
        panel.Children.Add(viewport);
        root.Children.Add(panel);
        var host = new Window
        {
            Width = width, Height = height, Left = -10000, Top = -10000, ShowInTaskbar = false,
            WindowStyle = WindowStyle.None, ShowActivated = false,
            FontFamily = new FontFamily("Microsoft YaHei UI"), FontSize = 14,
            Foreground = Brush("#192C46"), Background = Brush("#F6F8FC")
        };
        host.Content = root;
        host.Show();
        Flush();
        return host;
    }

    static async Task WaitFor(Func<bool> condition, string name)
    {
        var deadline = DateTime.UtcNow.AddSeconds(5);
        while (DateTime.UtcNow < deadline)
        {
            if (condition()) return;
            await Task.Delay(40);
            Flush();
        }
        throw new InvalidOperationException("timed out waiting for " + name);
    }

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

    static void SaveCrop(FrameworkElement root, FrameworkElement element, string path, double scale = 1)
    {
        var origin = element.TranslatePoint(new Point(0, 0), root);
        var source = new RenderTargetBitmap((int)Math.Ceiling(root.ActualWidth), (int)Math.Ceiling(root.ActualHeight),
            96, 96, PixelFormats.Pbgra32);
        source.Render(root);
        var crop = new CroppedBitmap(source, new Int32Rect(
            (int)Math.Floor(origin.X), (int)Math.Floor(origin.Y),
            (int)Math.Ceiling(element.ActualWidth), (int)Math.Ceiling(element.ActualHeight)));
        BitmapSource output = scale == 1 ? crop : new TransformedBitmap(crop, new ScaleTransform(scale, scale));
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(output));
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
