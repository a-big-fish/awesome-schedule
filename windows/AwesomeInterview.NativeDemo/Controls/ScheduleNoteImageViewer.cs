using System;
using System.IO;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal static class ScheduleNoteImageViewer
{
    internal static void Show(Window owner, ScheduleNoteImage note)
    {
        var workArea = SystemParameters.WorkArea;
        var window = new Window
        {
            Owner = owner,
            Title = "备注图片",
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            ShowInTaskbar = false,
            Width = Math.Min(1100, workArea.Width * .9),
            Height = Math.Min(820, workArea.Height * .9),
            MinWidth = Math.Min(400, workArea.Width),
            MinHeight = Math.Min(280, workArea.Height),
            Background = Brush("#F5F7FB"),
            FontFamily = owner.FontFamily
        };

        var viewport = new NoteImageViewport(note.PixelSize, note.Preview);
        var toolbar = new DockPanel { Margin = new Thickness(12, 3, 2, 3) };
        var hint = Text("滚轮缩放 · 拖动查看", 13, "#52647D");
        hint.VerticalAlignment = VerticalAlignment.Center;
        hint.TextTrimming = TextTrimming.CharacterEllipsis;
        hint.TextWrapping = TextWrapping.NoWrap;

        var actions = new StackPanel { Orientation = Orientation.Horizontal };
        DockPanel.SetDock(actions, Dock.Right);
        var zoomOut = Button("−", viewport.ZoomOut);
        AutomationProperties.SetName(zoomOut, "缩小图片");
        var zoomIn = Button("+", viewport.ZoomIn);
        AutomationProperties.SetName(zoomIn, "放大图片");
        var percent = Text("", 13, "#52647D", new Thickness(0, 0, 10, 0));
        percent.MinWidth = 48;
        percent.VerticalAlignment = VerticalAlignment.Center;
        percent.TextAlignment = TextAlignment.Center;
        viewport.ScaleChanged += scale => percent.Text = $"{Math.Max(1, Math.Round(scale * 100)):0}%";
        actions.Children.Add(zoomOut);
        actions.Children.Add(percent);
        actions.Children.Add(zoomIn);
        actions.Children.Add(Button("适应窗口", viewport.Fit));
        toolbar.Children.Add(actions);
        toolbar.Children.Add(hint);

        var root = new DockPanel();
        DockPanel.SetDock(toolbar, Dock.Top);
        root.Children.Add(toolbar);
        root.Children.Add(viewport);
        window.Content = root;
        window.ContentRendered += (_, _) => viewport.Focus();
        window.PreviewKeyDown += (_, e) =>
        {
            switch (e.Key)
            {
                case Key.Escape: window.Close(); break;
                case Key.Add or Key.OemPlus: viewport.ZoomIn(); break;
                case Key.Subtract or Key.OemMinus: viewport.ZoomOut(); break;
                case Key.D0 or Key.NumPad0: viewport.Fit(); break;
                default: return;
            }
            e.Handled = true;
        };

        if (note.HasLargerOriginal)
        {
            using var lifetime = new CancellationTokenSource();
            var cancellation = lifetime.Token;
            window.Closed += (_, _) => lifetime.Cancel();
            window.Loaded += async (_, _) =>
            {
                try
                {
                    var original = await note.LoadOriginalAsync(cancellation).WaitAsync(cancellation);
                    if (!cancellation.IsCancellationRequested)
                        viewport.SetSource(original);
                }
                catch (OperationCanceledException) when (cancellation.IsCancellationRequested) { }
                catch (InvalidDataException)
                {
                    if (!cancellation.IsCancellationRequested)
                        hint.Text = "原图加载失败，正在显示预览";
                }
            };
            window.ShowDialog();
        }
        else window.ShowDialog();
    }
}
