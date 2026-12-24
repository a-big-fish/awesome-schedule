using System;
using System.Windows.Media;

namespace AwesomeInterview.NativeDemo;

// Recover only from the exact current overlay contribution (Pbgra32).
// Near-opaque pixels cannot be inverted reliably and are spatial holes.
internal static class PortableLiquidBackdropRecovery
{
    internal const byte MaximumRecoverableAlpha = 229; // ~90%, max inverse gain 9.81
    const double CompositeTolerance = 2;

    internal static bool TryRecover(Color composite, byte b, byte g, byte r, byte a, out Color raw)
    {
        raw = default;
        if (a > MaximumRecoverableAlpha || r > a || g > a || b > a) return false;
        int remaining = 255 - a;
        static bool Compatible(byte shown, byte contribution, int remaining) =>
            shown >= contribution - CompositeTolerance && shown <= contribution + remaining + CompositeTolerance;
        if (!Compatible(composite.R, r, remaining) || !Compatible(composite.G, g, remaining) ||
            !Compatible(composite.B, b, remaining)) return false;

        byte Invert(byte shown, byte contribution) =>
            (byte)Math.Clamp(Math.Round((shown - contribution) * 255d / remaining), 0, 255);
        raw = Color.FromRgb(Invert(composite.R, r), Invert(composite.G, g), Invert(composite.B, b));
        return true;
    }
}
