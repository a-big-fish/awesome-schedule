using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace AwesomeInterview.NativeDemo;

internal sealed class ScheduleDialogLayout : Border
{
    internal ScheduleDialogLayout(UIElement summary, UIElement actions) : this(DetailColumns(summary, actions), 660)
    {
        Padding = new Thickness(18, 15, 18, 15);
    }

    internal ScheduleDialogLayout(FrameworkElement content, double minimumLayoutWidth)
    {
        content.Width = minimumLayoutWidth;
        Child = new Viewbox
        {
            Stretch = Stretch.Uniform,
            StretchDirection = StretchDirection.DownOnly,
            // The detail dialog has a fixed height, so center the card in the window
            // instead of pinning it to the top edge.
            VerticalAlignment = VerticalAlignment.Center,
            HorizontalAlignment = HorizontalAlignment.Center,
            Child = content
        };
        SizeChanged += (_, e) =>
        {
            content.Width = Math.Clamp(e.NewSize.Width - Padding.Left - Padding.Right, minimumLayoutWidth, 1200);
        };
    }

    static Grid DetailColumns(UIElement summary, UIElement actions)
    {
        var columns = new Grid();
        columns.ColumnDefinitions.Add(new ColumnDefinition());
        columns.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(16) });
        columns.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(250) });
        columns.Children.Add(summary);
        Grid.SetColumn(actions, 2);
        columns.Children.Add(actions);
        return columns;
    }
}
