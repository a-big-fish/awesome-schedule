using System;
using System.Linq;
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
    Window ScheduleDialog(string title, Window? owner, double width, double height, double minWidth, double minHeight,
        bool fitContent = false)
    {
        var dialog = new Window
        {
            Title = title,
            Owner = owner,
            Width = width,
            Height = fitContent ? double.NaN : height,
            MinWidth = minWidth,
            MinHeight = minHeight,
            MaxHeight = SystemParameters.WorkArea.Height - 40,
            FontFamily = FontFamily,
            Background = Brush("#F6F8FC"),
            SizeToContent = fitContent ? SizeToContent.Height : SizeToContent.Manual,
            WindowStartupLocation = owner == null ? WindowStartupLocation.CenterScreen : WindowStartupLocation.CenterOwner,
            ShowInTaskbar = owner == null,
            UseLayoutRounding = true
        };
        return dialog;
    }

    internal void ShowEventDetail(EventData item, Window? fallbackOwner = null)
    {
        var opening = WindowsDiagnostics.Measure("event", "dialog_render", Repository.Api);
        // A portable overlay can open a detail while the main window is in the tray.
        var main = (MainWindow)Owner;
        bool docked = fallbackOwner == null && Owner.IsVisible;
        var dialog = docked ? Owner : ScheduleDialog("日程详情", fallbackOwner, 440, 720, 380, 420);
        var layout = new DockPanel { Background = Brushes.White };
        var summary = new StackPanel { Margin = new Thickness(22, 0, 22, 18) };
        var repeat = item.RepeatWeekdays.Count > 0;
        var isOccurrence = item.Id.Contains('~');
        var series = repeat ? Repository.Current?.Events.FirstOrDefault(e => e.Id == item.Id.Split('~')[0]) : null;
        // A soft-deleted repeat series is only reachable from completed history.
        var deleted = item.DeletedAt != null || series?.DeletedAt != null;
        var status = deleted ? (item.CompletedAt != null ? "已删除 · 已完成" : "已删除")
            : item.CancelledAt != null ? "已废除" : item.CompletedAt != null ? "已完成" : "待完成";
        var title = Text(item.Title, 22, margin: new Thickness(0, 18, 0, 16));
        title.FontWeight = FontWeights.SemiBold;
        summary.Children.Add(title);

        void Rule() => summary.Children.Add(new Border { Height = 1, Background = Brush("#E9EDF4"), Margin = new(0,5,0,13) });
        void Row(string glyph, string label, string value)
        {
            var row = new DockPanel { Margin = new(0, 0, 0, 12) };
            var icon = ScheduleIcon(glyph);
            icon.VerticalAlignment = VerticalAlignment.Top;
            icon.Margin = new(0, 3, 10, 0);
            row.Children.Add(icon);
            var key = Text(label, 13, "#62748C");
            key.Width = 70;
            row.Children.Add(key);
            row.Children.Add(Text(value, 13));
            summary.Children.Add(row);
        }
        var start = item.Local(item.StartAt);
        var end = item.Local(item.EndAt);
        var span = item.EndAt - item.StartAt;
        var duration = (span.Days > 0 ? $"{span.Days} 天 " : "") +
            (span.Hours > 0 ? $"{span.Hours} 小时 " : "") + (span.Minutes > 0 ? $"{span.Minutes} 分钟" : "");
        Row("\uE787", "日期", start.Date == end.Date ? $"{start:yyyy年M月d日}  {Weekdays[((int)start.DayOfWeek + 6) % 7]}" :
            $"{start:yyyy.MM.dd} – {end:yyyy.MM.dd}");
        Row("\uE823", "时间", $"{start:HH:mm}  →  {end:HH:mm}   {duration.Trim()}");
        Row("\uEA8F", "系统提醒", item.ReminderOffsetsMinutes.Count == 0 ? "未开启" :
            string.Join("、", item.ReminderOffsetsMinutes.OrderBy(x => x).Select(ReminderLabel)));
        if (item.RepeatWeekdays.Count > 0)
            Row("\uE8EE", "每周重复", string.Join("、", item.RepeatWeekdays.Where(x => x is >= 0 and < 7).Select(x => Weekdays[x])));
        Rule();
        bool hasLocation = !string.IsNullOrWhiteSpace(item.LocationText);
        bool hasRoom = !string.IsNullOrWhiteSpace(item.RoomNumber);
        if (hasLocation) Row("\uE707", "地点", item.LocationText!);
        if (hasRoom) Row("\uE714", "会议号", item.RoomNumber!);
        if (!string.IsNullOrWhiteSpace(item.Position)) Row("\uE821", "应聘岗位", item.Position);
        if (item.RepeatWeekdays.Count > 0)
            summary.Children.Add(Text($"重复任务 · 连续完成 {item.RepeatStreak} 天 · 累积未完成 {item.RepeatMissed} 天", 12, "#52647D", new Thickness(0, 0, 0, 8)));
        if (deleted)
            summary.Children.Add(Text("该重复系列已删除，已完成的打卡记录仍保留在此。", 12, "#A85B23", new Thickness(0, 0, 0, 8)));

        var links = new WrapPanel();
        if (item.MeetingUrl != null) links.Children.Add(DetailButton("点击入会", () => OpenLink(item.MeetingUrl)));
        if (item.LocationUrl != null) links.Children.Add(DetailButton("查看地图", () => OpenLink(item.LocationUrl)));
        if (item.ReferenceLinks.Count > 0)
            links.Children.Add(DetailButton($"参考资料 · {item.ReferenceLinks.Count}", () => ShowDetailReferences(dialog, item)));
        if (links.Children.Count > 0) summary.Children.Add(links);

        AddRemarks("备注", item.Note);
        if (item.CompletedAt != null) AddRemarks("完成注释", item.CompletionNote);
        void AddRemarks(string label, string? value)
        {
            if (string.IsNullOrWhiteSpace(value)) return;
            var note = new StackPanel();
            var noteBar = new DockPanel { Margin = new Thickness(0, 3, 0, 3) };
            noteBar.Children.Add(Text(label, 13, "#52647D", new Thickness(0, 6, 0, 0)));
            var parts = ScheduleNoteImages.Parts(value).ToArray();
            var full = DetailButton("查看完整" + label, () => ShowFullNote(dialog, value));
            full.HorizontalAlignment = HorizontalAlignment.Right;
            noteBar.Children.Add(full);
            note.Children.Add(noteBar);
            bool imageShown = false;
            foreach (var part in parts.Where(part => part.IsImage || !string.IsNullOrWhiteSpace(part.Value)).Take(3))
            {
                if (!part.IsImage) note.Children.Add(DetailText(part.Value.Trim(), 14, parts.Length == 1 ? 4 : 2));
                else
                {
                    if (imageShown) break;
                    imageShown = true;
                    AddNoteContent(note, new[] { part }, dialog, 156);
                }
            }
            note.Margin = new Thickness(0, 7, 0, 0);
            summary.Children.Add(note);
        }

        var edits = new StackPanel();
        Rule();
        var priority = new Slider { Minimum = 1, Maximum = 20, Value = item.Priority, IsSnapToTickEnabled = true, TickFrequency = 1 };
        AutomationProperties.SetName(priority, "日程优先级");
        var priorityLabel = Text($"优先级 {priority.Value:0} / 20", 14, "#52647D", new Thickness(0, 0, 0, 6));
        edits.Children.Add(priorityLabel);
        priority.Margin = new(0, 0, 0, 14);
        edits.Children.Add(priority);

        var message = Text("", 13, "#B42332", new Thickness(0, 6, 0, 0));
        message.Visibility = Visibility.Collapsed;
        bool saving = false;
        void Apply(Func<Task> work)
        {
            if (saving) return;
            Run(async () =>
            {
                saving = true;
                layout.IsEnabled = false;
                message.Visibility = Visibility.Collapsed;
                try { await work(); }
                catch (Exception error) when (WorkspaceRepository.Expected(error))
                {
                    message.Text = WorkspaceRepository.Explain(error);
                    message.Visibility = Visibility.Visible;
                }
                finally { layout.IsEnabled = true; saving = false; }
            });
        }

        void Finish()
        {
            saving = false;
            if (!docked) dialog.Close();
            else if (main.EventPanel.Child == layout) main.HideEventPanel();
        }
        if (!docked) dialog.Closing += (_, e) => e.Cancel = saving;

        void Edit(EventData target)
        {
            if (Repository.Current == null) return;
            var openingEditor = WindowsDiagnostics.Measure("schedule_new", "dialog_render", Repository.Api);
            var editor = ScheduleDialog("编辑日程", dialog, 1140, 760, 640, 450, fitContent: true);
            ShowEditorForm(target, null, target.Type, editor);
            RecordDialogRender(editor, openingEditor);
            if (editor.ShowDialog() == true) Finish();
        }

        var save = DetailButton("保存优先级", () => Apply(async () =>
        {
            await Repository.SetPriorityQueuedAsync(item, (int)priority.Value);
            await Repository.FlushSyncAsync();
            Finish();
        }));
        save.Margin = new Thickness(0, 10, 0, 12);
        save.Visibility = Visibility.Collapsed;
        priority.ValueChanged += (_, _) =>
        {
            priorityLabel.Text = $"优先级 {priority.Value:0} / 20";
            save.Visibility = (int)priority.Value != item.Priority ? Visibility.Visible : Visibility.Collapsed;
        };
        edits.Children.Add(save);

        var editLabel = isOccurrence ? "编辑整个重复系列" : "编辑日程";
        var edit = DetailButton(editLabel, () =>
        {
            if (!isOccurrence) Edit(item);
            else if (series != null && Confirm("编辑重复系列", "修改将应用到整个系列，单日完成记录保留。", "继续编辑", "取消", dialog))
                Edit(series);
        });
        edit.IsEnabled = !deleted && (!isOccurrence || series != null);
        edit.Background = Brush("#285DDD");
        edit.Foreground = Brush("#FFFFFF");
        edit.BorderBrush = Brush("#285DDD");
        if (!deleted && item.CancelledAt == null && (!repeat || isOccurrence))
        {
            var complete = DetailButton(item.CompletedAt == null ? "标记完成" : "恢复未完成", () =>
                Apply(async () => { await Repository.CompleteEventQueuedAsync(item); Finish(); }));
            complete.Background = Brush("#13745C");
            complete.BorderBrush = complete.Background;
            complete.Foreground = Brush("#FFFFFF");
            var actions = new System.Windows.Controls.Primitives.UniformGrid { Rows = 1 };
            actions.Children.Add(complete);
            if (item.CompletedAt == null)
                actions.Children.Add(DetailButton("备注完成", () => { if (ShowCompletionNote(item, dialog)) Finish(); }));
            edits.Children.Add(actions);
        }

        var menu = new ContextMenu();
        if (!deleted && repeat && item.RepeatClosedOn == null)
        {
            var endSeries = new MenuItem { Header = "结束重复系列" };
            endSeries.Click += (_, _) => {
                if (Confirm("结束重复系列", "从明天起不再生成任务，历史记录保留。", "结束系列", "取消", dialog))
                    Apply(async () => { await Repository.CloseRepeatQueuedAsync(item); Finish(); });
            };
            menu.Items.Add(endSeries);
        }
        if (!deleted)
        {
            var remove = new MenuItem { Header = repeat ? "删除整个重复系列" : "删除日程", Foreground = Brush("#B42332") };
            remove.Click += (_, _) => {
                var confirmation = repeat ? "删除后系列会从日历隐藏，已完成的打卡记录保留。" : "删除后无法恢复，是否删除这条日程？";
                if (Confirm("删除日程", confirmation, "删除日程", "取消", dialog))
                    Apply(async () => { await Repository.DeleteEventQueuedAsync(series ?? item); Finish(); });
            };
            menu.Items.Add(remove);
        }
        menu.Opened += (_, _) => {
            foreach (MenuItem option in menu.Items) option.IsEnabled = !Repository.Busy;
        };
        var more = DetailButton("更多", () => menu.IsOpen = true);
        more.Content = ScheduleIcon("\uE712");
        more.ToolTip = "更多操作";
        more.Padding = new(8, 6, 8, 6);
        AutomationProperties.SetName(more, "更多操作");
        more.Visibility = menu.Items.Count == 0 ? Visibility.Collapsed : Visibility.Visible;
        menu.PlacementTarget = more;
        menu.Placement = System.Windows.Controls.Primitives.PlacementMode.Bottom;
        edits.Children.Add(message);
        summary.Children.Add(edits);
        var bar = new DockPanel { Margin = new(20, 12, 12, 12) };
        var close = DetailButton("关闭", () => { if (!saving) Finish(); });
        close.Content = ScheduleIcon("\uE711");
        close.ToolTip = "关闭 (Esc)";
        AutomationProperties.SetName(close, "关闭日程详情");
        close.BorderThickness = new(0);
        DockPanel.SetDock(close, Dock.Right);
        bar.Children.Add(close);
        DockPanel.SetDock(more, Dock.Right);
        bar.Children.Add(more);
        edit.Content = isOccurrence ? "编辑系列" : "编辑";
        edit.ToolTip = deleted ? "已删除的重复系列不能编辑，完成记录仍保留。" : editLabel;
        DockPanel.SetDock(edit, Dock.Right);
        bar.Children.Add(edit);
        var category = Text(TypeLabel(item.Type) + "  ·  " + status, 13, "#345A98");
        category.VerticalAlignment = VerticalAlignment.Center;
        bar.Children.Add(category);
        var top = new Border { Child = bar, BorderThickness = new(0,0,0,1), BorderBrush = Brush("#E7ECF4") };
        DockPanel.SetDock(top, Dock.Top);
        layout.Children.Add(top);
        layout.Children.Add(new ScrollViewer { Content = summary, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        if (docked)
        {
            var session = Repository.Api;
            void CheckSession()
            {
                if (!Dispatcher.CheckAccess()) { Dispatcher.InvokeAsync(CheckSession); return; }
                if (session != Repository.Api || Repository.Current == null) Finish();
            }
            layout.Loaded += (_, _) => {
                if (main.EventPanel.Child != layout) return;
                opening.Complete();
                Repository.Changed += CheckSession;
                layout.Focusable = true;
                layout.Focus();
            };
            layout.Unloaded += (_, _) => Repository.Changed -= CheckSession;
            main.EventPanel.Child = layout;
            main.EventPanel.Visibility = Visibility.Visible;
        }
        else
        {
            dialog.PreviewKeyDown += (_, e) => {
                if (e.Key != System.Windows.Input.Key.Escape || saving) return;
                e.Handled = true;
                Finish();
            };
            dialog.Content = layout;
            RecordDialogRender(dialog, opening);
            dialog.ShowDialog();
        }
    }

    static void RecordDialogRender(Window dialog, WindowsMeasurement measure)
    {
        dialog.ContentRendered += FirstFrame;
        void FirstFrame(object? sender, EventArgs args)
        {
            dialog.ContentRendered -= FirstFrame;
            measure.Complete();
        }
    }

    void ShowFullNote(Window owner, string text)
    {
        var dialog = ScheduleDialog("完整备注", owner, 830, 670, 520, 360);
        var content = new StackPanel { Margin = new Thickness(22) };
        AddNoteContent(content, ScheduleNoteImages.Parts(text), dialog, 360);
        dialog.Content = new ScrollViewer { Content = content, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
        dialog.ShowDialog();
    }

    void ShowDetailReferences(Window owner, EventData item)
    {
        var dialog = ScheduleDialog("参考资料", owner, 680, 440, 440, 320);
        var content = new StackPanel { Margin = new Thickness(22) };
        foreach (var link in item.ReferenceLinks)
        {
            var name = !string.IsNullOrWhiteSpace(link.Title) ? link.Title :
                Uri.TryCreate(link.Url, UriKind.Absolute, out var uri) ? uri.Host : link.Url;
            var button = DetailButton(name, () => OpenLink(link.Url));
            button.ToolTip = link.Url;
            content.Children.Add(button);
        }
        dialog.Content = new ScrollViewer { Content = content, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
        dialog.ShowDialog();
    }

    static TextBlock DetailText(string value, double size, int lines)
    {
        var text = Text(value, size);
        text.LineHeight = Math.Ceiling(size * 1.35);
        text.LineStackingStrategy = LineStackingStrategy.BlockLineHeight;
        text.MaxHeight = text.LineHeight * lines;
        text.TextTrimming = TextTrimming.CharacterEllipsis;
        if (value.Length <= 240) text.ToolTip = value;
        return text;
    }

    static Button DetailButton(string caption, Action click)
    {
        var button = Button(caption, click);
        button.Margin = new Thickness(0, 2, 4, 3);
        button.MinHeight = 34;
        button.Padding = new Thickness(11, 6, 11, 6);
        return button;
    }
}
