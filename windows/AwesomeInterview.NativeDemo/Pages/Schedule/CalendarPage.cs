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
        Begin(PageRoute.Calendar,"日历与日程","日历与日程","用日、周、月视图查看你的安排");if(NeedAccount())return;
        var toolbar = BuildCalendarToolbar();
        Content.Children.Add(toolbar);
        AddSyncStatus();
        var datebar=new Grid{Margin=new(0,0,0,16)};
        datebar.ColumnDefinitions.Add(new(){Width=new(44)});datebar.ColumnDefinitions.Add(new());datebar.ColumnDefinitions.Add(new(){Width=GridLength.Auto});datebar.ColumnDefinitions.Add(new(){Width=new(44)});
        void Shift(int direction){selected=calendarView=="month"?selected.AddMonths(direction):selected.AddDays(direction*(calendarView=="week"?7:1));ShowCalendar();}
        Button Arrow(string glyph,string name,Action action){var button=Button("",action);button.Content=new TextBlock{Text=glyph,FontFamily=new("Segoe MDL2 Assets"),FontSize=16};button.Padding=new(8);button.Margin=new(0);System.Windows.Automation.AutomationProperties.SetName(button,name);return button;}
        datebar.Children.Add(Arrow("\uE76B","上一日期",()=>Shift(-1)));var next=Arrow("\uE76C","下一日期",()=>Shift(1));Grid.SetColumn(next,3);datebar.Children.Add(next);
        var actions=new StackPanel{Orientation=Orientation.Horizontal,Margin=new(10,0,10,0)};actions.Children.Add(Button("回到今天",()=>{selected=CalendarProjection.Now.Date;if(calendarView=="day")focusCurrentTime=true;RenderCalendar(centerToday: true);}));actions.Children.Add(Button(hideCompleted?"切换全部日程":"切换未完成日程",()=>{hideCompleted=!hideCompleted;ShowCalendar();}));Grid.SetColumn(actions,2);datebar.Children.Add(actions);
        var first=calendarView=="week"?selected.Date.AddDays(-(((int)selected.DayOfWeek+6)%7)):selected.Date;
        var label=Text(calendarView=="month"?selected.ToString("yyyy年M月"):calendarView=="week"?$"{first:yyyy-MM-dd} — {first.AddDays(6):MM-dd}":selected.ToString("yyyy-MM-dd dddd"),19);
        label.FontWeight=FontWeights.SemiBold;label.HorizontalAlignment=HorizontalAlignment.Center;label.VerticalAlignment=VerticalAlignment.Center;label.Margin=new(0,0,0,12);Content.Children.Add(label);Content.Children.Add(datebar);
        if(calendarView=="month")RenderMonth(centerToday);else if(calendarView=="week")RenderWeek(first);else RenderTimeline(first, centerToday, offset.HasValue);
        if (offset is { } saved && calendarScroll is { } nextScroll)
        {
            nextScroll.Loaded += (_, _) => Dispatcher.InvokeAsync(() =>
            {
                if (!nextScroll.IsLoaded || calendarScroll != nextScroll) return;
                nextScroll.ScrollToHorizontalOffset(saved.X);
                nextScroll.ScrollToVerticalOffset(saved.Y);
            }, System.Windows.Threading.DispatcherPriority.Loaded);
        }
        Content.HorizontalAlignment=HorizontalAlignment.Center;
        void ResizeCalendar(){Content.Width=Math.Max(560,Viewport.ActualWidth*(calendarView=="day"?.88:1));}
        TrackViewportSize(toolbar, ResizeCalendar);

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
        commands.Children.Add(Button("刷新日历", () => Run(Repository.RefreshCalendarAsync)));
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

    void RenderTimeline(DateTime first, bool scrollFromTop, bool preservePosition)
    {
        bool focus=focusCurrentTime&&CalendarProjection.Now.Date==first.Date;
        double span=24;double startHour=0;double timelineHeight=focus?1920:Math.Max(340,Viewport.ActualHeight-230);
        var grid=new Grid{MinWidth=420};grid.ColumnDefinitions.Add(new(){Width=new(52)});grid.ColumnDefinitions.Add(new());
        var hours=new Canvas{Height=timelineHeight,Margin=new(0,38,0,0)};for(int h=0;h<=span;h++){var tick=first.AddHours(startHour+h);var t=Text(tick.ToString("HH:mm")+(tick.Date<first.Date?" 前日":tick.Date>first.Date?" 次日":""),10,"#8492A6");Canvas.SetTop(t,h*timelineHeight/span);hours.Children.Add(t);}grid.Children.Add(hours);
        {
            var day=first.Date;var column=new DockPanel();Grid.SetColumn(column,1);grid.Children.Add(column);
            var title=Text(day.ToString("ddd M/d"),12,day==CalendarProjection.Now.Date?"#285DDD":"#64748B",new(4,0,4,0));title.Height=38;title.Padding=new(0,9,0,0);title.HorizontalAlignment=HorizontalAlignment.Center;DockPanel.SetDock(title,Dock.Top);column.Children.Add(title);
            var canvas=new Canvas{Height=timelineHeight,ClipToBounds=true,Background=Brushes.White};column.Children.Add(canvas);
            for(int h=0;h<=span;h++){var line=new Border{Height=1,Background=Brush("#EBEFF6")};Canvas.SetTop(line,h*timelineHeight/span);canvas.Children.Add(line);line.SetBinding(FrameworkElement.WidthProperty,new System.Windows.Data.Binding("ActualWidth"){Source=canvas});}
            var items=EventsFor(day).Where(e=>!hideCompleted||e.CompletedAt==null).ToList();
            // Recalculate lanes from visible entries, so hidden completed events never leave empty columns.
            // Overlapping events always get distinct lanes; priority decides who is placed leftmost.
            var segments=new List<(EventData Item,DateTime From,DateTime To)>();
            foreach(var item in items.OrderBy(entry=>entry.StartAt)){var segment=CalendarProjection.Segment(item,day,WorkTime(false),WorkTime(true));if(segment==null)continue;var (from,to)=segment.Value;segments.Add((item,from,to));}
            var placed=new List<(EventData Item,int Lane,DateTime Start,DateTime End)>();
            int laneCount=0,index=0;
            while(index<segments.Count){
                var cluster=new List<(EventData Item,DateTime From,DateTime To)>{segments[index]};
                var clusterEnd=segments[index].To;
                int next=index+1;
                while(next<segments.Count&&segments[next].From<clusterEnd){cluster.Add(segments[next]);if(segments[next].To>clusterEnd)clusterEnd=segments[next].To;next++;}
                var lanes=new List<List<(DateTime From,DateTime To,int Priority)>>();
                foreach(var segment in cluster.OrderByDescending(entry=>entry.Item.Priority)
                    .ThenBy(entry=>entry.Item.PriorityOrder??"",StringComparer.Ordinal)
                    .ThenBy(entry=>entry.From)){
                    int firstLane=0;
                    for(int lane=0;lane<lanes.Count;lane++)
                        if(lanes[lane].Any(entry=>entry.From<segment.To&&segment.From<entry.To&&entry.Priority>segment.Item.Priority))firstLane=Math.Max(firstLane,lane+1);
                    int target=firstLane;
                    while(target<lanes.Count&&lanes[target].Any(entry=>entry.From<segment.To&&segment.From<entry.To))target++;
                    if(target==lanes.Count)lanes.Add(new());
                    lanes[target].Add((segment.From,segment.To,segment.Item.Priority));
                    placed.Add((segment.Item,target+laneCount,segment.From,segment.To));
                }
                laneCount+=lanes.Count;
                index=next;
            }
            var laneWidths=new double[laneCount];
            var cards=new List<(Button Card,int Lane,double MinWidth)>();
            foreach(var row in placed){
                var item=row.Item;
                bool before=CalendarProjection.DisplayTime(item.StartAt).Date<day;
                bool after=CalendarProjection.DisplayTime(item.EndAt)>day.AddDays(1);
                string timeLabel=before?"跨天 · 前一天延续":after?"跨天 · 延续到次日":$"{CalendarProjection.DisplayTime(item.StartAt):HH:mm}–{CalendarProjection.DisplayTime(item.EndAt):HH:mm}";
                bool showRows=(row.End-row.Start).TotalMinutes>=40;
                var card=CalendarEntry(item,item.Title,15,compact:true,showMeta:showRows,timeLabel:timeLabel);
                card.FontFamily=FontFamily;card.Padding=new(12,3,12,3);card.MinHeight=0;
                card.Measure(new Size(double.PositiveInfinity,double.PositiveInfinity));
                double minWidth=item.Title.Trim().Length<=6?72:96;
                laneWidths[row.Lane]=Math.Max(laneWidths[row.Lane],Math.Clamp(card.DesiredSize.Width,minWidth,260));
                card.Height=Math.Clamp((row.End-row.Start).TotalHours*timelineHeight/span,24,timelineHeight);
                if(card.Content is StackPanel stack&&stack.Children.Count>1){
                    if(card.Height<42)for(int child=1;child<stack.Children.Count;child++)stack.Children[child].Visibility=Visibility.Collapsed;
                    else if(card.Height<64&&stack.Children.Count>2)stack.Children[2].Visibility=Visibility.Collapsed;
                }
                Canvas.SetTop(card,(row.Start-day).TotalHours*timelineHeight/span);
                canvas.Children.Add(card);cards.Add((card,row.Lane,minWidth));
                EnableTimelineDrag(canvas,card,item,day);
            }
            double[] offsets=new double[laneWidths.Length];
            for(int i=1;i<offsets.Length;i++)offsets[i]=offsets[i-1]+laneWidths[i-1]+10;
            foreach(var (card,lane,minWidth) in cards){card.Width=Math.Clamp(card.DesiredSize.Width,minWidth,laneWidths[lane]);Canvas.SetLeft(card,8+offsets[lane]);}
            if(laneWidths.Length>0)grid.MinWidth=Math.Max(grid.MinWidth,52+laneWidths.Sum()+laneWidths.Length*10+8);

        }
        var clockLayer=new Canvas{IsHitTestVisible=false,Margin=new(0,38,0,0),ClipToBounds=true};
        Grid.SetColumnSpan(clockLayer,2);Panel.SetZIndex(clockLayer,10);grid.Children.Add(clockLayer);
        void UpdateClock(){
            clockLayer.Children.Clear();var now=CalendarProjection.Now;if(now.Date!=first.Date)return;
            double y=now.TimeOfDay.TotalHours*timelineHeight/24;double width=Math.Max(0,clockLayer.ActualWidth-52);const double left=52;
            var line=new Border{Background=Brush("#E5484D"),Height=1,Width=width,Opacity=.75};Canvas.SetTop(line,y);Canvas.SetLeft(line,left);clockLayer.Children.Add(line);
            var tag=new Border{Background=Brushes.White,CornerRadius=new(4),Padding=new(4,2,4,2),Child=Text(now.ToString("HH:mm"),11,"#D43F48")};
            Canvas.SetTop(tag,Math.Clamp(y-20,0,timelineHeight-24));Canvas.SetLeft(tag,0);clockLayer.Children.Add(tag);
        }
        var clock=new System.Windows.Threading.DispatcherTimer{Interval=TimeSpan.FromMinutes(1)};clock.Tick+=(_,_)=>UpdateClock();clockLayer.Loaded+=(_,_)=>{UpdateClock();clock.Start();};clockLayer.Unloaded+=(_,_)=>clock.Stop();clockLayer.SizeChanged+=(_,_)=>UpdateClock();
        var timelineScroll=new QuietScrollViewer{Content=grid,Height=Math.Max(260,Viewport.ActualHeight-220),VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Auto,CanContentScroll=false};
        calendarScroll = timelineScroll;
        bool userMoved = preservePosition;
        var animation = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromMilliseconds(16) };
        var elapsed = new Stopwatch();
        double TargetOffset()
        {
            double nowY = 38 + CalendarProjection.Now.TimeOfDay.TotalHours * timelineHeight / 24;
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
        timelineScroll.SizeChanged+=(_,_)=>grid.Width=Math.Max(grid.MinWidth,timelineScroll.ActualWidth);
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
            timelineScroll.Dispatcher.InvokeAsync(() =>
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
            }, System.Windows.Threading.DispatcherPriority.Loaded);
        };
        void StickyTitles()
        {
            foreach(var column in grid.Children.OfType<DockPanel>())
            foreach(var canvas in column.Children.OfType<Canvas>())
            foreach(var button in canvas.Children.OfType<Button>())
            if(button.Content is StackPanel stack&&stack.Children.Count>0&&stack.Children[0] is TextBlock title)
            {
                double innerHeight=Math.Max(0,button.Height-button.Padding.Top-button.Padding.Bottom);
                double top=38+Canvas.GetTop(button)+button.Padding.Top;
                double visibleStart=Math.Clamp(timelineScroll.VerticalOffset-top,0,innerHeight);
                double visibleEnd=Math.Clamp(timelineScroll.VerticalOffset+timelineScroll.ViewportHeight-top,visibleStart,innerHeight);
                double currentY=38+CalendarProjection.Now.TimeOfDay.TotalHours*timelineHeight/24;
                double center=top+(visibleStart+visibleEnd)/2;
                double shift=CalendarProjection.Now.Date==first.Date&&Math.Abs(center-currentY)<26&&visibleEnd-visibleStart>90?-30:0;
                title.Margin=new(0,Math.Max(0,visibleStart+shift),0,Math.Max(0,innerHeight-visibleEnd-shift));
            }
        }
        timelineScroll.SizeChanged+=(_,_)=>StickyTitles();timelineScroll.ScrollChanged+=(_,_)=>StickyTitles();timelineScroll.Loaded+=(_,_)=>{CenterNow();StickyTitles();};
        TrackViewportSize(timelineScroll, CenterNow);
        void EnableTimelineDrag(Canvas canvas,Button card,EventData item,DateTime day)
        {
            if(item.RepeatWeekdays.Count>0||item.Id.Contains('~')||item.CompletedAt!=null||item.CancelledAt!=null)return;
            if(item.Local(item.StartAt).Date!=day.Date||item.Local(item.EndAt).Date!=day.Date)return;
            bool pressed=false,dragging=false,moved=false,priorityMode=false;
            Point pressPoint;double grabOffset=0,originalTop=0;int previewPriority=item.Priority;DispatcherTimer? hold=null;
            void ResetVisual(){
                card.Opacity=1;card.Cursor=Cursors.Arrow;ApplyPriorityColors(card,item.Priority);
                if(card.IsMouseCaptured)card.ReleaseMouseCapture();
            }
            void Cancel(){
                hold?.Stop();hold=null;
                if(dragging){dragging=false;Canvas.SetTop(card,originalTop);ResetVisual();Status.Text="";}
                pressed=false;
            }
            card.PreviewMouseLeftButtonDown+=(_,e)=>{
                if(e.ClickCount!=1||pressed)return;
                pressed=true;pressPoint=e.GetPosition(card);originalTop=Canvas.GetTop(card);grabOffset=pressPoint.Y;previewPriority=item.Priority;priorityMode=false;
                hold=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(420)};
                hold.Tick+=(_,_)=>{
                    hold?.Stop();hold=null;
                    if(!pressed)return;
                    dragging=true;moved=false;card.CaptureMouse();card.Focus();card.Opacity=.8;card.Cursor=Cursors.SizeAll;
                    Status.Text="上下拖动改时间，左右拖动调优先级；Esc 取消";
                };
                hold.Start();
            };
            card.PreviewMouseMove+=(_,e)=>{
                if(!pressed||!dragging){
                    if(pressed){var delta=e.GetPosition(card)-pressPoint;if(Math.Abs(delta.X)>12||Math.Abs(delta.Y)>12){hold?.Stop();hold=null;pressed=false;}}
                    return;
                }
                var relative=e.GetPosition(card);
                double dx=relative.X-pressPoint.X;
                double dy=relative.Y-pressPoint.Y;
                if(!priorityMode&&Math.Abs(dx)>8&&Math.Abs(dx)>Math.Abs(dy)){priorityMode=true;card.Cursor=Cursors.SizeWE;}
                if(priorityMode){
                    int delta=(int)Math.Round(dx/20);
                    previewPriority=Math.Clamp(item.Priority+delta,1,20);
                    ApplyPriorityColors(card,previewPriority);
                    if(Math.Abs(dx)>1)moved=true;
                    Status.Text=$"优先级 {previewPriority} / 20，松开保存；Esc 取消";
                    e.Handled=true;
                    return;
                }
                double height=Math.Max(24,card.Height);
                double top=Math.Clamp(e.GetPosition(canvas).Y-grabOffset,0,Math.Max(0,timelineHeight-height));
                if(Math.Abs(top-originalTop)>1)moved=true;
                Canvas.SetTop(card,top);
                int minutes=(int)Math.Round(top/timelineHeight*24*60/5)*5;
                var start=day.AddMinutes(Math.Clamp(minutes,0,24*60-5));
                var end=start+(item.EndAt-item.StartAt);
                Status.Text=$"移动到 {start:HH:mm} — {end:HH:mm}，松开保存";
                e.Handled=true;
            };
            card.PreviewMouseLeftButtonUp+=(_,e)=>{
                hold?.Stop();hold=null;pressed=false;
                if(!dragging)return;
                dragging=false;
                if(priorityMode){
                    ResetVisual();
                    if(!moved){Status.Text="";return;}
                    card.Tag=DateTime.UtcNow;
                    int next=previewPriority;
                    Run(()=>SetPriorityTimelineAsync(item,next));
                    e.Handled=true;
                    return;
                }
                ResetVisual();
                if(!moved){Status.Text="";return;}
                double top=Canvas.GetTop(card);
                int minutes=(int)Math.Round(top/timelineHeight*24*60/5)*5;
                var start=day.AddMinutes(Math.Clamp(minutes,0,24*60-5));
                card.Tag=DateTime.UtcNow;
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

        var timelineSurface = Surface(timelineScroll,new(8));
        Content.Children.Add(timelineSurface);
        Content.Children.Add(Text("长按后上下拖动改时间、左右拖动调优先级；重复任务请在详情中编辑整个系列。",12,"#8492A6",new(0,8,0,0)));
        bool fitting = false;
        void Fit()
        {
            if (fitting || Viewport.ViewportHeight <= 0) return;
            fitting = true;
            try
            {
                double used = 0;
                foreach (UIElement child in Content.Children)
                {
                    if (child == timelineSurface || child is not FrameworkElement element) continue;
                    used += element.ActualHeight + element.Margin.Top + element.Margin.Bottom;
                }
                double surfaceChrome = timelineSurface.Margin.Top + timelineSurface.Margin.Bottom +
                    timelineSurface.Padding.Top + timelineSurface.Padding.Bottom + 2;
                timelineScroll.Height = Math.Max(220, Viewport.ViewportHeight - used - surfaceChrome - 4);
                CenterNow();
            }
            finally { fitting = false; }
        }
        TrackViewportSize(timelineSurface, Fit);
        timelineSurface.Loaded += (_, _) => Dispatcher.InvokeAsync(Fit, System.Windows.Threading.DispatcherPriority.Loaded);
        Dispatcher.InvokeAsync(Fit, System.Windows.Threading.DispatcherPriority.Loaded);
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
            Priority=item.Priority};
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
