using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Windows.Media;

namespace AwesomeInterview.NativeDemo;

internal static class PortableTextContrast
{
    internal const double MinimumContrast = 4.5;
    internal const double PrimaryTarget = 7;
    internal const double SecondaryTarget = 5.5;
    const double MinimumHueConfidence = .24;
    const double OriginalPreferenceMargin = .04;
    const int ThemeCacheLimit = 128;
    const int HueBins = 36, ChromaBins = 25;
    const double ChromaStep = .0025;

    // Candidate weights express independent, normalized criteria. Contrast
    // saturates at the desired target so readable chromatic ink can beat black/white.
    const double MinimumWeight = .40, MeanWeight = .20, HarmonyWeight = .15;
    const double NeighborWeight = .10, ThemeWeight = .10, HistoryWeight = .05;
    static readonly double[] LightnessLevels = [.14, .22, .30, .38, .46, .54, .62, .70, .78, .86, .92, .96];
    static readonly double[] AdaptiveLightness = [.14, .24, .34, .44, .54, .64, .78, .90, .96];
    static readonly Dictionary<Color, Candidate[]> ThemeCache = new();
    // Both dimensions are quantized and finite (36 × 25), independent of desktop RGB.
    static readonly ConcurrentDictionary<int, Candidate[]> AdaptiveCache = new();
    static readonly Candidate Black = Candidate.From(Colors.Black);
    static readonly Candidate White = Candidate.From(Colors.White);
    static readonly Candidate[] Neutrals = CreateNeutralPalette();

    internal readonly record struct Choice(Color Ink, Color? Outline);

    readonly record struct Candidate(Color Ink, PortableOklch Lch, double A, double B, double Y)
    {
        internal static Candidate From(Color color)
        {
            var lch = PortableOklch.FromSrgb(color);
            return new(color, lch, lch.Chroma * Math.Cos(lch.Hue), lch.Chroma * Math.Sin(lch.Hue),
                PortableColorAnalysis.Luminance(color));
        }
    }

    readonly record struct Evaluation(BackgroundColorProfile Profile, Candidate Original, Candidate Previous,
        Candidate? Neighbor, double Alpha, double Target, double ComplementChroma);

    struct Selection
    {
        internal Candidate Best, Fallback;
        internal double BestScore, FallbackScore;
        internal bool HasQualified, HasFallback;
    }

    internal static Choice Choose(ReadOnlySpan<Color> backdrop, Color original, double opacity, Color previous,
        bool preserveHue = false, bool secondary = false, Color? neighbor = null)
    {
        if (backdrop.IsEmpty) return new(original, null);

        Span<double> luminances = backdrop.Length <= 32 ? stackalloc double[backdrop.Length] : new double[backdrop.Length];
        var profile = PortableColorAnalysis.Analyze(backdrop, luminances);
        var originalCandidate = Candidate.From(original);
        var previousCandidate = previous == original ? originalCandidate : Candidate.From(previous);
        var evaluation = new Evaluation(profile, originalCandidate, previousCandidate,
            neighbor is Color adjacent ? Candidate.From(adjacent) : null, EffectiveAlpha(original, opacity),
            secondary ? SecondaryTarget : PrimaryTarget, AdaptiveChroma(profile));

        Selection selection = default;
        bool originalAtTarget = Consider(backdrop, luminances, originalCandidate, evaluation, ref selection);
        double originalScore = selection.BestScore;
        foreach (var candidate in ThemePalette(original))
            Consider(backdrop, luminances, candidate, evaluation, ref selection);

        // A semantic color keeps its own hue whenever a related tint can meet
        // the design minimum. Other groups remain available for legibility.
        bool previousMatchesTheme = HueAffinity(previousCandidate, originalCandidate) >= .85 ||
            originalCandidate.Lch.Chroma < .012 && previousCandidate.Lch.Chroma < .025;
        if (!preserveHue || previousMatchesTheme)
            Consider(backdrop, luminances, previousCandidate, evaluation, ref selection);
        if (preserveHue && selection.HasQualified)
            return QualifiedChoice(selection, original, originalAtTarget, originalScore);

        if (preserveHue && !previousMatchesTheme)
            Consider(backdrop, luminances, previousCandidate, evaluation, ref selection);
        if (!preserveHue && profile.HueConfidence >= MinimumHueConfidence && evaluation.ComplementChroma >= ChromaStep)
            foreach (var candidate in AdaptivePalette(profile.Hue + Math.PI, evaluation.ComplementChroma))
                Consider(backdrop, luminances, candidate, evaluation, ref selection);
        foreach (var candidate in Neutrals)
            Consider(backdrop, luminances, candidate, evaluation, ref selection);
        Consider(backdrop, luminances, Black, evaluation, ref selection);
        Consider(backdrop, luminances, White, evaluation, ref selection);

        if (selection.HasQualified)
            return QualifiedChoice(selection, original, originalAtTarget, originalScore);

        // No candidate meets 4.5 under the actual opacity. Keep the strongest
        // worst/mean compromise and use an opposing glyph outline, not a backing plate.
        var fill = selection.Fallback;
        var outline = fill.Y > .1791287847 ? Black : White;
        return new(WithAlpha(fill.Ink, original.A), WithAlpha(outline.Ink, original.A));
    }

