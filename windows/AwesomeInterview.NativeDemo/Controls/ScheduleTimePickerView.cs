using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Shapes;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

// The picker is a resizable two-panel dialog: date/time on the left, the selected day's
// schedule and free/busy preview on the right. The right panel is fully interactive:
// the timeline picks a time by click or drag, event blocks and list rows jump to that
// event's start (or end), and the conflict filter narrows both views. The left calendar
// and time boxes stay available, so a time can still be typed without touching the preview.
internal sealed class ScheduleTimePickerView
{
    const double MinWindowWidth = 900;
    const double MinWindowHeight = 600;
    const double DefaultWindowWidth = 1320;
    const double DefaultWindowHeight = 920;
    const double TimelineLabelWidth = 40;
    const double MinHourHeight = 34;
    const double MinBlockHeight = 22;
    const double FallbackTimelineHeight = 260;
    const double FallbackTimelineWidth = 420;
    const int TimelineSnapMinutes = ScheduleAvailability.TimelineSnapMinutes;

    readonly WorkspaceProfile accountProfile;
    readonly IReadOnlyList<EventData> events;
    readonly Window owner;
    readonly bool end;
    readonly string timezone;
    readonly bool timeOnly;
    readonly DateTime fixedDate;
    readonly Style? buttonBase;
    readonly Style cellStyle;
    readonly Style rowStyle;
    readonly Style rowConflictStyle;

    DateTime selectedDate;
    DateTime month;
    bool precise;
    bool filterConflicts;
    bool ready;
    bool dateOnlyMode;
    bool suppressing;
    bool timelineDragging;
    bool bandDragging;
    bool bandDragTop;
    bool bandBodyDragging;
    TimeSpan bandDragOffset;

    IReadOnlyList<ScheduleDaySlot> currentSlots = Array.Empty<ScheduleDaySlot>();
    DateTime windowStart;
    DateTime windowEnd;
    DateTime? bandStart;
    DateTime? bandEnd;
    double timelineStartHour;
    double timelineEndHour;
    double timelineHourHeight;
    double timelineWidth;
    double hoverY = double.NaN;

    Border? hoverLine;
    Border? hoverPill;

    readonly Window window;
    Window placementOwner;
    readonly TextBlock subtitle;
    readonly TextBlock dateLabel;
    readonly TextBlock rightDate;
    readonly UniformGrid tabs = new() { Columns = 2 };
    readonly Button? dateOnlyTab;
    readonly Button? specifiedTab;
    readonly Border calendarCard;
    readonly Border timeCard;
    readonly TextBlock dateOnlyHint;
    readonly TextBlock repeatHint;
    readonly TextBlock selectionSummary;
    readonly TextBlock selectionHint;
    readonly TextBlock monthLabel = Text("", 15);
    readonly Button previousMonth;
    readonly Button nextMonth;
    readonly UniformGrid cells = new() { Columns = 7 };
    readonly ComboBox hours;
    readonly ComboBox minutes;
    readonly Border availabilityPill;
    readonly Ellipse availabilityDot;
    readonly TextBlock availabilityText;
    readonly TextBlock availabilitySummary;
    readonly CheckBox conflictFilter;
    readonly Border timelineHost;
    readonly ScrollViewer timelineScroll;
    readonly Grid timelineGrid;
    readonly Border timelineSurface;
    readonly Canvas timelineLabels = new();
    readonly Canvas timelineBlocks = new();
    readonly Canvas bandHandles = new() { ClipToBounds = true };
    Border? bandTopHandle;
    Border? bandBottomHandle;
    readonly Border bandBorder;
    readonly Border bandStartLabel;
    readonly Border bandEndLabel;
    readonly TextBlock bandStartLabelText;
    readonly TextBlock bandEndLabelText;
    readonly ScrollViewer listScroll;
    readonly StackPanel eventList = new();
    readonly TextBlock emptyEvents = Text("当天暂无日程", 12, "#8492A6");
    readonly Button confirm;

    internal Window Window => window;
    internal ScheduleTimeChoice? Result { get; private set; }
    internal bool Modal { get; private set; }

