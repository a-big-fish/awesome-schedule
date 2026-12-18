import SwiftUI

/// Primary capsule button: 52pt minimum height, accent fill, adaptive label.
struct PrimaryButton: View {
    private let title: String
    private let systemImage: String?
    private let isLoading: Bool
    private let accessibilityIdentifier: String
    private let action: () -> Void

    @Environment(\.isEnabled) private var isEnabled
    @ScaledMetric(relativeTo: .headline) private var iconSize: CGFloat = 17

    init(
        title: String,
        systemImage: String? = nil,
        isLoading: Bool = false,
        accessibilityIdentifier: String = "primaryButton",
        action: @escaping () -> Void
    ) {
        self.title = title
        self.systemImage = systemImage
        self.isLoading = isLoading
        self.accessibilityIdentifier = accessibilityIdentifier
        self.action = action
    }

    var body: some View {
        Button(action: action) {
            HStack(spacing: Spacing.xs) {
                if isLoading {
                    ProgressView()
                        .progressViewStyle(.circular)
                        .tint(AppColor.onAccent)
                        .accessibilityHidden(true)
                } else if let systemImage {
                    Image(systemName: systemImage)
                        .font(.system(size: iconSize, weight: .semibold))
                        .accessibilityHidden(true)
                }
                Text(title)
                    .appTextStyle(.headline)
                    .multilineTextAlignment(.center)
            }
            .foregroundStyle(AppColor.onAccent)
            .padding(.horizontal, Spacing.lg)
            .padding(.vertical, Spacing.sm)
            .frame(maxWidth: .infinity, minHeight: ControlHeight.primaryButton)
            .background(AppColor.accent, in: Capsule())
            .opacity(isEnabled && !isLoading ? 1 : 0.4)
        }
        .buttonStyle(.plain)
        .disabled(isLoading)
        .accessibilityIdentifier(accessibilityIdentifier)
        .accessibilityLabel(Text(title))
        .accessibilityValue(isLoading ? Text("加载中") : Text(""))
    }
}

/// Secondary capsule button: 48pt minimum height, accent stroke, no fill.
struct SecondaryButton: View {
    private let title: String
    private let systemImage: String?
    private let accessibilityIdentifier: String
    private let action: () -> Void

    @Environment(\.isEnabled) private var isEnabled
    @ScaledMetric(relativeTo: .headline) private var iconSize: CGFloat = 17

    init(
        title: String,
        systemImage: String? = nil,
        accessibilityIdentifier: String = "secondaryButton",
        action: @escaping () -> Void
    ) {
        self.title = title
        self.systemImage = systemImage
        self.accessibilityIdentifier = accessibilityIdentifier
        self.action = action
    }

    var body: some View {
        Button(action: action) {
            HStack(spacing: Spacing.xs) {
                if let systemImage {
                    Image(systemName: systemImage)
                        .font(.system(size: iconSize, weight: .semibold))
                        .accessibilityHidden(true)
                }
                Text(title)
                    .appTextStyle(.headline)
                    .multilineTextAlignment(.center)
            }
            .foregroundStyle(AppColor.accent)
            .padding(.horizontal, Spacing.lg)
            .padding(.vertical, Spacing.sm)
            .frame(maxWidth: .infinity, minHeight: ControlHeight.button)
            .background(Capsule().strokeBorder(AppColor.accent, lineWidth: 1.5))
            .opacity(isEnabled ? 1 : 0.4)
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier(accessibilityIdentifier)
        .accessibilityLabel(Text(title))
    }
}

#Preview("PrimaryButton") {
    VStack(spacing: Spacing.md) {
        PrimaryButton(title: "保存日程", systemImage: "checkmark") {}
        PrimaryButton(title: "保存中", isLoading: true) {}
        PrimaryButton(title: "不可用") {}
            .disabled(true)
    }
    .padding()
}

#Preview("SecondaryButton") {
    VStack(spacing: Spacing.md) {
        SecondaryButton(title: "取消") {}
        SecondaryButton(title: "添加标签", systemImage: "tag") {}
    }
    .padding()
}
