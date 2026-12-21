package xyz.hunaochufang.awesomeinterview;

/** Web and Windows calendar OKLCH priority scale, converted once to Android sRGB. */
final class CalendarPalette {
    record Colors(int fill, int accent, int title, int secondary, int grip) {
        Colors(int fill, int accent) { this(fill, accent, 0xff17293d, 0xff617383, color(.31, .09, Math.toRadians(245))); }
    }

    private static final Colors[] LEVELS = new Colors[20];
    private static final Colors INACTIVE = new Colors(0xfff1f4f6, 0xff687a89);

    static {
        for (int index = 0; index < LEVELS.length; index++) {
            double mix = index / 19d;
            double hue = Math.toRadians(239 + mix * 58);
            LEVELS[index] = new Colors(color(.98 - mix * .07, .018 + mix * .05, hue),
                    color(.63 - mix * .12, .15 + mix * .10, hue),
                    0xff17293d, 0xff617383, color(.31, .12, hue));
        }
    }

    private CalendarPalette() { }

    static Colors forPriority(int priority) { return LEVELS[CalendarPriority.clamp(priority) - 1]; }

    static Colors forEvent(CalendarPriority.State priority, boolean inactive) {
        if (inactive) return INACTIVE;
        Colors colors = forPriority(priority.level());
        if (priority.deadlineFill() == 0) return colors;
        return new Colors(priority.deadlineFill(), colors.accent(), colors.title(), 0xff526474, colors.grip());
    }

    // OKLab conversion coefficients from Björn Ottosson, also used by PortableOklch on Windows.
    private static int color(double lightness, double chroma, double hue) {
        double lo = 0, hi = chroma;
        double cos = Math.cos(hue), sin = Math.sin(hue);
        double[] rgb = linearRgb(lightness, chroma * cos, chroma * sin);
        if (!inGamut(rgb)) {
            rgb = linearRgb(lightness, 0, 0);
            for (int i = 0; i < 12; i++) {
                double candidate = (lo + hi) / 2;
                double[] channels = linearRgb(lightness, candidate * cos, candidate * sin);
                if (inGamut(channels)) {
                    lo = candidate;
                    rgb = channels;
                } else hi = candidate;
            }
        }
        return 0xff000000 | encode(rgb[0]) << 16 | encode(rgb[1]) << 8 | encode(rgb[2]);
    }

    private static double[] linearRgb(double l, double a, double b) {
        double x = cube(l + .3963377774 * a + .2158037573 * b);
        double y = cube(l - .1055613458 * a - .0638541728 * b);
        double z = cube(l - .0894841775 * a - 1.2914855480 * b);
        return new double[] {4.0767416621 * x - 3.3077115913 * y + .2309699292 * z,
                -1.2684380046 * x + 2.6097574011 * y - .3413193965 * z,
                -.0041960863 * x - .7034186147 * y + 1.7076147010 * z};
    }

    private static boolean inGamut(double[] rgb) {
        for (double channel : rgb) if (channel < 0 || channel > 1) return false;
        return true;
    }

    private static double cube(double value) { return value * value * value; }

    private static int encode(double channel) {
        double srgb = channel <= .0031308 ? 12.92 * channel : 1.055 * Math.pow(channel, 1 / 2.4) - .055;
        return (int) Math.round(srgb * 255);
    }
}