    internal ScheduleTimePickerView(Window owner, WorkspaceProfile accountProfile, IReadOnlyList<EventData> events,
        string caption, DateTime initial, bool end, string timezone, bool preciseInitially, bool timeOnly, DateTime? fixedDate)
    {
        this.accountProfile = accountProfile;
        this.events = events;
        this.owner = owner;
        this.end = end;
        this.timezone = timezone;
        this.timeOnly = timeOnly;
        this.fixedDate = (fixedDate ?? initial).Date;
        selectedDate = this.fixedDate;
        month = new DateTime(selectedDate.Year, selectedDate.Month, 1);
        precise = timeOnly || preciseInitially;

        buttonBase = Application.Current?.TryFindResource(typeof(Button)) as Style;
        cellStyle = CellStyle();
        rowStyle = RowStyle(false);
        rowConflictStyle = RowStyle(true);

        // The dialog opens larger than before and can be resized or maximized, so the
        // preview is never squeezed into a narrow column. The default is capped to the
        // work area of the monitor that owns the editor, not always the primary monitor,
        // so a dual-screen setup opens the picker on the same screen as the form. It is
        // anchored to the top of that work area instead of the owner's centre, so the
        // title bar and the top of the dialog are never pushed off-screen or hidden.
        placementOwner = owner;
        window = new Window
        {
            Title = caption,
            Owner = owner,
            WindowStartupLocation = WindowStartupLocation.Manual,
            ResizeMode = ResizeMode.CanResizeWithGrip,
            ShowInTaskbar = false,
            Background = Brush("#F6F8FC"),
            FontFamily = owner.FontFamily,
            UseLayoutRounding = true,
            SnapsToDevicePixels = true
        };
        FitToOwner(owner);
        // WPF's Left/Top are DIPs relative to the primary monitor, which is ambiguous on
        // mixed-DPI dual screens. Once the handle exists, place the window in physical
        // pixels on the owner's monitor so the title bar is always fully visible there.
        window.SourceInitialized += (_, _) => PlaceOnOwnerMonitor();

        var header = new StackPanel { Margin = new Thickness(0, 0, 0, 12) };
        var title = Text(caption, 20);
        title.FontWeight = FontWeights.SemiBold;
        header.Children.Add(title);
        subtitle = Text("", 12, "#64748B", new Thickness(0, 3, 0, 0));
        header.Children.Add(subtitle);

        // Left panel: mode tabs, calendar and time inputs. It scrolls on its own when the
        // window is short instead of stretching the dialog past the screen.
        var left = new StackPanel();
        if (!timeOnly)
        {
            dateOnlyTab = TabButton("只选日期", () => SetMode(false));
            specifiedTab = TabButton("指定时间", () => SetMode(true));
            tabs.Children.Add(dateOnlyTab);
            tabs.Children.Add(specifiedTab);
            left.Children.Add(new Border
            {
                Background = Brush("#EDF2FA"), CornerRadius = new(10), Padding = new Thickness(3),
                Margin = new Thickness(0, 0, 0, 10), Child = tabs
            });
        }
        dateLabel = Text("", 15);
        dateLabel.FontWeight = FontWeights.SemiBold;
        dateLabel.Margin = new Thickness(0, 0, 0, 8);
        left.Children.Add(dateLabel);

        var calendar = new StackPanel();
        var monthBar = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
        monthLabel.FontWeight = FontWeights.SemiBold;
        monthLabel.HorizontalAlignment = HorizontalAlignment.Center;
        monthLabel.VerticalAlignment = VerticalAlignment.Center;
        previousMonth = ArrowButton("\uE76B", "上个月", () => MoveMonth(-1));
        nextMonth = ArrowButton("\uE76C", "下个月", () => MoveMonth(1));
        DockPanel.SetDock(previousMonth, Dock.Left);
        DockPanel.SetDock(nextMonth, Dock.Right);
        monthBar.Children.Add(previousMonth);
        monthBar.Children.Add(nextMonth);
        monthBar.Children.Add(monthLabel);
        calendar.Children.Add(monthBar);
        var weekdays = new UniformGrid { Columns = 7, Margin = new Thickness(0, 0, 0, 4) };
        foreach (var name in new[] { "一", "二", "三", "四", "五", "六", "日" })
        {
            var day = Text(name, 11, "#7A8AA0");
            day.HorizontalAlignment = HorizontalAlignment.Center;
            weekdays.Children.Add(day);
        }
        calendar.Children.Add(weekdays);
        calendar.Children.Add(cells);
        calendarCard = Card(calendar, new Thickness(12, 8, 12, 10));
        calendarCard.Margin = new Thickness(0, 0, 0, 10);
        left.Children.Add(calendarCard);

        var timeStack = new StackPanel();
        timeStack.Children.Add(Text("时间", 12, "#64748B", new Thickness(0, 0, 0, 6)));
        var timeRow = new StackPanel { Orientation = Orientation.Horizontal };
        hours = TimeBox(Enumerable.Range(0, 24).Select(x => x.ToString("00")), initial.Hour);
        minutes = TimeBox(Enumerable.Range(0, 60).Select(x => x.ToString("00")), initial.Minute);
        AutomationProperties.SetName(hours, "小时");
        AutomationProperties.SetName(minutes, "分钟");
        timeRow.Children.Add(hours);
        var colon = Text(":", 20, "#52647D", new Thickness(6, 0, 6, 0));
        colon.VerticalAlignment = VerticalAlignment.Center;
        timeRow.Children.Add(colon);
        timeRow.Children.Add(minutes);
        timeStack.Children.Add(timeRow);
        timeStack.Children.Add(Text("24 小时制", 11, "#8492A6", new Thickness(0, 6, 0, 0)));
        timeCard = Card(timeStack, new Thickness(12, 10, 12, 12));
        left.Children.Add(timeCard);

        dateOnlyHint = Text($"只选日期时使用默认时刻 {accountProfile.WorkTime(false):hh\\:mm}–{accountProfile.WorkTime(true):hh\\:mm}，可在设置中修改。",
            12, "#64748B", new Thickness(0, 8, 0, 0));
        repeatHint = Text("重复任务只在系列开始日选择时间，开始与结束日期固定为同一天。",
            12, "#64748B", new Thickness(0, 8, 0, 0));
        left.Children.Add(dateOnlyHint);
        left.Children.Add(repeatHint);

        // The selection summary sits at the bottom of the left card, outside the calendar's
        // scroll area, so what the confirm button will write stays visible at any height.
        var summaryStack = new StackPanel();
        selectionSummary = Text("", 13);
        selectionSummary.FontWeight = FontWeights.SemiBold;
        summaryStack.Children.Add(selectionSummary);
        selectionHint = Text("", 12, "#64748B", new Thickness(0, 3, 0, 0));
        summaryStack.Children.Add(selectionHint);
        var summaryBox = new Border
        {
            Background = Brush("#F4F8FF"), BorderBrush = Brush("#E1EBFB"), BorderThickness = new Thickness(1),
            CornerRadius = new(8), Padding = new Thickness(12, 10, 12, 10), Margin = new Thickness(0, 12, 0, 0),
            Child = summaryStack
        };
        var leftPanel = new DockPanel();
        DockPanel.SetDock(summaryBox, Dock.Bottom);
        leftPanel.Children.Add(summaryBox);
        leftPanel.Children.Add(new ScrollViewer
        {
            Content = left, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, CanContentScroll = false, Focusable = false
        });

        var leftCard = Card(leftPanel, new Thickness(14));
        if (timeOnly) leftCard.VerticalAlignment = VerticalAlignment.Top;

        // Right panel: the selected day's schedule and free/busy preview. It fills the window
        // height: the timeline and the event list share the remaining space and scroll on
        // their own, so neither is squeezed at the default or the minimum size.
        var right = new Grid();
        right.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        right.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        right.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        right.RowDefinitions.Add(new RowDefinition { Height = new GridLength(0.58, GridUnitType.Star), MinHeight = 170 });
        right.RowDefinitions.Add(new RowDefinition { Height = new GridLength(0.42, GridUnitType.Star), MinHeight = 120 });

        var rightHeader = new DockPanel { Margin = new Thickness(0, 0, 0, 4) };
        var rightTitle = Text("日程与空闲", 15);
        rightTitle.FontWeight = FontWeights.SemiBold;
        rightHeader.Children.Add(rightTitle);
        rightDate = Text("", 12, "#64748B");
        rightDate.HorizontalAlignment = HorizontalAlignment.Right;
        rightDate.VerticalAlignment = VerticalAlignment.Center;
        rightHeader.Children.Add(rightDate);
        right.Children.Add(rightHeader);

        availabilityDot = new Ellipse { Width = 8, Height = 8, Margin = new Thickness(0, 0, 6, 0), VerticalAlignment = VerticalAlignment.Center };
        availabilityText = Text("", 12);
        var pillRow = new StackPanel { Orientation = Orientation.Horizontal };
        pillRow.Children.Add(availabilityDot);
        pillRow.Children.Add(availabilityText);
        availabilityPill = new Border
        {
            CornerRadius = new(10), Padding = new Thickness(9, 5, 10, 5), Margin = new Thickness(0, 0, 10, 0),
            HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center, Child = pillRow
        };
        var status = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
        DockPanel.SetDock(availabilityPill, Dock.Left);
        status.Children.Add(availabilityPill);
        availabilitySummary = Text("", 12, "#64748B");
        availabilitySummary.VerticalAlignment = VerticalAlignment.Center;
        status.Children.Add(availabilitySummary);
        Grid.SetRow(status, 1);
        right.Children.Add(status);

        conflictFilter = new CheckBox
        {
            Content = "仅显示冲突日程", FontSize = 12, Margin = new Thickness(0, 0, 0, 8),
            Foreground = Brush("#52647D"), VerticalAlignment = VerticalAlignment.Center
        };
        AutomationProperties.SetName(conflictFilter, "仅显示冲突日程");
        conflictFilter.Click += (_, _) => { filterConflicts = conflictFilter.IsChecked == true; RefreshAvailability(); };
        Grid.SetRow(conflictFilter, 2);
        right.Children.Add(conflictFilter);

        // Timeline: a transparent surface behind the blocks takes click and drag picks;
        // the blocks stay ordinary buttons so Tab/Enter/Space work without extra code.
        timelineLabels.IsHitTestVisible = false;
        timelineLabels.Width = TimelineLabelWidth;
        timelineBlocks.ClipToBounds = true;
        bandHandles.ClipToBounds = true;
        // The band is created once and only repositioned on rebuilds, so a body drag keeps
        // its mouse capture while the timeline refreshes. The labels sit above the band and
        // below the edge handles; the handles stay the topmost hit targets.
        bandBorder = new Border
        {
            Background = Brush("#1F285DDD"), BorderBrush = Brush("#285DDD"), BorderThickness = new Thickness(1),
            CornerRadius = new(4), IsHitTestVisible = true, Cursor = Cursors.SizeAll,
            ToolTip = "拖动移动整个时间带"
        };
        AutomationProperties.SetName(bandBorder, "拖动移动整个时间带");
        bandBorder.MouseLeftButtonDown += OnBandBodyDown;
        bandBorder.MouseMove += OnBandBodyMove;
        bandBorder.MouseLeftButtonUp += OnBandBodyUp;
        bandBorder.LostMouseCapture += (_, _) => { bandDragging = false; bandBodyDragging = false; };
        var startLabel = BandLabel();
        bandStartLabel = startLabel.Pill;
        bandStartLabelText = startLabel.Text;
        var endLabel = BandLabel();
        bandEndLabel = endLabel.Pill;
        bandEndLabelText = endLabel.Text;
        bandTopHandle = BandHandle("拖动调整开始时间");
        bandBottomHandle = BandHandle("拖动调整结束时间");
        bandHandles.Children.Add(bandBorder);
        bandHandles.Children.Add(bandStartLabel);
        bandHandles.Children.Add(bandEndLabel);
        bandHandles.Children.Add(bandTopHandle);
        bandHandles.Children.Add(bandBottomHandle);
        timelineSurface = new Border { Background = Brushes.Transparent, Cursor = Cursors.Hand };
        AutomationProperties.SetName(timelineSurface, "日程时间线");
        timelineSurface.MouseLeftButtonDown += OnTimelineDown;
        timelineSurface.MouseLeftButtonUp += OnTimelineUp;
        timelineSurface.LostMouseCapture += (_, _) => timelineDragging = false;
        timelineGrid = new Grid();
        timelineGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(TimelineLabelWidth) });
        timelineGrid.ColumnDefinitions.Add(new ColumnDefinition());
        Grid.SetColumn(timelineLabels, 0);
        Grid.SetColumn(timelineSurface, 1);
        Grid.SetColumn(timelineBlocks, 1);
        Grid.SetColumn(bandHandles, 1);
        timelineGrid.Children.Add(timelineLabels);
        timelineGrid.Children.Add(timelineSurface);
        timelineGrid.Children.Add(timelineBlocks);
        // The band layer sits above the blocks and the transparent surface. It holds the
        // selected band first, then its start/end labels, then the two edge handles, so the
        // band is always visible over overlapping events while its edges stay grabbable.
        timelineGrid.Children.Add(bandHandles);
        timelineGrid.MouseMove += OnTimelineMove;
        timelineGrid.MouseLeave += OnTimelineLeave;
        timelineScroll = new ScrollViewer
        {
            Content = timelineGrid, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, CanContentScroll = false, Focusable = false
        };
        timelineScroll.SizeChanged += (_, _) => { if (ready) RefreshTimeline(); };
        timelineScroll.ScrollChanged += (_, e) => { if (ready && Math.Abs(e.ViewportWidthChange) > 0.5) RefreshTimeline(); };
        timelineHost = new Border
        {
            Background = Brush("#F8FAFD"), BorderBrush = Brush("#E9EEF6"), BorderThickness = new Thickness(1),
            CornerRadius = new(8), Padding = new Thickness(8), Margin = new Thickness(0, 0, 0, 8), Child = timelineScroll
        };
        Grid.SetRow(timelineHost, 3);
        right.Children.Add(timelineHost);

        listScroll = new ScrollViewer
        {
            Content = eventList, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, CanContentScroll = false,
            Focusable = false, Padding = new Thickness(0, 0, 4, 0)
        };
        AutomationProperties.SetName(listScroll, "当天日程列表");
        var listArea = new Grid();
        listArea.Children.Add(listScroll);
        emptyEvents.HorizontalAlignment = HorizontalAlignment.Center;
        emptyEvents.VerticalAlignment = VerticalAlignment.Top;
        emptyEvents.Margin = new Thickness(0, 12, 0, 0);
        listArea.Children.Add(emptyEvents);
        Grid.SetRow(listArea, 4);
        right.Children.Add(listArea);

        var rightCard = Card(right, new Thickness(14));

        var body = new Grid();
        body.ColumnDefinitions.Add(new ColumnDefinition
        {
            Width = timeOnly ? new GridLength(320) : new GridLength(0.36, GridUnitType.Star),
            MinWidth = timeOnly ? 280 : 360, MaxWidth = timeOnly ? 360 : 460
        });
        body.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(14) });
        body.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(0.64, GridUnitType.Star), MinWidth = 400 });
        body.Children.Add(leftCard);
        Grid.SetColumn(leftCard, 0);
        body.Children.Add(rightCard);
        Grid.SetColumn(rightCard, 2);

        var footer = new DockPanel { Margin = new Thickness(0, 14, 0, 0), LastChildFill = false };
        var nowButton = Button("当前时间", UseNow);
        nowButton.MinHeight = 36;
        nowButton.Padding = new Thickness(13, 7, 13, 7);
        nowButton.Margin = new Thickness(0);
        nowButton.HorizontalAlignment = HorizontalAlignment.Left;
        DockPanel.SetDock(nowButton, Dock.Left);
        footer.Children.Add(nowButton);
        var footerHint = Text("点击时间线或日程可快速选时", 12, "#8492A6", new Thickness(12, 0, 0, 0));
        footerHint.VerticalAlignment = VerticalAlignment.Center;
        DockPanel.SetDock(footerHint, Dock.Left);
        footer.Children.Add(footerHint);
        var cancel = Button("取消", () => { if (Modal) window.DialogResult = false; else window.Close(); });
        cancel.IsCancel = true;
        cancel.MinHeight = 36;
        cancel.Padding = new Thickness(15, 7, 15, 7);
        cancel.Margin = new Thickness(0);
        DockPanel.SetDock(cancel, Dock.Right);
        confirm = Button("确认时间", () => Confirm());
        confirm.IsDefault = true;
        confirm.MinHeight = 36;
        confirm.Padding = new Thickness(18, 7, 18, 7);
        confirm.Margin = new Thickness(8, 0, 0, 0);
        confirm.Background = Brush("#285DDD");
        confirm.Foreground = Brushes.White;
        confirm.BorderBrush = Brush("#285DDD");
        DockPanel.SetDock(confirm, Dock.Right);
        footer.Children.Add(confirm);
        footer.Children.Add(cancel);

        var root = new DockPanel { Margin = new Thickness(20, 16, 20, 16) };
        DockPanel.SetDock(header, Dock.Top);
        root.Children.Add(header);
        DockPanel.SetDock(footer, Dock.Bottom);
        root.Children.Add(footer);
        root.Children.Add(body);
        window.Content = new Border { Background = Brush("#F6F8FC"), Child = root };

        hours.SelectionChanged += (_, _) => { if (ready && !suppressing) { ResetBand(); RefreshAvailability(); } };
        minutes.SelectionChanged += (_, _) => { if (ready && !suppressing) { ResetBand(); RefreshAvailability(); } };
        window.Loaded += (_, _) =>
        {
            if (timeOnly || precise) hours.Focus();
            else cells.Children.OfType<Button>().FirstOrDefault(cell => Equals(cell.Tag, selectedDate))?.Focus();
        };

        ready = true;
        RefreshCalendar();
        RefreshState();
    }

    // The picker is created by the main window but shown for the editor dialog. Size and
    // place it against the actual dialog owner so a dual-screen editor opens the picker
    // on the same monitor as the form, not on the main window's monitor.
    void FitToOwner(Window target)
    {
        placementOwner = target;
        var ownerWork = NativeWindowPlacement.WorkAreaForWindow(target);
        double ownerDpi = NativeWindowPlacement.DpiScaleForWindow(target);
        Rect workArea = ownerWork is { } pixels
            ? new Rect(pixels.Left / ownerDpi, pixels.Top / ownerDpi, pixels.Width / ownerDpi, pixels.Height / ownerDpi)
            : SystemParameters.WorkArea;
        double minWidth = timeOnly ? 780 : MinWindowWidth;
        double minHeight = MinWindowHeight;
        double width = Math.Min(DefaultWindowWidth, Math.Max(minWidth, workArea.Width - 80));
        double height = Math.Min(DefaultWindowHeight, Math.Max(minHeight, workArea.Height - 60));
        window.MinWidth = minWidth;
        window.MinHeight = minHeight;
        window.Width = width;
        window.Height = height;
        window.Left = workArea.Left + Math.Max(0, (workArea.Width - width) / 2);
        window.Top = workArea.Top + 8;
    }

    void PlaceOnOwnerMonitor()
    {
        if (NativeWindowPlacement.WorkAreaForWindow(placementOwner) is not { } work) return;
        double scale = NativeWindowPlacement.DpiScaleForWindow(placementOwner);
        int width = (int)Math.Round(window.Width * scale);
        int height = (int)Math.Round(window.Height * scale);
        int topInset = (int)Math.Round(8 * scale);
        NativeWindowPlacement.PlaceWindow(window, DesktopWindowBounds.TopCentered(work, width, height, topInset));
    }

    internal ScheduleTimeChoice? ShowDialog(Window? dialogOwner)
    {
        if (dialogOwner != null) window.Owner = dialogOwner;
        FitToOwner(dialogOwner ?? owner);
        Modal = true;
        window.ShowDialog();
        return Result;
    }

    internal void SelectDate(DateTime day)
    {
        selectedDate = day.Date;
        month = new DateTime(selectedDate.Year, selectedDate.Month, 1);
        ResetBand();
        RefreshCalendar();
        RefreshState();
        cells.Children.OfType<Button>().FirstOrDefault(cell => Equals(cell.Tag, selectedDate))?.Focus();
    }

    internal void SetMode(bool value)
    {
        if (timeOnly) return;
        precise = value;
        ResetBand();
        RefreshState();
    }

    internal void SetTime(int hour, int minute) => SetTime(hour, minute, resetBand: true);

    void SetTime(int hour, int minute, bool resetBand)
    {
        suppressing = true;
        try
        {
            hours.SelectedIndex = Math.Clamp(hour, 0, 23);
            minutes.SelectedIndex = Math.Clamp(minute, 0, 59);
        }
        finally { suppressing = false; }
        if (resetBand) ResetBand();
        RefreshAvailability();
    }

    internal void SetFilter(bool conflicts)
    {
        conflictFilter.IsChecked = conflicts;
        filterConflicts = conflicts;
        RefreshAvailability();
    }

    internal ScheduleTimeChoice? Confirm()
    {
        bool dateOnly = !timeOnly && !precise;
        var time = new TimeSpan(hours.SelectedIndex, minutes.SelectedIndex, 0);
        // In time mode the selected band is the result: both edges are returned so the
        // editor can write the start and end together. A date-only pick keeps the old
        // contract and leaves the range empty.
        Result = new(ScheduleTime.Select(selectedDate, dateOnly, time, accountProfile.WorkTime(end)), dateOnly,
            dateOnly ? null : windowStart, dateOnly ? null : windowEnd);
        if (Modal) window.DialogResult = true;
        return Result;
    }

    void UseNow()
    {
        var now = TimeZoneInfo.ConvertTime(DateTimeOffset.Now, TimeZoneInfo.FindSystemTimeZoneById(timezone)).DateTime;
        if (timeOnly)
        {
            SetTime(now.Hour, now.Minute);
            return;
        }
        selectedDate = now.Date;
        month = new DateTime(now.Year, now.Month, 1);
        precise = true;
        ResetBand();
        SetTime(now.Hour, now.Minute);
        RefreshCalendar();
        RefreshState();
    }

    // Picking an event or a timeline position always lands in the time boxes. A date-only
    // pick switches to "指定时间" first, so the click has a visible effect and the confirm
    // button returns the chosen time instead of the workday default.
    void ApplyTime(TimeSpan time, bool switchToPrecise)
    {
        bool modeChanged = switchToPrecise && !timeOnly && !precise;
        if (modeChanged) precise = true;
        ResetBand();
        SetTime(time.Hours, time.Minutes);
        if (modeChanged) RefreshState();
    }

    void UseSlotTime(ScheduleDaySlot slot) => ApplyTime((end ? slot.End : slot.Start).TimeOfDay, true);

    void MoveMonth(int direction)
    {
        month = month.AddMonths(direction);
        RefreshCalendar();
    }

    void RefreshCalendar()
    {
        monthLabel.Text = $"{month:yyyy 年 M 月}";
        previousMonth.IsEnabled = month.Year > 1 || month.Month > 1;
        nextMonth.IsEnabled = month.Year < 9999 || month.Month < 12;
        cells.Children.Clear();
        int leading = ((int)month.DayOfWeek + 6) % 7;
        for (int i = 0; i < 42; i++)
        {
            long ticks = month.Ticks + (i - leading) * TimeSpan.TicksPerDay;
            if (ticks < 0 || ticks > DateTime.MaxValue.Ticks) { cells.Children.Add(new Border()); continue; }
            var day = new DateTime(ticks);
            var cell = Button(day.Day.ToString(), () => SelectDate(day));
            cell.Style = cellStyle;
            bool chosen = day == selectedDate;
            bool today = day == CalendarProjection.Now.Date;
            if (chosen)
            {
                cell.Background = Brush("#285DDD");
                cell.BorderBrush = Brush("#285DDD");
                cell.Foreground = Brushes.White;
                cell.FontWeight = FontWeights.SemiBold;
            }
            else
            {
                cell.Foreground = day.Month == month.Month ? Brush("#192C46") : Brush("#9AA7B8");
                if (today) cell.BorderBrush = Brush("#285DDD");
            }
            AutomationProperties.SetName(cell, day.ToString("yyyy年M月d日 dddd") + (chosen ? "，已选中" : today ? "，今天" : ""));
            cell.Tag = day;
            cell.PreviewKeyDown += (_, e) =>
            {
                int delta = e.Key switch { Key.Left => -1, Key.Right => 1, Key.Up => -7, Key.Down => 7, _ => 0 };
                if (delta == 0) return;
                long target = day.Ticks + delta * TimeSpan.TicksPerDay;
                if (target >= 0 && target <= DateTime.MaxValue.Ticks) SelectDate(new DateTime(target));
                e.Handled = true;
            };
            cells.Children.Add(cell);
        }
    }

    void RefreshState()
    {
        subtitle.Text = $"{selectedDate:yyyy年M月d日 dddd} · {(timeOnly ? "仅选择时间" : precise ? "选择日期与时间" : "选择日期")}";
        dateLabel.Text = $"{selectedDate:yyyy年M月d日}  {Weekdays[((int)selectedDate.DayOfWeek + 6) % 7]}";
        rightDate.Text = $"{selectedDate:M月d日} {Weekdays[((int)selectedDate.DayOfWeek + 6) % 7]}";
        selectionSummary.Text = timeOnly || precise
            ? $"已选 {selectedDate:yyyy年M月d日} {hours.SelectedIndex:00}:{minutes.SelectedIndex:00}"
            : $"已选 {selectedDate:yyyy年M月d日}（只选日期）";
        selectionHint.Text = $"确认后写入「{window.Title}」";
        // RefreshState runs before the time boxes settle in some callers, so the summary is
        // refreshed again from RefreshAvailability whenever the chosen time changes.
        if (!timeOnly)
        {
            StyleTab(dateOnlyTab!, !precise);
            StyleTab(specifiedTab!, precise);
        }
        calendarCard.Visibility = timeOnly ? Visibility.Collapsed : Visibility.Visible;
        timeCard.Visibility = timeOnly || precise ? Visibility.Visible : Visibility.Collapsed;
        dateOnlyHint.Visibility = !timeOnly && !precise ? Visibility.Visible : Visibility.Collapsed;
        repeatHint.Visibility = timeOnly ? Visibility.Visible : Visibility.Collapsed;
        confirm.Content = timeOnly || precise ? "确认时间" : "确认日期";
        AutomationProperties.SetName(confirm, confirm.Content.ToString()!);
        RefreshAvailability();
    }

    void RefreshAvailability()
    {
        if (!ready) return;
        var workStart = accountProfile.WorkTime(false);
        var workEnd = accountProfile.WorkTime(true);
        currentSlots = ScheduleAvailability.Slots(events, selectedDate, workStart, workEnd);
        var time = new TimeSpan(hours.SelectedIndex, minutes.SelectedIndex, 0);
        dateOnlyMode = !timeOnly && !precise;
        var (defaultStart, defaultEnd) = ScheduleAvailability.Window(selectedDate, time, end, dateOnlyMode, workStart, workEnd);
        // A dragged band survives the availability/timeline rebuilds; changing the time
        // boxes, the date or the mode clears it so the band follows the new pick again.
        if (dateOnlyMode || bandStart == null || bandEnd == null)
        {
            windowStart = defaultStart;
            windowEnd = defaultEnd;
        }
        else
        {
            windowStart = bandStart.Value;
            windowEnd = bandEnd.Value;
        }
        int conflicts = dateOnlyMode ? 0 : currentSlots.Count(slot => ScheduleAvailability.Conflicts(slot, windowStart, windowEnd));
        int workdayFree = ScheduleAvailability.FreeMinutes(currentSlots, selectedDate + workStart, selectedDate + workEnd);
        selectionSummary.Text = dateOnlyMode
            ? $"已选 {selectedDate:yyyy年M月d日}（只选日期）"
            : $"已选 {selectedDate:yyyy年M月d日} {windowStart:HH:mm}–{windowEnd:HH:mm}";
        selectionHint.Text = $"确认后写入「{window.Title}」";
        if (dateOnlyMode)
        {
            availabilityPill.Background = Brush("#EEF3FA");
            availabilityDot.Fill = Brush("#8492A6");
            availabilityText.Foreground = Brush("#52647D");
            availabilityText.Text = "选择具体时间查看空闲";
        }
        else if (conflicts == 0)
        {
            availabilityPill.Background = Brush("#EAF7F0");
            availabilityDot.Fill = Brush("#13745C");
            availabilityText.Foreground = Brush("#13745C");
            availabilityText.Text = "所选时段空闲";
        }
        else
        {
            availabilityPill.Background = Brush("#FFF4E5");
            availabilityDot.Fill = Brush("#C77700");
            availabilityText.Foreground = Brush("#A85B23");
            availabilityText.Text = $"与 {conflicts} 项日程冲突";
        }
        availabilitySummary.Text = currentSlots.Count == 0
            ? "当天暂无日程"
            : $"当天 {currentSlots.Count} 项日程 · 工作时段空闲 {FormatMinutes(workdayFree)}";
        if (dateOnlyMode)
        {
            // A date-only pick covers the whole workday, so "conflicts only" would list the
            // same events. Reset the filter instead of leaving a disabled checked box.
            filterConflicts = false;
            conflictFilter.IsChecked = false;
        }
        conflictFilter.Content = dateOnlyMode ? "仅显示冲突日程" : $"仅显示冲突日程（{conflicts}）";
        conflictFilter.IsEnabled = !dateOnlyMode && currentSlots.Count > 0;
        conflictFilter.ToolTip = dateOnlyMode ? "选择具体时间后可按冲突筛选"
            : currentSlots.Count == 0 ? "当天暂无日程" : conflicts == 0 ? "所选时段没有冲突日程" : null;
        BuildEventList();
        RefreshTimeline();
    }

    void BuildEventList()
    {
        eventList.Children.Clear();
        var visible = ScheduleAvailability.Visible(currentSlots, windowStart, windowEnd, filterConflicts, dateOnlyMode);
        emptyEvents.Visibility = visible.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        emptyEvents.Text = currentSlots.Count == 0 ? "当天暂无日程"
            : filterConflicts && !dateOnlyMode ? "所选时段没有冲突日程" : "当天暂无日程";
        foreach (var slot in visible)
        {
            bool conflict = !dateOnlyMode && ScheduleAvailability.Conflicts(slot, windowStart, windowEnd);
            var accent = CalendarPriorityPalette.For(slot.Item.Priority).Accent;
            var row = new DockPanel();
            var bar = new Border
            {
                Width = 3, CornerRadius = new(2), Background = conflict ? Brush("#E5484D") : accent,
                Margin = new Thickness(0, 2, 9, 2)
            };
            DockPanel.SetDock(bar, Dock.Left);
            row.Children.Add(bar);
            if (conflict)
            {
                var tag = Text("冲突", 10, "#A85B23", new Thickness(6, 0, 0, 0));
                tag.VerticalAlignment = VerticalAlignment.Center;
                DockPanel.SetDock(tag, Dock.Right);
                row.Children.Add(tag);
            }
            var body = new StackPanel();
            body.Children.Add(Text($"{slot.Start:HH:mm}–{slot.End:HH:mm}", 11, "#64748B"));
            var title = Text(slot.Item.Title, 13);
            if (slot.Item.CompletedAt != null)
            {
                title.TextDecorations = TextDecorations.Strikethrough;
                title.Foreground = Brush("#8492A6");
            }
            else if (slot.Item.CancelledAt != null) title.Foreground = Brush("#8492A6");
            body.Children.Add(title);
            row.Children.Add(body);
            var button = new Button
            {
                Content = row, Style = conflict ? rowConflictStyle : rowStyle,
                ToolTip = $"点击使用 {slot.Start:HH:mm}–{slot.End:HH:mm}"
            };
            AutomationProperties.SetName(button,
                $"{slot.Item.Title}，{slot.Start:HH:mm}–{slot.End:HH:mm}，{(conflict ? "与所选时间冲突，" : "")}点击使用该时间");
            button.Click += (_, _) => UseSlotTime(slot);
            eventList.Children.Add(button);
        }
    }

    void RefreshTimeline()
    {
        timelineLabels.Children.Clear();
        timelineBlocks.Children.Clear();
        hoverLine = null;
        hoverPill = null;
        var day = selectedDate.Date;
        (timelineStartHour, timelineEndHour) = ScheduleAvailability.TimelineRange(currentSlots, day,
            accountProfile.WorkTime(false), accountProfile.WorkTime(true));
        double range = timelineEndHour - timelineStartHour;
        double viewportHeight = timelineScroll.ViewportHeight > 0 ? timelineScroll.ViewportHeight : FallbackTimelineHeight;
        double viewportWidth = timelineScroll.ViewportWidth > 0 ? timelineScroll.ViewportWidth : FallbackTimelineWidth;
        // Hour rows keep a readable minimum height; a long day scrolls the timeline instead
        // of crushing the event blocks into unclickable slivers.
        timelineHourHeight = Math.Max(MinHourHeight, viewportHeight / range);
        double height = range * timelineHourHeight;
        timelineWidth = Math.Max(120, viewportWidth - TimelineLabelWidth);
        timelineGrid.Height = height;
        timelineLabels.Width = TimelineLabelWidth;
        timelineBlocks.Width = timelineWidth;
        bandHandles.Width = timelineWidth;

        int step = range <= 10 ? 1 : range <= 16 ? 2 : 3;
        for (int hour = (int)Math.Ceiling(timelineStartHour); hour <= (int)timelineEndHour; hour++)
        {
            double y = (hour - timelineStartHour) * timelineHourHeight;
            if ((hour - (int)timelineStartHour) % step == 0)
            {
                var label = Text($"{hour:00}:00", 10, "#8492A6");
                Canvas.SetTop(label, Math.Clamp(y - 7, 0, Math.Max(0, height - 14)));
                timelineLabels.Children.Add(label);
            }
            var line = new Border { Height = 1, Background = Brush("#E9EEF6"), Width = timelineWidth, IsHitTestVisible = false };
            Canvas.SetTop(line, y);
            timelineBlocks.Children.Add(line);
            if (hour < (int)timelineEndHour)
            {
                var half = new Border { Height = 1, Background = Brush("#F1F5FB"), Width = timelineWidth, IsHitTestVisible = false };
                Canvas.SetTop(half, y + timelineHourHeight / 2);
                timelineBlocks.Children.Add(half);
            }
        }

        double bandTop = 0, bandBottom = 0;
        bool bandVisible = false;
        if (!dateOnlyMode)
        {
            bandTop = ScheduleAvailability.TimelineOffset(windowStart - day, height, timelineStartHour, timelineEndHour);
            bandBottom = ScheduleAvailability.TimelineOffset(windowEnd - day, height, timelineStartHour, timelineEndHour);
            bandVisible = bandBottom > bandTop;
        }

        if (selectedDate == CalendarProjection.Now.Date)
        {
            var now = CalendarProjection.Now.TimeOfDay;
            if (now.TotalHours >= timelineStartHour && now.TotalHours <= timelineEndHour)
            {
                var nowLine = new Border
                {
                    Height = 1.5, Background = Brush("#E5484D"), Width = timelineWidth, IsHitTestVisible = false
                };
                Canvas.SetTop(nowLine, ScheduleAvailability.TimelineOffset(now, height, timelineStartHour, timelineEndHour));
                timelineBlocks.Children.Add(nowLine);
            }
        }

        var visible = ScheduleAvailability.Visible(currentSlots, windowStart, windowEnd, filterConflicts, dateOnlyMode);
        var lanes = new List<DateTime>();
        var placed = new List<(ScheduleDaySlot Slot, int Lane)>();
        foreach (var slot in visible)
        {
            int lane = lanes.FindIndex(last => last <= slot.Start);
            if (lane < 0) { lanes.Add(slot.End); lane = lanes.Count - 1; }
            else lanes[lane] = slot.End;
            placed.Add((slot, lane));
        }
        int laneCount = Math.Max(1, lanes.Count);
        double gap = 4;
        double laneWidth = Math.Max(28, (timelineWidth - gap * (laneCount - 1)) / laneCount);
        foreach (var (slot, lane) in placed)
        {
            bool conflict = !dateOnlyMode && ScheduleAvailability.Conflicts(slot, windowStart, windowEnd);
            double top = ScheduleAvailability.TimelineOffset(slot.Start - day, height, timelineStartHour, timelineEndHour);
            double bottom = ScheduleAvailability.TimelineOffset(slot.End - day, height, timelineStartHour, timelineEndHour);
            double blockHeight = Math.Max(MinBlockHeight, bottom - top);
            var accent = CalendarPriorityPalette.For(slot.Item.Priority).Accent;
            UIElement content;
            if (blockHeight >= 32)
            {
                var stack = new StackPanel();
                stack.Children.Add(new TextBlock
                {
                    Text = $"{slot.Start:HH:mm}", FontSize = 10, Foreground = Brush("#52647D"),
                    TextTrimming = TextTrimming.CharacterEllipsis
                });
                stack.Children.Add(new TextBlock
                {
                    Text = slot.Item.Title, FontSize = 11, FontWeight = FontWeights.SemiBold,
                    Foreground = Brush("#192C46"), TextTrimming = TextTrimming.CharacterEllipsis
                });
                content = stack;
            }
            else
            {
                content = new TextBlock
                {
                    Text = $"{slot.Start:HH:mm} {slot.Item.Title}", FontSize = 10, Foreground = Brush("#192C46"),
                    TextTrimming = TextTrimming.CharacterEllipsis
                };
            }
            var block = new Button
            {
                Content = content, Style = BlockStyle(conflict, accent), ClipToBounds = true,
                VerticalContentAlignment = blockHeight >= 32 ? VerticalAlignment.Top : VerticalAlignment.Center,
                Width = laneWidth, Height = blockHeight,
                ToolTip = $"{slot.Start:HH:mm}–{slot.End:HH:mm}  {slot.Item.Title}（点击使用该时间）"
            };
            AutomationProperties.SetName(block, $"{slot.Item.Title}，{slot.Start:HH:mm}–{slot.End:HH:mm}，点击使用该时间");
            block.Click += (_, _) => UseSlotTime(slot);
            Canvas.SetLeft(block, lane * (laneWidth + gap));
            Canvas.SetTop(block, top);
            if (slot.Item.CompletedAt != null || slot.Item.CancelledAt != null) block.Opacity = .6;
            timelineBlocks.Children.Add(block);
        }
        PositionBand(bandVisible, bandTop, bandBottom, height);
        PositionBandHandles(bandVisible, bandTop, bandBottom, height);
        if (bandDragging) hoverY = double.NaN;
        DrawTimelineHover();
    }

    // A thin grip straddles each edge of the selected band. The handle is a transparent
    // full-width strip with a small visible grip, so it is easy to grab without hiding
    // the band or the event blocks underneath.
    Border BandHandle(string name)
    {
        var grip = new Border
        {
            Width = 36, Height = 4, CornerRadius = new CornerRadius(2), Background = Brush("#285DDD"),
            HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
            IsHitTestVisible = false
        };
        var handle = new Border
        {
            Height = 8, Background = Brushes.Transparent, Cursor = Cursors.SizeNS,
            IsHitTestVisible = true, ToolTip = name, Child = grip
        };
        AutomationProperties.SetName(handle, name);
        handle.MouseLeftButtonDown += OnBandHandleDown;
        handle.MouseMove += OnBandHandleMove;
        handle.MouseLeftButtonUp += OnBandHandleUp;
        handle.LostMouseCapture += (_, _) => { bandDragging = false; bandBodyDragging = false; };
        return handle;
    }

    // A small white pill with the band's clock time. It never takes pointer input, so the
    // band body and the edge handles underneath stay grabbable.
    static (Border Pill, TextBlock Text) BandLabel()
    {
        var text = new TextBlock
        {
            Text = "", FontSize = 10, Foreground = Brush("#2357CE"), TextAlignment = TextAlignment.Right
        };
        var pill = new Border
        {
            Background = Brushes.White, BorderBrush = Brush("#98B6F9"), BorderThickness = new Thickness(1),
            CornerRadius = new(4), Padding = new Thickness(3, 0, 3, 0), IsHitTestVisible = false, Child = text
        };
        return (pill, text);
    }

    // The band is a persistent element, so only its geometry and labels change when the
    // timeline rebuilds. The labels sit at the top-right and bottom-right of the band and
    // move just outside it when the band is too short to hold both.
    void PositionBand(bool visible, double bandTop, double bandBottom, double height)
    {
        bandBorder.Visibility = visible ? Visibility.Visible : Visibility.Collapsed;
        bandStartLabel.Visibility = visible ? Visibility.Visible : Visibility.Collapsed;
        bandEndLabel.Visibility = visible ? Visibility.Visible : Visibility.Collapsed;
        if (!visible) return;
        bandBorder.Width = timelineWidth;
        bandBorder.Height = Math.Max(2, bandBottom - bandTop);
        Canvas.SetLeft(bandBorder, 0);
        Canvas.SetTop(bandBorder, bandTop);
        bandStartLabelText.Text = windowStart.ToString("HH:mm");
        bandEndLabelText.Text = windowEnd.ToString("HH:mm");
        PositionBandLabels(bandTop, bandBottom, height);
    }

    void PositionBandLabels(double bandTop, double bandBottom, double height)
    {
        bandStartLabel.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
        bandEndLabel.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
        double labelWidth = Math.Max(bandStartLabel.DesiredSize.Width, bandEndLabel.DesiredSize.Width);
        double labelHeight = Math.Max(bandStartLabel.DesiredSize.Height, bandEndLabel.DesiredSize.Height);
        bandStartLabel.Width = labelWidth;
        bandEndLabel.Width = labelWidth;
        double left = Math.Max(0, timelineWidth - labelWidth - 4);
        double startTop, endTop;
        if (bandBottom - bandTop >= labelHeight * 2 + 2)
        {
            startTop = bandTop + 1;
            endTop = bandBottom - labelHeight - 1;
        }
        else
        {
            startTop = bandTop - labelHeight - 2;
            endTop = bandBottom + 2;
        }
        double maxTop = Math.Max(0, height - labelHeight);
        Canvas.SetLeft(bandStartLabel, left);
        Canvas.SetLeft(bandEndLabel, left);
        Canvas.SetTop(bandStartLabel, Math.Clamp(startTop, 0, maxTop));
        Canvas.SetTop(bandEndLabel, Math.Clamp(endTop, 0, maxTop));
    }

    void PositionBandHandles(bool visible, double bandTop, double bandBottom, double height)
    {
        bandHandles.Visibility = visible ? Visibility.Visible : Visibility.Collapsed;
        if (!visible || bandTopHandle == null || bandBottomHandle == null) return;
        const double handleHeight = 8;
        double maxTop = Math.Max(0, height - handleHeight);
        double topY = Math.Clamp(bandTop - handleHeight / 2, 0, maxTop);
        double bottomY = Math.Clamp(bandBottom - handleHeight / 2, 0, maxTop);
        if (bottomY - topY < handleHeight)
        {
            // A band shorter than one handle keeps both edges reachable by placing the
            // top handle just above the band and the bottom handle just below it.
            topY = Math.Clamp(bandTop - handleHeight, 0, maxTop);
            bottomY = Math.Clamp(bandBottom, 0, maxTop);
        }
        bandTopHandle.Width = timelineWidth;
        bandBottomHandle.Width = timelineWidth;
        Canvas.SetLeft(bandTopHandle, 0);
        Canvas.SetLeft(bandBottomHandle, 0);
        Canvas.SetTop(bandTopHandle, topY);
        Canvas.SetTop(bandBottomHandle, bottomY);
    }

    void OnBandHandleDown(object sender, MouseButtonEventArgs e)
    {
        if (dateOnlyMode || sender is not Border handle) return;
        bandDragging = true;
        bandBodyDragging = false;
        bandDragTop = ReferenceEquals(handle, bandTopHandle);
        handle.CaptureMouse();
        UpdateBandFromPointer(e.GetPosition(timelineBlocks).Y);
        e.Handled = true;
    }

    void OnBandHandleMove(object sender, MouseEventArgs e)
    {
        if (!bandDragging) return;
        UpdateBandFromPointer(e.GetPosition(timelineBlocks).Y);
        e.Handled = true;
    }

    void OnBandHandleUp(object sender, MouseButtonEventArgs e)
    {
        if (!bandDragging) return;
        bandDragging = false;
        bandBodyDragging = false;
        if (sender is UIElement handle && handle.IsMouseCaptured) handle.ReleaseMouseCapture();
        e.Handled = true;
    }

    // Dragging the band body moves the whole band. The pointer keeps the offset it grabbed
    // inside the band, so the duration never changes while the band follows the pointer.
    void OnBandBodyDown(object sender, MouseButtonEventArgs e)
    {
        if (dateOnlyMode || sender is not Border band) return;
        double height = timelineBlocks.ActualHeight;
        if (height <= 0) return;
        bandDragging = true;
        bandBodyDragging = true;
        bandDragTop = false;
        var pointer = ScheduleAvailability.TimelineTime(e.GetPosition(timelineBlocks).Y, height,
            timelineStartHour, timelineEndHour, TimelineSnapMinutes);
        bandDragOffset = pointer - (windowStart - selectedDate);
        band.CaptureMouse();
        e.Handled = true;
    }

    void OnBandBodyMove(object sender, MouseEventArgs e)
    {
        if (!bandDragging || !bandBodyDragging) return;
        UpdateBandFromBodyPointer(e.GetPosition(timelineBlocks).Y);
        e.Handled = true;
    }

    void OnBandBodyUp(object sender, MouseButtonEventArgs e)
    {
        if (!bandDragging) return;
        bandDragging = false;
        bandBodyDragging = false;
        if (sender is UIElement band && band.IsMouseCaptured) band.ReleaseMouseCapture();
        e.Handled = true;
    }

    // The pointer position is mapped with the same five-minute timeline grid as a click
    // pick, then MoveBand shifts the whole band and keeps its duration and range valid.
    void UpdateBandFromBodyPointer(double y)
    {
        double height = timelineBlocks.ActualHeight;
        if (height <= 0) return;
        var pointer = ScheduleAvailability.TimelineTime(y, height, timelineStartHour, timelineEndHour, TimelineSnapMinutes);
        var (from, to) = ScheduleAvailability.MoveBand(selectedDate, windowStart, windowEnd, pointer, bandDragOffset,
            timelineStartHour, timelineEndHour, TimelineSnapMinutes);
        if (from == windowStart && to == windowEnd) return;
        ApplyBand(from, to);
    }

    // The pointer position is mapped with the same five-minute timeline grid as a click
    // pick, then DragBand moves only the grabbed edge and keeps the band valid.
    void UpdateBandFromPointer(double y)
    {
        double height = timelineBlocks.ActualHeight;
        if (height <= 0) return;
        var pointer = ScheduleAvailability.TimelineTime(y, height, timelineStartHour, timelineEndHour, TimelineSnapMinutes);
        var (from, to) = ScheduleAvailability.DragBand(selectedDate, windowStart, windowEnd, bandDragTop, pointer,
            timelineStartHour, timelineEndHour, TimelineSnapMinutes, ScheduleAvailability.MinBandMinutes);
        if (from == windowStart && to == windowEnd) return;
        ApplyBand(from, to);
    }

    // The dragged band becomes the picker's window and the primary time box follows the
    // edge that belongs to this picker (start for a start picker, end for an end picker).
    void ApplyBand(DateTime from, DateTime to)
    {
        bandStart = from;
        bandEnd = to;
        windowStart = from;
        windowEnd = to;
        var primary = end ? to : from;
        SetTime(primary.Hour, primary.Minute, resetBand: false);
    }

    void ResetBand()
    {
        bandStart = null;
        bandEnd = null;
    }

    void OnTimelineDown(object sender, MouseButtonEventArgs e)
    {
        timelineDragging = true;
        timelineSurface.CaptureMouse();
        SelectTimelineY(e.GetPosition(timelineBlocks).Y);
        e.Handled = true;
    }

    void OnTimelineUp(object sender, MouseButtonEventArgs e)
    {
        if (!timelineDragging) return;
        timelineDragging = false;
        if (timelineSurface.IsMouseCaptured) timelineSurface.ReleaseMouseCapture();
        e.Handled = true;
    }

    void OnTimelineMove(object sender, MouseEventArgs e)
    {
        hoverY = e.GetPosition(timelineBlocks).Y;
        if (timelineDragging) SelectTimelineY(hoverY);
        else DrawTimelineHover();
    }

    void OnTimelineLeave(object sender, MouseEventArgs e)
    {
        if (timelineDragging) return;
        hoverY = double.NaN;
        if (hoverLine != null) timelineBlocks.Children.Remove(hoverLine);
        if (hoverPill != null) timelineBlocks.Children.Remove(hoverPill);
        hoverLine = null;
        hoverPill = null;
    }

    void SelectTimelineY(double y)
    {
        double height = timelineBlocks.ActualHeight;
        if (height <= 0) return;
        var time = ScheduleAvailability.TimelineTime(y, height, timelineStartHour, timelineEndHour, TimelineSnapMinutes);
        ApplyTime(time, true);
    }

    // A thin line and a time chip follow the pointer so the click target is obvious before
    // the user commits to it. It is rebuilt with the timeline and never takes hit tests.
    void DrawTimelineHover()
    {
        if (hoverLine != null) timelineBlocks.Children.Remove(hoverLine);
        if (hoverPill != null) timelineBlocks.Children.Remove(hoverPill);
        hoverLine = null;
        hoverPill = null;
        double height = timelineBlocks.ActualHeight;
        if (double.IsNaN(hoverY) || height <= 0) return;
        double y = Math.Clamp(hoverY, 0, height);
        hoverLine = new Border
        {
            Height = 1, Width = timelineWidth, Background = Brush("#6B8FE8"), Opacity = .85, IsHitTestVisible = false
        };
        Canvas.SetTop(hoverLine, y);
        timelineBlocks.Children.Add(hoverLine);
        var time = ScheduleAvailability.TimelineTime(y, height, timelineStartHour, timelineEndHour, TimelineSnapMinutes);
        hoverPill = new Border
        {
            Background = Brushes.White, BorderBrush = Brush("#98B6F9"), BorderThickness = new Thickness(1),
            CornerRadius = new(4), Padding = new Thickness(4, 1, 4, 1), IsHitTestVisible = false,
            Child = new TextBlock { Text = time.ToString(@"hh\:mm"), FontSize = 10, Foreground = Brush("#2357CE") }
        };
        Canvas.SetLeft(hoverPill, Math.Max(0, timelineWidth - 44));
        Canvas.SetTop(hoverPill, Math.Clamp(y - 9, 0, Math.Max(0, height - 18)));
        timelineBlocks.Children.Add(hoverPill);
    }

    // Blocks and list rows reuse the app's button template (border, hover, focus ring) and
    // only change the resting colours and padding, so the dialog matches the rest of the app.
    Style BlockStyle(bool conflict, Brush accent)
    {
        var style = new Style(typeof(Button), buttonBase);
        style.Setters.Add(new Setter(Control.BackgroundProperty, Brushes.White));
        style.Setters.Add(new Setter(Control.BorderBrushProperty, conflict ? Brush("#E5484D") : accent));
        style.Setters.Add(new Setter(Control.BorderThicknessProperty, new Thickness(3, 1, 1, 1)));
        style.Setters.Add(new Setter(Control.PaddingProperty, new Thickness(5, 2, 3, 2)));
        style.Setters.Add(new Setter(FrameworkElement.MinHeightProperty, 0d));
        style.Setters.Add(new Setter(FrameworkElement.MinWidthProperty, 0d));
        style.Setters.Add(new Setter(FrameworkElement.MarginProperty, new Thickness(0)));
        style.Setters.Add(new Setter(Control.HorizontalContentAlignmentProperty, HorizontalAlignment.Left));
        style.Setters.Add(new Setter(FrameworkElement.CursorProperty, Cursors.Hand));
        var hover = new Trigger { Property = UIElement.IsMouseOverProperty, Value = true };
        hover.Setters.Add(new Setter(Control.BackgroundProperty, Brush("#F1F5FE")));
        hover.Setters.Add(new Setter(Control.BorderBrushProperty, Brush("#6890ED")));
        style.Triggers.Add(hover);
        return style;
    }

    Style RowStyle(bool conflict)
    {
        var style = new Style(typeof(Button), buttonBase);
        style.Setters.Add(new Setter(Control.BackgroundProperty, Brushes.White));
        style.Setters.Add(new Setter(Control.BorderBrushProperty, conflict ? Brush("#F3C7C4") : Brush("#EDF1F7")));
        style.Setters.Add(new Setter(Control.BorderThicknessProperty, new Thickness(1)));
        style.Setters.Add(new Setter(Control.PaddingProperty, new Thickness(9, 7, 9, 7)));
        style.Setters.Add(new Setter(FrameworkElement.MinHeightProperty, 0d));
        style.Setters.Add(new Setter(FrameworkElement.MarginProperty, new Thickness(0, 0, 0, 6)));
        style.Setters.Add(new Setter(Control.HorizontalContentAlignmentProperty, HorizontalAlignment.Stretch));
        style.Setters.Add(new Setter(Control.VerticalContentAlignmentProperty, VerticalAlignment.Center));
        style.Setters.Add(new Setter(FrameworkElement.CursorProperty, Cursors.Hand));
        var hover = new Trigger { Property = UIElement.IsMouseOverProperty, Value = true };
        hover.Setters.Add(new Setter(Control.BackgroundProperty, Brush("#F1F5FE")));
        hover.Setters.Add(new Setter(Control.BorderBrushProperty, Brush("#6890ED")));
        style.Triggers.Add(hover);
        return style;
    }

    Style CellStyle()
    {
        var style = new Style(typeof(Button), buttonBase);
        style.Setters.Add(new Setter(Control.BackgroundProperty, Brushes.Transparent));
        style.Setters.Add(new Setter(Control.BorderBrushProperty, Brushes.Transparent));
        style.Setters.Add(new Setter(Control.BorderThicknessProperty, new Thickness(1)));
        style.Setters.Add(new Setter(Control.PaddingProperty, new Thickness(0)));
        style.Setters.Add(new Setter(FrameworkElement.MinHeightProperty, 0d));
        style.Setters.Add(new Setter(FrameworkElement.HeightProperty, 34d));
        style.Setters.Add(new Setter(FrameworkElement.MarginProperty, new Thickness(2)));
        style.Setters.Add(new Setter(Control.FontSizeProperty, 13d));
        style.Setters.Add(new Setter(FrameworkElement.CursorProperty, Cursors.Hand));
        var hover = new Trigger { Property = UIElement.IsMouseOverProperty, Value = true };
        hover.Setters.Add(new Setter(Control.BackgroundProperty, Brush("#EEF3FF")));
        style.Triggers.Add(hover);
        return style;
    }

    static void StyleTab(Button tab, bool active)
    {
        tab.Background = active ? Brushes.White : Brushes.Transparent;
        tab.Foreground = active ? Brush("#2357CE") : Brush("#52647D");
        tab.BorderBrush = active ? Brush("#D5E0F7") : Brushes.Transparent;
        tab.FontWeight = active ? FontWeights.SemiBold : FontWeights.Normal;
        AutomationProperties.SetItemStatus(tab, active ? "当前模式" : "");
    }

    static string FormatMinutes(int minutes)
    {
        if (minutes <= 0) return "0 分钟";
        if (minutes < 60) return $"{minutes} 分钟";
        int hours = minutes / 60, rest = minutes % 60;
        return rest == 0 ? $"{hours} 小时" : $"{hours} 小时 {rest} 分钟";
    }

    static Border Card(UIElement child, Thickness padding) => new()
    {
        Background = Brushes.White, BorderBrush = Brush("#E2E8F2"), BorderThickness = new Thickness(1),
        CornerRadius = new(12), Padding = padding, Child = child
    };

    static Button TabButton(string label, Action click)
    {
        var button = Button(label, click);
        button.MinHeight = 34;
        button.Padding = new Thickness(12, 5, 12, 5);
        button.Margin = new Thickness(0);
        button.BorderThickness = new Thickness(1);
        button.HorizontalAlignment = HorizontalAlignment.Stretch;
        AutomationProperties.SetName(button, label);
        return button;
    }

    static Button ArrowButton(string glyph, string name, Action click)
    {
        var button = Button("", click);
        button.Content = new TextBlock { Text = glyph, FontFamily = new FontFamily("Segoe MDL2 Assets"), FontSize = 12 };
        button.Width = 32;
        button.Height = 30;
        button.MinHeight = 0;
        button.Padding = new Thickness(0);
        button.Margin = new Thickness(0);
        button.BorderThickness = new Thickness(0);
        button.Background = Brushes.Transparent;
        AutomationProperties.SetName(button, name);
        return button;
    }

    static ComboBox TimeBox(IEnumerable<string> items, int selected) => new()
    {
        ItemsSource = items.ToList(), SelectedIndex = selected, Width = 92, MinHeight = 40, FontSize = 16
    };
}
