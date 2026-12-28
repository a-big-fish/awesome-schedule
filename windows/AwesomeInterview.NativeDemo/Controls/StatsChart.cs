using System;
using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using AwesomeInterview.NativeDemo.Data;

namespace AwesomeInterview.NativeDemo;

// Four-line daily stats chart built from plain WPF primitives (no chart library).
// The legend, totals and range are real TextBlocks; the plot draws its axes, date
// labels and smooth curves in OnRender so it follows the available width.
internal sealed class StatsChart : Grid
{
    readonly WrapPanel legend = new() { Orientation = Orientation.Horizontal, Margin = new(0, 0, 0, 6) };
    readonly StatsPlot plot = new() { Height = 220, HorizontalAlignment = HorizontalAlignment.Stretch };
    readonly TextBlock totals = new()
    {
        FontSize = 12, Foreground = WorkspaceControls.Brush("#52647D"),
        TextWrapping = TextWrapping.Wrap, Margin = new(0, 8, 0, 0)
    };
    readonly TextBlock range = new()
    {
        FontSize = 11, Foreground = WorkspaceControls.Brush("#8492A6"),
        TextWrapping = TextWrapping.Wrap, Margin = new(0, 4, 0, 0)
    };
    readonly TextBlock empty = new()
    {
        Text = "暂无统计数据", FontSize = 13, Foreground = WorkspaceControls.Brush("#8492A6"),
        Margin = new(0, 8, 0, 0), Visibility = Visibility.Collapsed
    };

    internal StatsChartModel? Model { get; private set; }

    internal StatsChart()
    {
        for (int row = 0; row < 5; row++) RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        Children.Add(legend);
        Children.Add(plot);
        Grid.SetRow(plot, 1);
        Children.Add(totals);
        Grid.SetRow(totals, 2);
        Children.Add(range);
        Grid.SetRow(range, 3);
        Children.Add(empty);
        Grid.SetRow(empty, 4);
        SetData(null);
    }

    internal void SetData(DailyStats? stats)
    {
        var model = StatsChartGeometry.Build(stats);
        Model = model;
        System.Windows.Automation.AutomationProperties.SetName(this, model.HasData
            ? $"最近 {model.Dates.Count} 天统计曲线图：完成 {model.Totals.Completed}，未完成 {model.Totals.Unfinished}，" +
              $"过期未完成 {model.Totals.Expired}，新建 {model.Totals.Created}"
            : "统计曲线图：暂无统计数据");
        legend.Children.Clear();
        if (!model.HasData)
        {
            legend.Visibility = Visibility.Collapsed;
            plot.Visibility = Visibility.Collapsed;
            totals.Visibility = Visibility.Collapsed;
            range.Visibility = Visibility.Collapsed;
            empty.Visibility = Visibility.Visible;
            plot.Model = null;
            return;
        }
        legend.Visibility = Visibility.Visible;
        plot.Visibility = Visibility.Visible;
        totals.Visibility = Visibility.Visible;
        range.Visibility = Visibility.Visible;
        empty.Visibility = Visibility.Collapsed;
        foreach (var series in model.Series)
        {
            var item = new StackPanel
            {
                Orientation = Orientation.Horizontal, Margin = new(0, 0, 16, 4),
                VerticalAlignment = VerticalAlignment.Center
            };
            item.Children.Add(new Border
            {
                Width = 18, Height = 3, CornerRadius = new CornerRadius(1.5),
                Background = WorkspaceControls.Brush(series.Color), VerticalAlignment = VerticalAlignment.Center
            });
            item.Children.Add(new TextBlock
            {
                Text = series.Label, FontSize = 12, Foreground = WorkspaceControls.Brush("#52647D"),
                Margin = new(6, 0, 0, 0), VerticalAlignment = VerticalAlignment.Center
            });
            legend.Children.Add(item);
        }
        totals.Text = $"合计：完成 {model.Totals.Completed} · 未完成 {model.Totals.Unfinished} · " +
            $"过期未完成 {model.Totals.Expired} · 新建 {model.Totals.Created}";
        range.Text = model.RangeText;
        plot.Model = model;
    }
}

internal sealed class StatsPlot : FrameworkElement
{
    StatsChartModel? model;

    internal StatsChartModel? Model
    {
        get => model;
        set { model = value; InvalidateVisual(); }
    }

    protected override void OnRenderSizeChanged(SizeChangedInfo sizeInfo)
    {
        base.OnRenderSizeChanged(sizeInfo);
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double width = ActualWidth, height = ActualHeight;
        if (width <= 0 || height <= 0 || model is not { HasData: true } data) return;
        const double left = 34, right = 10, top = 8, bottom = 22;
        double plotLeft = left, plotTop = top;
        double plotWidth = Math.Max(1, width - left - right);
        double plotHeight = Math.Max(1, height - top - bottom);
        var gridPen = new Pen(WorkspaceControls.Brush("#E8EDF5"), 1);
        var axisPen = new Pen(WorkspaceControls.Brush("#CBD5E1"), 1);
        double pixelsPerDip = VisualTreeHelper.GetDpi(this).PixelsPerDip;

        foreach (int tick in data.YTicks)
        {
            double y = plotTop + plotHeight - plotHeight * tick / data.MaxValue;
            dc.DrawLine(gridPen, new Point(plotLeft, y), new Point(plotLeft + plotWidth, y));
            var label = Format(tick.ToString(CultureInfo.InvariantCulture), 10, "#8492A6", pixelsPerDip);
            dc.DrawText(label, new Point(Math.Max(0, plotLeft - label.Width - 6), y - label.Height / 2));
        }
        dc.DrawLine(axisPen, new Point(plotLeft, plotTop + plotHeight),
            new Point(plotLeft + plotWidth, plotTop + plotHeight));

        foreach (var axis in data.AxisLabels)
        {
            double x = XFor(axis.Index, data.Dates.Count, plotLeft, plotWidth);
            var label = Format(axis.Text, 10, "#8492A6", pixelsPerDip);
            double textLeft = Math.Clamp(x - label.Width / 2, 0, Math.Max(0, width - label.Width));
            dc.DrawText(label, new Point(textLeft, plotTop + plotHeight + 5));
        }

        foreach (var series in data.Series)
        {
            var points = StatsChartGeometry.Points(series.Values, data.MaxValue, plotLeft, plotTop, plotWidth, plotHeight);
            if (points.Count == 0) continue;
            var brush = WorkspaceControls.Brush(series.Color);
            var pen = new Pen(brush, 2)
            {
                LineJoin = PenLineJoin.Round, StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round
            };
            var segments = StatsChartGeometry.Curve(points, plotTop, plotTop + plotHeight);
            if (segments.Count > 0)
                dc.DrawGeometry(null, pen, StatsChartGeometry.CurveGeometry(points, segments));
            foreach (var point in points)
                dc.DrawEllipse(brush, null, new Point(point.X, point.Y), 2.2, 2.2);
        }
    }

    static double XFor(int index, int count, double left, double width) =>
        count <= 1 ? left + width / 2 : left + width * index / (count - 1);

    static FormattedText Format(string text, double size, string color, double pixelsPerDip) =>
        new(text, CultureInfo.CurrentCulture, FlowDirection.LeftToRight,
            new Typeface("Microsoft YaHei UI"), size, WorkspaceControls.Brush(color), pixelsPerDip);
}
