using System.Diagnostics;
using System.Windows;
using System.Windows.Media;
using AwesomeInterview.NativeDemo;

internal static class PortableLiquidGlassChecks
{
    internal static void Run(Action<bool, string> check)
    {
        var settings = LiquidGlassSettings.Default;
        var plan = new PortableLiquidGlass(new Rect(-700, 80, 620, 540), new Size(620, 540), settings);
        check(plan.SamplePoints.Count == plan.Width * plan.Height && plan.SamplePoints.Count <= 40_000 &&
              plan.SamplePoints.All(point => point.X >= -700 && point.X < -80 && point.Y >= 80 && point.Y < 620),
            "liquid glass uses bounded physical capture lattice including negative monitor coordinates");
        var oversized = new PortableLiquidGlass(new Rect(0, 0, 3840, 2160), new Size(2560, 1440), settings);
        check(oversized.SamplePoints.Count <= 40_000 && oversized.Width <= 256 && oversized.Height <= 256,
            "liquid glass scales its sample lattice on high-DPI large windows");
        var highDpi = new PortableLiquidGlass(new Rect(60, 40, 930, 810), new Size(620, 540), settings);
        check(highDpi.SamplePoints.Count >= plan.SamplePoints.Count &&
              highDpi.SamplePoints.Count <= 40_000, "liquid glass samples physical extent independently of DIP optics");

        var sunset = Sample(plan, (x, y) => x < .48
            ? Color.FromRgb(224, 99, 55) : Color.FromRgb(123, 89, 149));
        var warm = plan.Render(sunset)!;
        check(warm.Width * warm.Height <= 180_000 && warm.Pixels.Length == warm.Width * warm.Height * 4 &&
              warm.Width > plan.Width && warm.Height > plan.Height, "liquid glass uses independent dense optical texture");
        check(warm.MaterialAt(0, 0).A == 0 && warm.MaterialAt(1, 1).A == 0 &&
              warm.MaterialAt(.5, .5).A is > 0 and <= 214, "liquid glass rounds corners and caps inversion-friendly alpha");
        check(warm.CompositeAt(.20, .50).R > warm.CompositeAt(.20, .50).B + 90 &&
              warm.CompositeAt(.80, .50).B > warm.CompositeAt(.80, .50).G + 30,
            "liquid glass preserves sunset color fields instead of averaging the whole window");

        var sky = Sample(plan, (x, y) => y < .58 ? Color.FromRgb(80, 165, 236) : Color.FromRgb(228, 238, 248));
        var skyFrame = plan.Render(sky, warm)!;
        check(!ReferenceEquals(warm, skyFrame) && skyFrame.CompositeAt(.45, .35).B > skyFrame.CompositeAt(.45, .35).R + 100 &&
              skyFrame.CompositeAt(.45, .82).R > 210, "liquid glass retains blue sky and cloud light distribution after background change");

        var flowers = Sample(plan, (x, y) => ((int)(x * 14 + y * 11) % 3) switch
        {
            0 => Color.FromRgb(252, 55, 126),
            1 => Color.FromRgb(255, 190, 36),
            _ => Color.FromRgb(33, 145, 61)
        });
        var floral = plan.Render(flowers, skyFrame)!;
        check(floral.Profile.Complexity > warm.Profile.Complexity &&
              floral.CompositeAt(.5, .5).A == 255,
            "liquid glass responds to complex floral colors with valid composited material");

        var white = Sample(plan, (_, _) => Colors.White);
        var whiteFrame = plan.Render(white, floral)!;
        check(whiteFrame.CompositeAt(.5, .5).R > 250 && whiteFrame.CompositeAt(.5, .5).G > 250,
            "liquid glass avoids a fixed dark gray overlay on white pages");
        var code = Sample(plan, (x, y) => (int)(y * plan.Height) % 6 == 2 && x > .15 && x < .80
            ? Color.FromRgb(128, 191, 149) : Color.FromRgb(22, 29, 44));
        var editor = plan.Render(code, whiteFrame)!;
        check(editor.CompositeAt(.05, .5).B < 65 && editor.CompositeAt(.05, .5).B > editor.CompositeAt(.05, .5).R,
            "liquid glass preserves the dark editor mood without a fixed light overlay");

        var stripes = Sample(plan, (x, y) => (int)(x * plan.Width) % 2 == 0 ? Colors.Black : Colors.White);
        var textPage = plan.Render(stripes, editor)!;
        double x1 = (plan.Width / 2 + .5) / plan.Width, x2 = x1 + 1d / plan.Width;
        int sourceDifference = Math.Abs(textPage.RawAt(x1, .5).R - textPage.RawAt(x2, .5).R);
        int blurredDifference = Math.Abs(textPage.MaterialAt(x1, .5).R - textPage.MaterialAt(x2, .5).R);
        int composedDifference = Math.Abs(textPage.CompositeAt(x1, .5).R - textPage.CompositeAt(x2, .5).R);
        check(sourceDifference > 245 && blurredDifference < 25 && composedDifference < 80,
            "liquid glass softens black-white dense page detail in material and final composite");

        var mixed = Sample(plan, (x, y) => x < .5 ? Color.FromRgb(12, 22, 30) : Color.FromRgb(238, 228, 210));
        var windows = plan.Render(mixed, textPage)!;
        check(windows.CompositeAt(.18, .5).R < 40 && windows.CompositeAt(.82, .5).R > 220,
            "liquid glass retains multi-window dark and bright areas");
        var stationary = windows;
        for (int i = 0; i < 120; i++)
            stationary = plan.Render(mixed, stationary)!;
        check(ReferenceEquals(stationary, windows), "liquid glass reuses an unchanged stationary frame on 120 observations");
        var shifted = new PortableLiquidGlass(new Rect(120, 90, 620, 540), new Size(620, 540), settings);
        var moved = shifted.Render(mixed, windows)!;
        check(!ReferenceEquals(moved, windows) && moved.Pixels.AsSpan().SequenceEqual(windows.Pixels),
            "liquid glass invalidates stationary cache after a move without carrying stale appearance");
        var resized = new PortableLiquidGlass(new Rect(120, 90, 440, 360), new Size(440, 360), settings);
        var resizedFrame = resized.Render(Sample(resized, (_, _) => Colors.LightSkyBlue), windows)!;
        check(resizedFrame.Width != windows.Width && resizedFrame.Height != windows.Height,
            "liquid glass replans texture after resizing");

        var holes = (Color?[])mixed.Clone();
        for (int index = 0; index < holes.Length; index++)
            if (index % 7 == 0) holes[index] = null;
        var inpainted = plan.Render(holes)!;
        check(inpainted.RawAt(.20, .5).R < 35 && inpainted.RawAt(.80, .5).R > 215,
            "liquid glass reconstructs missing glyph samples spatially without borrowing past texture");
        Array.Fill(holes, null);
        holes[0] = Colors.Black;
        check(plan.Render(holes, windows) == null, "liquid glass rejects insufficient source rather than reusing a stale frame");

        Color raw = windows.RawAt(.5, .5), material = windows.MaterialAt(.5, .5), composite = windows.CompositeAt(.5, .5);
        double a = material.A / 255d;
        check(Math.Abs(composite.R - (raw.R * (1 - a) + material.R * a)) <= 2 &&
              Math.Abs(composite.G - (raw.G * (1 - a) + material.G * a)) <= 2 &&
              Math.Abs(composite.B - (raw.B * (1 - a) + material.B * a)) <= 2 &&
              windows.CompositeAt(.5, .5, 0) == raw,
            "liquid glass foreground samples use actual composited alpha and optional container opacity");

        var uniform = Sample(plan, (_, _) => Color.FromRgb(112, 112, 112));
        var flat = plan.Render(uniform)!;
        check(flat.MaterialAt(.5, .002).R > flat.MaterialAt(.5, .998).R + 10 &&
              Math.Abs(flat.MaterialAt(.3, .4).R - flat.MaterialAt(.7, .6).R) <= 1,
            "liquid glass upper rim is directional while the center stays flat");
        var zeroRefraction = new PortableLiquidGlass(new Rect(-700, 80, 620, 540), new Size(620, 540),
            settings with { Refraction = 0 });
        var gradient = Sample(plan, (x, y) => Color.FromRgb((byte)(80 + y * 150), (byte)(40 + x * 140), 86));
        var refracted = plan.Render(gradient)!;
        var unrefracted = zeroRefraction.Render(gradient)!;
        check(refracted.MaterialAt(.5, .5) == unrefracted.MaterialAt(.5, .5) &&
              !refracted.Pixels.AsSpan().SequenceEqual(unrefracted.Pixels),
            "liquid glass refraction changes only the optical edge texture, not the center");

        var frosted = new PortableLiquidGlass(new Rect(-700, 80, 620, 540), new Size(620, 540), LiquidGlassSettings.BuiltIn);
        var contrasting = Sample(frosted, (x, _) => x < .5 ? Colors.Black : Colors.White);
        var fixedInk = frosted.Render(contrasting)!;
        var ink = Color.FromRgb(0x17, 0x24, 0x3B);
        var backgrounds = new[] { fixedInk.CompositeAt(.22, .5), fixedInk.CompositeAt(.78, .5) };
        check(PortableTextContrast.MeasureContrast(backgrounds, ink, 1).Minimum >= 4.5,
            "light liquid material maintains fixed dark ink on black and white backgrounds");
        check(backgrounds[0].R < backgrounds[1].R - 45,
            "fixed appearance preserves spatial background structure");
        var darkFinish = new PortableLiquidGlass(new Rect(-700, 80, 620, 540), new Size(620, 540),
            LiquidGlassSettings.BuiltIn with { SurfaceTone = "dark" });
        var darkInk = darkFinish.Render(contrasting)!;
        check(PortableTextContrast.MeasureContrast([darkInk.CompositeAt(.22, .5), darkInk.CompositeAt(.78, .5)], Colors.White, 1).Minimum >= 4.5,
            "dark liquid material supports a stable white foreground");
        Measure(plan, sunset, mixed);
    }

