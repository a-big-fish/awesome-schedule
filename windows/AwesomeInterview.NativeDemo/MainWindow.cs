using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

public sealed partial class MainWindow : Window
{
    internal WorkspaceRepository Repository { get; } = new();
    internal ScrollViewer Viewport { get; }
    internal PageRoute Route { get; private set; } = PageRoute.Today;
    internal bool FormDirty { get; set; }
    internal TextBlock Status { get; } = new()
    {
        Foreground = Brush("#64748B"), TextWrapping = TextWrapping.Wrap,
        FontSize = 12, VerticalAlignment = VerticalAlignment.Center
    };

    readonly TextBlock heading = new() { FontSize = 28, FontWeight = FontWeights.SemiBold, Margin = new(0, 0, 0, 6) };
    readonly TextBlock subtitle = new() { Foreground = Brush("#64748B"), Margin = new(0, 0, 0, 24) };
    readonly ContentControl pageActions = new() { VerticalAlignment = VerticalAlignment.Top };
    readonly TextBlock connectionLabel = new()
    {
        Text = "尚未登录", Foreground = Brush("#64748B"), FontSize = 12, TextWrapping = TextWrapping.Wrap
    };
    readonly List<Button> nav = new();
    readonly Button adminNav;
    Button syncButton = null!;
    readonly WorkspaceProfile profile;
    readonly AccountPage account;
    readonly IdeaBubble ideaBubble;
    readonly AdminPage admin;
    readonly SchedulePages schedule;
    readonly ExperienceWorkspace experiences;
    readonly InterviewWorkspace interviews;
    readonly SettingsPage settings;
    readonly DesktopIntegration desktop;
    readonly NativeWindowPlacement windowPlacement;
    WindowsSample? pendingStartup;
    internal void RecordStartup(double duration)
    {
        WindowsDiagnostics.Record("windows_startup", "startup_render", duration);
        pendingStartup = new("windows_startup", "startup_render", Math.Clamp(duration, 0, 120000), 200);
        SendStartupTiming();
    }

    void SendStartupTiming()
    {
        if (pendingStartup is not { } sample || Repository.Api is not { Session: not null } api)
            return;
        api.EnqueueTelemetry(sample);
        pendingStartup = null;
    }
    internal UpdateCoordinator Updates { get; }

    public MainWindow()
    {
        Title = $"Awesome Schedule · Windows {WindowsUpdater.Version}";
        Width = 1280; Height = 850; MinWidth = 940; MinHeight = 640;
        UseLayoutRounding = true;
        SnapsToDevicePixels = true;
        TextOptions.SetTextFormattingMode(this, TextFormattingMode.Display);
        TextOptions.SetTextRenderingMode(this, TextRenderingMode.ClearType);
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        windowPlacement = new NativeWindowPlacement(this);
        Background = Brush("#F6F8FC");
        Foreground = Brush("#192C46");
        FontFamily = new("Microsoft YaHei UI");
        FontSize = 14;

        Viewport = new ScrollViewer
        {
            VerticalScrollBarVisibility = ScrollBarVisibility.Hidden,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, CanContentScroll = false
        };
        profile = new WorkspaceProfile(Repository);
        var timePicker = new ScheduleTimePicker(this, profile);
        schedule = new SchedulePages(this, profile, timePicker);
        ideaBubble = new IdeaBubble(() => Navigate(() => schedule.ShowIdeas()));
        account = new AccountPage(this, () => schedule.ShowTasks(false));
        admin = new AdminPage(this);
        experiences = new ExperienceWorkspace(this, timePicker);
        interviews = new InterviewWorkspace(this, schedule, experiences);
        desktop = new DesktopIntegration(this, schedule);
        Updates = new UpdateCoordinator(action => { Dispatcher.InvokeAsync(action); }, sessionApi: () => Repository.Api);
        settings = new SettingsPage(this, profile, desktop, Updates);

        var shell = new Grid();
        shell.ColumnDefinitions.Add(new() { Width = new(224) });
        shell.ColumnDefinitions.Add(new());
        var links = new StackPanel();
        shell.Children.Add(BuildSidebar(links));
        AddNav(links, "今日待办", "\uE8FD", () => schedule.ShowTasks(false));
        AddNav(links, "日历与日程", "\uE787", schedule.ShowCalendar);
        AddNav(links, "添加日程", "\uE710", schedule.ShowAdd);
        AddNav(links, "我的面试", "\uE8D4", interviews.ShowInterviews);
        AddNav(links, "面经广场", "\uE774", experiences.ShowPlaza);
        AddNav(links, "我的面经", "\uE8A5", experiences.ShowExperience);
        AddNav(links, "随身日程", "\uE8A7", desktop.ShowPortable);
        var settingsNav = AddNav(links, "设置与版本", "\uE713", settings.ShowSettings);
        AttachUpdateDot(settingsNav);
        adminNav = AddNav(links, "管理员监控", "\uE9D9", admin.ShowAdmin);
        adminNav.Visibility = Visibility.Collapsed;

        var workspace = BuildWorkspace();
        Grid.SetColumn(workspace, 1);
        shell.Children.Add(workspace);
        Content = shell;
        Grid.SetColumnSpan(ideaBubble, 2);
        Panel.SetZIndex(ideaBubble, 30);
        shell.Children.Add(ideaBubble);

        desktop.Initialize(settings.ShowSettings);
        Repository.Changed += OnRepositoryChanged;
        Closed += (_, _) =>
        {
            Repository.Changed -= OnRepositoryChanged;
            Updates.Dispose();
            Repository.Dispose();
        };
        Loaded += (_, _) =>
        {
            Updates.Start();
            Run(Repository.RestoreAsync);
        };
        schedule.ShowTasks(false);
    }

