import Foundation
import SwiftUI
import UIKit
import UserNotifications

extension SettingsView {
    @ViewBuilder
    var notificationsSection: some View {
        VStack(alignment: .leading, spacing: Spacing.sm) {
            SectionHeader(title: "提醒", subtitle: "本地通知，不依赖推送服务")
            Card {
                VStack(alignment: .leading, spacing: Spacing.sm) {
                    FormRow(title: "通知权限") {
                        Text(notificationStatusText)
                            .appTextStyle(.body)
                            .foregroundStyle(AppColor.textSecondary)
                            .accessibilityIdentifier("settings-notification-status")
                    }
                    FormRow(title: "已安排提醒") {
                        Text("\(settingsModel.pendingNotificationCount) 条")
                            .appTextStyle(.body)
                            .foregroundStyle(AppColor.textSecondary)
                            .accessibilityIdentifier("settings-notification-pending")
                    }
                    if settingsModel.notificationStatus == .denied {
                        Text("通知权限已被拒绝，请在系统设置中允许通知。")
                            .appTextStyle(.footnote)
                            .foregroundStyle(AppColor.textSecondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    PrimaryButton(
                        title: "开启提醒",
                        systemImage: "bell.badge",
                        isLoading: settingsModel.isRequestingNotifications,
                        accessibilityIdentifier: "settings-notification-request"
                    ) {
                        requestNotifications()
                    }
                    if settingsModel.notificationStatus == .denied {
                        SecondaryButton(
                            title: "去系统设置",
                            systemImage: "gearshape",
                            accessibilityIdentifier: "settings-notification-open-settings"
                        ) {
                            openSystemSettings()
                        }
                    }
                }
            }
        }
    }

    private var notificationStatusText: String {
        switch settingsModel.notificationStatus {
        case .authorized: "已允许"
        case .denied: "已拒绝"
        case .notDetermined: "未请求"
        case .provisional: "临时允许"
        case .ephemeral: "临时授权"
        @unknown default: "未知"
        }
    }

    private func requestNotifications() {
        guard !settingsModel.isRequestingNotifications else { return }
        settingsModel.isRequestingNotifications = true
        Task {
            _ = await model.notifications.requestAuthorization()
            await settingsModel.refreshNotifications(using: model.notifications)
            settingsModel.isRequestingNotifications = false
        }
    }

    private func openSystemSettings() {
        guard let url = URL(string: UIApplication.openSettingsURLString) else { return }
        UIApplication.shared.open(url)
    }
}
