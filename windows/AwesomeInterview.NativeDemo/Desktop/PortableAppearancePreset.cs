using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;

namespace AwesomeInterview.NativeDemo;

internal sealed record PortableAppearancePreset(string Name, int OverallTransparency, int BackgroundTransparency,
    int BorderTransparency, int TextTransparency, PortableStyle? Style = null, int Version = 1)
{
    [System.Text.Json.Serialization.JsonIgnore]
    public string? FileName { get; init; }

    internal const string OutlineFile = "clear-outline.json";
    internal const string DefaultFile = "solid.json";
    internal const string SoftFile = "soft-silhouette.json";
    internal const string GlassFile = "frosted-glass.json";
    internal const string MinimalDarkFile = "minimal-dark.json";
    internal const string LiquidGlassFile = "liquid-glass.json";
    static readonly string[] Packaged = [DefaultFile, OutlineFile, SoftFile, GlassFile, MinimalDarkFile, LiquidGlassFile];
    static readonly PortableStyle PreviousLiquidStyle = new(Material: "liquid-glass", LiquidGlass: LiquidGlassSettings.Default);
    // 1.7.0 shipped the liquid glass preset with adaptive text explicitly off; upgrade it
    // to the new default (on) unless the user changed other optical settings.
    static readonly PortableStyle PreviousLiquidStyle170 = new(Material: "liquid-glass",
        LiquidGlass: LiquidGlassSettings.BuiltIn, AdaptiveText: false);
    static bool IsPreviousLiquidPreset(PortableAppearancePreset? preset) =>
        preset is { FileName: LiquidGlassFile, Name: "液态玻璃", OverallTransparency: 0,
            BackgroundTransparency: 88, BorderTransparency: 85, TextTransparency: 0 } &&
        (preset.Style == PreviousLiquidStyle || preset.Style == PreviousLiquidStyle170);

    static readonly PortableStyle PreviousBundledStyle = new(GlassStrength: 42);
    static readonly PortableStyle[] PreviousFrostedStyles =
    [
        new(GlassStrength: 82, GlassRadius: 14, GlassFeather: 16),
        new(GlassStrength: 85, GlassRadius: 14, GlassFeather: 24),
        new(GlassStrength: 60, GlassRadius: 14, GlassFeather: 14, GlassTone: "light")
    ];
    static readonly JsonSerializerOptions Options = new()
    {
        ReadCommentHandling = JsonCommentHandling.Skip,
        AllowTrailingCommas = true
    };
    internal static IReadOnlyList<PortableAppearancePreset> BuiltIn => ReadBuiltIn(AppContext.BaseDirectory);

    internal static IReadOnlyList<PortableAppearancePreset> ReadBuiltIn(string appDirectory)
    {
        var folder = Path.Combine(appDirectory, "PortableStyles");
        return Packaged.Select(file => TryRead(Path.Combine(folder, file))).OfType<PortableAppearancePreset>().ToArray();
    }

    internal static string EnsureFolder(string folder)
    {
        Directory.CreateDirectory(folder);
        foreach (var file in Packaged.Append("README.md"))
        {
            var destination = Path.Combine(folder, file);
            bool exists = File.Exists(destination);
            bool previous = exists && (file == "README.md"
                ? MatchesPreviousReadme(File.ReadAllText(destination))
                : MatchesPreviousBundledPreset(TryRead(destination)));
            if (!exists || previous)
            {
                var source = Path.Combine(AppContext.BaseDirectory, "PortableStyles", file);
                if (File.Exists(source)) File.Copy(source, destination, overwrite: previous);
            }
        }
        return folder;
    }

    static bool MatchesPreviousReadme(string content)
    {
        if (!content.Contains("`Style.FillWindow`", StringComparison.Ordinal)) return true;
        if (content.Contains("`Style.Material`", StringComparison.Ordinal))
        {
            var oldBytes = System.Text.Encoding.UTF8.GetBytes(content.Replace("\r\n", "\n", StringComparison.Ordinal));
            return Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(oldBytes)) ==
                "F25946F7B519EB0ACB69FCC37E7A61EC21A0A11E637ABB07470AF055ED242D64";
        }
        // Update the previous packaged instructions without discarding edited notes.
        var bytes = System.Text.Encoding.UTF8.GetBytes(content.Replace("\r\n", "\n", StringComparison.Ordinal));
        return Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(bytes)) ==
            "147C9E4B3AAEBDD06D9EC7EEF7F52130C469172E9C729DA53F36A0F06339FE8C";
    }

    static bool MatchesPreviousBundledPreset(PortableAppearancePreset? preset) => IsPreviousLiquidPreset(preset) || preset is { BackgroundTransparency: 100 }
        && (preset.Style == PreviousBundledStyle && preset is
                ({ FileName: OutlineFile, Name: "清透描边", OverallTransparency: 0, BorderTransparency: 0, TextTransparency: 0 }
                or { FileName: SoftFile, Name: "清透淡影", OverallTransparency: 50, BorderTransparency: 100, TextTransparency: 30 })
            || PreviousFrostedStyles.Contains(preset.Style) && preset is
                { FileName: GlassFile, Name: "磨砂玻璃", OverallTransparency: 0, BorderTransparency: 100, TextTransparency: 0 });

    internal static DesktopPreferences UpgradeSavedStyle(DesktopPreferences saved)
    {
        if (saved.PortableStyleFile == LiquidGlassFile &&
            (saved.PortableStyle == PreviousLiquidStyle || saved.PortableStyle == PreviousLiquidStyle170) &&
            TryRead(Path.Combine(AppContext.BaseDirectory, "PortableStyles", LiquidGlassFile))?.Style is { } liquid)
            return saved with { PortableStyle = liquid };
        if (saved.PortableStyle == PreviousBundledStyle && saved.PortableStyleFile is null or OutlineFile or SoftFile)
            return saved with { PortableStyle = PortableStyle.Default };
        if (saved.PortableStyleFile == GlassFile && PreviousFrostedStyles.Contains(saved.PortableStyle) &&
            TryRead(Path.Combine(AppContext.BaseDirectory, "PortableStyles", GlassFile))?.Style is { } updated)
            return saved with { PortableStyle = updated };
        return saved;
    }

    internal static IReadOnlyList<PortableAppearancePreset> ReadFolder(string folder)
    {
        var presets = new List<PortableAppearancePreset>();
        foreach (var path in Directory.EnumerateFiles(folder, "*.json")
            .OrderBy(path => Path.GetFileName(path) switch { DefaultFile => 0, OutlineFile => 1, SoftFile => 2, GlassFile => 3, MinimalDarkFile => 4, LiquidGlassFile => 5, _ => 6 })
            .ThenBy(path => Path.GetFileName(path), StringComparer.OrdinalIgnoreCase))
        {
            if (TryRead(path) is { } preset) presets.Add(preset);
        }
        return presets;
    }

    internal static PortableAppearancePreset Import(string path, string folder)
    {
        var preset = Read(path);
        string name = Path.GetFileName(path);
        string destination = Path.Combine(folder, name);
        if (string.Equals(Path.GetFullPath(path), Path.GetFullPath(destination), StringComparison.OrdinalIgnoreCase))
            return preset;
        for (int index = 2; File.Exists(destination); index++)
            destination = Path.Combine(folder, $"{Path.GetFileNameWithoutExtension(name)}-{index}.json");

        WritePreset(destination, preset, overwrite: false);
        return preset with { FileName = Path.GetFileName(destination) };
    }

    internal static void Export(string path, string name, DesktopPreferences current)
    {
        static int Transparency(double opacity, int maximum)
        {
            if (!double.IsFinite(opacity)) throw new JsonException("透明度必须是有限数值。");
            return (int)Math.Round(Math.Clamp((1 - opacity) * 100, 0, maximum));
        }

        var preset = new PortableAppearancePreset(name,
            Transparency(current.PortableOverallOpacity, 90),
            Transparency(current.PortableOpacity, 100),
            Transparency(current.PortableBorderOpacity, 100),
            Transparency(current.PortableTextOpacity, 90),
            current.PortableStyle ?? PortableStyle.Default);
        if (string.IsNullOrWhiteSpace(name) || name.Length > 40 || preset.Style?.IsValid == false)
            throw new JsonException("样式名称或材质参数超出范围。");
        WritePreset(Path.GetFullPath(path), preset, overwrite: true);
    }

    static void WritePreset(string path, PortableAppearancePreset preset, bool overwrite)
    {
        string temporary = Path.Combine(Path.GetDirectoryName(Path.GetFullPath(path))!, Guid.NewGuid().ToString("N") + ".tmp");
        try
        {
            using (var stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write))
                JsonSerializer.Serialize(stream, preset, new JsonSerializerOptions { WriteIndented = true,
                    Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping });
            File.Move(temporary, path, overwrite);
        }
        finally
        {
            File.Delete(temporary);
        }
    }

    internal static PortableAppearancePreset? TryRead(string path)
    {
        try { return Read(path); }
        catch (IOException) { return null; }
        catch (UnauthorizedAccessException) { return null; }
        catch (JsonException) { return null; }
    }

    static PortableAppearancePreset Read(string path)
    {
        using var stream = File.OpenRead(path);
        if (stream.Length > 64 * 1024) throw new JsonException("样式文件过大。");
        using var document = JsonDocument.Parse(stream, new JsonDocumentOptions
        { CommentHandling = JsonCommentHandling.Skip, AllowTrailingCommas = true });
        var root = document.RootElement;
        if (root.ValueKind != JsonValueKind.Object || !root.TryGetProperty(nameof(Name), out _) ||
            !root.TryGetProperty(nameof(OverallTransparency), out _) || !root.TryGetProperty(nameof(BackgroundTransparency), out _) ||
            !root.TryGetProperty(nameof(BorderTransparency), out _) || !root.TryGetProperty(nameof(TextTransparency), out _))
            throw new JsonException("样式缺少名称或透明度字段。");

        var preset = root.Deserialize<PortableAppearancePreset>(Options);
        if (preset is not { Version: 1, Name.Length: > 0 and <= 40, OverallTransparency: >= 0 and <= 90,
            BackgroundTransparency: >= 0 and <= 100, BorderTransparency: >= 0 and <= 100, TextTransparency: >= 0 and <= 90 } ||
            string.IsNullOrWhiteSpace(preset.Name) || preset.Style?.IsValid == false)
            throw new JsonException("样式版本、透明度、色值或材质参数超出范围。");
        return preset with { FileName = Path.GetFileName(path) };
    }

    internal DesktopPreferences Apply(DesktopPreferences current) => current with
    {
        PortableOverallOpacity = 1 - OverallTransparency / 100d,
        PortableOpacity = 1 - BackgroundTransparency / 100d,
        PortableBorderOpacity = 1 - BorderTransparency / 100d,
        PortableTextOpacity = 1 - TextTransparency / 100d,
        PortableStyle = Style ?? PortableStyle.Default,
        PortableStyleFile = FileName
    };
}
