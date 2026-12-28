using System;
using System.Buffers;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Windows.Interop;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using Pixel = System.Drawing.Point;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class DesktopIntegration
{
    const int MaximumLiquidSnapshotPixels = 4_194_304;
    static readonly Brush NaturalLiquidFallback = MakeFrozenBrush(Color.FromArgb(42, 235, 242, 250));
    static readonly Brush LightLiquidFallback = MakeFrozenBrush(Color.FromArgb(200, 237, 244, 252));
    static readonly Brush DarkLiquidFallback = MakeFrozenBrush(Color.FromArgb(200, 30, 37, 48));
    Brush LiquidFallbackBrush => (ActivePortableStyle.LiquidSettings.SurfaceTone switch
    {
        "light" => LightLiquidFallback,
        "dark" => DarkLiquidFallback,
        _ => NaturalLiquidFallback
    });
    Color LiquidFallbackColor => ((SolidColorBrush)LiquidFallbackBrush).Color;

    PortableLiquidGlass? portableLiquidPlan;
    PortableLiquidGlassFrame? portableLiquidFrame;
    LiquidGlassSettings? portableLiquidSettings;
    ImageBrush? portableLiquidBrush;
    LiquidOverlaySnapshot? cachedLiquidOverlay;
    long cachedLiquidRevision = -1;
    long liquidVisualRevision;

    static Brush MakeFrozenBrush(Color color)
    {
        var brush = new SolidColorBrush(color);
        brush.Freeze();
        return brush;
    }

    // A screenshot of our own WPF tree, never of another application's content.
    // Its premultiplied channels identify exactly what was drawn over desktop pixels.
    sealed class LiquidOverlaySnapshot : IDisposable
    {
        readonly byte[] buffer;
        readonly int width, height, stride;
        readonly Rect bounds;

        LiquidOverlaySnapshot(byte[] buffer, int width, int height, Rect bounds)
        {
            this.buffer = buffer;
            this.width = width;
            this.height = height;
            stride = width * 4;
            this.bounds = bounds;
        }

        internal static LiquidOverlaySnapshot? Capture(Border surface, Rect bounds)
        {
            int width = (int)Math.Ceiling(bounds.Width), height = (int)Math.Ceiling(bounds.Height);
            if (width < 1 || height < 1 || (long)width * height > MaximumLiquidSnapshotPixels)
                return null;
            var dpi = VisualTreeHelper.GetDpi(surface);
            var bitmap = new RenderTargetBitmap(width, height, dpi.PixelsPerInchX,
                dpi.PixelsPerInchY, PixelFormats.Pbgra32);
            bitmap.Render(surface);
            var buffer = ArrayPool<byte>.Shared.Rent(checked(width * height * 4));
            try
            {
                bitmap.CopyPixels(new Int32Rect(0, 0, width, height), buffer, width * 4, 0);
                return new(buffer, width, height, bounds);
            }
            catch
            {
                ArrayPool<byte>.Shared.Return(buffer);
                throw;
            }
        }

        internal bool TryGet(Pixel point, out (byte B, byte G, byte R, byte A) premultiplied)
        {
            int x = (int)Math.Floor(point.X + .5 - bounds.Left);
            int y = (int)Math.Floor(point.Y + .5 - bounds.Top);
            if (x < 0 || y < 0 || x >= width || y >= height)
            {
                premultiplied = default;
                return false;
            }
            int index = y * stride + x * 4;
            premultiplied = (buffer[index], buffer[index + 1], buffer[index + 2], buffer[index + 3]);
            return true;
        }

        public void Dispose() => ArrayPool<byte>.Shared.Return(buffer);
    }

    sealed class LiquidButtonState
    {
        internal bool IsEvent;
        internal bool Applied;
        internal object OriginalTemplate = DependencyProperty.UnsetValue;
    }

    readonly ConditionalWeakTable<Button, LiquidButtonState> liquidButtons = new();
    static readonly ControlTemplate LiquidCapsuleTemplate = MakeLiquidButtonTemplate(false);
    static readonly ControlTemplate LiquidEventTemplate = MakeLiquidButtonTemplate(true);

    static ControlTemplate MakeLiquidButtonTemplate(bool isEvent)
    {
        double radius = isEvent ? 12 : 22;
        var grid = new FrameworkElementFactory(typeof(Grid));
        var baseLayer = new FrameworkElementFactory(typeof(Border));
        baseLayer.SetValue(Border.CornerRadiusProperty, new CornerRadius(radius));
        baseLayer.SetValue(Border.BackgroundProperty, new TemplateBindingExtension(Control.BackgroundProperty));
        if (isEvent)
        {
            baseLayer.SetValue(Border.BorderBrushProperty, new TemplateBindingExtension(Control.BorderBrushProperty));
            baseLayer.SetValue(Border.BorderThicknessProperty, new TemplateBindingExtension(Control.BorderThicknessProperty));
        }
        else
        {
            var rim = new LinearGradientBrush
            {
                StartPoint = new Point(.05, 0), EndPoint = new Point(.95, 1)
            };
            rim.GradientStops.Add(new(Color.FromArgb(145, 255, 255, 255), 0));
            rim.GradientStops.Add(new(Color.FromArgb(60, 235, 248, 255), .55));
            rim.GradientStops.Add(new(Color.FromArgb(40, 80, 108, 139), 1));
            rim.Freeze();
            baseLayer.SetValue(Border.BorderBrushProperty, rim);
            baseLayer.SetValue(Border.BorderThicknessProperty, new Thickness(.9));
        }
        grid.AppendChild(baseLayer);
        var interaction = new FrameworkElementFactory(typeof(Border), "LiquidInteraction");
        interaction.SetValue(Border.CornerRadiusProperty, new CornerRadius(radius));
        interaction.SetValue(Border.BackgroundProperty, Brushes.Transparent);
        interaction.SetValue(UIElement.IsHitTestVisibleProperty, false);
        grid.AppendChild(interaction);
        var content = new FrameworkElementFactory(typeof(ContentPresenter));
        content.SetValue(ContentPresenter.ContentSourceProperty, "Content");
        content.SetValue(FrameworkElement.MarginProperty, new TemplateBindingExtension(Control.PaddingProperty));
        content.SetValue(FrameworkElement.HorizontalAlignmentProperty, new TemplateBindingExtension(Control.HorizontalContentAlignmentProperty));
        content.SetValue(FrameworkElement.VerticalAlignmentProperty, new TemplateBindingExtension(Control.VerticalContentAlignmentProperty));
        grid.AppendChild(content);

        var template = new ControlTemplate(typeof(Button)) { VisualTree = grid };
        void AddState(DependencyProperty property, bool value, Color color)
        {
            var trigger = new Trigger { Property = property, Value = value };
            trigger.Setters.Add(new Setter(Border.BackgroundProperty, MakeFrozenBrush(color), "LiquidInteraction"));
            template.Triggers.Add(trigger);
        }
        AddState(Button.IsMouseOverProperty, true, Color.FromArgb(25, 255, 255, 255));
        AddState(Button.IsKeyboardFocusedProperty, true, Color.FromArgb(32, 201, 228, 255));
        AddState(Button.IsPressedProperty, true, Color.FromArgb(30, 35, 61, 97));
        AddState(Button.IsEnabledProperty, false, Color.FromArgb(25, 150, 156, 168));
        return template;
    }

    void ApplyLiquidButtonTemplate(Button button, bool isEvent)
    {
        var state = liquidButtons.GetValue(button, current =>
        {
            current.MouseEnter += (_, _) => InvalidateLiquidButton();
            current.MouseLeave += (_, _) => InvalidateLiquidButton();
            current.IsKeyboardFocusedChanged += (_, _) => InvalidateLiquidButton();
            current.PreviewMouseDown += (_, _) => InvalidateLiquidButton();
            current.PreviewMouseUp += (_, _) => InvalidateLiquidButton();
            return new LiquidButtonState();
        });
        state.IsEvent = isEvent;
        if (ActivePortableStyle.IsLiquidGlass && !SystemParameters.HighContrast)
        {
            if (!state.Applied)
            {
                state.OriginalTemplate = button.ReadLocalValue(Control.TemplateProperty);
                state.Applied = true;
            }
            button.Template = isEvent ? LiquidEventTemplate : LiquidCapsuleTemplate;
        }
        else if (state.Applied)
        {
            if (state.OriginalTemplate == DependencyProperty.UnsetValue)
                button.ClearValue(Control.TemplateProperty);
            else button.SetValue(Control.TemplateProperty, state.OriginalTemplate);
            state.Applied = false;
        }
    }

    void InvalidateLiquidButton()
    {
        if (ActivePortableStyle.IsLiquidGlass) SchedulePortableContrast();
    }

    void UpdateLiquidButtonTemplates(DependencyObject visual)
    {
        if (visual is Button button && liquidButtons.TryGetValue(button, out var state))
            ApplyLiquidButtonTemplate(button, state.IsEvent);
        for (int index = 0; index < VisualTreeHelper.GetChildrenCount(visual); index++)
            UpdateLiquidButtonTemplates(VisualTreeHelper.GetChild(visual, index));
    }

    void UpdatePortableLiquidClip()
    {
        if (portableSurface is not { ActualWidth: > 0, ActualHeight: > 0 } surface) return;
        if (!ActivePortableStyle.IsLiquidGlass || SystemParameters.HighContrast)
        {
            surface.Clip = null;
            return;
        }
        double radius = ActivePortableStyle.LiquidSettings.CornerRadius;
        var clip = new RectangleGeometry(new Rect(surface.RenderSize), radius, radius);
        clip.Freeze();
        surface.Clip = clip;
    }

    void InvalidatePortableLiquidGeometry()
    {
        if (ActivePortableStyle.IsLiquidGlass)
        {
            ResetPortableLiquidFrame();
            UpdatePortableLiquidClip();
        }
        SchedulePortableContrast();
    }

    // Geometry, clock, content and input state can change paint without changing
    // the background's pixels. Never reuse an overlay from the previous visual.
    void InvalidatePortableLiquidSnapshot()
    {
        liquidVisualRevision++;
        cachedLiquidOverlay?.Dispose();
        cachedLiquidOverlay = null;
        cachedLiquidRevision = -1;
    }

    [DllImport("user32.dll", EntryPoint = "GetWindow")]
    static extern nint LiquidPreviousWindow(nint hwnd, uint command);
    [DllImport("user32.dll")]
    static extern bool IsWindowVisible(nint hwnd);
    [DllImport("user32.dll")]
    static extern bool IsIconic(nint hwnd);
    [DllImport("dwmapi.dll")]
    static extern int DwmGetWindowAttribute(nint hwnd, uint attribute, out int value, int size);

    // Do not inverse-composite a different application that occludes the widget.
    // This is a conservative rectangular mask for windows higher in z-order.
    static Rect[] LiquidOcclusions(Window window, Rect bounds)
    {
        var result = new List<Rect>();
        var hwnd = new WindowInteropHelper(window).Handle;
        if (hwnd == 0) return [];
        nint above = hwnd;
        for (int count = 0; count < 512 && (above = LiquidPreviousWindow(above, 3)) != 0; count++)
        {
            if (!IsWindowVisible(above) || IsIconic(above) ||
                DwmGetWindowAttribute(above, 14, out int cloaked, sizeof(int)) == 0 && cloaked != 0 ||
                !PortableWindowHitTest.TryGetBounds(above, out var rect) ||
                rect.Right <= rect.Left || rect.Bottom <= rect.Top) continue;
            var intersection = Rect.Intersect(bounds, new Rect(rect.Left, rect.Top,
                rect.Right - rect.Left, rect.Bottom - rect.Top));
            if (!intersection.IsEmpty && intersection.Width > 0 && intersection.Height > 0)
                result.Add(intersection);
        }
        return result.ToArray();
    }

    void ResetPortableLiquidFrame()
    {
        portableLiquidFrame = null;
        portableLiquidPlan = null;
        portableLiquidSettings = null;
        portableLiquidBrush = null;
        InvalidatePortableLiquidSnapshot();
        if (portableSurface != null && ActivePortableStyle.IsLiquidGlass)
            portableSurface.Background = SystemParameters.HighContrast ? SystemColors.WindowBrush : LiquidFallbackBrush;
    }

    void ApplyPortableLiquidFrame(Border surface, PortableLiquidGlassFrame? frame)
    {
        if (ReferenceEquals(portableLiquidFrame, frame) && portableLiquidBrush != null)
        {
            surface.Background = portableLiquidBrush;
            return;
        }
        portableLiquidFrame = frame;
        portableLiquidBrush = null;
        if (frame == null)
        {
            surface.Background = LiquidFallbackBrush;
            return;
        }
        var image = BitmapSource.Create(frame.Width, frame.Height, 96, 96, PixelFormats.Bgra32,
            null, frame.Pixels, frame.Width * 4);
        image.Freeze();
        portableLiquidBrush = new ImageBrush(image) { Stretch = Stretch.Fill, Opacity = PortableOverallOpacity };
        surface.Background = portableLiquidBrush;
    }

    static Color CompositeLiquid(Color raw, Color material, double materialOpacity)
    {
        double alpha = material.A / 255d * materialOpacity;
        byte Mix(byte under, byte over) => (byte)Math.Clamp(Math.Round(under * (1 - alpha) + over * alpha), 0, 255);
        return Color.FromRgb(Mix(raw.R, material.R), Mix(raw.G, material.G), Mix(raw.B, material.B));
    }

    // Separate the translucent card/control contribution above the old material.
    // Reapply it over the new glass instead of scoring against raw desktop pixels.
    static Color PredictLiquidGlyphSample(Color newBase, Color oldMaterial, double oldOpacity,
        (byte B, byte G, byte R, byte A) previous)
    {
        double glassAlpha = oldMaterial.A / 255d * oldOpacity;
        double totalAlpha = previous.A / 255d;
        double controlsAlpha = Math.Clamp((totalAlpha - glassAlpha) / Math.Max(.01, 1 - glassAlpha), 0, 1);
        double remaining = 1 - controlsAlpha;
        byte Channel(byte next, byte previousPremul, byte glass)
        {
            double control = Math.Clamp(previousPremul - glass * glassAlpha * remaining, 0, controlsAlpha * 255);
            return (byte)Math.Clamp(Math.Round(next * remaining + control), 0, 255);
        }
        return Color.FromRgb(Channel(newBase.R, previous.R, oldMaterial.R),
            Channel(newBase.G, previous.G, oldMaterial.G), Channel(newBase.B, previous.B, oldMaterial.B));
    }

    Rect LiquidHoverBounds() => portableHoverCue is { IsVisible: true, ActualWidth: > 0, ActualHeight: > 0 } cue
        ? ScreenBounds(cue) : Rect.Empty;

    async Task SamplePortableLiquidContrast(DispatcherTimer timer, long revision, long contrastBegin,
        bool urgent, List<PortableLabelSample> labels)
    {
        if (portableSurface is not { IsVisible: true, ActualWidth: > 0, ActualHeight: > 0 } surface ||
            portable is not { IsVisible: true } window || PresentationSource.FromVisual(surface) == null)
            return;
        var bounds = ScreenBounds(surface);
        if (bounds.Width < 1 || bounds.Height < 1 || !double.IsFinite(bounds.Width) ||
            !double.IsFinite(bounds.Height))
            return;
        var settings = ActivePortableStyle.LiquidSettings;
        var dpiSize = surface.RenderSize;
        if (portableLiquidPlan == null || portableLiquidPlan.ScreenBounds != bounds || portableLiquidSettings != settings)
        {
            ResetPortableLiquidFrame();
            portableLiquidPlan = new PortableLiquidGlass(bounds, dpiSize, settings);
            portableLiquidSettings = settings;
        }
        var plan = portableLiquidPlan;
        long visualRevision = liquidVisualRevision;
        var oldFrame = portableLiquidFrame;
        var oldOpacity = portableLiquidBrush?.Opacity ?? 1;
        var unlockBounds = portableUnlock is { IsVisible: true, Content: FrameworkElement unlock }
            ? ScreenBounds(unlock) : Rect.Empty;
        var hoverBounds = LiquidHoverBounds();
        var occlusions = readBackdrop == null ? LiquidOcclusions(window, bounds) : [];
        var samples = labels.Select(label => PortableSamplePoints(label, labels,
            portableNowLine is { IsVisible: true, ActualWidth: > 0, ActualHeight: > 0 } line
                ? [ScreenBounds(line)] : [])).ToArray();
        var locations = plan.SamplePoints.Concat(samples.SelectMany(group => group)
            .SelectMany(glyph => glyph.Points)).Distinct().ToArray();
        var sampler = readBackdrop ?? PortableBackdropSamples.ReadLiquid;
        bool synthetic = readBackdrop != null;
        portableSampling = true;
        LiquidOverlaySnapshot? snapshot = null;
        bool snapshotReusable = false;
        try
        {
            // Keep the currently displayed ink fixed while the snapshot and the real
            // desktop read are made. This avoids an animation changing the inverse.
            foreach (var label in labels)
                foreach (var glyph in label.Layout.Glyphs)
                {
                    Freeze(glyph.Fill, SolidColorBrush.ColorProperty);
                    Freeze(glyph.Outline, SolidColorBrush.ColorProperty);
                    Freeze(glyph.Outline, Brush.OpacityProperty);
                }
            if (cachedLiquidRevision == revision && hoverBounds.IsEmpty)
            {
                snapshot = cachedLiquidOverlay;
                cachedLiquidOverlay = null;
            }
            else
            {
                cachedLiquidOverlay?.Dispose();
                cachedLiquidOverlay = null;
            }
            snapshot ??= LiquidOverlaySnapshot.Capture(surface, bounds);
            if (!synthetic && snapshot == null)
            {
                ApplyPortableLiquidFrame(surface, null);
                timer.Interval = portableContrastCadence.AfterSample(false);
                return;
            }
            var overlay = snapshot;
            var (frame, colors, reconstructed) = await Task.Run(() =>
            {
                var colors = sampler(locations);
                Color? Raw(Pixel point)
                {
                    if (!colors.TryGetValue(point, out var color)) return null;
                    if (synthetic || !bounds.Contains(point.X + .5, point.Y + .5)) return color;
                    if ((!unlockBounds.IsEmpty && unlockBounds.Contains(point.X + .5, point.Y + .5)) ||
                        (!hoverBounds.IsEmpty && hoverBounds.Contains(point.X + .5, point.Y + .5))) return null;
                    foreach (var area in occlusions)
                        if (area.Contains(point.X + .5, point.Y + .5)) return null;
                    if (overlay != null && overlay.TryGet(point, out var ink) &&
                        PortableLiquidBackdropRecovery.TryRecover(color, ink.B, ink.G, ink.R, ink.A, out var recovered))
                        return recovered;
                    return null;
                }
                var recovered = new Color?[plan.SamplePoints.Count];
                for (int i = 0; i < recovered.Length; i++) recovered[i] = Raw(plan.SamplePoints[i]);
                var frame = plan.Render(recovered, oldFrame);
                // Each glyph sample uses the exact same capture and inverse, not a second screenshot.
                var reconstructed = new Dictionary<Pixel, Color>();
                foreach (var group in samples)
                    foreach (var glyph in group)
                        foreach (var point in glyph.Points)
                            if (!reconstructed.ContainsKey(point) && Raw(point) is Color raw)
                                reconstructed.Add(point, raw);
                return (frame, colors, reconstructed);
            });
            if (revision != portableContrastRevision || liquidVisualRevision != visualRevision || portableSurface != surface || !ActivePortableStyle.IsLiquidGlass ||
                SystemParameters.HighContrast || portableMoving || portableSessionLocked || !surface.IsVisible ||
                ScreenBounds(surface) != bounds || LiquidHoverBounds() != hoverBounds ||
                !synthetic && !LiquidOcclusions(window, bounds).AsSpan().SequenceEqual(occlusions)) return;

            // An occluded sample cannot describe a new desktop. Retain the last
            // valid frame for this geometry until the occlusion clears.
            if (frame == null && oldFrame != null && occlusions.Length > 0)
            {
                timer.Interval = portableContrastCadence.AfterSample(false);
                return;
            }
            bool changed = !ReferenceEquals(oldFrame, frame);
            bool paintChanged = changed;
            ApplyPortableLiquidFrame(surface, frame);
            var opacity = portableLiquidBrush?.Opacity ?? 1;
            var backdrop = new Color[PortableGlyphLayout.SamplesPerGlyph];
            for (int index = 0; index < labels.Count; index++)
            {
                var label = labels[index];
                if (label.Label.GlyphLayout != label.Layout || label.Label.NativeInk is not { } source) continue;
                bool insideWindow = surface.IsAncestorOf(label.Label);
                var glyphSamples = samples[index];
                foreach (var sample in glyphSamples) sample.Glyph.Contrast.BeginFrame();
                for (int glyphIndex = 0; glyphIndex < glyphSamples.Length; glyphIndex++)
                {
                    var (glyph, points) = glyphSamples[glyphIndex];
                    int count = 0;
                    foreach (var point in points)
                    {
                        if (!insideWindow || !bounds.Contains(point.X + .5, point.Y + .5))
                        {
                            // The unlock window is separate. Its button is already
                            // painted by WPF, so GDI reports the composited material.
                            if (colors.TryGetValue(point, out var shown)) backdrop[count++] = shown;
                            continue;
                        }
                        double u = (point.X + .5 - bounds.Left) / bounds.Width;
                        double v = (point.Y + .5 - bounds.Top) / bounds.Height;
                        Color? newBase = frame != null
                            ? CompositeLiquid(reconstructed.TryGetValue(point, out var exactRaw) ? exactRaw : frame.RawAt(u, v),
                                frame.MaterialAt(u, v), opacity)
                            : reconstructed.TryGetValue(point, out var raw)
                                ? CompositeLiquid(raw, LiquidFallbackColor, 1)
                                : null;
                        if (newBase == null) continue;
                        if (snapshot != null && snapshot.TryGet(point, out var prior))
                            newBase = PredictLiquidGlyphSample(newBase.Value,
                                oldFrame?.MaterialAt(u, v) ?? LiquidFallbackColor, oldOpacity, prior);
                        backdrop[count++] = newBase.Value;
                    }
                    PortableGlyphContrastHistory.NeighborState? Neighbor(int otherIndex)
                    {
                        if (otherIndex < 0 || otherIndex >= glyphSamples.Length) return null;
                        var other = glyphSamples[otherIndex].Glyph;
                        return AdjacentGlyphs(glyph, other) ? other.Contrast.PreviousFrame : null;
                    }
                    var (choice, backgroundChanged) = glyph.Contrast.Observe(backdrop.AsSpan(0, count), source.Color,
                        source.Opacity * label.Opacity, urgent, label.Label.PreserveSemanticHue, label.Label.IsSecondaryText,
                        Neighbor(glyphIndex - 1), Neighbor(glyphIndex + 1));
                    changed |= backgroundChanged;
                    paintChanged |= glyph.Fill.Color != choice.Ink ||
                        (choice.Outline is Color outline ? glyph.Outline.Opacity == 0 || glyph.Outline.Color != outline
                            : glyph.Outline.Opacity != 0);
                    // No independently animated foreground pixels can drift between
                    // inversion snapshots. Existing stability handles color transitions.
                    PaintPortableGlyph(glyph, choice, false);
                }
            }
            portableContrastUrgent = false;
            timer.Interval = portableContrastCadence.AfterSample(changed || urgent);
            snapshotReusable = !paintChanged && hoverBounds.IsEmpty && !portableHoverActive;
        }
        catch (Exception error)
        {
            if (revision == portableContrastRevision && portableSurface == surface && ActivePortableStyle.IsLiquidGlass)
                ApplyPortableLiquidFrame(surface, null);
            Data.WindowsDiagnostics.Record("windows_portable", "liquid_sample",
                System.Diagnostics.Stopwatch.GetElapsedTime(contrastBegin).TotalMilliseconds, 0, shell.Repository.Api, error);
            if (revision == portableContrastRevision)
                timer.Interval = portableContrastCadence.AfterSample(false);
        }
        finally
        {
            if (snapshotReusable && revision == portableContrastRevision && liquidVisualRevision == visualRevision && portableSurface == surface &&
                ActivePortableStyle.IsLiquidGlass)
            {
                cachedLiquidOverlay = snapshot;
                cachedLiquidRevision = revision;
            }
            else snapshot?.Dispose();
            portableSampling = false;
        }
        if (portableContrastSampleCount++ % 8 == 0)
            Data.WindowsDiagnostics.Record("windows_portable", "liquid_sample",
                System.Diagnostics.Stopwatch.GetElapsedTime(contrastBegin).TotalMilliseconds, api: shell.Repository.Api);
    }
}
