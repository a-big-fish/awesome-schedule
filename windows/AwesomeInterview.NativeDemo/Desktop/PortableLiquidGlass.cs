using System;
using System.Buffers;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Media;
using Pixel = System.Drawing.Point;
using static AwesomeInterview.NativeDemo.PortableGlassOptics;

namespace AwesomeInterview.NativeDemo;

// The capture lattice and optical output are independent. Sparse physical
// samples limit readback work; the denser material image resolves narrow
// highlights without enlarging the capture lattice or warping its foreground.
internal sealed class PortableLiquidGlass
{
    const int MaxSamplePixels = 40_000, MaxSampleSide = 256;
    const int MaxTexturePixels = 180_000, MaxTextureSide = 512;
    const double MinimumCoverage = .45, MaximumSurfaceAlpha = .84;
    const double StableMeanDifference = 2.5, StableOutlierFraction = .05;
    const int StableChannelDifference = 6;
    readonly Size dipSize;
    readonly LiquidGlassSettings settings;
    readonly int textureWidth, textureHeight;

    internal Rect ScreenBounds { get; }
    internal int Width { get; }
    internal int Height { get; }
    internal IReadOnlyList<Pixel> SamplePoints { get; }

    internal PortableLiquidGlass(Rect screenBounds, Size dipSize, LiquidGlassSettings settings)
    {
        if (screenBounds.IsEmpty || screenBounds.Width < 1 || screenBounds.Height < 1 ||
            dipSize.Width < 1 || dipSize.Height < 1 ||
            !double.IsFinite(screenBounds.Width) || !double.IsFinite(screenBounds.Height) ||
            !double.IsFinite(screenBounds.X) || !double.IsFinite(screenBounds.Y) ||
            !double.IsFinite(dipSize.Width) || !double.IsFinite(dipSize.Height))
            throw new ArgumentOutOfRangeException(nameof(screenBounds));
        ScreenBounds = screenBounds;
        this.dipSize = dipSize;
        this.settings = settings;
        (Width, Height) = GridSize(screenBounds.Size, 3, MaxSampleSide, MaxSamplePixels);
        (textureWidth, textureHeight) = GridSize(dipSize, 1.4, MaxTextureSide, MaxTexturePixels);
        var points = new Pixel[Width * Height];
        for (int y = 0; y < Height; y++)
            for (int x = 0; x < Width; x++)
                points[y * Width + x] = new((int)Math.Floor(screenBounds.Left + (x + .5) * screenBounds.Width / Width),
                    (int)Math.Floor(screenBounds.Top + (y + .5) * screenBounds.Height / Height));
        SamplePoints = points;
    }

    static (int Width, int Height) GridSize(Size area, double step, int side, int maxPixels)
    {
        step = Math.Max(step, Math.Max(Math.Max(area.Width, area.Height) / side,
            Math.Sqrt(area.Width * area.Height / maxPixels)));
        int width = Math.Clamp((int)Math.Floor(area.Width / step), 1, side);
        int height = Math.Clamp((int)Math.Floor(area.Height / step), 1, side);
        return (width, height);
    }

