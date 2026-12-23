using System.Windows.Media;
using AwesomeInterview.NativeDemo;

internal static class PortableContrastChecks
{
    internal static void Run(Action<bool, string> check)
    {
        var ink = Color.FromRgb(25, 44, 70);
        var dark = Color.FromRgb(27, 35, 51);
        var light = Color.FromRgb(230, 220, 205);
        var onDark = PortableTextContrast.Choose([dark], ink, 1, ink);
        var onLight = PortableTextContrast.Choose([light], ink, 1, onDark.Ink);
        var mixed = PortableTextContrast.Choose([light, dark], ink, 1, onLight.Ink);
        var faded = PortableTextContrast.Choose([light], ink, .1, ink);
        var unavailable = PortableTextContrast.Choose([], ink, 1, ink);

        check(onDark.Ink.B > onDark.Ink.R && onDark.Outline == null && Ratio(onDark.Ink, dark) >= 4.5,
            "portable contrast chooses a readable blue tint over a dark region");
        var coral = Color.FromRgb(255, 82, 43);
        var onWhite = PortableTextContrast.Choose([Colors.White], coral, 1, coral);
        check(onWhite.Ink.R > onWhite.Ink.B && onWhite.Outline == null && Ratio(onWhite.Ink, Colors.White) >= 4.5,
            "portable contrast darkens saturated colors without losing their hue");
        var saturatedBlue = PortableOklch.FromSrgb(Colors.Blue);
        var mapped = PortableOklch.FromSrgb(saturatedBlue.AtLightness(.85));
        var hueDifference = Math.IEEERemainder(mapped.Hue - saturatedBlue.Hue, 2 * Math.PI);
        check(Math.Abs(mapped.Lightness - .85) < .005 && mapped.Chroma < saturatedBlue.Chroma &&
              Math.Abs(hueDifference) < .03,
            "out-of-gamut tints reduce chroma while preserving OKLCH lightness and hue");
        var midGray = Color.FromRgb(118, 118, 118);
        var onMidGray = PortableTextContrast.Choose([midGray], ink, 1, ink);
        check(onMidGray.Outline == null && Ratio(onMidGray.Ink, midGray) >= 4.5,
            "neutral fallback covers the middle-gray contrast boundary");
        check(onLight.Ink == ink && onLight.Outline == null, "portable contrast keeps brand ink where it is readable");
        check(mixed.Outline is Color edge && edge != mixed.Ink, "portable contrast outlines mixed backgrounds");
        check(faded.Outline != null, "portable contrast accounts for the chosen font transparency");
        check(unavailable.Ink == ink && unavailable.Outline == null, "portable contrast uses the original ink when no sample is available");

        foreach (var (background, name) in new[]
        {
            (Colors.White, "white"), (Colors.Black, "black"), (Colors.Gray, "gray"),
            (Color.FromRgb(105, 8, 12), "dark red"), (Color.FromRgb(255, 181, 29), "orange yellow"),
            (Colors.Blue, "saturated blue"), (Colors.Lime, "saturated green"),
            (Color.FromRgb(172, 178, 181), "low chroma")
        })
        {
            Color[] pixels = [background, background, background, background];
            var choice = PortableTextContrast.Choose(pixels, ink, 1, ink);
            check(choice.Outline == null && PortableTextContrast.MeasureContrast(pixels, choice.Ink, 1).Minimum >= 4.5,
                $"adaptive ink meets minimum contrast on {name}");
        }

        Color[] blackWhite = [Colors.Black, Colors.White];
        var balanced = PortableTextContrast.Choose(blackWhite, ink, 1, ink);
        check(balanced.Outline == null &&
            PortableTextContrast.MeasureContrast(blackWhite, balanced.Ink, 1).Minimum >= PortableTextContrast.MinimumContrast,
            "exact neutral boundary avoids unnecessary outline across pure black and white");
        var profile = PortableColorAnalysis.Analyze(blackWhite);
        check(profile.SampleCount == 2 && profile.MinLuminance == 0 && profile.MaxLuminance == 1 &&
            Math.Abs(profile.MeanLuminance - .5) < 1e-6 && Math.Abs(profile.LuminanceSpread - .5) < 1e-6 &&
            profile.Complexity > .3 && profile.HueConfidence < .01,
            "background analysis reports linear luminance and low hue confidence for black/white");

        var justBeforeZero = new PortableOklch(.65, .10, 359 * Math.PI / 180).AtLightness(.65);
        var justAfterZero = new PortableOklch(.65, .10, Math.PI / 180).AtLightness(.65);
        var wrapped = PortableColorAnalysis.Analyze([justBeforeZero, justAfterZero, justBeforeZero, justAfterZero]);
        check(Math.Abs(Math.IEEERemainder(wrapped.Hue, 2 * Math.PI)) < .06 &&
            wrapped.HueConfidence > .8 && wrapped.ColorSpread < .02,
            "chroma-weighted hue wraps through zero and measures low perceptual spread");
        var single = PortableColorAnalysis.Analyze([justBeforeZero]);
        var uncertain = PortableColorAnalysis.Analyze([Colors.Red, Colors.Blue, Colors.Lime]);
        check(single.HueConfidence < wrapped.HueConfidence && uncertain.HueConfidence < wrapped.HueConfidence &&
            uncertain.ColorSpread > wrapped.ColorSpread && uncertain.Complexity > wrapped.Complexity,
            "sparse samples and conflicting hues reduce confidence");

        var translucent = Color.FromArgb(128, 25, 44, 70);
        var alphaChoice = PortableTextContrast.Choose([Colors.White], translucent, .25, translucent);
        check(alphaChoice.Ink.A == translucent.A && alphaChoice.Outline?.A == translucent.A &&
            PortableTextContrast.MeasureContrast([Colors.White], alphaChoice.Ink, .25).Minimum < 4.5,
            "glyph alpha and parent opacity are composited together, with honest outline fallback");
        double alphaRatio = PortableTextContrast.MeasureContrast([Colors.Black], Color.FromArgb(128, 255, 255, 255), .5).Minimum;
        double expectedAlphaRatio = (PortableOklch.Linearize(128 / 255d * .5) + .05) / .05;
        check(Math.Abs(alphaRatio - expectedAlphaRatio) < 1e-9,
            "contrast calculation uses actual encoded sRGB alpha composition");
        check(PortableColorAnalysis.Analyze([]).SampleCount == 0 &&
            PortableTextContrast.MeasureContrast([], ink, 1).Minimum == 0,
            "empty background profile and contrast metrics are safe");

        var semantic = PortableTextContrast.Choose([Colors.White, Color.FromRgb(242, 232, 225)],
            Colors.OrangeRed, 1, ink, preserveHue: true);
        double semanticHueDistance = Math.Abs(Math.IEEERemainder(
            PortableOklch.FromSrgb(semantic.Ink).Hue - PortableOklch.FromSrgb(Colors.OrangeRed).Hue, 2 * Math.PI));
        check(semanticHueDistance < .10 && PortableTextContrast.MeasureContrast(
            [Colors.White, Color.FromRgb(242, 232, 225)], semantic.Ink, 1).Minimum >= 4.5,
            "semantic text retains its hue when a readable theme tint exists");

        Color[] nearby = [Color.FromRgb(135, 145, 157), Color.FromRgb(138, 147, 156)];
        Color[] neighborPixels = [Color.FromRgb(132, 142, 153), Color.FromRgb(137, 146, 154)];
        var firstGlyph = PortableTextContrast.Choose(nearby, ink, 1, ink);
        var secondGlyph = PortableTextContrast.Choose(neighborPixels, ink, 1, firstGlyph.Ink, neighbor: firstGlyph.Ink);
        check(PortableTextContrast.MeasureContrast(nearby, firstGlyph.Ink, 1).Minimum >= 4.5 &&
            PortableTextContrast.MeasureContrast(neighborPixels, secondGlyph.Ink, 1).Minimum >= 4.5,
            "neighbor continuity does not sacrifice independent glyph contrast");
    }

    static double Ratio(Color first, Color second)
    {
        static double Linear(byte channel)
        {
            var encoded = channel / 255d;
            return encoded <= .04045 ? encoded / 12.92 : Math.Pow((encoded + .055) / 1.055, 2.4);
        }
        static double Luminance(Color color) => .2126 * Linear(color.R) + .7152 * Linear(color.G) + .0722 * Linear(color.B);
        var a = Luminance(first);
        var b = Luminance(second);
        return (Math.Max(a, b) + .05) / (Math.Min(a, b) + .05);
    }
}
