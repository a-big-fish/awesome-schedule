using System;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo;

internal static class PortableTimelineInkClipChecks
{
    internal static void Run(Action<bool, string> check)
    {
        var line = new Rect(20, 40, 150, 1.5);
        Rect[] unrelated = [new Rect(60, 8, 18, 12)];
        check(PortableTimelineInkClip.CreateClip(line, unrelated) == null,
            "portable rules keep their original painting outside glyph ink");
        Rect[] overlapping = [new Rect(50, 38, 20, 8), new Rect(66, 39, 12, 10), new Rect(145, 40.5, 30, 8)];
        var clipped = PortableTimelineInkClip.CreateClip(line, overlapping)!;
        check(clipped.IsFrozen && clipped.FillContains(new Point(5, .75)) &&
            !clipped.FillContains(new Point(31, .75)) && !clipped.FillContains(new Point(56, .75)) &&
            clipped.FillContains(new Point(80, .75)) && !clipped.FillContains(new Point(149, .75)),
            "portable rule clips expanded ink intervals, merges overlap and keeps unaffected paint");
        var covered = PortableTimelineInkClip.CreateClip(line, [new Rect(0, 0, 250, 100)])!;
        check(covered.IsEmpty(), "a rule completely behind text draws no visible geometry");
        // Rule coordinates are arbitrary DIPs, not quantized to integer screen pixels.
        var fractional = PortableTimelineInkClip.CreateClip(new Rect(3.25, 8.5, 29.75, 1.25),
            [new Rect(11.5, 7.4, 4.75, 3.1)])!;
        check(fractional.FillContains(new Point(8, .625)) && !fractional.FillContains(new Point(8.5, .625)) &&
            fractional.FillContains(new Point(13.25, .625)),
            "portable line cutouts retain fractional DIP edges for mixed DPI displays");

        Exception? failure = null;
        var worker = new Thread(() =>
        {
            try { VerifyActualLayout(check); }
            catch (Exception error) { failure = error; }
        });
        worker.SetApartmentState(ApartmentState.STA);
        worker.Start();
        if (!worker.Join(TimeSpan.FromSeconds(10)))
            throw new TimeoutException("Portable grid paint clipping check timed out.");
        if (failure != null) throw failure;
    }

    static void VerifyActualLayout(Action<bool, string> check)
    {
        const int width = 600, height = 140;
        var axis = new Canvas { Width = width, Height = height, Background = Brushes.Transparent };
        var title = new PortableGlyphText
        {
            Text = "随身日程 Portable A", FontSize = 26, FontFamily = new FontFamily("Segoe UI"),
            FontWeight = FontWeights.SemiBold, Foreground = Brushes.White
        };
        Canvas.SetLeft(title, 70);
        Canvas.SetTop(title, 40);
        axis.Children.Add(title);

        var rule = new Border { Width = 540, Height = 1.5, Background = Brushes.Orange, IsHitTestVisible = false };
        Canvas.SetLeft(rule, 30);
        Canvas.SetTop(rule, 50);
        axis.Children.Add(rule);

        bool enabled = true;
        var clipping = new PortableTimelineInkClip(axis, [rule], [title], () => enabled);
        using var source = new HwndSource(new HwndSourceParameters("Synthetic portable grid check", width, height)
        {
            PositionX = -32000, PositionY = -32000,
            WindowStyle = unchecked((int)0x90000000), ExtendedWindowStyle = 0x08000080
        });
        source.RootVisual = axis;
        Render(axis);
        var firstInk = title.PrepareGlyphs()!.Glyphs[0].Ink.Bounds;
        double ruleY = 40 + firstInk.Top + firstInk.Height / 2;
        double inkMiddle = 70 + firstInk.Left + firstInk.Width / 2;
        Canvas.SetTop(rule, ruleY);
        Render(axis);
        check(rule.Clip is { } clip && !clip.FillContains(new Point(inkMiddle - 30, .75)) &&
            clip.FillContains(new Point(8, .75)) && !rule.IsHitTestVisible &&
            Canvas.GetTop(rule) == ruleY && axis.Background == Brushes.Transparent,
            "actual WPF rules automatically clip shaped ink after layout without changing axis position or filling the gap");

        Canvas.SetLeft(title, 300);
        Render(axis);
        check(rule.Clip is { } movedClip && movedClip.FillContains(new Point(inkMiddle - 30, .75)) &&
            !movedClip.FillContains(new Point(inkMiddle + 230 - 30, .75)),
            "actual WPF paint clip automatically tracks relocated glyph ink");
        enabled = false;
        clipping.RequestRefresh();
        Dispatcher.CurrentDispatcher.Invoke(() => { }, DispatcherPriority.ApplicationIdle);
        check(rule.Clip == null, "material-backed mode clears the extra clipping and restores original rule painting");
    }

    static void Render(FrameworkElement root)
    {
        root.Measure(new Size(root.Width, root.Height));
        root.Arrange(new Rect(0, 0, root.Width, root.Height));
        root.UpdateLayout();
        Dispatcher.CurrentDispatcher.Invoke(() => { }, DispatcherPriority.ApplicationIdle);
        var bitmap = new RenderTargetBitmap((int)root.Width, (int)root.Height, 96, 96, PixelFormats.Pbgra32);
        bitmap.Render(root);
    }
}