    Border BuildSidebar(StackPanel links)
    {
        var side = new DockPanel { Margin = new(18, 26, 18, 20) };
        var brand = new StackPanel { Orientation = Orientation.Horizontal, Margin = new(8, 0, 0, 30) };
        brand.Children.Add(new Image
        {
            Source = new BitmapImage(new Uri("pack://application:,,,/Assets/logo2.png")),
            Width = 34, Height = 34, Margin = new(0, 0, 10, 0)
        });
        brand.Children.Add(new TextBlock { Text = "Awesome\nSchedule", FontSize = 17, FontWeight = FontWeights.SemiBold });
        DockPanel.SetDock(brand, Dock.Top);
        side.Children.Add(brand);

        var bottom = new StackPanel { Margin = new(12, 18, 8, 0) };
        bottom.Children.Add(connectionLabel);
        bottom.Children.Add(Button("账号与同步", () => Navigate(ShowAccount)));
        DockPanel.SetDock(bottom, Dock.Bottom);
        side.Children.Add(bottom);
        side.Children.Add(links);
        return new Border
        {
            Background = Brushes.White, BorderBrush = Brush("#E4EAF2"),
            BorderThickness = new(0, 0, 1, 0), Child = side
        };
    }

    DockPanel BuildWorkspace()
    {
        var panel = new DockPanel { Margin = new(32, 28, 32, 18) };
        var top = new Grid();
        top.ColumnDefinitions.Add(new());
        top.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
        var titles = new StackPanel();
        titles.Children.Add(heading);
        titles.Children.Add(subtitle);
        top.Children.Add(titles);
        Grid.SetColumn(pageActions, 1);
        top.Children.Add(pageActions);
        DockPanel.SetDock(top, Dock.Top);
        panel.Children.Add(top);

        var footer = new DockPanel { Margin = new(0, 14, 0, 0) };
        syncButton = Button("同步", () =>
        {
            if (Repository.RequiresSignIn) Navigate(ShowAccount);
            else Run(Repository.SynchronizeAsync);
        });
        DockPanel.SetDock(syncButton, Dock.Right);
        footer.Children.Add(syncButton);
        footer.Children.Add(Status);
        DockPanel.SetDock(footer, Dock.Bottom);
        panel.Children.Add(footer);

        var paging = new StackPanel { Orientation = Orientation.Horizontal };
        paging.Children.Add(Button("上一屏", () => Viewport.ScrollToVerticalOffset(
            Math.Max(0, Viewport.VerticalOffset - Viewport.ViewportHeight))));
        paging.Children.Add(Button("下一屏", () => Viewport.ScrollToVerticalOffset(
            Viewport.VerticalOffset + Viewport.ViewportHeight)));
        DockPanel.SetDock(paging, Dock.Bottom);
        panel.Children.Add(paging);
        Viewport.ScrollChanged += (_, args) =>
        {
            if (args.OriginalSource != Viewport) return;
            paging.Visibility = Route != PageRoute.Calendar && Viewport.ScrollableHeight > 1
                ? Visibility.Visible : Visibility.Collapsed;
            experiences.OnViewportScroll(args);
        };
        var calendarArea = new Grid();
        calendarArea.RowDefinitions.Add(new());
        calendarArea.RowDefinitions.Add(new() { Height = GridLength.Auto });
        calendarArea.Children.Add(Viewport);
        panel.Children.Add(calendarArea);
        return panel;
    }

