using System;
using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using AwesomeInterview.NativeDemo.Data;
using Forms = System.Windows.Forms;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SettingsPage
{
    void ShowStorageSettings(StackPanel body)
    {
        body.Children.Add(Text("存储行为", 19, margin: new(0, 0, 0, 8)));
        body.Children.Add(Text("选择安装位置和本机数据目录。数据目录会保存账号缓存、同步队列、日志和桌面设置；迁移后自动重启。",
            13, "#64748B", new(0, 0, 0, 18)));

        body.Children.Add(Text("安装目录", 15, margin: new(0, 0, 0, 4)));
        body.Children.Add(Text(InstallRoot(), 13, "#52647D", new(0, 0, 0, 6)));
        body.Children.Add(Button("重新安装到其他目录…", ChangeInstallDirectory));
        body.Children.Add(Text("会下载当前版本安装包并重新运行安装程序，安装完成后自动重启。安装程序由 Velopack 管理。",
            12, "#8492A6", new(0, 6, 0, 18)));

        body.Children.Add(Text("数据目录", 15, margin: new(0, 0, 0, 4)));
        body.Children.Add(Text(AppPaths.Root, 13, "#52647D", new(0, 0, 0, 6)));
        var actions = new WrapPanel();
        actions.Children.Add(Button("打开数据目录", () => OpenPath(AppPaths.Root)));
        actions.Children.Add(Button("更换数据目录…", ChangeDataDirectory));
        body.Children.Add(actions);
        body.Children.Add(Text("更换时会复制当前数据到新目录；原目录保留，可手动删除。应用随后自动重启。",
            12, "#8492A6", new(0, 6, 0, 18)));

        body.Children.Add(Text("快捷入口", 15, margin: new(0, 0, 0, 6)));
        body.Children.Add(Button("打开随身日程", desktop.ShowPortable));
    }

    static string InstallRoot()
    {
        string process = Environment.ProcessPath ?? AppContext.BaseDirectory;
        string current = Path.GetDirectoryName(process) ?? AppContext.BaseDirectory;
        return Path.GetFileName(current).Equals("current", StringComparison.OrdinalIgnoreCase)
            ? Path.GetDirectoryName(current) ?? current
            : current;
    }

    static void OpenPath(string path)
    {
        try { Process.Start(new ProcessStartInfo("explorer.exe", $"\"{path}\"") { UseShellExecute = true }); } catch { }
    }

    static string FullPath(string path) => Path.GetFullPath(path).TrimEnd(Path.DirectorySeparatorChar);

    void ChangeDataDirectory()
    {
        using var picker = new Forms.FolderBrowserDialog
        {
            Description = "选择数据存储目录", UseDescriptionForTitle = true, SelectedPath = AppPaths.Root
        };
        if (picker.ShowDialog() != Forms.DialogResult.OK) return;
        string source = FullPath(AppPaths.Root);
        string target = FullPath(picker.SelectedPath);
        if (target == source) return;
        if (target.StartsWith(source + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
        {
            Status.Text = "新目录不能位于当前数据目录内部。";
            return;
        }
        if (!Confirm("更换数据目录", $"将当前数据复制到：\n{target}\n\n完成后应用会自动重启。是否继续？", "迁移并重启", "取消")) return;
        Run(async () =>
        {
            try
            {
                Status.Text = "正在保存本机数据…";
                await Repository.FlushSyncAsync();
                desktop.SavePreferences();
                Status.Text = "正在复制数据…";
                AppPaths.CopyDirectory(source, target);
                AppPaths.SetRoot(target);
                RestartApp();
            }
            catch (Exception error) when (WorkspaceRepository.Expected(error) || error is IOException or UnauthorizedAccessException)
            {
                Status.Text = $"迁移失败：{error.Message}";
            }
        });
    }

    void ChangeInstallDirectory()
    {
        if (desktop.OfflineMode)
        {
            Status.Text = "纯离线模式已开启，关闭并联网后再重新安装。";
            return;
        }
        using var picker = new Forms.FolderBrowserDialog
        {
            Description = "选择新的安装目录", UseDescriptionForTitle = true, SelectedPath = InstallRoot()
        };
        if (picker.ShowDialog() != Forms.DialogResult.OK) return;
        string target = FullPath(picker.SelectedPath);
        if (!Confirm("重新安装", $"将下载当前版本安装包并安装到：\n{target}\n\n应用会先退出，安装完成后自动重启。是否继续？", "重新安装", "取消")) return;
        Run(async () =>
        {
            try
            {
                string version = WindowsUpdater.Version;
                string url = $"https://cfr2.hunaochufang.xyz/win/AwesomeSchedule-Windows-{version}-x64.msi";
                string msi = Path.Combine(Path.GetTempPath(), $"AwesomeSchedule-{version}-{Guid.NewGuid():N}.msi");
                Status.Text = "正在下载安装包…";
                using (var http = new HttpClient { Timeout = TimeSpan.FromMinutes(10) })
                {
                    http.DefaultRequestHeaders.UserAgent.ParseAdd("AwesomeSchedule-Windows/1.0");
                    byte[] bytes = await http.GetByteArrayAsync(url);
                    await File.WriteAllBytesAsync(msi, bytes);
                }
                string helper = Path.Combine(Path.GetTempPath(), $"AwesomeSchedule-reinstall-{Guid.NewGuid():N}.cmd");
                string launcher = Path.Combine(target, "Awesome Schedule.exe");
                string fallback = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "AwesomeInterviewWindows", "Awesome Schedule.exe");
                File.WriteAllText(helper, string.Join("\r\n", new[]
                {
                    "@echo off",
                    "timeout /t 4 /nobreak >nul",
                    $"msiexec /i \"{msi}\" /qb INSTALLDIR=\"{target}\" /norestart",
                    $"if exist \"{launcher}\" (start \"\" \"{launcher}\") else (start \"\" \"{fallback}\")",
                    "del \"%~f0\" >nul 2>nul"
                }));
                Process.Start(new ProcessStartInfo("cmd.exe", $"/c \"{helper}\"") { UseShellExecute = true, WindowStyle = ProcessWindowStyle.Hidden });
                Application.Current.Shutdown();
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or HttpRequestException or TaskCanceledException)
            {
                Status.Text = $"下载安装包失败：{error.Message}";
            }
        });
    }

    static void RestartApp()
    {
        string executable = Environment.ProcessPath ?? throw new InvalidOperationException("找不到当前程序路径。");
        // Start after this process releases the single-instance mutex.
        string helper = Path.Combine(Path.GetTempPath(), $"AwesomeSchedule-restart-{Guid.NewGuid():N}.cmd");
        File.WriteAllText(helper, string.Join("\r\n", new[]
        {
            "@echo off",
            "timeout /t 2 /nobreak >nul",
            $"start \"\" \"{executable}\"",
            "del \"%~f0\" >nul 2>nul"
        }));
        Process.Start(new ProcessStartInfo("cmd.exe", $"/c \"{helper}\"") { UseShellExecute = true, WindowStyle = ProcessWindowStyle.Hidden });
        Application.Current.Shutdown();
    }
}
