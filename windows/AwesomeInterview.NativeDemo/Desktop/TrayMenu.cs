using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using Forms = System.Windows.Forms;

namespace AwesomeInterview.NativeDemo;

/// <summary>
/// A rounded, app-styled replacement for the native tray context menu.
/// WinForms' ContextMenuStrip always draws a square system menu, which clashes
/// with the rounded portable window and the rest of the client.
/// </summary>
internal sealed class TrayMenu : Window
{
    readonly StackPanel items = new();

    internal TrayMenu()
    {
        WindowStyle = WindowStyle.None;
        AllowsTransparency = true;
        Background = Brushes.Transparent;
        ShowInTaskbar = false;
        Topmost = true;
        ResizeMode = ResizeMode.NoResize;
        SizeToContent = SizeToContent.WidthAndHeight;
        ShowActivated = true;
        UseLayoutRounding = true;
        SnapsToDevicePixels = true;
        Opacity = 0;
        Content = new Border
        {
            CornerRadius = new CornerRadius(12),
            Background = Brushes.White,
            BorderBrush = new SolidColorBrush(Color.FromRgb(0xE4, 0xEA, 0xF2)),
            BorderThickness = new Thickness(1),
            Padding = new Thickness(6),
            Margin = new Thickness(10),
            Effect = new DropShadowEffect
            {
                BlurRadius = 18, ShadowDepth = 4, Direction = 270, Opacity = 0.18, Color = Colors.Black
            },
            Child = items
        };
        Deactivated += OnDeactivated;
        PreviewKeyDown += (_, e) =>
        {
            if (e.Key == Key.Escape) { Close(); e.Handled = true; }
        };
    }

    void OnDeactivated(object? sender, EventArgs args) => Close();

    protected override void OnClosing(System.ComponentModel.CancelEventArgs e)
    {
        // Closing an active HWND sends WM_ACTIVATE synchronously. Do not re-enter Close.
        Deactivated -= OnDeactivated;
        base.OnClosing(e);
        if (e.Cancel) Deactivated += OnDeactivated;
    }

    internal void Add(string label, Action action, bool enabled = true)
    {
        var button = new Button
        {
            Content = label,
            IsEnabled = enabled,
            HorizontalContentAlignment = HorizontalAlignment.Left,
            VerticalContentAlignment = VerticalAlignment.Center,
            Padding = new Thickness(12, 8, 12, 8),
            Margin = new Thickness(0, 1, 0, 1),
            MinWidth = 190,
            FontSize = 13,
            Background = Brushes.Transparent,
            BorderThickness = new Thickness(0),
            Foreground = new SolidColorBrush(Color.FromRgb(0x1E, 0x29, 0x3B)),
            Cursor = Cursors.Hand,
            Template = MenuButtonTemplate()
        };
        System.Windows.Automation.AutomationProperties.SetName(button, label);
        button.Click += (_, _) => { Close(); action(); };
        items.Children.Add(button);
    }

    internal void AddSeparator()
    {
        items.Children.Add(new Border
        {
            Height = 1,
            Background = new SolidColorBrush(Color.FromRgb(0xE4, 0xEA, 0xF2)),
            Margin = new Thickness(6, 4, 6, 4)
        });
    }

    internal void ShowAtCursor(Window owner)
    {
        var cursor = Forms.Cursor.Position;
        var dpi = VisualTreeHelper.GetDpi(owner);
        var point = new Point(cursor.X / dpi.DpiScaleX, cursor.Y / dpi.DpiScaleY);
        var screen = Forms.Screen.FromPoint(cursor);
        var area = new Rect(
            screen.WorkingArea.Left / dpi.DpiScaleX, screen.WorkingArea.Top / dpi.DpiScaleY,
            screen.WorkingArea.Width / dpi.DpiScaleX, screen.WorkingArea.Height / dpi.DpiScaleY);
        Left = point.X;
        Top = point.Y;
        Show();
        UpdateLayout();
        double left = Math.Min(point.X, area.Right - ActualWidth);
        double top = Math.Min(point.Y, area.Bottom - ActualHeight);
        Left = Math.Max(left, area.Left);
        Top = Math.Max(top, area.Top);
        Opacity = 1;
        Activate();
    }

    static ControlTemplate MenuButtonTemplate()
    {
        var template = new ControlTemplate(typeof(Button));
        var border = new FrameworkElementFactory(typeof(Border));
        border.Name = "bg";
        border.SetValue(Border.CornerRadiusProperty, new CornerRadius(8));
        border.SetValue(Border.BackgroundProperty, Brushes.Transparent);
        border.SetValue(Border.PaddingProperty, new Thickness(12, 8, 12, 8));
        var presenter = new FrameworkElementFactory(typeof(ContentPresenter));
        presenter.SetValue(ContentPresenter.HorizontalAlignmentProperty, HorizontalAlignment.Left);
        presenter.SetValue(ContentPresenter.VerticalAlignmentProperty, VerticalAlignment.Center);
        border.AppendChild(presenter);
        template.VisualTree = border;
        var hover = new Trigger { Property = UIElement.IsMouseOverProperty, Value = true };
        hover.Setters.Add(new Setter(Border.BackgroundProperty,
            new SolidColorBrush(Color.FromRgb(0xF1, 0xF5, 0xFB)), "bg"));
        template.Triggers.Add(hover);
        var pressed = new Trigger { Property = Button.IsPressedProperty, Value = true };
        pressed.Setters.Add(new Setter(Border.BackgroundProperty,
            new SolidColorBrush(Color.FromRgb(0xE3, 0xEC, 0xFA)), "bg"));
        template.Triggers.Add(pressed);
        var disabled = new Trigger { Property = UIElement.IsEnabledProperty, Value = false };
        disabled.Setters.Add(new Setter(UIElement.OpacityProperty, 0.45));
        template.Triggers.Add(disabled);
        return template;
    }
}
