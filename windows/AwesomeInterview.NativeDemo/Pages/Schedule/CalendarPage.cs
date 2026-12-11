using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Input;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SchedulePages(MainWindow shell, WorkspaceProfile accountProfile, ScheduleTimePicker timePicker) : WorkspacePage(shell)
{
    DateTime selected = CalendarProjection.Now.Date;
    string calendarView = "day";
    bool hideCompleted = true;
    QuietScrollViewer? calendarScroll;

    bool focusCurrentTime=true;
    internal void ShowCalendar() => RenderCalendar();

    void RenderCalendar(bool centerToday = false, bool preservePosition = false)
    {
        Point? offset = preservePosition && calendarScroll is { IsLoaded: true } previous
            ? new Point(previous.HorizontalOffset, previous.VerticalOffset) : null;
        calendarScroll = null;
        var dayLayout = calendarView == "day" && Repository.Current != null ? new DockPanel() : null;
        Begin(PageRoute.Calendar, "日历与日程", "日历与日程", "用日、周、月视图查看你的安排", dayLayout);
        if (NeedAccount()) return;
        var toolbar = BuildCalendarToolbar();
        Content.Children.Add(toolbar);
        AddSyncStatus(limitHeight: dayLayout != null);
        var datebar=new Grid{Margin=new(0,0,0,16)};
        datebar.ColumnDefinitions.Add(new(){Width=new(44)});datebar.ColumnDefinitions.Add(new());datebar.ColumnDefinitions.Add(new(){Width=GridLength.Auto});datebar.ColumnDefinitions.Add(new(){Width=new(44)});
        void Shift(int direction){selected=calendarView=="month"?selected.AddMonths(direction):selected.AddDays(direction*(calendarView=="week"?7:1));ShowCalendar();}
        Button Arrow(string glyph,string name,Action action){var button=Button("",action);button.Content=new TextBlock{Text=glyph,FontFamily=new("Segoe MDL2 Assets"),FontSize=16};button.Padding=new(8);button.Margin=new(0);System.Windows.Automation.AutomationProperties.SetName(button,name);return button;}
        datebar.Children.Add(Arrow("\uE76B","上一日期",()=>Shift(-1)));var next=Arrow("\uE76C","下一日期",()=>Shift(1));Grid.SetColumn(next,3);datebar.Children.Add(next);
        var actions=new StackPanel{Orientation=Orientation.Horizontal,Margin=new(10,0,10,0)};actions.Children.Add(Button("回到今天",()=>{selected=CalendarProjection.Now.Date;if(calendarView=="day")focusCurrentTime=true;RenderCalendar(centerToday: true);}));actions.Children.Add(Button(hideCompleted?"切换全部日程":"切换未完成日程",()=>{hideCompleted=!hideCompleted;ShowCalendar();}));Grid.SetColumn(actions,2);datebar.Children.Add(actions);
        var first=calendarView=="week"?selected.Date.AddDays(-(((int)selected.DayOfWeek+6)%7)):selected.Date;
        var label=Text(calendarView=="month"?selected.ToString("yyyy年M月"):calendarView=="week"?$"{first:yyyy-MM-dd} — {first.AddDays(6):MM-dd}":selected.ToString("yyyy-MM-dd dddd"),19);
        label.FontWeight = FontWeights.SemiBold;
        label.TextAlignment = TextAlignment.Center;
        label.VerticalAlignment = VerticalAlignment.Center;
        label.Margin = new(8, 0, 8, 0);
        Grid.SetColumn(label, 1);
        datebar.Children.Add(label);
        Content.Children.Add(datebar);
        if (calendarView == "month") RenderMonth(centerToday);
        else if (calendarView == "week") RenderWeek(first);
        else RenderTimeline(dayLayout!, first, centerToday, offset.HasValue);
        if (offset is { } saved && calendarScroll is { } nextScroll)
        {
            nextScroll.Loaded += (_, _) => Dispatcher.InvokeAsync(() =>
            {
                if (!nextScroll.IsLoaded || calendarScroll != nextScroll) return;
                nextScroll.ScrollToHorizontalOffset(saved.X);
                nextScroll.ScrollToVerticalOffset(saved.Y);
            }, System.Windows.Threading.DispatcherPriority.Loaded);
        }
    }
    Grid BuildCalendarToolbar()
    {
        var views = new StackPanel
        {
            Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Left
        };
        foreach (var (key, caption) in new[] { ("day", "日视图"), ("week", "周视图"), ("month", "月视图") })
        {
            var view = Button(caption, () =>
            {
                calendarView = key;
                ShowCalendar();
            });
            if (key == calendarView)
            {
                view.Background = Brush("#E9F0FF");
                view.Foreground = Brush("#2357CE");
            }
            views.Children.Add(view);
        }

        var commands = new StackPanel
        {
            Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right
        };
        if (calendarView == "day")
        {
            commands.Children.Add(Button(focusCurrentTime ? "查看24小时概览" : "聚焦当前时间", () =>
            {
                focusCurrentTime = !focusCurrentTime;
                ShowCalendar();
            }));
        }

        foreach (var group in new[] { views, commands })
        {
            if (group.Children.Count == 0) continue;
            var last = (Button)group.Children[group.Children.Count - 1];
            last.Margin = new Thickness(last.Margin.Left, last.Margin.Top, 0, last.Margin.Bottom);
        }

        var toolbar = new Grid { Margin = new(0, 0, 0, 14) };
        toolbar.RowDefinitions.Add(new() { Height = GridLength.Auto });
        toolbar.RowDefinitions.Add(new() { Height = GridLength.Auto });
        toolbar.Children.Add(views);
        toolbar.Children.Add(commands);
        void ArrangeGroups()
        {
            const double gap = 12;
            bool fitsOnOneRow = views.DesiredSize.Width + commands.DesiredSize.Width + gap <= toolbar.ActualWidth;
            Grid.SetRow(commands, fitsOnOneRow ? 0 : 1);
        }
        toolbar.Loaded += (_, _) => ArrangeGroups();
        toolbar.SizeChanged += (_, args) =>
        {
            if (args.WidthChanged) ArrangeGroups();
        };
        return toolbar;
    }

    void RenderTimeline(DockPanel layout, DateTime day, bool scrollFromTop, bool preservePosition)
    {
        const double Gutter = 56;
        const double DayEndLabelHeight = 15;
        bool focus = focusCurrentTime && CalendarProjection.Now.Date == day.Date;
        double timelineHeight = focus ? 1920 : 1;
        var workStart = WorkTime(false);
        var workEnd = WorkTime(true);
        var segments = VisibleCalendarItems(day).Select(item =>
            CalendarProjection.Segment(item, day, workStart, workEnd) is { } time
                ? new CalendarTimelineLayout.Segment(item, time.Start, time.End) : null)
            .OfType<CalendarTimelineLayout.Segment>();
        var positions = CalendarTimelineLayout.Arrange(segments);
        double minWidth = Gutter + CalendarTimelineLayout.MinimumWidth(
            positions.Count == 0 ? 0 : positions.Max(item => item.ColumnCount));

        var grid = new Grid();
        grid.ColumnDefinitions.Add(new() { Width = new(Gutter) });
        grid.ColumnDefinitions.Add(new());
        var hours = new Canvas();
        var canvas = new Canvas { ClipToBounds = true, Background = Brushes.White };
        Grid.SetColumn(canvas, 1);
        grid.Children.Add(hours);
        grid.Children.Add(canvas);
        var labels = new TextBlock[25];
        var rules = new Border[25];
        for (int hour = 0; hour <= 24; hour++)
        {
            labels[hour] = Text($"{hour:00}:00", 11, "#64748B");
            rules[hour] = new Border { Height = 1, Background = Brush("#EBEFF6"), IsHitTestVisible = false };
            hours.Children.Add(labels[hour]);
            canvas.Children.Add(rules[hour]);
        }
        var currentTimeLine = new Border
        {
            Background = Brush("#E5484D"), Height = 2, Opacity = .9, IsHitTestVisible = false,
            Visibility = Visibility.Collapsed
        };
        // Cards join the same canvas after this line, so the line needs an explicit
        // higher z-order to stay visible on top of whatever the current time crosses.
        Panel.SetZIndex(currentTimeLine, 5);
        canvas.Children.Add(currentTimeLine);
        var dragBadge = new Border
        {
            Background = Brush("#192C46"), CornerRadius = new(4), Padding = new(8, 3, 8, 3),
            IsHitTestVisible = false, Visibility = Visibility.Collapsed,
            Child = new TextBlock { Foreground = Brushes.White, FontSize = 12, FontWeight = FontWeights.SemiBold }
        };
        Panel.SetZIndex(dragBadge, 20);
        canvas.Children.Add(dragBadge);

        var cards = new List<(Button Button, CalendarTimelineLayout.Card Position)>();
        foreach (var position in positions)
        {
            var item = position.Segment.Item;
            bool before = CalendarProjection.DisplayTime(item.StartAt).Date < day;
            bool after = CalendarProjection.DisplayTime(item.EndAt) > day.AddDays(1);
            string timeLabel = before ? "跨天 · 前一天延续" : after ? "跨天 · 延续到次日"
                : $"{CalendarProjection.DisplayTime(item.StartAt):HH:mm}–{CalendarProjection.DisplayTime(item.EndAt):HH:mm}";
            var card = CalendarEntry(item, item.Title, 15, timeLabel: timeLabel,
                dragHint: "按住卡片拖动：上下改时间，左右调优先级");
            card.FontFamily = FontFamily;
            card.Padding = new(12, 5, 12, 5);
            card.MinHeight = 0;
            if (card.Content is StackPanel stack)
            {
                // Day cards read from their start time: the title sits at the top of the block
                // instead of floating in the middle of a ten hour event.
                stack.VerticalAlignment = VerticalAlignment.Top;
                stack.HorizontalAlignment = HorizontalAlignment.Stretch;
                if (stack.Children[0] is TextBlock title)
                {
                    title.FontSize = 14;
                    title.FontWeight = FontWeights.SemiBold;
                    title.TextAlignment = TextAlignment.Left;
                    title.TextWrapping = TextWrapping.Wrap;
                    title.MaxWidth = double.PositiveInfinity;
                    title.LineHeight = 19;
                    title.LineStackingStrategy = LineStackingStrategy.BlockLineHeight;
                }
                foreach (var meta in stack.Children.OfType<TextBlock>().Skip(1))
                {
                    meta.FontSize = 11;
                    meta.TextAlignment = TextAlignment.Left;
                    meta.MaxWidth = double.PositiveInfinity;
                    meta.Margin = new(0, 2, 0, 0);
                }
            }
            canvas.Children.Add(card);
            cards.Add((card, position));
        }

        var clockLayer = new Canvas { IsHitTestVisible = false, ClipToBounds = true };
        Grid.SetColumnSpan(clockLayer, 2);
        Panel.SetZIndex(clockLayer, 10);
        grid.Children.Add(clockLayer);
        var clockText = Text("", 11, "#D43F48");
        var clockTag = new Border
        {
            Background = Brushes.White, CornerRadius = new(4), Padding = new(4, 2, 4, 2),
            Child = clockText, Visibility = Visibility.Collapsed
        };
        clockLayer.Children.Add(clockTag);
        void UpdateClock()
        {
            var now = CalendarProjection.Now;
            bool current = now.Date == day.Date && grid.Width >= Gutter;
            currentTimeLine.Visibility = clockTag.Visibility = current ? Visibility.Visible : Visibility.Collapsed;
            double y = now.TimeOfDay.TotalHours * timelineHeight / 24;
            for (int hour = 0; hour <= 24; hour++)
                labels[hour].Visibility = current && Math.Abs(timelineHeight * hour / 24 - y) < 13
                    ? Visibility.Hidden : Visibility.Visible;
            if (!current) return;
            currentTimeLine.Width = grid.Width - Gutter;
            Canvas.SetTop(currentTimeLine, y);
            clockText.Text = now.ToString("HH:mm");
            Canvas.SetTop(clockTag, Math.Clamp(y - 8, 0, Math.Max(0, timelineHeight - 15)));
        }
        var clock = new DispatcherTimer { Interval = TimeSpan.FromMinutes(1) };
        clock.Tick += (_, _) => UpdateClock();
        clockLayer.Loaded += (_, _) => { UpdateClock(); clock.Start(); };
        clockLayer.Unloaded += (_, _) => clock.Stop();

        var timelineScroll = new QuietScrollViewer
        {
            Content = grid, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Auto, CanContentScroll = false
        };
        calendarScroll = timelineScroll;
        void ShowBadge(double left,double pointerY,string caption){
            if(dragBadge.Child is not TextBlock text)return;
            text.Text=caption;
            dragBadge.Visibility=Visibility.Visible;
            dragBadge.Measure(new Size(double.PositiveInfinity,double.PositiveInfinity));
            double width=dragBadge.DesiredSize.Width,height=dragBadge.DesiredSize.Height;
            // Long cards start above the viewport, so keep the chip next to the pointer
            // and inside the visible slice of the timeline.
            double top=timelineScroll.VerticalOffset+6;
            double bottom=timelineScroll.VerticalOffset+Math.Max(0,timelineScroll.ViewportHeight)-height-6;
            Canvas.SetLeft(dragBadge,Math.Clamp(left+10,0,Math.Max(0,grid.Width-Gutter-width-4)));
            Canvas.SetTop(dragBadge,Math.Clamp(pointerY-34,top,Math.Max(top,bottom)));
        }
        // Drag wiring needs the scroll viewer for the chip placement, so it runs after it exists.
        foreach (var (card, position) in cards) EnableTimelineDrag(canvas, card, position.Segment.Item, day);
        bool userMoved = preservePosition;
        var animation = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(16) };
        var elapsed = new Stopwatch();
        double TargetOffset()
        {
            double nowY = CalendarProjection.Now.TimeOfDay.TotalHours * timelineHeight / 24;
            return Math.Clamp(nowY - timelineScroll.ViewportHeight / 2, 0, timelineScroll.ScrollableHeight);
        }
        void StopForInput()
        {
            userMoved = true;
            animation.Stop();
        }
        timelineScroll.PreviewMouseWheel += (_, _) => StopForInput();
        timelineScroll.PreviewMouseDown += (_, _) => StopForInput();
        timelineScroll.PreviewKeyDown += (_, _) => StopForInput();
        timelineScroll.Unloaded += (_, _) => animation.Stop();
        animation.Tick += (_, _) =>
        {
            double progress = Math.Min(1, elapsed.Elapsed.TotalMilliseconds / 460);
            timelineScroll.ScrollToVerticalOffset(TargetOffset() * (1 - Math.Pow(1 - progress, 3)));
            if (progress == 1) animation.Stop();
        };
        void CenterNow()
        {
            if (focus && !userMoved && !scrollFromTop && !animation.IsEnabled)
                timelineScroll.ScrollToVerticalOffset(TargetOffset());
        }
        bool animatedReturn = false;
        timelineScroll.Loaded += (_, _) =>
        {
            if (!focus || !scrollFromTop || animatedReturn) return;
            animatedReturn = true;
            Dispatcher.InvokeAsync(() =>
            {
                if (!timelineScroll.IsLoaded || userMoved) return;
                if (!SystemParameters.ClientAreaAnimation)
                {
                    timelineScroll.ScrollToVerticalOffset(TargetOffset());
                    return;
                }
                timelineScroll.ScrollToTop();
                elapsed.Restart();
                animation.Start();
            }, DispatcherPriority.Loaded);
        };

        void UpdateVisibleLabels()
        {
            // A card taller than the viewport keeps its title pinned just below the top edge,
            // so a ten hour block still says what it is while you scroll through it.
            const double StickyInset = 8;
            foreach (var (card, _) in cards)
            {
                if (!double.IsFinite(card.Height) || !double.IsFinite(Canvas.GetTop(card))) continue;
                var stack = (StackPanel)card.Content;
                var title = (TextBlock)stack.Children[0];
                double innerHeight = Math.Max(0, card.Height - card.Padding.Top - card.Padding.Bottom);
                double top = Canvas.GetTop(card) + card.Padding.Top;
                double shownFrom = Math.Clamp(timelineScroll.VerticalOffset - top + StickyInset, 0, innerHeight);
                double shownTo = Math.Clamp(timelineScroll.VerticalOffset + timelineScroll.ViewportHeight - top,
                    shownFrom, innerHeight);
                double shown = shownTo - shownFrom;
                bool showTime = shown >= 36;
                bool showPriority = shown >= 53;
                stack.Margin = new(0, shownFrom, 0, innerHeight - shownTo);
                stack.Children[1].Visibility = showTime ? Visibility.Visible : Visibility.Collapsed;
                stack.Children[2].Visibility = showPriority ? Visibility.Visible : Visibility.Collapsed;
                double titleHeight = shown - (showTime ? 17 : 0) - (showPriority ? 17 : 0);
                title.TextWrapping = titleHeight >= 38 ? TextWrapping.Wrap : TextWrapping.NoWrap;
                title.MaxHeight = Math.Max(19, Math.Floor(titleHeight / 19) * 19);
            }
        }

        void Fit()
        {
            double viewportWidth = timelineScroll.ViewportWidth > 0 ? timelineScroll.ViewportWidth : timelineScroll.ActualWidth;
            double viewportHeight = timelineScroll.ViewportHeight > 0 ? timelineScroll.ViewportHeight : timelineScroll.ActualHeight;
            if (viewportWidth <= 0 || viewportHeight <= 0) return;
            grid.Width = Math.Max(minWidth, viewportWidth);
            timelineHeight = Math.Max(focus ? 1920 : 1, Math.Floor(viewportHeight) - DayEndLabelHeight);
            hours.Height = canvas.Height = timelineHeight + DayEndLabelHeight;
            double available = grid.Width - Gutter;
            for (int hour = 0; hour <= 24; hour++)
            {
                double y = timelineHeight * hour / 24;
                Canvas.SetTop(labels[hour], y);
                Canvas.SetTop(rules[hour], y);
                rules[hour].Width = available;
            }
            foreach (var (card, position) in cards)
            {
                var (left, width) = CalendarTimelineLayout.CardBounds(position, available);
                var (from, to) = (position.Segment.Start, position.Segment.End);
                Canvas.SetLeft(card, left);
                Canvas.SetTop(card, (from - day).TotalHours * timelineHeight / 24);
                card.Width = width;
                card.Height = Math.Max(1, (to - from).TotalHours * timelineHeight / 24);
            }
            UpdateClock();
            UpdateVisibleLabels();
        }
        timelineScroll.Loaded += (_, _) => { Fit(); CenterNow(); };
        timelineScroll.ScrollChanged += (_, args) =>
        {
            if (args.OriginalSource != timelineScroll) return;
            if (args.ViewportWidthChange != 0 || args.ViewportHeightChange != 0) Fit();
            else if (args.VerticalChange != 0) UpdateVisibleLabels();
            if (args.ViewportHeightChange != 0 || args.ExtentHeightChange != 0) CenterNow();
        };
        void EnableTimelineDrag(Canvas canvas,Button card,EventData item,DateTime day)
        {
            if(DragBlocker(item,day) is string reason){ShowDragBlocker(card,reason);return;}
            bool pressed=false,dragging=false,moved=false;
            int mode=0; // 0 undecided, 1 time, 2 priority
            Point pressPoint;double originalTop=0;int previewPriority=item.Priority;DispatcherTimer? arm=null;
            DateTime pendingStart=default;
            void ResetVisual(){
                card.Opacity=1;card.Cursor=Cursors.Arrow;card.Effect=null;
                ApplyPriorityColors(card,item.Priority);
                dragBadge.Visibility=Visibility.Collapsed;
                if(card.IsMouseCaptured)card.ReleaseMouseCapture();
            }
            void Cancel(){
                arm?.Stop();arm=null;
                if(dragging){dragging=false;Canvas.SetTop(card,originalTop);ResetVisual();Status.Text="已取消拖动";}
                pressed=false;
            }
            void BeginDrag(){
                arm?.Stop();arm=null;
                if(!pressed||dragging)return;
                dragging=true;moved=false;mode=0;
                card.CaptureMouse();card.Focus();
                card.Opacity=.94;card.Cursor=Cursors.SizeAll;
                card.Effect=new DropShadowEffect{BlurRadius=22,ShadowDepth=4,Direction=270,Opacity=.32,Color=Colors.Black};
                Status.Text="上下拖动改时间，左右拖动调优先级；Esc 取消";
            }
            card.PreviewMouseLeftButtonDown+=(_,e)=>{
                if(e.ClickCount!=1||pressed)return;
                pressed=true;pressPoint=e.GetPosition(null);originalTop=Canvas.GetTop(card);
                previewPriority=item.Priority;
                // A plain click must still open the detail, so the drag only starts once
                // the pointer actually moves; the timer just clears the pressed state.
                arm=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(110)};
                arm.Tick+=(_,_)=>{arm?.Stop();arm=null;};
                arm.Start();
            };
            card.PreviewMouseMove+=(_,e)=>{
                if(!pressed)return;
                // Window coordinates: the timeline can scroll under the pointer mid-drag,
                // and canvas coordinates would silently cancel the movement out.
                var point=e.GetPosition(null);
                if(!dragging){
                    var delta=point-pressPoint;
                    if(Math.Abs(delta.X)>3||Math.Abs(delta.Y)>3)BeginDrag();
                    if(!dragging)return;
                }
                double dx=point.X-pressPoint.X,dy=point.Y-pressPoint.Y;
                if(mode==0){
                    if(Math.Abs(dx)<6&&Math.Abs(dy)<6)return;
                    mode=Math.Abs(dx)>Math.Abs(dy)?2:1;
                    card.Cursor=mode==2?Cursors.SizeWE:Cursors.SizeNS;
                }
                if(mode==2){
                    previewPriority=Math.Clamp(item.Priority+(int)Math.Round(dx/20),1,20);
                    ApplyPriorityColors(card,previewPriority);
                    if(Math.Abs(dx)>1)moved=true;
                    Status.Text=$"优先级 {previewPriority} / 20，松开保存；Esc 取消";
                    ShowBadge(Canvas.GetLeft(card),point.Y,$"优先级 {previewPriority}");
                    e.Handled=true;
                    return;
                }
                double height=card.Height;
                double top=Math.Clamp(originalTop+dy,0,Math.Max(0,timelineHeight-height));
                Canvas.SetTop(card,top);
                // Shift the original start by the drag delta: cross-day cards are clamped
                // to the viewport, so an absolute position would jump the event.
                int deltaMinutes=(int)Math.Round(dy/timelineHeight*24*60/5)*5;
                if(deltaMinutes!=0)moved=true;
                var start=item.Local(item.StartAt).AddMinutes(deltaMinutes);
                var end=start+(item.EndAt-item.StartAt);
                pendingStart=start;
                Status.Text=$"移动到 {start:HH:mm} — {end:HH:mm}，松开保存；Esc 取消";
                ShowBadge(Canvas.GetLeft(card),point.Y,$"{start:HH:mm} – {end:HH:mm}");
                e.Handled=true;
            };
            card.PreviewMouseLeftButtonUp+=(_,e)=>{
                arm?.Stop();arm=null;pressed=false;
                if(!dragging)return;
                dragging=false;
                bool commit=moved;int priority=previewPriority;var start=pendingStart;
                ResetVisual();
                if(!commit){Status.Text="";return;}
                card.Tag=DateTime.UtcNow;
                if(mode==2){Run(()=>SetPriorityTimelineAsync(item,priority));e.Handled=true;return;}
                // Commit the time computed during the drag: a re-layout (banner, resize)
                // can move the card under the pointer before the button is released.
                Run(()=>MoveTimelineEventAsync(item,start));
                e.Handled=true;
            };
            card.PreviewKeyDown+=(_,e)=>{
                if(dragging&&e.Key==Key.Escape){Cancel();e.Handled=true;return;}
                if(!dragging&&(e.Key==Key.Left||e.Key==Key.Right)){
                    int next=Math.Clamp(item.Priority+(e.Key==Key.Right?1:-1),1,20);
                    if(next!=item.Priority){Run(()=>SetPriorityTimelineAsync(item,next));e.Handled=true;}
                }
            };
            card.LostMouseCapture+=(_,_)=>{if(dragging)Cancel();};
        }

        var hint = Text("按住日程拖动即可改时间，左右拖动调优先级；已完成的日程在详情里恢复后再拖动。", 12, "#64748B", new(0, 7, 0, 0));
        DockPanel.SetDock(hint, Dock.Bottom);
        layout.Children.Add(hint);
        var timelineSurface = Surface(timelineScroll, new(8));
        timelineSurface.Margin = new(0);
        layout.Children.Add(timelineSurface);
    }

    // Dragging edits the series start, so repeating, cross-day and settled entries are
    // excluded — but each one says why instead of quietly ignoring the gesture.
    static string? DragBlocker(EventData item,DateTime day)
    {
        // Repeating and cross-day entries are draggable: the payload keeps the repeat
        // weekdays and the duration, so the series start simply shifts by the delta.
        if(item.CompletedAt!=null)return "已完成的日程不能拖动：请在详情里恢复为未完成。";
        if(item.CancelledAt!=null)return "已废除的日程不能拖动：请在详情里恢复后再改时间。";
        return null;
    }

    void ShowDragBlocker(Button card,string reason)
    {
        card.ToolTip=card.ToolTip is string tip?tip+"\n"+reason:reason;
        card.PreviewMouseLeftButtonDown+=(_,_)=>{
            Status.Text=reason;
            var timer=new DispatcherTimer{Interval=TimeSpan.FromSeconds(4)};
            timer.Tick+=(_,_)=>{timer.Stop();if(Status.Text==reason)Status.Text="";};
            timer.Start();
        };
    }

    // The week view is a list of cards rather than a time grid, so a vertical drag
    // translates pixels into minutes: about two minutes per pixel, snapped to five.
    void EnableWeekDrag(Grid grid,Button card,EventData item,DateTime day)
    {
        if(DragBlocker(item,day) is string reason){ShowDragBlocker(card,reason);return;}
        bool pressed=false,dragging=false;
        Point pressPoint=default;int minutes=0;DispatcherTimer? arm=null;
        var transform=new TranslateTransform();
        void ResetVisual(){
            card.RenderTransform=Transform.Identity;card.Opacity=1;card.Cursor=Cursors.Arrow;card.Effect=null;
            if(card.IsMouseCaptured)card.ReleaseMouseCapture();
        }
        void Cancel(){
            arm?.Stop();arm=null;
            if(dragging){dragging=false;minutes=0;ResetVisual();Status.Text="已取消拖动";}
            pressed=false;
        }
        void BeginDrag(){
            arm?.Stop();arm=null;
            if(!pressed||dragging)return;
            dragging=true;minutes=0;
            card.CaptureMouse();card.Focus();
            card.Opacity=.94;card.Cursor=Cursors.SizeNS;
            card.Effect=new DropShadowEffect{BlurRadius=18,ShadowDepth=3,Direction=270,Opacity=.3,Color=Colors.Black};
            card.RenderTransform=transform;
            Status.Text="上下拖动改时间；Esc 取消";
        }
        card.PreviewMouseLeftButtonDown+=(_,e)=>{
            if(e.ClickCount!=1||pressed)return;
            pressed=true;pressPoint=e.GetPosition(null);minutes=0;
            arm=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(110)};
            arm.Tick+=(_,_)=>{arm?.Stop();arm=null;};
            arm.Start();
        };
        card.PreviewMouseMove+=(_,e)=>{
            if(!pressed)return;
            var point=e.GetPosition(null);
            if(!dragging){
                var delta=point-pressPoint;
                if(Math.Abs(delta.X)>3||Math.Abs(delta.Y)>3)BeginDrag();
                if(!dragging)return;
            }
            var start=item.Local(item.StartAt);
            var duration=item.EndAt-item.StartAt;
            var target=start.AddMinutes((int)Math.Round((point.Y-pressPoint.Y)*2/5)*5);
            var latest=day.Date.AddDays(1)-duration;
            if(target<day.Date)target=day.Date;
            if(target>latest)target=latest;
            minutes=(int)Math.Round((target-start).TotalMinutes);
            transform.Y=minutes/2.0;
            Status.Text=$"移动到 {target:HH:mm} — {target+duration:HH:mm}，松开保存；Esc 取消";
            e.Handled=true;
        };
        card.PreviewMouseLeftButtonUp+=(_,e)=>{
            arm?.Stop();arm=null;pressed=false;
            if(!dragging)return;
            dragging=false;
            int committed=minutes;
            ResetVisual();
            if(committed==0){Status.Text="";return;}
            card.Tag=DateTime.UtcNow;
            var start=item.Local(item.StartAt).AddMinutes(committed);
            Run(()=>MoveTimelineEventAsync(item,start));
            e.Handled=true;
        };
        card.PreviewKeyDown+=(_,e)=>{if(dragging&&e.Key==Key.Escape){Cancel();e.Handled=true;}};
        card.LostMouseCapture+=(_,_)=>{if(dragging)Cancel();};
    }

    // The server does not echo the source idea on events, so the local idea projection
    // is the only place that still knows which idea this event was arranged from.
    string? SourceIdeaIdFor(EventData item)
    {
        var parent=item.Id.Split('~')[0];
        if(item.Extra is { } extra&&extra.TryGetValue("source_idea_id",out var value)&&value.ValueKind==System.Text.Json.JsonValueKind.String)
            return value.GetString();
        return Repository.Current?.Ideas.FirstOrDefault(idea=>idea.ArrangedEventId==parent)?.Id;
    }

    async Task SetPriorityTimelineAsync(EventData item,int priority)
    {
        await Repository.SetPriorityQueuedAsync(item,priority);
        await Repository.FlushSyncAsync();
        Status.Text=$"优先级 {priority}";
        ShowCalendar();
    }

    async Task MoveTimelineEventAsync(EventData item,DateTime start)
    {
        var duration=item.EndAt-item.StartAt;
        var newStart=item.At(start);
        var payload=new CalendarEventPayload{
            Title=item.Title,Type=item.Type,StartAt=newStart,EndAt=newStart+duration,Timezone=item.Timezone,
            SkipWeekends=item.SkipWeekends,WorkdayOnly=item.WorkdayOnly,RepeatWeekdays=item.RepeatWeekdays,
            ReminderOffsetsMinutes=item.ReminderOffsetsMinutes,ReferenceLinks=item.ReferenceLinks,
            LocationText=item.LocationText,LocationUrl=item.LocationUrl,Note=item.Note,Position=item.Position,
            Platform=item.Platform,MeetingUrl=item.MeetingUrl,RoomNumber=item.RoomNumber,Source=item.Source??"manual",
            Priority=item.Priority,SourceIdeaId=SourceIdeaIdFor(item)};
        var entity=await Repository.SaveEventQueuedAsync(payload,item.Id);
        await Repository.FlushSyncAsync();
        var rejected=Repository.FailedSyncItem(entity);
        if(rejected?.Status==409){
            if(!Confirm("时间冲突","这段时间与已有日程重叠：\n"+string.Join("\n",rejected.ConflictTitles),"仍然移动","取消")){ShowCalendar();return;}
            await Repository.ConfirmOverlapAsync(rejected);
            await Repository.FlushSyncAsync();
        }else if(rejected!=null){
            Status.Text=rejected.Error??"移动未同步，请稍后重试。";return;
        }
        Status.Text="已移动日程";
        ShowCalendar();
    }
}