    static Color?[] Sample(PortableLiquidGlass plan, Func<double, double, Color> source)
    {
        var samples = new Color?[plan.Width * plan.Height];
        for (int y = 0; y < plan.Height; y++)
            for (int x = 0; x < plan.Width; x++)
                samples[y * plan.Width + x] = source((x + .5) / plan.Width, (y + .5) / plan.Height);
        return samples;
    }

    static void Measure(PortableLiquidGlass plan, Color?[] a, Color?[] b)
    {
        PortableLiquidGlassFrame? frame = null;
        for (int i = 0; i < 4; i++) frame = plan.Render(i % 2 == 0 ? a : b, frame);
        double[] rebuild = new double[7];
        long beforeRebuild = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < rebuild.Length; i++)
        {
            var start = Stopwatch.GetTimestamp();
            frame = plan.Render(i % 2 == 0 ? a : b, frame);
            rebuild[i] = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
        }
        long rebuildBytes = GC.GetAllocatedBytesForCurrentThread() - beforeRebuild;
        double[] stable = new double[31];
        long beforeStable = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < stable.Length; i++)
        {
            var start = Stopwatch.GetTimestamp();
            frame = plan.Render(a, frame);
            stable[i] = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
        }
        long stableBytes = GC.GetAllocatedBytesForCurrentThread() - beforeStable;
        Array.Sort(rebuild);
        Array.Sort(stable);
        Console.WriteLine($"LIQUID_GLASS_BENCH {plan.Width}x{plan.Height} samples, {frame!.Width}x{frame.Height} texture, " +
            $"changed median {rebuild[rebuild.Length / 2]:F3} ms {rebuildBytes / rebuild.Length} B, " +
            $"stationary median {stable[stable.Length / 2]:F3} ms {stableBytes / stable.Length} B");
    }
}
