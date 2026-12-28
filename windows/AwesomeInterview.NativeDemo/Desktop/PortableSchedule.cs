using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class DesktopIntegration
{
    const double PortableHourHeight = 30;
    const double PortableTimeGutter = 64;
    const double PortableDayHeight = 24 * PortableHourHeight;
    const string PortableNowAccent = "#C62F3D";
    bool portableShowCompleted, portableShowingTasks;
    string portableScene = PortableSceneKinds.Timeline;
    bool portableSceneLoaded;
    Button? portableAddButton;
    double? portableTimeOffset;
    double portableTaskOffset;
    DateTime portableRenderedDay;
    PortablePresentation? portableRenderedPresentation;
    IReadOnlyList<PortableTask> portableRenderedTasks = [];
    FrameworkElement[] portableHourLabels = [];
    Border[] portableHourRules = [];
    PortableTimelineInkClip? portableTimelineInkClip;
    PortableTimelineLayout.TaskRange[] portableTimelineTasks = [];
    readonly List<FrameworkElement> portableTimelineHoverControls = new();
    TimeSpan portableTimelineGuideTime;
    double portableTimelineHoverWidth;
    double portableTimelineAvailableWidth, portableTimelineOccupiedWidth;
    readonly SolidColorBrush portableFullGridInk = new();

    readonly record struct PortablePresentation(DateTime Day, bool SignedIn, bool Online, string Scene,
        bool ShowCompleted, bool TaskActionsBusy, string Fingerprint);

    readonly record struct PortableTask(EventData Event, TimeSpan StartTime, TimeSpan EndTime)
    {
        public string Title => Event.Title;
        public bool Completed => Event.CompletedAt != null;
        public string Hours => $"{StartTime:hh\\:mm}–{EndLabel}";
        string EndLabel => EndTime == TimeSpan.FromDays(1) ? "24:00" : EndTime.ToString(@"hh\:mm");
    }

    static Button CompactPortableButton(string label, Action action)
    {
        var button = Button(label, action);
        button.FontSize = 11;
        button.MinHeight = 25;
        button.Padding = new(7, 3, 7, 3);
        button.Margin = new(0);
        return button;
    }

    Button PortableButton(string label, Action action)
    {
        var button = CompactPortableButton(label, action);
        button.ContentTemplateSelector = PortableGlyphTemplateSelector.Instance;
        button.Background = PortableFill("#FFFFFF");
        button.BorderBrush = PortableOutline("#ABBAD0");
        button.Foreground = PortableInk("#263650");
        ApplyLiquidButtonTemplate(button, isEvent: false);
        return button;
    }

    void UpdatePortableClock()
    {
        var now = CalendarProjection.Now;
        double y = now.TimeOfDay.TotalHours * PortableHourHeight;
        if (portableNowLine != null) Canvas.SetTop(portableNowLine, y);
        if (portableClock != null)
        {
            string time = now.ToString("HH:mm");
            if (portableClock.Text != time)
            {
                portableClock.Text = time;
                SchedulePortableContrast(resetCadence: false);
            }
            var slot = (Border)portableClock.Parent;
            Canvas.SetTop(slot, Math.Clamp(y - slot.Height / 2, 0, PortableDayHeight - slot.Height));
            UpdatePortableGuides(now.TimeOfDay);
        }
    }

    void UpdatePortableGuides(TimeSpan now)
    {
        if (ActivePortableStyle.IsLiquidGlass) InvalidatePortableLiquidSnapshot();
        portableTimelineGuideTime = now;
        bool faded = PortablePassThrough && !PortableTimelineInMotion;
        int hide = PortableTimelineLayout.NearestHourToHide(now);
        for (int hour = 0; hour < portableHourLabels.Length; hour++)
        {
            double opacity = faded ? PortableTimelineLayout.GuideOpacity(TimeSpan.FromHours(hour), now, portableTimelineTasks) : 1;
            var line = portableHourRules[hour];
            var label = portableHourLabels[hour];
            line.Opacity = label.Opacity = opacity;
            line.Visibility = opacity > 0 ? Visibility.Visible : Visibility.Hidden;
            label.Visibility = opacity > 0 && hour != hide ? Visibility.Visible : Visibility.Hidden;
        }
        if (portableNowLine == null) return;
        var extent = PortableTimelineLayout.Rule(portableTimelineAvailableWidth, portableTimelineOccupiedWidth);
        portableTimelineHoverWidth = PortableTimeGutter + extent.Width;
        double width = faded ? extent.Width : portableTimelineAvailableWidth;
        var mask = faded ? CreatePortableRuleFade(extent.SolidFraction) : null;
        var gridInk = faded ? PortableOutline("#DFE7F1") : portableFullGridInk;
        foreach (var rule in portableHourRules)
        {
            rule.Width = width;
            rule.OpacityMask = mask;
            rule.Background = gridInk;
        }
        portableNowLine.Width = width;
        portableNowLine.OpacityMask = mask;
        portableTimelineInkClip?.RequestRefresh();
    }

    internal void RefreshPortable(bool centerCurrentTime = false)
    {
        if (portableContent == null) return;
        if (!portableSceneLoaded)
        {
            portableScene = PortableSceneKinds.Normalize(preferences.PortableScene);
            portableSceneLoaded = true;
            portableShowingTasks = portableScene == PortableSceneKinds.Today;
        }
        long renderStarted = System.Diagnostics.Stopwatch.GetTimestamp();
        var today = CalendarProjection.Now.Date;
        bool signedIn = shell.Repository.Current != null;
        var current = shell.Repository.Current;
        var workStart = schedule.WorkTime(false);
        var workEnd = schedule.WorkTime(true);
        var tasksForToday = schedule.EventsFor(today).Where(item => item.CancelledAt == null).Select(item =>
        {
            var segment = CalendarProjection.Segment(item, today, workStart, workEnd)!.Value;
            return new PortableTask(item, segment.Start - today, segment.End - today);
        }).ToList();
        var todayView = PortableTodayProjection.Build(current?.Events ?? [], current?.Todos ?? [], today, workStart, workEnd);
        var weekView = portableScene == PortableSceneKinds.Week
            ? PortableWeekProjection.Build(current?.Events ?? [], today) : null;
        string fingerprint = BuildPortableFingerprint(today, portableScene, portableShowCompleted,
            shell.Repository.Online, shell.Repository.Busy, tasksForToday, todayView, weekView);
        var presentation = new PortablePresentation(today, signedIn, shell.Repository.Online,
            portableScene, portableShowCompleted, portableScene == PortableSceneKinds.Timeline && shell.Repository.Busy, fingerprint);
        if (portableRenderedPresentation == presentation && portableRenderedTasks.SequenceEqual(tasksForToday))
        {
            if (centerCurrentTime && portableScene == PortableSceneKinds.Timeline)
            {
                portableTimeOffset = null;
                if (portableTimelineScroll is { IsLoaded: true, Content: Canvas axis } timeline)
                    PositionPortableTimeline(timeline, axis, null, animate: true);
            }
            return;
        }
        portableRenderedPresentation = presentation;
        portableRenderedTasks = tasksForToday;

        if (portableRenderedDay != today)
        {
            portableRenderedDay = today;
            portableTimeOffset = null;
            portableTaskOffset = 0;
        }
        else
        {
            if (portableTimelineScroll is { IsLoaded: true, Content: Canvas axis } timeline)
                portableTimeOffset = timeline.VerticalOffset - axis.Margin.Top;
            if (portableTaskScroll is { IsLoaded: true } tasks) portableTaskOffset = tasks.VerticalOffset;
        }

        StopPortableTimelineMotion();
        portableContent.Children.Clear();
        portableTimelineScroll = null;
        portableTaskScroll = null;
        portableNowLine = null;
        portableClock = null;
        ClearPortableTimelineGuides();
        int completeCount = tasksForToday.Count(item => item.Completed);
        var visible = tasksForToday.Where(item => portableShowCompleted || !item.Completed).ToList();

        var summary = BuildPortableSummary(today, todayView, signedIn, completeCount);
        DockPanel.SetDock(summary, Dock.Top);
        portableContent.Children.Add(summary);
        if (!signedIn)
        {
            portableContent.Children.Add(PortableEmptyState("登录后查看今日日程", "登录账号", () => shell.Navigate(() =>
            {
                shell.RestoreMain();
                shell.ShowAccount();
            })));
        }
        else if (portableScene == PortableSceneKinds.Week)
        {
            portableContent.Children.Add(BuildPortableWeek(today, weekView ?? PortableWeekProjection.Build(current?.Events ?? [], today)));
        }
        else if (portableScene == PortableSceneKinds.Today)
        {
            portableContent.Children.Add(BuildPortableToday(today, todayView));
        }
        else
        {
            var page = new Grid();
            page.Children.Add(BuildPortableTimeline(visible, centerCurrentTime));
            if (visible.Count == 0)
            {
                var empty = PortableDayEmptyState(completeCount);
                empty.VerticalAlignment = VerticalAlignment.Center;
                empty.HorizontalAlignment = HorizontalAlignment.Center;
                page.Children.Add(empty);
                portableTimelineHoverControls.Add(empty);
            }
            portableContent.Children.Add(page);
        }
        SchedulePortableContrast();
        WindowsDiagnostics.Record("windows_portable", "portable_render",
            System.Diagnostics.Stopwatch.GetElapsedTime(renderStarted).TotalMilliseconds, api: shell.Repository.Api);
    }

    static string BuildPortableFingerprint(DateTime today, string scene, bool showCompleted, bool online, bool busy,
        IReadOnlyList<PortableTask> tasks, PortableTodayView todayView, PortableWeekView? weekView)
    {
        var parts = new List<string>
        {
            today.ToString("yyyy-MM-dd"), scene, showCompleted ? "1" : "0", online ? "1" : "0", busy ? "1" : "0"
        };
        foreach (var task in tasks)
            parts.Add($"t:{task.Event.Id}:{task.Title}:{task.Completed}:{task.StartTime.TotalMinutes}:{task.EndTime.TotalMinutes}:{task.Event.EndAt.UtcTicks}:{task.Event.RepeatWeekdays.Count}:{task.Event.CancelledAt?.UtcTicks}");
        foreach (var item in todayView.Items)
            parts.Add($"i:{item.Kind}:{item.Event?.Id ?? item.Todo?.Id}:{item.Title}:{item.Detail}:{item.Completed}:{item.Event?.EndAt.UtcTicks}:{item.Event?.RepeatWeekdays.Count}:{item.Event?.CancelledAt?.UtcTicks}");
        if (weekView != null)
        {
            parts.Add($"w:{weekView.WeekStart:yyyy-MM-dd}:{weekView.Completed}/{weekView.Planned}");
            foreach (var habit in weekView.Habits)
                foreach (var cell in habit.Cells)
                    parts.Add($"c:{habit.Id}:{cell.Day:yyyy-MM-dd}:{cell.Occurrence?.Id}:{cell.Completed}:{cell.IsFuture}:{cell.IsToday}");
        }
        return string.Join("|", parts);
    }

    void ClearPortableTimelineGuides()
    {
        portableHourLabels = [];
        portableHourRules = [];
        portableTimelineInkClip = null;
        portableTimelineTasks = [];
        portableTimelineHoverControls.Clear();
        portableTimelineHoverWidth = 0;
        portableTimelineAvailableWidth = portableTimelineOccupiedWidth = 0;
    }

    FrameworkElement BuildPortableSummary(DateTime today, PortableTodayView todayView, bool signedIn, int completeCount)
    {
        portableAddButton = null;
        var panel = new StackPanel();
        var row = new DockPanel();
        var date = PortableLabel(today.ToString("M月d日 dddd"), 14);
        date.FontWeight = FontWeights.SemiBold;
        date.HorizontalAlignment = HorizontalAlignment.Left;
        date.VerticalAlignment = VerticalAlignment.Center;
        if (signedIn && !shell.Repository.Online) date.ToolTip = "离线，修改将保存在本机";
        var dateActions = new WrapPanel { VerticalAlignment = VerticalAlignment.Center };
        dateActions.Children.Add(date);
        if (signedIn)
        {
            var add = PortableButton("＋ 新增日程", () =>
            {
                if (portableLocked || shell.PreparingUpdate) return;
                shell.RestoreMain();
                shell.Navigate(() => schedule.ShowAdd(today));
            });
            add.Margin = new(8, 0, 0, 0);
            portableAddButton = add;
            UpdatePortableAddVisibility();
            dateActions.Children.Add(add);
        }
        row.Children.Add(dateActions);
        panel.Children.Add(row);
        portableTimelineHoverControls.Add(date);
        if (signedIn)
        {
            var tabs = new WrapPanel { Orientation = Orientation.Horizontal, Margin = new(0, 6, 0, 0) };
            void AddSceneTab(string label, string scene, int? count = null)
            {
                var button = PortableButton(count is int pending ? $"{label} · {pending}" : label, () => SetPortableScene(scene));
                button.Margin = new(0, 0, 4, 0);
                if (portableScene == scene)
                {
                    button.Background = PortableFill("#EBF2FF");
                    button.Foreground = PortableInk("#2357CE");
                    AutomationProperties.SetHelpText(button, "当前场景");
                }
                tabs.Children.Add(button);
            }
            AddSceneTab("时间表", PortableSceneKinds.Timeline);
            AddSceneTab("今日清单", PortableSceneKinds.Today, todayView.Pending);
            AddSceneTab("本周打卡", PortableSceneKinds.Week);
            if (portableScene == PortableSceneKinds.Timeline && completeCount > 0)
            {
                var toggle = new CheckBox
                {
                    Content = PortableLabel($"已完成 · {completeCount}", 11), IsChecked = portableShowCompleted,
                    VerticalAlignment = VerticalAlignment.Center, Padding = new(3, 1, 3, 1), Margin = new(6, 0, 0, 0)
                };
                AutomationProperties.SetName(toggle, "显示已完成任务");
                toggle.Click += (_, _) =>
                {
                    portableShowCompleted = toggle.IsChecked == true;
                    RefreshPortable();
                };
                tabs.Children.Add(toggle);
            }
            panel.Children.Add(tabs);
            portableTimelineHoverControls.Add(tabs);
        }
        var summary = PortableSection(panel, new(7, 4, 7, 4));
        summary.Margin = new(0, 0, 0, 4);
        portableTimelineHoverControls.Add(summary);
        return summary;
    }

    void UpdatePortableAddVisibility()
    {
        if (portableAddButton != null)
            portableAddButton.Visibility = portableLocked ? Visibility.Collapsed : Visibility.Visible;
    }

    void ShowPortableTasks(bool show)
    {
        SetPortableScene(show ? PortableSceneKinds.Today : PortableSceneKinds.Timeline);
    }

    void SetPortableScene(string scene)
    {
        scene = PortableSceneKinds.Normalize(scene);
        if (portableScene == scene) return;
        portableScene = scene;
        portableSceneLoaded = true;
        portableShowingTasks = scene == PortableSceneKinds.Today;
        portableTaskOffset = 0;
        if (preferences.PortableScene != scene)
        {
            preferences = preferences with { PortableScene = scene };
            SavePreferences();
        }
        RefreshPortable();
    }

    internal void ResetPortableView()
    {
        portableShowCompleted = false;
        portableRenderedPresentation = null;
        portableRenderedTasks = [];
        portableTimeOffset = null;
        portableTaskOffset = 0;
        ClosePortableAppearance();
    }

    FrameworkElement BuildPortableTimeline(IReadOnlyList<PortableTask> tasks, bool returnToNow)
    {
        var timeline = new Canvas { Height = PortableDayHeight, Background = Brushes.Transparent, ClipToBounds = true };
        portableTimelineTasks = tasks.Select(task => new PortableTimelineLayout.TaskRange(task.StartTime, task.EndTime)).ToArray();
        var hourRules = portableHourRules = new Border[24];
        portableHourLabels = new FrameworkElement[24];
        var timelineInkLabels = new List<PortableGlyphText>();
        for (int hour = 0; hour < 24; hour++)
        {
            var label = PortableText($"{hour:00}:00", 10, "#52647D");
            label.TextAlignment = TextAlignment.Center;
            timelineInkLabels.Add(label);
            var tick = new PortableGlassStrip(new Border
            {
                Padding = new(4, 3, 4, 3), Child = label
            }, showRim: false) { Width = 44 };
            Canvas.SetTop(tick, Math.Max(0, hour * PortableHourHeight - 9));
            Canvas.SetLeft(tick, 3);
            timeline.Children.Add(tick);
            portableHourLabels[hour] = tick;
            var rule = new Border { Height = 1, Background = PortableOutline("#DFE7F1"), IsHitTestVisible = false };
            Canvas.SetTop(rule, hour * PortableHourHeight);
            Canvas.SetLeft(rule, PortableTimeGutter);
            timeline.Children.Add(rule);
            hourRules[hour] = rule;
        }

        var timeView = new QuietScrollViewer
        {
            Content = timeline, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        };
        portableTimelineScroll = timeView;
        timeView.PreviewMouseWheel += (_, _) => StopPortableTimelineMotion();
        timeView.PreviewMouseDown += (_, _) => StopPortableTimelineMotion();
        timeView.PreviewKeyDown += (_, _) => StopPortableTimelineMotion();
        var body = new DockPanel();
        var overflow = PortableButton("", () => ShowPortableTasks(true));
        overflow.Visibility = Visibility.Collapsed;
        overflow.HorizontalAlignment = HorizontalAlignment.Right;
        overflow.Margin = new(0, 1, 0, 3);
        portableTimelineHoverControls.Add(overflow);
        DockPanel.SetDock(overflow, Dock.Top);
        body.Children.Add(overflow);
        body.Children.Add(timeView);

        var normalLaneEnds = new List<double>();
        var repeatLaneEnds = new List<double>();
        var cards = new List<(Button Button, PortableGlassStrip Label, Border Pad, PortableGlyphText Title, TextBlock? Hours, int Lane, bool Repeated)>();
        var now = DateTimeOffset.UtcNow;
        foreach (var task in tasks.OrderBy(item => item.StartTime)
            .ThenByDescending(item => CalendarAutoPriority.Effective(item.Event, now))
            .ThenByDescending(item => item.Event.Priority).ThenBy(item => item.EndTime))
        {
            bool repeated = CalendarDeadlinePalette.IsRepeating(task.Event);
            var laneEnds = repeated ? repeatLaneEnds : normalLaneEnds;
            const double minimumHeight = 19;
            double height = Math.Max(minimumHeight, (task.EndTime - task.StartTime).TotalHours * PortableHourHeight);
            double top = Math.Min(task.StartTime.TotalHours * PortableHourHeight, PortableDayHeight - height);
            int lane = laneEnds.FindIndex(end => end <= top);
            if (lane < 0)
            {
                lane = laneEnds.Count;
                laneEnds.Add(top + height);
            }
            else laneEnds[lane] = top + height;

            var title = new PortableGlyphText
            {
                Text = task.Title, FontSize = 11, FontWeight = FontWeights.SemiBold,
                TextTrimming = TextTrimming.CharacterEllipsis, TextAlignment = TextAlignment.Center,
                Foreground = PortableInk("#263650")
            };
            var label = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            label.Children.Add(title);
            timelineInkLabels.Add(title);
            PortableGlyphText? hours = null;
            if (height >= 37)
            {
                hours = PortableText(task.Hours, 10, "#52647D");
                hours.TextAlignment = TextAlignment.Center;
                label.Children.Add(hours);
                timelineInkLabels.Add(hours);
            }

            var pad = new Border
            {
                Padding = new(6, height >= 37 ? 4 : 2, 6, height >= 37 ? 4 : 2), Child = label
            };
            var labelGlass = new PortableGlassStrip(pad, roundedPanel: true)
            {
                HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center
            };
            var card = PortableButton("", () => ShowTaskDetail(task));
            ApplyLiquidButtonTemplate(card, isEvent: true);
            card.Content = labelGlass;
            card.ToolTip = $"{task.Title}\n{task.Hours}";
            card.MinHeight = 0;
            card.Height = height;
            card.Padding = new(4, 1, 4, 1);
            card.ClipToBounds = true;
            card.HorizontalContentAlignment = HorizontalAlignment.Stretch;
            card.VerticalContentAlignment = VerticalAlignment.Stretch;
            card.Background = PortableFill(task.Completed ? "#EEF0F3" : "#EDF3FF");
            schedule.TrackDeadlineBackground(card, task.Event, color =>
            {
                card.Background = PortableFill(color ?? "#EDF3FF");
                SchedulePortableContrast(resetCadence: false);
            });
            if (ActivePortableStyle.IsLiquidGlass)
            {
                card.BorderThickness = new(1, 1.5, 1, 1.5);
                card.SnapsToDevicePixels = true;
            }
            card.BorderBrush = PortableEventOutline(task.Completed ? "#A1ADBE" : ((SolidColorBrush)CalendarPriorityPalette.For(task.Event.Priority).Accent).Color.ToString());
            AutomationProperties.SetName(card, $"{task.Title}，{task.Hours}");
            Canvas.SetTop(card, top);
            timeline.Children.Add(card);
            cards.Add((card, labelGlass, pad, title, hours, lane, repeated));
        }

        var nowInk = PortableInk(PortableNowAccent);
        var nowLine = new Border { Height = 1.5, Background = nowInk, IsHitTestVisible = false };
        Canvas.SetLeft(nowLine, PortableTimeGutter);
        timeline.Children.Add(nowLine);
        portableNowLine = nowLine;
        var clock = new PortableGlyphText
        {
            Foreground = nowInk, FontSize = 15, FontWeight = FontWeights.SemiBold,
            PreserveSemanticHue = true, AllowGlassBacking = false,
            HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center
        };
        var clockSlot = new Border { Child = clock, Width = 54, Height = 22, IsHitTestVisible = false };
        Canvas.SetLeft(clockSlot, 4);
        timeline.Children.Add(clockSlot);
        portableClock = clock;
        timelineInkLabels.Add(clock);
        portableTimelineInkClip = new(timeline, hourRules.Append(nowLine).ToArray(), timelineInkLabels.ToArray(),
            () => !NeedsPortableLabelBacking);
        UpdatePortableClock();

        double previousAvailable = -1;
        void Fit()
        {
            if (portableTimelineScroll != timeView) return;
            const double gap = 3;
            double available = Math.Max(0, timeline.ActualWidth - PortableTimeGutter - 7);
            int laneCount = normalLaneEnds.Count + repeatLaneEnds.Count;
            var lanes = PortableTimelineLayout.Lanes(available, laneCount, gap);
            int visibleLanes = lanes.VisibleLanes;
            int normalVisible = Math.Min(normalLaneEnds.Count, visibleLanes);
            if (normalLaneEnds.Count > 0 && repeatLaneEnds.Count > 0 && visibleLanes > 1)
                normalVisible = Math.Min(normalVisible, visibleLanes - 1);
            int repeatVisible = Math.Min(repeatLaneEnds.Count, visibleLanes - normalVisible);
            double width = lanes.Width;
            if (available != previousAvailable)
            {
                previousAvailable = available;
                portableTimelineAvailableWidth = available;
                portableTimelineOccupiedWidth = laneCount == 0
                    ? Math.Min(128, available)
                    : repeatVisible > 0 ? available : width * visibleLanes + gap * (visibleLanes - 1);
                UpdatePortableGuides(portableTimelineGuideTime);
            }
            // Narrow lanes also shrink their text and padding so the title stays readable.
            double scale = Math.Clamp(width / 100.0, 0.5, 1.0);
            int hidden = 0;
            foreach (var (card, label, pad, title, hours, lane, repeated) in cards)
            {
                bool fits = lane < (repeated ? repeatVisible : normalVisible);
                card.Visibility = fits ? Visibility.Visible : Visibility.Collapsed;
                if (!fits) { hidden++; continue; }
                card.Width = width;
                Canvas.SetLeft(card, PortableTimeGutter + (repeated ? available - width - lane * (width + gap) : lane * (width + gap)));
                title.FontSize = Math.Max(8, 11 * scale);
                if (hours != null) hours.FontSize = Math.Max(7, 10 * scale);
                double vertical = (card.Height >= 37 ? 4 : 2) * scale;
                pad.Padding = new Thickness(6 * scale, vertical, 6 * scale, vertical);
                double top = Canvas.GetTop(card);
                double room = Math.Max(0, card.Height - 4);
                double viewportTop = timeView.VerticalOffset - timeline.Margin.Top;
                double start = Math.Clamp(viewportTop - top, 0, room);
                double end = Math.Clamp(viewportTop + timeView.ViewportHeight - top, start, room);
                label.Margin = new(0, start, 0, room - end);
            }
            overflow.Visibility = hidden > 0 ? Visibility.Visible : Visibility.Collapsed;
            if (hidden > 0) overflow.Content = $"另有 {hidden} 项重叠 · 查看任务";
        }
        timeline.SizeChanged += (_, _) => Fit();
        timeView.ScrollChanged += (_, args) => { if (args.OriginalSource == timeView) Fit(); };
        timeView.Loaded += (_, _) => timeView.Dispatcher.InvokeAsync(() =>
        {
            if (!timeView.IsLoaded || portableTimelineScroll != timeView) return;
            PositionPortableTimeline(timeView, timeline, returnToNow ? portableTimeOffset ?? 0 : portableTimeOffset);
            if (returnToNow) PositionPortableTimeline(timeView, timeline, null, animate: true);
            Fit();
        }, DispatcherPriority.Loaded);
        var section = PortableSection(body, new(4));
        section.Margin = new(0);
        return section;
    }

    static Brush? CreatePortableRuleFade(double solidFraction)
    {
        if (solidFraction >= 1) return null;
        var brush = new LinearGradientBrush
        {
            StartPoint = new(0, .5), EndPoint = new(1, .5),
            GradientStops = { new(Colors.White, 0), new(Colors.White, solidFraction), new(Colors.Transparent, 1) }
        };
        brush.Freeze();
        return brush;
    }

    void TogglePortableTodayItem(PortableTodayItem item)
    {
        if (item.Event != null) shell.Run(() => shell.Repository.CompleteEventQueuedAsync(item.Event));
        else if (item.Todo != null) shell.Run(async () => await shell.Repository.CompleteTodoAsync(item.Todo));
    }

    void ShowPortableEventDetail(EventData item)
    {
        portableDetailOpen = true;
        try { schedule.ShowEventDetail(item, portable); }
        finally
        {
            portableDetailOpen = false;
            RestartPortableIdleTimer();
        }
    }

    void AddTodayTodo(TextBox input, DateTime today, TextBlock feedback)
    {
        string title = input.Text.Trim();
        if (title.Length == 0)
        {
            feedback.Text = "请输入待办内容。";
            feedback.Visibility = Visibility.Visible;
            return;
        }
        if (shell.Repository.Busy) return;
        shell.Run(async () =>
        {
            try
            {
                await shell.Repository.SaveTodoAsync(title, DateOnly.FromDateTime(today));
                input.Text = "";
                feedback.Visibility = Visibility.Collapsed;
                RefreshPortable();
            }
            catch (Exception error) when (WorkspaceRepository.Expected(error))
            {
                feedback.Text = WorkspaceRepository.Explain(error);
                feedback.Visibility = Visibility.Visible;
            }
        });
    }

    FrameworkElement BuildPortableToday(DateTime today, PortableTodayView view)
    {
        var root = new DockPanel();
        var addRow = new DockPanel { Margin = new(4, 2, 7, 6) };
        var input = new TextBox
        {
            MinHeight = 32, Height = 32, Padding = new(8, 4, 8, 4), FontSize = 12,
            Margin = new(0, 0, 6, 0), VerticalContentAlignment = VerticalAlignment.Center,
            Background = PortableFill("#FFFFFF"), Foreground = PortableInk("#192C46"),
            BorderBrush = PortableOutline("#ABBAD0"), CaretBrush = PortableInk("#192C46"),
            ToolTip = "输入今日待办，回车添加"
        };
        AutomationProperties.SetName(input, "新增今日待办");
        var feedback = Text("", 11, "#B42332", new(4, 0, 7, 4));
        feedback.Visibility = Visibility.Collapsed;
        var add = PortableButton("添加", () => AddTodayTodo(input, today, feedback));
        add.Margin = new(0);
        DockPanel.SetDock(add, Dock.Right);
        input.KeyDown += (_, e) =>
        {
            if (e.Key != Key.Enter) return;
            e.Handled = true;
            AddTodayTodo(input, today, feedback);
        };
        addRow.Children.Add(add);
        addRow.Children.Add(input);
        DockPanel.SetDock(addRow, Dock.Top);
        root.Children.Add(addRow);
        DockPanel.SetDock(feedback, Dock.Top);
        root.Children.Add(feedback);

        if (view.Items.Count == 0)
        {
            var empty = new StackPanel
            {
                VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center,
                Margin = new(0, 24, 0, 0)
            };
            empty.Children.Add(PortableLabel("今天还没有待办", 14));
            empty.Children.Add(PortableText("在上方输入一条待办，回车即可加入。", 11, "#52647D", new(0, 6, 0, 0)));
            root.Children.Add(empty);
        }
        else
        {
            var list = new StackPanel { Margin = new(4, 0, 7, 4) };
            bool completedShown = false;
            foreach (var item in view.Items)
            {
                if (item.Completed && !completedShown)
                {
                    var caption = PortableText("已完成", 11, "#52647D", new(2, 8, 0, 4));
                    caption.FontWeight = FontWeights.SemiBold;
                    list.Children.Add(caption);
                    completedShown = true;
                }
                list.Children.Add(BuildPortableTodayRow(item));
            }
            var scroll = new QuietScrollViewer
            {
                Content = list, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
                VerticalScrollBarVisibility = ScrollBarVisibility.Auto
            };
            scroll.Loaded += (_, _) => scroll.ScrollToVerticalOffset(portableTaskOffset);
            portableTaskScroll = scroll;
            root.Children.Add(scroll);
        }
        var section = PortableSection(root, new(4));
        section.Margin = new(0);
        return section;
    }

    FrameworkElement BuildPortableTodayRow(PortableTodayItem item)
    {
        var accent = Brush(ActivePortableStyle.AccentColor ?? "#2357CE");
        var mark = new Border
        {
            Width = 20, Height = 20, CornerRadius = new(10), BorderThickness = new(1.5),
            BorderBrush = item.Completed ? accent : PortableOutline("#ABBAD0"),
            Background = item.Completed ? accent : Brushes.Transparent,
            Child = item.Completed ? new TextBlock
            {
                Text = "✓", FontSize = 11, FontWeight = FontWeights.SemiBold,
                Foreground = IsLightPortableColor(accent.Color) ? Brush("#10231F") : Brushes.White,
                HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center
            } : null
        };
        var check = new Button
        {
            Content = mark, Background = Brushes.Transparent, BorderThickness = new(0), Padding = new(0),
            Margin = new(0, 0, 5, 0), MinHeight = 0, Width = 32, Height = 32,
            HorizontalContentAlignment = HorizontalAlignment.Center, VerticalContentAlignment = VerticalAlignment.Center,
            Cursor = Cursors.Hand
        };
        AutomationProperties.SetName(check, $"{item.Title}，{(item.Completed ? "已完成" : "未完成")}，点击{(item.Completed ? "恢复" : "完成")}");
        check.Click += (_, _) => TogglePortableTodayItem(item);
        DockPanel.SetDock(check, Dock.Left);

        var row = new DockPanel { Margin = new(0, 0, 0, 2) };
        row.Children.Add(check);
        var detail = PortableText(item.Detail, 10, "#52647D", new(8, 0, 0, 0));
        detail.VerticalAlignment = VerticalAlignment.Center;
        DockPanel.SetDock(detail, Dock.Right);
        row.Children.Add(detail);
        var title = PortableText(item.Title, 13, item.Completed ? "#8492A6" : "#192C46");
        title.TextTrimming = TextTrimming.CharacterEllipsis;
        if (item.Completed) title.TextDecorations = TextDecorations.Strikethrough;
        var titleButton = new Button
        {
            Content = title, Background = Brushes.Transparent, BorderThickness = new(0), Padding = new(0),
            Margin = new(0), MinHeight = 0, HorizontalContentAlignment = HorizontalAlignment.Left,
            VerticalContentAlignment = VerticalAlignment.Center, Cursor = Cursors.Hand, ToolTip = item.Title
        };
        AutomationProperties.SetName(titleButton, $"{item.Title}，{item.Detail}");
        titleButton.Click += (_, _) =>
        {
            if (item.Event != null) ShowPortableEventDetail(item.Event);
            else TogglePortableTodayItem(item);
        };
        row.Children.Add(titleButton);
        if (item.Event is { } ev)
        {
            schedule.TrackDeadlineBackground(row, ev, color =>
            {
                row.Background = color == null ? Brushes.Transparent : PortableFill(color);
                SchedulePortableContrast(resetCadence: false);
            });
        }
        return row;
    }

    static readonly string[] PortableWeekdays = ["一", "二", "三", "四", "五", "六", "日"];

    FrameworkElement BuildPortableWeek(DateTime today, PortableWeekView week)
    {
        if (week.Habits.Count == 0)
            return PortableEmptyState("本周还没有打卡项", "新增重复日程", () =>
            {
                shell.RestoreMain();
                shell.Navigate(() => schedule.ShowAdd(today));
            });

        var panel = new StackPanel { Margin = new(4, 2, 7, 4) };
        var headerRow = new DockPanel { Margin = new(0, 0, 0, 6) };
        var label = PortableText($"本周 · {week.WeekStart:M/d}–{week.WeekStart.AddDays(6):M/d}", 13, "#192C46");
        label.FontWeight = FontWeights.SemiBold;
        var progress = PortableText($"完成 {week.Completed}/{week.Planned}", 11, "#52647D");
        DockPanel.SetDock(progress, Dock.Right);
        headerRow.Children.Add(progress);
        headerRow.Children.Add(label);
        panel.Children.Add(headerRow);

        var headerGrid = NewPortableWeekGrid();
        for (int index = 0; index < 7; index++)
        {
            var day = week.Days[index];
            var stack = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center, Margin = new(0, 0, 0, 4) };
            var weekday = PortableText(PortableWeekdays[index], 10, day == today ? "#2357CE" : "#52647D");
            weekday.HorizontalAlignment = HorizontalAlignment.Center;
            var date = PortableText(day.Day.ToString(), 12, day == today ? "#2357CE" : "#192C46");
            date.HorizontalAlignment = HorizontalAlignment.Center;
            if (day == today) date.FontWeight = FontWeights.SemiBold;
            stack.Children.Add(weekday);
            stack.Children.Add(date);
            Grid.SetColumn(stack, index + 1);
            headerGrid.Children.Add(stack);
        }
        panel.Children.Add(headerGrid);

        foreach (var habit in week.Habits)
        {
            var rowGrid = NewPortableWeekGrid();
            rowGrid.Margin = new(0, 2, 0, 2);
            var titleStack = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new(0, 0, 6, 0) };
            var title = PortableText(habit.Title, 12, "#192C46");
            title.TextTrimming = TextTrimming.CharacterEllipsis;
            title.ToolTip = habit.Title;
            var count = PortableText($"{habit.Completed}/{habit.Planned}", 10, "#52647D");
            titleStack.Children.Add(title);
            titleStack.Children.Add(count);
            Grid.SetColumn(titleStack, 0);
            rowGrid.Children.Add(titleStack);
            for (int index = 0; index < 7; index++)
                rowGrid.Children.Add(BuildPortableWeekCell(habit, habit.Cells[index], index + 1));
            panel.Children.Add(rowGrid);
        }
        var scroll = new QuietScrollViewer
        {
            Content = panel, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        };
        scroll.Loaded += (_, _) => scroll.ScrollToVerticalOffset(portableTaskOffset);
        portableTaskScroll = scroll;
        var section = PortableSection(scroll, new(2));
        section.Margin = new(0);
        return section;
    }

    static Grid NewPortableWeekGrid()
    {
        var grid = new Grid();
        grid.ColumnDefinitions.Add(new() { Width = new(96) });
        for (int index = 0; index < 7; index++) grid.ColumnDefinitions.Add(new());
        return grid;
    }

    FrameworkElement BuildPortableWeekCell(PortableHabitRow habit, PortableWeekCell cell, int column)
    {
        if (cell.Occurrence == null)
        {
            var dot = new Border
            {
                Width = 4, Height = 4, CornerRadius = new(2), Background = PortableOutline("#DFE7F1"),
                HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center
            };
            var holder = new Grid { Height = 32, Width = 32 };
            holder.Children.Add(dot);
            Grid.SetColumn(holder, column);
            return holder;
        }
        var accent = Brush(ActivePortableStyle.AccentColor ?? "#2357CE");
        var visual = new Border
        {
            Width = 20, Height = 20, CornerRadius = new(10), BorderThickness = new(1.5),
            BorderBrush = accent, Background = cell.Completed ? accent : Brushes.Transparent,
            Child = cell.Completed ? new TextBlock
            {
                Text = "✓", FontSize = 11, FontWeight = FontWeights.SemiBold,
                Foreground = IsLightPortableColor(accent.Color) ? Brush("#10231F") : Brushes.White,
                HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center
            } : null
        };
        var button = new Button
        {
            Content = visual, Background = Brushes.Transparent, BorderThickness = new(0), Padding = new(0),
            Margin = new(0), MinHeight = 0, MinWidth = 0, Width = 34, Height = 32,
            HorizontalContentAlignment = HorizontalAlignment.Center, VerticalContentAlignment = VerticalAlignment.Center,
            IsEnabled = !cell.IsFuture, Cursor = cell.IsFuture ? Cursors.Arrow : Cursors.Hand,
            Opacity = cell.IsFuture ? .55 : 1
        };
        AutomationProperties.SetName(button,
            $"{habit.Title}，{cell.Day:M月d日}，{(cell.Completed ? "已完成" : cell.IsFuture ? "未到日期" : "待完成")}");
        if (!cell.IsFuture)
            button.Click += (_, _) => TogglePortableCheckin(habit.Id, cell.Day);
        Grid.SetColumn(button, column);
        return button;
    }

    void TogglePortableCheckin(string parentId, DateTime day)
    {
        var today = CalendarProjection.Now.Date;
        if (day.Date > today) return;
        var series = shell.Repository.Current?.Events.FirstOrDefault(item => item.Id == parentId);
        if (series == null || series.RepeatWeekdays.Count == 0 || series.CancelledAt != null || series.DeletedAt != null)
        {
            RefreshPortable();
            return;
        }
        var occurrence = CalendarProjection.EventsForDay(new[] { series }, day, TimeSpan.Zero, TimeSpan.FromDays(1))
            .FirstOrDefault(item => item.Id.StartsWith(parentId + "~", StringComparison.Ordinal));
        if (occurrence == null)
        {
            RefreshPortable();
            return;
        }
        shell.Run(() => shell.Repository.CompleteEventQueuedAsync(occurrence));
    }

    static bool IsLightPortableColor(Color color) => color.R * .299 + color.G * .587 + color.B * .114 > 160;

    Border PortableDayEmptyState(int completeCount) => PortableEmptyState(
        completeCount > 0 ? "今日任务已全部完成，真棒！" : "今天没有安排，留点时间给自己。",
        IdeaBubble.Label, () => shell.Navigate(() =>
        {
            shell.RestoreMain();
            schedule.ShowIdeas();
            schedule.EditIdea(null, portable);
        }));

    Border PortableEmptyState(string title, string actionLabel, Action onAction)
    {
        var body = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        var heading = PortableLabel(title, 15);
        heading.FontWeight = FontWeights.SemiBold;
        heading.TextAlignment = TextAlignment.Center;
        body.Children.Add(heading);
        var action = PortableButton(actionLabel, onAction);
        action.HorizontalAlignment = HorizontalAlignment.Center;
        action.Margin = new(0, 8, 0, 0);
        action.Foreground = PortableInk("#2357CE");
        action.Background = PortableFill("#EBF2FF");
        body.Children.Add(action);
        var section = PortableSection(body, new(14));
        section.Margin = new(0);
        return section;
    }
}