    static Choice QualifiedChoice(Selection selection, Color original, bool originalAtTarget, double originalScore)
    {
        // A tiny aesthetic gain alone does not justify changing a theme color
        // that already meets the desired contrast across every sample.
        var ink = originalAtTarget && selection.BestScore - originalScore <= OriginalPreferenceMargin
            ? original : selection.Best.Ink;
        return new(WithAlpha(ink, original.A), null);
    }

    static bool Consider(ReadOnlySpan<Color> backdrop, ReadOnlySpan<double> luminances, Candidate candidate,
        Evaluation evaluation, ref Selection selection)
    {
        var contrast = Measure(backdrop, luminances, candidate.Ink, candidate.Y, evaluation.Alpha,
            selection.HasQualified);
        if (contrast.Minimum >= MinimumContrast)
        {
            double score = MinimumWeight * ContrastScore(contrast.Minimum, evaluation.Target) +
                MeanWeight * ContrastScore(contrast.Mean, evaluation.Target) +
                HarmonyWeight * Harmony(candidate, evaluation) +
                NeighborWeight * (evaluation.Neighbor is Candidate neighbor ? Similarity(candidate, neighbor, .35) : .5) +
                ThemeWeight * (.65 * HueAffinity(candidate, evaluation.Original) +
                    .35 * Similarity(candidate, evaluation.Original, .8)) +
                HistoryWeight * Similarity(candidate, evaluation.Previous, .35);
            if (!selection.HasQualified || score > selection.BestScore)
            {
                selection.Best = candidate;
                selection.BestScore = score;
                selection.HasQualified = true;
            }
        }
        else if (!selection.HasQualified)
        {
            double score = .65 * ContrastScore(contrast.Minimum, MinimumContrast) +
                .35 * ContrastScore(contrast.Mean, evaluation.Target) +
                .015 * Similarity(candidate, evaluation.Previous, .35);
            if (!selection.HasFallback || score > selection.FallbackScore)
            {
                selection.Fallback = candidate;
                selection.FallbackScore = score;
                selection.HasFallback = true;
            }
        }
        return contrast.Minimum >= evaluation.Target;
    }

    static double Harmony(Candidate candidate, Evaluation evaluation)
    {
        double confidence = evaluation.Profile.HueConfidence * (1 - evaluation.Profile.Complexity);
        double comfortableChroma = Math.Max(.025, Math.Max(evaluation.ComplementChroma,
            evaluation.Original.Lch.Chroma * .55 * (1 - evaluation.Profile.Complexity)));
        double comfort = 1 - Clamp((candidate.Lch.Chroma - comfortableChroma) / .15);
        double desiredChroma = 1 - Clamp(Math.Abs(candidate.Lch.Chroma - evaluation.ComplementChroma) / .075);
        double complement = candidate.Lch.Chroma > .004
            ? (1 + Math.Cos(candidate.Lch.Hue - evaluation.Profile.Hue - Math.PI)) / 2 : .5;
        return (1 - confidence) * comfort + confidence * (.4 * comfort + .35 * complement + .25 * desiredChroma);
    }

    static double HueAffinity(Candidate candidate, Candidate original)
    {
        if (original.Lch.Chroma <= .012) return 1 - Clamp(candidate.Lch.Chroma / .12);
        if (candidate.Lch.Chroma <= .004) return .35;
        return (1 + Math.Cos(candidate.Lch.Hue - original.Lch.Hue)) / 2;
    }

    static double Similarity(Candidate first, Candidate second, double range)
    {
        double l = first.Lch.Lightness - second.Lch.Lightness, a = first.A - second.A, b = first.B - second.B;
        return 1 - Clamp(Math.Sqrt(l * l + a * a + b * b) / range);
    }

    static double ContrastScore(double contrast, double target) => Clamp((contrast - 1) / (target - 1));

