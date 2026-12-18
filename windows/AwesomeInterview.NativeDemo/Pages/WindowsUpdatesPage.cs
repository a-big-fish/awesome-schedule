using System;
using System.Diagnostics;
using System.IO;
using AwesomeInterview.NativeDemo.Data;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Controls;
using Velopack;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SettingsPage
{

    void ShowWindowsUpdates(StackPanel body)
    {
        body.Children.Add(Text("关于与版本", 19, margin: new(0, 0, 0, 12)));
        body.Children.Add(Text("Awesome Schedule", 22));
        body.Children.Add(Text($"当前版本 · Windows {WindowsUpdater.Version}", 14, "#64748B", new(0, 12, 0, 16)));
        body.Children.Add(Text(SignatureSummary(), 13, "#64748B", new(0, 0, 0, 16)));

        var actions = new WrapPanel();
        var check = new Button { Content = "检查更新" };
        var download = new Button { Content = "下载并重启", Visibility = Visibility.Collapsed };
        var restart = new Button { Content = "重启并更新", Visibility = Visibility.Collapsed };
        actions.Children.Add(check);
        actions.Children.Add(download);
        actions.Children.Add(restart);
        actions.Children.Add(Button("打开下载页", () => OpenLink(updates.DownloadPage)));
        var diagnostics = new Button { Content = "打开诊断日志目录" };
        actions.Children.Add(diagnostics);
        body.Children.Add(actions);

        var feedback = Text("", 14, "#52647D", new(0, 12, 0, 8));
        AutomationProperties.SetLiveSetting(feedback, AutomationLiveSetting.Polite);
        body.Children.Add(feedback);
        diagnostics.Click += (_, _) =>
        {
            try
            {
                var directory = Directory.CreateDirectory(WindowsDiagnostics.DirectoryPath);
                using var explorer = Process.Start(new ProcessStartInfo(directory.FullName) { UseShellExecute = true });
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception)
            {
                feedback.Text = "无法打开诊断日志目录。";
            }
        };
        var progressBar = new ProgressBar
        {
            Minimum = 0, Maximum = 100, Height = 7, Margin = new(0, 4, 0, 10),
            Visibility = Visibility.Collapsed
        };
        AutomationProperties.SetName(progressBar, "更新下载进度");
        body.Children.Add(progressBar);
        var releaseHeading = Text("", 16, margin: new(0, 10, 0, 6));
        var releaseNotes = Text("", 14);
        var notesBox = new ScrollViewer
        {
            Content = releaseNotes, MaxHeight = 200, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            Visibility = Visibility.Collapsed
        };
        AutomationProperties.SetName(notesBox, "更新说明");
        body.Children.Add(releaseHeading);
        body.Children.Add(notesBox);

        string lastMessage = "";
        void Refresh()
        {
            bool busy = updates.Checking || updates.Downloading;
            bool offline = desktop.OfflineMode;
            check.IsEnabled = !offline && updates.UnavailableReason == null && !busy;
            download.IsEnabled = !busy;
            progressBar.Visibility = updates.Downloading ? Visibility.Visible : Visibility.Collapsed;
            progressBar.Value = updates.Progress;
            string message = offline ? "纯离线模式已开启，关闭并联网后可检查更新。"
                : updates.UnavailableReason ?? updates.Message;
            if (message != lastMessage)
            {
                lastMessage = message;
                feedback.Text = message;
                UIElementAutomationPeer.FromElement(feedback)?.RaiseAutomationEvent(AutomationEvents.LiveRegionChanged);
            }
            var available = updates.Available;
            download.Visibility = !offline && available != null && !updates.Downloaded ? Visibility.Visible : Visibility.Collapsed;
            restart.Visibility = !offline && updates.Downloaded ? Visibility.Visible : Visibility.Collapsed;
            releaseHeading.Text = offline || available == null ? "" : $"新版本 {available.TargetFullRelease.Version}";
            notesBox.Visibility = offline || available == null ? Visibility.Collapsed : Visibility.Visible;
            releaseNotes.Text = offline || available == null ? "" : (string.IsNullOrWhiteSpace(available.TargetFullRelease.NotesMarkdown)
                ? "此版本没有附带更新说明。"
                : available.TargetFullRelease.NotesMarkdown);
        }

        check.Click += async (_, _) => await updates.CheckAsync(manual: true);
        download.Click += async (_, _) =>
        {
            await updates.DownloadAsync();
            if (updates.Downloaded && body.IsLoaded && Owner is MainWindow window)
            {
                try
                {
                    await window.RestartForUpdateAsync(updates.Apply);
                }
                catch (UpdatePreparationException error)
                {
                    feedback.Text = error.Message;
                }
            }
        };
        restart.Click += async (_, _) =>
        {
            if (Owner is not MainWindow window) return;
            try
            {
                await window.RestartForUpdateAsync(updates.Apply);
            }
            catch (UpdatePreparationException error)
            {
                feedback.Text = error.Message;
            }
        };
        updates.Changed += Refresh;
        body.Unloaded += (_, _) => updates.Changed -= Refresh;
        Refresh();
    }

    static string SignatureSummary()
    {
        try
        {
            using var certificate = System.Security.Cryptography.X509Certificates.X509Certificate.CreateFromSignedFile(
                Environment.ProcessPath!);
            return $"程序签名：已签名 · {certificate.Subject}";
        }
        catch
        {
            return "程序签名：未签名（Windows 可能提示“未知发布者”；请从下载页核对 SHA-256 或 GitHub 源码）。";
        }
    }
}