    internal void SetPageActions(UIElement actions) => pageActions.Content = actions;

    internal void AttachUpdateDot(Button button)
    {
        var label = button.Content switch
        {
            UIElement element => element,
            string text => new TextBlock { Text = text, HorizontalAlignment = button.HorizontalContentAlignment,
                VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis },
            _ => null
        };
        if (label == null) return;
        if (button.Content is string title) System.Windows.Automation.AutomationProperties.SetName(button, title);
        button.Content = null;

        var dot = new Ellipse
        {
            Width = 8, Height = 8, Fill = Brush("#E5484D"),
            Margin = new Thickness(8, 0, 0, 0), VerticalAlignment = VerticalAlignment.Center,
            IsHitTestVisible = false
        };
        var grid = new Grid();
        grid.ColumnDefinitions.Add(new());
        grid.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
        grid.Children.Add(label);
        Grid.SetColumn(dot, 1);
        grid.Children.Add(dot);
        button.HorizontalContentAlignment = HorizontalAlignment.Stretch;
        button.Content = grid;
        void Refresh()
        {
            dot.Visibility = Updates.UpdateAvailable ? Visibility.Visible : Visibility.Hidden;
            System.Windows.Automation.AutomationProperties.SetHelpText(button, Updates.UpdateAvailable ? "有可用更新" : "");
        }
        button.Loaded += (_, _) => { Updates.Changed += Refresh; Refresh(); };
        button.Unloaded += (_, _) => Updates.Changed -= Refresh;
        Refresh();
    }

    Button AddNav(Panel parent, string title, string icon, Action action)
    {
        var button = Button(title, () => Navigate(action));
        button.Tag = title;
        button.Background = Brushes.Transparent;
        button.BorderBrush = Brushes.Transparent;
        button.HorizontalContentAlignment = HorizontalAlignment.Left;
        button.Padding = new(14, 12, 14, 12);
        button.Margin = new(0, 3, 0, 3);
        System.Windows.Automation.AutomationProperties.SetName(button, title);
        var row = new StackPanel { Orientation = Orientation.Horizontal };
        row.Children.Add(new TextBlock
        {
            Text = icon, FontFamily = new("Segoe MDL2 Assets"), FontSize = 17, Width = 30,
            VerticalAlignment = VerticalAlignment.Center
        });
        row.Children.Add(new TextBlock { Text = title });
        button.Content = row;
        nav.Add(button);
        parent.Children.Add(button);
        return button;
    }

    internal void BeginPage(PageRoute route, string? navigation, string title, string description, StackPanel? content = null)
    {
        Route = route;
        pageActions.Content = null;
        if (route == PageRoute.Calendar && Repository.Current is { } calendar)
            ideaBubble.ShowCount(calendar.Ideas.Count(item => item.Status == "pending" && item.ArrangedEventId == null));
        else
            ideaBubble.Visibility = Visibility.Collapsed;
        if (navigation != null)
        {
            foreach (var button in nav)
            {
                bool active = (string)button.Tag == navigation;
                button.Background = active ? Brush("#E9F0FF") : Brushes.Transparent;
                button.Foreground = active ? Brush("#2357CE") : Brush("#52647D");
                button.FontWeight = active ? FontWeights.SemiBold : FontWeights.Normal;
            }
        }
        Viewport.Content = content;
        Viewport.ScrollToTop();
        heading.Text = title;
        subtitle.Text = description;

        if (route == PageRoute.Admin) return;
        var timer = Stopwatch.StartNew();
        var api = Repository.Api;
        string node = route switch
        {
            PageRoute.Calendar or PageRoute.CalendarDay or PageRoute.Today => "calendar",
            PageRoute.Account => "login",
            PageRoute.ScheduleEditor => "schedule_new",
            PageRoute.Plaza => "plaza",
            PageRoute.Experiences => "experiences",
            PageRoute.NoteEditor or PageRoute.ExperienceDetail => "editor",
            PageRoute.NoteExport => "export",
            PageRoute.Interviews => "interviews",
            PageRoute.Resume => "resume_file",
            PageRoute.Ideas => "ideas",
            PageRoute.Settings => "profile",
            _ => "mobile"
        };
        Dispatcher.InvokeAsync(() =>
        {
            if (api == Repository.Api && ReferenceEquals(Viewport.Content, content))
                WindowsDiagnostics.Record(node, "cache_render", timer.Elapsed.TotalMilliseconds, api: api);
        }, DispatcherPriority.Loaded);
    }

