using System;
using System.Windows.Media;
using Choice = AwesomeInterview.NativeDemo.PortableTextContrast.Choice;

namespace AwesomeInterview.NativeDemo;

internal sealed class PortableContrastCadence
{
    const int FastSeconds = 1, SlowSeconds = 2;
    int seconds = FastSeconds;

    internal TimeSpan AfterSample(bool changed)
    {
        seconds = changed ? FastSeconds : Math.Min(seconds * 2, SlowSeconds);
        return TimeSpan.FromSeconds(seconds);
    }

    internal void Reset() => seconds = FastSeconds;
}

internal sealed class PortableGlyphContrastHistory
{
    const double MinimumReadableContrast = 4.5;
    // Small color neighborhoods share visual coherence. Mixed endpoints or a genuine
    // background boundary stop the neighbor preference.
    const double NeighborDistance = .065;
    const double NeighborSpreadDifference = .10;
    Color[] baseline = [];
    Choice? accepted, pending;
    Color lastInk;
    double lastOpacity;
    bool lastPreserveHue, lastSecondary;
    BackdropSignature? lastObserved, baselineSignature;

    internal readonly record struct NeighborState(Color Ink, BackdropSignature Backdrop);
    internal NeighborState? PreviousFrame { get; private set; }

    // A single compact fingerprint is enough for a conservative similarity check;
    // scoring still evaluates the complete set of samples in the color engine.
    internal readonly record struct BackdropSignature(PortableOklch Representative, double Spread, double ColorRange)
    {
        internal static BackdropSignature From(ReadOnlySpan<Color> pixels)
        {
            int red = 0, green = 0, blue = 0;
            int darkest = 255, brightest = 0;
            int minR = 255, minG = 255, minB = 255, maxR = 0, maxG = 0, maxB = 0;
            foreach (var pixel in pixels)
            {
                red += pixel.R;
                green += pixel.G;
                blue += pixel.B;
                minR = Math.Min(minR, pixel.R);
                minG = Math.Min(minG, pixel.G);
                minB = Math.Min(minB, pixel.B);
                maxR = Math.Max(maxR, pixel.R);
                maxG = Math.Max(maxG, pixel.G);
                maxB = Math.Max(maxB, pixel.B);
                int intensity = (2126 * pixel.R + 7152 * pixel.G + 722 * pixel.B) / 10000;
                darkest = Math.Min(darkest, intensity);
                brightest = Math.Max(brightest, intensity);
            }
            return new(PortableOklch.FromSrgb(Color.FromRgb((byte)(red / pixels.Length),
                (byte)(green / pixels.Length), (byte)(blue / pixels.Length))), (brightest - darkest) / 255d,
                Math.Max(maxR - minR, Math.Max(maxG - minG, maxB - minB)) / 255d);
        }
    }

    internal void Inherit(PortableGlyphContrastHistory previous) => accepted = previous.accepted;

    internal void BeginFrame() => PreviousFrame = accepted is { } choice && lastObserved is { } backdrop
        ? new(choice.Ink, backdrop) : null;

    internal (Choice Choice, bool BackgroundChanged) Observe(ReadOnlySpan<Color> pixels, Color original,
        double opacity, bool urgent, bool preserveHue = false, bool secondary = false,
        NeighborState? left = null, NeighborState? right = null)
    {
        if (pixels.IsEmpty)
        {
            pending = null;
            lastObserved = null;
            return (accepted ?? new(original, null), false);
        }

        bool first = baseline.Length == 0;
        bool identical = !first && pixels.SequenceEqual(baseline);
        var signature = identical && baselineSignature is { } previousSignature
            ? previousSignature : BackdropSignature.From(pixels);
        lastObserved = signature;
        bool backgroundChanged = !first && HasBackgroundChanged(pixels);
        bool styleChanged = original != lastInk || opacity != lastOpacity ||
            preserveHue != lastPreserveHue || secondary != lastSecondary;
        // A small sample variation can still cross the minimum contrast boundary.
        // Keep the cheap early exit for a stable, readable accepted ink.
        bool acceptedReadable = accepted is { } old && (identical && !styleChanged
            ? old.Outline == null
            : PortableTextContrast.MeasureContrast(pixels, old.Ink, opacity).Minimum >= MinimumReadableContrast);
        if (!first && !urgent && !styleChanged && !backgroundChanged &&
            (identical || acceptedReadable && accepted!.Value.Outline == null))
        {
            pending = null;
            return (accepted!.Value, false);
        }

        var neighbor = NeighborInk(signature, left, right);
        var next = PortableTextContrast.Choose(pixels, original, opacity, accepted?.Ink ?? original,
            preserveHue, secondary, neighbor);
        bool needsImmediateContrast = !acceptedReadable && next.Outline == null &&
            PortableTextContrast.MeasureContrast(pixels, next.Ink, opacity).Minimum >= MinimumReadableContrast;
        if (first || urgent || styleChanged || needsImmediateContrast || next == accepted || next == pending)
        {
            if (baseline.Length != pixels.Length) baseline = new Color[pixels.Length];
            pixels.CopyTo(baseline);
            baselineSignature = signature;
            lastInk = original;
            lastOpacity = opacity;
            lastPreserveHue = preserveHue;
            lastSecondary = secondary;
            accepted = next;
            pending = null;
        }
        else
        {
            // Require a second observation for ordinary palette changes. An unsafe
            // accepted ink is never retained when a readable replacement exists.
            pending = next;
        }
        return (accepted!.Value, backgroundChanged);
    }

