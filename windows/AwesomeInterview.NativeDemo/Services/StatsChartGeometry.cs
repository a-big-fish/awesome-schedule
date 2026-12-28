using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Media;
using AwesomeInterview.NativeDemo.Data;

namespace AwesomeInterview.NativeDemo;

internal sealed record StatsSeries(string Key, string Label, string Color, IReadOnlyList<int> Values, int Total);

internal sealed record StatsAxisLabel(int Index, string Text);

internal sealed record StatsPoint(double X, double Y);

internal sealed record StatsCurveSegment(StatsPoint Start, StatsPoint Control1, StatsPoint Control2, StatsPoint End);

internal sealed record StatsChartModel(
    IReadOnlyList<StatsSeries> Series,
    IReadOnlyList<string> Dates,
    IReadOnlyList<StatsAxisLabel> AxisLabels,
    IReadOnlyList<int> YTicks,
    int MaxValue,
    DailyStatsTotals Totals,
    string RangeText,
    bool HasData);

// Pure projection shared by the WPF chart and NativeChecks: four fixed series, one point
// per returned day, a non-zero scale for all-zero data and evenly spaced date labels.
internal static class StatsChartGeometry
{
    internal const string CompletedColor = "#16A34A";
    internal const string UnfinishedColor = "#EA580C";
    internal const string ExpiredColor = "#94A3B8";
    internal const string CreatedColor = "#2563EB";
    internal const int DefaultAxisLabels = 6;

    internal static StatsChartModel Build(DailyStats? stats)
    {
        var days = (stats?.Days ?? new List<DailyStatsDay>()).Where(day => day != null).ToList();
        var totals = stats?.Totals ?? new DailyStatsTotals();
        var series = new[]
        {
            new StatsSeries("completed", "完成", CompletedColor,
                days.Select(day => day.Completed).ToArray(), totals.Completed),
            new StatsSeries("unfinished", "未完成", UnfinishedColor,
                days.Select(day => day.Unfinished).ToArray(), totals.Unfinished),
            new StatsSeries("expired", "过期未完成", ExpiredColor,
                days.Select(day => day.Expired).ToArray(), totals.Expired),
            new StatsSeries("created", "新建", CreatedColor,
                days.Select(day => day.Created).ToArray(), totals.Created)
        };
        int max = series.SelectMany(item => item.Values).DefaultIfEmpty(0).Max();
        int scale = Math.Max(1, max);
        var dates = days.Select(day => day.Date ?? "").ToArray();
        string range = stats?.Range is { Start: { Length: > 0 } start, End: { Length: > 0 } end }
            ? $"{start} 至 {end}"
            : dates.Length > 0 ? $"{dates[0]} 至 {dates[^1]}" : "";
        string timezone = string.IsNullOrWhiteSpace(stats?.Timezone) ? "" : stats!.Timezone;
        string rangeText = string.Join(" · ", new[] { range, timezone }.Where(part => part.Length > 0));
        return new StatsChartModel(series, dates, AxisLabels(dates), YTicks(scale), scale, totals, rangeText,
            days.Count > 0);
    }

    internal static IReadOnlyList<StatsAxisLabel> AxisLabels(IReadOnlyList<string> dates,
        int maxLabels = DefaultAxisLabels)
    {
        if (dates.Count == 0) return Array.Empty<StatsAxisLabel>();
        if (maxLabels < 2 || dates.Count <= maxLabels)
            return dates.Select((date, index) => new StatsAxisLabel(index, ShortDate(date))).ToArray();
        var indexes = new SortedSet<int>();
        for (int index = 0; index < maxLabels; index++)
            indexes.Add((int)Math.Round(index * (dates.Count - 1) / (double)(maxLabels - 1)));
        return indexes.Select(index => new StatsAxisLabel(index, ShortDate(dates[index]))).ToArray();
    }

    internal static string ShortDate(string date) => date.Length >= 10 ? date[5..10] : date;

