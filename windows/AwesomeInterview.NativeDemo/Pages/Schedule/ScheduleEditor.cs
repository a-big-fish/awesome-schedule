using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.IO;
using System.Net.Http;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SchedulePages
{
    static string ReminderLabel(int minutes) => minutes switch {
        0 => "开始时", 1440 => "提前 1 天", >= 60 when minutes % 60 == 0 => $"提前 {minutes / 60} 小时",
        _ => $"提前 {minutes} 分钟"
    };

    // The picker's selected band carries both edges. Repeat tasks stay on the series start
    // day; the editor writes both fields from the band so a dragged range is applied at once.
    internal static bool ApplyTimeRange(TextBox start,TextBox end,ScheduleTimeChoice picked,bool repeating,DateTime seriesDate)
    {
        if(ScheduleTime.Range(picked,repeating,seriesDate) is not { } range)return false;
        start.Text=range.Start.ToString("yyyy-MM-dd HH:mm");
        end.Text=range.End.ToString("yyyy-MM-dd HH:mm");
        return true;
    }

    static TextBlock ScheduleIcon(string glyph)
    {
        var icon = Text(glyph, 16, "#5473A7");
        icon.FontFamily = new FontFamily("Segoe MDL2 Assets");
        icon.VerticalAlignment = VerticalAlignment.Center;
        return icon;
    }

    static Border ChoiceSection(string label, string glyph, CheckBox[] choices, string? hint,
        Func<CheckBox[], string>? summary = null)
    {
        var stack = new StackPanel();
        var header = new DockPanel();
        var arrow = ScheduleIcon("");
        arrow.FontSize = 12;
        DockPanel.SetDock(arrow, Dock.Right);
        header.Children.Add(arrow);
        header.Children.Add(ScheduleIcon(glyph));
        var heading = Text(label, 14, margin: new Thickness(9, 0, 12, 0));
        heading.FontWeight = FontWeights.SemiBold;
        header.Children.Add(heading);
        var status = Text("", 13, "#52647D", new Thickness(0, 0, 10, 0));
        status.HorizontalAlignment = HorizontalAlignment.Right;
        header.Children.Add(status);
        var options = new WrapPanel { Margin = new Thickness(12, 0, 4, 6) };
        var expanded = choices.Any(c => c.IsChecked == true);
        var help = Text(hint ?? "", 12, "#576B86", new Thickness(12, 0, 12, 12));
        var toggle = new Button();
        toggle.Click += (_, _) => { expanded = !expanded; Refresh(); };
        toggle.Content = header;
        toggle.Background = Brushes.Transparent;
        toggle.BorderThickness = new Thickness(0);
        toggle.Margin = new Thickness(0);
        toggle.Padding = new Thickness(12, 10, 12, 10);
        toggle.HorizontalContentAlignment = HorizontalAlignment.Stretch;
        void Refresh()
        {
            var selected = choices.Where(c => c.IsChecked == true).ToArray();
            status.Text = summary != null ? summary(selected)
                : selected.Length switch { 0 => "未开启", 1 => selected[0].Content.ToString(), _ => $"已选 {selected.Length} 项" };
            status.Foreground = Brush(selected.Length == 0 ? "#60728C" : "#2357CE");
            arrow.Text = expanded ? "\uE70E" : "\uE70D";
            options.Visibility = expanded ? Visibility.Visible : Visibility.Collapsed;
            help.Visibility = expanded && hint != null ? Visibility.Visible : Visibility.Collapsed;
            AutomationProperties.SetName(toggle, $"{label}，{status.Text}，{(expanded ? "收起" : "展开")}");
        }
        foreach (var choice in choices)
        {
            choice.SetResourceReference(FrameworkElement.StyleProperty, "ScheduleChoice");
            choice.Margin = new Thickness(0, 0, 6, 6);
            choice.Click += (_, _) => Refresh();
            options.Children.Add(choice);
        }
        stack.Children.Add(toggle);
        stack.Children.Add(options);
        stack.Children.Add(help);
        Refresh();
        return new Border { Child = stack, CornerRadius = new(8), Background = Brush("#F6F9FE"),
            BorderBrush = Brush("#E4EAF4"), BorderThickness = new(1), Margin = new(0, 3, 0, 8) };
    }

    bool ShowCompletionNote(EventData item, Window owner)
    {
        var dialog = ScheduleDialog("备注完成", owner, 600, 475, 400, 340);
        var panel = new StackPanel { Margin = new Thickness(22) };
        panel.Children.Add(DetailText(item.Title, 20, 2));
        panel.Children.Add(Text("完成注释", 14, margin: new Thickness(0, 16, 0, 6)));
        var note = new TextBox { AcceptsReturn = true, TextWrapping = TextWrapping.Wrap, Height = 164,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(10) };
        AutomationProperties.SetName(note, "完成注释");
        panel.Children.Add(note);
        var feedback = Text("可按 Ctrl+V 粘贴截图", 13, "#52647D", new Thickness(0, 8, 0, 8));
        panel.Children.Add(feedback);
        var preview = new WrapPanel();
        panel.Children.Add(preview);
        var actions = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right };
        var cancel = DetailButton("取消", dialog.Close);
        cancel.IsCancel = true;
        actions.Children.Add(cancel);
        var save = DetailButton("完成", () => { });
        save.Background = Brush("#285DDD");
        save.Foreground = Brushes.White;
        actions.Children.Add(save);
        panel.Children.Add(actions);
        bool saving = false;
        void Busy(bool busy)
        {
            saving = busy;
            note.IsReadOnly = busy;
            actions.IsEnabled = !busy;
        }
        AttachNotePaste(note, preview, feedback, Busy);
        dialog.Closing += (_, e) => e.Cancel = saving;
        save.Click += async (_, _) =>
        {
            if (saving) return;
            if (string.IsNullOrWhiteSpace(note.Text) || note.Text.Length > 100000)
            {
                feedback.Text = "请输入完成注释或粘贴图片，最多 100000 字。";
                note.Focus();
                return;
            }
            Busy(true);
            try
            {
                await Repository.CompleteEventQueuedAsync(item, note.Text);
                Busy(false);
                dialog.DialogResult = true;
            }
            catch (Exception error) when (WorkspaceRepository.Expected(error))
            {
                feedback.Text = WorkspaceRepository.Explain(error);
                Busy(false);
            }
        };
        dialog.Content = new ScrollViewer { Content = panel, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
        dialog.Loaded += (_, _) => note.Focus();
        return dialog.ShowDialog() == true;
    }

    void AttachNotePaste(TextBox note, WrapPanel notePreview, TextBlock feedback, Action<bool>? uploading = null)
    {
        void UploadNoteImage(byte[] bytes)
        {
            if (bytes.Length > 8 * 1024 * 1024) { feedback.Text = "单张备注图片不能超过 8 MB。"; return; }
            Run(async () =>
            {
                uploading?.Invoke(true);
                try
                {
                    feedback.Text = "正在上传备注图片…";
                    var api = Repository.Api ?? throw new ApiFailure(401, "请先登录后插入图片。");
                    string url = await api.UploadNoteImageAsync(bytes);
                    if (!note.IsLoaded || Repository.Api != api) return;
                    int caret = note.CaretIndex;
                    string prefix = caret > 0 && note.Text[caret - 1] != '\n' ? "\n" : "";
                    string marker = $"{prefix}![备注图片]({url})\n";
                    note.Text = note.Text.Insert(caret, marker);
                    note.CaretIndex = caret + marker.Length;
                    notePreview.Children.Add(new Image
                    {
                        Source = NotePreview(bytes), MaxHeight = 110, Margin = new(0, 0, 8, 8),
                        ToolTip = "已插入备注图片"
                    });
                    int line = note.GetLineIndexFromCharacterIndex(note.CaretIndex);
                    if (line >= 0) note.ScrollToLine(line);
                    note.Focus();
                    feedback.Text = "已插入备注图片。";
                }
                catch (Exception error) when (WorkspaceRepository.Expected(error))
                {
                    feedback.Text = WorkspaceRepository.Explain(error);
                }
                finally { uploading?.Invoke(false); }
            });
        }

        static BitmapSource NotePreview(byte[] bytes)
        {
            var image = new BitmapImage();
            using var stream = new MemoryStream(bytes);
            image.BeginInit();
            image.CacheOption = BitmapCacheOption.OnLoad;
            image.StreamSource = stream;
            image.DecodePixelHeight = 110;
            image.EndInit();
            image.Freeze();
            return image;
        }

        note.PreviewKeyDown += (_, e) =>
        {
            if (note.IsReadOnly || e.Key != System.Windows.Input.Key.V ||
                System.Windows.Input.Keyboard.Modifiers != System.Windows.Input.ModifierKeys.Control ||
                !System.Windows.Clipboard.ContainsImage()) return;
            e.Handled = true;
            try
            {
                var image = System.Windows.Clipboard.GetImage() ?? throw new InvalidDataException("剪贴板图片无法读取。");
                UploadNoteImage(ScheduleNoteImages.EncodeClipboard(image));
            }
            catch (Exception error) when (error is IOException or InvalidDataException or System.Runtime.InteropServices.COMException)
            {
                feedback.Text = error.Message;
            }
        };

    }

    internal void ShowAdd() => ShowAdd(selected);

    internal void ShowAdd(DateTime day) => ShowAddAt(day, null);

    void ShowAddAt(DateTime day, DateTime? slot) => Run(async () =>
    {
        if (Repository.Online)
        {
            try { await accountProfile.LoadAsync(); }
            catch (Exception error) when (WorkspaceRepository.Expected(error)) { Status.Text = WorkspaceRepository.Explain(error); }
        }
        Navigate(() => ShowEditorForm(null, null, "personal", null, day, slot: slot));
    });

    internal void ShowEditor(EventData? existing, IdeaData? source = null, string defaultType = "personal")
    {
        ShowEditorForm(existing, source, defaultType, null);
    }

    void ShowEditorForm(EventData? existing, IdeaData? source, string defaultType, Window? dialog, DateTime? addDate = null, CalendarEventPayload? draftBase = null, DateTime? slot = null)
    {
        var baseEvent=draftBase??(existing==null ? null : CalendarEventPayload.FromEvent(existing));
        if (dialog == null)
        {
            Begin(PageRoute.ScheduleEditor, "添加日程", existing == null ? "添加日程" : "编辑日程",
                source == null ? "时间、地点与参考资料，一次整理清楚" : "由点子创建，取消会保留原点子");
            if (NeedAccount()) return;
        }
        DateTime editorDate = (addDate ?? selected).Date;
        bool dirty = false;
        bool saving = false;
        void MarkDirty()
        {
            if (dialog == null) FormDirty = true;
            else dirty = true;
        }
        var fields=new StackPanel();
        var scheduleFields = new StackPanel();
        var scheduleHeading = Text("日程安排", 16, margin: new(0, 0, 0, 8));
        scheduleHeading.FontWeight = FontWeights.SemiBold;
        scheduleFields.Children.Add(scheduleHeading);
        var types=new[]{"personal","interview","meeting","exam","course","recruiting"};
        var type=new ComboBox{ItemsSource=types.Select(TypeLabel),SelectedIndex=Math.Max(0,Array.IndexOf(types,existing?.Type??defaultType)),Padding=new(8),MinHeight=36,Margin=new(0,5,0,10)};
        AutomationProperties.SetName(type, "日程类型");
        string? raw=null;
        var title=new TextBox{Text=existing?.Title??source?.Title??"",MaxLength=200};
        var start=new TextBox{Text=(existing?.Local(existing.StartAt)??slot??editorDate.Add(WorkTime(false))).ToString("yyyy-MM-dd HH:mm")};
        var end=new TextBox{Text=(existing?.Local(existing.EndAt)??slot?.AddHours(1)??editorDate.Add(WorkTime(true))).ToString("yyyy-MM-dd HH:mm")};
        var location=new TextBox{Text=existing?.LocationText??""};var map=new TextBox{Text=existing?.LocationUrl??""};
        var meetingUrl=new TextBox{Text=existing?.MeetingUrl??"",MaxLength=2048};var room=new TextBox{Text=existing?.RoomNumber??"",MaxLength=100};string? platform=existing?.Platform;
        var position=new TextBox{Text=existing?.Position??""};
        var note=new TextBox{Text=existing?.Note??source?.Note??"",MinHeight=108,MaxHeight=175,AcceptsReturn=true,
            TextWrapping=TextWrapping.Wrap,VerticalContentAlignment=VerticalAlignment.Top,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Margin=new(0,8,0,0)};
        var skip=new CheckBox{Content="任务跳过周末",IsChecked=existing?.SkipWeekends??editorDate.DayOfWeek is not(DayOfWeek.Saturday or DayOfWeek.Sunday),VerticalAlignment=VerticalAlignment.Center};
        var workOnly=new CheckBox{Content="仅在默认工作时段显示",IsChecked=existing?.WorkdayOnly??false,Margin=new(0,0,0,14)};
        StackPanel Labeled(string caption, UIElement input)
        {
            var field = new StackPanel();
            field.Children.Add(Text(caption, 13));
            if (input is TextBox box && box != note)
            {
                box.Padding = new Thickness(10, 8, 10, 8);
                box.Margin = new Thickness(0, 5, 0, 10);
            }
            field.Children.Add(input);
            return field;
        }
        fields.Children.Add(new ScheduleEditorColumns(Labeled("事件标题", title), Labeled("类型", type), 440, 3, 1));
        var invitation=new TextBox{AcceptsReturn=true,Height=82,TextWrapping=TextWrapping.Wrap,VerticalContentAlignment=VerticalAlignment.Top};
        var invitationBox=new StackPanel();invitationBox.Children.Add(Labeled("粘贴会议邀请", invitation));
        var parseInvitation=Button("解析并填入",()=>Run(async()=>{
            var parsed=await Repository.Api!.WriteAsync<EventData>(HttpMethod.Post,"api/mobile/v1/events/parse",new{raw_text=invitation.Text});
            raw=invitation.Text;title.Text=parsed.Title;start.Text=parsed.Local(parsed.StartAt).ToString("yyyy-MM-dd HH:mm");end.Text=parsed.Local(parsed.EndAt).ToString("yyyy-MM-dd HH:mm");meetingUrl.Text=parsed.MeetingUrl??"";room.Text=parsed.RoomNumber??"";platform=parsed.Platform;MarkDirty();UncheckOutsideWorkday();
        }));
        parseInvitation.IsEnabled=Repository.Online;
        invitationBox.Children.Add(parseInvitation);
        if(!Repository.Online)invitationBox.Children.Add(Text("离线时不能解析邀请，联网后重试；已填内容仍可保存。",12,"#64748B",new(0,6,0,0)));
        var invitationPanel = Surface(invitationBox, new(16));
        fields.Children.Add(invitationPanel);
        var positionBox = Labeled("应聘岗位", position);
        var meetingBox = new ScheduleEditorColumns(Labeled("入会链接（可选）", meetingUrl), Labeled("会议号（可选）", room), 375, 2, 1, 10);
        void TypeVisibility(){invitationPanel.Visibility=existing==null&&source==null&&type.SelectedIndex is 1 or 2?Visibility.Visible:Visibility.Collapsed;positionBox.Visibility=type.SelectedIndex==1?Visibility.Visible:Visibility.Collapsed;meetingBox.Visibility=type.SelectedIndex is 1 or 2?Visibility.Visible:Visibility.Collapsed;}
        TypeVisibility();type.SelectionChanged+=(_,_)=>{TypeVisibility();MarkDirty();};
        var priority=new Slider{Minimum=1,Maximum=20,Value=existing?.Priority??10,IsSnapToTickEnabled=true,TickFrequency=1};
        AutomationProperties.SetName(priority, "优先级");
        var priorityLabel=Text($"优先级 {priority.Value:0} / 20",13,"#52647D",new(0,0,0,7));
        priority.ValueChanged+=(_,_)=>{priorityLabel.Text=$"优先级 {priority.Value:0} / 20";MarkDirty();};
        bool ValidTime(string text,out DateTime value)=>DateTime.TryParseExact(text,"yyyy-MM-dd HH:mm",CultureInfo.InvariantCulture,DateTimeStyles.None,out value);
        var weekdays=Enumerable.Range(0,7).Select(i=>new CheckBox{Content=new[]{"周一","周二","周三","周四","周五","周六","周日"}[i],IsChecked=existing?.RepeatWeekdays.Contains(i)??false,Margin=new(0,5,14,5)}).ToArray();
        bool Repeating()=>weekdays.Any(d=>d.IsChecked==true);
        DateTime SeriesStartDate()=>ValidTime(start.Text,out var value)?value.Date:editorDate.Date;
        // Repeat tasks live on one day, so keep the end on the series start day and after the start.
        void SyncRepeatDates()
        {
            if(!Repeating()||!ValidTime(start.Text,out var from)||!ValidTime(end.Text,out var to))return;
            var target=from.Date+to.TimeOfDay;
            if(target<=from){target=from.AddHours(1);if(target.Date!=from.Date)target=from.Date.AddHours(23).AddMinutes(59);}
            if(target!=to)end.Text=target.ToString("yyyy-MM-dd HH:mm");
        }
        void SyncWeekend(){if(ValidTime(start.Text,out var value)){bool weekend=value.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday;skip.IsEnabled=!weekend&&!weekdays.Any(d=>d.IsChecked==true);if(!skip.IsEnabled)skip.IsChecked=false;}}
        void UncheckOutsideWorkday()
        {
            if(workOnly.IsChecked!=true||!ValidTime(start.Text,out var from)||!ValidTime(end.Text,out var to))return;
            if(!ScheduleTime.OutsideWorkday(from,to,WorkTime(false),WorkTime(true)))return;
            workOnly.IsChecked=false;
            MarkDirty();
        }
        string previousStart=start.Text;
        Button? startChoose=null,endChoose=null;
        UIElement TimeInput(TextBox input,bool isEnd)
        {
            var row=new DockPanel();var choose=Button("选择",()=>{
                bool repeating=Repeating();
                if(!ValidTime(input.Text,out var initial))initial=editorDate.Add(WorkTime(isEnd));
                var choice=timePicker.Pick(isEnd?"结束时间":"开始时间",initial,isEnd,existing?.Timezone??"Asia/Shanghai",existing!=null,dialog,repeating,repeating?SeriesStartDate():null);
                if(choice is not ScheduleTimeChoice picked)return;
                var beforeStart=start.Text;var beforeEnd=end.Text;
                if(repeating)picked=new ScheduleTimeChoice(SeriesStartDate()+picked.Value.TimeOfDay,false,picked.RangeStart,picked.RangeEnd);
                input.Text=picked.Value.ToString("yyyy-MM-dd HH:mm");
                if(ApplyTimeRange(start,end,picked,repeating,SeriesStartDate())){previousStart=start.Text;SyncWeekend();}
                else if(!isEnd){if(existing==null){var suggested=ScheduleTime.SuggestedEnd(picked,WorkTime(true));if(repeating&&suggested.Date!=picked.Value.Date)suggested=picked.Value.Date.AddHours(23).AddMinutes(59);end.Text=suggested.ToString("yyyy-MM-dd HH:mm");}previousStart=start.Text;SyncWeekend();}
                if(repeating)SyncRepeatDates();
                if(start.Text!=beforeStart||end.Text!=beforeEnd)UncheckOutsideWorkday();
                MarkDirty();
            });choose.MinHeight=36;choose.Padding=new(8,5,8,5);choose.Margin=new(6,5,0,10);input.Margin=new(0,5,0,10);input.Padding=new(9,8,9,8);System.Windows.Automation.AutomationProperties.SetName(choose,isEnd?"选择结束日期和时间":"选择开始日期和时间");DockPanel.SetDock(choose,Dock.Right);row.Children.Add(choose);row.Children.Add(input);
            if(isEnd)endChoose=choose;else startChoose=choose;
            return row;
        }
        scheduleFields.Children.Add(new ScheduleEditorColumns(Labeled("开始时间", TimeInput(start, false)),
            Labeled("结束时间", TimeInput(end, true)), 416, gap: 12));
        var dateOnlyHint=Text($"只选日期使用 {WorkTime(false):hh\\:mm}–{WorkTime(true):hh\\:mm}，可在设置中修改。",12,"#64748B");
        scheduleFields.Children.Add(dateOnlyHint);
        var repeatHint=Text("重复任务只选择时间，开始与结束日期固定为系列开始日。",12,"#64748B",new(0,4,0,0));
        repeatHint.Visibility=Visibility.Collapsed;
        scheduleFields.Children.Add(repeatHint);
        void UpdateRepeatMode()
        {
            bool repeating=Repeating();
            dateOnlyHint.Visibility=repeating?Visibility.Collapsed:Visibility.Visible;
            repeatHint.Visibility=repeating?Visibility.Visible:Visibility.Collapsed;
            if(startChoose!=null){startChoose.Content=repeating?"选择时间":"选择";AutomationProperties.SetName(startChoose,repeating?"选择开始时间":"选择开始日期和时间");}
            if(endChoose!=null){endChoose.Content=repeating?"选择时间":"选择";AutomationProperties.SetName(endChoose,repeating?"选择结束时间":"选择结束日期和时间");}
            if(repeating)SyncRepeatDates();
        }
        UpdateRepeatMode();
        start.LostFocus+=(_,_)=>{if(ValidTime(start.Text,out var from)){bool autoSuggested=existing==null&&start.Text!=previousStart;if(autoSuggested)end.Text=from.AddHours(1).ToString("yyyy-MM-dd HH:mm");SyncWeekend();if(Repeating())SyncRepeatDates();previousStart=start.Text;if(autoSuggested)UncheckOutsideWorkday();}};
        var options = new WrapPanel { Margin = new(0, 4, 0, 2) };
        skip.SetResourceReference(FrameworkElement.StyleProperty, "ScheduleChoice");
        workOnly.SetResourceReference(FrameworkElement.StyleProperty, "ScheduleChoice");
        skip.Margin = new(0, 0, 6, 6); workOnly.Margin = new(0, 0, 6, 6);
        options.Children.Add(skip); options.Children.Add(workOnly);
        scheduleFields.Children.Add(options);
        foreach (var day in weekdays) day.Click += (_, _) => { SyncWeekend(); UpdateRepeatMode(); MarkDirty(); };
        scheduleFields.Children.Add(ChoiceSection("重复任务", "\uE8EE", weekdays,
            existing?.RepeatWeekdays.Count > 0 ? "修改将应用到整个重复系列。" : null));
        var channels = new[] {
            new CheckBox { Content = "手机提醒", IsChecked = existing?.ReminderPhoneEnabled ?? true },
            new CheckBox { Content = "WinApp 提醒", IsChecked = existing?.ReminderWindowsEnabled ?? true }
        };
        foreach (var channel in channels) channel.Click += (_, _) => MarkDirty();
        scheduleFields.Children.Add(ChoiceSection("提醒渠道", "\uEA8F", channels,
            "关闭后该设备不再提醒；保存后生效。",
            selected => selected.Length switch { 0 => "未开启", 2 => "全部开启", _ => selected[0].Content?.ToString() ?? "" }));
        var offsets = ReminderPlanner.Offsets;
        var checks = offsets.Select(x => new CheckBox {
            Content = ReminderLabel(x), IsChecked = existing?.ReminderOffsetsMinutes.Contains(x) ?? (x == 0)
        }).ToArray();
        foreach (var check in checks) check.Click += (_, _) => MarkDirty();
        scheduleFields.Children.Add(ChoiceSection("系统提醒", "\uEA8F", checks,
            "可多选。应用运行或驻留托盘时提醒，系统勿扰可能影响通知。"));
        scheduleFields.Children.Add(positionBox);
        scheduleFields.Children.Add(Labeled("地点", location));
        map.Margin = new(0, 8, 0, 0);
        scheduleFields.Children.Add(new Expander { Header = "地图链接（可选）", Content = map,
            IsExpanded = !string.IsNullOrWhiteSpace(map.Text), Margin = new(0, 0, 0, 12) });
        scheduleFields.Children.Add(meetingBox);
        var links=new ReferenceEditor(existing?.ReferenceLinks??source?.ReferenceLinks??new(),MarkDirty,192);
        var supplementary = new StackPanel();
        var priorityBox = new StackPanel();
        priorityBox.Children.Add(priorityLabel);
        priorityBox.Children.Add(priority);
        supplementary.Children.Add(Surface(priorityBox, new Thickness(14, 10, 14, 10)));
        var noteBox = new StackPanel();
        noteBox.Children.Add(note);
        var noteTools = new WrapPanel { Margin = new(0, 6, 0, 0) };
        noteTools.Children.Add(Text("Ctrl+V 粘贴截图", 12, "#8492A6", new(0, 6, 0, 0)));
        noteBox.Children.Add(noteTools);
        var notePreview = new WrapPanel { Margin = new(0, 8, 0, 0) };
        noteBox.Children.Add(notePreview);
        supplementary.Children.Add(Surface(Labeled("备注", noteBox), new(14)));
        supplementary.Children.Add(Surface(Labeled("参考资料（最多 20 条）", links), new(14)));
        foreach(var pair in new[]{(title,"事件标题"),(start,"开始时间"),(end,"结束时间"),(location,"地点"),(map,"地图链接"),(position,"应聘岗位"),(note,"备注"),(invitation,"会议邀请原文"),(meetingUrl,"入会链接"),(room,"会议号")}){AutomationProperties.SetName(pair.Item1,pair.Item2);pair.Item1.TextChanged+=(_,_)=>MarkDirty();}
        start.TextChanged+=(_,_)=>UncheckOutsideWorkday();end.TextChanged+=(_,_)=>UncheckOutsideWorkday();
        skip.Click+=(_,_)=>MarkDirty();workOnly.Click+=(_,_)=>MarkDirty();SyncWeekend();
        var error=Text("",14,"#B42332",new(0,0,0,12));error.Visibility=Visibility.Collapsed;
        fields.Children.Insert(0,error);
        var schedulePanel = Surface(scheduleFields, new(16));
        schedulePanel.VerticalAlignment = VerticalAlignment.Top;
        supplementary.VerticalAlignment = VerticalAlignment.Top;
        fields.Children.Add(new ScheduleEditorColumns(schedulePanel, supplementary, 704, 3, 2, 16));

        AttachNotePaste(note, notePreview, Status);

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
            error.Visibility=Visibility.Collapsed;saving=true;save!.IsEnabled=false;save.Content="保存中…";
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
                    ReminderPhoneEnabled=channels[0].IsChecked==true,ReminderWindowsEnabled=channels[1].IsChecked==true,
                    ReferenceLinks=references,LocationText=location.Text,Priority=(int)Math.Round(priority.Value),
                    LocationUrl=string.IsNullOrWhiteSpace(map.Text)?null:map.Text.Trim(),Note=note.Text,
                    Position=type.SelectedIndex==1?position.Text:null,
                    Platform=type.SelectedIndex is 1 or 2?platform:null,MeetingUrl=type.SelectedIndex is 1 or 2&&!string.IsNullOrWhiteSpace(meetingUrl.Text)?meetingUrl.Text.Trim():null,RoomNumber=type.SelectedIndex is 1 or 2?room.Text.Trim():"",
                    Source=raw==null?"manual":"invitation",RawText=raw??"",SourceIdeaId=source?.Id};
                var entity=await Repository.SaveEventQueuedAsync(payload,existing?.Id,baseEvent);
                await Repository.FlushSyncAsync();
                var rejected=Repository.FailedSyncItem(entity);
                if(rejected != null && Repository.CanConfirmOverlap(rejected)){
                    await Repository.ConfirmOverlapAsync(rejected);
                    rejected=Repository.FailedSyncItem(entity);
                }
                if(rejected!=null){ShowError(rejected.Error??"服务器拒绝了本次保存，可在本机状态条重试或放弃。");return;}
                if (dialog != null)
                {
                    dirty = false;
                    saving = false;
                    dialog.DialogResult = true;
                }
                else { FormDirty=false;selected=from.Date;calendarView="day";ShowCalendar(); }
            }catch(Exception failure)when(WorkspaceRepository.Expected(failure)){ShowError(WorkspaceRepository.Explain(failure));}finally{saving=false;save.IsEnabled=true;save.Content=saveCaption;}
        }));
        var actions = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        actions.Children.Add(Button("取消", () =>
        {
            if (dialog == null) Navigate(source == null ? ShowCalendar : () => ShowIdeas());
            else dialog.Close();
        }));
        save.Margin = new(0, 4, 0, 4);
        actions.Children.Add(save);
        // Save and cancel sit at the bottom of the form instead of a fixed top-right corner,
        // so wide screens keep the actions next to the content they apply to.
        var actionBar = new Border
        {
            BorderBrush = Brush("#E4EAF4"), BorderThickness = new Thickness(0, 1, 0, 0),
            Padding = new Thickness(0, 12, 0, 0), Margin = new Thickness(0, 14, 0, 0), Child = actions
        };
        var editor = Surface(fields,new(16));
        editor.MaxWidth = 1400;
        if (dialog == null)
        {
            fields.Children.Add(actionBar);
            Content.Children.Add(editor);
            FormDirty = false;
            return;
        }

        var root = new DockPanel { Margin = new Thickness(18, 8, 18, 14) };
        editor.Margin = new Thickness(0);
        actionBar.Margin = new Thickness(0, 10, 0, 0);
        DockPanel.SetDock(actionBar, Dock.Bottom);
        root.Children.Add(actionBar);
        root.Children.Add(new ScheduleDialogLayout(editor, 820));
        dialog.Content = new Border { Background = Brush("#F6F8FC"), Child = root };
        dialog.PreviewKeyDown += (_, e) =>
        {
            if (e.Key != System.Windows.Input.Key.Escape || saving) return;
            e.Handled = true;
            dialog.Close();
        };
        dialog.Closing += (_, e) => e.Cancel = saving || (dirty &&
            !Confirm("未保存的日程", "要放弃本次修改吗？", "放弃修改", "继续编辑", dialog));
    }
}
