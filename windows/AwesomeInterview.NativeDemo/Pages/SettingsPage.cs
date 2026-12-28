using System;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class SettingsPage(MainWindow shell, WorkspaceProfile accountProfile, DesktopIntegration desktop, UpdateCoordinator updates, Action showToday) : WorkspacePage(shell)
{
    static readonly string[] SectionOrder = ["账号", "日程偏好", "离线与同步", "桌面行为", "存储行为", "关于与版本"];
    string category = "账号";

    internal void ShowSettings(string category)
    {
        this.category = Array.IndexOf(SectionOrder, category) >= 0 ? category : SectionOrder[0];
        ShowSettings();
    }

    internal void ShowSettings()
    {
        Begin(PageRoute.Settings, "设置与版本", "偏好设置", "账号、日程与行为");

        var layout = new Grid();
        layout.ColumnDefinitions.Add(new() { Width = new(166) });
        layout.ColumnDefinitions.Add(new());

        var categories = new StackPanel { Margin = new(0, 0, 24, 0) };
        foreach (string label in SectionOrder)
        {
            var entry = Button(label, () =>
            {
                category = label;
                ShowSettings();
            });
            entry.HorizontalContentAlignment = HorizontalAlignment.Left;
            entry.Background = Brushes.Transparent;
            entry.BorderBrush = Brushes.Transparent;
            entry.BorderThickness = new Thickness(0);
            entry.Padding = new Thickness(14, 9, 14, 9);
            entry.Margin = new Thickness(0, 2, 0, 2);
            entry.MinHeight = 38;
            entry.FontSize = 14;
            if (label == category)
            {
                entry.Background = Brush("#E9F0FF");
                entry.Foreground = Brush("#2357CE");
                entry.FontWeight = FontWeights.SemiBold;
            }
            AutomationProperties.SetItemStatus(entry, label == category ? "当前分类" : "");
            categories.Children.Add(entry);
        }
        if (categories.Children.Count > 0 && categories.Children[categories.Children.Count - 1] is Button aboutEntry)
            shell.AttachUpdateDot(aboutEntry);
        layout.Children.Add(categories);

        // Only the selected category is rendered on the right, matching the earlier
        // one-page-per-category settings layout.
        var body = new StackPanel { MaxWidth = 640, HorizontalAlignment = HorizontalAlignment.Stretch };
        Grid.SetColumn(body, 1);
        layout.Children.Add(body);
        switch (category)
        {
            case "账号": ShowProfileSettings(body); break;
            case "日程偏好": ShowWorkdaySettings(body); break;
            case "离线与同步": ShowOfflineSettings(body); break;
            case "桌面行为": desktop.AddSettings(body); break;
            case "存储行为": ShowStorageSettings(body); break;
            default: ShowWindowsUpdates(body); break;
        }
        Content.Children.Add(Surface(layout, new(26)));
    }

    void ShowOfflineSettings(StackPanel body)
    {
        body.Children.Add(Text("离线与同步", 19, margin: new(0, 0, 0, 8)));
        body.Children.Add(Text("纯离线模式只使用本机缓存和待同步队列，不连接网络。关闭并联网后会补传本机修改。", 13, "#64748B", new(0, 0, 0, 8)));
        body.Children.Add(Text("多端同步（Web、Android、其他电脑）、面经广场、模型解析、简历与图片上传、版本更新都需要关闭纯离线模式并联网后使用。", 13, "#64748B", new(0, 0, 0, 18)));
        bool offline = desktop.OfflineMode;
        var state = Text(offline
            ? "当前：纯离线模式。不会发起网络请求；多端同步已暂停。"
            : Repository.Current == null
                ? "当前：未登录。首次使用纯离线模式前，需要先联网登录一次并生成缓存。"
                : "当前：在线，多端同步可用。开启纯离线模式后不会发起网络请求。",
            14, offline ? "#A85B23" : "#52627D", new(0, 0, 0, 12));
        body.Children.Add(state);

        var toggle = new CheckBox
        {
            Content = "纯离线模式", IsChecked = offline, Margin = new(0, 4, 0, 8),
            IsEnabled = Repository.Current != null || offline
        };
        body.Children.Add(toggle);
        if (Repository.Current == null && !offline)
            body.Children.Add(Text("还没有可用的本机缓存：请先在下方「账号」登录一次。", 12, "#8492A6", new(0, 0, 0, 8)));
        if (Repository.PendingSyncCount > 0)
            body.Children.Add(Text($"本机有 {Repository.PendingSyncCount} 项修改待同步；关闭纯离线模式并联网后会按顺序补传。", 12, "#8492A6", new(0, 0, 0, 8)));
        var feedback = Text("", 13, "#52627D", new(0, 4, 0, 0));
        body.Children.Add(feedback);

        toggle.Click += (_, _) =>
        {
            bool want = toggle.IsChecked == true;
            if (want == desktop.OfflineMode) return;
            if (want && Repository.Current == null)
            {
                toggle.IsChecked = false;
                feedback.Text = "纯离线模式需要先联网登录一次，生成可用的本机缓存。";
                return;
            }
            if (want && Repository.HasPendingSync && !Confirm("开启纯离线模式",
                    $"本机还有 {Repository.PendingSyncCount} 项修改尚未同步。开启后只使用本机缓存，关闭并联网后再补传。", "开启", "返回"))
            {
                toggle.IsChecked = false;
                return;
            }
            toggle.IsEnabled = false;
            feedback.Text = want ? "正在切换到纯离线模式…" : "正在恢复连接并补传本机修改…";
            Run(async () =>
            {
                try
                {
                    await desktop.SetOfflineModeAsync(want);
                    Status.Text = want ? "纯离线模式已开启：不会连接网络。" : "已关闭纯离线模式，正在联网同步。";
                    ShowSettings("离线与同步");
                }
                catch (Exception error) when (WorkspaceRepository.Expected(error))
                {
                    toggle.IsEnabled = true;
                    toggle.IsChecked = desktop.OfflineMode;
                    feedback.Text = WorkspaceRepository.Explain(error);
                }
            });
        };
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
        var view = Content;
        string shownCategory = category;
        bool IsCurrentView() => Route == PageRoute.Settings && Content == view && category == shownCategory;
        body.Children.Add(Text("账号", 19, margin: new(0, 0, 0, 16)));
        if (Repository.Current == null || Repository.RequiresSignIn)
        {
            ShowLoginForm(body);
            StatsDashboard.Add(body, Repository, IsCurrentView, Run);
            return;
        }
        if (accountProfile.Value is not { } profile)
        {
            LoadProfile(body, "正在获取账号信息…", "连接后可查看和修改账号信息。", "重新加载账号信息");
            AddLogoutButton(body);
            StatsDashboard.Add(body, Repository, IsCurrentView, Run);
            return;
        }

        body.Children.Add(Text("邮箱（不可修改）", 12, "#8492A6"));
        body.Children.Add(Text(profile.Email ?? "未绑定邮箱", 14, margin: new(0, 6, 0, 18)));

        body.Children.Add(Text("公开显示的用户名"));
        string displayName = profile.EffectiveName;
        var nameView = new Border
        {
            Background = Brush("#F8FAFC"), BorderBrush = Brush("#E2E8F2"), BorderThickness = new(1),
            CornerRadius = new(8), Padding = new(12, 10, 12, 10), MinHeight = 42,
            Child = new TextBlock
            {
                Text = displayName, FontSize = 15, Foreground = Brush("#192C46"),
                VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis
            }
        };
        var nameBox = new TextBox
        {
            Text = displayName, MaxLength = 40, Margin = new(0), MinHeight = 42, Visibility = Visibility.Collapsed
        };
        var fieldHost = new Grid();
        fieldHost.Children.Add(nameView);
        fieldHost.Children.Add(nameBox);
        var editActions = new StackPanel { Orientation = Orientation.Horizontal, Visibility = Visibility.Collapsed, Margin = new(0, 0, 0, 10) };
        Button edit = null!;
        edit = Button("编辑", () =>
        {
            if (!Repository.Online)
            {
                Status.Text = "离线时不能修改用户名，请连接网络后重试。";
                return;
            }
            nameView.Visibility = Visibility.Collapsed;
            nameBox.Visibility = Visibility.Visible;
            edit.Visibility = Visibility.Collapsed;
            editActions.Visibility = Visibility.Visible;
            nameBox.Focus();
            nameBox.SelectAll();
        });
        edit.Margin = new(10, 0, 0, 0);
        edit.MinWidth = 78;
        edit.IsEnabled = Repository.Online;
        edit.ToolTip = Repository.Online ? "编辑公开显示的用户名" : "离线时不能修改用户名";
        var row = new Grid { Margin = new(0, 8, 0, 6) };
        row.ColumnDefinitions.Add(new());
        row.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
        row.Children.Add(fieldHost);
        Grid.SetColumn(edit, 1);
        row.Children.Add(edit);
        body.Children.Add(row);

        var feedback = Text("", 13, "#52627D", new(0, 0, 0, 8));
        var hint = Text(string.IsNullOrWhiteSpace(profile.DisplayName) ? "账号尚未设置昵称，保存后会同步此用户名。" : "",
            12, "#64748B", new(0, 0, 0, 10));
        body.Children.Add(hint);
        body.Children.Add(feedback);

        Button save = null!;
        save = Button("保存", () => Run(async () =>
        {
            string value = nameBox.Text.Trim();
            if (value.Length == 0)
            {
                feedback.Text = "用户名不能为空。";
                return;
            }
            save.IsEnabled = false;
            try
            {
                await accountProfile.SaveNameAsync(value);
                Status.Text = "用户名已同步，广场将显示新名称。";
                ShowSettings("账号");
            }
            catch (Exception error) when (WorkspaceRepository.Expected(error))
            {
                feedback.Text = WorkspaceRepository.Explain(error);
            }
            finally
            {
                save.IsEnabled = Repository.Online;
            }
        }));
        save.IsEnabled = Repository.Online;
        var cancel = Button("取消", () =>
        {
            nameBox.Text = displayName;
            nameView.Visibility = Visibility.Visible;
            nameBox.Visibility = Visibility.Collapsed;
            edit.Visibility = Visibility.Visible;
            editActions.Visibility = Visibility.Collapsed;
            feedback.Text = "";
        });
        editActions.Children.Add(save);
        editActions.Children.Add(cancel);
        body.Children.Add(editActions);

        body.Children.Add(Button("重新读取账号资料", () =>
        {
            accountProfile.Invalidate();
            ShowSettings("账号");
        }));
        AddLogoutButton(body);
        StatsDashboard.Add(body, Repository, IsCurrentView, Run);
    }

    void AddLogoutButton(StackPanel body)
    {
        body.Children.Add(Text("退出登录", 15, margin: new(0, 22, 0, 6)));
        body.Children.Add(Text("退出后会清除本机缓存和待同步草稿；再次使用需要重新登录并联网。", 12, "#8492A6", new(0, 0, 0, 8)));
        var logout = Button("退出登录", () =>
        {
            if (Repository.HasPendingSync)
            {
                if (!Confirm("退出登录", $"还有 {Repository.PendingSyncCount} 项本机修改尚未同步，退出会删除这些草稿。", "仍然退出", "取消")) return;
            }
            else if (!Confirm("退出登录", "退出后会清除本机缓存与待同步草稿；再次使用需要重新登录。", "退出登录", "取消")) return;
            Run(async () =>
            {
                try
                {
                    await Repository.LogoutAsync();
                    if (desktop.OfflineMode) await desktop.SetOfflineModeAsync(false);
                    Status.Text = "已退出登录，本机缓存已清除。";
                    ShowSettings("账号");
                }
                catch (Exception error) when (WorkspaceRepository.Expected(error))
                {
                    Status.Text = WorkspaceRepository.Explain(error);
                }
            });
        });
        logout.Foreground = Brush("#B42332");
        logout.BorderBrush = Brush("#F1C4C8");
        logout.HorizontalAlignment = HorizontalAlignment.Left;
        body.Children.Add(logout);
    }

    void ShowLoginForm(StackPanel body)
    {
        body.Children.Add(Text("使用与 Web 相同的账号。登录后同步日程、待办与面经。", 13, "#64748B", new(0, 0, 0, 16)));
        if (Repository.RequiresSignIn)
            body.Children.Add(Text("登录已过期，重新登录后可继续同步。", 14, "#B42332", new(0, 0, 0, 12)));

        var name = new TextBox { MinWidth = 360 };
        var password = new LoginPasswordField();
        var remember = new CheckBox { Content = "在此电脑记住密码", Margin = new(0, 0, 0, 12) };
        var feedback = Text("", 14, "#B42332");

        body.Children.Add(Text("邮箱或用户名"));
        body.Children.Add(name);
        body.Children.Add(Text("密码"));
        body.Children.Add(password);
        body.Children.Add(remember);
        body.Children.Add(feedback);

        bool submitting = false;
        Button login = null!;
        login = Button("登录账号", () =>
        {
            if (submitting) return;
            string identifier = name.Text.Trim();
            string secret = password.Password;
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

        if (Repository.Current != null && Repository.RequiresSignIn)
            AddLogoutButton(body);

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
                    ShowSettings(category);
            }
            catch (Exception error) when (WorkspaceRepository.Expected(error))
            {
                message.Text = WorkspaceRepository.Explain(error);
                body.Children.Add(Button(retryText, () => ShowSettings(category)));
            }
        });
    }
}