    // Input contains recovered desktop pixels only. In particular a missing
    // glyph-covered sample must stay null, not be fed from the previous output.
    // The previous frame is solely a stationary-content cache.
    internal PortableLiquidGlassFrame? Render(ReadOnlySpan<Color?> recovered, PortableLiquidGlassFrame? previous = null)
    {
        int count = Width * Height;
        if (recovered.Length != count)
            throw new ArgumentException("The recovered lattice must match SamplePoints.", nameof(recovered));

        int valid = 0, outliers = 0;
        double difference = 0;
        bool canReuse = previous != null && previous.Matches(ScreenBounds, dipSize, settings, Width, Height);
        for (int index = 0; index < count; index++)
        {
            if (recovered[index] is not { A: 255 } color) continue;
            valid++;
            if (!canReuse) continue;
            var delta = previous!.DifferenceAt(index, color);
            difference += delta;
            if (delta > StableChannelDifference) outliers++;
        }
        if (valid < Math.Max(1, count * MinimumCoverage)) return null;
        if (canReuse && difference / valid <= StableMeanDifference &&
            outliers <= valid * StableOutlierFraction) return previous;

        Rgb[] field = ArrayPool<Rgb>.Shared.Rent(count);
        Rgb[] work = ArrayPool<Rgb>.Shared.Rent(count);
        float[] weights = ArrayPool<float>.Shared.Rent(count);
        try
        {
            var reconstructed = field.AsSpan(0, count);
            Reconstruct(recovered, reconstructed, weights.AsSpan(0, count));
            var raw = new byte[count * 3];
            for (int index = 0; index < count; index++)
                reconstructed[index].Write(raw, index * 3);

            var profile = Profile(reconstructed);
            // Three separable box passes approximate a Gaussian. Physical
            // sampling density changes with DPI, blur is specified in DIPs.
            double blur = settings.BlurRadius * (.85 + .45 * profile.Complexity);
            int horizontalRadius = Math.Clamp((int)Math.Round(blur * Width / dipSize.Width), 1, Width);
            int verticalRadius = Math.Clamp((int)Math.Round(blur * Height / dipSize.Height), 1, Height);
            for (int pass = 0; pass < 3; pass++)
            {
                BoxHorizontal(reconstructed, work.AsSpan(0, count), horizontalRadius);
                BoxVertical(work.AsSpan(0, count), reconstructed, verticalRadius);
            }

            var pixels = RenderTexture(reconstructed, profile);
            return new PortableLiquidGlassFrame(textureWidth, textureHeight, pixels, raw, Width, Height,
                ScreenBounds, dipSize, settings, profile);
        }
        finally
        {
            // Keep desktop pixels out of subsequently rented buffers.
            ArrayPool<Rgb>.Shared.Return(field, clearArray: true);
            ArrayPool<Rgb>.Shared.Return(work, clearArray: true);
            ArrayPool<float>.Shared.Return(weights, clearArray: true);
        }
    }

    // Independent row/column estimates are weighted by distance to a real
    // sample. A glyph-size hole stays local; no previous glass color is used.
    void Reconstruct(ReadOnlySpan<Color?> recovered, Span<Rgb> field, Span<float> weights)
    {
        for (int index = 0; index < field.Length; index++)
        {
            field[index] = recovered[index] is { A: 255 } color ? Rgb.From(color) : default;
            weights[index] = 0;
        }

        for (int y = 0; y < Height; y++)
        {
            int start = y * Width;
            int left = -1;
            for (int x = 0; x <= Width; x++)
            {
                if (x != Width && recovered[start + x] is not { A: 255 }) continue;
                if (left >= 0 || x < Width)
                {
                    int first = left >= 0 ? left : x;
                    int last = x < Width ? x : left;
                    for (int target = left + 1; target < x; target++)
                    {
                        float t = last == first ? 0 : (target - first) / (float)(last - first);
                        int distance = Math.Min(Math.Abs(target - first), Math.Abs(target - last));
                        field[start + target] = Rgb.Mix(field[start + first], field[start + last], Math.Clamp(t, 0, 1));
                        weights[start + target] = 1f / (1 + distance);
                    }
                }
                left = x;
            }
        }

        for (int x = 0; x < Width; x++)
        {
            int top = -1;
            for (int y = 0; y <= Height; y++)
            {
                if (y != Height && recovered[y * Width + x] is not { A: 255 }) continue;
                if (top >= 0 || y < Height)
                {
                    int first = top >= 0 ? top : y;
                    int last = y < Height ? y : top;
                    for (int target = top + 1; target < y; target++)
                    {
                        int index = target * Width + x;
                        float t = last == first ? 0 : (target - first) / (float)(last - first);
                        int distance = Math.Min(Math.Abs(target - first), Math.Abs(target - last));
                        float verticalWeight = 1f / (1 + distance);
                        var fromColumn = Rgb.Mix(field[first * Width + x], field[last * Width + x], Math.Clamp(t, 0, 1));
                        field[index] = Rgb.Mix(field[index], fromColumn, verticalWeight / (weights[index] + verticalWeight));
                        weights[index] += verticalWeight;
                    }
                }
                top = y;
            }
        }

        // A fully unavailable row intersecting a fully unavailable column is
        // the only remaining kind of hole. Fill between the reconstructed
        // neighbors. At least one real column exists after the coverage gate.
        for (int y = 0; y < Height; y++)
        {
            int offset = y * Width;
            int left = -1;
            for (int x = 0; x <= Width; x++)
            {
                if (x != Width && weights[offset + x] == 0 && recovered[offset + x] is not { A: 255 }) continue;
                if (left >= 0 || x < Width)
                {
                    int first = left >= 0 ? left : x;
                    int last = x < Width ? x : left;
                    for (int target = left + 1; target < x; target++)
                    {
                        float t = last == first ? 0 : (target - first) / (float)(last - first);
                        field[offset + target] = Rgb.Mix(field[offset + first], field[offset + last], Math.Clamp(t, 0, 1));
                    }
                }
                left = x;
            }
        }
    }

