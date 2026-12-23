using System;
using System.Windows.Media;

namespace AwesomeInterview.NativeDemo;

// Hue is in radians, normalized to [0, 2π). Dispersion is measured in
// linear luminance and Euclidean OKLab respectively; the small sample count
// explicitly bounds hue confidence.
internal readonly record struct BackgroundColorProfile(
    double MeanLuminance, double MinLuminance, double MaxLuminance,
    double Lightness, double Chroma, double Hue,
    double LuminanceSpread, double ColorSpread, double Complexity,
    double HueConfidence, int SampleCount);

internal static class PortableColorAnalysis
{
    static readonly double[] LinearBytes = CreateLinearBytes();

    internal static BackgroundColorProfile Analyze(ReadOnlySpan<Color> pixels)
    {
        Span<double> luminances = pixels.Length <= 32 ? stackalloc double[pixels.Length] : new double[pixels.Length];
        return Analyze(pixels, luminances);
    }

    internal static BackgroundColorProfile Analyze(ReadOnlySpan<Color> pixels, Span<double> luminances)
    {
        if (pixels.IsEmpty) return default;
        if (luminances.Length < pixels.Length)
            throw new ArgumentException("The luminance buffer must cover every sample.", nameof(luminances));

        double sumY = 0, squareY = 0, minY = 1, maxY = 0;
        double sumL = 0, sumA = 0, sumB = 0, squareLab = 0, sumChroma = 0;
        for (int i = 0; i < pixels.Length; i++)
        {
            var color = pixels[i];
            double red = LinearBytes[color.R], green = LinearBytes[color.G], blue = LinearBytes[color.B];
            double y = .2126 * red + .7152 * green + .0722 * blue;
            luminances[i] = y;
            sumY += y;
            squareY += y * y;
            minY = Math.Min(minY, y);
            maxY = Math.Max(maxY, y);

            var perceptual = PortableOklch.FromLinearSrgb(red, green, blue);
            double a = perceptual.Chroma * Math.Cos(perceptual.Hue);
            double b = perceptual.Chroma * Math.Sin(perceptual.Hue);
            sumL += perceptual.Lightness;
            sumA += a;
            sumB += b;
            sumChroma += perceptual.Chroma;
            squareLab += perceptual.Lightness * perceptual.Lightness + a * a + b * b;
        }

        double count = pixels.Length;
        double meanY = sumY / count, meanL = sumL / count;
        double meanA = sumA / count, meanB = sumB / count, meanC = sumChroma / count;
        double representativeChroma = Math.Sqrt(meanA * meanA + meanB * meanB);
        double hue = Math.Atan2(meanB, meanA);
        if (hue < 0) hue += 2 * Math.PI;
        double luminanceSpread = Math.Sqrt(Math.Max(0, squareY / count - meanY * meanY));
        double colorSpread = Math.Sqrt(Math.Max(0, squareLab / count -
            (meanL * meanL + representativeChroma * representativeChroma)));
        double coherence = meanC > 1e-6 ? Clamp(representativeChroma / meanC) : 0;
        double chromaticSupport = Clamp((meanC - .008) / .052);
        double sampleSupport = Clamp(count / 3);
        double hueConfidence = coherence * chromaticSupport * sampleSupport;

        // Opposing hues add complexity only when the pixels are chromatic;
        // gray and black/white do not acquire random hue evidence.
        double complexity = Clamp(.40 * (maxY - minY) +
            .25 * Clamp(luminanceSpread / .35) +
            .25 * Clamp(colorSpread / .20) +
            .10 * chromaticSupport * (1 - coherence));
        complexity *= Clamp((count - 1) / 2);
        return new(meanY, minY, maxY, meanL, representativeChroma, hue,
            luminanceSpread, colorSpread, complexity, hueConfidence, pixels.Length);
    }

    internal static double Luminance(Color color) =>
        .2126 * LinearBytes[color.R] + .7152 * LinearBytes[color.G] + .0722 * LinearBytes[color.B];

    internal static double CompositedLuminance(Color background, Color ink, double alpha) =>
        .2126 * PortableOklch.Linearize((background.R + (ink.R - background.R) * alpha) / 255) +
        .7152 * PortableOklch.Linearize((background.G + (ink.G - background.G) * alpha) / 255) +
        .0722 * PortableOklch.Linearize((background.B + (ink.B - background.B) * alpha) / 255);

    static double[] CreateLinearBytes()
    {
        var values = new double[256];
        for (int i = 0; i < values.Length; i++) values[i] = PortableOklch.Linearize(i / 255d);
        return values;
    }

    static double Clamp(double value) => Math.Clamp(value, 0, 1);
}
