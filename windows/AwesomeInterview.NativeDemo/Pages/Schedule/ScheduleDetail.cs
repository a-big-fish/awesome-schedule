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
    Window ScheduleDialog(string title, Window? owner, double width, double height, double minWidth, double minHeight)
    {
        return new Window
        {
            Title = title,
            Owner = owner,
            Width = width,
            Height = height,
            MinWidth = minWidth,
            MinHeight = minHeight,
            FontFamily = FontFamily,
            Background = Brushes.Transparent,
            WindowStyle = WindowStyle.None,
            AllowsTransparency = true,
            ResizeMode = ResizeMode.CanResize,
            WindowStartupLocation = owner == null ? WindowStartupLocation.CenterScreen : WindowStartupLocation.CenterOwner,
            ShowInTaskbar = owner == null,
            UseLayoutRounding = true
        };
    }

    static void SetDialogContent(Window dialog, UIElement content)
    {
        var frame = new Grid();
        frame.RowDefinitions.Add(new RowDefinition { Height = new GridLength(38) });
        frame.RowDefinitions.Add(new RowDefinition());
        var bar = new Grid { Background = Brush("#F6F8FC") };
        var title = Text(dialog.Title, 13, "#52647D", new Thickness(14, 0, 0, 0));
        title.VerticalAlignment = VerticalAlignment.Center;
        bar.Children.Add(title);
        var close = Button("✕", dialog.Close);
        close.Width = 34; close.Height = 30; close.Padding = new Thickness(0);
        close.HorizontalAlignment = HorizontalAlignment.Right;
        close.VerticalAlignment = VerticalAlignment.Center;
        close.Margin = new Thickness(0, 0, 8, 0);
        close.Background = Brushes.Transparent;
        close.BorderThickness = new Thickness(0);
        close.FontSize = 14;
        bar.Children.Add(close);
        bar.MouseLeftButtonDown += (_, e) => { if (e.ButtonState == System.Windows.Input.MouseButtonState.Pressed) dialog.DragMove(); };
        Grid.SetRow(bar, 0);
        frame.Children.Add(bar);
        Grid.SetRow((FrameworkElement)content, 1);
        frame.Children.Add(content);
        var shell = new Border
        {
            Background = Brush("#F6F8FC"), BorderBrush = Brush("#D6DFEC"), BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(16), ClipToBounds = true, Child = frame
        };
        dialog.Content = shell;
    }

    internal void ShowEventDetail(EventData item, Window? fallbackOwner = null)
    {
        var opening = WindowsDiagnostics.Measure("event", "dialog_render", Repository.Api);
        var owner = fallbackOwner ?? (Owner.IsVisible ? Owner : null);
        var dialog = ScheduleDialog("日程详情", owner, 1060, 700, 640, 420);
        var summary = new StackPanel();
        var status = item.CancelledAt != null ? " · 已废除" : item.CompletedAt != null ? " · 已完成" : "";
        summary.Children.Add(Text(TypeLabel(item.Type) + status, 13, "#285DDD"));
        var title = DetailText(item.Title, 25, 2);
        title.FontWeight = FontWeights.SemiBold;
        title.Margin = new Thickness(0, 7, 0, 12);
        summary.Children.Add(title);

        var times = new ScheduleEditorColumns(DetailField("开始时间", item.Local(item.StartAt).ToString("yyyy-MM-dd HH:mm")),
            DetailField("结束时间", item.Local(item.EndAt).ToString("yyyy-MM-dd HH:mm")), 275, gap: 10);
        summary.Children.Add(times);
        bool hasLocation = !string.IsNullOrWhiteSpace(item.LocationText);
        bool hasRoom = !string.IsNullOrWhiteSpace(item.RoomNumber);
        if (hasLocation && hasRoom)
            summary.Children.Add(new ScheduleEditorColumns(DetailField("地点", item.LocationText),
                DetailField("会议号", item.RoomNumber), 275, gap: 10));
        else if (hasLocation) summary.Children.Add(DetailField("地点", item.LocationText));
        else if (hasRoom) summary.Children.Add(DetailField("会议号", item.RoomNumber));
        if (!string.IsNullOrWhiteSpace(item.Position)) summary.Children.Add(DetailField("应聘岗位", item.Position));
        if (item.RepeatWeekdays.Count > 0)
            summary.Children.Add(Text($"重复任务 · 连续完成 {item.RepeatStreak} 天 · 累积未完成 {item.RepeatMissed} 天", 12, "#52647D", new Thickness(0, 0, 0, 8)));

        var links = new WrapPanel();
        if (item.MeetingUrl != null) links.Children.Add(DetailButton("点击入会", () => OpenLink(item.MeetingUrl)));
        if (item.LocationUrl != null) links.Children.Add(DetailButton("查看地图", () => OpenLink(item.LocationUrl)));
        if (item.ReferenceLinks.Count > 0)
            links.Children.Add(DetailButton($"参考资料 · {item.ReferenceLinks.Count}", () => ShowDetailReferences(dialog, item)));
        if (links.Children.Count > 0) summary.Children.Add(links);

        if (!string.IsNullOrWhiteSpace(item.Note))
        {
            var note = new StackPanel();
            var noteBar = new DockPanel { Margin = new Thickness(0, 3, 0, 3) };
            noteBar.Children.Add(Text("备注", 13, "#52647D", new Thickness(0, 6, 0, 0)));
            var parts = ScheduleNoteImages.Parts(item.Note).ToArray();
            var full = DetailButton("查看完整备注", () => ShowFullNote(dialog, item.Note));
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
        var editHeading = Text("编辑与操作", 17, margin: new Thickness(0, 0, 0, 12));
        editHeading.FontWeight = FontWeights.SemiBold;
        edits.Children.Add(editHeading);
        var priority = new Slider { Minimum = 1, Maximum = 20, Value = item.Priority, IsSnapToTickEnabled = true, TickFrequency = 1 };
        AutomationProperties.SetName(priority, "日程优先级");
        var priorityLabel = Text($"优先级 {priority.Value:0} / 20", 14, "#52647D", new Thickness(0, 0, 0, 6));
        edits.Children.Add(priorityLabel);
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
                edits.IsEnabled = false;
                message.Visibility = Visibility.Collapsed;
                try { await work(); }
                catch (Exception error) when (WorkspaceRepository.Expected(error))
                {
                    message.Text = WorkspaceRepository.Explain(error);
                    message.Visibility = Visibility.Visible;
                }
                finally { edits.IsEnabled = true; saving = false; }
            });
        }

        void Finish()
        {
            saving = false;
            dialog.Close();
        }
        dialog.Closing += (_, e) => e.Cancel = saving;

        void Edit(EventData target)
        {
            if (Repository.Current == null) return;
            var openingEditor = WindowsDiagnostics.Measure("schedule_new", "dialog_render", Repository.Api);
            var editor = ScheduleDialog("编辑日程", dialog, 1140, 760, 640, 450);
            ShowEditorForm(target, null, target.Type, editor);
            RecordDialogRender(editor, openingEditor);
            if (editor.ShowDialog() == true) dialog.Close();
        }

        var save = DetailButton("保存优先级", () => Apply(async () =>
        {
            await Repository.SetPriorityQueuedAsync(item, (int)priority.Value);
            await Repository.FlushSyncAsync();
            Finish();
        }));
        save.Margin = new Thickness(0, 10, 0, 12);
        save.IsEnabled = false;
        priority.ValueChanged += (_, _) =>
        {
            priorityLabel.Text = $"优先级 {priority.Value:0} / 20";
            save.IsEnabled = (int)priority.Value != item.Priority;
        };
        edits.Children.Add(save);

        var repeat = item.RepeatWeekdays.Count > 0;
        var isOccurrence = item.Id.Contains('~');
        var series = repeat ? Repository.Current?.Events.FirstOrDefault(e => e.Id == item.Id.Split('~')[0]) : null;
        var editLabel = isOccurrence ? "编辑整个重复系列" : "编辑日程";
        var edit = DetailButton(editLabel, () =>
        {
            if (!isOccurrence) Edit(item);
            else if (series != null && Confirm("编辑重复系列", "修改将应用到整个系列，单日完成记录保留。", "继续编辑", "取消", dialog))
                Edit(series);
        });
        edit.IsEnabled = !isOccurrence || series != null;
        edit.Background = Brush("#285DDD");
        edit.Foreground = Brush("#FFFFFF");
        edit.BorderBrush = Brush("#285DDD");
        edits.Children.Add(edit);

        if (repeat && item.RepeatClosedOn == null)
        {
            var endSeries = DetailButton("结束重复系列", () =>
            {
                if (Confirm("结束重复系列", "从明天起不再生成任务，历史记录保留。", "结束系列", "取消", dialog))
                    Apply(async () => { await Repository.CloseRepeatQueuedAsync(item); Finish(); });
            });
            endSeries.IsEnabled = !Repository.Busy;
            edits.Children.Add(endSeries);
        }

        var remove = DetailButton(repeat ? "删除整个重复系列" : "删除日程", () =>
        {
            var confirmation = repeat ? "删除后整个系列都无法恢复，是否继续？" : "删除后无法恢复，是否删除这条日程？";
            if (Confirm("删除日程", confirmation, "删除日程", "取消", dialog))
                Apply(async () => { await Repository.DeleteEventQueuedAsync(series ?? item); Finish(); });
        });
        remove.Foreground = Brush("#B42332");
        remove.IsEnabled = !Repository.Busy;
        edits.Children.Add(remove);
        edits.Children.Add(DetailButton("关闭", dialog.Close));
        edits.Children.Add(message);
        dialog.PreviewKeyDown += (_, e) =>
        {
            if (e.Key != System.Windows.Input.Key.Escape || saving) return;
            e.Handled = true;
            dialog.Close();
        };
        SetDialogContent(dialog, new ScheduleDialogLayout(DetailCard(summary), DetailCard(edits)));
        RecordDialogRender(dialog, opening);
        dialog.ShowDialog();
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
        SetDialogContent(dialog, new ScrollViewer { Content = content, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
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
        SetDialogContent(dialog, new ScrollViewer { Content = content, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        dialog.ShowDialog();
    }

    static Border DetailCard(StackPanel panel)
    {
        var card = Surface(panel, new Thickness(18, 15, 18, 15));
        card.Margin = new Thickness(0);
        card.VerticalAlignment = VerticalAlignment.Top;
        return card;
    }

    static StackPanel DetailField(string label, string? value)
    {
        var field = new StackPanel { Margin = new Thickness(0, 0, 0, 8) };
        field.Children.Add(Text(label, 12, "#52647D", new Thickness(0, 0, 0, 3)));
        field.Children.Add(DetailText(string.IsNullOrWhiteSpace(value) ? "未填写" : value, 14, 2));
        return field;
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