    BackgroundColorProfile Profile(ReadOnlySpan<Rgb> source)
    {
        // A spatially distributed summary controls the blur and tint. Local
        // chromatic detail stays in the lattice instead of becoming one color.
        int columns = Math.Min(8, Width), rows = Math.Min(8, Height);
        var samples = new Color[columns * rows];
        for (int y = 0; y < rows; y++)
            for (int x = 0; x < columns; x++)
                samples[y * columns + x] = source[Math.Min(Height - 1, (int)((y + .5) * Height / rows)) * Width +
                    Math.Min(Width - 1, (int)((x + .5) * Width / columns))].Color;
        return PortableColorAnalysis.Analyze(samples, stackalloc double[samples.Length]);
    }

    void BoxHorizontal(ReadOnlySpan<Rgb> source, Span<Rgb> target, int radius)
    {
        float factor = 1f / (2 * radius + 1);
        for (int y = 0; y < Height; y++)
        {
            int offset = y * Width;
            Rgb sum = default;
            for (int k = -radius; k <= radius; k++)
                sum += source[offset + Math.Clamp(k, 0, Width - 1)];
            for (int x = 0; x < Width; x++)
            {
                target[offset + x] = sum * factor;
                sum += source[offset + Math.Min(Width - 1, x + radius + 1)] -
                    source[offset + Math.Max(0, x - radius)];
            }
        }
    }

    void BoxVertical(ReadOnlySpan<Rgb> source, Span<Rgb> target, int radius)
    {
        float factor = 1f / (2 * radius + 1);
        for (int x = 0; x < Width; x++)
        {
            Rgb sum = default;
            for (int k = -radius; k <= radius; k++)
                sum += source[Math.Clamp(k, 0, Height - 1) * Width + x];
            for (int y = 0; y < Height; y++)
            {
                target[y * Width + x] = sum * factor;
                sum += source[Math.Min(Height - 1, y + radius + 1) * Width + x] -
                    source[Math.Max(0, y - radius) * Width + x];
            }
        }
    }

    byte[] RenderTexture(ReadOnlySpan<Rgb> blurred, BackgroundColorProfile profile)
    {
        var pixels = new byte[textureWidth * textureHeight * 4];
        double alpha = Math.Clamp(settings.SurfaceOpacity + .055 * profile.Complexity, 0, MaximumSurfaceAlpha);
        float tintMix = (float)Math.Clamp(settings.TintMix + .04 * profile.Complexity, 0, .30);
        float chroma = (float)Math.Clamp(settings.Chroma, .85, 1.15);
        double logicalPixel = Math.Max(dipSize.Width / textureWidth, dipSize.Height / textureHeight);
        double radius = Math.Min(settings.CornerRadius, Math.Min(dipSize.Width, dipSize.Height) / 2);
        for (int y = 0; y < textureHeight; y++)
        {
            double dy = (y + .5) * dipSize.Height / textureHeight;
            for (int x = 0; x < textureWidth; x++)
            {
                double dx = (x + .5) * dipSize.Width / textureWidth;
                var surface = RoundedSurface(dx, dy, radius);
                double coverage = Ramp((surface.Depth + logicalPixel * .5) / logicalPixel);
                if (coverage <= 0) continue;
                double edge = 1 - Ramp(surface.Depth / settings.EdgeRange);
                double refraction = settings.Refraction * edge;
                var rgb = Sample(blurred, (dx + surface.Normal.X * refraction) / dipSize.Width,
                    (dy + surface.Normal.Y * refraction) / dipSize.Height);
                float light = rgb.Brightness;
                // Tint follows the local luminosity; it never becomes a
                // flat white/gray/black sheet across the sampled windows.
                var localTone = Rgb.Gray(Math.Min(255, light + (255 - light) * .065f));
                rgb = Rgb.Mix(Rgb.Gray(light), rgb, chroma);
                rgb = Rgb.Mix(rgb, localTone, tintMix);
                // A fixed material appearance keeps dark or light foregrounds legible.
                // Lift/compress the blurred field continuously while retaining hue and
                // spatial color variation, independently of the glyph module.
                float luminance = rgb.Brightness;
                if (settings.SurfaceTone == "light" && luminance < 190)
                    rgb = Rgb.Mix(rgb, Rgb.Gray(255), (190 - luminance) / (255 - luminance));
                else if (settings.SurfaceTone == "dark" && luminance > 76)
                    rgb = Rgb.Mix(default, rgb, 76 / luminance);

                // Upper-left directional specular rim and a quieter inner
                // shadow on the opposite side. The field interior remains flat.
                double incidence = -.6 * surface.Normal.X - .8 * surface.Normal.Y;
                double direction = .16 + .84 * Math.Max(0, incidence);
                double band = 1 - Ramp(surface.Depth / settings.HighlightWidth);
                double inner = 1 - Ramp(surface.Depth / (3 * settings.HighlightWidth));
                double highlight = Math.Clamp(settings.HighlightOpacity * direction *
                    (.75 * band + .25 * inner) * (1 - .36 * light / 255), 0, 1);
                double innerShadow = .085 * Math.Max(0, -incidence) * inner;
                rgb = Rgb.Mix(rgb, Rgb.Gray(255), (float)highlight);
                rgb = Rgb.Mix(rgb, default, (float)innerShadow);
                int index = (y * textureWidth + x) * 4;
                pixels[index] = Rgb.ToByte(rgb.B);
                pixels[index + 1] = Rgb.ToByte(rgb.G);
                pixels[index + 2] = Rgb.ToByte(rgb.R);
                pixels[index + 3] = Rgb.ToByte((float)(255 * coverage *
                    Math.Clamp(alpha + .035 * band, 0, MaximumSurfaceAlpha)));
            }
        }
        return pixels;
    }

