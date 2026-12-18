import SwiftUI

/// Transient message surface. The caller owns presentation and dismissal; the
/// view never auto-dismisses (PRD §5.2.7 forbids timed auto-dismiss).
struct ToastView: View {
    enum Style {
        case success
        case error
        case info

        var systemImage: String {
            switch self {
            case .success: "checkmark.circle.fill"
            case .error: "exclamationmark.triangle.fill"
            case .info: "info.circle.fill"
            }
        }

        var tint: Color {
            switch self {
            case .success: AppColor.green
            case .error: AppColor.red
            case .info: AppColor.accent
            }
        }

        var accessibilityLabel: String {
            switch self {
            case .success: "成功"
            case .error: "错误"
            case .info: "提示"
            }
        }
    }

    private let message: String
    private let style: Style
    private let accessibilityIdentifier: String

    init(
        message: String,
        style: Style = .info,
        accessibilityIdentifier: String = "toast"
    ) {
        self.message = message
        self.style = style
        self.accessibilityIdentifier = accessibilityIdentifier
    }

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: Spacing.xs) {
            Image(systemName: style.systemImage)
                .foregroundStyle(style.tint)
                .accessibilityHidden(true)
            Text(message)
                .appTextStyle(.subheadline)
                .foregroundStyle(AppColor.textPrimary)
                .multilineTextAlignment(.leading)
        }
        .padding(.horizontal, Spacing.md)
        .padding(.vertical, Spacing.sm)
        .background(
            .regularMaterial,
            in: RoundedRectangle(cornerRadius: Radius.card, style: .continuous)
        )
        .appShadow(Shadow.card)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text("\(style.accessibilityLabel)：\(message)"))
        .accessibilityIdentifier(accessibilityIdentifier)
    }
}

/// Inline error with an optional retry action.
struct ErrorBanner: View {
    private let message: String
    private let retry: (() -> Void)?
    private let accessibilityIdentifier: String

    init(
        message: String,
        retry: (() -> Void)? = nil,
        accessibilityIdentifier: String = "errorBanner"
    ) {
        self.message = message
        self.retry = retry
        self.accessibilityIdentifier = accessibilityIdentifier
    }

    var body: some View {
        HStack(alignment: .center, spacing: Spacing.sm) {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundStyle(AppColor.red)
                .accessibilityHidden(true)
            Text(message)
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textPrimary)
                .frame(maxWidth: .infinity, alignment: .leading)
            if let retry {
                Button(action: retry) {
                    Text("重试")
                        .appTextStyle(.subheadline)
                        .foregroundStyle(AppColor.onAccent)
                        .padding(.horizontal, Spacing.sm)
                        .frame(minHeight: TouchTarget.minimum)
                        .background(AppColor.accent, in: Capsule())
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("\(accessibilityIdentifier).retry")
            }
        }
        .padding(.horizontal, Spacing.md)
        .padding(.vertical, Spacing.sm)
        .background(
            AppColor.red.opacity(0.12),
            in: RoundedRectangle(cornerRadius: Radius.input, style: .continuous)
        )
        .accessibilityIdentifier(accessibilityIdentifier)
    }
}

/// Persistent offline notice.
struct OfflineBanner: View {
    private let message: String
    private let accessibilityIdentifier: String

    init(
        message: String = "当前离线，更改会在恢复网络后同步。",
        accessibilityIdentifier: String = "offlineBanner"
    ) {
        self.message = message
        self.accessibilityIdentifier = accessibilityIdentifier
    }

    var body: some View {
        HStack(alignment: .center, spacing: Spacing.sm) {
            Image(systemName: "wifi.slash")
                .foregroundStyle(AppColor.orange)
                .accessibilityHidden(true)
            Text(message)
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textPrimary)
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(.horizontal, Spacing.md)
        .padding(.vertical, Spacing.sm)
        .background(
            AppColor.orange.opacity(0.15),
            in: RoundedRectangle(cornerRadius: Radius.input, style: .continuous)
        )
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier(accessibilityIdentifier)
    }
}

#Preview("ToastView") {
    VStack(spacing: Spacing.md) {
        ToastView(message: "日程已保存", style: .success)
        ToastView(message: "同步失败，请重试", style: .error)
        ToastView(message: "已复制到剪贴板", style: .info)
    }
    .padding()
    .background(AppColor.groupedBackground)
}

#Preview("Banners") {
    VStack(spacing: Spacing.md) {
        ErrorBanner(message: "无法连接到服务器。", retry: {})
        OfflineBanner()
    }
    .padding()
}
