using System;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;

namespace AwesomeInterview.NativeDemo;

// The hour rules remain in the same Canvas coordinate space as the text. Clip
// their paint only; the Canvas, cards and hit-test geometry remain untouched.
internal sealed class PortableTimelineInkClip
{
    internal const double InkMargin = 1.25;

    readonly Canvas timeline;
    readonly Border[] rules;
    readonly PortableGlyphText[] labels;
    readonly Func<bool> enabled;
    readonly Dictionary<PortableGlyphText, InkSnapshot> snapshots = new();
    readonly Rect[] ruleBounds;
    bool queued, active;

    sealed record InkSnapshot(PortableGlyphLayout Layout, Matrix ToTimeline, Rect Clip, Rect[] Ink);

    internal PortableTimelineInkClip(Canvas timeline, Border[] rules, PortableGlyphText[] labels, Func<bool> enabled)
    {
        this.timeline = timeline;
        this.rules = rules;
        this.labels = labels;
        this.enabled = enabled;
        ruleBounds = new Rect[rules.Length];
        Array.Fill(ruleBounds, Rect.Empty);
        timeline.Loaded += (_, _) =>
        {
            timeline.LayoutUpdated += OnLayoutUpdated;
            RequestRefresh();
        };
        timeline.Unloaded += (_, _) => timeline.LayoutUpdated -= OnLayoutUpdated;
    }

    void OnLayoutUpdated(object? sender, EventArgs args) => RequestRefresh();

    internal void RequestRefresh()
    {
        if (queued || !timeline.IsLoaded) return;
        // Coalesce layout changes (including pinned labels during scrolling).
        // Loaded priority runs after layout/render and uses the real shaped text.
        queued = true;
        timeline.Dispatcher.BeginInvoke(DispatcherPriority.Loaded, new Action(() =>
        {
            queued = false;
            if (timeline.IsLoaded) Refresh();
        }));
    }

    internal void Refresh()
    {
        if (!enabled())
        {
            if (!active) return;
            foreach (var rule in rules) rule.Clip = null;
            snapshots.Clear();
            Array.Fill(ruleBounds, Rect.Empty);
            active = false;
            return;
        }

        bool inkChanged = !active;
        active = true;
        foreach (var label in labels)
        {
            if (!label.IsVisible || label.Opacity <= 0 || !timeline.IsAncestorOf(label) ||
                label.ActualWidth <= 0 || label.ActualHeight <= 0)
            {
                inkChanged |= snapshots.Remove(label);
                continue;
            }

            var layout = label.PrepareGlyphs();
            if (layout == null)
            {
                inkChanged |= snapshots.Remove(label);
                continue;
            }

            var transform = label.TransformToAncestor(timeline);
            var origin = transform.Transform(new Point());
            var x = transform.Transform(new Point(1, 0)) - origin;
            var y = transform.Transform(new Point(0, 1)) - origin;
            var matrix = new Matrix(x.X, x.Y, y.X, y.Y, origin.X, origin.Y);
            var clip = transform.TransformBounds(new Rect(label.RenderSize));
            // Respect card/timeline clipping. The outer scrolling viewport clips
            // both rules and labels together, so their relative geometry is unchanged.
            for (DependencyObject? parent = VisualTreeHelper.GetParent(label); parent is Visual visual && parent != timeline;
                parent = VisualTreeHelper.GetParent(visual))
            {
                if (parent is FrameworkElement { ClipToBounds: true } element)
                    clip.Intersect(element.TransformToAncestor(timeline).TransformBounds(new Rect(element.RenderSize)));
            }
            if (snapshots.TryGetValue(label, out var previous) &&
                ReferenceEquals(previous.Layout, layout) && previous.ToTimeline == matrix && previous.Clip == clip)
                continue;

            var ink = new List<Rect>(layout.Glyphs.Count);
            foreach (var glyph in layout.Glyphs)
            {
                var bounds = transform.TransformBounds(glyph.Ink.Bounds);
                bounds.Intersect(clip);
                if (bounds.IsEmpty) continue;
                bounds.Inflate(InkMargin, InkMargin);
                ink.Add(bounds);
            }
            snapshots[label] = new(layout, matrix, clip, ink.ToArray());
            inkChanged = true;
        }

        List<Rect>? allInk = null;
        for (int index = 0; index < rules.Length; index++)
        {
            var rule = rules[index];
            var width = rule.ActualWidth;
            var height = rule.ActualHeight;
            var top = Canvas.GetTop(rule);
            var left = Canvas.GetLeft(rule);
            var bounds = width > 0 && height > 0 && double.IsFinite(left) && double.IsFinite(top)
                ? new Rect(left, top, width, height) : Rect.Empty;
            if (!inkChanged && ruleBounds[index] == bounds) continue;
            ruleBounds[index] = bounds;
            if (allInk == null)
            {
                allInk = new List<Rect>();
                foreach (var snapshot in snapshots.Values) allInk.AddRange(snapshot.Ink);
            }
            rule.Clip = CreateClip(bounds, allInk);
        }
    }

    // Ink bounds are already expanded by InkMargin and expressed in timeline DIPs.
    // The resulting geometry is in the rule's local space.
    internal static Geometry? CreateClip(Rect rule, IReadOnlyList<Rect> ink)
    {
        if (rule.IsEmpty) return null;
        List<(double Left, double Right)>? gaps = null;
        foreach (var bounds in ink)
        {
            if (!rule.IntersectsWith(bounds)) continue;
            double left = Math.Max(0, bounds.Left - rule.Left);
            double right = Math.Min(rule.Width, bounds.Right - rule.Left);
            if (right <= left) continue;
            (gaps ??= new()).Add((left, right));
        }
        if (gaps == null) return null;

        gaps.Sort((left, right) => left.Left.CompareTo(right.Left));
        var visible = new GeometryGroup { FillRule = FillRule.Nonzero };
        double cursor = 0;
        foreach (var gap in gaps)
        {
            if (gap.Left > cursor)
                visible.Children.Add(new RectangleGeometry(new Rect(cursor, 0, gap.Left - cursor, rule.Height)));
            cursor = Math.Max(cursor, gap.Right);
        }
        if (cursor < rule.Width)
            visible.Children.Add(new RectangleGeometry(new Rect(cursor, 0, rule.Width - cursor, rule.Height)));
        visible.Freeze();
        return visible;
    }
}