    Surface RoundedSurface(double x, double y, double radius)
    {
        double localX = x - dipSize.Width / 2, localY = y - dipSize.Height / 2;
        double qx = Math.Abs(localX) - dipSize.Width / 2 + radius;
        double qy = Math.Abs(localY) - dipSize.Height / 2 + radius;
        double cx = Math.Max(qx, 0), cy = Math.Max(qy, 0);
        double corner = Math.Sqrt(cx * cx + cy * cy);
        double distance = corner + Math.Min(Math.Max(qx, qy), 0) - radius;
        var normal = corner > 0 ? new Vector(cx * Math.Sign(localX) / corner, cy * Math.Sign(localY) / corner)
            : qx > qy ? new Vector(localX < 0 ? -1 : 1, 0) : new Vector(0, localY < 0 ? -1 : 1);
        return new(-distance, normal);
    }

    Rgb Sample(ReadOnlySpan<Rgb> source, double u, double v)
    {
        double sx = Math.Clamp(u * Width - .5, 0, Width - 1);
        double sy = Math.Clamp(v * Height - .5, 0, Height - 1);
        int x = (int)sx, y = (int)sy, right = Math.Min(x + 1, Width - 1), bottom = Math.Min(y + 1, Height - 1);
        return Rgb.Mix(Rgb.Mix(source[y * Width + x], source[y * Width + right], (float)(sx - x)),
            Rgb.Mix(source[bottom * Width + x], source[bottom * Width + right], (float)(sx - x)), (float)(sy - y));
    }

    readonly record struct Rgb(float R, float G, float B)
    {
        internal static Rgb From(Color color) => new(color.R, color.G, color.B);
        internal static Rgb Gray(float light) => new(light, light, light);
        internal float Brightness => .2126f * R + .7152f * G + .0722f * B;
        internal Color Color => Color.FromRgb(ToByte(R), ToByte(G), ToByte(B));
        internal void Write(byte[] data, int offset)
        {
            data[offset] = ToByte(R);
            data[offset + 1] = ToByte(G);
            data[offset + 2] = ToByte(B);
        }
        internal static byte ToByte(float value) => (byte)Math.Clamp(MathF.Round(value), 0, 255);
        internal static Rgb Mix(Rgb a, Rgb b, float t) => a + (b - a) * t;
        public static Rgb operator +(Rgb a, Rgb b) => new(a.R + b.R, a.G + b.G, a.B + b.B);
        public static Rgb operator -(Rgb a, Rgb b) => new(a.R - b.R, a.G - b.G, a.B - b.B);
        public static Rgb operator *(Rgb a, float t) => new(a.R * t, a.G * t, a.B * t);
    }
}

internal sealed class PortableLiquidGlassFrame
{
    readonly byte[] raw;
    readonly int sampleWidth, sampleHeight;
    readonly Rect screenBounds;
    readonly Size dipSize;
    readonly LiquidGlassSettings settings;

