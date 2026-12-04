using System;
using System.IO;
using System.Net.Http;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SchedulePages
{
    void AddNoteContent(StackPanel body, string note, Window dialog)
    {
        body.Children.Add(Text("备注", 12, "#8492A6", new Thickness(0, 14, 0, 5)));
        var api = Repository.Api;
        var owner = Repository.Current?.UserId;
        var viewLifetime = new CancellationTokenSource();
        dialog.Closed += (_, _) =>
        {
            viewLifetime.Cancel();
            viewLifetime.Dispose();
        };

        foreach (var part in ScheduleNoteImages.Parts(note))
        {
            if (!part.IsImage)
            {
                body.Children.Add(Text(part.Value, 15));
                continue;
            }

            var status = Text("正在加载图片…", 13, "#52647D");
            var slot = new Border { Child = status, Margin = new Thickness(0, 5, 0, 8) };
            body.Children.Add(slot);
            dialog.Loaded += async (_, _) =>
            {
                if (api == null || owner == null || api.Session?.UserId != owner)
                {
                    status.Text = "连接账号后可查看备注图片。";
                    return;
                }

                var cancellation = viewLifetime.Token;
                try
                {
                    var bitmap = await api.LoadNoteImageAsync(part.Value).WaitAsync(cancellation);
                    if (cancellation.IsCancellationRequested || api != Repository.Api || api.Session?.UserId != owner)
                        return;
                    var image = new Image
                    {
                        Source = bitmap,
                        MaxHeight = 360,
                        HorizontalAlignment = HorizontalAlignment.Left,
                        Stretch = Stretch.Uniform,
                        StretchDirection = StretchDirection.DownOnly
                    };
                    AutomationProperties.SetName(image, "备注图片");
                    slot.Child = image;
                }
                catch (Exception error) when (error is ApiFailure or HttpRequestException or IOException or InvalidDataException or
                    OperationCanceledException or ObjectDisposedException)
                {
                    if (cancellation.IsCancellationRequested || api != Repository.Api)
                        return;
                    status.Text = error switch
                    {
                        ApiFailure { Status: 301 or 302 or 303 or 307 or 308 or 401 or 403 } => "重新登录后可查看备注图片。",
                        ApiFailure { Status: 404 } => "备注图片已不可用。",
                        HttpRequestException or OperationCanceledException => "暂时无法加载图片，请稍后重新打开日程。",
                        _ => "备注图片加载失败。"
                    };
                }
            };
        }
    }
}
