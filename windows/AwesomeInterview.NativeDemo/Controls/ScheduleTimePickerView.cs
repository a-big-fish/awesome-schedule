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

// The picker is a two-panel dialog: date/time on the left, the selected day's schedule
// and free/busy preview on the right. The right panel follows the date, the chosen time
// and the conflict filter, so a time can be chosen without leaving the dialog.
internal sealed class ScheduleTimePickerView
{
    const double TimelineHeight = 176;

    readonly WorkspaceProfile accountProfile;
    readonly IReadOnlyList<EventData> events;
    readonly bool end;
    readonly string timezone;
    readonly bool timeOnly;
    readonly DateTime fixedDate;

    DateTime selectedDate;
    DateTime month;
    bool precise;
    bool filterConflicts;
    bool ready;

    IReadOnlyList<ScheduleDaySlot> currentSlots = Array.Empty<ScheduleDaySlot>();
    DateTime windowStart;
    DateTime windowEnd;

    readonly Window window;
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
    readonly Canvas timelineLabels = new();
    readonly Canvas timelineBlocks = new();
    readonly StackPanel eventList = new();
    readonly TextBlock emptyEvents = Text("当天暂无日程", 12, "#8492A6", new Thickness(0, 8, 0, 0));
    readonly Button confirm;

    internal Window Window => window;
    internal ScheduleTimeChoice? Result { get; private set; }
    internal bool Modal { get; private set; }

    internal ScheduleTimePickerView(Window owner, WorkspaceProfile accountProfile, IReadOnlyList<EventData> events,
        string caption, DateTime initial, bool end, string timezone, bool preciseInitially, bool timeOnly, DateTime? fixedDate)
    {
        this.accountProfile = accountProfile;
        this.events = events;
        this.end = end;
        this.timezone = timezone;
        this.timeOnly = timeOnly;
        this.fixedDate = (fixedDate ?? initial).Date;
        selectedDate = this.fixedDate;
        month = new DateTime(selectedDate.Year, selectedDate.Month, 1);
        precise = timeOnly || preciseInitially;

        double leftWidth = timeOnly ? 300 : 396;
        window = new Window
        {
            Title = caption,
            Owner = owner,
            Width = leftWidth + 320 + 14 + 40 + 16,
            SizeToContent = SizeToContent.Height,
            MaxHeight = Math.Max(360, SystemParameters.WorkArea.Height - 40),
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            ResizeMode = ResizeMode.NoResize,
            ShowInTaskbar = false,
            Background = Brush("#F6F8FC"),
            FontFamily = owner.FontFamily,
            UseLayoutRounding = true,
            SnapsToDevicePixels = true
        };

        var header = new StackPanel { Margin = new Thickness(0, 0, 0, 12) };
        var title = Text(caption, 20);
        title.FontWeight = FontWeights.SemiBold;
        header.Children.Add(title);
        subtitle = Text("", 12, "#64748B", new Thickness(0, 3, 0, 0));
        header.Children.Add(subtitle);

        // Left panel: mode tabs, calendar and time inputs.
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
        var leftCard = Card(left, new Thickness(14));
        leftCard.VerticalAlignment = VerticalAlignment.Top;

        // Right panel: the selected day's schedule and free/busy preview.
        var right = new StackPanel();
        var rightHeader = new DockPanel { Margin = new Thickness(0, 0, 0, 2) };
        var rightTitle = Text("日程与空闲", 14);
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
            CornerRadius = new(10), Padding = new Thickness(9, 5, 10, 5), Margin = new Thickness(0, 10, 0, 6),
            HorizontalAlignment = HorizontalAlignment.Left, Child = pillRow
        };
        right.Children.Add(availabilityPill);
        availabilitySummary = Text("", 12, "#64748B", new Thickness(0, 0, 0, 6));
        right.Children.Add(availabilitySummary);
        conflictFilter = new CheckBox
        {
            Content = "仅显示冲突日程", FontSize = 12, Margin = new Thickness(0, 0, 0, 6), Foreground = Brush("#52647D")
        };
        conflictFilter.Click += (_, _) => { filterConflicts = conflictFilter.IsChecked == true; RefreshAvailability(); };
        right.Children.Add(conflictFilter);

