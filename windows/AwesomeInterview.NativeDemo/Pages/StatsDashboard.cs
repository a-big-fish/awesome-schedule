using System;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

// Shared "统计看板" section for the account page and the settings account category.
// Loading is asynchronous and never blocks the page; offline, signed-out and failed
// states keep an explicit message instead of an empty chart.
internal static class StatsDashboard
{
    internal const string Endpoint = "api/mobile/v1/stats/daily?days=30";

    internal static StackPanel Add(Panel host, WorkspaceRepository repository, Func<bool> isCurrentView,
        Action<Func<Task>> run, Thickness? headingMargin = null)
    {
        var section = new StackPanel();
        section.Children.Add(Text("统计看板", 15, margin: headingMargin ?? new(0, 22, 0, 6)));
        section.Children.Add(Text("最近 30 天每日完成、未完成、过期未完成与新建任务。", 12, "#8492A6",
            new(0, 0, 0, 10)));
        var status = Text("正在加载统计…", 13, "#64748B", new(0, 0, 0, 8));
        var chart = new StatsChart { Visibility = Visibility.Collapsed };
        var retry = Button("重新加载统计", () => { });
        retry.HorizontalAlignment = HorizontalAlignment.Left;
        retry.Visibility = Visibility.Collapsed;
        section.Children.Add(status);
        section.Children.Add(chart);
        section.Children.Add(retry);
        host.Children.Add(section);

        void Load()
        {
            status.Visibility = Visibility.Visible;
            status.Foreground = Brush("#64748B");
            status.Text = "正在加载统计…";
            retry.Visibility = Visibility.Collapsed;
            chart.Visibility = Visibility.Collapsed;
            if (repository.Current == null)
            {
                status.Foreground = Brush("#A85B23");
                status.Text = "登录后可查看最近 30 天的统计看板。";
                return;
            }
            if (repository.RequiresSignIn)
            {
                status.Foreground = Brush("#A85B23");
                status.Text = "登录已过期，重新登录后可查看统计看板。";
                return;
            }
            if (!repository.Online || OfflineNetwork.IsOffline)
            {
                status.Foreground = Brush("#A85B23");
                status.Text = "当前离线，统计看板需要联网后加载。";
                retry.Visibility = Visibility.Visible;
                return;
            }
            var api = repository.Api;
            if (api == null)
            {
                status.Foreground = Brush("#A85B23");
                status.Text = "登录后可查看最近 30 天的统计看板。";
                return;
            }
            run(async () =>
            {
                try
                {
                    var stats = await api.GetAsync<DailyStats>(Endpoint);
                    if (!isCurrentView() || repository.Api != api) return;
                    chart.SetData(stats);
                    chart.Visibility = Visibility.Visible;
                    status.Visibility = Visibility.Collapsed;
                }
                catch (Exception error) when (WorkspaceRepository.Expected(error))
                {
                    if (!isCurrentView() || repository.Api != api) return;
                    status.Visibility = Visibility.Visible;
                    status.Foreground = Brush("#B42332");
                    status.Text = $"统计加载失败：{WorkspaceRepository.Explain(error)}";
                    retry.Visibility = Visibility.Visible;
                }
            });
        }

        retry.Click += (_, _) => Load();
        Load();
        return section;
    }
}
