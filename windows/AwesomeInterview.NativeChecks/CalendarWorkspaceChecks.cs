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
        var before = new DateTimeOffset(2026, 12, 1, 0, 0, 0, TimeSpan.Zero);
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
        var cards = CalendarTimelineLayout.Arrange(fixtures, title => title.Split('\n').Max(line => line.Length) * 14, before).ToDictionary(card => card.Segment.Item.Id);
        check(new[] { "early", "bridge", "late" }.All(id => cards[id].ColumnCount == 2) &&
            cards["early"].Column == cards["late"].Column,
            "day timeline reuses columns based on simultaneous events, including staggered chains");
        var solo = cards["solo"];
        check(solo.ColumnCount == 1 && solo.Left == 8 && solo.Width < cards["triple-one"].Width,
            "short titles take less space even in a single lane");
        check(cards["early"].Left + cards["early"].Width + 8 == cards["bridge"].Left &&
            cards["early"].Left == cards["late"].Left, "day lanes pack to title widths and keep a gap");
        check(cards["tie-high"].Column < cards["tie-low"].Column, "same-start priority is stable");
        const string eleven = "一二三四五六七八九十甲";
        check(CalendarTimelineLayout.WrapTitle(eleven + "乙") == eleven + "\n乙" &&
            CalendarTimelineLayout.WrapTitle("1234567890😀Z") == "1234567890😀\nZ",
            "wrap at eleven graphemes without splitting emoji");
        var wide = CalendarTimelineLayout.Arrange(fixtures, _ => 500, before);
        check(wide.All(card => card.Width == 3 + 10 + 11 * 14 + 14) &&
            CalendarTimelineLayout.MinimumWidth(wide) == 16 + 3 * 181 + 16,
            "each card reserves one em and the canvas contains all three lanes");
        var regular = Entry("ordinary", 480, 600, 10);
        var repeatHigh = Entry("series~2026-12-21", 800, 920, 20);
        var repeatLow = Entry("other~2026-12-21", 800, 920, 5);
        var separate = CalendarTimelineLayout.Arrange(new[] { regular, repeatLow, repeatHigh }, _ => 80, before);
        var byId = separate.ToDictionary(card => card.Segment.Item.Id);
        double minimum = CalendarTimelineLayout.MinimumWidth(separate);
        var right = byId[repeatHigh.Item.Id];
        var leftRepeat = byId[repeatLow.Item.Id];
        check(right.RightAligned && right.LeftAt(600) + right.Width == 592 &&
            leftRepeat.LeftAt(600) < right.LeftAt(600) &&
            byId["ordinary"].LeftAt(minimum) + byId["ordinary"].Width < leftRepeat.LeftAt(minimum),
            "recurring lanes start at the right and reserve space independent of ordinary time ranges");
        var dueNow = new DateTimeOffset(date);
        var due = new[]
        {
            Entry("auto-urgent", 480, 540, 1),   // 9h left -> 26
            Entry("auto-soon", 480, 600, 20),    // 10h left -> 26
            Entry("auto-later", 480, 780, 20),   // 13h left -> 25
            Entry("far-high", 480, 4800, 20)     // 80h left -> manual 20
        };
        var dueCards = CalendarTimelineLayout.Arrange(due, _ => 80, dueNow)
            .ToDictionary(card => card.Segment.Item.Id);
        check(dueCards["auto-soon"].Column == 0 && dueCards["auto-urgent"].Column == 1 &&
            dueCards["auto-later"].Column == 2 && dueCards["far-high"].Column == 3 &&
            dueCards["auto-soon"].Left < dueCards["auto-urgent"].Left &&
            dueCards["auto-urgent"].Left < dueCards["auto-later"].Left &&
            dueCards["auto-later"].Left < dueCards["far-high"].Left,
            "deadline auto priority orders overlapping cards left to right, manual priority breaks ties");
        check(dueCards["auto-urgent"].Segment.Item.Priority == 1 &&
            CalendarAutoPriority.For(dueCards["auto-urgent"].Segment.Item, dueNow) == 26 &&
            CalendarAutoPriority.For(dueCards["far-high"].Segment.Item, dueNow) == null,
            "auto priority is display-only and leaves the stored manual priority untouched");
        var staggered = new[]
        {
            Entry("low-long", 480, 1080, 18),
            Entry("high-short", 840, 900, 29),
        };
        var staggeredCards = CalendarTimelineLayout.Arrange(staggered, _ => 80, before)
            .ToDictionary(card => card.Segment.Item.Id);
        check(staggeredCards["high-short"].Column < staggeredCards["low-long"].Column &&
            staggeredCards["high-short"].Left < staggeredCards["low-long"].Left,
            "a later high-priority event stays left of an overlapping lower-priority event");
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
