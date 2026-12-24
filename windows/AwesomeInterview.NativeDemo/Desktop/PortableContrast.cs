using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Threading;
using Pixel = System.Drawing.Point;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class DesktopIntegration
{
    static readonly TimeSpan PortableSettleTime = TimeSpan.FromMilliseconds(450);
    static readonly Duration PortableInkTransition = new(TimeSpan.FromMilliseconds(280));
    static readonly SineEase PortableInkEase = CreatePortableInkEase();
    readonly PortableContrastCadence portableContrastCadence = new();
    readonly List<PortableGlyphText> displayedPortableText = new();
    DispatcherTimer? portableContrastTimer;
    HwndSource? portableContrastSource;
    PortableForegroundWatcher? portableForegroundWatcher;
    long portableContrastRevision;
    bool portableMoving, portableSampling, portableSessionLocked, portableContrastUrgent;

    [DllImport("wtsapi32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool WTSRegisterSessionNotification(nint window, uint flags);

    [DllImport("wtsapi32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool WTSUnRegisterSessionNotification(nint window);

    readonly record struct PortableLabelSample(PortableGlyphText Label, PortableGlyphLayout Layout,
        Matrix ToScreen, Rect InkBounds, Rect Viewport, double Opacity, PortableGlassStrip? Strip);
    readonly record struct PortableGlyphSample(PortableGlyphLayout.Glyph Glyph, Pixel[] Points);

    void AttachPortableContrast(Window window)
    {
        portableContrastTimer = new DispatcherTimer(DispatcherPriority.Background);
        portableContrastTimer.Tick += SamplePortableContrast;
        window.SourceInitialized += (_, _) =>
        {
            portableContrastSource = PresentationSource.FromVisual(window) as HwndSource;
            if (portableContrastSource is { } source)
            {
                source.AddHook(PortableContrastWindowMessage);
                WTSRegisterSessionNotification(source.Handle, 0);
                portableForegroundWatcher = new PortableForegroundWatcher(() => SchedulePortableContrast());
            }
        };
        window.IsVisibleChanged += (_, _) => InvalidatePortableLiquidGeometry();
        window.LocationChanged += (_, _) => InvalidatePortableLiquidGeometry();
        window.SizeChanged += (_, _) => InvalidatePortableLiquidGeometry();
        window.DpiChanged += (_, _) => InvalidatePortableLiquidGeometry();
        window.AddHandler(ScrollViewer.ScrollChangedEvent, new ScrollChangedEventHandler((_, args) =>
        {
            if (args.HorizontalChange != 0 || args.VerticalChange != 0) SchedulePortableContrast();
        }), handledEventsToo: true);
    }

    nint PortableContrastWindowMessage(nint window, int message, nint wParam, nint lParam, ref bool handled)
    {
        const int EnterSizeMove = 0x0231, ExitSizeMove = 0x0232, SessionChanged = 0x02B1;
        const int SessionLock = 7, SessionUnlock = 8;
        if (message == SessionChanged && (wParam == SessionLock || wParam == SessionUnlock))
        {
            portableSessionLocked = wParam == SessionLock;
            if (ActivePortableStyle.IsLiquidGlass) ResetPortableLiquidFrame();
            SchedulePortableContrast();
        }
        if (message == EnterSizeMove)
        {
            portableMoving = true;
            if (ActivePortableStyle.IsLiquidGlass) ResetPortableLiquidFrame();
            SchedulePortableContrast();
            foreach (var label in displayedPortableText)
                if (label.GlyphLayout is { } layout)
                    foreach (var glyph in layout.Glyphs)
                    {
                        Freeze(glyph.Fill, SolidColorBrush.ColorProperty);
                        Freeze(glyph.Outline, SolidColorBrush.ColorProperty);
                        Freeze(glyph.Outline, Brush.OpacityProperty);
                    }
        }
        else if (message == ExitSizeMove)
        {
            portableMoving = false;
            SchedulePortableContrast();
            RestartPortableIdleTimer();
        }
        return 0;
    }

    static void Freeze(Animatable value, DependencyProperty property)
    {
        if (!value.HasAnimatedProperties) return;
        var shown = value.GetValue(property);
        value.BeginAnimation(property, null);
        value.SetValue(property, shown);
    }

    void ClearPortableGlass(bool restoreInk = false)
    {
        ClearPortableGlassTree(portableHeader, restoreInk);
        ClearPortableGlassTree(portableContent, restoreInk);
        ClearPortableGlassTree(portableUnlock?.Content as Visual, restoreInk);
    }

    static void ClearPortableGlassTree(Visual? visual, bool restoreInk, bool clearedAncestor = false)
    {
        if (visual == null) return;
        if (visual is PortableGlassStrip strip)
            clearedAncestor |= strip.SetGlass(null, null);
        if (visual is PortableGlyphText { GlyphLayout: { } layout } label)
        {
            bool cleared = layout.SetGlass(null, null);
            if (restoreInk && (cleared || clearedAncestor) && label.NativeInk is { } original)
                foreach (var glyph in layout.Glyphs) PaintPortableGlyph(glyph, new(original.Color, null), false);
            return;
        }
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(visual); i++)
            if (VisualTreeHelper.GetChild(visual, i) is Visual child)
                ClearPortableGlassTree(child, restoreInk, clearedAncestor);
    }

    void RestorePortableNativeText()
    {
        RestoreNativeTextTree(portableHeader);
        RestoreNativeTextTree(portableContent);
        RestoreNativeTextTree(portableUnlock?.Content as Visual);
        displayedPortableText.Clear();
    }

    static void RestoreNativeTextTree(Visual? visual)
    {
        if (visual == null) return;
        if (visual is PortableGlyphText label)
        {
            label.RestoreNativeInk();
            return;
        }
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(visual); i++)
            if (VisualTreeHelper.GetChild(visual, i) is Visual child)
                RestoreNativeTextTree(child);
    }

    bool NeedsPortableSampling => SystemParameters.HighContrast || ActivePortableStyle.IsLiquidGlass ||
        ActivePortableStyle.GlassStrength > 0 || ActivePortableStyle.UsesAdaptiveText;

    void SchedulePortableContrast(bool resetCadence = true)
    {
        if (portableContrastTimer == null) return;
        if (resetCadence)
        {
            portableContrastCadence.Reset();
            portableContrastUrgent = true;
        }
        portableContrastRevision++;
        portableContrastTimer.Stop();
        if (!NeedsPortableSampling || portable is not { IsVisible: true } || portableMoving || portableSessionLocked) return;
        portableContrastTimer.Interval = PortableSettleTime;
        portableContrastTimer.Start();
    }

    void StopPortableContrast()
    {
        portableContrastRevision++;
        ResetPortableLiquidFrame();
        portableContrastTimer?.Stop();
        portableContrastTimer = null;
        portableForegroundWatcher?.Dispose();
        portableForegroundWatcher = null;
        if (portableContrastSource is { IsDisposed: false } source)
        {
            WTSUnRegisterSessionNotification(source.Handle);
            source.RemoveHook(PortableContrastWindowMessage);
        }
        portableContrastSource = null;
        portableMoving = false;
        portableSessionLocked = false;
        portableContrastUrgent = false;
        displayedPortableText.Clear();
    }

    int portableContrastSampleCount;

    async void SamplePortableContrast(object? sender, EventArgs args)
    {
        if (!NeedsPortableSampling || sender is not DispatcherTimer timer || timer != portableContrastTimer ||
            portable is not { IsVisible: true } || portableMoving || portableSessionLocked) return;
        if (portableSampling) return;
        var contrastBegin = System.Diagnostics.Stopwatch.GetTimestamp();
        var api = shell.Repository.Api;
        bool urgent = portableContrastUrgent;
        long revision = portableContrastRevision;

        bool adaptiveText = ActivePortableStyle.UsesAdaptiveText;
        var labels = new List<PortableLabelSample>();
        if (adaptiveText || ActivePortableStyle.GlassStrength > 0 || SystemParameters.HighContrast)
        {
            CollectPortableLabels(portableHeader, labels);
            CollectPortableLabels(portableContent, labels);
            if (portableUnlock is { IsVisible: true, Content: FrameworkElement unlock })
                CollectPortableLabels(unlock, labels);
        }
        displayedPortableText.Clear();
        displayedPortableText.AddRange(labels.Select(sample => sample.Label));

        if (SystemParameters.HighContrast)
        {
            ResetPortableLiquidFrame();
            ClearPortableGlass();
            foreach (var label in labels)
                foreach (var glyph in label.Layout.Glyphs)
                    PaintPortableGlyph(glyph, new(SystemColors.WindowTextColor, null), false);
            portableContrastUrgent = false;
            timer.Interval = portableContrastCadence.AfterSample(false);
            return;
        }

        if (ActivePortableStyle.IsLiquidGlass)
        {
            await SamplePortableLiquidContrast(timer, revision, contrastBegin, urgent, labels);
            return;
        }

        var clockInk = new List<Rect>(2);
        Rect? clockSlotInk = null;
        foreach (var element in new[] { portableNowLine, portableClock?.Parent as Border })
        {
            if (element is not { IsVisible: true, ActualWidth: > 0, ActualHeight: > 0 }) continue;
            var area = ScreenBounds(element);
            area.Inflate(1, 1);
            clockInk.Add(area);
            if (ReferenceEquals(element, portableClock?.Parent)) clockSlotInk = area;
        }
        var style = ActivePortableStyle;
        if (!adaptiveText && style.GlassStrength != 0 && style.GlassTone == "auto")
            style = style with { GlassTone = style.TextColor is { } ink && !IsDarkPortableColor(ink) ? "dark" : "light" };
        bool hasGlass = style.GlassStrength != 0;
        var grouped = new HashSet<PortableGlassStrip>();
        bool needsBacking = NeedsPortableLabelBacking;
        var glass = needsBacking
            ? labels.Select(label => !label.Label.AllowGlassBacking ? null
                : label.Strip is not { } strip ? PlanPortableGlass(label, style, labels, clockInk)
                : grouped.Add(strip) ? PlanPortableStrip(strip, style) : null).ToArray()
            : new PortableGlass?[labels.Count];
        var glassBounds = glass.OfType<PortableGlass>().Select(patch => patch.ScreenBounds).ToArray();
        var decorations = clockInk.ToList();
        if (portableHoverCue is { IsVisible: true, ActualWidth: > 0, ActualHeight: > 0 } cue)
            decorations.Add(ScreenBounds(cue));
        var blocked = hasGlass ? decorations.Concat(glassBounds).ToArray() : decorations.ToArray();
        // The current-time slot remains an exclusion for other labels and glass
        // patches, but its own glyphs can now sample the transparent slot.
        var clockDecorations = decorations.ToList();
        if (clockSlotInk is { } slot) clockDecorations.Remove(slot);
        var clockBlocked = hasGlass ? clockDecorations.Concat(glassBounds).ToArray() : clockDecorations.ToArray();
        var samples = labels.Select((label, index) => adaptiveText && (!hasGlass || glass[index] == null && label.Strip == null)
            ? PortableSamplePoints(label, labels, ReferenceEquals(label.Label, portableClock) ? clockBlocked : blocked) : []).ToArray();
        var glassPoints = labels.Select((label, index) => glass[index]?.SamplePoints.Where(pixel =>
        {
            var point = new Point(pixel.X, pixel.Y);
            if (!label.Viewport.Contains(point) || decorations.Any(area => area.Contains(point)) ||
                labels.Any(other => other.InkBounds.Contains(point))) return false;
            var own = glass[index]!.ScreenBounds;
            // The sampled interior of a strip can be corrected using its previously drawn pixels.
            // Other materials and text cannot be reliably undone and are left as holes in the texture.
            return !glassBounds.Any(area => (label.Strip == null || area != own) && area.Contains(point));
        }).Distinct().ToArray() ?? []).ToArray();
        var locations = samples.SelectMany(label => label).SelectMany(glyph => glyph.Points)
            .Concat(glassPoints.SelectMany(points => points)).Distinct().ToArray();
        var previousFrames = labels.Select(label => label.Strip?.Frame ?? label.Layout.GlassFrame).ToArray();
        var sampler = readBackdrop ?? PortableBackdropSamples.Read;
        portableSampling = true;
        try
        {
            var (colors, glassFrames) = await Task.Run(() =>
            {
                var colors = sampler(locations);
                var frames = glass.Select((patch, index) => patch?.RenderFrame(glassPoints[index]
                    .Where(colors.ContainsKey).ToDictionary(point => point, point => colors[point]),
                    previousFrames[index], labels[index].Opacity, recover: readBackdrop == null))
                    .Select(frame => frame is { Pixels.Length: > 0 } ? frame : null).ToArray();
                return (colors, frames);
            });
            if (revision != portableContrastRevision) return;
            var backdrop = new Color[PortableGlyphLayout.SamplesPerGlyph];
            bool animate = SystemParameters.ClientAreaAnimation;
            bool backgroundChanged = false;
            for (int index = 0; index < labels.Count; index++)
            {
                var label = labels[index];
                if (label.Label.GlyphLayout != label.Layout || label.Label.NativeInk is not { } source) continue;
                if (label.Strip is { } strip)
                {
                    if (glass[index] != null || !needsBacking)
                        backgroundChanged |= strip.SetGlass(glass[index], glassFrames[index]);
                }
                else backgroundChanged |= label.Layout.SetGlass(glass[index], glassFrames[index]);

                if (!adaptiveText)
                {
                    foreach (var glyph in label.Layout.Glyphs)
                        PaintPortableGlyph(glyph, new(source.Color, null), false);
                    continue;
                }
                if ((label.Strip?.Frame ?? label.Layout.GlassFrame) is { } frame)
                {
                    foreach (var glyph in label.Layout.Glyphs)
                        PaintPortableGlyph(glyph, new(frame.Ink, null), false);
                    continue;
                }
                var glyphSamples = samples[index];
                // Snapshot every neighbor before accepting any colors in this frame.
                // Both neighbors use previous accepted values, independent of traversal.
                foreach (var sample in glyphSamples) sample.Glyph.Contrast.BeginFrame();
                for (int glyphIndex = 0; glyphIndex < glyphSamples.Length; glyphIndex++)
                {
                    var (glyph, points) = glyphSamples[glyphIndex];
                    int count = 0;
                    foreach (var point in points)
                        if (colors.TryGetValue(point, out var color)) backdrop[count++] = color;

                    PortableGlyphContrastHistory.NeighborState? Neighbor(int otherIndex)
                    {
                        if (otherIndex < 0 || otherIndex >= glyphSamples.Length) return null;
                        var other = glyphSamples[otherIndex].Glyph;
                        return AdjacentGlyphs(glyph, other) ? other.Contrast.PreviousFrame : null;
                    }

                    var pixels = backdrop.AsSpan(0, count);
                    double opacity = source.Opacity * label.Opacity;
                    var (choice, changed) = glyph.Contrast.Observe(pixels, source.Color, opacity, urgent,
                        label.Label.PreserveSemanticHue, label.Label.IsSecondaryText,
                        Neighbor(glyphIndex - 1), Neighbor(glyphIndex + 1));
                    backgroundChanged |= changed;
                    bool safeAnimation = animate && choice.Outline == null && glyph.Outline.Opacity == 0 &&
                        PortableGlyphContrastHistory.CanAnimate(pixels, glyph.Fill.Color, choice.Ink, opacity);
                    PaintPortableGlyph(glyph, choice, safeAnimation);
                }
            }
            portableContrastUrgent = false;
            timer.Interval = portableContrastCadence.AfterSample(backgroundChanged || urgent);
            var elapsed = System.Diagnostics.Stopwatch.GetElapsedTime(contrastBegin).TotalMilliseconds;
            if (portableContrastSampleCount++ % 8 == 0 || elapsed >= 1000)
                Data.WindowsDiagnostics.Record("windows_portable", "contrast_sample", elapsed, api: api);
        }
        catch (Exception error)
        {
            Data.WindowsDiagnostics.Record("windows_portable", "contrast_sample",
                System.Diagnostics.Stopwatch.GetElapsedTime(contrastBegin).TotalMilliseconds, 0, api, error);
            throw;
        }
        finally { portableSampling = false; }
    }

    static PortableGlass? PlanPortableStrip(PortableGlassStrip strip, PortableStyle style)
    {
        if (strip.ActualWidth < 3 || strip.ActualHeight < 3) return null;
        return new PortableGlass(new Rect(strip.RenderSize), ScreenBounds(strip), style, capsule: true,
            highlights: strip.Highlights, roundedPanel: strip.RoundedPanel);
    }

    static PortableGlass? PlanPortableGlass(PortableLabelSample label, PortableStyle style,
        IReadOnlyList<PortableLabelSample> labels, IReadOnlyList<Rect> clockInk)
    {
        if (!label.ToScreen.HasInverse) return null;
        var inverse = label.ToScreen;
        inverse.Invert();
        var ink = new MatrixTransform(inverse).TransformBounds(label.InkBounds);
        var expanded = PortableGlass.Expand(ink, style.GlassStrength == 0 ? 7 : style.GlassFeather);

        var transform = new MatrixTransform(label.ToScreen);
        var screen = transform.TransformBounds(expanded);
        screen.Intersect(label.Viewport);
        if (screen.IsEmpty || screen.Width < 3 || screen.Height < 3) return null;
        var toLocal = new MatrixTransform(inverse);
        var local = toLocal.TransformBounds(screen);
        // Expanded glass sits behind its own label and leaves neighboring text unobscured.
        var excluded = labels.Where(other => other.Label != label.Label && !other.InkBounds.IntersectsWith(label.InkBounds))
            .Select(other => other.InkBounds).Concat(clockInk)
            .Where(bounds => bounds.IntersectsWith(screen)).Select(toLocal.TransformBounds).ToArray();
        return new PortableGlass(local, screen, style, excluded);
    }

    static void CollectPortableLabels(FrameworkElement? root, List<PortableLabelSample> labels)
    {
        if (root is not { IsVisible: true, ActualWidth: > 0, ActualHeight: > 0 } ||
            PresentationSource.FromVisual(root) == null) return;
        // The root itself is included by the recursive walk. Start with opacity
        // inherited from any containing panel or Window (including unlock).
        double parentOpacity = 1;
        for (var ancestor = VisualTreeHelper.GetParent(root); ancestor != null; ancestor = VisualTreeHelper.GetParent(ancestor))
            if (ancestor is UIElement parent) parentOpacity *= parent.Opacity;
        CollectPortableLabels(root, ScreenBounds(root), parentOpacity, labels, null);
    }

    static void CollectPortableLabels(Visual visual, Rect viewport, double opacity, List<PortableLabelSample> labels,
        PortableGlassStrip? strip)
    {
        if (visual is PortableGlassStrip group) strip = group;
        if (visual is FrameworkElement element)
        {
            if (!element.IsVisible || element.ActualWidth <= 0 || element.ActualHeight <= 0) return;
            opacity *= element.Opacity;
            if (element.ClipToBounds || element is ScrollContentPresenter)
            {
                viewport.Intersect(ScreenBounds(element));
                if (viewport.IsEmpty) return;
            }
        }

        if (visual is PortableGlyphText { Text.Length: > 0 } text)
        {
            var toScreen = PortableScreenTransform(text);
            var layoutBounds = new MatrixTransform(toScreen).TransformBounds(new Rect(text.RenderSize));
            if (!layoutBounds.IntersectsWith(viewport) || text.PrepareGlyphs() is not { } layout) return;

            var ink = new MatrixTransform(toScreen).TransformBounds(layout.Bounds);
            ink.Intersect(layoutBounds);
            ink.Intersect(viewport);
            if (!ink.IsEmpty) labels.Add(new(text, layout, toScreen, ink, viewport, opacity, strip));
            return;
        }

        for (int index = 0; index < VisualTreeHelper.GetChildrenCount(visual); index++)
            if (VisualTreeHelper.GetChild(visual, index) is Visual child)
                CollectPortableLabels(child, viewport, opacity, labels, strip);
    }

    static Rect ScreenBounds(FrameworkElement element) =>
        new MatrixTransform(PortableScreenTransform(element)).TransformBounds(new Rect(element.RenderSize));

    static Matrix PortableScreenTransform(FrameworkElement element)
    {
        var origin = element.PointToScreen(new Point());
        var horizontal = (element.PointToScreen(new Point(element.ActualWidth, 0)) - origin) / element.ActualWidth;
        var vertical = (element.PointToScreen(new Point(0, element.ActualHeight)) - origin) / element.ActualHeight;
        return new Matrix(horizontal.X, horizontal.Y, vertical.X, vertical.Y, origin.X, origin.Y);
    }

    static PortableGlyphSample[] PortableSamplePoints(PortableLabelSample label, IReadOnlyList<PortableLabelSample> labels,
        IReadOnlyList<Rect> clockInk)
    {
        var transform = new MatrixTransform(label.ToScreen);
        var result = new List<PortableGlyphSample>(label.Layout.Glyphs.Count);
        foreach (var glyph in label.Layout.Glyphs)
        {
            if (!label.InkBounds.IntersectsWith(transform.TransformBounds(glyph.Ink.Bounds))) continue;
            var points = glyph.SamplePoints.Select(label.ToScreen.Transform)
                .Select(point => new Pixel((int)Math.Round(point.X), (int)Math.Round(point.Y)))
                .Distinct().Where(pixel =>
                {
                    var point = new Point(pixel.X, pixel.Y);
                    return label.Viewport.Contains(point) && !clockInk.Any(area => area.Contains(point)) && !labels.Any(other =>
                    {
                        if (other.Label == label.Label) return false;
                        var ink = other.InkBounds;
                        ink.Inflate(1, 1);
                        return ink.Contains(point);
                    });
                }).ToArray();
            result.Add(new(glyph, points));
        }
        return result.ToArray();
    }

    void UpdatePortableToolInk(Button button)
    {
        if (button.Foreground is not SolidColorBrush ink) return;
        foreach (var label in displayedPortableText)
            if (button.IsAncestorOf(label)) label.UpdateNativeInk(ink);
    }

    static bool AdjacentGlyphs(PortableGlyphLayout.Glyph first, PortableGlyphLayout.Glyph second)
    {
        var a = first.Ink.Bounds;
        var b = second.Ink.Bounds;
        double verticalOverlap = Math.Min(a.Bottom, b.Bottom) - Math.Max(a.Top, b.Top);
        double horizontalGap = Math.Max(0, Math.Max(a.Left, b.Left) - Math.Min(a.Right, b.Right));
        return verticalOverlap >= Math.Min(a.Height, b.Height) * .25 &&
            horizontalGap <= Math.Max(first.Run.FontRenderingEmSize, second.Run.FontRenderingEmSize);
    }

    static void PaintPortableGlyph(PortableGlyphLayout.Glyph glyph, PortableTextContrast.Choice choice, bool animate)
    {
        if (choice.Outline is Color outline)
            ChangeColor(glyph.Outline, SolidColorBrush.ColorProperty, outline, animate && glyph.Outline.Opacity > 0);
        ChangeOpacity(glyph.Outline, choice.Outline != null ? .95 : 0, animate);
        ChangeColor(glyph.Fill, SolidColorBrush.ColorProperty, choice.Ink, animate);
    }

    static void ChangeColor(Animatable owner, DependencyProperty property, Color next, bool animate)
    {
        if ((Color)owner.GetAnimationBaseValue(property) == next)
        {
            // Changed backgrounds can invalidate an animation already on its way
            // to the same target. Cancel its remaining unsafe intermediate colors.
            if (!animate && owner.HasAnimatedProperties) owner.BeginAnimation(property, null);
            return;
        }
        var previous = (Color)owner.GetValue(property);
        owner.SetValue(property, next);
        if (animate && previous != next)
            owner.BeginAnimation(property, new ColorAnimation(previous, next, PortableInkTransition)
            {
                FillBehavior = FillBehavior.Stop, EasingFunction = PortableInkEase
            });
        else owner.BeginAnimation(property, null);
    }

    static void ChangeOpacity(SolidColorBrush edge, double next, bool animate)
    {
        if ((double)edge.GetAnimationBaseValue(Brush.OpacityProperty) == next)
        {
            if (!animate && edge.HasAnimatedProperties) edge.BeginAnimation(Brush.OpacityProperty, null);
            return;
        }
        double previous = edge.Opacity;
        edge.Opacity = next;
        if (animate && previous != next)
            edge.BeginAnimation(Brush.OpacityProperty,
                new DoubleAnimation(previous, next, PortableInkTransition)
                {
                    FillBehavior = FillBehavior.Stop, EasingFunction = PortableInkEase
                });
        else edge.BeginAnimation(Brush.OpacityProperty, null);
    }

    static SineEase CreatePortableInkEase()
    {
        var easing = new SineEase { EasingMode = EasingMode.EaseInOut };
        easing.Freeze();
        return easing;
    }
}