    internal static Color? NeighborInk(BackdropSignature backdrop, NeighborState? left, NeighborState? right)
    {
        double Distance(NeighborState? neighbor)
        {
            if (neighbor is not { } state || backdrop.Spread > .25 || state.Backdrop.Spread > .25 ||
                backdrop.ColorRange > .35 || state.Backdrop.ColorRange > .35 ||
                Math.Abs(state.Backdrop.Spread - backdrop.Spread) > NeighborSpreadDifference ||
                Math.Abs(state.Backdrop.ColorRange - backdrop.ColorRange) > NeighborSpreadDifference)
                return double.PositiveInfinity;
            return ColorDistance(backdrop.Representative, state.Backdrop.Representative);
        }
        var leftDistance = Distance(left);
        var rightDistance = Distance(right);
        bool leftSimilar = leftDistance <= NeighborDistance;
        bool rightSimilar = rightDistance <= NeighborDistance;
        if (!leftSimilar && !rightSimilar) return null;
        if (!leftSimilar) return right!.Value.Ink;
        if (!rightSimilar) return left!.Value.Ink;
        Color leftInk = left!.Value.Ink, rightInk = right!.Value.Ink;
        if (ColorDistance(PortableOklch.FromSrgb(leftInk), PortableOklch.FromSrgb(rightInk)) > .15)
        {
            // A sharp color disagreement is ambiguous. Prefer the more similar
            // background, or omit the preference on a near tie.
            if (Math.Abs(leftDistance - rightDistance) < .01) return null;
            return leftDistance < rightDistance ? leftInk : rightInk;
        }
        return Color.FromArgb((byte)((leftInk.A + rightInk.A) / 2), (byte)((leftInk.R + rightInk.R) / 2),
            (byte)((leftInk.G + rightInk.G) / 2), (byte)((leftInk.B + rightInk.B) / 2));
    }

    static double ColorDistance(PortableOklch first, PortableOklch second)
    {
        double l = first.Lightness - second.Lightness;
        double a = first.Chroma * Math.Cos(first.Hue) - second.Chroma * Math.Cos(second.Hue);
        double b = first.Chroma * Math.Sin(first.Hue) - second.Chroma * Math.Sin(second.Hue);
        return Math.Sqrt(l * l + a * a + b * b);
    }

    // Any component of an interpolated WPF color is bounded by the two endpoints.
    // Test the luminance envelope against every captured sample; this is stricter
    // than sampling animation keyframes and also covers the current in-flight ink.
    internal static bool CanAnimate(ReadOnlySpan<Color> pixels, Color from, Color to, double opacity)
    {
        if (pixels.IsEmpty || from.A != to.A) return false;
        if (from == to) return true;
        var alpha = Math.Clamp(opacity, 0, 1) * from.A / 255d;
        double Luminance(double red, double green, double blue) =>
            .2126 * PortableOklch.Linearize(red / 255d) + .7152 * PortableOklch.Linearize(green / 255d) +
            .0722 * PortableOklch.Linearize(blue / 255d);
        Color lower = Color.FromRgb(Math.Min(from.R, to.R), Math.Min(from.G, to.G), Math.Min(from.B, to.B));
        Color upper = Color.FromRgb(Math.Max(from.R, to.R), Math.Max(from.G, to.G), Math.Max(from.B, to.B));
        foreach (var pixel in pixels)
        {
            double background = Luminance(pixel.R, pixel.G, pixel.B);
            double Shown(Color ink) => Luminance(pixel.R + (ink.R - pixel.R) * alpha,
                pixel.G + (ink.G - pixel.G) * alpha, pixel.B + (ink.B - pixel.B) * alpha);
            double maxInk = Shown(upper);
            double minInk = Shown(lower);
            if ((background + .05) / (maxInk + .05) < MinimumReadableContrast &&
                (minInk + .05) / (background + .05) < MinimumReadableContrast) return false;
        }
        return true;
    }

    bool HasBackgroundChanged(ReadOnlySpan<Color> pixels)
    {
        if (pixels.Length != baseline.Length) return true;
        int changed = 0;
        for (int index = 0; index < pixels.Length; index++)
        {
            var old = baseline[index];
            var current = pixels[index];
            int delta = Math.Max(Math.Abs(old.R - current.R),
                Math.Max(Math.Abs(old.G - current.G), Math.Abs(old.B - current.B)));
            if (delta >= 44 || (delta >= 12 && ++changed >= Math.Min(2, pixels.Length))) return true;
        }
        return false;
    }
}