    internal int Width { get; }
    internal int Height { get; }
    internal byte[] Pixels { get; } // Straight BGRA; the WPF compositor applies alpha once.
    internal BackgroundColorProfile Profile { get; }

    internal PortableLiquidGlassFrame(int width, int height, byte[] pixels, byte[] raw,
        int sampleWidth, int sampleHeight, Rect screenBounds, Size dipSize, LiquidGlassSettings settings,
        BackgroundColorProfile profile)
    {
        Width = width; Height = height; Pixels = pixels;
        this.raw = raw; this.sampleWidth = sampleWidth; this.sampleHeight = sampleHeight;
        this.screenBounds = screenBounds; this.dipSize = dipSize; this.settings = settings;
        Profile = profile;
    }

    internal bool Matches(Rect bounds, Size size, LiquidGlassSettings material, int columns, int rows) =>
        screenBounds == bounds && dipSize == size && settings == material &&
        sampleWidth == columns && sampleHeight == rows;

    internal int DifferenceAt(int index, Color color)
    {
        int offset = index * 3;
        return Math.Max(Math.Abs(raw[offset] - color.R),
            Math.Max(Math.Abs(raw[offset + 1] - color.G), Math.Abs(raw[offset + 2] - color.B)));
    }

    internal Color RawAt(double u, double v)
    {
        var sample = PixelCoordinates.At(u, v, sampleWidth, sampleHeight, 3);
        return Color.FromRgb(Byte(sample.Channel(raw, 0)), Byte(sample.Channel(raw, 1)), Byte(sample.Channel(raw, 2)));
    }

    internal Color MaterialAt(double u, double v)
    {
        var sample = PixelCoordinates.At(u, v, Width, Height, 4);
        double a = sample.Channel(Pixels, 3) / 255;
        if (a <= 0) return Colors.Transparent;
        return Color.FromArgb(Byte(a * 255), Byte(sample.PremultipliedChannel(Pixels, 2) / a),
            Byte(sample.PremultipliedChannel(Pixels, 1) / a), Byte(sample.PremultipliedChannel(Pixels, 0) / a));
    }

    // Match WPF interpolation in premultiplied space, including a translucent
    // corner. The recovered raw and material are evaluated at the same location.
    internal Color CompositeAt(double u, double v, double opacity = 1)
    {
        var background = PixelCoordinates.At(u, v, sampleWidth, sampleHeight, 3);
        var material = PixelCoordinates.At(u, v, Width, Height, 4);
        opacity = Math.Clamp(opacity, 0, 1);
        double remaining = 1 - material.Channel(Pixels, 3) * opacity / 255;
        return Color.FromRgb(Byte(background.Channel(raw, 0) * remaining + material.PremultipliedChannel(Pixels, 2) * opacity),
            Byte(background.Channel(raw, 1) * remaining + material.PremultipliedChannel(Pixels, 1) * opacity),
            Byte(background.Channel(raw, 2) * remaining + material.PremultipliedChannel(Pixels, 0) * opacity));
    }

    static byte Byte(double value) => (byte)Math.Clamp(Math.Round(value), 0, 255);

    readonly record struct PixelCoordinates(int TopLeft, int TopRight, int BottomLeft, int BottomRight, double X, double Y)
    {
        internal static PixelCoordinates At(double u, double v, int width, int height, int channels)
        {
            double x = Math.Clamp(u * width - .5, 0, width - 1), y = Math.Clamp(v * height - .5, 0, height - 1);
            int left = (int)x, top = (int)y, right = Math.Min(left + 1, width - 1), bottom = Math.Min(top + 1, height - 1);
            return new((top * width + left) * channels, (top * width + right) * channels,
                (bottom * width + left) * channels, (bottom * width + right) * channels, x - left, y - top);
        }
        internal double Channel(byte[] bytes, int channel) => Mix(
            bytes[TopLeft + channel], bytes[TopRight + channel], bytes[BottomLeft + channel], bytes[BottomRight + channel]);
        internal double PremultipliedChannel(byte[] bytes, int channel) => Mix(
            bytes[TopLeft + channel] * bytes[TopLeft + 3] / 255d, bytes[TopRight + channel] * bytes[TopRight + 3] / 255d,
            bytes[BottomLeft + channel] * bytes[BottomLeft + 3] / 255d, bytes[BottomRight + channel] * bytes[BottomRight + 3] / 255d);
        double Mix(double a, double b, double c, double d) =>
            (a + (b - a) * X) * (1 - Y) + (c + (d - c) * X) * Y;
    }
}
