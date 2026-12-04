using System;
using System.Threading;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using AwesomeInterview.NativeDemo;

internal static class NoteImageViewportChecks
{
    internal static void Run(Action<bool, string> check)
    {
        Exception? failure = null;
        var worker = new Thread(() =>
        {
            try
            {
                var bitmap = BitmapSource.Create(1, 1, 96, 96, PixelFormats.Bgra32, null, new byte[4], 4);
                var viewport = new NoteImageViewport(new Size(1200, 800), bitmap);
                Layout(new Size(600, 400));
                check(viewport.Scale == .5 && viewport.ImageBounds == new Rect(0, 0, 600, 400),
                    "note preview opens fitted and centered");

                var anchor = new Point(430, 260);
                viewport.Zoom(1, anchor);
                var bounds = viewport.ImageBounds;
                check(Math.Abs((anchor.X - bounds.X) / viewport.Scale - 860) < .001 &&
                    Math.Abs((anchor.Y - bounds.Y) / viewport.Scale - 520) < .001,
                    "zoom holds the image pixel beneath the pointer");

                viewport.Pan(new Vector(-5000, 5000));
                bounds = viewport.ImageBounds;
                check(Math.Abs(bounds.Right - 600) < .001 && bounds.Y == 0, "panning stops at the image edges");

                viewport.Fit();
                var wheel = new MouseWheelEventArgs(Mouse.PrimaryDevice, Environment.TickCount, 120)
                    { RoutedEvent = Mouse.PreviewMouseWheelEvent };
                viewport.RaiseEvent(wheel);
                check(wheel.Handled && viewport.Scale > .5, "the preview consumes the wheel event to zoom");

                viewport.Zoom(-100, anchor);
                check(viewport.Scale == .5 && viewport.ImageBounds.X == 0 && viewport.ImageBounds.Y == 0,
                    "zooming out stops at fit and recenters the image");
                Layout(new Size(480, 480));
                check(viewport.Scale == .4 && viewport.ImageBounds == new Rect(0, 80, 480, 320),
                    "an image fitted to the preview stays centered when the window is resized");

                void Layout(Size size)
                {
                    viewport.Measure(size);
                    viewport.Arrange(new Rect(size));
                    viewport.UpdateLayout();
                }
            }
            catch (Exception error) { failure = error; }
        });
        worker.SetApartmentState(ApartmentState.STA);
        worker.Start();
        if (!worker.Join(TimeSpan.FromSeconds(10))) throw new TimeoutException("note viewport check timed out");
        if (failure != null) throw new InvalidOperationException("note viewport check failed", failure);
    }
}
