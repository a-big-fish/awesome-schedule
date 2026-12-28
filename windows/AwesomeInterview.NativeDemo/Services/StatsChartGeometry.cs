using System;
using System.Collections.Generic;
using System.Linq;
using AwesomeInterview.NativeDemo.Data;

namespace AwesomeInterview.NativeDemo;

internal sealed record StatsSeries(string Key, string Label, string Color, IReadOnlyList<int> Values, int Total);

internal sealed record StatsAxisLabel(int Index, string Text);

internal sealed record StatsPoint(double X, double Y);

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
}