    internal void ShowAccount() => account.ShowAccount();

    internal bool PreparingUpdate { get; private set; }

    internal async Task RestartForUpdateAsync(Action apply)
    {
        if (PreparingUpdate || FormDirty || Route != PageRoute.Settings)
            throw new UpdatePreparationException("请保存正在编辑的内容，再回到设置与版本重启。");

        var preparation = WindowsDiagnostics.Measure("windows_update", "update_prepare", Repository.Api);
        PreparingUpdate = true;
        IsEnabled = false;
        try
        {
            try
            {
                using var deadline = new System.Threading.CancellationTokenSource(TimeSpan.FromSeconds(15));
                await experiences.FlushDraftsForUpdateAsync(deadline.Token);
                await Repository.FlushForUpdateAsync(deadline.Token);
                if (!desktop.SavePreferences())
                    throw new UpdatePreparationException("桌面设置尚未保存，请检查磁盘后重试。");
                preparation.Complete();
            }
            catch (OperationCanceledException error)
            {
                preparation.Fail(error);
                throw new UpdatePreparationException("本机数据仍在保存，请稍后重试。");
            }
            catch (Exception error)
            {
                preparation.Fail(error);
                throw;
            }
            apply();
            desktop.ExitForUpdate();
        }
        finally
        {
            PreparingUpdate = false;
            IsEnabled = true;
        }
    }

    internal void Navigate(Action action)
    {
        if (CanLeaveForm()) action();
    }

    internal async void Run(Func<Task> work)
    {
        try { await work(); }
        catch (Exception error) when (WorkspaceRepository.Expected(error))
        {
            WindowsDiagnostics.Record("windows_startup", "app_error", 0, WindowsDiagnostics.FailureStatus(error), error: error);
            Status.Text = WorkspaceRepository.Explain(error);
        }
    }

    void OnRepositoryChanged()
    {
        if (!Dispatcher.CheckAccess())
        {
            Dispatcher.InvokeAsync(OnRepositoryChanged);
            return;
        }

        SendStartupTiming();
        bool isAdmin = Repository.Online && Repository.Api?.Session?.IsAdmin == true;
        adminNav.Visibility = isAdmin ? Visibility.Visible : Visibility.Collapsed;
        if (Route == PageRoute.Admin && !isAdmin)
            BeginPage(PageRoute.Admin, null, "管理员监控", "需要管理员身份并保持在线连接。");

        string queued = Repository.PendingSyncCount > 0 ? $" · 待同步 {Repository.PendingSyncCount} 项" : "";
        Status.Text = Repository.Busy || Repository.SyncBusy ? "正在后台同步，仍可浏览当前页面…" : Repository.Message;
        connectionLabel.Text = Repository.Current == null
            ? "尚未登录" : (Repository.Online ? "账号已连接" : "离线 · 缓存可用") + queued;
        syncButton.Content = Repository.RequiresSignIn ? "重新登录" : "同步";
        profile.UpdateFromRepository();
        desktop.RefreshPortable();
        Run(desktop.CheckRemindersAsync);

        bool backgroundRefresh = Repository.BackgroundRefresh;
        if (FormDirty || backgroundRefresh && (Repository.Busy || !Repository.Online)) return;
        double previousOffset = Viewport.VerticalOffset;
        var previousContent = Viewport.Content;
        switch (Route)
        {
            case PageRoute.Today:
            case PageRoute.Calendar:
            case PageRoute.CalendarDay:
            case PageRoute.Ideas:
                schedule.Refresh(Route, preserveCalendarPosition: backgroundRefresh);
                break;
            case PageRoute.Experiences:
                experiences.ShowExperience();
                break;
            case PageRoute.Interviews:
                interviews.ShowInterviews();
                break;
        }
        if (backgroundRefresh && Viewport.Content is { } refreshedContent && !ReferenceEquals(previousContent, refreshedContent))
        {
            Dispatcher.InvokeAsync(() =>
            {
                if (ReferenceEquals(Viewport.Content, refreshedContent)) Viewport.ScrollToVerticalOffset(previousOffset);
            }, DispatcherPriority.Loaded);
        }
    }
}
