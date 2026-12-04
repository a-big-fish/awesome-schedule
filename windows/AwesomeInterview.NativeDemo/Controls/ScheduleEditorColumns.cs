using System.Windows;
using System.Windows.Controls;

namespace AwesomeInterview.NativeDemo;

internal sealed class ScheduleEditorColumns : Grid
{
    internal ScheduleEditorColumns(UIElement first, UIElement second, double twoColumnWidth, double firstWeight = 1,
        double secondWeight = 1, double gap = 16)
    {
        var firstColumn = new ColumnDefinition();
        var columnGap = new ColumnDefinition();
        var secondColumn = new ColumnDefinition();
        ColumnDefinitions.Add(firstColumn);
        ColumnDefinitions.Add(columnGap);
        ColumnDefinitions.Add(secondColumn);
        var rowGap = new RowDefinition();
        RowDefinitions.Add(new() { Height = GridLength.Auto });
        RowDefinitions.Add(rowGap);
        RowDefinitions.Add(new() { Height = GridLength.Auto });
        Children.Add(first);
        Children.Add(second);

        void Position(bool sideBySide)
        {
            firstColumn.Width = new(firstWeight, GridUnitType.Star);
            columnGap.Width = new(sideBySide ? gap : 0);
            secondColumn.Width = sideBySide ? new(secondWeight, GridUnitType.Star) : new(0);
            rowGap.Height = new(sideBySide ? 0 : gap);
            SetColumn(second, sideBySide ? 2 : 0);
            SetRow(second, sideBySide ? 0 : 2);
        }

        Position(false);
        SizeChanged += (_, e) =>
        {
            if (e.WidthChanged) Position(e.NewSize.Width >= twoColumnWidth);
        };
    }
}
