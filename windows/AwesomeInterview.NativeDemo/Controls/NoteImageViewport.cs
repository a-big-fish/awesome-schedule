using System;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace AwesomeInterview.NativeDemo;

internal sealed class NoteImageViewport : Canvas
{
    const double ZoomStep = 1.2;
    const double MaximumScale = 8;
    readonly Size pixels;
    readonly Image image;
    readonly TranslateTransform translation = new();
    Point offset;
    Point? dragPoint;

    internal double Scale { get; private set; }
    internal Rect ImageBounds => new(offset, new Size(pixels.Width * Scale, pixels.Height * Scale));
    internal event Action<double>? ScaleChanged;

    internal NoteImageViewport(Size pixels, BitmapSource preview)
    {
        this.pixels = pixels;
        Background = WorkspaceControls.Brush("#ECF0F5");
        ClipToBounds = true;
        Focusable = true;
        AutomationProperties.SetName(this, "备注图片预览");
        image = new Image { Source = preview, Stretch = Stretch.Fill, IsHitTestVisible = false, RenderTransform = translation };
        RenderOptions.SetBitmapScalingMode(image, BitmapScalingMode.HighQuality);
        Children.Add(image);
        SizeChanged += (_, e) => Resize(e.PreviousSize, e.NewSize);
    }

    internal void SetSource(BitmapSource source) => image.Source = source;

    double FitScale(Size viewport) => Math.Min(1, Math.Min(viewport.Width / pixels.Width, viewport.Height / pixels.Height));
    Point Center => new(ActualWidth / 2, ActualHeight / 2);

    internal void Fit() => Apply(FitScale(RenderSize), new Point());
    internal void ZoomIn() => Zoom(1, Center);
    internal void ZoomOut() => Zoom(-1, Center);

    internal void Zoom(double steps, Point anchor)
    {
        if (Scale <= 0)
            return;

        var next = Math.Clamp(Scale * Math.Pow(ZoomStep, steps), FitScale(RenderSize), MaximumScale);
        var ratio = next / Scale;
        Apply(next, anchor - (anchor - offset) * ratio);
    }

    internal void Pan(Vector delta) => Apply(Scale, offset + delta);

    void Resize(Size previous, Size current)
    {
        if (Scale <= FitScale(previous) + 0.00001)
        {
            Fit();
            return;
        }

        var oldCenter = new Point(previous.Width / 2, previous.Height / 2);
        var ratio = Math.Max(Scale, FitScale(current)) / Scale;
        Apply(Scale * ratio, Center - (oldCenter - offset) * ratio);
    }

    void Apply(double scale, Point position)
    {
        var scaleChanged = Scale != scale;
        Scale = scale;
        var width = pixels.Width * scale;
        var height = pixels.Height * scale;
        offset = new Point(ClampAxis(position.X, ActualWidth, width), ClampAxis(position.Y, ActualHeight, height));
        image.Width = width;
        image.Height = height;
        translation.X = offset.X;
        translation.Y = offset.Y;
        Cursor = width > ActualWidth || height > ActualHeight ? Cursors.SizeAll : Cursors.Arrow;
        if (scaleChanged) ScaleChanged?.Invoke(scale);
    }

    static double ClampAxis(double position, double viewport, double length) =>
        length <= viewport ? (viewport - length) / 2 : Math.Clamp(position, viewport - length, 0);

    protected override void OnPreviewMouseWheel(MouseWheelEventArgs e)
    {
        Zoom(e.Delta / 120.0, e.GetPosition(this));
        e.Handled = true;
    }

    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        Focus();
        if (Cursor != Cursors.SizeAll || !CaptureMouse())
            return;

        dragPoint = e.GetPosition(this);
        e.Handled = true;
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        if (dragPoint is not Point previous || !IsMouseCaptured)
            return;

        var current = e.GetPosition(this);
        Pan(current - previous);
        dragPoint = current;
    }

    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        if (IsMouseCaptured)
            ReleaseMouseCapture();
    }

    protected override void OnLostMouseCapture(MouseEventArgs e)
    {
        dragPoint = null;
        base.OnLostMouseCapture(e);
    }

    protected override void OnKeyDown(KeyEventArgs e)
    {
        const double step = 48;
        switch (e.Key)
        {
            case Key.Left: Pan(new Vector(step, 0)); break;
            case Key.Right: Pan(new Vector(-step, 0)); break;
            case Key.Up: Pan(new Vector(0, step)); break;
            case Key.Down: Pan(new Vector(0, -step)); break;
            default: base.OnKeyDown(e); return;
        }
        e.Handled = true;
    }
}
