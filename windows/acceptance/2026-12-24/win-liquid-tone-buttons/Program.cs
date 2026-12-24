using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo;
using Path = System.IO.Path;

// Synthetic acceptance for the portable appearance panel's liquid-glass tone picker:
// three side-by-side buttons instead of a drop-down. Every value comes from the packaged
// presets; the settings file lives in a temporary directory and is deleted afterwards.
static class Program
{
    const BindingFlags All = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
    static readonly Assembly Demo = typeof(MainWindow).Assembly;
    static readonly Type IntegrationType = Demo.GetType("AwesomeInterview.NativeDemo.DesktopIntegration")!;
    static int passed;

    [STAThread]
    static int Main(string[] args)
    {
        var output = Path.GetFullPath(args.Length > 0 ? args[0] : "acceptance-output");
        Directory.CreateDirectory(output);
        // Load the real App.xaml resources so the panel renders with the app's button,
        // combo box and check box styles.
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
        var temp = Directory.CreateTempSubdirectory("win-liquid-tone-buttons-");
        try
        {
            var preferencesPath = Path.Combine(temp.FullName, "desktop-settings.json");
            var integration = CreateIntegration(preferencesPath);
            var presetType = Demo.GetType("AwesomeInterview.NativeDemo.PortableAppearancePreset")!;
            var presets = ((IEnumerable)presetType.GetMethod("ReadBuiltIn", All)!
                .Invoke(null, new object[] { Path.Combine(RepoRoot(), "windows", "AwesomeInterview.NativeDemo") })!)
                .Cast<object>().ToArray();
            object Preset(string file) => presets.First(p =>
                (string?)presetType.GetProperty("FileName")!.GetValue(p) == file);
            var liquid = Preset("liquid-glass.json");
            var solid = Preset("solid.json");
            void ApplyPreset(object preset)
            {
                var current = Field(integration, "preferences")!;
                SetField(integration, "preferences",
                    presetType.GetMethod("Apply", All)!.Invoke(preset, new[] { current })!);
            }
            ApplyPreset(liquid);

            // Build the real portable appearance panel through the production entry point.
            var panel = new Border
            {
                Background = Brushes.White, BorderBrush = Brush("#E2E8F2"), BorderThickness = new(1),
                CornerRadius = new(10), Padding = new(8), Margin = new(8, 2, 8, 4),
                Visibility = Visibility.Collapsed
            };
            SetField(integration, "portableAppearancePanel", panel);
            Invoke(integration, "TogglePortableAppearance");
            var dock = new DockPanel();
            DockPanel.SetDock(panel, Dock.Top);
            dock.Children.Add(panel);
            var stage = new Border { Background = Brush("#E9EFF8"), Child = dock };
            var host = new Window
            {
                ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = 620, SizeToContent = SizeToContent.Height,
                Left = -10000, Top = -10000, ShowActivated = false, ResizeMode = ResizeMode.NoResize,
                Background = Brush("#E9EFF8"), FontFamily = new FontFamily("Microsoft YaHei UI"), FontSize = 12,
                Content = stage
            };
            host.Show();
            Flush();

            var body = (FrameworkElement)panel.Child;
            var radios = Descendants<RadioButton>(panel).ToArray();
            Check(radios.Length == 3, "the tone row has three buttons");
            Check(radios.Select(r => (string)r.Content).SequenceEqual(new[] { "柔光浅色", "深色", "自然透色" }),
                "the three tone buttons keep their labels and order");
            var row = FindAncestor<Grid>(radios[0])!;
            Check(Descendants<ComboBox>(row).Count() == 0, "the tone row no longer uses a drop-down");
            Check(radios[0].IsChecked == true && radios[1].IsChecked != true && radios[2].IsChecked != true,
                "the light tone is selected by default");
            Check(radios.All(r => AutomationProperties.GetName(r).StartsWith("玻璃色调：", StringComparison.Ordinal)),
                "each tone button exposes its own accessible name");
            Check(AutomationProperties.GetName(radios[0]) == "玻璃色调：柔光浅色" &&
                  AutomationProperties.GetName(radios[1]) == "玻璃色调：深色" &&
                  AutomationProperties.GetName(radios[2]) == "玻璃色调：自然透色",
                "the accessible names name the tone and its row");
            Check(AutomationProperties.GetItemStatus(radios[0]) == "当前色调" &&
                  string.IsNullOrEmpty(AutomationProperties.GetItemStatus(radios[1])),
                "the selected tone is also exposed as the current item status");
            Check(radios.All(r => r.Focusable && r.IsTabStop), "the tone buttons are keyboard tab stops");
            Check(radios.All(r => r.GroupName == string.Empty) && radios.Select(r => r.Parent).Distinct().Count() == 1,
                "the three buttons form one radio group under the same row");

            CheckToneLayout(radios, body, "default 620px panel");
            Check(ColorOf(Surface(radios[0]).Background) == Color.FromRgb(0x28, 0x5D, 0xDD),
                "the selected tone button uses the blue primary fill");
            Check(ColorOf(Surface(radios[1]).Background) == Colors.White,
                "unselected tone buttons stay white");
            Check(ColorOf(Surface(radios[1]).BorderBrush) == Color.FromRgb(0xDC, 0xE3, 0xED),
                "unselected tone buttons use the secondary border");
            Check(ColorOf((SolidColorBrush)radios[0].Foreground) == Colors.White,
                "the selected tone button uses white text");
            Check(ColorOf((SolidColorBrush)radios[1].Foreground) == Color.FromRgb(0x26, 0x36, 0x50),
                "unselected tone buttons use the secondary text color");
            SaveVisual(stage, Path.Combine(output, "01-tone-light.png"));

            // Observe the production re-apply path (ApplyPortableAppearance raises this event).
            int appearanceEvents = 0;
            var eventField = IntegrationType.GetField("portableAppearanceChanged", All)!;
            eventField.SetValue(integration, (Action?)Delegate.Combine(
                (Action?)eventField.GetValue(integration), (Action)(() => appearanceEvents++)));

            // Switching to dark: one click, saved and applied.
            int before = appearanceEvents;
            ClickRadio(radios[1]);
            Flush();
            Check(PreferenceTone(integration) == "dark", "clicking 深色 sets the dark tone");
            Check(SavedTone(preferencesPath) == "dark", "clicking 深色 saves the tone to disk");
            Check(appearanceEvents > before, "clicking a tone reapplies the portable appearance");
            Check(radios[1].IsChecked == true && radios[0].IsChecked != true && radios[2].IsChecked != true,
                "only the clicked tone stays selected");
            Check(ColorOf(Surface(radios[1]).Background) == Color.FromRgb(0x28, 0x5D, 0xDD),
                "the newly selected button turns blue");
            Check(ColorOf(Surface(radios[0]).Background) == Colors.White,
                "the previously selected button returns to the secondary look");
            using (var saved = JsonDocument.Parse(File.ReadAllText(preferencesPath)))
            {
                var style = saved.RootElement.GetProperty("PortableStyle");
                var settings = style.GetProperty("LiquidGlass");
                Check(saved.RootElement.GetProperty("PortableStyleFile").GetString() == "liquid-glass.json",
                    "changing the tone keeps the liquid-glass preset file");
                Check(settings.GetProperty("BlurRadius").GetDouble() == 24 &&
                      settings.GetProperty("CornerRadius").GetDouble() == 24 &&
                      settings.GetProperty("SurfaceOpacity").GetDouble() == 0.82 &&
                      settings.GetProperty("Refraction").GetDouble() == 3,
                    "changing the tone keeps the other liquid-glass optics");
                Check(style.GetProperty("AdaptiveText").GetBoolean(),
                    "changing the tone keeps adaptive text on");
            }
            SaveVisual(stage, Path.Combine(output, "02-tone-dark.png"));

            // Switching to natural, then clicking the already-selected tone again.
            ClickRadio(radios[2]);
            Flush();
            Check(PreferenceTone(integration) == "natural", "clicking 自然透色 sets the natural tone");
            Check(SavedTone(preferencesPath) == "natural", "clicking 自然透色 saves the tone to disk");
            Check(radios[2].IsChecked == true && radios[1].IsChecked != true,
                "the natural tone is now the only selected button");
            ClickRadio(radios[2]);
            Flush();
            Check(PreferenceTone(integration) == "natural" && radios[2].IsChecked == true,
                "clicking the selected tone again keeps it selected");
            SaveVisual(stage, Path.Combine(output, "03-tone-natural.png"));

            // Narrowest portable window (MinWidth 420): still one row, no overflow.
            host.Width = 420;
            Flush();
            CheckToneLayout(radios, body, "narrow 420px panel");
            SaveVisual(stage, Path.Combine(output, "04-narrow-420.png"));

            // Non-liquid styles keep hiding the whole row.
            ApplyPreset(solid);
            Invoke(integration, "ApplyPortableAppearance");
            Flush();
            Check(row.Visibility == Visibility.Collapsed, "the tone row hides when the style is not liquid glass");
            ApplyPreset(liquid);
            Invoke(integration, "ApplyPortableAppearance");
            Flush();
            Check(row.Visibility == Visibility.Visible, "the tone row returns for liquid glass");
            Check(radios[0].IsChecked == true, "the preset's light tone is selected after reapplying liquid glass");
            host.Close();

            // The settings page reuses the same control; check it there too.
            var settingsBody = new StackPanel { MaxWidth = 640, HorizontalAlignment = HorizontalAlignment.Stretch };
            Invoke(integration, "AddPortablePreferences", settingsBody);
            var settingsStage = new Border
            {
                Background = Brushes.White, Padding = new(22),
                Child = new ScrollViewer
                {
                    Content = settingsBody, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled,
                    HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled
                }
            };
            var settingsHost = new Window
            {
                ShowInTaskbar = false, WindowStyle = WindowStyle.None, Width = 684, SizeToContent = SizeToContent.Height,
                Left = -10000, Top = -10000, ShowActivated = false, ResizeMode = ResizeMode.NoResize,
                Background = Brushes.White, FontFamily = new FontFamily("Microsoft YaHei UI"), FontSize = 14,
                Content = settingsStage
            };
            settingsHost.Show();
            Flush();
            var settingsRadios = Descendants<RadioButton>(settingsBody).ToArray();
            Check(settingsRadios.Length == 3, "the settings page also shows three tone buttons");
            CheckToneLayout(settingsRadios, settingsBody, "settings page 640px");
            Check(settingsRadios[0].IsChecked == true, "the settings page shows the saved tone as selected");
            Check(ColorOf(Surface(settingsRadios[0]).Background) == Color.FromRgb(0x28, 0x5D, 0xDD),
                "the settings page shows the same blue selected button");
            SaveVisual(settingsStage, Path.Combine(output, "05-settings-panel.png"));
            settingsHost.Close();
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

    static object CreateIntegration(string preferencesPath)
    {
        // The tone control never touches the main window; an uninitialized shell keeps the
        // acceptance from creating a tray icon, timers or reading the real user settings.
        var shell = RuntimeHelpers.GetUninitializedObject(typeof(MainWindow));
        return Activator.CreateInstance(IntegrationType, All, null,
            new object?[] { shell, null, null, preferencesPath }, null)!;
    }

    static void CheckToneLayout(RadioButton[] radios, FrameworkElement body, string label)
    {
        var row = FindAncestor<Grid>(radios[0])!;
        var title = (TextBlock)row.Children[0];
        Check(title.Text == "玻璃色调", $"{label}: keeps the 玻璃色调 label");
        Check(row.ActualWidth <= body.ActualWidth + 0.5, $"{label}: the tone row fits the panel width");
        var titleBounds = Bounds(title, body);
        var bounds = radios.Select(r => Bounds(r, body)).ToArray();
        Check(bounds.All(b => b.Left >= titleBounds.Right - 0.5), $"{label}: buttons start after the label");
        Check(bounds.All(b => b.Right <= body.ActualWidth + 0.5), $"{label}: buttons stay inside the panel");
        Check(bounds.All(b => Math.Abs(b.Top - bounds[0].Top) < 0.5), $"{label}: buttons sit on one row");
        Check(bounds.All(b => Math.Abs(b.Width - bounds[0].Width) < 1), $"{label}: buttons are equally wide");
        Check(bounds.All(b => b.Width >= 80), $"{label}: buttons stay wide enough to read");
        Check(bounds[0].Right <= bounds[1].Left + 0.5 && bounds[1].Right <= bounds[2].Left + 0.5,
            $"{label}: buttons do not overlap");
        Check(radios.All(r => r.ActualHeight >= 25), $"{label}: buttons keep a usable height");
    }

    static string? PreferenceTone(object integration)
    {
        var preferences = Field(integration, "preferences")!;
        var style = preferences.GetType().GetProperty("PortableStyle", All)!.GetValue(preferences);
        var liquid = style?.GetType().GetProperty("LiquidGlass", All)!.GetValue(style);
        return (string?)liquid?.GetType().GetProperty("SurfaceTone", All)!.GetValue(liquid);
    }

    static string? SavedTone(string path)
    {
        using var saved = JsonDocument.Parse(File.ReadAllText(path));
        return saved.RootElement.GetProperty("PortableStyle").GetProperty("LiquidGlass")
            .GetProperty("SurfaceTone").GetString();
    }

    static Border Surface(RadioButton radio) => Descendants<Border>(radio).First(b => b.Name == "Surface");

    static Color ColorOf(Brush brush) => ((SolidColorBrush)brush).Color;

    static Rect Bounds(FrameworkElement element, UIElement relativeTo) =>
        new(element.TranslatePoint(new Point(0, 0), relativeTo), new Size(element.ActualWidth, element.ActualHeight));

    static string RepoRoot()
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory != null && !File.Exists(Path.Combine(directory.FullName, "windows",
            "AwesomeInterview.NativeDemo", "PortableStyles", "liquid-glass.json")))
            directory = directory.Parent;
        return directory?.FullName ?? throw new InvalidOperationException("could not locate the repository root");
    }

    static object? Field(object target, string name) => target.GetType().GetField(name, All)!.GetValue(target);

    static void SetField(object target, string name, object? value) =>
        target.GetType().GetField(name, All)!.SetValue(target, value);

    static object? Invoke(object target, string name, params object?[] args) =>
        target.GetType().GetMethod(name, All)!.Invoke(target, args);

    static void ClickRadio(RadioButton radio)
    {
        // Mirrors a real click: ButtonBase.OnClick -> ToggleButton.OnToggle -> RadioButton.OnChecked.
        typeof(ButtonBase).GetMethod("OnClick", All)!.Invoke(radio, null);
    }

    static T? FindAncestor<T>(DependencyObject? node) where T : DependencyObject
    {
        for (; node != null; node = VisualTreeHelper.GetParent(node))
            if (node is T match) return match;
        return null;
    }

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
