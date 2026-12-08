using System;
using System.IO;

namespace AwesomeInterview.NativeDemo;

// Fixed bootstrap folder keeps the pointer to a user-selected data root discoverable.
// Everything that stores user data goes through Root so moving the folder is a single switch.
internal static class AppPaths
{
    internal static string Bootstrap { get; } = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AwesomeInterviewNative");
    static string? cachedRoot;
    static string PointerPath => Path.Combine(Bootstrap, "data-root.txt");

    internal static string Root => cachedRoot ??= Resolve();
    internal static string Accounts => Path.Combine(Root, "accounts");
    internal static string Logs => Path.Combine(Root, "logs");
    internal static string DesktopSettings => Path.Combine(Root, "desktop-settings.json");
    internal static string LegacyDesktopSettings => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AwesomeInterviewNativeDemo", "desktop-settings.json");

    static string Resolve()
    {
        try
        {
            if (File.Exists(PointerPath))
            {
                string candidate = File.ReadAllText(PointerPath).Trim();
                if (candidate.Length > 0 && Directory.Exists(candidate)) return Path.GetFullPath(candidate);
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
        return Bootstrap;
    }

    internal static void SetRoot(string path)
    {
        string full = Path.GetFullPath(path);
        Directory.CreateDirectory(Bootstrap);
        Directory.CreateDirectory(full);
        File.WriteAllText(PointerPath, full);
        cachedRoot = full;
    }

    internal static void EnsureSettingsMigrated()
    {
        if (Root != Bootstrap || File.Exists(DesktopSettings) || !File.Exists(LegacyDesktopSettings)) return;
        Directory.CreateDirectory(Root);
        File.Copy(LegacyDesktopSettings, DesktopSettings, true);
        string legacyStyles = Path.Combine(Path.GetDirectoryName(LegacyDesktopSettings)!, "PortableStyles");
        string styles = Path.Combine(Root, "PortableStyles");
        if (Directory.Exists(legacyStyles) && !Directory.Exists(styles)) CopyDirectory(legacyStyles, styles);
    }

    internal static void CopyDirectory(string source, string target)
    {
        Directory.CreateDirectory(target);
        foreach (string file in Directory.GetFiles(source))
            File.Copy(file, Path.Combine(target, Path.GetFileName(file)), true);
        foreach (string directory in Directory.GetDirectories(source))
            CopyDirectory(directory, Path.Combine(target, Path.GetFileName(directory)));
    }
}
