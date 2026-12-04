using System.Threading;
using System.Windows;
using System.Windows.Controls;
using AwesomeInterview.NativeDemo;

internal static class ScheduleDialogLayoutChecks
{
    internal static void Run(Action<bool, string> check)
    {
        Exception? failure = null;
        var worker = new Thread(() =>
        {
            try
            {
                var summary = new Border { Height = 480, VerticalAlignment = VerticalAlignment.Top };
                var lastAction = new Button { Content = "关闭", Height = 34 };
                var actions = new StackPanel { VerticalAlignment = VerticalAlignment.Top };
                actions.Children.Add(new Border { Height = 320 });
                actions.Children.Add(lastAction);
                var layout = new ScheduleDialogLayout(summary, actions);

                Arrange(layout, new Size(1030, 640));
                var left = Bounds(summary, layout);
                var right = Bounds(actions, layout);
                check(left.Top == right.Top && left.Right < right.Left && left.Height == 480,
                    "schedule details show both columns at native size in the default window");
                check(Bounds(lastAction, layout).Bottom < 640,
                    "default schedule details show the last action without scrolling");

                Arrange(layout, new Size(605, 365));
                left = Bounds(summary, layout);
                right = Bounds(actions, layout);
                check(left.Top == right.Top && left.Right < right.Left && left.Height < 480 &&
                    left.Bottom <= 365 && right.Right <= 605 && Bounds(lastAction, layout).Bottom <= 365,
                    "resizing schedule details scales both columns and keeps the last action visible");

                var first = new Border { Height = 160 };
                var second = new Border { Height = 120 };
                var columns = new ScheduleEditorColumns(first, second, 704, 3, 2, 16);
                Arrange(columns, new Size(738, 350));
                check(Grid.GetColumn(second) == 2 && Grid.GetRow(second) == 0,
                    "schedule editor keeps two columns at a typical desktop width");
                Arrange(columns, new Size(590, 350));
                check(Grid.GetColumn(second) == 0 && Grid.GetRow(second) == 2,
                    "schedule editor fields reflow at a narrower window width");
            }
            catch (Exception error) { failure = error; }
        });
        worker.SetApartmentState(ApartmentState.STA);
        worker.Start();
        if (!worker.Join(TimeSpan.FromSeconds(10))) throw new TimeoutException("schedule dialog layout check timed out");
        if (failure != null) throw new InvalidOperationException("schedule dialog layout check failed", failure);
    }

    static void Arrange(FrameworkElement view, Size available)
    {
        view.Measure(available);
        view.Arrange(new Rect(available));
        view.UpdateLayout();
    }

    static Rect Bounds(FrameworkElement child, FrameworkElement ancestor) =>
        child.TransformToAncestor(ancestor).TransformBounds(new Rect(child.RenderSize));
}
