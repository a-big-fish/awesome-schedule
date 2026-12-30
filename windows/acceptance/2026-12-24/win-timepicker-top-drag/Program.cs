using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;
using Path = System.IO.Path;

// Synthetic acceptance for the Windows time picker's top-of-work-area placement and the
// draggable start/end band handles. Every account, event and image is synthetic; the mock
// transport never contacts a server.
static class Program
{
    const BindingFlags All = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
    static readonly Assembly Demo = typeof(MainWindow).Assembly;
    static readonly Type PickerType = Demo.GetType("AwesomeInterview.NativeDemo.ScheduleTimePicker")!;
    static readonly Type ScheduleType = Demo.GetType("AwesomeInterview.NativeDemo.SchedulePages")!;
    static readonly Type IdeaBubbleType = Demo.GetType("AwesomeInterview.NativeDemo.IdeaBubble")!;
    static readonly Type UpdateType = Demo.GetType("AwesomeInterview.NativeDemo.UpdateCoordinator")!;
    static readonly Type RouteType = Demo.GetType("AwesomeInterview.NativeDemo.PageRoute")!;
    static int passed;

    [STAThread]
    static int Main(string[] args)
    {
        var output = Path.GetFullPath(args.Length > 0 ? args[0] : "acceptance-output");
        Directory.CreateDirectory(output);
        // Load the real App.xaml resources so buttons, combo boxes and the picker's local
        // styles render exactly as they do in the app.
        var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown, Resources = LoadAppResources() };
        var dispatcher = Dispatcher.CurrentDispatcher;
        SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext(dispatcher));
        var task = Run(output);
        var frame = new DispatcherFrame();
        task.ContinueWith(_ => dispatcher.BeginInvoke(new Action(() => frame.Continue = false)), TaskScheduler.Default);
        Dispatcher.PushFrame(frame);
        try
        {
            task.GetAwaiter().GetResult();
            Console.WriteLine($"Synthetic acceptance passed ({passed} checks); screenshots written to {output}");
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error);
            return 1;
        }
    }

    static async Task Run(string output)
    {
        var cacheDirectory = Directory.CreateTempSubdirectory("win-timepicker-top-drag-");
        try
        {
            var snapshot = BuildSnapshot();
            var transport = new Routing(async request =>
            {
                var path = request.RequestUri!.AbsolutePath;
                if (path.EndsWith("/session", StringComparison.Ordinal)) return Json(new SessionInfo("fixture", "csrf"));
                if (path.EndsWith("/snapshot", StringComparison.Ordinal)) return Json(snapshot);
                if (path.EndsWith("/calendar", StringComparison.Ordinal))
                    return Json(new CalendarState(1, "fixture", DateTimeOffset.UtcNow, snapshot.Events, new(), new(), snapshot.Profile!));
                await Task.Yield();
                return new HttpResponseMessage(HttpStatusCode.NoContent);
            });
            var cache = new AccountCache(cacheDirectory.FullName);
            await cache.SaveConnectionAsync(new SavedConnection("https://fixture.test/", "fixture", "fixture-session"));
            await cache.SaveSnapshotAsync("https://fixture.test/", snapshot);
            using var repository = new WorkspaceRepository(cache, address => new NativeApi(address, transport));
            await repository.RestoreAsync();
            if (repository.Current?.UserId != "fixture") throw new InvalidOperationException("synthetic repository did not connect");
            var profile = Activator.CreateInstance(
                Demo.GetType("AwesomeInterview.NativeDemo.WorkspaceProfile")!, All, null, new object[] { repository }, null)!;
            profile.GetType().GetMethod("UpdateFromRepository", All)!.Invoke(profile, null);
            var events = snapshot.Events;

            var host = new Window
            {
                ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = 1, Height = 1,
                Left = 0, Top = 0, ShowActivated = false,
                FontFamily = new FontFamily("Microsoft YaHei UI")
            };
            host.Show();

            Func<IReadOnlyList<EventData>> provider = () => events;
            var picker = Activator.CreateInstance(PickerType, All, null, new object[] { host, profile, provider }, null)!;

            // 1. Window placement: top of the work area, horizontally centred, inside the
            // work area, still resizable with the same default/minimum sizes.
            var view = CreateView(picker, "开始时间", new DateTime(2026, 12, 23, 14, 0, 0), false, "Asia/Shanghai", true, false, null);
            var window = ViewWindow(view);
            window.ShowActivated = false;
            window.Show();
            Flush();
            var workArea = SystemParameters.WorkArea;
            var placementType = Demo.GetType("AwesomeInterview.NativeDemo.NativeWindowPlacement")!;
            Console.WriteLine($"work area {workArea.Left:0},{workArea.Top:0} {workArea.Width:0}x{workArea.Height:0}; window {window.Left:0},{window.Top:0} {window.ActualWidth:0}x{window.ActualHeight:0}");
            Check(window.WindowStartupLocation == WindowStartupLocation.Manual, "picker window uses manual placement");
            Check(Math.Abs(window.Top - (workArea.Top + 8)) <= 1, "picker window top sits at the top of the work area");
            Check(window.Top >= workArea.Top && window.Top < workArea.Top + workArea.Height / 2,
                "picker window is not pushed off the top of the screen");
            double expectedLeft = workArea.Left + Math.Max(0, (workArea.Width - window.Width) / 2);
            Check(Math.Abs(window.Left - expectedLeft) <= 1, "picker window is horizontally centred in the work area");
            Check(window.Left >= workArea.Left && window.Left + window.Width <= workArea.Right + 1,
                "picker window stays inside the work area horizontally");
            Check(window.Top + window.Height <= workArea.Bottom + 1 || window.Height <= window.MinHeight,
                "picker window stays inside the work area vertically");
            Check(window.ResizeMode is ResizeMode.CanResize or ResizeMode.CanResizeWithGrip, "picker window stays resizable");
            Check(window.MinWidth >= 860 && window.MinHeight >= 560, "picker window keeps its minimum size");
            Check(window.Width >= Math.Min(1200, workArea.Width - 80), "picker window keeps its default width");
            Check(window.Height >= Math.Min(840, workArea.Height - 60), "picker window keeps its default height");
            SaveVisual((FrameworkElement)window.Content, Path.Combine(output, "01-picker-top.png"));

            // 2. Band handles: present, visible, 8-10px tall, vertical resize cursor, named,
            // tooltipped, above the transparent surface and the event blocks. The band body
            // itself is draggable and shows the start/end labels at its right corners.
            var timelineBlocks = (Canvas)Field(view, "timelineBlocks")!;
            var timelineSurface = (Border)Field(view, "timelineSurface")!;
            var timelineHost = (Border)Field(view, "timelineHost")!;
            var timelineGrid = (Grid)Field(view, "timelineGrid")!;
            var bandHandles = (Canvas)Field(view, "bandHandles")!;
            var topHandle = (Border)Field(view, "bandTopHandle")!;
            var bottomHandle = (Border)Field(view, "bandBottomHandle")!;
            var bandBorder = (Border)Field(view, "bandBorder")!;
            var bandStartLabel = (Border)Field(view, "bandStartLabel")!;
            var bandEndLabel = (Border)Field(view, "bandEndLabel")!;
            var bandStartLabelText = (TextBlock)Field(view, "bandStartLabelText")!;
            var bandEndLabelText = (TextBlock)Field(view, "bandEndLabelText")!;
            Check(topHandle != null && bottomHandle != null, "the selected band has a top and a bottom drag handle");
            Check(topHandle.IsHitTestVisible && bottomHandle.IsHitTestVisible, "band handles take pointer input");
            Check(topHandle.Cursor == Cursors.SizeNS && bottomHandle.Cursor == Cursors.SizeNS,
                "band handles show the vertical resize cursor");
            Check(topHandle.Height >= 8 && topHandle.Height <= 10 && bottomHandle.Height >= 8 && bottomHandle.Height <= 10,
                "band handles are 8-10px tall");
            Check(AutomationProperties.GetName(topHandle) == "拖动调整开始时间" &&
                  AutomationProperties.GetName(bottomHandle) == "拖动调整结束时间",
                "band handles have accessible names");
            Check(topHandle.ToolTip?.ToString() == "拖动调整开始时间" &&
                  bottomHandle.ToolTip?.ToString() == "拖动调整结束时间",
                "band handles explain what they drag");
            Check(bandHandles.Visibility == Visibility.Visible, "band handles are visible for a time pick");
            Check(bandBorder != null && bandBorder.IsHitTestVisible && bandBorder.Cursor == Cursors.SizeAll,
                "the blue band body takes pointer input and shows the move cursor");
            Check(ReferenceEquals(bandBorder.Parent, bandHandles) && !timelineBlocks.Children.Contains(bandBorder),
                "the selected band is rendered in the top band layer, not behind the event blocks");
            Check(bandHandles.Children.IndexOf(bandBorder) < bandHandles.Children.IndexOf(bandStartLabel) &&
                  bandHandles.Children.IndexOf(bandStartLabel) < bandHandles.Children.IndexOf(bandEndLabel) &&
                  bandHandles.Children.IndexOf(bandEndLabel) < bandHandles.Children.IndexOf(topHandle) &&
                  bandHandles.Children.IndexOf(topHandle) < bandHandles.Children.IndexOf(bottomHandle),
                "the selected band sits above the event blocks, with its labels above it and the handles on top");
            Check(bandStartLabel != null && bandEndLabel != null, "the band shows start and end time labels");
            Check(!bandStartLabel.IsHitTestVisible && !bandEndLabel.IsHitTestVisible,
                "band time labels never take pointer input");
            Check(bandStartLabelText.Text == "14:00" && bandEndLabelText.Text == "15:00",
                "band labels show the current band start and end");
            Check(ReferenceEquals(bandStartLabel.Parent, bandHandles) && ReferenceEquals(bandEndLabel.Parent, bandHandles),
                "band labels live in the band layer");
            double bandTop = Canvas.GetTop(bandBorder);
            double bandBottom = bandTop + bandBorder.ActualHeight;
            Check(Canvas.GetTop(bandStartLabel) >= bandTop - bandStartLabel.ActualHeight - 3 &&
                  Canvas.GetTop(bandStartLabel) <= bandTop + 3,
                "the start label sits at the top-right of the band");
            Check(Canvas.GetTop(bandEndLabel) >= bandBottom - bandEndLabel.ActualHeight - 3 &&
                  Canvas.GetTop(bandEndLabel) <= bandBottom + 3,
                "the end label sits at the bottom-right of the band");
            Check(Canvas.GetLeft(bandStartLabel) + bandStartLabel.ActualWidth >= bandHandles.ActualWidth - 6 &&
                  Canvas.GetLeft(bandEndLabel) + bandEndLabel.ActualWidth >= bandHandles.ActualWidth - 6,
                "the band labels are right-aligned inside the band");
            int surfaceIndex = timelineGrid.Children.IndexOf(timelineSurface);
            int blocksIndex = timelineGrid.Children.IndexOf(timelineBlocks);
            int handlesIndex = timelineGrid.Children.IndexOf(bandHandles);
            Check(handlesIndex > blocksIndex && blocksIndex > surfaceIndex,
                "band handles sit above the event blocks and the transparent surface");
            var topHit = Hit(window, topHandle, new Point(topHandle.ActualWidth / 2, topHandle.ActualHeight / 2));
            Check(ReferenceEquals(FindAncestor<Border>(topHit), topHandle), "the top band handle is the hit target under the pointer");
            var bottomHit = Hit(window, bottomHandle, new Point(bottomHandle.ActualWidth / 2, bottomHandle.ActualHeight / 2));
            Check(ReferenceEquals(FindAncestor<Border>(bottomHit), bottomHandle), "the bottom band handle is the hit target under the pointer");
            Check(!ReferenceEquals(topHit, timelineSurface) && !ReferenceEquals(bottomHit, timelineSurface),
                "band handles win over the transparent timeline surface");
            var bandHit = Hit(window, bandBorder, new Point(bandBorder.ActualWidth / 2, bandBorder.ActualHeight / 2));
            Check(ReferenceEquals(FindAncestor<Border>(bandHit), bandBorder),
                "the band body is the hit target under the pointer");
            Check(!ReferenceEquals(bandHit, timelineSurface),
                "the band body wins over the transparent timeline surface");
            SaveVisual(timelineHost, Path.Combine(output, "02-picker-band-handles.png"), scale: 2);

            // 3. Drag the top edge: the band start moves, the end stays, the start time box
            // and the summary follow, and the availability pill refreshes.
            var hours = (ComboBox)Field(view, "hours")!;
            var minutes = (ComboBox)Field(view, "minutes")!;
            string Time() => $"{hours.SelectedIndex:00}:{minutes.SelectedIndex:00}";
            double startHour = (double)Field(view, "timelineStartHour")!;
            double endHour = (double)Field(view, "timelineEndHour")!;
            double height = timelineBlocks.ActualHeight;
            double Y(double hour) => (hour - startHour) / (endHour - startHour) * height;
            DateTime WindowStart() => (DateTime)Field(view, "windowStart")!;
            DateTime WindowEnd() => (DateTime)Field(view, "windowEnd")!;
            Check(WindowStart() == new DateTime(2026, 12, 23, 14, 0, 0) && WindowEnd() == new DateTime(2026, 12, 23, 15, 0, 0),
                "the start picker opens with a one-hour band");
            Check(Time() == "14:00", "the start picker opens with the start time in the time boxes");
            SetField(view, "bandDragTop", true);
            Call(view, "UpdateBandFromPointer", Y(13.0));
            Flush();
            Check(WindowStart() == new DateTime(2026, 12, 23, 13, 0, 0) && WindowEnd() == new DateTime(2026, 12, 23, 15, 0, 0),
                "dragging the top edge moves the band start");
            Check(Time() == "13:00", "dragging the top edge updates the start time boxes");
            Check(bandStartLabelText.Text == "13:00" && bandEndLabelText.Text == "15:00",
                "dragging the top edge updates the band labels live");
            Check(((TextBlock)Field(view, "selectionSummary")!).Text.Contains("13:00–15:00", StringComparison.Ordinal),
                "dragging the top edge updates the selection summary");
            Check(((TextBlock)Field(view, "availabilityText")!).Text == "所选时段空闲" ||
                  ((TextBlock)Field(view, "availabilityText")!).Text.StartsWith("与 ", StringComparison.Ordinal),
                "dragging the top edge refreshes the availability pill");
            var bandAfterTop = (Border)Field(view, "bandBorder")!;
            Check(Math.Abs(Canvas.GetTop(bandAfterTop) - Y(13.0)) <= 1, "the blue band follows the dragged top edge");
            Check(Math.Abs(Canvas.GetTop(topHandle) - (Y(13.0) - 4)) <= 1, "the top handle follows the dragged top edge");
            SaveVisual((FrameworkElement)window.Content, Path.Combine(output, "03-picker-drag-top.png"));

            // 4. A dragged band survives the availability/timeline rebuilds.
            Call(view, "RefreshAvailability");
            Flush();
            Check(WindowStart() == new DateTime(2026, 12, 23, 13, 0, 0) && WindowEnd() == new DateTime(2026, 12, 23, 15, 0, 0),
                "a dragged band survives an availability/timeline rebuild");
            Check(Field(view, "bandStart") != null && Field(view, "bandEnd") != null,
                "the dragged band is kept as state");

            // 5. Drag the bottom edge: the end moves, the start stays, the start picker's
            // time boxes stay on the start, and the summary follows.
            SetField(view, "bandDragTop", false);
            Call(view, "UpdateBandFromPointer", Y(16.0));
            Flush();
            Check(WindowStart() == new DateTime(2026, 12, 23, 13, 0, 0) && WindowEnd() == new DateTime(2026, 12, 23, 16, 0, 0),
                "dragging the bottom edge moves the band end");
            Check(Time() == "13:00", "dragging the bottom edge keeps the start picker's time boxes on the start");
            Check(bandStartLabelText.Text == "13:00" && bandEndLabelText.Text == "16:00",
                "dragging the bottom edge updates the band labels live");
            Check(((TextBlock)Field(view, "selectionSummary")!).Text.Contains("13:00–16:00", StringComparison.Ordinal),
                "dragging the bottom edge updates the selection summary");
            SaveVisual((FrameworkElement)window.Content, Path.Combine(output, "04-picker-drag-bottom.png"));

            // 6. Five-minute snap and the fifteen-minute minimum band.
            SetField(view, "bandDragTop", true);
            Call(view, "UpdateBandFromPointer", Y(13.0 + 7.0 / 60.0));
            Flush();
            Check(WindowStart() == new DateTime(2026, 12, 23, 13, 5, 0), "a dragged edge snaps to five minutes");
            SetField(view, "bandDragTop", true);
            Call(view, "UpdateBandFromPointer", Y(16.5));
            Flush();
            Check(WindowStart() == new DateTime(2026, 12, 23, 15, 45, 0) && WindowEnd() == new DateTime(2026, 12, 23, 16, 0, 0),
                "dragging the top edge past the end keeps a fifteen-minute band");
            SaveVisual((FrameworkElement)window.Content, Path.Combine(output, "05-picker-min-band.png"));

            // 7. Timeline bounds: the moved edge stops at the visible timeline range.
            SetField(view, "bandDragTop", true);
            Call(view, "UpdateBandFromPointer", Y(7.0));
            Flush();
            Check(WindowStart() == new DateTime(2026, 12, 23, 8, 0, 0), "the top edge stops at the timeline start");
            SetField(view, "bandDragTop", false);
            Call(view, "UpdateBandFromPointer", Y(19.0));
            Flush();
            Check(WindowEnd() == new DateTime(2026, 12, 23, 18, 0, 0), "the bottom edge stops at the timeline end");

            // 8. Confirm returns the dragged band and keeps the start picker's value.
            var choice = (ScheduleTimeChoice?)Call(view, "Confirm");
            Check(choice?.RangeStart == new DateTime(2026, 12, 23, 8, 0, 0) &&
                  choice?.RangeEnd == new DateTime(2026, 12, 23, 18, 0, 0),
                "confirm returns the dragged band's start and end");
            Check(choice?.Value == new DateTime(2026, 12, 23, 8, 0, 0) && choice?.DateOnly == false,
                "confirm keeps the start picker's value on the band start");

            // 8b. Dragging the band body moves the whole band, preserves its duration and
            // keeps the start/end labels live.
            var bodyView = CreateView(picker, "开始时间", new DateTime(2026, 12, 23, 14, 0, 0), false, "Asia/Shanghai", true, false, null);
            var bodyWindow = ViewWindow(bodyView);
            bodyWindow.ShowActivated = false;
            bodyWindow.Show();
            Flush();
            var bodyBlocks = (Canvas)Field(bodyView, "timelineBlocks")!;
            var bodyBand = (Border)Field(bodyView, "bandBorder")!;
            var bodyStartLabel = (Border)Field(bodyView, "bandStartLabel")!;
            var bodyEndLabel = (Border)Field(bodyView, "bandEndLabel")!;
            var bodyStartText = (TextBlock)Field(bodyView, "bandStartLabelText")!;
            var bodyEndText = (TextBlock)Field(bodyView, "bandEndLabelText")!;
            double bodyStartHour = (double)Field(bodyView, "timelineStartHour")!;
            double bodyEndHour = (double)Field(bodyView, "timelineEndHour")!;
            double bodyHeight = bodyBlocks.ActualHeight;
            double BodyY(double hour) => (hour - bodyStartHour) / (bodyEndHour - bodyStartHour) * bodyHeight;
            Check((DateTime)Field(bodyView, "windowStart")! == new DateTime(2026, 12, 23, 14, 0, 0) &&
                  (DateTime)Field(bodyView, "windowEnd")! == new DateTime(2026, 12, 23, 15, 0, 0),
                "the body drag view opens with a one-hour band");
            // Grab the band 20 minutes below its start and move the pointer to 15:20: the
            // band moves to 15:00-16:00 and keeps its one-hour duration.
            SetField(bodyView, "bandDragOffset", TimeSpan.FromMinutes(20));
            Call(bodyView, "UpdateBandFromBodyPointer", BodyY(15.0 + 20.0 / 60.0));
            Flush();
            Check((DateTime)Field(bodyView, "windowStart")! == new DateTime(2026, 12, 23, 15, 0, 0) &&
                  (DateTime)Field(bodyView, "windowEnd")! == new DateTime(2026, 12, 23, 16, 0, 0),
                "dragging the band body moves the whole band and preserves its duration");
            Check(bodyStartText.Text == "15:00" && bodyEndText.Text == "16:00",
                "the band labels follow the moved band live");
            Check(((TextBlock)Field(bodyView, "selectionSummary")!).Text.Contains("15:00–16:00", StringComparison.Ordinal),
                "the selection summary follows the moved band");
            Check(Math.Abs(Canvas.GetTop(bodyBand) - BodyY(15.0)) <= 1, "the blue band follows the body drag");
            double bodyBandTop = Canvas.GetTop(bodyBand);
            double bodyBandBottom = bodyBandTop + bodyBand.ActualHeight;
            Check(Canvas.GetTop(bodyStartLabel) >= bodyBandTop - bodyStartLabel.ActualHeight - 3 &&
                  Canvas.GetTop(bodyStartLabel) <= bodyBandTop + 3,
                "the start label stays at the top-right of the moved band");
            Check(Canvas.GetTop(bodyEndLabel) >= bodyBandBottom - bodyEndLabel.ActualHeight - 3 &&
                  Canvas.GetTop(bodyEndLabel) <= bodyBandBottom + 3,
                "the end label stays at the bottom-right of the moved band");
            // Clamp: dragging the body past the timeline end keeps the band inside the range.
            SetField(bodyView, "bandDragOffset", TimeSpan.FromMinutes(20));
            Call(bodyView, "UpdateBandFromBodyPointer", BodyY(23.0));
            Flush();
            Check((DateTime)Field(bodyView, "windowStart")! == new DateTime(2026, 12, 23, 17, 0, 0) &&
                  (DateTime)Field(bodyView, "windowEnd")! == new DateTime(2026, 12, 23, 18, 0, 0),
                "dragging the band body past the timeline end clamps the band to the range");
            Check(bodyStartText.Text == "17:00" && bodyEndText.Text == "18:00",
                "the band labels follow the clamped band");
            SaveVisual((FrameworkElement)bodyWindow.Content, Path.Combine(output, "08-picker-body-drag.png"));
            bodyWindow.Close();

            // 9. End picker: the time boxes follow the end edge, the top edge still moves the
            // start, and confirm returns both edges.
            var endView = CreateView(picker, "结束时间", new DateTime(2026, 12, 23, 14, 0, 0), true, "Asia/Shanghai", true, false, null);
            var endWindow = ViewWindow(endView);
            endWindow.ShowActivated = false;
            endWindow.Show();
            Flush();
            var endBlocks = (Canvas)Field(endView, "timelineBlocks")!;
            var endHours = (ComboBox)Field(endView, "hours")!;
            var endMinutes = (ComboBox)Field(endView, "minutes")!;
            string EndTime() => $"{endHours.SelectedIndex:00}:{endMinutes.SelectedIndex:00}";
            Check(EndTime() == "14:00", "the end picker opens with the end time in the time boxes");
            Check((DateTime)Field(endView, "windowStart")! == new DateTime(2026, 12, 23, 13, 0, 0) &&
                  (DateTime)Field(endView, "windowEnd")! == new DateTime(2026, 12, 23, 14, 0, 0),
                "the end picker opens with the hour before the end");
            double endStartHour = (double)Field(endView, "timelineStartHour")!;
            double endEndHour = (double)Field(endView, "timelineEndHour")!;
            double endHeight = endBlocks.ActualHeight;
            double EndY(double hour) => (hour - endStartHour) / (endEndHour - endStartHour) * endHeight;
            SetField(endView, "bandDragTop", true);
            Call(endView, "UpdateBandFromPointer", EndY(12.0));
            Flush();
            Check((DateTime)Field(endView, "windowStart")! == new DateTime(2026, 12, 23, 12, 0, 0) &&
                  (DateTime)Field(endView, "windowEnd")! == new DateTime(2026, 12, 23, 14, 0, 0),
                "dragging the end picker's top edge moves the band start");
            Check(EndTime() == "14:00", "dragging the end picker's top edge keeps the time boxes on the end");
            SetField(endView, "bandDragTop", false);
            Call(endView, "UpdateBandFromPointer", EndY(16.0));
            Flush();
            Check((DateTime)Field(endView, "windowStart")! == new DateTime(2026, 12, 23, 12, 0, 0) &&
                  (DateTime)Field(endView, "windowEnd")! == new DateTime(2026, 12, 23, 16, 0, 0),
                "dragging the end picker's bottom edge moves the band end");
            Check(EndTime() == "16:00", "dragging the end picker's bottom edge updates the end time boxes");
            var endChoice = (ScheduleTimeChoice?)Call(endView, "Confirm");
            Check(endChoice?.RangeStart == new DateTime(2026, 12, 23, 12, 0, 0) &&
                  endChoice?.RangeEnd == new DateTime(2026, 12, 23, 16, 0, 0),
                "the end picker returns the dragged band");
            Check(endChoice?.Value == new DateTime(2026, 12, 23, 16, 0, 0),
                "the end picker keeps its value on the band end");
            SaveVisual((FrameworkElement)endWindow.Content, Path.Combine(output, "06-picker-end-drag.png"));
            endWindow.Close();

            // 10. Date-only mode keeps the old contract and hides the handles.
            var dateOnlyView = CreateView(picker, "开始时间", new DateTime(2026, 12, 23, 8, 0, 0), false, "Asia/Shanghai", false, false, null);
            var dateOnlyWindow = ViewWindow(dateOnlyView);
            dateOnlyWindow.ShowActivated = false;
            dateOnlyWindow.Show();
            Flush();
            Check(((Canvas)Field(dateOnlyView, "bandHandles")!).Visibility == Visibility.Collapsed,
                "date-only mode hides the band handles");
            var dateOnlyChoice = (ScheduleTimeChoice?)Call(dateOnlyView, "Confirm");
            Check(dateOnlyChoice?.DateOnly == true && dateOnlyChoice?.RangeStart == null && dateOnlyChoice?.RangeEnd == null,
                "date-only mode keeps the old contract without a range");
            dateOnlyWindow.Close();

            // 11. Repeat task: the band drags on the fixed series date.
            var repeatView = CreateView(picker, "开始时间", new DateTime(2026, 12, 23, 9, 30, 0), false, "Asia/Shanghai", true, true, new DateTime(2026, 12, 23));
            var repeatWindow = ViewWindow(repeatView);
            repeatWindow.ShowActivated = false;
            repeatWindow.Show();
            Flush();
            var repeatBlocks = (Canvas)Field(repeatView, "timelineBlocks")!;
            double repeatStartHour = (double)Field(repeatView, "timelineStartHour")!;
            double repeatEndHour = (double)Field(repeatView, "timelineEndHour")!;
            double repeatHeight = repeatBlocks.ActualHeight;
            double RepeatY(double hour) => (hour - repeatStartHour) / (repeatEndHour - repeatStartHour) * repeatHeight;
            SetField(repeatView, "bandDragTop", false);
            Call(repeatView, "UpdateBandFromPointer", RepeatY(11.0));
            Flush();
            var repeatChoice = (ScheduleTimeChoice?)Call(repeatView, "Confirm");
            Check(repeatChoice?.RangeStart == new DateTime(2026, 12, 23, 9, 30, 0) &&
                  repeatChoice?.RangeEnd == new DateTime(2026, 12, 23, 11, 0, 0),
                "a repeat task drags its band on the fixed series date");
            repeatWindow.Close();

            // 12. ShowDialog still blocks, returns the dragged band and closes on confirm.
            var modalView = CreateView(picker, "开始时间", new DateTime(2026, 12, 23, 14, 0, 0), false, "Asia/Shanghai", true, false, null);
            var modalWindow = ViewWindow(modalView);
            var timer = new DispatcherTimer(DispatcherPriority.ApplicationIdle) { Interval = TimeSpan.FromMilliseconds(80) };
            timer.Tick += (_, _) =>
            {
                timer.Stop();
                SetField(modalView, "bandDragTop", true);
                var blocks = (Canvas)Field(modalView, "timelineBlocks")!;
                double sh = (double)Field(modalView, "timelineStartHour")!;
                double eh = (double)Field(modalView, "timelineEndHour")!;
                double h = blocks.ActualHeight;
                Call(modalView, "UpdateBandFromPointer", (13.0 - sh) / (eh - sh) * h);
                Call(modalView, "Confirm");
            };
            timer.Start();
            var modalChoice = (ScheduleTimeChoice?)Call(modalView, "ShowDialog", host);
            Check(modalChoice?.RangeStart == new DateTime(2026, 12, 23, 13, 0, 0) &&
                  modalChoice?.RangeEnd == new DateTime(2026, 12, 23, 15, 0, 0),
                "ShowDialog returns the dragged band and closes on confirm");
            Check(Math.Abs(modalWindow.Top - (workArea.Top + 8)) <= 1,
                "the modal picker also opens at the top of the work area");

            // 12b. Dual-screen: the picker is created by the main window but shown for an
            // editor dialog on another monitor. It must open on the dialog's monitor, not
            // on the main window's primary monitor.
            if (SystemParameters.VirtualScreenWidth > SystemParameters.PrimaryScreenWidth + 100)
            {
                double secondaryLeft = SystemParameters.VirtualScreenLeft < 0
                    ? SystemParameters.VirtualScreenLeft + 100
                    : SystemParameters.PrimaryScreenWidth + 100;
                double secondaryTop = SystemParameters.VirtualScreenTop < 0
                    ? SystemParameters.VirtualScreenTop + 100 : 100;
                var secondaryHost = new Window
                {
                    ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = 1, Height = 1,
                    Left = secondaryLeft, Top = secondaryTop, ShowActivated = false,
                    FontFamily = new FontFamily("Microsoft YaHei UI")
                };
                secondaryHost.Show();
                Flush();
                var secondaryWork = placementType.GetMethod("WorkAreaForWindow", All)!.Invoke(null, new object[] { secondaryHost });
                var secondaryDpi = (double)placementType.GetMethod("DpiScaleForWindow", All)!.Invoke(null, new object[] { secondaryHost })!;
                var workType = secondaryWork!.GetType();
                int workLeft = (int)workType.GetProperty("Left", All)!.GetValue(secondaryWork)!;
                int workTop = (int)workType.GetProperty("Top", All)!.GetValue(secondaryWork)!;
                int workRight = (int)workType.GetProperty("Right", All)!.GetValue(secondaryWork)!;
                int workBottom = (int)workType.GetProperty("Bottom", All)!.GetValue(secondaryWork)!;
                var dualView = CreateView(picker, "开始时间", new DateTime(2026, 12, 23, 14, 0, 0), false, "Asia/Shanghai", true, false, null);
                var dualWindow = ViewWindow(dualView);
                NativeRect dualRect = default;
                var dualTimer = new DispatcherTimer(DispatcherPriority.ApplicationIdle) { Interval = TimeSpan.FromMilliseconds(80) };
                dualTimer.Tick += (_, _) =>
                {
                    dualTimer.Stop();
                    GetWindowRect(new WindowInteropHelper(dualWindow).Handle, out dualRect);
                    Call(dualView, "Confirm");
                };
                dualTimer.Start();
                var dualChoice = (ScheduleTimeChoice?)Call(dualView, "ShowDialog", secondaryHost);
                Check(dualChoice != null, "the dual-screen picker still returns its choice");
                Check(dualRect.Right > dualRect.Left && dualRect.Bottom > dualRect.Top,
                    "the dual-screen picker has a real window rectangle");
                Check(dualRect.Left >= workLeft && dualRect.Right <= workRight &&
                      dualRect.Top >= workTop && dualRect.Bottom <= workBottom,
                    "the picker opens inside the editor dialog's monitor work area");
                Check(Math.Abs(dualRect.Top - (workTop + (int)Math.Round(8 * secondaryDpi))) <= 1,
                    "the picker is anchored to the top of the editor dialog's monitor");
                int dualWidth = dualRect.Right - dualRect.Left;
                Check(Math.Abs(dualRect.Left - (workLeft + Math.Max(0, (workRight - workLeft - dualWidth) / 2))) <= 1,
                    "the picker is horizontally centred on the editor dialog's monitor");
                secondaryHost.Close();
            }

            // 13. Schedule editor: the production range helper writes both fields, keeps a
            // repeat task on the series start day and leaves the fields alone without a range.
            var dialogShell = CreateShell(repository);
            var dialogSchedule = Activator.CreateInstance(ScheduleType, All, null, new object[] { dialogShell, profile, picker }, null)!;
            SetField(dialogSchedule, "selected", new DateTime(2026, 12, 23));
            var editorDialog = CreateEditorDialog(host, 1140);
            ScheduleType.GetMethod("ShowEditorForm", All)!.Invoke(dialogSchedule,
                new object?[] { null, null, "personal", editorDialog, null, null, null });
            editorDialog.ShowActivated = false;
            editorDialog.Show();
            Flush();
            var editorContent = (FrameworkElement)editorDialog.Content;
            var startBox = Descendants<TextBox>(editorContent).First(t => AutomationProperties.GetName(t) == "开始时间");
            var endBox = Descendants<TextBox>(editorContent).First(t => AutomationProperties.GetName(t) == "结束时间");
            var applyRange = ScheduleType.GetMethod("ApplyTimeRange", All)!;
            var applied = (bool)applyRange.Invoke(null, new object[] { startBox, endBox, modalChoice!.Value, false, new DateTime(2026, 12, 23) })!;
            Check(applied && startBox.Text == "2026-12-23 13:00" && endBox.Text == "2026-12-23 15:00",
                "the editor writes both start and end from the dragged band");
            Flush();
            SaveVisual(editorContent, Path.Combine(output, "07-editor-range.png"));
            var repeatApplied = (bool)applyRange.Invoke(null, new object[] { startBox, endBox, modalChoice!.Value, true, new DateTime(2026, 12, 21) })!;
            Check(repeatApplied && startBox.Text == "2026-12-21 13:00" && endBox.Text == "2026-12-21 15:00",
                "the editor keeps a repeat task's band on the series start day");
            var noRange = new ScheduleTimeChoice(new DateTime(2026, 12, 23, 14, 0, 0), false);
            var ignored = (bool)applyRange.Invoke(null, new object[] { startBox, endBox, noRange, false, new DateTime(2026, 12, 23) })!;
            Check(!ignored && startBox.Text == "2026-12-21 13:00" && endBox.Text == "2026-12-21 15:00",
                "a choice without a range leaves the editor fields untouched");
            Check(CloseDirtyEditor(editorDialog), "the unsaved editor confirmation was accepted by the test");

            // 14. Editing an existing event: the same range helper writes both fields.
            var existingEvent = events.First(e => e.Id == "meeting");
            var editDialog = CreateEditorDialog(host, 1140);
            ScheduleType.GetMethod("ShowEditorForm", All)!.Invoke(dialogSchedule,
                new object?[] { existingEvent, null, "personal", editDialog, null, null, null });
            editDialog.ShowActivated = false;
            editDialog.Show();
            Flush();
            var editContent = (FrameworkElement)editDialog.Content;
            var editStart = Descendants<TextBox>(editContent).First(t => AutomationProperties.GetName(t) == "开始时间");
            var editEnd = Descendants<TextBox>(editContent).First(t => AutomationProperties.GetName(t) == "结束时间");
            Check(editStart.Text == "2026-12-23 14:00" && editEnd.Text == "2026-12-23 15:30",
                "editing an existing event starts from its current start and end");
            var editApplied = (bool)applyRange.Invoke(null, new object[] { editStart, editEnd, modalChoice!.Value, false, new DateTime(2026, 12, 23) })!;
            Check(editApplied && editStart.Text == "2026-12-23 13:00" && editEnd.Text == "2026-12-23 15:00",
                "editing an existing event writes both fields from the dragged band");
            Check(CloseDirtyEditor(editDialog), "the existing-event editor confirmation was accepted by the test");

            window.Close();
            host.Close();
        }
        finally
        {
            for (int attempt = 0; attempt < 5; attempt++)
            {
                try { Directory.Delete(cacheDirectory.FullName, true); break; }
                catch (IOException) { Thread.Sleep(100); }
            }
        }
    }

    static Snapshot BuildSnapshot()
    {
        EventData Event(string id, string title, string start, string end) => new()
        {
            Id = id, OwnerId = "fixture", Type = "personal", Title = title,
            StartAt = DateTimeOffset.Parse(start, CultureInfo.InvariantCulture),
            EndAt = DateTimeOffset.Parse(end, CultureInfo.InvariantCulture),
            Timezone = "Asia/Shanghai", RepeatWeekdays = new(), RepeatCompletions = new(),
            ReminderOffsetsMinutes = new()
        };
        return new Snapshot
        {
            SchemaVersion = 1, UserId = "fixture", ServerTime = DateTimeOffset.UtcNow,
            Events = new()
            {
                Event("standup", "合成站会", "2026-12-23T08:30:00+08:00", "2026-12-23T09:00:00+08:00"),
                Event("morning", "合成晨会", "2026-12-23T09:00:00+08:00", "2026-12-23T10:00:00+08:00"),
                Event("sync", "合成同步", "2026-12-23T11:00:00+08:00", "2026-12-23T11:30:00+08:00"),
                Event("lunch", "合成午餐会", "2026-12-23T13:00:00+08:00", "2026-12-23T13:30:00+08:00"),
                Event("meeting", "合成评审", "2026-12-23T14:00:00+08:00", "2026-12-23T15:30:00+08:00"),
                Event("call", "合成电话", "2026-12-23T14:30:00+08:00", "2026-12-23T15:00:00+08:00"),
                Event("review", "合成复盘", "2026-12-23T16:00:00+08:00", "2026-12-23T17:00:00+08:00"),
                Event("tomorrow", "合成明日面试", "2026-12-24T10:00:00+08:00", "2026-12-24T11:00:00+08:00")
            },
            Experiences = new(), Todos = new(),
            Profile = new ProfileData("fixture", "合成用户", "fixture@example.test", "08:00", "18:00")
        };
    }

    static MainWindow CreateShell(WorkspaceRepository repository)
    {
        var shell = (MainWindow)RuntimeHelpers.GetUninitializedObject(typeof(MainWindow));
        typeof(DispatcherObject).GetFields(All).FirstOrDefault(field => field.FieldType == typeof(Dispatcher))
            ?.SetValue(shell, Dispatcher.CurrentDispatcher);
        SetField(shell, "<Repository>k__BackingField", repository);
        SetField(shell, "<Viewport>k__BackingField", new ScrollViewer
        {
            VerticalScrollBarVisibility = ScrollBarVisibility.Hidden,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, CanContentScroll = false
        });
        SetField(shell, "<Status>k__BackingField", new TextBlock());
        SetField(shell, "<Route>k__BackingField", Enum.Parse(RouteType, "Today"));
        SetField(shell, "<FormDirty>k__BackingField", false);
        SetField(shell, "heading", new TextBlock());
        SetField(shell, "subtitle", new TextBlock());
        SetField(shell, "pageActions", new ContentControl());
        SetField(shell, "nav", new List<Button>());
        SetField(shell, "EventPanel", new Border());
        SetField(shell, "ideaBubble", Activator.CreateInstance(IdeaBubbleType, All, null,
            new object[] { (Action)(() => { }), (Action<IdeaData>)(_ => { }), (Action<IdeaData>)(_ => { }), (Action)(() => { }) }, null));
        SetField(shell, "<Updates>k__BackingField", RuntimeHelpers.GetUninitializedObject(UpdateType));
        return shell;
    }

    static Window CreateEditorDialog(Window owner, double width) => new()
    {
        Title = "编辑日程", Owner = owner, Width = width, Height = double.NaN, MinWidth = 640, MinHeight = 450,
        MaxHeight = SystemParameters.WorkArea.Height - 40, SizeToContent = SizeToContent.Height,
        FontFamily = new FontFamily("Microsoft YaHei UI"), Background = Brush("#F6F8FC"),
        WindowStartupLocation = WindowStartupLocation.CenterOwner, ShowInTaskbar = false, UseLayoutRounding = true
    };

    static object CreateView(object picker, string caption, DateTime initial, bool end, string timezone,
        bool precise, bool timeOnly, DateTime? fixedDate) =>
        PickerType.GetMethod("CreateView", All)!.Invoke(picker,
            new object?[] { caption, initial, end, timezone, precise, timeOnly, fixedDate })!;

    static Window ViewWindow(object view) => (Window)view.GetType().GetProperty("Window", All)!.GetValue(view)!;

    static object? Field(object target, string name) => target.GetType().GetField(name, All)!.GetValue(target);

    static void SetField(object target, string name, object? value) =>
        target.GetType().GetField(name, All)!.SetValue(target, value);

    static object? Call(object target, string name, params object?[] args) =>
        target.GetType().GetMethod(name, All)!.Invoke(target, args);

    static DependencyObject? Hit(Window window, FrameworkElement element, Point local) =>
        window.InputHitTest(element.TranslatePoint(local, window)) as DependencyObject;

    static T? FindAncestor<T>(DependencyObject? node) where T : DependencyObject
    {
        for (; node != null; node = VisualTreeHelper.GetParent(node))
            if (node is T match) return match;
        return null;
    }

    static T[] Descendants<T>(DependencyObject root) where T : DependencyObject
    {
        var found = new List<T>();
        Walk(root, found);
        return found.ToArray();
    }

    static void Walk<T>(DependencyObject node, List<T> found) where T : DependencyObject
    {
        int count = VisualTreeHelper.GetChildrenCount(node);
        for (int index = 0; index < count; index++)
        {
            var child = VisualTreeHelper.GetChild(node, index);
            if (child is T match) found.Add(match);
            Walk(child, found);
        }
    }

    static void Check(bool condition, string name)
    {
        if (!condition) throw new InvalidOperationException(name);
        Console.WriteLine("PASS " + name);
        passed++;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct NativeRect
    {
        public int Left, Top, Right, Bottom;
    }

    [DllImport("user32.dll")]
    static extern bool GetWindowRect(nint hWnd, out NativeRect rect);

    static void Flush()
    {
        var frame = new DispatcherFrame();
        var timer = new DispatcherTimer(DispatcherPriority.ApplicationIdle) { Interval = TimeSpan.FromMilliseconds(40) };
        timer.Tick += (_, _) => { timer.Stop(); frame.Continue = false; };
        timer.Start();
        Dispatcher.PushFrame(frame);
    }

    // The editor is intentionally dirty after ApplyTimeRange. Closing it opens the real
    // "未保存的日程" confirmation; accept that dialog from the test instead of leaving the
    // modal loop waiting for a manual click.
    static bool CloseDirtyEditor(Window editor)
    {
        bool confirmed = false;
        var timer = new DispatcherTimer(DispatcherPriority.ApplicationIdle) { Interval = TimeSpan.FromMilliseconds(80) };
        timer.Tick += (_, _) =>
        {
            var confirmation = Application.Current.Windows.OfType<Window>()
                .FirstOrDefault(candidate => !ReferenceEquals(candidate, editor) && candidate.Title == "未保存的日程");
            if (confirmation == null) return;
            timer.Stop();
            confirmed = true;
            confirmation.DialogResult = true;
        };
        timer.Start();
        editor.Close();
        timer.Stop();
        return confirmed;
    }

    static void SaveVisual(FrameworkElement element, string path, double scale = 1)
    {
        if (!element.IsLoaded)
        {
            element.Measure(new Size(1024, double.PositiveInfinity));
            element.Arrange(new Rect(0, 0, 1024, element.DesiredSize.Height));
            element.UpdateLayout();
        }
        double width = element.ActualWidth > 0 ? element.ActualWidth : element.DesiredSize.Width;
        double height = element.ActualHeight > 0 ? element.ActualHeight : element.DesiredSize.Height;
        var bitmap = new RenderTargetBitmap((int)Math.Ceiling(width * scale), (int)Math.Ceiling(Math.Max(1, height * scale)),
            96 * scale, 96 * scale, PixelFormats.Pbgra32);
        bitmap.Render(element);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(bitmap));
        using var file = File.Create(path);
        encoder.Save(file);
    }

    static SolidColorBrush Brush(string value) => (SolidColorBrush)new BrushConverter().ConvertFromString(value)!;

    static HttpResponseMessage Json<T>(T value) => new(HttpStatusCode.OK)
    {
        Content = new StringContent(System.Text.Json.JsonSerializer.Serialize(value, Wire.Json), Encoding.UTF8, "application/json")
    };

    static ResourceDictionary LoadAppResources()
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory != null && !File.Exists(Path.Combine(directory.FullName, "windows", "AwesomeInterview.NativeDemo", "App.xaml")))
            directory = directory.Parent;
        if (directory == null) throw new InvalidOperationException("could not locate windows/AwesomeInterview.NativeDemo/App.xaml");
        var xaml = File.ReadAllText(Path.Combine(directory.FullName, "windows", "AwesomeInterview.NativeDemo", "App.xaml"));
        const string open = "<Application.Resources>";
        const string close = "</Application.Resources>";
        int start = xaml.IndexOf(open, StringComparison.Ordinal);
        int end = xaml.IndexOf(close, StringComparison.Ordinal);
        if (start < 0 || end < start) throw new InvalidOperationException("App.xaml has no Application.Resources block");
        var inner = xaml[(start + open.Length)..end];
        var wrapped = "<ResourceDictionary xmlns=\"http://schemas.microsoft.com/winfx/2006/xaml/presentation\" " +
            "xmlns:x=\"http://schemas.microsoft.com/winfx/2006/xaml\">" + inner + "</ResourceDictionary>";
        return (ResourceDictionary)System.Windows.Markup.XamlReader.Parse(wrapped);
    }
}

sealed class Routing(Func<HttpRequestMessage, Task<HttpResponseMessage>> callback) : HttpMessageHandler
{
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken) =>
        callback(request);
}
