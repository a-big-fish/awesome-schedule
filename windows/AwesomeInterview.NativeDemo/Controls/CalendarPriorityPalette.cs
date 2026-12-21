using System;
using System.Linq;
using System.Windows.Media;

namespace AwesomeInterview.NativeDemo;

internal readonly record struct CalendarPriorityColors(Brush Background, Brush Accent);

internal static class CalendarPriorityPalette
{
    // Match the priority scale in personal_calendar_workspace.css, mapping its
    // OKLCH values into the sRGB gamut supported by WPF.
    internal const string NormalFill = "#F1F4F8";
    static readonly Brush NormalBackground = CreateNormalBackground();
    static readonly CalendarPriorityColors[] Levels = Enumerable.Range(1, 20).Select(Create).ToArray();

    static Brush CreateNormalBackground()
    {
        var brush = new SolidColorBrush((Color)ColorConverter.ConvertFromString(NormalFill));
        brush.Freeze();
        return brush;
    }

    internal static CalendarPriorityColors For(int priority) => Levels[Math.Clamp(priority, 1, 20) - 1];

    static CalendarPriorityColors Create(int priority)
    {
        double mix = (priority - 1) / 19d;
        double hue = (239 + mix * 58) * Math.PI / 180;
        return new(NormalBackground, ToBrush(.63 - mix * .12, .10 + mix * .04, hue));
    }

    static SolidColorBrush ToBrush(double lightness, double chroma, double hue)
    {
        var color = new PortableOklch(lightness, chroma, hue).AtLightness(lightness);
        var brush = new SolidColorBrush(color);
        brush.Freeze();
        return brush;
    }
}
