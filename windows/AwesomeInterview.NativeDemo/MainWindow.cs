using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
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
    Button signInAgain = null!;
    readonly WorkspaceProfile profile;
    readonly AccountPage account;
    readonly IdeaBubble ideaBubble;
    readonly AdminPage admin;
    readonly SchedulePages schedule;
    readonly ExperienceWorkspace experiences;
    readonly BaguWorkspace bagu;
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

    internal readonly Border EventPanel = new() {
        Visibility = Visibility.Collapsed, HorizontalAlignment = HorizontalAlignment.Right,
        Background = Brushes.White, BorderBrush = Brush("#DFE6F0"), BorderThickness = new(1,0,0,0)
    };
    internal void HideEventPanel()
    {
        EventPanel.Visibility = Visibility.Collapsed;
        EventPanel.Child = null;
    }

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
        ideaBubble = new IdeaBubble(
            () => Navigate(() => schedule.ShowIdeas()),
            item => Navigate(() => schedule.EditIdea(item)),
            item => Navigate(() => schedule.ShowEditor(null, item)),
            () => Navigate(() => schedule.EditIdea(null)));
        account = new AccountPage(this, () => schedule.ShowTasks(false));
        admin = new AdminPage(this);
        experiences = new ExperienceWorkspace(this, timePicker);
        bagu = new BaguWorkspace(this);
        interviews = new InterviewWorkspace(this, schedule, experiences);
        desktop = new DesktopIntegration(this, schedule);
        Updates = new UpdateCoordinator(action => { Dispatcher.InvokeAsync(action); }, sessionApi: () => Repository.Api);
        settings = new SettingsPage(this, profile, desktop, Updates, () => schedule.ShowTasks(false));

        var shell = new Grid { ClipToBounds = true };
        shell.ColumnDefinitions.Add(sidebarColumn);
        shell.ColumnDefinitions.Add(new());
        shell.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
        void PlacePanel()
        {
            var available = shell.ActualWidth - sidebarColumn.ActualWidth;
            Grid.SetColumn(EventPanel, available >= 1000 ? 2 : 1);
            EventPanel.Width = Math.Clamp(available * .29, 344, 402);
        }
        shell.SizeChanged += (_, _) => PlacePanel();
        EventPanel.IsVisibleChanged += (_, _) => PlacePanel();
        Panel.SetZIndex(EventPanel, 32);
        shell.Children.Add(EventPanel);
        KeyDown += (_, e) => {
            if (e.Key != System.Windows.Input.Key.Escape || EventPanel.Child == null) return;
            HideEventPanel();
            e.Handled = true;
        };
        var links = new StackPanel();
        var sidebar = BuildSidebar(links);
        sidebar.SizeChanged += (_, _) => PlacePanel();
        shell.Children.Add(sidebar);
        AddNav(links, "今日待办", "\uE8FD", () => schedule.ShowTasks(false));
        AddNav(links, "日历与日程", "\uE787", schedule.ShowCalendar);
        AddNav(links, "添加日程", "\uE710", schedule.ShowAdd);
        AddNav(links, "我的面试", "\uE8D4", interviews.ShowInterviewHome);
        AddNav(links, "面经广场", "\uE774", experiences.ShowPlaza);
        AddNav(links, "八股广场", "\uE8F1", bagu.ShowBagu);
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
        var ideaLayer = new FloatingIdeaLayer(ideaBubble);
        Grid.SetColumnSpan(ideaLayer, 2);
        Panel.SetZIndex(ideaLayer, 30);
        shell.Children.Add(ideaLayer);

        var overlapText = new TextBlock { Foreground = Brushes.White, TextWrapping = TextWrapping.Wrap,
            TextTrimming = TextTrimming.CharacterEllipsis, MaxHeight = 64, FontSize = 14 };
        var notice = new Border { Child = overlapText, Background = Brush("#253958"), CornerRadius = new(10),
            Padding = new(16, 10, 16, 10), Margin = new(16, 0, 16, 56), MaxWidth = 460,
            HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Bottom,
            Visibility = Visibility.Collapsed, IsHitTestVisible = false };
        Grid.SetColumn(notice, 1);
        Panel.SetZIndex(notice, 31);
        shell.Children.Add(notice);
        var dismiss = new DispatcherTimer { Interval = TimeSpan.FromSeconds(4) };
        NativeApi? noticeSession = null;
        void HideNotice()
        {
            dismiss.Stop();
            noticeSession = null;
            overlapText.Text = "";
            notice.Visibility = Visibility.Collapsed;
        }
        dismiss.Tick += (_, _) => HideNotice();
        void ShowNotice(string message)
        {
            var session = Repository.Api;
            Dispatcher.InvokeAsync(() => {
                if (!IsVisible || session != Repository.Api) return;
                dismiss.Stop();
                noticeSession = session;
                overlapText.Text = message;
                notice.Visibility = Visibility.Visible;
                dismiss.Start();
            });
        }
        void CheckNoticeSession()
        {
            if (!Dispatcher.CheckAccess()) { Dispatcher.InvokeAsync(CheckNoticeSession); return; }
            if (noticeSession != null && noticeSession != Repository.Api) HideNotice();
        }
        Repository.Changed += CheckNoticeSession;
        Repository.EditOverlapSaved += ShowNotice;
        desktop.Initialize(settings.ShowSettings);
        SetSidebarCollapsed(desktop.SidebarCollapsed);
        Repository.Changed += OnRepositoryChanged;
        Closed += (_, _) =>
        {
            Repository.Changed -= OnRepositoryChanged;
            Repository.Changed -= CheckNoticeSession;
            Repository.EditOverlapSaved -= ShowNotice;
            HideNotice();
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
        signInAgain = Button("重新登录", () => Navigate(ShowAccount));
        signInAgain.Visibility = Visibility.Collapsed;
        DockPanel.SetDock(signInAgain, Dock.Right);
        footer.Children.Add(signInAgain);
        footer.Children.Add(Status);
        DockPanel.SetDock(footer, Dock.Bottom);
        panel.Children.Add(footer);

        Viewport.ScrollChanged += (_, args) =>
        {
            if (args.OriginalSource != Viewport) return;
            experiences.OnViewportScroll(args);
        };
        panel.Children.Add(Viewport);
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

    internal void BeginPage(PageRoute route, string? navigation, string title, string description,
        FrameworkElement? content = null, bool fillViewport = false)
    {
        if (Route != route) HideEventPanel();
        Route = route;
        pageActions.Content = null;
        if (route == PageRoute.Calendar && Repository.Current is { } calendar)
            ideaBubble.ShowIdeas(calendar.Ideas.Where(item => item.Status == "pending" && item.ArrangedEventId == null).ToList());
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
                AutomationProperties.SetItemStatus(button, active ? "当前页面" : "");
            }
        }
        Viewport.VerticalScrollBarVisibility = fillViewport ? ScrollBarVisibility.Disabled : ScrollBarVisibility.Hidden;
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

    // The account is no longer a separate page: the sidebar avatar and every
    // "sign in" prompt land on the settings page's first category.
    internal void ShowAccount() => settings.ShowSettings("账号");

    internal bool PreparingUpdate { get; private set; }

    internal async Task RestartForUpdateAsync(Action apply)
    {
        if (PreparingUpdate || FormDirty || Route != PageRoute.Settings)
            throw new UpdatePreparationException("请保存正在编辑的内容，再回到设置与版本重启。");

        var preparation = WindowsDiagnostics.Measure("windows_update", "update_prepare", Repository.Api);
        PreparingUpdate = true;
        desktop.UpdateCalendarSubscription();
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
            desktop.UpdateCalendarSubscription();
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
        desktop.UpdateCalendarSubscription();
        bool isAdmin = Repository.Online && Repository.Api?.Session?.IsAdmin == true;
        adminNav.Visibility = isAdmin ? Visibility.Visible : Visibility.Collapsed;
        if (Route == PageRoute.Admin && !isAdmin)
            BeginPage(PageRoute.Admin, null, "管理员监控", "需要管理员身份并保持在线连接。");

        string queued = Repository.PendingSyncCount > 0 ? $" · 待同步 {Repository.PendingSyncCount} 项" : "";
        Status.Text = Repository.Busy || Repository.SyncBusy ? "正在后台同步，仍可浏览当前页面…" : Repository.Message;
        connectionLabel.Text = Repository.OfflineMode
            ? "纯离线模式 · 本机缓存" + queued
            : Repository.Current == null
                ? "尚未登录" : (Repository.Online ? "账号已连接" : "离线 · 缓存可用") + queued;
        signInAgain.Visibility = Repository.RequiresSignIn ? Visibility.Visible : Visibility.Collapsed;
        UpdateSidebarAccountStatus();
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
            case PageRoute.Bagu:
                bagu.OnAccountChanged();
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
