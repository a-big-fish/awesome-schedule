using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SchedulePages
{
    void EnableSlotPreview(Canvas canvas, DateTime day, Func<double> height)
    {
        DateTime slot = default;
        var preview = Button("", () =>
        {
            ShowAddAt(day, slot);
        });
        preview.Background = Brush("#E0EEFF");
        preview.Foreground = Brush("#204C98");
        preview.BorderBrush = Brush("#9BBFFF");
        preview.Padding = new(4, 0, 4, 0);
        preview.MinHeight = 0;
        preview.Visibility = Visibility.Collapsed;
        Panel.SetZIndex(preview, 8);
        canvas.Children.Add(preview);
        void PreviewSlot(bool show) => preview.Visibility = show ? Visibility.Visible : Visibility.Collapsed;
        preview.LostKeyboardFocus += (_, _) => PreviewSlot(false);
        preview.PreviewKeyDown += (_, e) =>
        {
            if (e.Key == Key.Escape) { PreviewSlot(false); e.Handled = true; }
        };
        canvas.MouseLeftButtonDown += (_, e) =>
        {
            if (e.OriginalSource != canvas) return;
            var point = e.GetPosition(canvas);
            if (point.Y >= height()) return;
            slot = CalendarGesture.Slot(day, point.Y, height());
            preview.Content = $"＋ 新建日程  {slot:HH:mm}";
            preview.Width = Math.Min(174, canvas.ActualWidth);
            preview.Height = Math.Max(28, height() / 24);
            Canvas.SetLeft(preview, Math.Clamp(point.X - 16, 0, canvas.ActualWidth - preview.Width));
            Canvas.SetTop(preview, Math.Min((slot - day.Date).TotalHours * height() / 24, height() - preview.Height));
            PreviewSlot(true);
            preview.Focus();
            e.Handled = true;
        };
    }

    // Week rows group events by priority, so empty cells choose a date only.
    void EnableWeekPreview(Grid grid, DateTime first)
    {
        int column = 0;
        var preview = Button("＋ 新建日程", () => ShowAdd(first.AddDays(column)));
        preview.Background = Brush("#E0EEFF");
        preview.Foreground = Brush("#204C98");
        preview.BorderBrush = Brush("#9BBFFF");
        preview.Margin = new(6, 0, 6, 0);
        preview.VerticalAlignment = VerticalAlignment.Top;
        preview.Visibility = Visibility.Collapsed;
        grid.Children.Add(preview);
        preview.LostKeyboardFocus += (_, _) => preview.Visibility = Visibility.Collapsed;
        preview.PreviewKeyDown += (_, e) =>
        {
            if (e.Key == Key.Escape) { preview.Visibility = Visibility.Collapsed; e.Handled = true; }
        };
        grid.MouseLeftButtonDown += (_, e) =>
        {
            if (e.OriginalSource != grid) return;
            var point = e.GetPosition(grid);
            column = Math.Clamp((int)(point.X * 7 / grid.ActualWidth), 0, 6);
            for (int row = 1; row < grid.RowDefinitions.Count; row++)
            {
                var track = grid.RowDefinitions[row];
                if (point.Y < track.Offset || point.Y >= track.Offset + track.ActualHeight) continue;
                foreach (UIElement child in grid.Children)
                    if (child is Button && child != preview && Grid.GetColumn(child) == column && Grid.GetRow(child) == row)
                        return;
                Grid.SetColumn(preview, column);
                Grid.SetRow(preview, row);
                preview.Visibility = Visibility.Visible;
                preview.Focus();
                e.Handled = true;
                break;
            }
        };
    }

    // The adorner never participates in layout. A selected card stays in its priority column.
    sealed class RangeHandles(Button card, bool first, bool last) : Adorner(card)
    {
        protected override void OnRender(DrawingContext dc)
        {
            var size = card.RenderSize;
            var ink = Brush("#163E85");
            dc.DrawRoundedRectangle(Brush("#252563EB"), new Pen(ink, 1.5), new Rect(size), 6, 6);
            var arc = new Pen(ink, 3) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
            double h = Math.Min(15, size.Height / 2);
            if (first) Corner(size.Width - 4, 4, -1);
            if (last) Corner(4, size.Height - 4, 1);
            void Corner(double x, double y, int direction)
            {
                var shape = new StreamGeometry();
                using (var path = shape.Open())
                {
                    path.BeginFigure(new Point(x + 17 * direction, y), false, false);
                    path.LineTo(new Point(x + 6 * direction, y), true, false);
                    path.QuadraticBezierTo(new Point(x, y), new Point(x, y - direction * Math.Min(6, h)), true, false);
                    path.LineTo(new Point(x, y - direction * h), true, false);
                }
                dc.DrawGeometry(null, arc, shape);
            }
        }
    }

    void EnableCalendarDrag(Panel panel, Button card, EventData item, DateTime day,
        Func<double>? height = null, Action<double, double, string>? badge = null, Action? reset = null)
    {
        if (DragBlocker(item, day) is string reason) { ShowDragBlocker(card, reason); return; }
        var start = item.Local(item.StartAt);
        var end = item.Local(item.EndAt);
        bool repeat = CalendarDeadlinePalette.IsRepeating(item);
        bool first = height == null || CalendarProjection.DisplayTime(item.StartAt).Date == day.Date;
        bool last = height == null || CalendarProjection.DisplayTime(item.EndAt) <= day.Date.AddDays(1);
        var handles = new RangeHandles(card, first, last) { IsHitTestVisible = false };
        var arm = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(400) };
        var action = CalendarAction.None;
        var pending = (Start: start, End: end);
        int priority = item.Priority;
        const string AutoPriorityHint = "临期任务自动优先级 21–30，不可拖动；请在编辑器中修改手动优先级";
        bool Auto() => CalendarAutoPriority.For(item, DateTimeOffset.UtcNow) != null;
        bool pressed = false, editing = false, moved = false;
        Point origin = default;
        double top = 0, originalHeight = 0;
        var oldZ = Panel.GetZIndex(card);

        CalendarAction Hit(Point point)
        {
            if (first && point.X >= card.ActualWidth - 26 && point.Y <= 24) return CalendarAction.Start;
            if (last && point.X <= 26 && point.Y >= card.ActualHeight - 24) return CalendarAction.End;
            return CalendarAction.None;
        }

        void Clear()
        {
            arm.Stop();
            pressed = false;
            if (card.IsMouseCaptured) card.ReleaseMouseCapture();
            if (!editing) return;
            editing = false;
            AdornerLayer.GetAdornerLayer(card)?.Remove(handles);
            Panel.SetZIndex(card, oldZ);
            card.Cursor = Cursors.Hand;
            card.RenderTransform = Transform.Identity;
            if (height != null && originalHeight > 0)
            {
                Canvas.SetTop(card, top);
                card.Height = originalHeight;
            }
            ApplyPriorityColors(card, item, item.Priority);
            reset?.Invoke();
            Status.Text = "";
        }

        arm.Tick += (_, _) =>
        {
            arm.Stop();
            if (!pressed || !card.IsMouseCaptured || Mouse.LeftButton != MouseButtonState.Pressed) return;
            editing = true;
            Panel.SetZIndex(card, 4);
            AdornerLayer.GetAdornerLayer(card)?.Add(handles);
            card.Cursor = Cursors.SizeAll;
            Status.Text = (repeat ? "调整整个重复系列。" : "") + (Auto()
                ? "上下移动改时间；临期自动优先级 21–30 不可拖动，Esc 取消。"
                : "拖动右上角改开始、左下角改结束。上下移动，左右调优先级，Esc 取消。");
        };
        card.PreviewMouseLeftButtonDown += (_, e) =>
        {
            e.Handled = true;
            card.Focus();
            if (!card.CaptureMouse()) return;
            pressed = true;
            moved = false;
            pending = (start, end);
            priority = item.Priority;
            top = Canvas.GetTop(card);
            originalHeight = card.ActualHeight;
            origin = e.GetPosition(panel);
            action = Hit(e.GetPosition(card));
            if (!editing) arm.Start();
        };
        card.PreviewMouseMove += (_, e) =>
        {
            if (!pressed)
            {
                if (editing) card.Cursor = Hit(e.GetPosition(card)) == CalendarAction.None ? Cursors.SizeAll : Cursors.SizeNS;
                return;
            }
            var point = e.GetPosition(panel);
            var delta = point - origin;
            if (!moved && Math.Max(Math.Abs(delta.X), Math.Abs(delta.Y)) < 5) return;
            moved = true;
            if (!editing) { arm.Stop(); return; }
            if (action == CalendarAction.None)
                action = Math.Abs(delta.X) > Math.Abs(delta.Y) ? CalendarAction.Priority : CalendarAction.Move;
            string label;
            if (action == CalendarAction.Priority)
            {
                if (Auto())
                {
                    // Deadline-driven priority 21-30 is display-only, so a horizontal drag
                    // leaves it untouched; the manual value stays editable in the editor.
                    priority = item.Priority;
                    card.Cursor = Cursors.Arrow;
                    label = AutoPriorityHint;
                }
                else
                {
                    priority = Math.Clamp(item.Priority + (int)Math.Round((repeat ? delta.X : -delta.X) / 20), 1, 20);
                    card.Cursor = Cursors.SizeWE;
                    ApplyPriorityColors(card, item, priority);
                    label = $"优先级 {priority} / 20";
                }
            }
            else
            {
                card.Cursor = Cursors.SizeNS;
                double scale = height == null ? 2 : 1440 / height();
                int minutes = (int)Math.Round(delta.Y * scale / 5) * 5;
                pending = CalendarGesture.Adjust(start, end, action, minutes, repeat);
                double shift = (pending.Start - start).TotalMinutes / scale;
                if (height != null)
                {
                    double y = Math.Clamp(top + shift, 0, height() - 1);
                    double bottom = top + originalHeight + (pending.End - end).TotalMinutes / scale;
                    Canvas.SetTop(card, y);
                    card.Height = Math.Clamp(bottom - y, 1, height() - y);
                }
                else if (action == CalendarAction.Move) card.RenderTransform = new TranslateTransform(0, shift);
                label = $"{pending.Start:MM-dd HH:mm} – {pending.End:MM-dd HH:mm}";
            }
            Status.Text = action == CalendarAction.Priority && Auto() ? label : $"{label}，松开保存，Esc 取消";
            badge?.Invoke(Canvas.GetLeft(card), point.Y, label);
            e.Handled = true;
        };
        card.PreviewMouseLeftButtonUp += (_, e) =>
        {
            if (!pressed) return;
            e.Handled = true;
            pressed = false;
            arm.Stop();
            card.ReleaseMouseCapture();
            if (!editing) { if (!moved) ShowEventDetail(item); return; }
            if (!moved) return;
            Clear();
            if (priority != item.Priority) Run(() => SetPriorityTimelineAsync(item, priority));
            else if (pending != (start, end)) Run(() => MoveTimelineEventAsync(item, pending.Start, pending.End));
        };
        card.PreviewKeyDown += (_, e) =>
        {
            if (e.Key == Key.Escape) { Clear(); e.Handled = true; }
            if (!pressed && e.Key is Key.Left or Key.Right)
            {
                Clear();
                if (Auto())
                {
                    Status.Text = AutoPriorityHint;
                    e.Handled = true;
                    return;
                }
                int next = Math.Clamp(item.Priority + ((e.Key == Key.Right) == repeat ? 1 : -1), 1, 20);
                if (next != item.Priority) Run(() => SetPriorityTimelineAsync(item, next));
                e.Handled = true;
            }
        };
        card.LostMouseCapture += (_, _) => { if (pressed) Clear(); };
        card.LostKeyboardFocus += (_, _) => Clear();
        card.Unloaded += (_, _) => Clear();
    }
}
