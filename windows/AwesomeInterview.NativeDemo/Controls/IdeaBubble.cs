using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Shapes;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed class IdeaBubble : Grid
{
    internal const string Label = "新点子";
    internal const string Purpose = "随手记下还没定时间、地点或下一步的想法，有空再安排。";
    readonly Button button;
    readonly Border badge;
    readonly TextBlock count;
    readonly Popup popup = new()
    {
        Placement = PlacementMode.Custom, StaysOpen = false, AllowsTransparency = true, PopupAnimation = PopupAnimation.Fade
    };
    readonly Action openAll;
    readonly Action<IdeaData> edit;
    readonly Action<IdeaData> arrange;
    readonly Action add;
    IReadOnlyList<IdeaData> pending = Array.Empty<IdeaData>();

    internal IdeaBubble(Action openAll, Action<IdeaData> edit, Action<IdeaData> arrange, Action add)
    {
        this.openAll = openAll;
        this.edit = edit;
        this.arrange = arrange;
        this.add = add;
        Visibility = Visibility.Collapsed;

        var icon = new Path
        {
            Data = Geometry.Parse("M 8,5 H 24 V 28 L 16,22 L 8,28 Z M 12,11 H 20 M 14,14 H 18"),
            Width = 20, Height = 26, Stretch = Stretch.Uniform, Stroke = Brush("#6B3FD0"),
            StrokeThickness = 1.8, StrokeLineJoin = PenLineJoin.Round,
            StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round
        };
        button = Button(Label, TogglePopup);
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

        popup.PlacementTarget = button;
        popup.CustomPopupPlacementCallback = PlaceInsideWindow;
        IsVisibleChanged += (_, _) => { if (!IsVisible) popup.IsOpen = false; };
        // The hover tip would otherwise sit on top of the panel it just opened.
        var tipContent = button.ToolTip;
        popup.Opened += (_, _) => button.ToolTip = null;
        popup.Closed += (_, _) => button.ToolTip = tipContent;
        Point? dragOrigin = null;
        Point bubbleOrigin = default;
        bool dragging = false;
        button.PreviewMouseLeftButtonDown += (_, e) =>
        {
            if (e.ClickCount != 1 || Parent is not FloatingIdeaLayer parent) return;
            dragOrigin = e.GetPosition(parent);
            bubbleOrigin = TranslatePoint(new Point(), parent);
            dragging = false;
        };
        button.PreviewMouseMove += (_, e) =>
        {
            if (dragOrigin is not { } origin || Parent is not FloatingIdeaLayer parent ||
                e.LeftButton != System.Windows.Input.MouseButtonState.Pressed) return;
            var point = e.GetPosition(parent);
            double dx = point.X - origin.X, dy = point.Y - origin.Y;
            if (!dragging && Math.Abs(dx) < 4 && Math.Abs(dy) < 4) return;
            if (!dragging)
            {
                dragging = true;
                popup.IsOpen = false;
                button.CaptureMouse();
            }
            parent.MoveTo(new Point(bubbleOrigin.X + dx, bubbleOrigin.Y + dy));
            button.Cursor = System.Windows.Input.Cursors.SizeAll;
            e.Handled = true;
        };
        button.PreviewMouseLeftButtonUp += (_, e) =>
        {
            if (dragging)
            {
                if (button.IsMouseCaptured) button.ReleaseMouseCapture();
                e.Handled = true;
            }
            button.Cursor = System.Windows.Input.Cursors.Arrow;
            dragging = false;
            dragOrigin = null;
        };
        button.LostMouseCapture += (_, _) =>
        {
            button.Cursor = System.Windows.Input.Cursors.Arrow;
            dragging = false;
            dragOrigin = null;
        };
    }

    internal void ShowIdeas(IReadOnlyList<IdeaData> ideas)
    {
        pending = ideas;
        int total = ideas.Count;
        count.Text = total > 99 ? "99+" : total.ToString();
        badge.Visibility = total > 0 ? Visibility.Visible : Visibility.Collapsed;
        AutomationProperties.SetName(button, total > 0 ? $"{Label}，{total} 条未安排" : Label);
        Visibility = Visibility.Visible;
    }

    void TogglePopup()
    {
        if (popup.IsOpen) { popup.IsOpen = false; return; }
        BuildPopup();
        popup.IsOpen = true;
    }

    // The button starts in the bottom right corner, where a screen-clamped popup would hang
    // over the window edge. Place the panel against the window instead of the desktop.
    CustomPopupPlacement[] PlaceInsideWindow(Size popupSize, Size targetSize, Point offset)
    {
        const double Gap = 8, Margin = 12;
        var window = Window.GetWindow(this);
        if (window is not { ActualWidth: > 0, ActualHeight: > 0 })
            return [new CustomPopupPlacement(new Point(0, -popupSize.Height - Gap), PopupPrimaryAxis.None)];
        var origin = TranslatePoint(new Point(0, 0), window);
        double left = Math.Clamp(origin.X, Margin, Math.Max(Margin, window.ActualWidth - popupSize.Width - Margin));
        double top = origin.Y - popupSize.Height - Gap;
        if (top < Margin) top = origin.Y + targetSize.Height + Gap;
        top = Math.Clamp(top, Margin, Math.Max(Margin, window.ActualHeight - popupSize.Height - Margin));
        return [new CustomPopupPlacement(new Point(left - origin.X, top - origin.Y), PopupPrimaryAxis.None)];
    }

    void BuildPopup()
    {
        var body = new StackPanel { Margin = new Thickness(16, 14, 16, 12), Width = 272 };
        body.Children.Add(Text("还没安排时间的点子", 15));
        body.Children.Add(Text("先记下来，有空再安排。", 12, "#8492A6", new(0, 4, 0, 10)));
        foreach (var idea in pending.Take(3))
        {
            var title = Text(idea.Title, 14, "#192C46", new(0, 4, 0, 4));
            title.TextTrimming = TextTrimming.CharacterEllipsis;
            body.Children.Add(title);
            var actions = new WrapPanel { Margin = new(0, 0, 0, 8) };
            actions.Children.Add(Button("安排时间", () => { popup.IsOpen = false; arrange(idea); }));
            actions.Children.Add(Button("修改", () => { popup.IsOpen = false; edit(idea); }));
            body.Children.Add(actions);
        }
        if (pending.Count == 0) body.Children.Add(Text("还没有待安排的点子。", 12, "#8492A6"));

        var footer = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right, Margin = new(0, 6, 0, 0) };
        footer.Children.Add(Button("查看全部新点子", () => { popup.IsOpen = false; openAll(); }));
        var addButton = Button("新增", () => { popup.IsOpen = false; add(); });
        addButton.Background = Brush("#285DDD");
        addButton.Foreground = Brushes.White;
        addButton.BorderBrush = Brush("#285DDD");
        footer.Children.Add(addButton);
        body.Children.Add(footer);

        popup.Child = new Border
        {
            Background = Brushes.White, BorderBrush = Brush("#E2E8F2"), BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(14), Child = body,
            Effect = new DropShadowEffect { Color = Color.FromRgb(40, 60, 90), BlurRadius = 18, ShadowDepth = 3, Opacity = .18 }
        };
    }
}
