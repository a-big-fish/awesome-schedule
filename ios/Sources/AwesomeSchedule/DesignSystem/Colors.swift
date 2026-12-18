import SwiftUI
import UIKit
import AwesomeScheduleCore

/// Semantic color tokens. System colors come from HIG APIs so light, dark and
/// increased-contrast appearances follow the system; only project-defined
/// brand and priority values use literal sRGB.
enum AppColor {
    // MARK: - HIG semantic foreground

    static let textPrimary = Color(uiColor: .label)
    static let textSecondary = Color(uiColor: .secondaryLabel)
    static let textTertiary = Color(uiColor: .tertiaryLabel)
    static let textQuaternary = Color(uiColor: .quaternaryLabel)
    static let placeholderText = Color(uiColor: .placeholderText)
    static let separator = Color(uiColor: .separator)
    static let opaqueSeparator = Color(uiColor: .opaqueSeparator)
    static let link = Color(uiColor: .link)

    // MARK: - HIG semantic backgrounds

    static let background = Color(uiColor: .systemBackground)
    static let secondaryBackground = Color(uiColor: .secondarySystemBackground)
    static let tertiaryBackground = Color(uiColor: .tertiarySystemBackground)
    static let groupedBackground = Color(uiColor: .systemGroupedBackground)
    static let secondaryGroupedBackground = Color(uiColor: .secondarySystemGroupedBackground)
    static let tertiaryGroupedBackground = Color(uiColor: .tertiarySystemGroupedBackground)

    // MARK: - HIG system gray scale

    static let gray = Color(uiColor: .systemGray)
    static let gray2 = Color(uiColor: .systemGray2)
    static let gray3 = Color(uiColor: .systemGray3)
    static let gray4 = Color(uiColor: .systemGray4)
    static let gray5 = Color(uiColor: .systemGray5)
    static let gray6 = Color(uiColor: .systemGray6)

    // MARK: - HIG system colors

    static let red = Color(uiColor: .systemRed)
    static let orange = Color(uiColor: .systemOrange)
    static let yellow = Color(uiColor: .systemYellow)
    static let green = Color(uiColor: .systemGreen)
    static let mint = Color(uiColor: .systemMint)
    static let teal = Color(uiColor: .systemTeal)
    static let cyan = Color(uiColor: .systemCyan)
    static let blue = Color(uiColor: .systemBlue)
    static let indigo = Color(uiColor: .systemIndigo)
    static let purple = Color(uiColor: .systemPurple)
    static let pink = Color(uiColor: .systemPink)
    static let brown = Color(uiColor: .systemBrown)

    // MARK: - Brand tokens (project-defined; hex allowed)

    /// Brand accent teal. Light `#007A7F`; dark `#5FD4D8` is a provisional
    /// project decision because PRD §5.3.1 leaves the dark variant open.
    static let accent = dynamicColor(light: 0x007A7F, dark: 0x5FD4D8)

    /// Tinted accent background. Light `#DDF5F3`; dark `#0E3B3D` provisional.
    static let accentTint = dynamicColor(light: 0xDDF5F3, dark: 0x0E3B3D)

    /// Current-time indicator. Light `#B83141`; dark `#FF6B7A` provisional.
    static let currentTimeLine = dynamicColor(light: 0xB83141, dark: 0xFF6B7A)

    /// Label color for content on an `accent` fill. White in light mode and
    /// black in dark mode, so the filled button keeps ≥4.5:1 contrast against
    /// both accent variants (PRD §5.2.6).
    static let onAccent = Color(uiColor: UIColor { traits in
        traits.userInterfaceStyle == .dark ? .black : .white
    })

    // MARK: - Priority scale (project-defined, shared with Web/Windows)

    /// Fill for priority levels 1–20. The scale is fixed sRGB from
    /// `CalendarPalette` and is not appearance-adaptive.
    static func priorityFill(_ level: Int) -> Color {
        color(from: CalendarPalette.forPriority(level).fill)
    }

    static func priorityAccent(_ level: Int) -> Color {
        color(from: CalendarPalette.forPriority(level).accent)
    }

    /// Text color for a priority fill. The fill is a fixed light color, so the
    /// label must stay dark in both appearances instead of using `label`.
    static func priorityTitle(_ level: Int) -> Color {
        color(from: CalendarPalette.forPriority(level).title)
    }

    static func prioritySecondary(_ level: Int) -> Color {
        color(from: CalendarPalette.forPriority(level).secondary)
    }

    static var urgentFill: Color { color(from: CalendarPalette.urgent.fill) }
    static var urgentAccent: Color { color(from: CalendarPalette.urgent.accent) }
    static var urgentTitle: Color { color(from: CalendarPalette.urgent.title) }
    static var inactiveFill: Color { color(from: CalendarPalette.inactive.fill) }
    static var inactiveAccent: Color { color(from: CalendarPalette.inactive.accent) }

    // MARK: - Conversion

    private static func dynamicColor(light: UInt32, dark: UInt32) -> Color {
        Color(uiColor: UIColor { traits in
            traits.userInterfaceStyle == .dark
                ? UIColor(argb: dark)
                : UIColor(argb: light)
        })
    }

    private static func color(from argb: UInt32) -> Color {
        Color(
            red: Double((argb >> 16) & 0xFF) / 255,
            green: Double((argb >> 8) & 0xFF) / 255,
            blue: Double(argb & 0xFF) / 255
        )
    }
}

private extension UIColor {
    /// Builds an opaque color from a 0xAARRGGBB value. Every palette entry is
    /// fully opaque, so alpha is ignored.
    convenience init(argb: UInt32) {
        self.init(
            red: CGFloat((argb >> 16) & 0xFF) / 255,
            green: CGFloat((argb >> 8) & 0xFF) / 255,
            blue: CGFloat(argb & 0xFF) / 255,
            alpha: 1
        )
    }
}
