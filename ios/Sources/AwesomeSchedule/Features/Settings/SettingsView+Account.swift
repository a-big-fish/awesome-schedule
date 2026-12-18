import Foundation
import SwiftUI

extension SettingsView {
    @ViewBuilder
    var accountSection: some View {
        VStack(alignment: .leading, spacing: Spacing.sm) {
            SectionHeader(title: "账号", subtitle: "登录后可跨端同步日程")
            Card {
                VStack(alignment: .leading, spacing: Spacing.sm) {
                    if model.sessionExpired {
                        sessionExpiredBanner
                    }
                    if model.isSignedIn {
                        signedInContent
                    } else {
                        signedOutContent
                    }
                }
            }
        }
    }

    @ViewBuilder
    private var signedInContent: some View {
        FormRow(title: "当前账号") {
            Text(accountDisplayName)
                .appTextStyle(.body)
                .foregroundStyle(AppColor.textSecondary)
                .accessibilityIdentifier("settings-account-name")
        }
        if let userId = model.userId, !userId.isEmpty {
            FormRow(title: "用户 ID") {
                Text(maskedUserId(userId))
                    .appTextStyle(.footnote)
                    .foregroundStyle(AppColor.textSecondary)
                    .accessibilityIdentifier("settings-account-id")
            }
        }
        SecondaryButton(
            title: "退出登录",
            systemImage: "rectangle.portrait.and.arrow.right",
            accessibilityIdentifier: "settings-logout-button"
        ) {
            handleLogoutTap()
        }
        .disabled(settingsModel.isLoggingOut)
    }

    @ViewBuilder
    private var signedOutContent: some View {
        Text("登录后可同步日程、使用云端语音与解析。")
            .appTextStyle(.footnote)
            .foregroundStyle(AppColor.textSecondary)
        PrimaryButton(
            title: "登录",
            systemImage: "person.crop.circle",
            accessibilityIdentifier: "settings-login-button"
        ) {
            settingsModel.isShowingLogin = true
        }
    }

    private var sessionExpiredBanner: some View {
        HStack(alignment: .center, spacing: Spacing.sm) {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundStyle(AppColor.red)
                .accessibilityHidden(true)
            Text("登录已过期，请重新登录")
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textPrimary)
                .frame(maxWidth: .infinity, alignment: .leading)
            Button {
                settingsModel.isShowingLogin = true
            } label: {
                Text("登录")
                    .appTextStyle(.subheadline)
                    .foregroundStyle(AppColor.onAccent)
                    .padding(.horizontal, Spacing.sm)
                    .frame(minHeight: TouchTarget.minimum)
                    .background(AppColor.accent, in: Capsule())
            }
            .buttonStyle(.plain)
            .accessibilityIdentifier("settings-session-expired-login")
        }
        .padding(.horizontal, Spacing.md)
        .padding(.vertical, Spacing.sm)
        .background(
            AppColor.red.opacity(0.12),
            in: RoundedRectangle(cornerRadius: Radius.input, style: .continuous)
        )
        .accessibilityIdentifier("settings-session-expired")
    }

    var accountDisplayName: String {
        let name = model.displayName.trimmingCharacters(in: .whitespacesAndNewlines)
        if !name.isEmpty { return name }
        if let userId = model.userId, !userId.isEmpty { return maskedUserId(userId) }
        return "已登录"
    }

    func maskedUserId(_ id: String) -> String {
        guard id.count > 6 else { return id }
        return "\(id.prefix(3))***\(id.suffix(3))"
    }

    func handleLogoutTap() {
        if model.pendingCount > 0 {
            settingsModel.isShowingLogoutConfirm = true
        } else {
            performLogout(force: false)
        }
    }

    func performLogout(force: Bool) {
        guard !settingsModel.isLoggingOut else { return }
        settingsModel.isLoggingOut = true
        settingsModel.errorMessage = nil
        Task {
            let success = await model.logout(force: force)
            settingsModel.isLoggingOut = false
            if success {
                model.toast = ToastMessage(text: "已退出登录", style: .success)
            } else {
                settingsModel.errorMessage = "退出登录失败，请稍后重试"
            }
        }
    }
}
