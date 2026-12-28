using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;
using Path = System.IO.Path;

// Synthetic acceptance for the Windows daily stats dashboard. The chart and the shared
// dashboard section are the real production controls; the stats payload is generated
// here, the repository uses a mock transport and a temporary cache directory, and no
// real account, desktop or image is read.
static class Program
{
    const BindingFlags All = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
    const string Server = "https://stats.test/";
    const string UserId = "fixture";
    static readonly Assembly Demo = typeof(MainWindow).Assembly;
    static int passed;

    [STAThread]
    static int Main(string[] args)
    {
        var output = Path.GetFullPath(args.Length > 0 ? args[0] : "acceptance-output");
        Directory.CreateDirectory(output);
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
        await Task.Yield();
        var stats = Wire.Read<DailyStats>(SyntheticJson());
        int max = stats.Days.SelectMany(day => new[] { day.Completed, day.Unfinished, day.Expired, day.Created }).Max();
        Check(stats.Days.Count == 30, "synthetic response has 30 days");
        Check(stats.Days[0].Date == "2026-11-25" && stats.Days[^1].Date == "2026-12-24",
            "synthetic response runs oldest to newest");

        // 1. The real chart control with synthetic data.
        var chartType = Demo.GetType("AwesomeInterview.NativeDemo.StatsChart")!;
        var chart = NewChart(stats);
        var chartStage = new Border { Background = Brushes.White, Padding = new Thickness(22), Child = chart };
        var chartHost = Host(chartStage, 640);
        Flush();

        var model = chartType.GetProperty("Model", All)!.GetValue(chart)!;
        var series = ((IEnumerable)model.GetType().GetProperty("Series")!.GetValue(model)!).Cast<object>().ToArray();
        Check(series.Length == 4, "the chart exposes four series");
        Check(series.Select(item => (string)item.GetType().GetProperty("Label")!.GetValue(item)!)
                .SequenceEqual(new[] { "完成", "未完成", "过期未完成", "新建" }),
            "the four series are 完成 / 未完成 / 过期未完成 / 新建");
        Check(series.Select(item => (string)item.GetType().GetProperty("Color")!.GetValue(item)!)
                .Distinct().Count() == 4,
            "the four series use four distinct colors");
        Check(series.All(item => ((ICollection)item.GetType().GetProperty("Values")!.GetValue(item)!).Count == 30),
            "each series has 30 points");
        Check((int)model.GetType().GetProperty("MaxValue")!.GetValue(model)! == max,
            "the chart scales to the largest daily value");

        var legend = (WrapPanel)chartType.GetField("legend", All)!.GetValue(chart)!;
        var legendLabels = legend.Children.OfType<StackPanel>()
            .Select(item => ((TextBlock)item.Children[1]).Text).ToArray();
        Check(legendLabels.SequenceEqual(new[] { "完成", "未完成", "过期未完成", "新建" }),
            "the legend lists the four series");
        var totals = (TextBlock)chartType.GetField("totals", All)!.GetValue(chart)!;
        Check(totals.Text == $"合计：完成 {stats.Totals.Completed} · 未完成 {stats.Totals.Unfinished} · " +
              $"过期未完成 {stats.Totals.Expired} · 新建 {stats.Totals.Created}",
            "the chart shows the four totals");
        var range = (TextBlock)chartType.GetField("range", All)!.GetValue(chart)!;
        Check(range.Text == "2026-11-25 至 2026-12-24 · Asia/Shanghai",
            "the chart shows the range and timezone");
        var plot = (FrameworkElement)chartType.GetField("plot", All)!.GetValue(chart)!;
        Check(plot.ActualWidth > 300 && Math.Abs(plot.ActualHeight - 220) < 0.5,
            "the plot fills the available width at a fixed height");
        var axisLabels = ((IEnumerable)model.GetType().GetProperty("AxisLabels")!.GetValue(model)!)
            .Cast<object>().ToArray();
        Check(axisLabels.Length == 6, "the 30-day chart shows six date labels");
        Check((string)axisLabels[0].GetType().GetProperty("Text")!.GetValue(axisLabels[0])! == "11-25" &&
              (string)axisLabels[^1].GetType().GetProperty("Text")!.GetValue(axisLabels[^1])! == "12-24",
            "the date labels start and end on the returned range");
        Check(chart.ActualWidth <= chartHost.ActualWidth + 0.5, "the chart fits the 640px host");
        Check(AutomationProperties.GetName(chart).Contains("完成") &&
              AutomationProperties.GetName(chart).Contains("新建"),
            "the chart exposes a summary accessible name");
        SaveVisual(chartStage, Path.Combine(output, "01-stats-chart-640.png"));

        // Responsive width.
        double widePlot = plot.ActualWidth;
        chartHost.Width = 420;
        Flush();
        Check(plot.ActualWidth < widePlot, "the plot narrows with the window");
        Check(chart.ActualWidth <= chartHost.ActualWidth + 0.5, "the chart fits the 420px host");
        SaveVisual(chartStage, Path.Combine(output, "02-stats-chart-420.png"));
        chartHost.Close();

        // Empty response.
        var emptyChart = NewChart(new DailyStats());
        var empty = (TextBlock)chartType.GetField("empty", All)!.GetValue(emptyChart)!;
        Check(empty.Visibility == Visibility.Visible && empty.Text == "暂无统计数据",
            "an empty response shows the empty message");
        Check(((WrapPanel)chartType.GetField("legend", All)!.GetValue(emptyChart)!).Visibility == Visibility.Collapsed &&
              ((FrameworkElement)chartType.GetField("plot", All)!.GetValue(emptyChart)!).Visibility == Visibility.Collapsed &&
              ((TextBlock)chartType.GetField("totals", All)!.GetValue(emptyChart)!).Visibility == Visibility.Collapsed &&
              ((TextBlock)chartType.GetField("range", All)!.GetValue(emptyChart)!).Visibility == Visibility.Collapsed,
            "an empty response hides the legend, plot and totals");
        var emptyStage = new Border { Background = Brushes.White, Padding = new Thickness(22), Child = emptyChart };
        var emptyHost = Host(emptyStage, 640);
        Flush();
        SaveVisual(emptyStage, Path.Combine(output, "03-stats-empty.png"));
        emptyHost.Close();

        // All-zero days still render a chart.
        var zeroDays = Enumerable.Range(0, 30).Select(index => new DailyStatsDay
        {
            Date = new DateTime(2026, 11, 25).AddDays(index).ToString("yyyy-MM-dd")
        }).ToList();
        var zeroChart = NewChart(new DailyStats
        {
            Range = new DailyStatsRange { Days = 30, Start = "2026-11-25", End = "2026-12-24" },
            Days = zeroDays
        });
        var zeroModel = chartType.GetProperty("Model", All)!.GetValue(zeroChart)!;
        Check((int)zeroModel.GetType().GetProperty("MaxValue")!.GetValue(zeroModel)! == 1,
            "all-zero data keeps a non-zero scale");
        Check(((FrameworkElement)chartType.GetField("plot", All)!.GetValue(zeroChart)!).Visibility == Visibility.Visible &&
              ((WrapPanel)chartType.GetField("legend", All)!.GetValue(zeroChart)!).Visibility == Visibility.Visible,
            "all-zero data still shows the chart");
        var zeroStage = new Border { Background = Brushes.White, Padding = new Thickness(22), Child = zeroChart };
        var zeroHost = Host(zeroStage, 640);
        Flush();
        SaveVisual(zeroStage, Path.Combine(output, "04-stats-all-zero.png"));
        zeroHost.Close();

        // Single day.
        var singleChart = NewChart(new DailyStats
        {
            Range = new DailyStatsRange { Days = 1, Start = "2026-12-24", End = "2026-12-24" },
            Days = new List<DailyStatsDay> { new() { Date = "2026-12-24", Completed = 5 } }
        });
        var singleModel = chartType.GetProperty("Model", All)!.GetValue(singleChart)!;
        var singleLabels = ((IEnumerable)singleModel.GetType().GetProperty("AxisLabels")!.GetValue(singleModel)!)
            .Cast<object>().ToArray();
        Check(singleLabels.Length == 1 &&
              (string)singleLabels[0].GetType().GetProperty("Text")!.GetValue(singleLabels[0])! == "12-24",
            "a single day keeps one date label");
        var singleStage = new Border { Background = Brushes.White, Padding = new Thickness(22), Child = singleChart };
        var singleHost = Host(singleStage, 640);
        Flush();
        SaveVisual(singleStage, Path.Combine(output, "05-stats-single-day.png"));
        singleHost.Close();

        // 2. The shared dashboard section with a real repository and mock transport.
        var temp = Directory.CreateTempSubdirectory("win-stats-dashboard-");
        try
        {
            await DashboardChecks(output, stats, temp.FullName);
            await PageOrderChecks(output, stats, temp.FullName);
        }
        finally
        {
            for (int attempt = 0; attempt < 5; attempt++)
            {
                try { Directory.Delete(temp.FullName, true); break; }
                catch (IOException) { Thread.Sleep(100); }
            }
        }
    }