        var timelineGrid = new Grid();
        timelineGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(36) });
        timelineGrid.ColumnDefinitions.Add(new ColumnDefinition());
        timelineBlocks.ClipToBounds = true;
        timelineBlocks.SizeChanged += (_, _) => { if (ready) RefreshTimeline(); };
        Grid.SetColumn(timelineBlocks, 1);
        timelineGrid.Children.Add(timelineLabels);
        timelineGrid.Children.Add(timelineBlocks);
        timelineHost = new Border
        {
            Height = TimelineHeight + 16, Background = Brush("#F8FAFD"), BorderBrush = Brush("#E9EEF6"),
            BorderThickness = new Thickness(1), CornerRadius = new(8), Padding = new Thickness(8),
            Margin = new Thickness(0, 0, 0, 8), Child = timelineGrid
        };
        right.Children.Add(timelineHost);
        right.Children.Add(new ScrollViewer
        {
            MaxHeight = 128, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, Content = eventList
        });
        right.Children.Add(emptyEvents);
        var rightCard = Card(right, new Thickness(14));
        rightCard.VerticalAlignment = VerticalAlignment.Top;

        var body = new Grid();
        body.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(leftWidth) });
        body.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(14) });
        body.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(320) });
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
        window.Content = new Border
        {
            Background = Brush("#F6F8FC"),
            Child = new ScrollViewer
            {
                Content = root, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
                HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, CanContentScroll = false
            }
        };

        hours.SelectionChanged += (_, _) => { if (ready) RefreshAvailability(); };
        minutes.SelectionChanged += (_, _) => { if (ready) RefreshAvailability(); };
        window.Loaded += (_, _) =>
        {
            if (timeOnly || precise) hours.Focus();
            else cells.Children.OfType<Button>().FirstOrDefault(cell => Equals(cell.Tag, selectedDate))?.Focus();
        };

        ready = true;
        RefreshCalendar();
        RefreshState();
    }

    internal ScheduleTimeChoice? ShowDialog(Window? dialogOwner)
    {
        if (dialogOwner != null) window.Owner = dialogOwner;
        Modal = true;
        window.ShowDialog();
        return Result;
    }

    internal void SelectDate(DateTime day)
    {
        selectedDate = day.Date;
        month = new DateTime(selectedDate.Year, selectedDate.Month, 1);
        RefreshCalendar();
        RefreshState();
        cells.Children.OfType<Button>().FirstOrDefault(cell => Equals(cell.Tag, selectedDate))?.Focus();
    }

    internal void SetMode(bool value)
    {
        if (timeOnly) return;
        precise = value;
        RefreshState();
    }

    internal void SetTime(int hour, int minute)
    {
        hours.SelectedIndex = Math.Clamp(hour, 0, 23);
        minutes.SelectedIndex = Math.Clamp(minute, 0, 59);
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
        Result = new(ScheduleTime.Select(selectedDate, dateOnly, time, accountProfile.WorkTime(end)), dateOnly);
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
        hours.SelectedIndex = now.Hour;
        minutes.SelectedIndex = now.Minute;
        precise = true;
        RefreshCalendar();
        RefreshState();
    }

    void UseSlotTime(ScheduleDaySlot slot)
    {
        var time = end ? slot.End : slot.Start;
        SetTime(time.Hour, time.Minute);
    }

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
            cell.MinHeight = 0;
            cell.Height = 34;
            cell.Margin = new Thickness(2);
            cell.Padding = new Thickness(0);
            cell.FontSize = 13;
            cell.BorderThickness = new Thickness(1);
            bool chosen = day == selectedDate;
            bool today = day == CalendarProjection.Now.Date;
            cell.Background = chosen ? Brush("#285DDD") : Brushes.Transparent;
            cell.BorderBrush = chosen || today ? Brush("#285DDD") : Brushes.Transparent;
            cell.Foreground = chosen ? Brushes.White : day.Month == month.Month ? Brush("#192C46") : Brush("#9AA7B8");
            if (chosen) cell.FontWeight = FontWeights.SemiBold;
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
        bool dateOnly = !timeOnly && !precise;
        (windowStart, windowEnd) = ScheduleAvailability.Window(selectedDate, time, end, dateOnly, workStart, workEnd);
        int conflicts = currentSlots.Count(slot => ScheduleAvailability.Conflicts(slot, windowStart, windowEnd));
        int workdayFree = ScheduleAvailability.FreeMinutes(currentSlots, selectedDate + workStart, selectedDate + workEnd);
        if (conflicts == 0)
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
        conflictFilter.Content = $"仅显示冲突日程（{conflicts}）";
        conflictFilter.IsEnabled = currentSlots.Count > 0;
        BuildEventList();
        RefreshTimeline();
    }

    void BuildEventList()
    {
        eventList.Children.Clear();
        var visible = filterConflicts
            ? currentSlots.Where(slot => ScheduleAvailability.Conflicts(slot, windowStart, windowEnd)).ToList()
            : currentSlots.ToList();
        emptyEvents.Visibility = visible.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        emptyEvents.Text = currentSlots.Count == 0 ? "当天暂无日程" : "所选时段没有冲突日程";
        foreach (var slot in visible)
        {
            bool conflict = ScheduleAvailability.Conflicts(slot, windowStart, windowEnd);
            var accent = CalendarPriorityPalette.For(slot.Item.Priority).Accent;
            var row = new DockPanel();
            var bar = new Border
            {
                Width = 3, CornerRadius = new(2), Background = conflict ? Brush("#E5484D") : accent,
                Margin = new Thickness(0, 2, 8, 2)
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
                Content = row, Background = Brushes.White, BorderBrush = Brush("#EDF1F7"),
                BorderThickness = new Thickness(1), Padding = new Thickness(8, 6, 8, 6),
                Margin = new Thickness(0, 0, 0, 4), MinHeight = 0,
                HorizontalContentAlignment = HorizontalAlignment.Stretch, Cursor = Cursors.Hand,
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
        var day = selectedDate.Date;
        double startHour = Math.Min(accountProfile.WorkTime(false).TotalHours,
            currentSlots.Count > 0 ? currentSlots.Min(slot => (slot.Start - day).TotalHours) : 24);
        double endHour = Math.Max(accountProfile.WorkTime(true).TotalHours,
            currentSlots.Count > 0 ? currentSlots.Max(slot => (slot.End - day).TotalHours) : 0);
        startHour = Math.Max(0, Math.Floor(startHour));
        endHour = Math.Min(24, Math.Ceiling(endHour));
        if (endHour - startHour < 6) endHour = Math.Min(24, startHour + 6);
        if (endHour <= startHour) endHour = Math.Min(24, startHour + 1);
        double range = endHour - startHour;
        double height = TimelineHeight;
        double width = timelineBlocks.ActualWidth > 0 ? timelineBlocks.ActualWidth : 240;
        int step = range <= 10 ? 1 : range <= 16 ? 2 : 3;
        for (int hour = (int)startHour; hour <= (int)endHour; hour++)
        {
            double y = (hour - startHour) * height / range;
            if ((hour - (int)startHour) % step != 0) continue;
            var label = Text($"{hour:00}:00", 10, "#8492A6");
            Canvas.SetTop(label, Math.Clamp(y - 7, 0, height - 14));
            timelineLabels.Children.Add(label);
            var line = new Border { Height = 1, Background = Brush("#E9EEF6"), Width = width, IsHitTestVisible = false };
            Canvas.SetTop(line, y);
            timelineBlocks.Children.Add(line);
        }
        double bandTop = (windowStart - day).TotalHours - startHour;
        double bandBottom = (windowEnd - day).TotalHours - startHour;
        bandTop = Math.Clamp(bandTop, 0, range) * height / range;
        bandBottom = Math.Clamp(bandBottom, 0, range) * height / range;
        if (bandBottom > bandTop)
        {
            var band = new Border
            {
                Background = Brush("#1F285DDD"), BorderBrush = Brush("#285DDD"), BorderThickness = new Thickness(1),
                CornerRadius = new(4), Width = width, Height = Math.Max(2, bandBottom - bandTop), IsHitTestVisible = false
            };
            Canvas.SetTop(band, bandTop);
            timelineBlocks.Children.Add(band);
        }
        var visible = filterConflicts
            ? currentSlots.Where(slot => ScheduleAvailability.Conflicts(slot, windowStart, windowEnd)).ToList()
            : currentSlots.ToList();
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
        double gap = 3;
        double laneWidth = Math.Max(24, (width - gap * (laneCount - 1)) / laneCount);
        foreach (var (slot, lane) in placed)
        {
            bool conflict = ScheduleAvailability.Conflicts(slot, windowStart, windowEnd);
            double top = Math.Clamp((slot.Start - day).TotalHours - startHour, 0, range) * height / range;
            double bottom = Math.Clamp((slot.End - day).TotalHours - startHour, 0, range) * height / range;
            double blockHeight = Math.Max(16, bottom - top);
            var accent = CalendarPriorityPalette.For(slot.Item.Priority).Accent;
            var content = new StackPanel();
            content.Children.Add(new TextBlock
            {
                Text = $"{slot.Start:HH:mm}", FontSize = 10, Foreground = Brush("#52647D"), TextTrimming = TextTrimming.CharacterEllipsis
            });
            content.Children.Add(new TextBlock
            {
                Text = slot.Item.Title, FontSize = 11, FontWeight = FontWeights.SemiBold,
                Foreground = Brush("#192C46"), TextTrimming = TextTrimming.CharacterEllipsis
            });
            var block = new Button
            {
                Content = content, Background = Brushes.White, BorderBrush = conflict ? Brush("#E5484D") : accent,
                BorderThickness = new Thickness(3, 1, 1, 1), Padding = new Thickness(5, 2, 3, 2),
                Margin = new Thickness(0), MinHeight = 0,
                HorizontalContentAlignment = HorizontalAlignment.Left, VerticalContentAlignment = VerticalAlignment.Top,
                Cursor = Cursors.Hand,
                ToolTip = $"{slot.Start:HH:mm}–{slot.End:HH:mm}  {slot.Item.Title}（点击使用该时间）"
            };
            AutomationProperties.SetName(block, $"{slot.Item.Title}，{slot.Start:HH:mm}–{slot.End:HH:mm}，点击使用该时间");
            block.Click += (_, _) => UseSlotTime(slot);
            Canvas.SetLeft(block, lane * (laneWidth + gap));
            Canvas.SetTop(block, top);
            block.Width = laneWidth;
            block.Height = blockHeight;
            if (slot.Item.CompletedAt != null || slot.Item.CancelledAt != null) block.Opacity = .6;
            timelineBlocks.Children.Add(block);
        }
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
