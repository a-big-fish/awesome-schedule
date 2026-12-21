using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SchedulePages
{
    event Action<DateTimeOffset>? DeadlineColorsChanged;

    string? autoPrioritySignature;

    internal void RefreshDeadlineColors()
    {
        var now = DateTimeOffset.UtcNow;
        DeadlineColorsChanged?.Invoke(now);
        RefreshAutoPriority(now);
    }

    // Deadline-driven priority 21-30 only changes when an event crosses a threshold.
    // Re-render only when the visible signature changes so the hourly tick and foreground
    // activation refresh text and ordering without resetting the selected view or scroll.
    void RefreshAutoPriority(DateTimeOffset now)
    {
        if (Route != PageRoute.Calendar) return;
        if (System.Windows.Input.Mouse.Captured != null) return;
        if (AutoPrioritySignature(now) == autoPrioritySignature) return;
        RenderCalendar(preservePosition: true);
    }

    string AutoPrioritySignature(DateTimeOffset now)
    {
        if (Repository.Current == null) return "";
        var days = calendarView switch
        {
            "week" => WeekDays(),
            "month" => MonthDays(),
            _ => new[] { selected.Date }
        };
        var items = days.SelectMany(VisibleCalendarItems);
        return CalendarAutoPriority.Signature(items, now);
    }

    IEnumerable<DateTime> WeekDays()
    {
        var first = selected.Date.AddDays(-(((int)selected.DayOfWeek + 6) % 7));
        for (int offset = 0; offset < 7; offset++) yield return first.AddDays(offset);
    }

    IEnumerable<DateTime> MonthDays()
    {
        var monthStart = new DateTime(selected.Year, selected.Month, 1);
        var first = monthStart.AddDays(-(((int)monthStart.DayOfWeek + 6) % 7));
        for (int week = 0; week < 6; week++)
        {
            var start = first.AddDays(week * 7);
            if (start >= monthStart.AddMonths(1)) break;
            for (int offset = 0; offset < 7; offset++) yield return start.AddDays(offset);
        }
    }

    // Register only active, non-recurring event visuals while they are loaded.
    // An hourly/foreground refresh touches only the background when its band changes.
    internal void TrackDeadlineBackground(FrameworkElement element, EventData item, Action<string?> paint)
    {
        if (!CalendarDeadlinePalette.AppliesTo(item)) return;
        string? current = CalendarDeadlinePalette.For(item, DateTimeOffset.UtcNow);
        paint(current);
        void Refresh(DateTimeOffset now)
        {
            string? next = CalendarDeadlinePalette.For(item, now);
            if (next == current) return;
            current = next;
            paint(next);
        }
        element.Loaded += (_, _) =>
        {
            Refresh(DateTimeOffset.UtcNow);
            DeadlineColorsChanged += Refresh;
        };
        element.Unloaded += (_, _) => DeadlineColorsChanged -= Refresh;
    }

    static void ApplyPriorityColors(Button card, EventData item, int priority)
    {
        var colors = CalendarPriorityPalette.For(priority);
        string? deadline = CalendarDeadlinePalette.For(item, DateTimeOffset.UtcNow);
        card.Background = deadline == null ? colors.Background : Brush(deadline);
        card.BorderBrush = colors.Accent;
    }

    Border EventSurface(EventData item, UIElement child, Thickness? padding = null)
    {
        var surface = Surface(child, padding);
        TrackDeadlineBackground(surface, item, color =>
            surface.Background = color == null ? System.Windows.Media.Brushes.White : Brush(color));
        return surface;
    }

    static string EventTooltip(EventData item,string? dragHint=null)
    {
        var lines=new List<string>{item.Title,$"{item.Local(item.StartAt):MM-dd HH:mm} — {item.Local(item.EndAt):MM-dd HH:mm}",$"类型：{TypeLabel(item.Type)} · 优先级 {CalendarAutoPriority.Effective(item, DateTimeOffset.UtcNow)}"};
        if(!string.IsNullOrWhiteSpace(item.LocationText))lines.Add($"地点：{item.LocationText}");
        if(!string.IsNullOrWhiteSpace(item.RoomNumber))lines.Add($"会议号：{item.RoomNumber}");
        if(!string.IsNullOrWhiteSpace(item.Note)){
            var note=ScheduleNoteImages.TextPreview(item.Note).Trim();
            lines.Add($"备注：{(note.Length>90?note[..90]+"…":note)}");
        }
        if(dragHint!=null)lines.Add(dragHint);
        return string.Join("\n",lines);
    }

    internal Button CalendarEntry(EventData item,string title,double size,bool showMeta=true,string? timeLabel=null,string? dragHint=null)
    {
        Button? button=null;
        button=Button("",()=>{
            if(button!.Tag is DateTime stamp&&(DateTime.UtcNow-stamp).TotalSeconds<2){button.Tag=null;return;}
            ShowEventDetail(item);
        });
        var stack=new StackPanel{VerticalAlignment=VerticalAlignment.Center};
        var titleBlock=new TextBlock{Text=title,FontSize=size,FontWeight=FontWeights.Medium,TextTrimming=TextTrimming.CharacterEllipsis,TextAlignment=TextAlignment.Center,MaxWidth=240};
        stack.Children.Add(titleBlock);
        if(showMeta){
            var timeText=new TextBlock{Text=timeLabel??$"{item.Local(item.StartAt):HH:mm}–{item.Local(item.EndAt):HH:mm}",FontSize=10,Foreground=Brush("#52647D"),TextTrimming=TextTrimming.CharacterEllipsis,TextAlignment=TextAlignment.Center,Margin=new(0,2,0,0),MaxWidth=180};
            var priorityText=new TextBlock{Text=$"优先级 {CalendarAutoPriority.Effective(item, DateTimeOffset.UtcNow)}",FontSize=10,Foreground=Brush("#52647D"),TextAlignment=TextAlignment.Center,Margin=new(0,1,0,0),MaxWidth=140};
            stack.Children.Add(timeText);stack.Children.Add(priorityText);
        }
        button.Content=stack;
        if (item.CancelledAt != null || item.CompletedAt != null)
        {
            bool cancelled = item.CancelledAt != null;
            button.Background = Brush(cancelled ? "#F9E9E9" : "#EFF2F5");
            button.BorderBrush = Brush(cancelled ? "#BA7B80" : "#8492A6");
        }
        else
        {
            ApplyPriorityColors(button, item, item.Priority);
            TrackDeadlineBackground(button, item, color =>
                button.Background = color == null ? CalendarPriorityPalette.For(item.Priority).Background : Brush(color));
        }
        button.BorderThickness=new(3,0,0,0);
        button.HorizontalContentAlignment=HorizontalAlignment.Stretch;
        button.VerticalContentAlignment=VerticalAlignment.Stretch;
        button.Margin=new(0);
        button.ToolTip=EventTooltip(item,dragHint);
        System.Windows.Automation.AutomationProperties.SetName(button,$"{item.Title}，优先级 {CalendarAutoPriority.Effective(item, DateTimeOffset.UtcNow)}");
        return button;
    }

    void OpenCalendarDay(DateTime day){selected=day;calendarView="day";ShowCalendar();}
    IEnumerable<EventData> VisibleCalendarItems(DateTime day)=>EventsFor(day).Where(item=>!hideCompleted||item.CompletedAt==null);
    QuietScrollViewer AddCalendarScroller(Grid grid,bool horizontal)
    {
        var scroll=new QuietScrollViewer{Content=grid,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=horizontal?ScrollBarVisibility.Auto:ScrollBarVisibility.Disabled};
        calendarScroll = scroll;
        void Resize(){scroll.MaxHeight=Math.Max(270,Viewport.ActualHeight-184);}
        TrackViewportSize(scroll, Resize);
        scroll.SizeChanged+=(_,_)=>grid.Width=Math.Max(grid.MinWidth,scroll.ActualWidth);
        Content.Children.Add(Surface(scroll,new(8)));
        return scroll;
    }

    void RenderWeek(DateTime first)
    {
        var grid=new Grid{MinWidth=7*138, Background=System.Windows.Media.Brushes.Transparent};
        for(int i=0;i<7;i++)grid.ColumnDefinitions.Add(new());
        var days=Enumerable.Range(0,7).Select(i=>first.AddDays(i)).ToList();
        var dayItems=days.Select(day=>VisibleCalendarItems(day).OrderBy(item=>item.StartAt).ToList()).ToList();
        var keys=new List<string>();
        var now=DateTimeOffset.UtcNow;
        foreach(var item in dayItems.SelectMany(list=>list)
            .OrderByDescending(item=>CalendarAutoPriority.Effective(item,now)).ThenByDescending(item=>item.Priority)
            .ThenBy(item=>item.StartAt).ThenBy(item=>item.Id,StringComparer.Ordinal))
            if(!keys.Contains(item.Id.Split('~')[0]))keys.Add(item.Id.Split('~')[0]);
        grid.RowDefinitions.Add(new(){Height=GridLength.Auto});
        for(int row=0;row<Math.Max(1,keys.Count);row++)grid.RowDefinitions.Add(new(){Height=GridLength.Auto});
        for(int i=0;i<7;i++){
            var day=days[i];
            var column=new Border{BorderBrush=Brush("#E4EAF2"),BorderThickness=new(0,0,i==6?0:1,0),IsHitTestVisible=false};
            Grid.SetColumn(column,i);Grid.SetRow(column,0);Grid.SetRowSpan(column,Math.Max(1,keys.Count+1));grid.Children.Add(column);
            var date=Button($"{Weekdays[i]}  {day:M/d}",()=>OpenCalendarDay(day));
            date.Margin=new(8,6,8,8);date.Padding=new(8,6,8,6);date.MinHeight=36;
            if(day==CalendarProjection.Now.Date){date.Background=Brush("#285DDD");date.Foreground=Brush("#FFFFFF");}
            Grid.SetColumn(date,i);Grid.SetRow(date,0);grid.Children.Add(date);
        }
        for(int i=0;i<7;i++){
            var day=days[i];
            var seen=new HashSet<string>(StringComparer.Ordinal);
            foreach(var item in dayItems[i]){
                var key=item.Id.Split('~')[0];
                if(!seen.Add(key))continue;
                int row=keys.IndexOf(key)+1;
                if(row<=0)continue;
                bool before=CalendarProjection.DisplayTime(item.StartAt)<day;
                bool after=CalendarProjection.DisplayTime(item.EndAt)>day.AddDays(1);
                var card=CalendarEntry(item,item.Title,13,dragHint:"长按编辑时间和优先级");
                var label=new StackPanel();
                label.Children.Add(Text(before?"跨天 · 前一天延续":after?"跨天 · 延续到次日":$"{CalendarProjection.DisplayTime(item.StartAt):HH:mm} — {CalendarProjection.DisplayTime(item.EndAt):HH:mm}",11,"#52647D"));
                label.Children.Add(new TextBlock{Text=item.Title,TextWrapping=TextWrapping.Wrap,TextTrimming=TextTrimming.CharacterEllipsis,MaxHeight=38,FontSize=13,FontWeight=FontWeights.SemiBold,Margin=new(0,5,0,0)});
                label.Children.Add(Text($"{TypeLabel(item.Type)} · 优先级 {CalendarAutoPriority.Effective(item,now)}",10,"#52647D",new(0,2,0,0)));
                card.Content=label;card.Padding=new(9,8,9,8);card.Margin=new(8,2,8,8);
                Grid.SetColumn(card,i);Grid.SetRow(card,row);grid.Children.Add(card);
                EnableCalendarDrag(grid, card, item, day);
            }
            if(dayItems[i].Count==0){
                var empty=Text("暂无安排",12,"#64748B",new(10,4,0,8));
                empty.IsHitTestVisible=false;
                Grid.SetColumn(empty,i);Grid.SetRow(empty,1);grid.Children.Add(empty);
            }
        }
        EnableWeekPreview(grid, first);
        AddCalendarScroller(grid,true);
    }

    void RenderMonth(bool centerToday)
    {
        var grid=new Grid{MinWidth=7*108};
        var today = CalendarProjection.Now.Date;
        Button? todayButton = null;
        for(int c=0;c<7;c++){
            grid.ColumnDefinitions.Add(new());
            var title=Text(Weekdays[c],12,"#52647D",new(0,6,0,10));title.HorizontalAlignment=HorizontalAlignment.Center;
            Grid.SetColumn(title,c);grid.Children.Add(title);
        }
        grid.RowDefinitions.Add(new(){Height=GridLength.Auto});
        var monthStart=new DateTime(selected.Year,selected.Month,1);
        var first=monthStart.AddDays(-(((int)monthStart.DayOfWeek+6)%7));
        for(int week=0;week<6;week++){
            var start=first.AddDays(week*7);
            if(start>=monthStart.AddMonths(1))break;
            var days=Enumerable.Range(0,7).Select(i=>VisibleCalendarItems(start.AddDays(i)).ToList()).ToList();
            var rows=MonthLanes.Arrange(days);
            var band=new Grid{MinHeight=78,Margin=new(0,0,0,6)};
            for(int col=0;col<7;col++)band.ColumnDefinitions.Add(new());
            band.RowDefinitions.Add(new(){Height=new(32)});
            for(int row=0;row<rows.Count;row++)band.RowDefinitions.Add(new(){Height=new(26)});
            band.RowDefinitions.Add(new());
            for(int col=0;col<7;col++){
                var day=start.AddDays(col);
                var divider=new Border{BorderBrush=Brush("#E4EAF2"),BorderThickness=new(0,1,col==6?0:1,0),IsHitTestVisible=false};
                Grid.SetColumn(divider,col);Grid.SetRowSpan(divider,band.RowDefinitions.Count);band.Children.Add(divider);
                var date=Button(day.Day.ToString(),()=>OpenCalendarDay(day));
                date.Margin=new(4,3,0,3);date.MinHeight=0;date.MinWidth=28;date.Padding=new(5,0,5,0);date.HorizontalAlignment=HorizontalAlignment.Left;date.BorderThickness=new(0);
                bool isToday = day == today;
                if (isToday) todayButton = date;
                date.Background=Brush(isToday?"#285DDD":"#FFFFFF");date.Foreground=Brush(isToday?"#FFFFFF":day.Month==selected.Month?"#192C46":"#64748B");
                Grid.SetColumn(date,col);band.Children.Add(date);
            }
            for(int row=0;row<rows.Count;row++){
                var lane=rows[row];
                for(int col=0;col<lane.Length;col++){
                    if(lane[col] is not EventData item)continue;
                    int span=1;
                    while(col+span<lane.Length&&lane[col+span]?.Id==item.Id)span++;
                    var card=CalendarEntry(item,item.Title,12,showMeta:false);
                    card.MinHeight=0;card.Margin=new(4,1,4,1);card.Padding=new(7,0,7,0);
                    Grid.SetRow(card,row+1);Grid.SetColumn(card,col);Grid.SetColumnSpan(card,span);band.Children.Add(card);
                    col+=span-1;
                }
            }
            grid.RowDefinitions.Add(new(){Height=GridLength.Auto});
            Grid.SetRow(band,grid.RowDefinitions.Count-1);Grid.SetColumnSpan(band,7);grid.Children.Add(band);
        }
        var scroll = AddCalendarScroller(grid, true);
        if (!centerToday || todayButton == null) return;

        scroll.Loaded += CenterToday;
        void CenterToday(object sender, RoutedEventArgs args)
        {
            scroll.Loaded -= CenterToday;
            // The viewport and variable-height week rows must be arranged before calculating the offset.
            scroll.Dispatcher.InvokeAsync(() =>
            {
                if (!scroll.IsLoaded) return;
                var center = todayButton.TranslatePoint(
                    new Point(todayButton.ActualWidth / 2, todayButton.ActualHeight / 2), grid);
                scroll.ScrollToVerticalOffset(Math.Clamp(center.Y - scroll.ViewportHeight / 2, 0, scroll.ScrollableHeight));
                scroll.ScrollToHorizontalOffset(Math.Clamp(center.X - scroll.ViewportWidth / 2, 0, scroll.ScrollableWidth));
            }, DispatcherPriority.Loaded);
        }
    }
}
