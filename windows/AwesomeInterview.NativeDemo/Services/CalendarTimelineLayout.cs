using System;
using System.Collections.Generic;
using System.Linq;
using System.Globalization;
using System.Text;

namespace AwesomeInterview.NativeDemo.Data;

internal static class CalendarTimelineLayout
{
    const double Inset = 8;
    const double Gap = 8;
    internal const double TitleSize = 14;
    internal const double LeftPadding = 10;
    const double Chrome = 3 + LeftPadding + TitleSize; // left border and one em of trailing space
    const int LineLimit = 11;

    internal static string WrapTitle(string text)
    {
        var output = new StringBuilder();
        var elements = StringInfo.GetTextElementEnumerator(text);
        int count = 0;
        while (elements.MoveNext())
        {
            string value = elements.GetTextElement();
            if (value is "\r" or "\n" or "\r\n") count = 0;
            else if (++count > LineLimit)
            {
                output.Append('\n');
                count = 1;
            }
            output.Append(value);
        }
        return output.ToString();
    }

    internal sealed record Segment(EventData Item, DateTime Start, DateTime End);
    internal sealed record Card(Segment Segment, int Column, int ColumnCount, string Title, double Left, double Width)
    {
        internal bool RightAligned => CalendarDeadlinePalette.IsRepeating(Segment.Item);
        internal double LeftAt(double available) => RightAligned ? available - Left - Width : Left;
    }

    internal static IReadOnlyList<Card> Arrange(IEnumerable<Segment> segments, Func<string, double> measure,
        DateTimeOffset? now = null)
    {
        var at = now ?? DateTimeOffset.UtcNow;
        var groups = segments.ToLookup(segment => CalendarDeadlinePalette.IsRepeating(segment.Item));
        return Pack(groups[false], measure, at).Concat(Pack(groups[true], measure, at)).ToArray();
    }

    static IReadOnlyList<Card> Pack(IEnumerable<Segment> segments, Func<string, double> measure, DateTimeOffset now)
    {
        var ordered = segments.OrderBy(segment => segment.Start)
            .ThenByDescending(segment => CalendarAutoPriority.Effective(segment.Item, now))
            .ThenByDescending(segment => segment.Item.Priority)
            .ThenBy(segment => segment.Item.PriorityOrder, StringComparer.Ordinal)
            .ThenBy(segment => segment.Item.Id, StringComparer.Ordinal)
            .ToArray();
        var result = new List<Card>(ordered.Length);
        for (int first = 0; first < ordered.Length;)
        {
            var clusterEnd = ordered[first].End;
            int last = first + 1;
            while (last < ordered.Length && ordered[last].Start < clusterEnd)
            {
                if (ordered[last].End > clusterEnd) clusterEnd = ordered[last].End;
                last++;
            }

            var columns = new List<List<Segment>>();
            for (int index = first; index < last; index++)
            {
                var segment = ordered[index];
                int column = columns.FindIndex(entries => entries[^1].End <= segment.Start);
                if (column < 0) columns.Add([segment]);
                else columns[column].Add(segment);
            }

            // A later high-priority event must not sit to the right of an overlapping
            // lower-priority event. Keep the greedy lane reuse, then order the lanes by
            // their strongest effective priority so the highest-priority lane is leftmost.
            columns = columns
                .OrderByDescending(entries => entries.Max(entry => CalendarAutoPriority.Effective(entry.Item, now)))
                .ThenBy(entries => entries.Min(entry => entry.Start))
                .ToList();

            // Reused lanes share their left edge, but each card fits its own title.
            double left = Inset;
            for (int column = 0; column < columns.Count; column++)
            {
                double widest = 0;
                foreach (var segment in columns[column])
                {
                    string title = WrapTitle(segment.Item.Title);
                    double width = Chrome + Math.Clamp(Math.Ceiling(measure(title)), 64, LineLimit * TitleSize);
                    result.Add(new(segment, column, columns.Count, title, left, width));
                    widest = Math.Max(widest, width);
                }
                left += widest + Gap;
            }
            first = last;
        }
        return result;
    }

    internal static double MinimumWidth(IEnumerable<Card> cards)
    {
        var groups = cards.ToLookup(card => card.RightAligned);
        double Extent(IEnumerable<Card> group) =>
            group.Select(card => card.Left + card.Width + Inset).DefaultIfEmpty(0).Max();
        return Math.Max(2 * Inset, Extent(groups[false]) + Extent(groups[true]));
    }
}
