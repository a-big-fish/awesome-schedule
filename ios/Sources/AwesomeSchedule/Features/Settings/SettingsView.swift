import SwiftUI

/// The "我的" tab: account, model switches, workday context, reminders, about,
/// diagnostics and logout (PRD §2.2, §3.2, §3.3, §7.2, §7.5).
struct SettingsView: View {
    @Environment(AppModel.self) var model
    @State var settingsModel = SettingsModel()

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: Spacing.lg) {
                    if let errorMessage = settingsModel.errorMessage {
                        ErrorBanner(
                            message: errorMessage,
                            accessibilityIdentifier: "settings-error"
                        )
                    }
                    accountSection
                    modelsSection
                    workdaySection
                    notificationsSection
                    aboutSection
                    diagnosticsSection
                }
                .padding(.horizontal, Spacing.md)
                .padding(.vertical, Spacing.md)
            }
            .background(AppColor.groupedBackground)
            .navigationTitle("我的")
            .accessibilityIdentifier("settings-screen")
            .sheet(isPresented: $settingsModel.isShowingLogin) {
                LoginView()
                    .environment(model)
            }
            .sheet(isPresented: $settingsModel.isShowingDiagnostics) {
                if let url = settingsModel.diagnosticsURL {
                    DiagnosticsView(url: url)
                }
            }
            .alert("开启云端语音识别？", isPresented: $settingsModel.isShowingCloudASRConsent) {
                Button("同意并开启") { confirmCloudASR() }
                Button("取消", role: .cancel) {}
            } message: {
                Text(SettingsCopy.cloudASRConsent)
            }
            .alert("开启云端解析？", isPresented: $settingsModel.isShowingCloudParserConsent) {
                Button("同意并开启") { confirmCloudParser() }
                Button("取消", role: .cancel) {}
            } message: {
                Text(SettingsCopy.cloudParserConsent)
            }
            .confirmationDialog(
                "还有 \(model.pendingCount) 条修改未同步，请先联网同步",
                isPresented: $settingsModel.isShowingLogoutConfirm,
                titleVisibility: .visible
            ) {
                Button("仍然登出", role: .destructive) { performLogout(force: true) }
                Button("取消", role: .cancel) {}
            } message: {
                Text("未同步修改将丢失。")
            }
            .confirmationDialog(
                "清除个人 Key？",
                isPresented: $settingsModel.isShowingKeyClearConfirm,
                titleVisibility: .visible
            ) {
                Button("清除", role: .destructive) { clearPersonalKey() }
                Button("取消", role: .cancel) {}
            } message: {
                Text("清除后语音与文本解析将不再使用个人 Key。")
            }
            .task {
                await settingsModel.refreshNotifications(using: model.notifications)
            }
        }
    }
}

#Preview("SettingsView") {
    SettingsView()
        .environment(AppModel(dependencies: Dependencies.make()))
}
