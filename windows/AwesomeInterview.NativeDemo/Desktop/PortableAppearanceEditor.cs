using System;
using System.Linq;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class DesktopIntegration
{
    event Action? portableAppearanceChanged;

    string EnsurePortableStyleFolder() => PortableAppearancePreset.EnsureFolder(
        Path.Combine(Path.GetDirectoryName(PreferencesPath)!, "PortableStyles"));

    bool ApplyPortablePreset(PortableAppearancePreset preset)
    {
        var previous = preferences;
        preferences = preset.Apply(preferences);
        bool saved = SavePreferences();
        if (!saved) preferences = previous;
        if (previous.PortableStyle?.GlassStrength > 0 && ActivePortableStyle.GlassStrength == 0)
            ClearPortableGlass(restoreInk: true);
        ApplyPortableAppearance();
        return saved;
    }

    void AddPortableStyleShortcuts(Panel body)
    {
        PortableAppearancePreset[] local;
        try { local = PortableAppearancePreset.ReadFolder(EnsurePortableStyleFolder()).ToArray(); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { local = []; }

        var row = new WrapPanel();
        var shortcuts = PortableAppearancePreset.BuiltIn.Select(builtIn =>
        {
            var preset = local.FirstOrDefault(item => item.FileName == builtIn.FileName) ?? builtIn;
            var button = CompactPortableButton(preset.Name, () => ApplyPortablePreset(preset));
            button.Margin = new(0, 0, 5, 4);
            row.Children.Add(button);
            return (preset, button);
        }).ToArray();

        void Refresh()
        {
            var current = preferences with { PortableStyle = ActivePortableStyle };
            foreach (var (preset, button) in shortcuts)
            {
                bool selected = preset.Apply(current) == current ||
                    (current.PortableStyleFile == null && (preset.Apply(current) with { PortableStyleFile = null }) == current);
                if (selected)
                {
                    button.Background = Brush("#EBF2FF");
                    button.Foreground = Brush("#2357CE");
                }
                else
                {
                    button.ClearValue(Control.BackgroundProperty);
                    button.ClearValue(Control.ForegroundProperty);
                }
                AutomationProperties.SetItemStatus(button, selected ? "当前样式" : "");
            }
        }

        row.Loaded += (_, _) => { portableAppearanceChanged += Refresh; Refresh(); };
        row.Unloaded += (_, _) => portableAppearanceChanged -= Refresh;
        body.Children.Add(row);
        Refresh();
    }

    void AddPortableStyleControls(Panel body)
    {
        var styles = new ComboBox { MinWidth = 148, MaxWidth = 320, HorizontalContentAlignment = HorizontalAlignment.Left };
        PortableAppearancePreset[] available = [];
        PortableAppearancePreset? Selected() => styles.SelectedIndex >= 0 && styles.SelectedIndex < available.Length
            ? available[styles.SelectedIndex] : null;
        AutomationProperties.SetName(styles, "随身日程样式");
        var status = Text("", 11, "#52647D");
        status.TextWrapping = TextWrapping.Wrap;
        status.Visibility = Visibility.Collapsed;
        void Report(string message)
        {
            status.Text = message;
            status.Visibility = Visibility.Visible;
        }
        void Apply(PortableAppearancePreset preset)
        {
            Report(ApplyPortablePreset(preset) ? $"已应用「{preset.Name}」" : "样式未保存，请检查目录权限或磁盘空间。");
        }

        void Reload(PortableAppearancePreset? selected = null)
        {
            var previous = Selected();
            try { available = PortableAppearancePreset.ReadFolder(EnsurePortableStyleFolder()).ToArray(); }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
                available = PortableAppearancePreset.BuiltIn.ToArray();
                Report("无法读取样式目录，已显示内置样式。");
            }
            var names = available.ToLookup(item => item.Name);
            styles.ItemsSource = available.Select(item => names[item.Name].Count() > 1
                ? $"{item.Name} · {Path.GetFileNameWithoutExtension(item.FileName)}" : item.Name).ToArray();
            var current = preferences with { PortableStyle = ActivePortableStyle };
            string? requested = selected?.FileName ?? previous?.FileName ?? preferences.PortableStyleFile;
            var selection = requested == null
                ? available.FirstOrDefault(item => item.Apply(current) with { PortableStyleFile = null } == current)
                    ?? available.FirstOrDefault(item => item.FileName == PortableAppearancePreset.DefaultFile)
                    ?? available.FirstOrDefault()
                : available.FirstOrDefault(item => item.FileName == requested);
            styles.SelectedIndex = Array.IndexOf(available, selection);
            if (selection == null) Report("选中的样式无法读取，请检查 JSON 或重新选择。");
        }
        Reload();

        var row = new WrapPanel();
        styles.Margin = new(0, 0, 5, 4);
        row.Children.Add(styles);
        void AddButton(string label, Action action)
        {
            var button = CompactPortableButton(label, action);
            button.Margin = new(0, 0, 5, 4);
            row.Children.Add(button);
        }
        void ApplySelection()
        {
            if (Selected() is { } selected) Apply(selected);
        }
        AddButton("应用", ApplySelection);
        AddButton("导入 JSON", () =>
        {
            var picker = new Microsoft.Win32.OpenFileDialog { Filter = "随身日程样式 (*.json)|*.json" };
            bool opened = portableDetailOpen;
            portableDetailOpen = true;
            portableFocusReset?.Stop();
            try
            {
                var owner = Window.GetWindow(body);
                if ((owner == null ? picker.ShowDialog() : picker.ShowDialog(owner)) != true) return;
            }
            finally
            {
                portableDetailOpen = opened;
                RestartPortableIdleTimer();
            }
            try
            {
                var imported = PortableAppearancePreset.Import(picker.FileName, EnsurePortableStyleFolder());
                Reload(imported);
                Apply(imported);
            }
            catch (JsonException error) { Report($"无法导入样式。{error.Message}"); }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException) { Report("无法读取或保存样式文件。"); }
        });
        AddButton("导出 JSON", () =>
        {
            var applied = available.FirstOrDefault(preset => preset.FileName == preferences.PortableStyleFile);
            var picker = new Microsoft.Win32.SaveFileDialog
            {
                Filter = "随身日程样式 (*.json)|*.json",
                DefaultExt = ".json",
                AddExtension = true,
                OverwritePrompt = true,
                FileName = applied?.FileName ?? "portable-style.json"
            };
            bool opened = portableDetailOpen;
            portableDetailOpen = true;
            portableFocusReset?.Stop();
            try
            {
                var owner = Window.GetWindow(body);
                if ((owner == null ? picker.ShowDialog() : picker.ShowDialog(owner)) != true) return;
            }
            finally
            {
                portableDetailOpen = opened;
                RestartPortableIdleTimer();
            }
            try
            {
                PortableAppearancePreset.Export(picker.FileName, applied?.Name ?? "自定义随身日程", preferences with
                {
                    PortableStyle = ActivePortableStyle,
                    PortableOpacity = PortableBackgroundOpacity,
                    PortableOverallOpacity = PortableOverallOpacity,
                    PortableBorderOpacity = PortableBorderOpacity,
                    PortableTextOpacity = PortableTextOpacity
                });
                Report("已导出当前外观。");
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException)
            {
                Report("无法保存样式文件，请检查目录权限或磁盘空间。");
            }
        });
        AddButton("打开目录", () =>
        {
            try { Process.Start(new ProcessStartInfo(EnsurePortableStyleFolder()) { UseShellExecute = true }); }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception)
            { Report("无法打开样式目录。"); }
        });
        AddButton("重新读取", () => { Reload(); ApplySelection(); });
        body.Children.Add(row);
        body.Children.Add(status);
    }

    void AddPortableTextModuleControl(Panel body)
    {
        var toggle = new CheckBox
        {
            Content = "文字自适应（根据背景调整字形颜色）",
            IsChecked = ActivePortableStyle.UsesAdaptiveText,
            Margin = new(0, 6, 0, 8)
        };
        void Refresh() => toggle.IsChecked = ActivePortableStyle.UsesAdaptiveText;
        toggle.Click += (_, _) =>
        {
            var previous = preferences;
            preferences = preferences with { PortableStyle = ActivePortableStyle with { AdaptiveText = toggle.IsChecked == true } };
            if (!SavePreferences()) preferences = previous;
            ApplyPortableAppearance();
            Refresh();
        };
        toggle.Loaded += (_, _) => { portableAppearanceChanged += Refresh; Refresh(); };
        toggle.Unloaded += (_, _) => portableAppearanceChanged -= Refresh;
        body.Children.Add(toggle);
    }

    void AddPortableLiquidToneControl(Panel body)
    {
        // Three side-by-side choices instead of a drop-down: the tone is a single pick among
        // three, so radio semantics give keyboard arrows, a clear selected state and an
        // accessible "selected" announcement without opening anything.
        var toneRow = new Grid { Margin = new(0, 0, 0, 8) };
        toneRow.ColumnDefinitions.Add(new() { Width = GridLength.Auto });
        for (int index = 0; index < 3; index++) toneRow.ColumnDefinitions.Add(new());
        var label = Text("玻璃色调", 12, margin: new(0, 0, 8, 0));
        label.VerticalAlignment = VerticalAlignment.Center;
        toneRow.Children.Add(label);
        (string Value, string Name)[] tones = [("light", "柔光浅色"), ("dark", "深色"), ("natural", "自然透色")];
        var buttons = new RadioButton[tones.Length];
        var template = LiquidToneButtonTemplate();
        bool refreshing = false;
        void RefreshTone()
        {
            refreshing = true;
            toneRow.Visibility = ActivePortableStyle.IsLiquidGlass ? Visibility.Visible : Visibility.Collapsed;
            string current = ActivePortableStyle.LiquidSettings.SurfaceTone;
            for (int index = 0; index < buttons.Length; index++)
            {
                bool selected = tones[index].Value == (current is "light" or "dark" ? current : "natural");
                buttons[index].IsChecked = selected;
                buttons[index].Foreground = Brush(selected ? "#FFFFFF" : "#263650");
                AutomationProperties.SetItemStatus(buttons[index], selected ? "当前色调" : "");
            }
            refreshing = false;
        }
        for (int index = 0; index < tones.Length; index++)
        {
            var (value, name) = tones[index];
            var button = new RadioButton
            {
                Content = name, Template = template, FontSize = 11, MinHeight = 25,
                Padding = new(7, 3, 7, 3), Margin = new(0, 0, 4, 0),
                Background = Brush("#FFFFFF"), Foreground = Brush("#263650"),
                BorderBrush = Brush("#DCE3ED"), BorderThickness = new(1),
                HorizontalContentAlignment = HorizontalAlignment.Center,
                VerticalContentAlignment = VerticalAlignment.Center, Cursor = Cursors.Hand
            };
            AutomationProperties.SetName(button, $"玻璃色调：{name}");
            button.Checked += (_, _) =>
            {
                if (refreshing || !ActivePortableStyle.IsLiquidGlass) return;
                var previous = preferences;
                var style = ActivePortableStyle;
                preferences = preferences with { PortableStyle = style with { LiquidGlass = style.LiquidSettings with { SurfaceTone = value } } };
                if (!SavePreferences()) preferences = previous;
                ApplyPortableAppearance();
                RefreshTone();
            };
            Grid.SetColumn(button, index + 1);
            toneRow.Children.Add(button);
            buttons[index] = button;
        }
        toneRow.Loaded += (_, _) => { portableAppearanceChanged += RefreshTone; RefreshTone(); };
        toneRow.Unloaded += (_, _) => portableAppearanceChanged -= RefreshTone;
        body.Children.Add(toneRow);
        RefreshTone();
    }

    static ControlTemplate LiquidToneButtonTemplate()
    {
        // Mirrors the app's flat rounded button: white secondary by default, blue primary
        // when selected, with hover, pressed, keyboard focus and disabled states.
        const string markup = """
            <ControlTemplate xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" TargetType="RadioButton">
              <Border x:Name="Surface" Background="{TemplateBinding Background}" BorderBrush="{TemplateBinding BorderBrush}" BorderThickness="{TemplateBinding BorderThickness}" CornerRadius="8" Padding="{TemplateBinding Padding}">
                <ContentPresenter HorizontalAlignment="{TemplateBinding HorizontalContentAlignment}" VerticalAlignment="{TemplateBinding VerticalContentAlignment}" RecognizesAccessKey="True"/>
              </Border>
              <ControlTemplate.Triggers>
                <Trigger Property="IsMouseOver" Value="True">
                  <Setter TargetName="Surface" Property="BorderBrush" Value="#6890ED"/>
                </Trigger>
                <Trigger Property="IsChecked" Value="True">
                  <Setter TargetName="Surface" Property="Background" Value="#285DDD"/>
                  <Setter TargetName="Surface" Property="BorderBrush" Value="#285DDD"/>
                </Trigger>
                <MultiTrigger>
                  <MultiTrigger.Conditions>
                    <Condition Property="IsChecked" Value="True"/>
                    <Condition Property="IsMouseOver" Value="True"/>
                  </MultiTrigger.Conditions>
                  <Setter TargetName="Surface" Property="Background" Value="#1F4FC4"/>
                  <Setter TargetName="Surface" Property="BorderBrush" Value="#1F4FC4"/>
                </MultiTrigger>
                <Trigger Property="IsPressed" Value="True">
                  <Setter TargetName="Surface" Property="Opacity" Value="0.75"/>
                </Trigger>
                <Trigger Property="IsKeyboardFocused" Value="True">
                  <Setter TargetName="Surface" Property="BorderBrush" Value="#2563EB"/>
                  <Setter TargetName="Surface" Property="BorderThickness" Value="2"/>
                </Trigger>
                <MultiTrigger>
                  <MultiTrigger.Conditions>
                    <Condition Property="IsChecked" Value="True"/>
                    <Condition Property="IsKeyboardFocused" Value="True"/>
                  </MultiTrigger.Conditions>
                  <Setter TargetName="Surface" Property="BorderBrush" Value="#16347A"/>
                  <Setter TargetName="Surface" Property="BorderThickness" Value="2"/>
                </MultiTrigger>
                <Trigger Property="IsEnabled" Value="False">
                  <Setter TargetName="Surface" Property="Opacity" Value="0.45"/>
                </Trigger>
              </ControlTemplate.Triggers>
            </ControlTemplate>
            """;
        return (ControlTemplate)System.Windows.Markup.XamlReader.Parse(markup);
    }

    void AddPortableTransparencyControls(Panel body)
    {
        bool updating = false;
        void Change(Func<double, DesktopPreferences> update, double opacity)
        {
            if (updating) return;
            preferences = update(opacity);
            ApplyPortableAppearance();
        }

        var overall = AddTransparencySlider(body, "整体透明度", PortableOverallOpacity, .9,
            value => Change(opacity => preferences with { PortableOverallOpacity = opacity }, value));
        var background = AddTransparencySlider(body, "底色透明度", PortableBackgroundOpacity, 1,
            value => Change(opacity => preferences with { PortableOpacity = opacity }, value));
        var border = AddTransparencySlider(body, "边框透明度", PortableBorderOpacity, 1,
            value => Change(opacity => preferences with { PortableBorderOpacity = opacity }, value));
        var text = AddTransparencySlider(body, "字体透明度", PortableTextOpacity, .9,
            value => Change(opacity => preferences with { PortableTextOpacity = opacity }, value));

        void Refresh()
        {
            updating = true;
            overall.Value = 1 - PortableOverallOpacity;
            background.Value = 1 - PortableBackgroundOpacity;
            border.Value = 1 - PortableBorderOpacity;
            text.Value = 1 - PortableTextOpacity;
            updating = false;
        }

        body.Loaded += (_, _) => { portableAppearanceChanged += Refresh; Refresh(); };
        body.Unloaded += (_, _) => portableAppearanceChanged -= Refresh;
        Refresh();
    }

    static Slider AddTransparencySlider(Panel body, string name, double opacity, double maxTransparency, Action<double> change)
    {
        var row = new Grid { Margin = new(0, 4, 0, 4) };
        row.ColumnDefinitions.Add(new() { Width = new(78) });
        row.ColumnDefinitions.Add(new());
        row.ColumnDefinitions.Add(new() { Width = new(44) });
        var title = Text(name, 12, "#52647D");
        title.VerticalAlignment = VerticalAlignment.Center;
        row.Children.Add(title);
        var slider = new Slider
        {
            Minimum = 0, Maximum = maxTransparency, Value = Math.Clamp(1 - opacity, 0, maxTransparency),
            SmallChange = .01, LargeChange = .1, VerticalAlignment = VerticalAlignment.Center,
            Margin = new(4, 0, 6, 0)
        };
        AutomationProperties.SetName(slider, name);
        Grid.SetColumn(slider, 1);
        row.Children.Add(slider);
        var value = Text(slider.Value.ToString("P0"), 12, "#52647D");
        value.HorizontalAlignment = HorizontalAlignment.Right;
        value.VerticalAlignment = VerticalAlignment.Center;
        Grid.SetColumn(value, 2);
        row.Children.Add(value);
        slider.ValueChanged += (_, args) =>
        {
            value.Text = args.NewValue.ToString("P0");
            change(1 - args.NewValue);
        };
        body.Children.Add(row);
        return slider;
    }

    void AddPortableIdleSetting(Panel body)
    {
        const string title = "空闲后自动鼠标穿透";
        body.Children.Add(Text(title, 13, margin: new(0, 12, 0, 5)));
        int[] secondsOptions = [0, 5, 10, 15, 30, 60];
        var choice = new ComboBox
        {
            ItemsSource = secondsOptions.Select(seconds => seconds == 0 ? "关闭" : $"{seconds} 秒").ToArray(),
            SelectedIndex = Math.Max(0, Array.IndexOf(secondsOptions, PortableAutoLockSeconds)),
            HorizontalAlignment = HorizontalAlignment.Left,
            MinWidth = 132
        };
        AutomationProperties.SetName(choice, title);
        choice.SelectionChanged += (_, _) =>
        {
            int index = choice.SelectedIndex;
            if (index < 0 || index >= secondsOptions.Length) return;
            int seconds = secondsOptions[index];
            if (seconds == PortableAutoLockSeconds) return;
            var previous = preferences;
            preferences = preferences with { PortableAutoLockSeconds = seconds };
            if (!SavePreferences())
            {
                preferences = previous;
                choice.SelectedIndex = Math.Max(0, Array.IndexOf(secondsOptions, PortableAutoLockSeconds));
            }
            RestartPortableIdleTimer();
        };
        body.Children.Add(choice);
    }
}
