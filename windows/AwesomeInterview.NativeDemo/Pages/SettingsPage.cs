using System;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SettingsPage(MainWindow shell, WorkspaceProfile accountProfile, DesktopIntegration desktop, UpdateCoordinator updates, Action showToday) : WorkspacePage(shell)
{
    string category = "账号";

    internal void ShowSettings(string category)
    {
        this.category = category;
        ShowSettings();
    }

    internal void ShowSettings()
    {
        Begin(PageRoute.Settings, "设置与版本", "偏好设置", "账号、日程与桌面行为");
        var layout = new Grid();
        layout.ColumnDefinitions.Add(new() { Width = new(166) });
        layout.ColumnDefinitions.Add(new());

        var categories = new StackPanel { Margin = new(0, 0, 24, 0) };
        foreach (string label in new[] { "账号", "日程偏好", "桌面行为", "存储行为", "关于与版本" })
        {
            var entry = Button(label, () =>
            {
                category = label;
                ShowSettings();
            });
            if (label == category) entry.Background = Brush("#E9F0FF");
            categories.Children.Add(entry);
        }
        if (categories.Children.Count > 0 && categories.Children[categories.Children.Count - 1] is Button aboutEntry)
            shell.AttachUpdateDot(aboutEntry);
        layout.Children.Add(categories);

        var body = new StackPanel { MaxWidth = 620, HorizontalAlignment = HorizontalAlignment.Stretch };
        Grid.SetColumn(body, 1);
        layout.Children.Add(body);
        switch (category)
        {
            case "账号":
                ShowProfileSettings(body);
                break;
            case "日程偏好":
                ShowWorkdaySettings(body);
                break;
            case "桌面行为":
                desktop.AddSettings(body);
                break;
            case "存储行为":
                ShowStorageSettings(body);
                break;
            default:
                ShowWindowsUpdates(body);
                break;
        }
        Content.Children.Add(Surface(layout, new(26)));
    }

    void ShowWorkdaySettings(StackPanel body)
    {
        body.Children.Add(Text("默认工作时段", 19));
        body.Children.Add(Text("只选日期的新日程使用该起止时刻。格式为 HH:mm，同一天内结束须晚于开始。",
            13, "#64748B", new(0, 10, 0, 18)));
        if (accountProfile.Value is not { } profile)
        {
            LoadProfile(body, "正在读取…", "连接后可设置工作时段。", "重新读取");
            return;
        }

        body.Children.Add(Text("开始时间"));
        var start = new TextBox { Text = profile.WorkdayStart, MaxLength = 5 };
        body.Children.Add(start);
        body.Children.Add(Text("结束时间"));
        var end = new TextBox { Text = profile.WorkdayEnd, MaxLength = 5 };
        body.Children.Add(end);
        var feedback = Text("", 13);
        body.Children.Add(feedback);
        var save = Button("保存工作时段", () => Run(async () =>
        {
            try
            {
                string startValue = start.Text.Trim();
                string endValue = end.Text.Trim();
                var result = await accountProfile.SaveHoursAsync(accountProfile.Value?.EffectiveName ?? profile.EffectiveName,
                    startValue, endValue);
                feedback.Text = result.WorkdayStart == startValue && result.WorkdayEnd == endValue
                    ? "已同步，下次新增日程生效。" : "服务器未保存该时段，请更新服务端后重试。";
            }
            catch (Exception error) when (WorkspaceRepository.Expected(error))
            {
                feedback.Text = WorkspaceRepository.Explain(error);
            }
        }));
        save.IsEnabled = Repository.Online;
        save.HorizontalAlignment = HorizontalAlignment.Left;
        body.Children.Add(save);
    }

    void ShowProfileSettings(StackPanel body)
    {
        body.Children.Add(Text("账号", 19, margin: new(0, 0, 0, 16)));
        if (Repository.Current == null || Repository.RequiresSignIn)
        {
            ShowLoginForm(body);
            return;
        }
        if (accountProfile.Value is not { } profile)
        {
            LoadProfile(body, "正在获取账号信息…", "连接后可查看和修改账号信息。", "重新加载账号信息");
            return;
        }

        body.Children.Add(Text("邮箱（不可修改）", 12, "#8492A6"));
        body.Children.Add(Text(profile.Email ?? "未绑定邮箱", 14, margin: new(0, 6, 0, 18)));
        body.Children.Add(Text("公开显示的用户名"));
        var name = new TextBox { Text = profile.EffectiveName, MaxLength = 40 };
        body.Children.Add(name);
        if (string.IsNullOrWhiteSpace(profile.DisplayName))
            body.Children.Add(Text("账号尚未设置昵称，保存后会同步此用户名。", 12, "#64748B"));
        body.Children.Add(Button("重新读取账号资料", () =>
        {
            accountProfile.Invalidate();
            ShowSettings();
        }));
        var save = Button("保存用户名", () => Run(async () =>
        {
            await accountProfile.SaveNameAsync(name.Text.Trim());
            Status.Text = "用户名已同步，广场将显示新名称。";
        }));
        save.IsEnabled = Repository.Online;
        body.Children.Add(save);
    }

    void ShowLoginForm(StackPanel body)
    {
        body.Children.Add(Text("使用与 Web 相同的账号。登录后同步日程、待办与面经。", 13, "#64748B", new(0, 0, 0, 16)));
        if (Repository.RequiresSignIn)
            body.Children.Add(Text("登录已过期，重新登录后可继续同步。", 14, "#B42332", new(0, 0, 0, 12)));

        var name = new TextBox { MinWidth = 360 };
        var password = new PasswordBox { Padding = new(12), Margin = new(0, 8, 0, 10), FontSize = 16 };
        var visible = new TextBox { Padding = new(12), Margin = new(0, 8, 0, 10), FontSize = 16, Visibility = Visibility.Collapsed };
        var remember = new CheckBox { Content = "在此电脑记住密码", Margin = new(0, 0, 0, 12) };
        var feedback = Text("", 14, "#B42332");

        body.Children.Add(Text("邮箱或用户名"));
        body.Children.Add(name);
        body.Children.Add(Text("密码"));
        var passwordRow = new DockPanel();
        Button toggle = null!;
        toggle = Button("显示", () =>
        {
            if (visible.Visibility == Visibility.Visible)
            {
                password.Password = visible.Text;
                visible.Visibility = Visibility.Collapsed;
                password.Visibility = Visibility.Visible;
                toggle.Content = "显示";
            }
            else
            {
                visible.Text = password.Password;
                password.Visibility = Visibility.Collapsed;
                visible.Visibility = Visibility.Visible;
                toggle.Content = "隐藏";
            }
        });
        toggle.MinWidth = 64;
        DockPanel.SetDock(toggle, Dock.Right);
        passwordRow.Children.Add(toggle);
        passwordRow.Children.Add(password);
        passwordRow.Children.Add(visible);
        body.Children.Add(passwordRow);
        body.Children.Add(remember);
        body.Children.Add(feedback);

        bool submitting = false;
        Button login = null!;
        login = Button("登录账号", () =>
        {
            if (submitting) return;
            string identifier = name.Text.Trim();
            string secret = visible.Visibility == Visibility.Visible ? visible.Text : password.Password;
            if (identifier.Length == 0)
            {
                feedback.Text = "请填写邮箱或用户名。";
                return;
            }
            if (identifier.Contains('@') && !Regex.IsMatch(identifier, @"^[^\s@]+@[^\s@]+\.[^\s@]+$"))
            {
                feedback.Text = "请输入有效的邮箱地址。";
                return;
            }
            if (secret.Length < 6 || secret.Length > 20)
            {
                feedback.Text = "密码须为 6 至 20 个字符。";
                return;
            }
            string server = Repository.Api?.Server.AbsoluteUri ?? "https://schedule.hunaochufang.xyz/";
            bool shouldRemember = remember.IsChecked == true;
            Run(async () =>
            {
                submitting = true;
                login.IsEnabled = false;
                feedback.Text = "正在连接…";
                try
                {
                    await Repository.LoginAsync(server, identifier, secret, shouldRemember);
                    password.Clear();
                    visible.Clear();
                    showToday();
                }
                catch (Exception error) when (WorkspaceRepository.Expected(error))
                {
                    feedback.Text = WorkspaceRepository.Explain(error);
                }
                finally
                {
                    submitting = false;
                    login.IsEnabled = true;
                }
            });
        });
        login.HorizontalAlignment = HorizontalAlignment.Left;
        body.Children.Add(login);

        var currentView = Content;
        Run(async () =>
        {
            try
            {
                var saved = await Repository.ReadRememberedLoginAsync();
                if (Route != PageRoute.Settings || Content != currentView || saved == null) return;
                if (name.Text.Length == 0)
                {
                    name.Text = saved.Identifier;
                    remember.IsChecked = true;
                }
            }
            catch (Exception error) when (WorkspaceRepository.Expected(error))
            {
                // A damaged credential file simply leaves the fields empty.
            }
        });
    }

    void LoadProfile(StackPanel body, string loadingText, string offlineText, string retryText)
    {
        var message = Text(Repository.Online ? loadingText : offlineText, 14, "#64748B");
        body.Children.Add(message);
        if (!Repository.Online) return;

        var currentView = Content;
        Run(async () =>
        {
            try
            {
                await accountProfile.LoadAsync();
                if (Route == PageRoute.Settings && Content == currentView && accountProfile.Value != null)
                    ShowSettings();
            }
            catch (Exception error) when (WorkspaceRepository.Expected(error))
            {
                message.Text = WorkspaceRepository.Explain(error);
                body.Children.Add(Button(retryText, ShowSettings));
            }
        });
    }
}
