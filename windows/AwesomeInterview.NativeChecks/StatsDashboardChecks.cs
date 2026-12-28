using System;
using System.Collections.Generic;
using System.Linq;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;

internal static class StatsDashboardChecks
{
    public static void Run(Action<bool, string> check)
    {
        var stats = Wire.Read<DailyStats>("""
            {
              "timezone": "Asia/Shanghai",
              "range": {"days": 4, "start": "2026-12-21", "end": "2026-12-24"},
              "days": [
                {"date": "2026-12-21", "completed": 3, "unfinished": 1, "expired": 0, "created": 2},
                {"date": "2026-12-22", "completed": 5, "unfinished": 2, "expired": 1, "created": 4},
                {"date": "2026-12-23", "completed": 2, "unfinished": 0, "expired": 0, "created": 1},
                {"date": "2026-12-24", "completed": 4, "unfinished": 3, "expired": 2, "created": 3}
              ],
              "totals": {"completed": 14, "unfinished": 6, "expired": 3, "created": 10}
            }
            """);
        check(stats.Timezone == "Asia/Shanghai", "daily stats deserializes the timezone");
        check(stats.Range.Days == 4 && stats.Range.Start == "2026-12-21" && stats.Range.End == "2026-12-24",
            "daily stats deserializes the range");
        check(stats.Days.Count == 4 && stats.Days[0].Date == "2026-12-21" && stats.Days[0].Completed == 3 &&
              stats.Days[0].Unfinished == 1 && stats.Days[0].Expired == 0 && stats.Days[0].Created == 2,
            "daily stats deserializes each day's four metrics");
        check(stats.Totals.Completed == 14 && stats.Totals.Unfinished == 6 &&
              stats.Totals.Expired == 3 && stats.Totals.Created == 10,
            "daily stats deserializes the totals");

        var model = StatsChartGeometry.Build(stats);
        check(model.Series.Count == 4, "the chart has four series");
        check(model.Series.Select(series => series.Label).SequenceEqual(new[] { "完成", "未完成", "过期未完成", "新建" }),
            "the four series keep their labels and order");
        check(model.Series.Select(series => series.Color).Distinct().Count() == 4,
            "the four series use four distinct colors");
        check(model.Series.All(series => series.Values.Count == 4), "every series has one point per day");
        check(model.Series[0].Values.SequenceEqual(new[] { 3, 5, 2, 4 }) &&
              model.Series[1].Values.SequenceEqual(new[] { 1, 2, 0, 3 }) &&
              model.Series[2].Values.SequenceEqual(new[] { 0, 1, 0, 2 }) &&
              model.Series[3].Values.SequenceEqual(new[] { 2, 4, 1, 3 }),
            "each series carries its own metric values");
        check(model.MaxValue == 5, "the chart scales to the largest daily value");
        check(model.Totals.Completed == 14 && model.Totals.Unfinished == 6 &&
              model.Totals.Expired == 3 && model.Totals.Created == 10,
            "the chart keeps the response totals");
        check(model.RangeText == "2026-12-21 至 2026-12-24 · Asia/Shanghai",
            "the chart shows the range and timezone");
        check(model.AxisLabels.Count == 4 && model.AxisLabels[0].Text == "12-21" &&
              model.AxisLabels[^1].Text == "12-24",
            "short date labels cover the returned days");

        // 30-day series: six evenly spaced labels including the first and last day.
        var days = Enumerable.Range(0, 30).Select(index => new DailyStatsDay
        {
            Date = new DateTime(2026, 11, 25).AddDays(index).ToString("yyyy-MM-dd"),
            Completed = index % 7, Unfinished = index % 3, Expired = index % 2, Created = index % 5
        }).ToList();
        var month = StatsChartGeometry.Build(new DailyStats
        {
            Range = new DailyStatsRange { Days = 30, Start = "2026-11-25", End = "2026-12-24" },
            Days = days,
            Totals = new DailyStatsTotals { Completed = 30, Unfinished = 5, Expired = 2, Created = 20 }
        });
        check(month.Series.All(series => series.Values.Count == 30), "a 30-day response yields 30 points per series");
        check(month.AxisLabels.Count == 6 && month.AxisLabels[0].Index == 0 && month.AxisLabels[^1].Index == 29,
            "30-day axis labels start on the first day and end on the last");
        check(month.AxisLabels[0].Text == "11-25" && month.AxisLabels[^1].Text == "12-24",
            "30-day axis labels use MM-dd");
        check(month.AxisLabels.Select(label => label.Index).Distinct().Count() == month.AxisLabels.Count,
            "axis labels never repeat a day");
        check(month.MaxValue == 6, "30-day scaling uses the largest value across all four series");

        var points = StatsChartGeometry.Points(month.Series[0].Values, month.MaxValue, 10, 20, 300, 100);
        check(points.Count == 30, "the plot produces one point per day");
        check(points[0].X == 10 && points[^1].X == 310, "the first and last points span the plot width");
        check(points.All(point => point.Y >= 20 && point.Y <= 120), "all points stay inside the plot height");
        check(points[0].Y == 120, "a zero value sits on the baseline");
        check(points[6].Y == 20, "the maximum value sits on the top grid line");

        // Smooth curve: one cubic Bezier segment per gap, passing through every point.
        var curve = StatsChartGeometry.Curve(points, 20, 120);
        check(curve.Count == points.Count - 1, "the smooth curve has one cubic segment per day gap");
        bool passesThrough = true;
        for (int index = 0; index < curve.Count; index++)
            passesThrough &= curve[index].Start == points[index] && curve[index].End == points[index + 1];
        check(passesThrough, "the smooth curve passes through every data point");
        check(curve.All(segment => segment.Control1.Y >= 20 && segment.Control1.Y <= 120 &&
                                   segment.Control2.Y >= 20 && segment.Control2.Y <= 120),
            "smooth curve control points stay inside the plot height");
        check(curve.Any(segment =>
                Math.Abs(segment.Control1.Y - (segment.Start.Y + (segment.End.Y - segment.Start.Y) / 3)) > 0.01 ||
                Math.Abs(segment.Control2.Y - (segment.End.Y - (segment.End.Y - segment.Start.Y) / 3)) > 0.01),
            "the smooth curve bends between points instead of drawing straight lines");
        var curveGeometry = StatsChartGeometry.CurveGeometry(points, curve);
        var curvePath = curveGeometry.ToString(System.Globalization.CultureInfo.InvariantCulture);
        check(curvePath.Contains('M') && curvePath.Contains('C'),
            "the smooth curve geometry uses cubic Bezier commands");
        check(curveGeometry.Bounds.Top >= 20 - 0.01 && curveGeometry.Bounds.Bottom <= 120 + 0.01,
            "the smooth curve geometry stays inside the plot height");

        // All-zero days still render a chart with a non-zero scale.
        var zeroDays = Enumerable.Range(0, 30).Select(index => new DailyStatsDay
        {
            Date = new DateTime(2026, 11, 25).AddDays(index).ToString("yyyy-MM-dd")
        }).ToList();
        var zero = StatsChartGeometry.Build(new DailyStats { Days = zeroDays });
        check(zero.HasData, "all-zero days still count as chart data");
        check(zero.MaxValue == 1, "all-zero data keeps a non-zero scale");
        check(zero.Series.All(series => series.Values.All(value => value == 0)),
            "all-zero data keeps four zero series");
        var zeroPoints = StatsChartGeometry.Points(zero.Series[0].Values, zero.MaxValue, 0, 0, 100, 100);
        check(zeroPoints.All(point => point.Y == 100), "all-zero points sit on the baseline");
        var zeroCurve = StatsChartGeometry.Curve(zeroPoints, 0, 100);
        check(zeroCurve.Count == zeroPoints.Count - 1 && zeroCurve.All(segment =>
                segment.Start.Y == 100 && segment.End.Y == 100 &&
                segment.Control1.Y == 100 && segment.Control2.Y == 100),
            "all-zero data keeps a flat smooth curve on the baseline");

        // Empty response: no days, no axis labels, no points.
        var empty = StatsChartGeometry.Build(new DailyStats());
        check(!empty.HasData, "an empty response has no chart data");
        check(empty.Series.Count == 4 && empty.Series.All(series => series.Values.Count == 0),
            "an empty response still exposes four empty series");
        check(empty.AxisLabels.Count == 0, "an empty response has no date labels");
        check(StatsChartGeometry.Points(Array.Empty<int>(), 1, 0, 0, 100, 100).Count == 0,
            "an empty series produces no points");
        check(StatsChartGeometry.Curve(Array.Empty<StatsPoint>(), 0, 100).Count == 0,
            "an empty series produces no curve segments");
        check(StatsChartGeometry.Build(null).Series.Count == 4 && !StatsChartGeometry.Build(null).HasData,
            "a missing response renders the empty chart");

        // Single day: one centered point and one label.
        var single = StatsChartGeometry.Build(new DailyStats
        {
            Days = new List<DailyStatsDay> { new() { Date = "2026-12-24", Completed = 5 } }
        });
        check(single.AxisLabels.Count == 1 && single.AxisLabels[0].Text == "12-24",
            "a single day keeps its date label");
        var singlePoints = StatsChartGeometry.Points(single.Series[0].Values, single.MaxValue, 0, 0, 100, 100);
        check(singlePoints.Count == 1 && singlePoints[0].X == 50 && singlePoints[0].Y == 0,
            "a single day sits centered at the top of the plot");
        check(StatsChartGeometry.Curve(singlePoints, 0, 100).Count == 0,
            "a single point produces no curve segments");

        // Two points and a sharp spike: the curve stays smooth and inside the plot.
        var twoPoints = StatsChartGeometry.Points(new[] { 0, 5 }, 5, 0, 0, 100, 100);
        var twoCurve = StatsChartGeometry.Curve(twoPoints, 0, 100);
        check(twoCurve.Count == 1 && twoCurve[0].Start == twoPoints[0] && twoCurve[0].End == twoPoints[1],
            "two points produce one smooth segment through both points");
        check(Math.Abs(twoCurve[0].Control1.Y - (twoPoints[0].Y + (twoPoints[1].Y - twoPoints[0].Y) / 3)) < 1e-9 &&
              Math.Abs(twoCurve[0].Control2.Y - (twoPoints[1].Y - (twoPoints[1].Y - twoPoints[0].Y) / 3)) < 1e-9,
            "two points keep a straight smooth segment");
        var spike = StatsChartGeometry.Points(new[] { 0, 5, 0 }, 5, 0, 0, 100, 100);
        var spikeCurve = StatsChartGeometry.Curve(spike, 0, 100);
        check(spikeCurve.Count == 2 && spikeCurve.All(segment =>
                segment.Control1.Y >= 0 && segment.Control1.Y <= 100 &&
                segment.Control2.Y >= 0 && segment.Control2.Y <= 100),
            "a sharp spike stays inside the plot height");

        // Y ticks stay integer, sorted and bounded.
        check(StatsChartGeometry.YTicks(7).SequenceEqual(new[] { 0, 2, 4, 5, 7 }),
            "y-axis ticks are rounded integers from zero to the maximum");
        check(StatsChartGeometry.YTicks(0).SequenceEqual(new[] { 0, 1 }),
            "an all-zero scale still has zero and one ticks");
        check(StatsChartGeometry.YTicks(30).First() == 0 && StatsChartGeometry.YTicks(30).Last() == 30,
            "y-axis ticks include zero and the maximum");

        // Totals fall back to zero when the server omits them.
        var partial = Wire.Read<DailyStats>("""
            {"days":[{"date":"2026-12-24","completed":2,"unfinished":1,"expired":0,"created":1}]}
            """);
        check(partial.Totals.Completed == 0 && partial.Totals.Created == 0,
            "a response without totals keeps zero totals");
        check(StatsChartGeometry.Build(partial).RangeText == "2026-12-24 至 2026-12-24 · Asia/Shanghai",
            "a response without a range falls back to the returned dates");
    }
}