    internal static IReadOnlyList<int> YTicks(int maxValue, int intervals = 4)
    {
        int scale = Math.Max(1, maxValue);
        var ticks = new SortedSet<int>();
        for (int index = 0; index <= intervals; index++)
            ticks.Add((int)Math.Round(scale * index / (double)intervals));
        ticks.Add(0);
        ticks.Add(scale);
        return ticks.ToArray();
    }

    internal static IReadOnlyList<StatsPoint> Points(IReadOnlyList<int> values, int maxValue,
        double left, double top, double width, double height)
    {
        if (values.Count == 0) return Array.Empty<StatsPoint>();
        double scale = Math.Max(1, maxValue);
        var points = new StatsPoint[values.Count];
        for (int index = 0; index < values.Count; index++)
        {
            double x = values.Count == 1 ? left + width / 2 : left + width * index / (values.Count - 1);
            double y = top + height - height * Math.Clamp(values[index], 0, scale) / scale;
            points[index] = new StatsPoint(x, y);
        }
        return points;
    }

    // Smooth curve through every data point: monotone cubic Hermite tangents
    // (Fritsch-Carlson) converted to cubic Bezier segments. Monotone tangents keep the
    // curve inside the data range, and control points are clamped to the plot area so
    // the rendered curve can never leave it.
    internal static IReadOnlyList<StatsCurveSegment> Curve(IReadOnlyList<StatsPoint> points,
        double top, double bottom)
    {
        if (points.Count < 2) return Array.Empty<StatsCurveSegment>();
        int count = points.Count;
        var slopes = new double[count - 1];
        for (int index = 0; index < count - 1; index++)
        {
            double dx = points[index + 1].X - points[index].X;
            slopes[index] = dx <= 0 ? 0 : (points[index + 1].Y - points[index].Y) / dx;
        }
        var tangents = new double[count];
        tangents[0] = slopes[0];
        tangents[count - 1] = slopes[count - 2];
        for (int index = 1; index < count - 1; index++)
            tangents[index] = (slopes[index - 1] + slopes[index]) / 2;
        for (int index = 0; index < count - 1; index++)
        {
            double slope = slopes[index];
            if (slope == 0)
            {
                tangents[index] = 0;
                tangents[index + 1] = 0;
                continue;
            }
            double alpha = tangents[index] / slope;
            double beta = tangents[index + 1] / slope;
            double magnitude = alpha * alpha + beta * beta;
            if (magnitude <= 9) continue;
            double scale = 3 / Math.Sqrt(magnitude);
            tangents[index] = scale * alpha * slope;
            tangents[index + 1] = scale * beta * slope;
        }
        double low = Math.Min(top, bottom), high = Math.Max(top, bottom);
        var segments = new StatsCurveSegment[count - 1];
        for (int index = 0; index < count - 1; index++)
        {
            var start = points[index];
            var end = points[index + 1];
            double dx = end.X - start.X;
            var control1 = new StatsPoint(start.X + dx / 3,
                Math.Clamp(start.Y + tangents[index] * dx / 3, low, high));
            var control2 = new StatsPoint(end.X - dx / 3,
                Math.Clamp(end.Y - tangents[index + 1] * dx / 3, low, high));
            segments[index] = new StatsCurveSegment(start, control1, control2, end);
        }
        return segments;
    }

    // Cubic Bezier path for the smooth curve, shared by the WPF plot and NativeChecks.
    internal static StreamGeometry CurveGeometry(IReadOnlyList<StatsPoint> points,
        IReadOnlyList<StatsCurveSegment> segments)
    {
        var geometry = new StreamGeometry();
        if (points.Count == 0) return geometry;
        using (var context = geometry.Open())
        {
            context.BeginFigure(new Point(points[0].X, points[0].Y), isFilled: false, isClosed: false);
            foreach (var segment in segments)
                context.BezierTo(new Point(segment.Control1.X, segment.Control1.Y),
                    new Point(segment.Control2.X, segment.Control2.Y),
                    new Point(segment.End.X, segment.End.Y), isStroked: true, isSmoothJoin: true);
        }
        geometry.Freeze();
        return geometry;
    }
}
