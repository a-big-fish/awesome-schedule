using System;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Shapes;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed class IdeaBubble : Grid
{
    internal const string Label = "新点子";
    internal const string Purpose = "随手记下还没定时间、地点或下一步的想法，有空再安排。";
    readonly Button button;
    readonly Border badge;
    readonly TextBlock count;

    internal IdeaBubble(Action open)
    {
        HorizontalAlignment = HorizontalAlignment.Right;
        VerticalAlignment = VerticalAlignment.Bottom;
        Margin = new(0, 0, 4, 14);
        Visibility = Visibility.Collapsed;

        var icon = new Path
        {
            Data = Geometry.Parse("M 8,5 H 24 V 28 L 16,22 L 8,28 Z M 12,11 H 20 M 14,14 H 18"),
            Width = 20, Height = 26, Stretch = Stretch.Uniform, Stroke = Brush("#6B3FD0"),
            StrokeThickness = 1.8, StrokeLineJoin = PenLineJoin.Round,
            StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round
        };
        button = Button(Label, () => { });
        button.Width = button.Height = 48;
        button.Margin = new(0);
        button.Padding = new(0);
        button.Background = Brush("#F2ECFF");
        button.BorderBrush = Brush("#D9CCF8");
        button.Content = icon;
        button.Effect = new DropShadowEffect { Color = Color.FromRgb(89, 62, 157), BlurRadius = 13, ShadowDepth = 3, Opacity = .2 };

        var tip = new StackPanel { MaxWidth = 240 };
        var heading = Text(Label, 14);
        heading.FontWeight = FontWeights.SemiBold;
        tip.Children.Add(heading);
        tip.Children.Add(Text(Purpose, 13, "#52647D", new(0, 4, 0, 0)));
        button.ToolTip = new ToolTip { Content = tip, Placement = PlacementMode.Top, ShowsToolTipOnKeyboardFocus = true };
        ToolTipService.SetInitialShowDelay(button, 350);
        AutomationProperties.SetHelpText(button, Purpose);
        Children.Add(button);

        count = new TextBlock { FontSize = 11, FontWeight = FontWeights.Bold, Foreground = Brushes.White,
            HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        badge = new Border
        {
            MinWidth = 19, Height = 19, Padding = new(3, 0, 3, 0), CornerRadius = new(10),
            Background = Brush("#BC294D"), BorderBrush = Brushes.White, BorderThickness = new(1),
            HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Top,
            Margin = new(0, -4, -4, 0), IsHitTestVisible = false, Child = count
        };
        Children.Add(badge);
        Point? dragOrigin = null;
        Thickness dragMargin = Margin;
        bool dragging = false;
        button.PreviewMouseLeftButtonDown += (_, e) =>
        {
            if (e.ClickCount != 1 || Parent is not FrameworkElement parent) return;
            dragOrigin = e.GetPosition(parent);
            dragMargin = Margin;
            dragging = false;
        };
        button.PreviewMouseMove += (_, e) =>
        {
            if (dragOrigin is not { } origin || Parent is not FrameworkElement parent ||
                e.LeftButton != System.Windows.Input.MouseButtonState.Pressed) return;
            var point = e.GetPosition(parent);
            double dx = point.X - origin.X, dy = point.Y - origin.Y;
            if (!dragging && Math.Abs(dx) < 4 && Math.Abs(dy) < 4) return;
            if (!dragging)
            {
                dragging = true;
                button.CaptureMouse();
            }
            double maxRight = Math.Max(4, parent.ActualWidth - ActualWidth - 4);
            double maxBottom = Math.Max(4, parent.ActualHeight - ActualHeight - 4);
            Margin = new Thickness(0, 0,
                Math.Clamp(dragMargin.Right - dx, 4, maxRight),
                Math.Clamp(dragMargin.Bottom - dy, 4, maxBottom));
            button.Cursor = System.Windows.Input.Cursors.SizeAll;
            e.Handled = true;
        };
        button.PreviewMouseLeftButtonUp += (_, e) =>
        {
            if (button.IsMouseCaptured) button.ReleaseMouseCapture();
            button.Cursor = System.Windows.Input.Cursors.Arrow;
            if (dragging)
            {
                e.Handled = true;
            }
            else if (e.ChangedButton == System.Windows.Input.MouseButton.Left)
            {
                e.Handled = true;
                open();
            }
            dragging = false;
            dragOrigin = null;
        };
        button.PreviewKeyDown += (_, e) =>
        {
            if (e.Key is not (System.Windows.Input.Key.Enter or System.Windows.Input.Key.Space)) return;
            e.Handled = true;
            open();
        };
        button.LostMouseCapture += (_, _) =>
        {
            button.Cursor = System.Windows.Input.Cursors.Arrow;
            dragging = false;
            dragOrigin = null;
        };
    }

    internal void ShowCount(int pending)
    {
        count.Text = pending > 99 ? "99+" : pending.ToString();
        badge.Visibility = pending > 0 ? Visibility.Visible : Visibility.Collapsed;
        AutomationProperties.SetName(button, pending > 0 ? $"{Label}，{pending} 条未安排" : Label);
        Visibility = Visibility.Visible;
    }
}
