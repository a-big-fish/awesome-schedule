using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;
using Forms = System.Windows.Forms;
using static AwesomeInterview.NativeDemo.WorkspaceControls;
using AwesomeInterview.NativeDemo.Data;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class DesktopIntegration(MainWindow shell, SchedulePages schedule,
    Func<IReadOnlyCollection<System.Drawing.Point>, IReadOnlyDictionary<System.Drawing.Point, Color>>? readBackdrop = null,
    string? preferencesPath = null)
{
    DesktopPreferences preferences = new(PortableStyle: new(FillWindow: true));
    Forms.NotifyIcon? tray;
    Window? portable;
    DockPanel? portableContent;
    NativeWindowPlacement? portablePlacement;
    readonly DispatcherTimer dayTimer = new() { Interval = TimeSpan.FromMinutes(1) };
    static readonly TimeSpan AutomaticSyncInterval = TimeSpan.FromMinutes(5);
    readonly DispatcherTimer automaticSyncTimer = new(DispatcherPriority.Background) { Interval = AutomaticSyncInterval };
    NativeApi? calendarSubscriptionOwner;
    CancellationTokenSource? calendarSubscription;
    DateTime portableDay = AwesomeInterview.NativeDemo.Data.CalendarProjection.Now.Date;
    string? portableAutoPrioritySignature;
    bool exiting;
    string PreferencesPath => preferencesPath ?? AppPaths.DesktopSettings;

    internal void Initialize(Action showSettings)
    {
        try
        {
            if (preferencesPath == null) AppPaths.EnsureSettingsMigrated();
            if (File.Exists(PreferencesPath))
            {
                // Settings written before styles were introduced used the clear-outline defaults.
                using var saved = JsonDocument.Parse(File.ReadAllText(PreferencesPath));
                preferences = PortableAppearancePreset.UpgradeSavedStyle(
                    saved.RootElement.Deserialize<DesktopPreferences>() ?? new());
                if (!saved.RootElement.TryGetProperty(nameof(DesktopPreferences.PortableOpacity), out _))
                    preferences = preferences with { PortableOpacity = 0 };
                if (!saved.RootElement.TryGetProperty(nameof(DesktopPreferences.PortableOverallOpacity), out _))
                    preferences = preferences with { PortableOverallOpacity = 1 };
                if (!saved.RootElement.TryGetProperty(nameof(DesktopPreferences.PortableTextOpacity), out _))
                    preferences = preferences with { PortableTextOpacity = 1 };
                if (!saved.RootElement.TryGetProperty(nameof(DesktopPreferences.PortableBorderOpacity), out _))
                    preferences = preferences with { PortableBorderOpacity = 1 };
            }
            else if (PortableAppearancePreset.TryRead(Path.Combine(EnsurePortableStyleFolder(),
                PortableAppearancePreset.DefaultFile)) is { } style)
            {
                preferences = style.Apply(preferences);
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException or InvalidOperationException)
        {
            WindowsDiagnostics.Record("windows_portable", "local_read", 0, 0, error: error);
            shell.Status.Text = "窗口设置读取失败，使用默认值。";
        }
        shell.Repository.ConfigureOfflineMode(preferences.OfflineMode);
        tray = new Forms.NotifyIcon { Text = "Awesome Schedule",
            Icon = System.Drawing.Icon.ExtractAssociatedIcon(Environment.ProcessPath!), Visible = true };
        tray.MouseUp += (_, e) =>
        {
            if (e.Button == Forms.MouseButtons.Right) shell.Dispatcher.Invoke(() => ShowTrayMenu(showSettings));
        };
        tray.DoubleClick += (_, _) => shell.Dispatcher.Invoke(shell.RestoreMain);
        tray.BalloonTipClicked+=(_,_)=>shell.Dispatcher.Invoke(OpenNotification);
        shell.Closing += (_, args) => {
            if (!exiting && shell.PreparingUpdate) { args.Cancel = true; return; }
            if (!exiting && !shell.CanLeaveForm()) { args.Cancel = true; return; }
            if (!exiting && preferences.CloseToTray) {
                args.Cancel = true;
                if (!preferences.TrayHintShown) {
                    if(!shell.Confirm("关闭到系统托盘","关闭后应用将在系统托盘继续运行。双击托盘图标可重新打开，右键可退出；可在设置中关闭此行为。","知道了","返回"))return;
                    preferences = preferences with { TrayHintShown = true }; SavePreferences();
                }
                shell.Hide();
            }
        };
        shell.Closed += (_, _) => { exiting = true; UpdateCalendarSubscription(); dayTimer.Stop(); automaticSyncTimer.Stop(); portable?.Close(); tray?.Dispose(); System.Windows.Application.Current.Shutdown(); };
        var deadlineRefreshHour = DateTimeOffset.UtcNow.ToUnixTimeSeconds() / 3600;
        shell.Activated += (_, _) =>
        {
            schedule.RefreshDeadlineColors();
            RefreshPortableAutoPriority();
        };
        dayTimer.Tick += (_, _) => {
            if (shell.PreparingUpdate) return;
            if (portableDay != AwesomeInterview.NativeDemo.Data.CalendarProjection.Now.Date) { portableDay = AwesomeInterview.NativeDemo.Data.CalendarProjection.Now.Date; RefreshPortable(); portableAutoPrioritySignature = PortableAutoPrioritySignature(); if (shell.Route == PageRoute.Today && !shell.FormDirty) schedule.ShowTasks(false); }
            if(!shell.Repository.OfflineMode&&!shell.Repository.Busy&&!shell.Repository.SyncBusy&&!shell.Repository.RequiresSignIn&&shell.Repository.HasPendingSync)shell.Run(shell.Repository.SyncNowAsync);
            var hour = DateTimeOffset.UtcNow.ToUnixTimeSeconds() / 3600;
            if (hour != deadlineRefreshHour)
            {
                deadlineRefreshHour = hour;
                schedule.RefreshDeadlineColors();
                RefreshPortableAutoPriority();
            }
            UpdatePortableClock();
            shell.Run(CheckRemindersAsync);
        };
        dayTimer.Start();
        automaticSyncTimer.Tick += (_, _) =>
        {
            var repository = shell.Repository;
            if (exiting || repository.OfflineMode || repository.Current == null || repository.RequiresSignIn)
            {
                automaticSyncTimer.Interval = AutomaticSyncInterval;
                return;
            }
            if (shell.PreparingUpdate || repository.Busy || repository.SyncBusy)
            {
                automaticSyncTimer.Interval = TimeSpan.FromMinutes(1);
                return;
            }
            automaticSyncTimer.Interval = AutomaticSyncInterval;
            shell.Run(repository.SynchronizeInBackgroundAsync);
        };
        automaticSyncTimer.Start();
    }

    internal void UpdateCalendarSubscription()
    {
        var owner = exiting || shell.PreparingUpdate || shell.Repository.OfflineMode ? null : shell.Repository.CalendarSubscriptionApi;
        if (owner == calendarSubscriptionOwner) return;
        calendarSubscription?.Cancel();
        calendarSubscriptionOwner = owner;
        calendarSubscription = null;
        if (owner == null) return;

        var lifetime = new CancellationTokenSource();
        calendarSubscription = lifetime;
        var live = new CalendarLiveSync(shell.Repository, owner, () =>
            portable is { IsVisible: true, WindowState: not WindowState.Minimized } ||
            shell is { IsVisible: true, WindowState: not WindowState.Minimized });
        shell.Run(async () =>
        {
            try { await live.RunAsync(lifetime.Token); }
            finally
            {
                if (calendarSubscription == lifetime)
                {
                    calendarSubscription = null;
                    calendarSubscriptionOwner = null;
                }
                lifetime.Dispose();
            }
        });
    }

    internal void ExitForUpdate()
    {
        exiting = true;
        shell.Close();
    }

    void ShowTrayMenu(Action showSettings)
    {
        var menu = new TrayMenu();
        menu.Add("打开主窗口", shell.RestoreMain);
        menu.Add(portable != null ? "关闭随身日程" : "开启随身日程", TogglePortable);
        menu.Add("恢复随身日程交互", () => SetPortableLocked(false), portableLocked);
        menu.Add("设置", () => { shell.RestoreMain(); showSettings(); });
        menu.AddSeparator();
        menu.Add("退出应用", () =>
        {
            if (!shell.PreparingUpdate && shell.CanLeaveForm()) { exiting = true; shell.Close(); }
        });
        menu.ShowAtCursor(shell);
    }

    internal bool SidebarCollapsed => preferences.SidebarCollapsed;
    internal bool OfflineMode => preferences.OfflineMode;

    internal async Task SetOfflineModeAsync(bool enabled)
    {
        if (enabled == preferences.OfflineMode && enabled == shell.Repository.OfflineMode) return;
        if (enabled && shell.Repository.Current == null)
            throw new ApiFailure(409, "纯离线模式需要先登录一次并缓存本机数据。");
        var previous = preferences;
        preferences = preferences with { OfflineMode = enabled };
        if (!SavePreferences())
        {
            preferences = previous;
            throw new ApiFailure(500, "离线模式设置保存失败，请检查目录权限或磁盘空间。");
        }
        try
        {
            await shell.Repository.SetOfflineModeAsync(enabled);
        }
        catch
        {
            preferences = previous;
            SavePreferences();
            shell.Repository.ConfigureOfflineMode(previous.OfflineMode);
            throw;
        }
        UpdateCalendarSubscription();
        if (!enabled) shell.Updates.Start();
    }

    internal bool SaveSidebarCollapsed(bool collapsed)
    {
        var previous = preferences;
        preferences = preferences with { SidebarCollapsed = collapsed };
        if (SavePreferences()) return true;
        preferences = previous;
        return false;
    }

    internal bool SavePreferences()
    {
        try {
            Directory.CreateDirectory(Path.GetDirectoryName(PreferencesPath)!);
            File.WriteAllText(PreferencesPath + ".tmp", JsonSerializer.Serialize(preferences));
            File.Move(PreferencesPath + ".tmp", PreferencesPath, true); return true;
        } catch (Exception error) {
            WindowsDiagnostics.Record("windows_portable", "local_write", 0, 0, shell.Repository.Api, error);
            shell.Status.Text = "设置保存失败，请检查目录权限或磁盘空间。";
            return false;
        }
    }

    void ToggleTask(PortableTask task)
    {
        if (shell.PreparingUpdate) return;
        shell.Run(()=>shell.Repository.CompleteEventQueuedAsync(task.Event));
    }

    void ShowTaskDetail(PortableTask task)
    {
        portableDetailOpen = true;
        try { schedule.ShowEventDetail(task.Event, portable); }
        finally
        {
            portableDetailOpen = false;
            RestartPortableIdleTimer();
        }
    }

    internal void ShowPortable()
    {
        if (portable is { IsVisible: true } window)
        {
            if (window.WindowState == WindowState.Minimized) window.WindowState = WindowState.Normal;
            window.Activate();
            return;
        }
        TogglePortable();
    }

    void TogglePortable()
    {
        if (portable != null) { portable.Close(); return; }
        var presentation = WindowsDiagnostics.Measure("windows_portable", "portable_open", shell.Repository.Api);
        portableContent = new DockPanel { Margin = new Thickness(8, 4, 8, 8) };
        portable = new Window
        {
            Title = "随身日程", Width = 620, Height = 540, MinWidth = 420, MinHeight = 320,
            WindowStyle = WindowStyle.None, AllowsTransparency = true, ResizeMode = ResizeMode.CanResize,
            ShowInTaskbar = false, Background = Brush("#01FFFFFF"), FontFamily = shell.FontFamily, FontSize = 12,
            UseLayoutRounding = true, SnapsToDevicePixels = true
        };
        portablePlacement = new NativeWindowPlacement(portable, () => !PortablePassThrough);

        var dock = new DockPanel();
        dock.Children.Add(BuildPortableHeader());
        portableAppearancePanel = BuildPortableAppearancePanel();
        DockPanel.SetDock(portableAppearancePanel, Dock.Top);
        dock.Children.Add(portableAppearancePanel);
        dock.Children.Add(portableContent);
        var overlay = CreatePortableHoverCueLayer();
        var surface = new Grid();
        surface.Children.Add(dock);
        surface.Children.Add(overlay);
        portableSurface = new Border
        {
            CornerRadius = new(14), BorderThickness = new(1), BorderBrush = Brush("#CCD6E7"), Child = surface
        };
        portable.PreviewMouseMove += (sender, e) =>
        {
            if (!portableHoverActive || sender is not Window window) return;
            var screenPoint = overlay.PointToScreen(e.GetPosition(overlay));
            var point = new ScreenPoint { X = (int)Math.Round(screenPoint.X), Y = (int)Math.Round(screenPoint.Y) };
            EvaluatePortableHover(new WindowInteropHelper(window).Handle, point, Environment.TickCount64);
        };
        portable.Content = portableSurface;
        portableSurface.SizeChanged += (_, _) => PositionPortableUnlock();
        AttachPortableFocusReset(portable);
        AttachPortableContrast(portable);
        AttachPortableIdleLock(portable);
        UpdatePortableTools();
        ApplyPortableAppearance();
        TextOptions.SetTextFormattingMode(portable, TextFormattingMode.Display);
        portable.PreviewKeyDown += (_, e) => { if (PortablePassThrough) e.Handled = true; };
        portable.LocationChanged += (_, _) => PositionPortableUnlock();
        portable.SizeChanged += (_, _) => PositionPortableUnlock();
        portable.Closing += (_, _) =>
        {
            ClosePortableAppearance();
            StopPortableContrast();
        };
        portable.Closed += (_, _) =>
        {
            StopPortableInput();
            StopPortableFocusReset();
            StopPortableIdleTimer();
            portableHoverActive = false;
            portableHoverCue = null;
            portableHoverCueLayer = null;
            portableUnlock?.Close();
            portableUnlock = null;
            portableAppearancePanel = null;
            portableHeader = null;
            portableToolbarButtons.Clear();
            portableLockTool = null;
            portablePinTool = null;
            portableAddButton = null;
            portable = null;
            portablePlacement = null;
            portableContent = null;
            portableSurface = null;
            portableNowLine = null;
            portableClock = null;
            ClearPortableTimelineGuides();
            portableTaskScroll = null;
            portableTimelineScroll = null;
            portableLocked = false;
            portableAutoPrioritySignature = null;
            ResetPortableView();
        };
        RefreshPortable();
        portableAutoPrioritySignature = PortableAutoPrioritySignature();
        portable.Activated += (_, _) => RefreshPortableAutoPriority();
        portable.ContentRendered += OnRendered;
        portable.Show();

        void OnRendered(object? sender, EventArgs args)
        {
            if (sender is Window window) window.ContentRendered -= OnRendered;
            presentation.Complete();
        }
    }

    Border BuildPortableHeader()
    {
        var controls = new DockPanel();
        portableLockTool = PortableTool("鼠标穿透", () => SetPortableLocked(!portableLocked));
        portablePinTool = PortableTool("置顶", TogglePortableTopmost);
        var tools = new StackPanel { Orientation = Orientation.Horizontal };
        tools.Children.Add(portableLockTool);
        tools.Children.Add(portablePinTool);
        tools.Children.Add(PortableTool("外观", TogglePortableAppearance));
        tools.Children.Add(PortableTool("关闭", () => portable?.Close()));
        var glassStrip = new PortableGlassStrip(tools);
        DockPanel.SetDock(glassStrip, Dock.Right);
        controls.Children.Add(glassStrip);

        var title = PortableLabel("随身日程", 13);
        title.FontWeight = FontWeights.SemiBold;
        title.VerticalAlignment = VerticalAlignment.Center;
        title.ToolTip = "拖动移动，双击铺满或还原";
        controls.Children.Add(title);
        var header = new Border { Padding = new(10, 6, 8, 6), CornerRadius = new(13, 13, 0, 0), Child = controls };
        // ButtonBase handles its own mouse down. This handler covers the label, gaps and padding.
        Point? dragOrigin = null;
        header.MouseLeftButtonDown += (_, e) =>
        {
            if (portable is not { IsVisible: true } window || PortablePassThrough ||
                e.ButtonState != System.Windows.Input.MouseButtonState.Pressed) return;
            e.Handled = true;
            if (e.ClickCount == 2) { portablePlacement?.TogglePortableFill(); return; }
            if (header.CaptureMouse()) dragOrigin = e.GetPosition(window);
        };
        header.MouseMove += (_, e) =>
        {
            if (dragOrigin is not { } origin || portable is not { IsVisible: true } window ||
                PortablePassThrough || e.LeftButton != System.Windows.Input.MouseButtonState.Pressed) return;
            var pointer = e.GetPosition(window);
            if (Math.Abs(pointer.X - origin.X) < SystemParameters.MinimumHorizontalDragDistance &&
                Math.Abs(pointer.Y - origin.Y) < SystemParameters.MinimumVerticalDragDistance) return;

            header.ReleaseMouseCapture();
            portablePlacement?.RestorePortableForDrag(window.PointToScreen(pointer));
            window.DragMove();
        };
        header.MouseLeftButtonUp += (_, _) => { if (header.IsMouseCaptured) header.ReleaseMouseCapture(); };
        header.LostMouseCapture += (_, _) => dragOrigin = null;
        header.SizeChanged += (_, _) => PositionPortableUnlock();
        DockPanel.SetDock(header, Dock.Top);
        portableHeader = header;
        return header;
    }

    internal void AddSettings(StackPanel body)
    {
        body.Children.Add(Text("桌面行为", 19, margin: new(0, 0, 0, 20)));
        var keep = new CheckBox
        {
            Content = "关闭窗口后保留在系统托盘",
            IsChecked = preferences.CloseToTray,
            Margin = new(0, 8, 0, 18)
        };
        body.Children.Add(keep);
        var feedback = Text("", 13);
        body.Children.Add(feedback);
        var save = Button("保存", () =>
        {
            var previous = preferences;
            preferences = preferences with { CloseToTray = keep.IsChecked == true };
            if (SavePreferences()) feedback.Text = "已保存";
            else
            {
                preferences = previous;
                feedback.Text = "保存失败";
            }
        });
        save.HorizontalAlignment = HorizontalAlignment.Left;
        body.Children.Add(save);
        body.Children.Add(Button("开启 / 关闭随身日程", TogglePortable));
        body.Children.Add(Button("发送测试提醒", ShowTestReminder));
        AddPortablePreferences(body);
    }

    string PortableAutoPrioritySignature()
    {
        var today = CalendarProjection.Now.Date;
        var visible = schedule.EventsFor(today)
            .Where(item => item.CancelledAt == null && (portableShowCompleted || item.CompletedAt == null));
        return CalendarAutoPriority.Signature(visible, DateTimeOffset.UtcNow);
    }

    // The portable timeline sorts overlapping cards by effective priority too, so the
    // hourly tick and foreground activation refresh it when a deadline threshold is crossed.
    void RefreshPortableAutoPriority()
    {
        if (portableContent == null) return;
        var signature = PortableAutoPrioritySignature();
        if (signature == portableAutoPrioritySignature) return;
        portableAutoPrioritySignature = signature;
        if (portableScene != PortableSceneKinds.Timeline) return;
        portableRenderedPresentation = null;
        RefreshPortable();
    }

}
