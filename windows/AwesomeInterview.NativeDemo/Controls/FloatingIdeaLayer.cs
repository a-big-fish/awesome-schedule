using System;
using System.Windows;
using System.Windows.Controls;

namespace AwesomeInterview.NativeDemo;

// The relative anchor keeps a dragged button inside the client area at every window size.
internal sealed class FloatingIdeaLayer : Panel
{
    const double Inset = 12;
    readonly FrameworkElement button;
    Point anchor = new(1, 1);

    internal FloatingIdeaLayer(FrameworkElement button)
    {
        this.button = button;
        Children.Add(button);
    }

    internal void MoveTo(Point topLeft)
    {
        var travel = Travel(RenderSize);
        anchor = new(
            travel.Width > 0 ? Math.Clamp((topLeft.X - Inset) / travel.Width, 0, 1) : anchor.X,
            travel.Height > 0 ? Math.Clamp((topLeft.Y - Inset) / travel.Height, 0, 1) : anchor.Y);
        InvalidateArrange();
    }

    protected override Size MeasureOverride(Size availableSize)
    {
        button.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
        return new Size();
    }

    protected override Size ArrangeOverride(Size finalSize)
    {
        var travel = Travel(finalSize);
        var edge = new Point(Math.Min(Inset, finalSize.Width / 2), Math.Min(Inset, finalSize.Height / 2));
        button.Arrange(new Rect(new Point(edge.X + anchor.X * travel.Width, edge.Y + anchor.Y * travel.Height),
            button.DesiredSize));
        return finalSize;
    }

    Size Travel(Size size) => new(Math.Max(0, size.Width - button.DesiredSize.Width - 2 * Inset),
        Math.Max(0, size.Height - button.DesiredSize.Height - 2 * Inset));
}
