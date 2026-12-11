using System;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

public sealed partial class MainWindow
{
    readonly ColumnDefinition sidebarColumn = new() { Width = new(224) };
    readonly List<(Button Button, TextBlock Caption)> sidebarLinks = [];
    DockPanel sidebar = null!;
    Panel sidebarBrand = null!;
    Button sidebarToggle = null!;
    Button sidebarAccount = null!;

    Border BuildSidebar(StackPanel links)
    {
        sidebar = new DockPanel();
        var header = new DockPanel { Margin = new(0, 0, 0, 24) };
        sidebarToggle = Button("", () =>
        {
            bool collapsed = !desktop.SidebarCollapsed;
            if (desktop.SaveSidebarCollapsed(collapsed)) SetSidebarCollapsed(collapsed);
        });
        sidebarToggle.Width = 38;
        sidebarToggle.MinHeight = 36;
        sidebarToggle.Margin = new(0);
        sidebarToggle.Padding = new(0);
        DockPanel.SetDock(sidebarToggle, Dock.Right);
        header.Children.Add(sidebarToggle);

        var brand = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        brand.Children.Add(new Image
        {
            Source = new BitmapImage(new Uri("pack://application:,,,/Assets/logo2.png")),
            Width = 30, Height = 30, Margin = new(0, 0, 8, 0)
        });
        brand.Children.Add(new TextBlock
        {
            Text = "Awesome\nSchedule", FontSize = 15, FontWeight = FontWeights.SemiBold
        });
        sidebarBrand = brand;
        header.Children.Add(brand);
        DockPanel.SetDock(header, Dock.Top);
        sidebar.Children.Add(header);

        var bottom = new StackPanel { Margin = new(0, 10, 0, 0) };
        connectionLabel.Margin = new(8, 0, 0, 2);
        bottom.Children.Add(connectionLabel);
        sidebarAccount = BuildSidebarLink("账号", "\uE77B", ShowAccount);
        bottom.Children.Add(sidebarAccount);
        DockPanel.SetDock(bottom, Dock.Bottom);
        sidebar.Children.Add(bottom);
        sidebar.Children.Add(new ScrollViewer
        {
            Content = links, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, Focusable = false
        });
        return new Border
        {
            Background = Brushes.White, BorderBrush = Brush("#E4EAF2"),
            BorderThickness = new(0, 0, 1, 0), Child = sidebar
        };
    }

    void SetSidebarCollapsed(bool collapsed)
    {
        sidebarColumn.Width = new(collapsed ? 72 : 224);
        sidebar.Margin = collapsed ? new(11, 24, 11, 18) : new(18, 24, 18, 18);
        sidebarBrand.Visibility = connectionLabel.Visibility = collapsed ? Visibility.Collapsed : Visibility.Visible;
        sidebarToggle.Width = collapsed ? 49 : 38;
        sidebarToggle.Content = SidebarGlyph(collapsed ? "\uE76C" : "\uE76B");
        string action = collapsed ? "展开侧栏" : "折叠侧栏";
        sidebarToggle.ToolTip = action;
        AutomationProperties.SetName(sidebarToggle, action);
        foreach (var (button, caption) in sidebarLinks)
        {
            caption.Visibility = collapsed ? Visibility.Collapsed : Visibility.Visible;
            button.HorizontalContentAlignment = collapsed ? HorizontalAlignment.Center : HorizontalAlignment.Left;
            button.Padding = collapsed ? new(0, 10, 0, 10) : new(12, 10, 12, 10);
        }
        UpdateSidebarAccountStatus();
    }

    void UpdateSidebarAccountStatus()
    {
        sidebarAccount.ToolTip = $"账号 · {connectionLabel.Text}";
        AutomationProperties.SetHelpText(sidebarAccount, connectionLabel.Text);
    }

    Button BuildSidebarLink(string title, string icon, Action action)
    {
        var button = Button(title, () => Navigate(action));
        button.Tag = title;
        button.Background = Brushes.Transparent;
        button.BorderBrush = Brushes.Transparent;
        button.Margin = new(0, 2, 0, 2);
        button.MinHeight = 42;
        button.ToolTip = title;
        AutomationProperties.SetName(button, title);
        var row = new StackPanel { Orientation = Orientation.Horizontal };
        var glyph = SidebarGlyph(icon);
        glyph.Width = 24;
        row.Children.Add(glyph);
        var caption = new TextBlock { Text = title, Margin = new(6, 0, 0, 0), VerticalAlignment = VerticalAlignment.Center };
        row.Children.Add(caption);
        button.Content = row;
        sidebarLinks.Add((button, caption));
        return button;
    }

    Button AddNav(Panel parent, string title, string icon, Action action)
    {
        var button = BuildSidebarLink(title, icon, action);
        nav.Add(button);
        parent.Children.Add(button);
        return button;
    }

    static TextBlock SidebarGlyph(string value) => new()
    {
        Text = value, FontFamily = new("Segoe MDL2 Assets"), FontSize = 17,
        TextAlignment = TextAlignment.Center, VerticalAlignment = VerticalAlignment.Center
    };
}
