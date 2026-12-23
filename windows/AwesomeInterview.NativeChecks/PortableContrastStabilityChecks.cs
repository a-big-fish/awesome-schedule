using System.Windows.Media;
using AwesomeInterview.NativeDemo;

internal static class PortableContrastStabilityChecks
{
    internal static void Run(Action<bool, string> check)
    {
        var cadence = new PortableContrastCadence();
        double[] intervals = [cadence.AfterSample(true).TotalSeconds,
            .. Enumerable.Range(0, 5).Select(_ => cadence.AfterSample(false).TotalSeconds)];
        check(intervals.SequenceEqual(new double[] { 1, 2, 2, 2, 2, 2 }),
            "the parked widget keeps polling for changes inside the same app");
        check(cadence.AfterSample(true) == TimeSpan.FromSeconds(1), "a changed backdrop restores the fast interval");
        cadence.AfterSample(false);
        cadence.Reset();
        check(cadence.AfterSample(false) == TimeSpan.FromSeconds(2), "widget activity resets the sampling backoff");

        var ink = Color.FromRgb(25, 44, 70);
        var bright = Color.FromRgb(220, 218, 215);
        var dim = Color.FromRgb(23, 31, 44);
        var history = new PortableGlyphContrastHistory();
        var initial = history.Observe([bright, bright, bright, bright], ink, 1, true);
        var noise = history.Observe([bright, Color.FromRgb(209, 217, 214), bright, bright], ink, 1, false);
        check(noise.Choice == initial.Choice && !noise.BackgroundChanged,
            "small pixel variations cannot restart a glyph fade");
        var transient = history.Observe([dim, dim, dim, dim], ink, 1, false);
        var recovered = history.Observe([bright, bright, bright, bright], ink, 1, false);
        check(transient.BackgroundChanged && transient.Choice.Ink != initial.Choice.Ink &&
              PortableTextContrast.MeasureContrast([dim], transient.Choice.Ink, 1).Minimum >= 4.5 &&
              PortableTextContrast.MeasureContrast([bright], recovered.Choice.Ink, 1).Minimum >= 4.5,
            "an unsafe accepted ink bypasses debounce when a readable replacement exists");
        history.Observe([dim, dim, dim, dim], ink, 1, false);
        var committed = history.Observe([dim, dim, dim, dim], ink, 1, false);
        check(committed.Choice.Ink != initial.Choice.Ink &&
              PortableTextContrast.MeasureContrast([dim], committed.Choice.Ink, 1).Minimum >= 4.5,
            "a sustained backdrop commits a readable glyph color");
        check(history.Observe([], ink, 1, false).Choice == committed.Choice,
            "an unavailable capture retains the committed glyph shade");
        var urgent = history.Observe([bright, bright, bright, bright], ink, 1, true);
        check(PortableTextContrast.MeasureContrast([bright], urgent.Choice.Ink, 1).Minimum >= 4.5,
            "the first capture after movement adapts without waiting for the next poll");

        history.BeginFrame();
        var before = history.PreviousFrame;
        history.Observe([dim, dim, dim, dim], ink, 1, true);
        check(before != null && history.PreviousFrame == before,
            "neighbor coordination retains an immutable previous-frame choice during sequential rendering");
        history.Observe([], ink, 1, false);
        history.BeginFrame();
        check(history.PreviousFrame == null, "missing backdrop data cannot propagate a neighbor color");

        var pale = PortableGlyphContrastHistory.BackdropSignature.From([bright, bright]);
        var dark = PortableGlyphContrastHistory.BackdropSignature.From([dim, dim]);
        var left = new PortableGlyphContrastHistory.NeighborState(Color.FromRgb(20, 40, 60), pale);
        var right = new PortableGlyphContrastHistory.NeighborState(Color.FromRgb(28, 44, 57), pale);
        var distant = new PortableGlyphContrastHistory.NeighborState(Colors.White, dark);
        check(PortableGlyphContrastHistory.NeighborInk(pale, left, right) ==
              PortableGlyphContrastHistory.NeighborInk(pale, right, left) &&
              PortableGlyphContrastHistory.NeighborInk(pale, left, right) is not null,
            "similar previous-frame neighbors contribute symmetrically");
        check(PortableGlyphContrastHistory.NeighborInk(pale, distant, null) == null &&
              PortableGlyphContrastHistory.NeighborInk(pale, left, distant) == left.Ink,
            "a genuine background boundary stops neighbor color influence");

        check(PortableGlyphContrastHistory.CanAnimate([Colors.White], Colors.Black, Colors.DarkSlateGray, 1),
            "same-polarity animation is allowed when its entire RGB luminance envelope stays readable");
        check(!PortableGlyphContrastHistory.CanAnimate([Colors.Black, Colors.White], Colors.White, Colors.Black, 1) &&
              !PortableGlyphContrastHistory.CanAnimate([Colors.White], Colors.Black, Colors.White, 1),
            "opposite-polarity animation is rejected before a low-contrast midpoint appears");
        check(!PortableGlyphContrastHistory.CanAnimate([Colors.White], Colors.Black, Colors.DarkSlateGray, .25) &&
              !PortableGlyphContrastHistory.CanAnimate([], Colors.Black, Colors.Gray, 1),
            "animation safety includes opacity and rejects an unavailable capture");
    }
}
