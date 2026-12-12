using System;
using System.Collections.Generic;
using System.Linq;

namespace AwesomeInterview.NativeDemo.Data;

internal static class CalendarTimelineLayout
{
    const double Inset = 8;
    const double Gap = 8;
    const double MinimumCardWidth = 104;
    const double MaximumSingleCardWidth = 360;

    internal sealed record Segment(EventData Item, DateTime Start, DateTime End);
    internal sealed record Card(Segment Segment, int Column, int ColumnCount, int ColumnSpan);

    internal static IReadOnlyList<Card> Arrange(IEnumerable<Segment> segments)
    {
        var ordered = segments.OrderBy(segment => segment.Start)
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

            for (int column = 0; column < columns.Count; column++)
            foreach (var segment in columns[column])
            {
                // A card can extend right until it meets a column with an event at the same time.
                int edge = column + 1;
                while (edge < columns.Count && !columns[edge].Any(other =>
                    other.Start < segment.End && segment.Start < other.End))
                    edge++;
                result.Add(new(segment, column, columns.Count, edge - column));
            }
            first = last;
        }
        return result;
    }

    internal static double MinimumWidth(int columns) =>
        2 * Inset + Math.Max(0, columns) * MinimumCardWidth + Math.Max(0, columns - 1) * Gap;

    internal static (double Left, double Width) CardBounds(Card card, double availableWidth)
    {
        double columnWidth = Math.Max(0, availableWidth - 2 * Inset - (card.ColumnCount - 1) * Gap)
            / card.ColumnCount;
        if (card.ColumnCount == 1) columnWidth = Math.Min(columnWidth, MaximumSingleCardWidth);
        return (Inset + card.Column * (columnWidth + Gap),
            card.ColumnSpan * columnWidth + (card.ColumnSpan - 1) * Gap);
    }
}
