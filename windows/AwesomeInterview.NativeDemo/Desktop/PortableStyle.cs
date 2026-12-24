using System;
using System.Linq;

namespace AwesomeInterview.NativeDemo;

internal sealed record PortableStyle(string? TextColor = null, string? MutedTextColor = null,
    string? AccentColor = null, string? SectionColor = null, string? EventColor = null, string? OutlineColor = null,
    int GlassStrength = 0, int GlassRadius = 8, int GlassFeather = 10, string GlassTone = "dark", int GlassRefraction = 6,
    bool FillWindow = false, string? Material = null, LiquidGlassSettings? LiquidGlass = null, bool? AdaptiveText = null)
{
    internal static PortableStyle Default { get; } = new();

    internal bool IsLiquidGlass => Material == "liquid-glass";
    internal bool UsesAdaptiveText => AdaptiveText ?? !IsLiquidGlass;
    internal LiquidGlassSettings LiquidSettings => LiquidGlass ?? LiquidGlassSettings.Default;

    internal bool IsValid => new[] { TextColor, MutedTextColor, AccentColor, SectionColor, EventColor, OutlineColor }.All(IsColor) &&
        GlassStrength is >= 0 and <= 85 && GlassRadius is >= 2 and <= 22 && GlassFeather is >= 3 and <= 24 &&
        GlassRefraction is >= 0 and <= 12 && GlassTone is "dark" or "light" or "auto" &&
        MaterialIsValid && (LiquidGlass == null || IsLiquidGlass && LiquidGlass.IsValid);

    // A missing discriminator keeps the existing strength-driven JSON contract.
    // Explicit materials cannot combine two sets of optical parameters.
    bool MaterialIsValid => Material switch
    {
        null => true,
        "none" => GlassStrength == 0,
        "local-frosted-glass" => GlassStrength > 0,
        "liquid-glass" => GlassStrength == 0 && !FillWindow,
        _ => false
    };

    static bool IsColor(string? color) =>
        color == null || (color.Length == 7 && color[0] == '#' && color.Skip(1).All(Uri.IsHexDigit));
}

internal sealed record LiquidGlassSettings(double BlurRadius = 16, double TintMix = .14, double Chroma = 1,
    double SurfaceOpacity = .78, double CornerRadius = 24, double EdgeRange = 8, double Refraction = 3,
    double HighlightWidth = 1.1, double HighlightOpacity = .32, string SurfaceTone = "natural")
{
    internal static LiquidGlassSettings Default { get; } = new();
    internal static LiquidGlassSettings BuiltIn { get; } = new(BlurRadius: 24, SurfaceOpacity: .82, SurfaceTone: "light");

    internal bool IsValid =>
        SurfaceTone is "natural" or "light" or "dark" &&
        BlurRadius is >= 2 and <= 32 &&
        TintMix is >= 0 and <= .30 &&
        Chroma is >= .85 and <= 1.15 &&
        SurfaceOpacity is >= .08 and <= .84 &&
        CornerRadius is >= 10 and <= 32 &&
        EdgeRange is >= 2 and <= 16 &&
        Refraction is >= 0 and <= 5 &&
        HighlightWidth is >= .5 and <= 3 &&
        HighlightOpacity is >= 0 and <= .42;
}
