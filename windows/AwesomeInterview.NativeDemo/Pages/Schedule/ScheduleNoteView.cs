using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Http;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SchedulePages
{
    void AddNoteContent(StackPanel body, IEnumerable<ScheduleNoteImages.Part> parts, Window dialog, double imageHeight)
    {
        var api = Repository.Api;
        var owner = Repository.Current?.UserId;
        var viewLifetime = new CancellationTokenSource();
        dialog.Closed += (_, _) =>
        {
            viewLifetime.Cancel();
            viewLifetime.Dispose();
        };

        foreach (var part in parts)
        {
            if (!part.IsImage)
            {
                body.Children.Add(Text(part.Value, 15));
                continue;
            }

            var status = Text("正在加载图片…", 13, "#52647D");
            var slot = new Border { Child = status, Margin = new Thickness(0, 5, 0, 8) };
            body.Children.Add(slot);
            NoteImageLoadTrigger.WhenLoaded(dialog, async () =>
            {
                if (api == null || owner == null || (api.Session != null && api.Session.UserId != owner))
                {
                    status.Text = "连接账号后可查看备注图片。";
                    return;
                }

                var cancellation = viewLifetime.Token;
                var load = WindowsDiagnostics.Measure("note_image", "image_render", api);
                try
                {
                    var noteImage = await api.LoadNoteImageAsync(part.Value).WaitAsync(cancellation);
                    if (cancellation.IsCancellationRequested || api != Repository.Api ||
                        (api.Session != null && api.Session.UserId != owner) || Repository.Current?.UserId != owner)
                        return;
                    var image = new Image
                    {
                        Source = noteImage.Preview,
                        MaxHeight = imageHeight,
                        HorizontalAlignment = HorizontalAlignment.Left,
                        Stretch = Stretch.Uniform,
                        StretchDirection = StretchDirection.DownOnly
                    };
                    var open = Button("", () =>
                    {
                        if (api == Repository.Api && (api.Session == null || api.Session.UserId == owner) &&
                            Repository.Current?.UserId == owner)
                            ScheduleNoteImageViewer.Show(dialog, noteImage);
                    });
                    open.Content = image;
                    open.HorizontalAlignment = HorizontalAlignment.Left;
                    open.Margin = new Thickness(0);
                    open.Padding = new Thickness(4);
                    open.Cursor = Cursors.Hand;
                    open.ToolTip = "点击放大查看";
                    AutomationProperties.SetName(open, "放大查看备注图片");
                    slot.Child = open;
                    load.Complete();
                }
                catch (Exception error) when (error is ApiFailure or HttpRequestException or IOException or InvalidDataException or
                    OperationCanceledException or ObjectDisposedException)
                {
                    if (cancellation.IsCancellationRequested || api != Repository.Api)
                        return;
                    load.Fail(error);
                    status.Text = error switch
                    {
                        ApiFailure { Status: 301 or 302 or 303 or 307 or 308 or 401 or 403 } => "重新登录后可查看备注图片。",
                        ApiFailure { Status: 404 } => "备注图片已不可用。",
                        ApiFailure { Status: 503 } => "纯离线模式已开启，且本机没有该图片缓存。",
                        HttpRequestException or OperationCanceledException => "暂时无法加载图片，请稍后重新打开日程。",
                        _ => "备注图片加载失败。"
                    };
                }
            });
        }
    }
}
