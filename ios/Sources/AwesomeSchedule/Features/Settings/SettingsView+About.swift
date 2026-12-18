import Foundation
import SwiftUI

extension SettingsView {
    @ViewBuilder
    var aboutSection: some View {
        VStack(alignment: .leading, spacing: Spacing.sm) {
            SectionHeader(title: "关于", subtitle: "版本、更新与隐私")
            Card {
                VStack(alignment: .leading, spacing: Spacing.sm) {
                    FormRow(title: "当前版本") {
                        Text(appVersionText)
                            .appTextStyle(.body)
                            .foregroundStyle(AppColor.textSecondary)
                            .accessibilityIdentifier("settings-app-version")
                    }
                    if let latest = model.appVersion?.latestVersion, !latest.isEmpty {
                        FormRow(title: "最新版本") {
                            Text(latest)
                                .appTextStyle(.body)
                                .foregroundStyle(AppColor.textSecondary)
                                .accessibilityIdentifier("settings-latest-version")
                        }
                    }
                    if let url = updateURL {
                        Link(destination: url) {
                            HStack(spacing: Spacing.xs) {
                                Text("前往更新")
                                    .appTextStyle(.body)
                                Image(systemName: "arrow.up.right.square")
                            }
                            .foregroundStyle(AppColor.accent)
                            .frame(minHeight: TouchTarget.minimum)
                        }
                        .accessibilityIdentifier("settings-update-link")
                    }
                    if model.versionCheckUnavailable {
                        Text("暂时无法检查更新，请稍后重试。")
                            .appTextStyle(.footnote)
                            .foregroundStyle(AppColor.textSecondary)
                            .accessibilityIdentifier("settings-version-unavailable")
                    }
                    PrimaryButton(
                        title: "检查更新",
                        systemImage: "arrow.triangle.2.circlepath",
                        isLoading: settingsModel.isCheckingVersion,
                        accessibilityIdentifier: "settings-check-version"
                    ) {
                        checkVersion()
                    }
                    Divider()
                    NavigationLink {
                        PrivacyView()
                    } label: {
                        HStack {
                            Text("隐私与数据流")
                                .appTextStyle(.body)
                                .foregroundStyle(AppColor.textPrimary)
                            Spacer()
                            Image(systemName: "chevron.right")
                                .foregroundStyle(AppColor.textTertiary)
                        }
                        .frame(minHeight: TouchTarget.minimum)
                    }
                    .accessibilityIdentifier("settings-privacy-link")
                }
            }
        }
    }

    @ViewBuilder
    var diagnosticsSection: some View {
        VStack(alignment: .leading, spacing: Spacing.sm) {
            SectionHeader(title: "诊断", subtitle: "排查问题时导出")
            Card {
                VStack(alignment: .leading, spacing: Spacing.sm) {
                    Text("导出内容不包含账号、日程原文、密钥、Cookie 或音频。")
                        .appTextStyle(.footnote)
                        .foregroundStyle(AppColor.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                    PrimaryButton(
                        title: "导出脱敏诊断",
                        systemImage: "square.and.arrow.up",
                        isLoading: settingsModel.isExporting,
                        accessibilityIdentifier: "settings-export-diagnostics"
                    ) {
                        exportDiagnostics()
                    }
                }
            }
        }
    }

    private var appVersionText: String {
        let info = Bundle.main.infoDictionary
        let short = (info?["CFBundleShortVersionString"] as? String) ?? "—"
        let build = (info?["CFBundleVersion"] as? String) ?? "—"
        return "\(short) (\(build))"
    }

    private var updateURL: URL? {
        guard let raw = model.appVersion?.updateUrl, !raw.isEmpty else { return nil }
        return URL(string: raw)
    }

    private func checkVersion() {
        guard !settingsModel.isCheckingVersion else { return }
        settingsModel.isCheckingVersion = true
        Task {
            await model.checkAppVersion()
            settingsModel.isCheckingVersion = false
        }
    }

    private func exportDiagnostics() {
        guard !settingsModel.isExporting else { return }
        settingsModel.isExporting = true
        settingsModel.errorMessage = nil
        Task {
            let url = await model.exportDiagnostics()
            settingsModel.isExporting = false
            if let url {
                settingsModel.diagnosticsURL = url
                settingsModel.isShowingDiagnostics = true
            } else {
                settingsModel.errorMessage = "导出诊断失败，请稍后重试"
            }
        }
    }
}
