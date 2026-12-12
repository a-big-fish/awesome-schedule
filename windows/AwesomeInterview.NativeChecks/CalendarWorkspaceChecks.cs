using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;

internal static class CalendarWorkspaceChecks
{
    internal static async Task RunAsync(Action<bool, string> check)
    {
        var date = new DateTime(2026, 12, 11);
        CalendarTimelineLayout.Segment Entry(string id, int start, int end, int priority) =>
            new(new EventData { Id = id, Title = id, OwnerId = "owner", Type = "personal", Priority = priority,
                StartAt = new DateTimeOffset(date.AddMinutes(start)), EndAt = new DateTimeOffset(date.AddMinutes(end)) },
                date.AddMinutes(start), date.AddMinutes(end));
        var fixtures = new[]
        {
            Entry("early", 480, 560, 20), Entry("bridge", 500, 600, 16), Entry("late", 570, 620, 10),
            Entry("solo", 620, 660, 1), Entry("tie-low", 720, 790, 1), Entry("tie-high", 720, 800, 19),
            Entry("main", 880, 1060, 20), Entry("extends", 900, 915, 10),
            Entry("triple-one", 950, 990, 16), Entry("triple-two", 960, 991, 17)
        };
        var cards = CalendarTimelineLayout.Arrange(fixtures).ToDictionary(card => card.Segment.Item.Id);
        check(new[] { "early", "bridge", "late" }.All(id => cards[id].ColumnCount == 2) &&
            cards["early"].Column == cards["late"].Column,
            "day timeline reuses columns based on simultaneous events, including staggered chains");
        var solo = cards["solo"];
        var compact = CalendarTimelineLayout.CardBounds(solo, 800);
        check(solo.ColumnCount == 1 && compact is (8, 360) &&
            CalendarTimelineLayout.CardBounds(solo, 1700) == compact &&
            CalendarTimelineLayout.CardBounds(solo, 240).Width == 224,
            "single day cards stay compact at half and full screen widths and still fit narrow views");
        var firstOverlap = CalendarTimelineLayout.CardBounds(cards["early"], 800);
        var secondOverlap = CalendarTimelineLayout.CardBounds(cards["bridge"], 800);
        check(firstOverlap.Left + firstOverlap.Width + 8 == secondOverlap.Left &&
            secondOverlap.Left + secondOverlap.Width + 8 == 800,
            "concurrent day cards divide the available width with a gap and keep their positions");
        check(cards["tie-high"].Column < cards["tie-low"].Column && cards["extends"].ColumnSpan == 2,
            "same-start priority is stable and cards span only columns without overlapping events");
        double minimum = CalendarTimelineLayout.MinimumWidth(3);
        check(CalendarTimelineLayout.CardBounds(cards["triple-one"], minimum).Width >= 100 &&
            CalendarTimelineLayout.CardBounds(cards["triple-one"], 1200).Width >
            CalendarTimelineLayout.CardBounds(cards["triple-one"], minimum).Width,
            "day cards grow with the viewport and stay usable when a crowded timeline scrolls horizontally");
        var legacy = JsonSerializer.Deserialize<DesktopPreferences>("{}")!;
        var restored = JsonSerializer.Deserialize<DesktopPreferences>(
            JsonSerializer.Serialize(legacy with { SidebarCollapsed = true }))!;
        check(!legacy.SidebarCollapsed && restored.SidebarCollapsed, "sidebar preference defaults expanded and round-trips collapsed state");

        var result = new TaskCompletionSource<(Point Initial, Point Smaller, Point Again)>(
            TaskCreationOptions.RunContinuationsAsynchronously);
        var thread = new Thread(() =>
        {
            try
            {
                var button = new Button { Width = 48, Height = 48 };
                var layer = new FloatingIdeaLayer(button);
                Point Render(double width, double height)
                {
                    layer.Measure(new(width, height));
                    layer.Arrange(new Rect(0, 0, width, height));
                    layer.UpdateLayout();
                    return button.TranslatePoint(new Point(), layer);
                }
                Render(1920, 1080);
                layer.MoveTo(new Point(1720, 140));
                var initial = Render(1920, 1080);
                var smaller = Render(1255, 825);
                result.TrySetResult((initial, smaller, Render(1920, 1080)));
            }
            catch (Exception error) { result.TrySetException(error); }
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        var (initial, smaller, again) = await result.Task.WaitAsync(TimeSpan.FromSeconds(10));
        check(smaller.X is > 12 and < 1195 && smaller.Y is > 12 and < 765 && (initial - again).Length < 1,
            "dragged idea button remains inside both window sizes and restores its relative position");
    }
}
