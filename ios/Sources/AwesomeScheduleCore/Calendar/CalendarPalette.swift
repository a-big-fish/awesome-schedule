import Foundation

public struct PaletteColor: Equatable, Sendable {
    public var fill: UInt32
    public var accent: UInt32
    public var title: UInt32
    public var secondary: UInt32

    public init(fill: UInt32, accent: UInt32, title: UInt32 = 0xFF17293D, secondary: UInt32 = 0xFF617383) {
        self.fill = fill
        self.accent = accent
        self.title = title
        self.secondary = secondary
    }
}

/// The Web/Windows calendar OKLCH priority scale, converted once to sRGB.
public enum CalendarPalette {
    public static let inactive = PaletteColor(fill: 0xFFF1F4F6, accent: 0xFF687A89)
    public static let urgent = PaletteColor(
        fill: 0xFF881D33, accent: 0xFFB22D43,
        title: 0xFFFFED75, secondary: 0xFFFFEDAB
    )

    private static let levels: [PaletteColor] = (0..<20).map { index in
        let mix = Double(index) / 19.0
        let hue = (239.0 + mix * 58.0) * Double.pi / 180.0
        return PaletteColor(
            fill: color(lightness: 0.98 - mix * 0.07, chroma: 0.018 + mix * 0.05, hue: hue),
            accent: color(lightness: 0.63 - mix * 0.12, chroma: 0.15 + mix * 0.10, hue: hue)
        )
    }

    public static func forPriority(_ priority: Int) -> PaletteColor {
        levels[CalendarPriority.clamp(priority) - 1]
    }

    public static func forEvent(_ state: PriorityState, inactive: Bool) -> PaletteColor {
        if inactive { return Self.inactive }
        return state.urgent ? urgent : forPriority(state.level)
    }

    private static func color(lightness: Double, chroma: Double, hue: Double) -> UInt32 {
        var low = 0.0
        var high = chroma
        let cosHue = cos(hue)
        let sinHue = sin(hue)
        var rgb = linearRgb(lightness, chroma * cosHue, chroma * sinHue)
        if !inGamut(rgb) {
            rgb = linearRgb(lightness, 0, 0)
            for _ in 0..<12 {
                let candidate = (low + high) / 2
                let channels = linearRgb(lightness, candidate * cosHue, candidate * sinHue)
                if inGamut(channels) {
                    low = candidate
                    rgb = channels
                } else {
                    high = candidate
                }
            }
        }
        return 0xFF000000
            | (UInt32(encode(rgb[0])) << 16)
            | (UInt32(encode(rgb[1])) << 8)
            | UInt32(encode(rgb[2]))
    }

    private static func linearRgb(_ l: Double, _ a: Double, _ b: Double) -> [Double] {
        let x = cube(l + 0.3963377774 * a + 0.2158037573 * b)
        let y = cube(l - 0.1055613458 * a - 0.0638541728 * b)
        let z = cube(l - 0.0894841775 * a - 1.2914855480 * b)
        return [
            4.0767416621 * x - 3.3077115913 * y + 0.2309699292 * z,
            -1.2684380046 * x + 2.6097574011 * y - 0.3413193965 * z,
            -0.0041960863 * x - 0.7034186147 * y + 1.7076147010 * z,
        ]
    }

    private static func inGamut(_ rgb: [Double]) -> Bool {
        rgb.allSatisfy { $0 >= 0 && $0 <= 1 }
    }

    private static func cube(_ value: Double) -> Double {
        value * value * value
    }

    private static func encode(_ channel: Double) -> Int {
        let srgb = channel <= 0.0031308
            ? 12.92 * channel
            : 1.055 * pow(channel, 1 / 2.4) - 0.055
        return Int((srgb * 255).rounded())
    }
}