    static async Task DashboardChecks(string output, DailyStats stats, string tempRoot)
    {
        var dashboardType = Demo.GetType("AwesomeInterview.NativeDemo.StatsDashboard")!;
        var add = dashboardType.GetMethod("Add", All)!;

        // Loading state: the request is held, so Add must return before the chart appears.
        var gate = new TaskCompletionSource<HttpResponseMessage>(TaskCreationOptions.RunContinuationsAsynchronously);
        var requests = new List<string>();
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "loading"), request =>
        {
            requests.Add($"{request.Method.Method} {request.RequestUri!.PathAndQuery}");
            return gate.Task;
        }))
        {
            var host = new StackPanel();
            var pending = new List<Task>();
            add.Invoke(null, new object?[]
            {
                host, repo, (Func<bool>)(() => true), (Action<Func<Task>>)(work => pending.Add(work())), null
            });
            var section = (StackPanel)host.Children[0];
            var status = (TextBlock)section.Children[2];
            var chart = (FrameworkElement)section.Children[3];
            Check(status.Text == "正在加载统计…", "the dashboard starts with 正在加载统计…");
            Check(chart.Visibility == Visibility.Collapsed, "the chart stays hidden while loading");
            Check(pending.Count == 1 && !pending[0].IsCompleted, "loading does not block the account page");
            var stage = DashboardStage(host);
            var window = Host(stage, 640);
            Flush();
            SaveVisual(stage, Path.Combine(output, "06-stats-loading.png"));

            gate.SetResult(Json(stats));
            await Task.WhenAll(pending);
            Flush();
            Check(status.Visibility == Visibility.Collapsed, "a successful load hides the loading message");
            Check(chart.Visibility == Visibility.Visible, "a successful load shows the chart");
            Check(requests.Count == 1 && requests[0] == "GET /api/mobile/v1/stats/daily?days=30",
                "the dashboard requests GET api/mobile/v1/stats/daily?days=30");
            var chartModel = chart.GetType().GetProperty("Model", All)!.GetValue(chart)!;
            Check((int)chartModel.GetType().GetProperty("MaxValue")!.GetValue(chartModel)! ==
                  stats.Days.SelectMany(day => new[] { day.Completed, day.Unfinished, day.Expired, day.Created }).Max(),
                "the dashboard chart uses the response data");
            SaveVisual(stage, Path.Combine(output, "07-stats-dashboard-640.png"));

            window.Width = 420;
            Flush();
            Check(chart.ActualWidth <= window.ActualWidth + 0.5, "the dashboard chart fits a 420px window");
            SaveVisual(stage, Path.Combine(output, "08-stats-dashboard-420.png"));
            window.Close();
        }

        // Failure state.
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "failure"),
            _ => Task.FromResult(new HttpResponseMessage(HttpStatusCode.InternalServerError))))
        {
            var host = new StackPanel();
            var pending = new List<Task>();
            add.Invoke(null, new object?[]
            {
                host, repo, (Func<bool>)(() => true), (Action<Func<Task>>)(work => pending.Add(work())), null
            });
            await Task.WhenAll(pending);
            Flush();
            var section = (StackPanel)host.Children[0];
            var status = (TextBlock)section.Children[2];
            var retry = (Button)section.Children[4];
            Check(status.Text.StartsWith("统计加载失败：", StringComparison.Ordinal),
                "a failed request shows the failure message");
            Check(retry.Visibility == Visibility.Visible, "a failed request offers a retry button");
            var stage = DashboardStage(host);
            var window = Host(stage, 640);
            Flush();
            SaveVisual(stage, Path.Combine(output, "09-stats-failure.png"));
            window.Close();
        }

        // Offline state.
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "offline"),
            _ => Task.FromResult(Json(stats))))
        {
            repo.ConfigureOfflineMode(true);
            try
            {
                var host = new StackPanel();
                var pending = new List<Task>();
                add.Invoke(null, new object?[]
                {
                    host, repo, (Func<bool>)(() => true), (Action<Func<Task>>)(work => pending.Add(work())), null
                });
                var section = (StackPanel)host.Children[0];
                var status = (TextBlock)section.Children[2];
                var retry = (Button)section.Children[4];
                Check(status.Text == "当前离线，统计看板需要联网后加载。", "offline shows the offline message");
                Check(retry.Visibility == Visibility.Visible, "offline offers a retry button");
                Check(pending.Count == 0, "offline does not send a stats request");
                var stage = DashboardStage(host);
                var window = Host(stage, 640);
                Flush();
                SaveVisual(stage, Path.Combine(output, "10-stats-offline.png"));
                window.Close();
            }
            finally
            {
                repo.ConfigureOfflineMode(false);
            }
        }

        // Signed-out state.
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "signed-out"),
            _ => Task.FromResult(Json(stats)), signedOut: true))
        {
            var host = new StackPanel();
            var pending = new List<Task>();
            add.Invoke(null, new object?[]
            {
                host, repo, (Func<bool>)(() => true), (Action<Func<Task>>)(work => pending.Add(work())), null
            });
            var section = (StackPanel)host.Children[0];
            var status = (TextBlock)section.Children[2];
            Check(status.Text == "登录后可查看最近 30 天的统计看板。", "signed-out shows the sign-in message");
            Check(pending.Count == 0, "signed-out does not send a stats request");
            var stage = DashboardStage(host);
            var window = Host(stage, 640);
            Flush();
            SaveVisual(stage, Path.Combine(output, "11-stats-signed-out.png"));
            window.Close();
        }

        // Expired session state.
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "expired"),
            _ => Task.FromResult(Json(stats)), sessionExpired: true))
        {
            var host = new StackPanel();
            var pending = new List<Task>();
            add.Invoke(null, new object?[]
            {
                host, repo, (Func<bool>)(() => true), (Action<Func<Task>>)(work => pending.Add(work())), null
            });
            var section = (StackPanel)host.Children[0];
            var status = (TextBlock)section.Children[2];
            Check(status.Text == "登录已过期，重新登录后可查看统计看板。", "an expired session shows the re-login message");
            Check(pending.Count == 0, "an expired session does not send a stats request");
            var stage = DashboardStage(host);
            var window = Host(stage, 640);
            Flush();
            SaveVisual(stage, Path.Combine(output, "12-stats-expired.png"));
            window.Close();
        }
    }

    static FrameworkElement NewChart(DailyStats? stats)
    {
        var chartType = Demo.GetType("AwesomeInterview.NativeDemo.StatsChart")!;
        var chart = (FrameworkElement)Activator.CreateInstance(chartType, nonPublic: true)!;
        chartType.GetMethod("SetData", All)!.Invoke(chart, new object?[] { stats });
        return chart;
    }

    static async Task PageOrderChecks(string output, DailyStats stats, string tempRoot)
    {
        var settingsType = Demo.GetType("AwesomeInterview.NativeDemo.SettingsPage")!;
        var accountType = Demo.GetType("AwesomeInterview.NativeDemo.AccountPage")!;

        // Settings → 账号, signed in: the stats dashboard is the first section.
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "settings-signed-in"),
            _ => Task.FromResult(Json(stats))))
        {
            var shell = CreateShell(repo);
            var settings = CreateSettingsPage(shell, repo);
            settingsType.GetMethod("ShowSettings", All, null, new[] { typeof(string) }, null)!
                .Invoke(settings, new object[] { "账号" });
            var viewport = (ScrollViewer)Property(shell, "Viewport")!;
            var host = HostPage(viewport, 1100, 900);
            await Task.Delay(80);
            Flush();
            var content = (FrameworkElement)viewport.Content;
            var title = Descendants<TextBlock>(content)
                .First(t => t.Text == "账号" && Math.Abs(t.FontSize - 19) < 0.01);
            var statsHeading = Descendants<TextBlock>(content).First(t => t.Text == "统计看板");
            var email = Descendants<TextBlock>(content).First(t => t.Text == "邮箱（不可修改）");
            Check(Y(title, content) < Y(statsHeading, content) && Y(statsHeading, content) < Y(email, content),
                "settings account category puts the stats dashboard above the account profile");
            SaveVisual(viewport, Path.Combine(output, "13-settings-account-1100.png"));
            host.Width = 640;
            Flush();
            SaveVisual(viewport, Path.Combine(output, "14-settings-account-640.png"));
            host.Close();
        }

        // Settings → 账号, signed out: the stats dashboard stays above the login form.
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "settings-signed-out"),
            _ => Task.FromResult(Json(stats)), signedOut: true))
        {
            var shell = CreateShell(repo);
            var settings = CreateSettingsPage(shell, repo);
            settingsType.GetMethod("ShowSettings", All, null, new[] { typeof(string) }, null)!
                .Invoke(settings, new object[] { "账号" });
            var viewport = (ScrollViewer)Property(shell, "Viewport")!;
            var host = HostPage(viewport, 1100, 900);
            await Task.Delay(80);
            Flush();
            var content = (FrameworkElement)viewport.Content;
            var statsHeading = Descendants<TextBlock>(content).First(t => t.Text == "统计看板");
            var loginLabel = Descendants<TextBlock>(content).First(t => t.Text == "邮箱或用户名");
            Check(Y(statsHeading, content) < Y(loginLabel, content),
                "settings signed-out account category puts the stats dashboard above the login form");
            Check(Descendants<TextBlock>(content).Any(t => t.Text == "登录后可查看最近 30 天的统计看板。"),
                "settings signed-out account category keeps the sign-in stats message");
            SaveVisual(viewport, Path.Combine(output, "15-settings-signed-out-1100.png"));
            host.Close();
        }

        // Settings → 账号, expired session: the stats dashboard stays above the login form.
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "settings-expired"),
            _ => Task.FromResult(Json(stats)), sessionExpired: true))
        {
            var shell = CreateShell(repo);
            var settings = CreateSettingsPage(shell, repo);
            settingsType.GetMethod("ShowSettings", All, null, new[] { typeof(string) }, null)!
                .Invoke(settings, new object[] { "账号" });
            var viewport = (ScrollViewer)Property(shell, "Viewport")!;
            var host = HostPage(viewport, 1100, 900);
            await Task.Delay(80);
            Flush();
            var content = (FrameworkElement)viewport.Content;
            var statsHeading = Descendants<TextBlock>(content).First(t => t.Text == "统计看板");
            var loginLabel = Descendants<TextBlock>(content).First(t => t.Text == "邮箱或用户名");
            Check(Y(statsHeading, content) < Y(loginLabel, content),
                "settings expired account category puts the stats dashboard above the login form");
            Check(Descendants<TextBlock>(content).Any(t => t.Text == "登录已过期，重新登录后可查看统计看板。"),
                "settings expired account category keeps the expired stats message");
            SaveVisual(viewport, Path.Combine(output, "16-settings-expired-1100.png"));
            host.Close();
        }

        // Account page, signed in: the stats dashboard is above the account info.
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "account-signed-in"),
            _ => Task.FromResult(Json(stats))))
        {
            var shell = CreateShell(repo);
            var account = CreateAccountPage(shell);
            accountType.GetMethod("ShowAccount", All, null, Type.EmptyTypes, null)!.Invoke(account, null);
            var viewport = (ScrollViewer)Property(shell, "Viewport")!;
            var host = HostPage(viewport, 1100, 900);
            await Task.Delay(80);
            Flush();
            var content = (FrameworkElement)viewport.Content;
            var statsHeading = Descendants<TextBlock>(content).First(t => t.Text == "统计看板");
            var connected = Descendants<TextBlock>(content)
                .First(t => t.Text.StartsWith("账号已连接", StringComparison.Ordinal));
            Check(Y(statsHeading, content) < Y(connected, content),
                "account page puts the stats dashboard above the account info");
            SaveVisual(viewport, Path.Combine(output, "17-account-page-1100.png"));
            host.Width = 640;
            Flush();
            SaveVisual(viewport, Path.Combine(output, "18-account-page-640.png"));
            host.Close();
        }

        // Account page, signed out: the stats dashboard is above the login form.
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "account-signed-out"),
            _ => Task.FromResult(Json(stats)), signedOut: true))
        {
            var shell = CreateShell(repo);
            var account = CreateAccountPage(shell);
            accountType.GetMethod("ShowAccount", All, null, Type.EmptyTypes, null)!.Invoke(account, null);
            var viewport = (ScrollViewer)Property(shell, "Viewport")!;
            var host = HostPage(viewport, 1100, 900);
            await Task.Delay(80);
            Flush();
            var content = (FrameworkElement)viewport.Content;
            var statsHeading = Descendants<TextBlock>(content).First(t => t.Text == "统计看板");
            var serverLabel = Descendants<TextBlock>(content).First(t => t.Text == "服务地址");
            Check(Y(statsHeading, content) < Y(serverLabel, content),
                "account login form puts the stats dashboard above the login form");
            Check(Descendants<TextBlock>(content).Any(t => t.Text == "登录后可查看最近 30 天的统计看板。"),
                "account login form keeps the sign-in stats message");
            SaveVisual(viewport, Path.Combine(output, "19-account-login-1100.png"));
            host.Width = 640;
            Flush();
            SaveVisual(viewport, Path.Combine(output, "20-account-login-640.png"));
            host.Close();
        }

        // Account page, expired session: the stats dashboard is above the login form.
        using (var repo = await CreateRepository(Path.Combine(tempRoot, "account-expired"),
            _ => Task.FromResult(Json(stats)), sessionExpired: true))
        {
            var shell = CreateShell(repo);
            var account = CreateAccountPage(shell);
            accountType.GetMethod("ShowAccount", All, null, Type.EmptyTypes, null)!.Invoke(account, null);
            var viewport = (ScrollViewer)Property(shell, "Viewport")!;
            var host = HostPage(viewport, 1100, 900);
            await Task.Delay(80);
            Flush();
            var content = (FrameworkElement)viewport.Content;
            var statsHeading = Descendants<TextBlock>(content).First(t => t.Text == "统计看板");
            var expired = Descendants<TextBlock>(content)
                .First(t => t.Text == "登录已过期，重新登录后可继续同步。");
            Check(Y(statsHeading, content) < Y(expired, content),
                "account expired login form puts the stats dashboard above the login form");
            Check(Descendants<TextBlock>(content).Any(t => t.Text == "登录已过期，重新登录后可查看统计看板。"),
                "account expired login form keeps the expired stats message");
            SaveVisual(viewport, Path.Combine(output, "21-account-expired-1100.png"));
            host.Close();
        }
    }

    static object CreateSettingsPage(MainWindow shell, WorkspaceRepository repo)
    {
        var settingsType = Demo.GetType("AwesomeInterview.NativeDemo.SettingsPage")!;
        var profileType = Demo.GetType("AwesomeInterview.NativeDemo.WorkspaceProfile")!;
        var desktopType = Demo.GetType("AwesomeInterview.NativeDemo.DesktopIntegration")!;
        var updateType = Demo.GetType("AwesomeInterview.NativeDemo.UpdateCoordinator")!;
        var profile = Activator.CreateInstance(profileType, All, null, new object[] { repo }, null)!;
        profileType.GetMethod("UpdateFromRepository", All)!.Invoke(profile, null);
        var desktop = RuntimeHelpers.GetUninitializedObject(desktopType);
        var updates = RuntimeHelpers.GetUninitializedObject(updateType);
        return Activator.CreateInstance(settingsType, All, null,
            new object[] { shell, profile, desktop, updates, (Action)(() => { }) }, null)!;
    }

    static object CreateAccountPage(MainWindow shell) =>
        Activator.CreateInstance(Demo.GetType("AwesomeInterview.NativeDemo.AccountPage")!, All, null,
            new object[] { shell, (Action)(() => { }) }, null)!;

    static MainWindow CreateShell(WorkspaceRepository repository)
    {
        var shell = (MainWindow)RuntimeHelpers.GetUninitializedObject(typeof(MainWindow));
        typeof(DispatcherObject).GetFields(All).FirstOrDefault(field => field.FieldType == typeof(Dispatcher))
            ?.SetValue(shell, Dispatcher.CurrentDispatcher);
        SetField(shell, "<Repository>k__BackingField", repository);
        SetField(shell, "<Viewport>k__BackingField", new ScrollViewer
        {
            VerticalScrollBarVisibility = ScrollBarVisibility.Hidden,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, CanContentScroll = false,
            Background = Brush("#F6F8FC")
        });
        SetField(shell, "<Status>k__BackingField", new TextBlock());
        SetField(shell, "<Route>k__BackingField",
            Enum.Parse(Demo.GetType("AwesomeInterview.NativeDemo.PageRoute")!, "Today"));
        SetField(shell, "<FormDirty>k__BackingField", false);
        SetField(shell, "heading", new TextBlock());
        SetField(shell, "subtitle", new TextBlock());
        SetField(shell, "pageActions", new ContentControl());
        SetField(shell, "nav", new List<Button>());
        SetField(shell, "EventPanel", new Border());
        var ideaBubbleType = Demo.GetType("AwesomeInterview.NativeDemo.IdeaBubble")!;
        SetField(shell, "ideaBubble", Activator.CreateInstance(ideaBubbleType, All, null,
            new object[] { (Action)(() => { }), (Action<IdeaData>)(_ => { }), (Action<IdeaData>)(_ => { }), (Action)(() => { }) }, null));
        SetField(shell, "<Updates>k__BackingField",
            RuntimeHelpers.GetUninitializedObject(Demo.GetType("AwesomeInterview.NativeDemo.UpdateCoordinator")!));
        return shell;
    }

    static Window HostPage(FrameworkElement content, double width, double height)
    {
        var window = new Window
        {
            ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = width, Height = height,
            Left = -10000, Top = -10000, ShowActivated = false, ResizeMode = ResizeMode.NoResize,
            Background = Brushes.White, Foreground = Brush("#192C46"),
            FontFamily = new FontFamily("Microsoft YaHei UI"), FontSize = 14,
            Content = content
        };
        window.Show();
        return window;
    }

    static double Y(FrameworkElement element, FrameworkElement root) =>
        element.TranslatePoint(new Point(0, 0), root).Y;

    static void SetField(object target, string name, object? value) =>
        target.GetType().GetField(name, All)!.SetValue(target, value);

    static object? Property(object target, string name) =>
        target.GetType().GetProperty(name, All)!.GetValue(target);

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

    static FrameworkElement DashboardStage(StackPanel host) => new Border
    {
        Background = Brush("#F4F7FB"), Padding = new Thickness(16),
        Child = new Border
        {
            Background = Brushes.White, BorderBrush = Brush("#E2E8F2"), BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(10), Padding = new Thickness(22), Child = host
        }
    };

    static Window Host(FrameworkElement content, double width)
    {
        var window = new Window
        {
            ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = width, SizeToContent = SizeToContent.Height,
            Left = -10000, Top = -10000, ShowActivated = false, ResizeMode = ResizeMode.NoResize,
            Background = Brushes.White, FontFamily = new FontFamily("Microsoft YaHei UI"), FontSize = 14,
            Content = content
        };
        window.Show();
        return window;
    }

    static async Task<WorkspaceRepository> CreateRepository(string directory,
        Func<HttpRequestMessage, Task<HttpResponseMessage>> stats, bool signedOut = false, bool sessionExpired = false)
    {
        var cache = new AccountCache(directory);
        if (!signedOut)
        {
            await cache.SaveConnectionAsync(new SavedConnection(Server, UserId, "fixture-session"));
            await cache.SaveSnapshotAsync(Server, SeedSnapshot());
        }
        var repo = new WorkspaceRepository(cache, address => CreateApi(address, new Handler(async request =>
        {
            var path = request.RequestUri!.AbsolutePath;
            if (path.EndsWith("/session"))
                return sessionExpired
                    ? new HttpResponseMessage(HttpStatusCode.Unauthorized)
                    : Json(new SessionInfo(UserId, "fixture"));
            if (path.EndsWith("/snapshot")) return Json(SeedSnapshot());
            if (path.EndsWith("/stats/daily")) return await stats(request);
            return new HttpResponseMessage(HttpStatusCode.NoContent);
        })));
        await repo.RestoreAsync();
        return repo;
    }

    static NativeApi CreateApi(string address, HttpMessageHandler transport)
    {
        var api = new NativeApi(address, transport);
        // The injected handler bypasses HttpClientHandler's cookie jar; stand in for the
        // guest CSRF and session cookies a real server sets during login.
        var cookies = (CookieContainer)typeof(NativeApi)
            .GetField("cookies", BindingFlags.Instance | BindingFlags.NonPublic)!.GetValue(api)!;
        cookies.Add(api.Server, new Cookie("schedule_guest_csrf", "test"));
        api.RestoreCookie("fixture-session");
        return api;
    }

    static Snapshot SeedSnapshot() => new()
    {
        SchemaVersion = 1, UserId = UserId, ServerTime = DateTimeOffset.UtcNow,
        Events = new(), Experiences = new(), Todos = new(), Ideas = new(),
        Profile = new ProfileData(UserId, "合成用户", "fixture@example.test", "08:00", "18:00")
    };

    static HttpResponseMessage Json<T>(T value) => new(HttpStatusCode.OK)
    {
        Content = new StringContent(JsonSerializer.Serialize(value, Wire.Json), Encoding.UTF8, "application/json")
    };

    static string SyntheticJson()
    {
        var days = new List<object>();
        int completed = 0, unfinished = 0, expired = 0, created = 0;
        var start = new DateTime(2026, 11, 25);
        for (int index = 0; index < 30; index++)
        {
            int c = (index * 3 + 2) % 7;
            int u = (index * 2 + 1) % 4;
            int e = index % 5 == 0 ? 1 : 0;
            int n = (index * 5 + 3) % 6;
            completed += c; unfinished += u; expired += e; created += n;
            days.Add(new
            {
                date = start.AddDays(index).ToString("yyyy-MM-dd"),
                completed = c, unfinished = u, expired = e, created = n
            });
        }
        return JsonSerializer.Serialize(new
        {
            timezone = "Asia/Shanghai",
            range = new { days = 30, start = "2026-11-25", end = "2026-12-24" },
            days,
            totals = new { completed, unfinished, expired, created }
        });
    }

    sealed class Handler(Func<HttpRequestMessage, Task<HttpResponseMessage>> respond) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellation) =>
            respond(request);
    }

    static void Check(bool condition, string name)
    {
        if (!condition) throw new InvalidOperationException(name);
        Console.WriteLine("PASS " + name);
        passed++;
    }

    static void Flush()
    {
        var frame = new DispatcherFrame();
        var timer = new DispatcherTimer(DispatcherPriority.ApplicationIdle) { Interval = TimeSpan.FromMilliseconds(40) };
        timer.Tick += (_, _) => { timer.Stop(); frame.Continue = false; };
        timer.Start();
        Dispatcher.PushFrame(frame);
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