    // A continuous mapping from representative background chroma. Complexity
    // and low confidence pull the ink chroma back toward neutral before quantization.
    static double AdaptiveChroma(BackgroundColorProfile profile)
    {
        double c = profile.Chroma;
        double desired = c <= .02 ? .012 * c / .02
            : c <= .06 ? .012 + .013 * (c - .02) / .04
            : c <= .12 ? .025 + .015 * (c - .06) / .06
            : c <= .20 ? .040 + .015 * (c - .12) / .08
            : .055 + .005 * Math.Min(1, (c - .20) / .08);
        return desired * (1 - .75 * profile.Complexity) * (.3 + .7 * profile.HueConfidence);
    }

    static Candidate[] ThemePalette(Color original)
    {
        var key = WithAlpha(original, 255);
        lock (ThemeCache)
        {
            if (ThemeCache.TryGetValue(key, out var palette)) return palette;
            palette = CreatePalette(PortableOklch.FromSrgb(key), LightnessLevels);
            // The appearance style owns the inputs; do not grow without bound
            // when a user repeatedly edits its theme.
            if (ThemeCache.Count >= ThemeCacheLimit) ThemeCache.Clear();
            ThemeCache.Add(key, palette);
            return palette;
        }
    }

    static Candidate[] AdaptivePalette(double hue, double chroma)
    {
        double normalized = (hue % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI);
        int hueKey = (int)Math.Round(normalized * HueBins / (2 * Math.PI)) % HueBins;
        int chromaKey = Math.Clamp((int)Math.Round(chroma / ChromaStep), 0, ChromaBins - 1);
        int key = hueKey * ChromaBins + chromaKey;
        return AdaptiveCache.GetOrAdd(key, static index => CreatePalette(
            new PortableOklch(0, index % ChromaBins * ChromaStep, index / ChromaBins * 2 * Math.PI / HueBins),
            AdaptiveLightness));
    }

    static Candidate[] CreatePalette(PortableOklch lch, ReadOnlySpan<double> levels)
    {
        var result = new Candidate[levels.Length];
        for (int i = 0; i < levels.Length; i++) result[i] = Candidate.From(lch.AtLightness(levels[i]));
        return result;
    }

    static Candidate[] CreateNeutralPalette()
    {
        var candidates = new List<Candidate>();
        // Narrow black/white mixed-background boundary is around sRGB 117–118;
        // explicitly cover it instead of assuming all mixed backdrops need an outline.
        for (byte shade = 116; shade <= 119; shade++)
            candidates.Add(Candidate.From(Color.FromRgb(shade, shade, shade)));
        foreach (double level in AdaptiveLightness)
        {
            candidates.Add(Candidate.From(new PortableOklch(level, .009, 4.4).AtLightness(level)));
            candidates.Add(Candidate.From(new PortableOklch(level, .009, 1.2).AtLightness(level)));
        }
        return candidates.ToArray();
    }

    internal static (double Minimum, double Mean) MeasureContrast(ReadOnlySpan<Color> backdrop, Color ink, double opacity)
    {
        if (backdrop.IsEmpty) return (0, 0);
        Span<double> luminances = backdrop.Length <= 32 ? stackalloc double[backdrop.Length] : new double[backdrop.Length];
        for (int i = 0; i < backdrop.Length; i++) luminances[i] = PortableColorAnalysis.Luminance(backdrop[i]);
        return Measure(backdrop, luminances, ink, PortableColorAnalysis.Luminance(ink), EffectiveAlpha(ink, opacity));
    }

    static (double Minimum, double Mean) Measure(ReadOnlySpan<Color> backdrop, ReadOnlySpan<double> luminances,
        Color ink, double inkY, double alpha, bool rejectEarly = false)
    {
        double minimum = double.PositiveInfinity, total = 0;
        for (int i = 0; i < backdrop.Length; i++)
        {
            double shownInk = alpha == 1 ? inkY : PortableColorAnalysis.CompositedLuminance(backdrop[i], ink, alpha);
            double ratio = (Math.Max(shownInk, luminances[i]) + .05) / (Math.Min(shownInk, luminances[i]) + .05);
            if (rejectEarly && ratio < MinimumContrast) return (ratio, 0);
            minimum = Math.Min(minimum, ratio);
            total += ratio;
        }
        return (minimum, total / backdrop.Length);
    }

    static double EffectiveAlpha(Color color, double opacity) =>
        double.IsFinite(opacity) ? Clamp(opacity) * color.A / 255d : 0;
    static Color WithAlpha(Color color, byte alpha) => Color.FromArgb(alpha, color.R, color.G, color.B);
    static double Clamp(double value) => Math.Clamp(value, 0, 1);
}
