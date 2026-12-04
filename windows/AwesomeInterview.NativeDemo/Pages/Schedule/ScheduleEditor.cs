using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SchedulePages
{
    internal void ShowAdd()=>Run(async()=>{if(Repository.Online){try{await accountProfile.LoadAsync();}catch(Exception e)when(WorkspaceRepository.Expected(e)){Status.Text=WorkspaceRepository.Explain(e);}}ShowEditor(null);});
    internal void ShowEditor(EventData? existing, IdeaData? source = null, string defaultType = "personal")
    {
        Begin(PageRoute.ScheduleEditor,"添加日程",existing==null?"添加日程":"编辑日程",source==null?"时间、地点与参考资料，一次整理清楚":"由点子创建，取消会保留原点子");if(NeedAccount())return;
        var fields=new StackPanel();
        var scheduleFields = new StackPanel();
        var scheduleHeading = Text("日程安排", 16, margin: new(0, 0, 0, 14));
        scheduleHeading.FontWeight = FontWeights.SemiBold;
        scheduleFields.Children.Add(scheduleHeading);
        var types=new[]{"personal","interview","meeting","exam","course","recruiting"};
        var type=new ComboBox{ItemsSource=types.Select(TypeLabel),SelectedIndex=Math.Max(0,Array.IndexOf(types,existing?.Type??defaultType)),Padding=new(10),Margin=new(0,8,0,18)};
        AutomationProperties.SetName(type, "日程类型");
        string? raw=null;
        var title=new TextBox{Text=existing?.Title??source?.Title??"",MaxLength=200};
        var start=new TextBox{Text=(existing?.Local(existing.StartAt)??selected.Date.Add(WorkTime(false))).ToString("yyyy-MM-dd HH:mm")};
        var end=new TextBox{Text=(existing?.Local(existing.EndAt)??selected.Date.Add(WorkTime(true))).ToString("yyyy-MM-dd HH:mm")};
        var location=new TextBox{Text=existing?.LocationText??""};var map=new TextBox{Text=existing?.LocationUrl??""};
        var meetingUrl=new TextBox{Text=existing?.MeetingUrl??"",MaxLength=2048};var room=new TextBox{Text=existing?.RoomNumber??"",MaxLength=100};string? platform=existing?.Platform;
        var position=new TextBox{Text=existing?.Position??""};
        var note=new TextBox{Text=existing?.Note??source?.Note??"",MinHeight=150,MaxHeight=300,AcceptsReturn=true,
            TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Margin=new(0,8,0,0)};
        StackPanel Labeled(string caption, UIElement input)
        {
            var field = new StackPanel();
            field.Children.Add(Text(caption));
            field.Children.Add(input);
            return field;
        }
        fields.Children.Add(new ScheduleEditorColumns(Labeled("事件标题", title), Labeled("类型", type), 470, 3, 1));
        var invitation=new TextBox{AcceptsReturn=true,Height=94,TextWrapping=TextWrapping.Wrap};
        var invitationBox=new StackPanel();invitationBox.Children.Add(Text("粘贴会议邀请"));invitationBox.Children.Add(invitation);
        var parseInvitation=Button("解析并填入",()=>Run(async()=>{
            var parsed=await Repository.Api!.WriteAsync<EventData>(HttpMethod.Post,"api/mobile/v1/events/parse",new{raw_text=invitation.Text});
            raw=invitation.Text;title.Text=parsed.Title;start.Text=parsed.Local(parsed.StartAt).ToString("yyyy-MM-dd HH:mm");end.Text=parsed.Local(parsed.EndAt).ToString("yyyy-MM-dd HH:mm");meetingUrl.Text=parsed.MeetingUrl??"";room.Text=parsed.RoomNumber??"";platform=parsed.Platform;FormDirty=true;
        }));
        parseInvitation.IsEnabled=Repository.Online;
        invitationBox.Children.Add(parseInvitation);
        if(!Repository.Online)invitationBox.Children.Add(Text("离线时不能解析邀请，联网后重试；已填内容仍可保存。",12,"#64748B",new(0,6,0,0)));
        var invitationPanel = Surface(invitationBox, new(16));
        fields.Children.Add(invitationPanel);
        var positionBox=new StackPanel();positionBox.Children.Add(Text("应聘岗位"));positionBox.Children.Add(position);
        var meetingBox=new StackPanel();meetingBox.Children.Add(Text("入会链接（可选）"));meetingBox.Children.Add(meetingUrl);meetingBox.Children.Add(Text("会议号（可选）"));meetingBox.Children.Add(room);
        void TypeVisibility(){invitationPanel.Visibility=existing==null&&source==null&&type.SelectedIndex is 1 or 2?Visibility.Visible:Visibility.Collapsed;positionBox.Visibility=type.SelectedIndex==1?Visibility.Visible:Visibility.Collapsed;meetingBox.Visibility=type.SelectedIndex is 1 or 2?Visibility.Visible:Visibility.Collapsed;}
        TypeVisibility();type.SelectionChanged+=(_,_)=>{TypeVisibility();FormDirty=true;};
        var priority=new Slider{Minimum=1,Maximum=20,Value=existing?.Priority??10,IsSnapToTickEnabled=true,TickFrequency=1};
        AutomationProperties.SetName(priority, "优先级");
        var priorityLabel=Text($"优先级 {priority.Value:0} / 20",13,"#52647D",new(0,4,0,14));
        priority.ValueChanged+=(_,_)=>{priorityLabel.Text=$"优先级 {priority.Value:0} / 20";FormDirty=true;};
        var skip=new CheckBox{Content="任务跳过周末",IsChecked=existing?.SkipWeekends??selected.DayOfWeek is not(DayOfWeek.Saturday or DayOfWeek.Sunday),VerticalAlignment=VerticalAlignment.Center};
        var workOnly=new CheckBox{Content="仅在默认工作时段显示",IsChecked=existing?.WorkdayOnly??false,Margin=new(0,0,0,14)};
        bool ValidTime(string text,out DateTime value)=>DateTime.TryParseExact(text,"yyyy-MM-dd HH:mm",CultureInfo.InvariantCulture,DateTimeStyles.None,out value);
        var weekdays=Enumerable.Range(0,7).Select(i=>new CheckBox{Content=new[]{"周一","周二","周三","周四","周五","周六","周日"}[i],IsChecked=existing?.RepeatWeekdays.Contains(i)??false,Margin=new(0,5,14,5)}).ToArray();
        void SyncWeekend(){if(ValidTime(start.Text,out var value)){bool weekend=value.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday;skip.IsEnabled=!weekend&&!weekdays.Any(d=>d.IsChecked==true);if(!skip.IsEnabled)skip.IsChecked=false;}}
        string previousStart=start.Text;
        UIElement TimeInput(TextBox input,bool isEnd)
        {
            var row=new DockPanel();var choose=Button("选择",()=>{
                if(!ValidTime(input.Text,out var initial))initial=selected.Date.Add(WorkTime(isEnd));
                var choice=timePicker.Pick(isEnd?"结束时间":"开始时间",initial,isEnd,existing?.Timezone??"Asia/Shanghai",existing!=null);
                if(choice is not ScheduleTimeChoice picked)return;
                input.Text=picked.Value.ToString("yyyy-MM-dd HH:mm");
                if(!isEnd){if(existing==null)end.Text=ScheduleTime.SuggestedEnd(picked,WorkTime(true)).ToString("yyyy-MM-dd HH:mm");previousStart=start.Text;SyncWeekend();}
                FormDirty=true;
            });choose.Padding=new(10,8,10,8);choose.Margin=new(8,8,0,20);System.Windows.Automation.AutomationProperties.SetName(choose,isEnd?"选择结束日期和时间":"选择开始日期和时间");DockPanel.SetDock(choose,Dock.Right);row.Children.Add(choose);row.Children.Add(input);return row;
        }
        scheduleFields.Children.Add(new ScheduleEditorColumns(Labeled("开始时间", TimeInput(start, false)),
            Labeled("结束时间", TimeInput(end, true)), 430, gap: 12));
        scheduleFields.Children.Add(Text($"只选日期使用 {WorkTime(false):hh\\:mm}–{WorkTime(true):hh\\:mm}，可在设置中修改。",12,"#64748B"));
        start.LostFocus+=(_,_)=>{if(ValidTime(start.Text,out var from)){if(existing==null&&start.Text!=previousStart)end.Text=from.AddHours(1).ToString("yyyy-MM-dd HH:mm");SyncWeekend();previousStart=start.Text;}};
        var options = new WrapPanel { Margin = new(0, 8, 0, 14) };
        skip.Margin = new(0, 0, 12, 0); workOnly.Margin = new(0);
        options.Children.Add(skip); options.Children.Add(workOnly);
        scheduleFields.Children.Add(options);
        scheduleFields.Children.Add(priorityLabel); scheduleFields.Children.Add(priority);
        var recurring=new WrapPanel();foreach(var weekday in weekdays){recurring.Children.Add(weekday);weekday.Click+=(_,_)=>{SyncWeekend();FormDirty=true;};}
        scheduleFields.Children.Add(new Expander{Header=existing?.RepeatWeekdays.Count>0?"重复任务 · 编辑整个系列":"重复任务（可选）",Content=recurring,IsExpanded=existing?.RepeatWeekdays.Count>0,Margin=new(0,14,0,12)});
        var reminders=new WrapPanel();var offsets=new[]{10,60,1440};var checks=offsets.Select(x=>new CheckBox{Content=x==10?"提前10分钟":x==60?"提前1小时":"提前1天",IsChecked=existing?.ReminderOffsetsMinutes.Contains(x)??false,Margin=new(0,8,18,8)}).ToArray();foreach(var check in checks){reminders.Children.Add(check);check.Click+=(_,_)=>FormDirty=true;}
        scheduleFields.Children.Add(new Expander{Header="系统提醒（默认关闭）",Content=reminders,IsExpanded=existing?.ReminderOffsetsMinutes.Count>0,Margin=new(0,0,0,8)});
        scheduleFields.Children.Add(Text("应用运行或留在托盘时会提醒。系统勿扰设置可能影响提醒。",12,"#64748B",new(0,0,0,14)));
        scheduleFields.Children.Add(positionBox);
        scheduleFields.Children.Add(Labeled("地点", location));
        map.Margin = new(0, 8, 0, 0);
        scheduleFields.Children.Add(new Expander { Header = "地图链接（可选）", Content = map,
            IsExpanded = !string.IsNullOrWhiteSpace(map.Text), Margin = new(0, 0, 0, 12) });
        scheduleFields.Children.Add(meetingBox);
        var links=new ReferenceEditor(existing?.ReferenceLinks??source?.ReferenceLinks??new(),()=>FormDirty=true);
        var supplementary = new StackPanel();
        supplementary.Children.Add(Surface(Labeled("备注", note), new(16)));
        supplementary.Children.Add(Surface(Labeled("参考资料（最多 20 条）", links), new(16)));
        foreach(var pair in new[]{(title,"事件标题"),(start,"开始时间"),(end,"结束时间"),(location,"地点"),(map,"地图链接"),(position,"应聘岗位"),(note,"备注"),(invitation,"会议邀请原文"),(meetingUrl,"入会链接"),(room,"会议号")}){AutomationProperties.SetName(pair.Item1,pair.Item2);pair.Item1.TextChanged+=(_,_)=>FormDirty=true;}
        skip.Click+=(_,_)=>FormDirty=true;workOnly.Click+=(_,_)=>FormDirty=true;SyncWeekend();
        var error=Text("",14,"#B42332",new(0,0,0,12));error.Visibility=Visibility.Collapsed;
        fields.Children.Insert(0,error);
        var schedulePanel = Surface(scheduleFields, new(16));
        schedulePanel.VerticalAlignment = VerticalAlignment.Top;
        supplementary.VerticalAlignment = VerticalAlignment.Top;
        fields.Children.Add(new ScheduleEditorColumns(schedulePanel, supplementary, 860, 3, 2, 20));

        void ShowError(string message, Control? target = null)
        {
            error.Text = message;
            error.Visibility = Visibility.Visible;
            if (target == null) error.BringIntoView();
            else { target.Focus(); target.BringIntoView(); }
        }
        string saveCaption = existing == null ? "保存日程" : "保存修改";
        Button? save=null;
        save=Button(saveCaption,()=>Run(async()=>{
            if(string.IsNullOrWhiteSpace(title.Text)){ShowError("请填写事件标题。",title);return;}
            if(!ValidTime(start.Text,out var from)){ShowError("开始时间格式为 yyyy-MM-dd HH:mm。",start);return;}
            if(!ValidTime(end.Text,out var to)||to<=from){ShowError("请填写有效的结束时间，且晚于开始时间。",end);return;}
            if(type.SelectedIndex<0){ShowError("请选择事件类型。",type);return;}
            error.Visibility=Visibility.Collapsed;save!.IsEnabled=false;save.Content="保存中…";
            try{
                var references=links.Read();if(!string.IsNullOrWhiteSpace(map.Text))ReferenceEditor.ValidateUrl(map.Text.Trim());
                if(type.SelectedIndex is 1 or 2&&!string.IsNullOrWhiteSpace(meetingUrl.Text))ReferenceEditor.ValidateUrl(meetingUrl.Text.Trim());
                var repeat=weekdays.Select((d,i)=>(d,i)).Where(p=>p.d.IsChecked==true).Select(p=>p.i).ToArray();
                if(repeat.Length>0&&from.Date!=to.Date){ShowError("重复任务起止时刻必须在同一天。",end);return;}
                var zone=TimeZoneInfo.FindSystemTimeZoneById(existing?.Timezone??"Asia/Shanghai");
                var payload=new CalendarEventPayload{
                    Title=title.Text.Trim(),Type=types[type.SelectedIndex],
                    StartAt=new DateTimeOffset(TimeZoneInfo.ConvertTimeToUtc(DateTime.SpecifyKind(from,DateTimeKind.Unspecified),zone)),
                    EndAt=new DateTimeOffset(TimeZoneInfo.ConvertTimeToUtc(DateTime.SpecifyKind(to,DateTimeKind.Unspecified),zone)),
                    Timezone=zone.Id,SkipWeekends=skip.IsChecked==true,WorkdayOnly=workOnly.IsChecked==true,
                    RepeatWeekdays=repeat.ToList(),
                    ReminderOffsetsMinutes=checks.Select((d,i)=>(d,i)).Where(p=>p.d.IsChecked==true).Select(p=>offsets[p.i]).ToList(),
                    ReferenceLinks=references,LocationText=location.Text,Priority=(int)Math.Round(priority.Value),
                    LocationUrl=string.IsNullOrWhiteSpace(map.Text)?null:map.Text.Trim(),Note=note.Text,
                    Position=type.SelectedIndex==1?position.Text:null,
                    Platform=type.SelectedIndex is 1 or 2?platform:null,MeetingUrl=type.SelectedIndex is 1 or 2&&!string.IsNullOrWhiteSpace(meetingUrl.Text)?meetingUrl.Text.Trim():null,RoomNumber=type.SelectedIndex is 1 or 2?room.Text.Trim():"",
                    Source=raw==null?"manual":"invitation",RawText=raw??"",SourceIdeaId=source?.Id};
                var entity=await Repository.SaveEventQueuedAsync(payload,existing?.Id);
                await Repository.FlushSyncAsync();
                var rejected=Repository.FailedSyncItem(entity);
                if(rejected?.Status==409){
                    if(!Confirm("时间冲突","这段时间与已有日程重叠：\n"+string.Join("\n",rejected.ConflictTitles),"仍然保存","返回修改"))return;
                    await Repository.ConfirmOverlapAsync(rejected);
                    rejected=Repository.FailedSyncItem(entity);
                }
                if(rejected!=null){ShowError(rejected.Error??"服务器拒绝了本次保存，可在本机状态条重试或放弃。");return;}
                FormDirty=false;selected=from.Date;calendarView="day";ShowCalendar();
            }catch(Exception failure)when(WorkspaceRepository.Expected(failure)){ShowError(WorkspaceRepository.Explain(failure));}finally{save.IsEnabled=true;save.Content=saveCaption;}
        }));
        var actions = new StackPanel { Orientation = Orientation.Horizontal };
        actions.Children.Add(Button("取消", () => Navigate(source == null ? ShowCalendar : () => ShowIdeas())));
        save.Margin = new(0, 4, 0, 4);
        actions.Children.Add(save);
        SetPageActions(actions);
        var editor = Surface(fields,new(20));
        editor.MaxWidth = 1400;
        Content.Children.Add(editor);FormDirty=false;
    }


    internal void ShowEventDetail(EventData item, Window? fallbackOwner = null)
    {
        var body=new StackPanel{Margin=new(28)};body.Children.Add(Text(TypeLabel(item.Type),13,"#285DDD"));var title=Text(item.Title,26,margin:new(0,14,0,20));title.FontWeight=FontWeights.SemiBold;body.Children.Add(title);
        if(item.CompletedAt!=null)body.Children.Add(Text("已完成",12,"#1F7A4D",new(0,0,0,4)));
        if(item.CancelledAt!=null)body.Children.Add(Text("已废除",12,"#B42332",new(0,0,0,4)));
        if(item.RepeatWeekdays.Count>0)body.Children.Add(Text($"重复任务 · 连续完成 {item.RepeatStreak} 天 · 累积未完成 {item.RepeatMissed} 天",12,"#52647D",new(0,0,0,8)));
        body.Children.Add(Text($"优先级 {item.Priority} / 20",13,"#52647D",new(0,6,0,4)));
        var detailPriority=new Slider{Minimum=1,Maximum=20,Value=item.Priority,Width=320,IsSnapToTickEnabled=true,TickFrequency=1,HorizontalAlignment=HorizontalAlignment.Left};
        var detailPriorityLabel=Text($"优先级 {detailPriority.Value:0} / 20",12,"#8492A6",new(0,2,0,8));
        detailPriority.ValueChanged+=(_,_)=>detailPriorityLabel.Text=$"优先级 {detailPriority.Value:0} / 20";
        body.Children.Add(detailPriority);body.Children.Add(detailPriorityLabel);
        void Field(string label,string? value){body.Children.Add(Text(label,12,"#8492A6",new(0,14,0,5)));bool empty=string.IsNullOrWhiteSpace(value);var content=Text(empty?"未填写":value!,15,empty?"#A3ADBB":"#192C46");if(empty)content.FontStyle=FontStyles.Italic;body.Children.Add(content);}
        Field("时间",$"{item.Local(item.StartAt):yyyy-MM-dd HH:mm} — {item.Local(item.EndAt):yyyy-MM-dd HH:mm}");Field("地点",item.LocationText);
        if(item.MeetingUrl!=null)body.Children.Add(Button("点击入会",()=>OpenLink(item.MeetingUrl)));if(item.RoomNumber!=null)Field("会议号",item.RoomNumber);
        if(item.LocationUrl!=null)body.Children.Add(Button("查看地图",()=>OpenLink(item.LocationUrl)));
        if(item.ReferenceLinks.Count>0){Field("参考资料","");foreach(var link in item.ReferenceLinks)body.Children.Add(Button(string.IsNullOrWhiteSpace(link.Title)?new Uri(link.Url).Host:link.Title,()=>OpenLink(link.Url)));}
        var dialog=new Window{Title="日程详情",Owner=Owner.IsVisible?Owner:fallbackOwner,Width=620,Height=580,MaxHeight=SystemParameters.WorkArea.Height-60,WindowStartupLocation=WindowStartupLocation.CenterOwner,Content=new ScrollViewer{Content=body,VerticalScrollBarVisibility=ScrollBarVisibility.Auto},Background=Brushes.White,FontFamily=FontFamily};
        if (string.IsNullOrWhiteSpace(item.Note)) Field("备注", item.Note);
        else AddNoteContent(body, item.Note, dialog);
        void EditFromDetail(EventData target)
        {
            dialog.Close();
            RestoreMain();
            Navigate(() => ShowEditor(target));
        }
        body.Children.Add(Button("保存优先级",()=>{int value=(int)Math.Round(detailPriority.Value);Run(async()=>{await Repository.SetPriorityQueuedAsync(item,value);await Repository.FlushSyncAsync();dialog.Close();ShowCalendar();});}));
        var edit=Button("编辑日程",()=>EditFromDetail(item));edit.IsEnabled=!item.Id.Contains('~');body.Children.Add(edit);
        if(item.RepeatWeekdays.Count>0){
            var series=Repository.Current?.Events.FirstOrDefault(e=>e.Id==item.Id.Split('~')[0]);
            var editSeries=Button("编辑整个重复系列",()=>{if(series!=null&&Confirm("编辑重复系列","修改将应用到整个系列；单日完成记录保留。","继续编辑","取消",dialog))EditFromDetail(series);});body.Children.Add(editSeries);
            if(item.RepeatClosedOn==null){var closeSeries=Button("结束重复系列",()=>{if(Confirm("结束重复系列","从明天起不再生成任务，历史记录保留。","结束系列","取消",dialog))Run(async()=>{await Repository.CloseRepeatQueuedAsync(item);dialog.Close();});});closeSeries.IsEnabled=!Repository.Busy;body.Children.Add(closeSeries);}
        }
        var seriesTarget=item.RepeatWeekdays.Count>0?(Repository.Current?.Events.FirstOrDefault(e=>e.Id==item.Id.Split('~')[0])??item):item;
        var remove=Button(item.RepeatWeekdays.Count>0?"删除整个重复系列":"删除日程",()=>{
            string message=item.RepeatWeekdays.Count>0?"删除后整个系列都无法恢复，是否继续？":"删除后无法恢复，是否删除这条日程？";
            if(Confirm("删除日程",message,"删除日程","取消",dialog))Run(async()=>{await Repository.DeleteEventQueuedAsync(seriesTarget);dialog.Close();ShowCalendar();});
        });
        remove.Foreground=Brush("#B42332");remove.IsEnabled=!Repository.Busy;body.Children.Add(remove);
        body.Children.Add(Button("关闭",()=>dialog.Close()));dialog.ShowDialog();
    }
}
