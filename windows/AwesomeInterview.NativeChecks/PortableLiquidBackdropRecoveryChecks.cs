using System;
using System.Windows.Media;
using AwesomeInterview.NativeDemo;

internal static class PortableLiquidBackdropRecoveryChecks
{
    internal static void Run(Action<bool, string> check)
    {
        bool accurate = true, stable = true;
        foreach (var source in new[] { Colors.White, Colors.Black, Colors.CornflowerBlue, Colors.Tomato, Colors.ForestGreen })
        {
            foreach (byte alpha in new byte[] { 0, 45, 132, 153, 199, 214, 229 })
            {
                Color recovered = source;
                // Each round rotates the optical tint to simulate backdrop updates.
                for (int round = 0; round < 24; round++)
                {
                    var overlay = Color.FromRgb((byte)(80 + round * 6), (byte)(190 - round * 5), 127);
                    byte Premul(byte value) => (byte)Math.Round(value * alpha / 255d);
                    byte Composite(byte raw, byte premul) =>
                        (byte)Math.Clamp(Math.Round(raw * (255 - alpha) / 255d + premul), 0, 255);
                    var observed = Color.FromRgb(Composite(source.R, Premul(overlay.R)),
                        Composite(source.G, Premul(overlay.G)), Composite(source.B, Premul(overlay.B)));
                    accurate &= PortableLiquidBackdropRecovery.TryRecover(observed, Premul(overlay.B),
                        Premul(overlay.G), Premul(overlay.R), alpha, out recovered);
                    int delta = Math.Max(Math.Abs(source.R - recovered.R), Math.Max(Math.Abs(source.G - recovered.G),
                        Math.Abs(source.B - recovered.B)));
                    stable &= delta <= 5;
                }
            }
        }
        check(accurate && stable, "liquid recovery preserves controlled backgrounds over repeated composite frames");
        check(!PortableLiquidBackdropRecovery.TryRecover(Colors.White, 235, 235, 235, 235, out _),
            "liquid recovery excludes opaque glyphs and controls");
        check(!PortableLiquidBackdropRecovery.TryRecover(Colors.Black, 50, 50, 50, 70, out _),
            "liquid recovery rejects incompatible stale overlay pixels");
        check(!PortableLiquidBackdropRecovery.TryRecover(Colors.White, 20, 15, 16, 10, out _),
            "liquid recovery rejects invalid premultiplied alpha");
    }
}
