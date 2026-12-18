import SwiftUI

// MARK: - Spacing

/// 4pt spacing grid. Project decision (PRD §5.3.3); HIG only fixes the 12/24pt
/// inset guidance, so the grid itself is ours.
enum Spacing {
    static let xxs: CGFloat = 4
    static let xs: CGFloat = 8
    static let sm: CGFloat = 12
    static let md: CGFloat = 16
    static let lg: CGFloat = 24
    static let xl: CGFloat = 32
    static let xxl: CGFloat = 48
    static let xxxl: CGFloat = 64
}

// MARK: - Radius

/// Corner radii. Project decision (PRD §5.3.2); HIG does not define iOS radii.
/// System presentations (`.sheet`, `.alert`, `.confirmationDialog`, `.menu`)
/// keep their own corners and must not use these tokens.
enum Radius {
    static let card: CGFloat = 16
    static let input: CGFloat = 12
    static let dialog: CGFloat = 34
    static let sheetQuickRecord: CGFloat = 24
    static let sheet: CGFloat = 16
    static let timelineCard: CGFloat = 8
    static let chip: CGFloat = 4
}

// MARK: - Touch target

/// HIG: 44x44pt default control size, 28x28pt absolute minimum.
enum TouchTarget {
    static let minimum: CGFloat = 44
    static let compact: CGFloat = 28
}

// MARK: - Control heights

/// Row and control heights from PRD §5.3.3 (project decision).
enum ControlHeight {
    static let primaryButton: CGFloat = 52
    static let button: CGFloat = 48
    static let input: CGFloat = 48
    static let listRow: CGFloat = 48
    static let settingsRow: CGFloat = 56
    static let tabBar: CGFloat = 52
    static let timelineHour: CGFloat = 52
}

// MARK: - Shadow

/// One elevation step. Buttons stay shadowless and rely on their stroke.
struct ShadowToken: Sendable {
    let color: Color
    let radius: CGFloat
    let y: CGFloat
}

/// Elevation tokens. Project decision: Android elevation levels (card 2–3,
/// sheet 10, drag 12) mapped to iOS shadow radius/y.
enum Shadow {
    static let card = ShadowToken(color: Color.black.opacity(0.08), radius: 8, y: 2)
    static let sheet = ShadowToken(color: Color.black.opacity(0.12), radius: 16, y: 6)
    static let drag = ShadowToken(color: Color.black.opacity(0.16), radius: 24, y: 10)
}

extension View {
    /// Applies a shadow token with `.shadow(color:radius:y:)`.
    func appShadow(_ token: ShadowToken) -> some View {
        shadow(color: token.color, radius: token.radius, x: 0, y: token.y)
    }
}

// MARK: - Motion

/// Motion presets. Project decisions (PRD §5.3.4); HIG publishes no durations
/// or curves, so these must never be described as Apple values.
enum Motion {
    /// Open: 0.45s. The PRD's damping 0 is approximated with dampingFraction
    /// 0.85 so the spring settles instead of oscillating forever.
    static var emerge: Animation { .spring(response: 0.45, dampingFraction: 0.85) }

    /// Close: 0.30s and no bounce (PRD: closing is faster and never bounces).
    static var recede: Animation { .spring(response: 0.30, dampingFraction: 1.0) }

    /// Drag follow: 0.15s, damping 0.14.
    static var follow: Animation { .spring(response: 0.15, dampingFraction: 0.14) }

    /// Returns `nil` when Reduce Motion is on so callers can apply the change
    /// without animation.
    static func animation(_ animation: Animation, reduceMotion: Bool) -> Animation? {
        reduceMotion ? nil : animation
    }
}

// MARK: - Typography

/// One text style = family + size + weight + line height + tracking, applied
/// through the single `appTextStyle(_:)` modifier. Call sites must not add
/// `.textCase` or `.tracking`.
enum AppTextStyle: String, CaseIterable, Sendable {
    case largeTitle
    case title
    case title2
    case title3
    case headline
    case body
    case callout
    case subheadline
    case footnote
    case caption
    case caption2

    /// Maps to the matching system text style so Dynamic Type scales to AX5.
    var textStyle: Font.TextStyle {
        switch self {
        case .largeTitle: .largeTitle
        case .title: .title
        case .title2: .title2
        case .title3: .title3
        case .headline: .headline
        case .body: .body
        case .callout: .callout
        case .subheadline: .subheadline
        case .footnote: .footnote
        case .caption: .caption
        case .caption2: .caption2
        }
    }

    var font: Font {
        .system(textStyle)
    }

    /// SF Pro tracking from PRD §5.2.1: 34pt → +0.40, 17pt → −0.43, 12pt → 0.
    /// Styles without a published value use 0.
    var tracking: CGFloat {
        switch self {
        case .largeTitle: 0.40
        case .headline, .body: -0.43
        default: 0
        }
    }

    /// The system text styles already carry the HIG line height (body 17/22,
    /// largeTitle 34/41), so the extra spacing is 0. The token exists so a
    /// future design pass can tune multi-line spacing in one place.
    var lineSpacing: CGFloat { 0 }
}

extension View {
    /// Applies font, tracking and line spacing for a text style in one step.
    func appTextStyle(_ style: AppTextStyle) -> some View {
        font(style.font)
            .tracking(style.tracking)
            .lineSpacing(style.lineSpacing)
    }
}
