import Foundation
import SwiftUI

extension SettingsView {
    @ViewBuilder
    var modelsSection: some View {
        VStack(alignment: .leading, spacing: Spacing.sm) {
            SectionHeader(title: "模型与解析", subtitle: "分别控制语音转写与文本解析的发送路径")
            Card {
                VStack(alignment: .leading, spacing: Spacing.sm) {
                    Toggle(isOn: cloudASRToggle) {
                        toggleLabel(
                            title: "云端语音识别",
                            detail: "开启后录音经应用服务器转发至百度云转写；关闭后只用本机模型。"
                        )
                    }
                    .accessibilityIdentifier("settings-cloud-asr-toggle")
                    Divider()
                    Toggle(isOn: personalASRToggle) {
                        toggleLabel(
                            title: "个人直连转写",
                            detail: "开启后录音直接发送至智谱，需先配置个人 Key；失败后 30 分钟内改用本机。"
                        )
                    }
                    .accessibilityIdentifier("settings-personal-asr-toggle")
                    Divider()
                    Toggle(isOn: cloudParserToggle) {
                        toggleLabel(
                            title: "云端 GLM 解析",
                            detail: "开启后文本经应用服务器发送至共享 GLM；关闭时只用本机规则。"
                        )
                    }
                    .accessibilityIdentifier("settings-cloud-parser-toggle")
                    Divider()
                    Toggle(isOn: personalParserToggle) {
                        toggleLabel(
                            title: "个人 Key 解析",
                            detail: "开启后文本直接发送至智谱，需先配置个人 Key。"
                        )
                    }
                    .accessibilityIdentifier("settings-personal-parser-toggle")
                    Divider()
                    personalKeyContent
                }
            }
        }
    }

    private func toggleLabel(title: String, detail: String) -> some View {
        VStack(alignment: .leading, spacing: Spacing.xxs) {
            Text(title)
                .appTextStyle(.body)
                .foregroundStyle(AppColor.textPrimary)
            Text(detail)
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textSecondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var cloudASRToggle: Binding<Bool> {
        Binding(
            get: { model.settings.cloudASREnabled && model.settings.hasAcceptedCloudASR },
            set: { newValue in
                if newValue && !model.settings.hasAcceptedCloudASR {
                    settingsModel.isShowingCloudASRConsent = true
                } else {
                    Task { await model.updateSettings { $0.cloudASREnabled = newValue } }
                }
            }
        )
    }

    private var personalASRToggle: Binding<Bool> {
        Binding(
            get: { model.settings.personalASREnabled },
            set: { newValue in
                Task { await model.updateSettings { $0.personalASREnabled = newValue } }
            }
        )
    }

    private var cloudParserToggle: Binding<Bool> {
        Binding(
            get: { model.settings.cloudParserEnabled && model.settings.hasAcceptedCloudParser },
            set: { newValue in
                if newValue && !model.settings.hasAcceptedCloudParser {
                    settingsModel.isShowingCloudParserConsent = true
                } else {
                    Task { await model.updateSettings { $0.cloudParserEnabled = newValue } }
                }
            }
        )
    }

    private var personalParserToggle: Binding<Bool> {
        Binding(
            get: { model.settings.personalParserEnabled },
            set: { newValue in
                Task { await model.updateSettings { $0.personalParserEnabled = newValue } }
            }
        )
    }

    @ViewBuilder
    private var personalKeyContent: some View {
        VStack(alignment: .leading, spacing: Spacing.sm) {
            FormRow(title: "个人 Key") {
                Text(personalKeyStatusText)
                    .appTextStyle(.body)
                    .foregroundStyle(AppColor.textSecondary)
                    .accessibilityIdentifier("settings-personal-key-status")
            }
            SecureField("粘贴 API Key", text: $settingsModel.personalKeyInput)
                .textContentType(.password)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .padding(.horizontal, Spacing.sm)
                .frame(minHeight: ControlHeight.input)
                .background(
                    AppColor.tertiaryBackground,
                    in: RoundedRectangle(cornerRadius: Radius.input, style: .continuous)
                )
                .accessibilityIdentifier("settings-personal-key-field")
            HStack(spacing: Spacing.sm) {
                PrimaryButton(
                    title: "保存",
                    systemImage: "key.fill",
                    isLoading: settingsModel.isSavingKey,
                    accessibilityIdentifier: "settings-personal-key-save"
                ) {
                    savePersonalKey()
                }
                .disabled(
                    settingsModel.personalKeyInput
                        .trimmingCharacters(in: .whitespacesAndNewlines)
                        .isEmpty
                )
                SecondaryButton(
                    title: "清除",
                    systemImage: "trash",
                    accessibilityIdentifier: "settings-personal-key-clear"
                ) {
                    settingsModel.isShowingKeyClearConfirm = true
                }
                .disabled(!model.speech.settings.personalKeyConfigured)
            }
            Text(SettingsCopy.personalKeyNote)
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textSecondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var personalKeyStatusText: String {
        model.speech.settings.personalKeyConfigured ? "已配置" : "未配置"
    }

    private func savePersonalKey() {
        let key = settingsModel.personalKeyInput.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !key.isEmpty else {
            settingsModel.errorMessage = "请输入个人 Key"
            return
        }
        guard !settingsModel.isSavingKey else { return }
        settingsModel.isSavingKey = true
        settingsModel.errorMessage = nil
        Task {
            do {
                try await model.savePersonalKey(key)
                settingsModel.personalKeyInput = ""
                model.toast = ToastMessage(text: "个人 Key 已保存", style: .success)
            } catch let error as AppModelError {
                switch error {
                case .emptyPersonalKey:
                    settingsModel.errorMessage = "请输入个人 Key"
                case .notSignedIn:
                    settingsModel.errorMessage = "请先登录后再配置个人 Key"
                }
            } catch {
                settingsModel.errorMessage = "保存个人 Key 失败，请稍后重试"
            }
            settingsModel.isSavingKey = false
        }
    }

    func clearPersonalKey() {
        Task {
            await model.deletePersonalKey()
            settingsModel.personalKeyInput = ""
            model.toast = ToastMessage(text: "已清除个人 Key", style: .success)
        }
    }

    func confirmCloudASR() {
        Task {
            await model.updateSettings { settings in
                settings.hasAcceptedCloudASR = true
                settings.cloudASREnabled = true
            }
        }
    }

    func confirmCloudParser() {
        Task {
            await model.updateSettings { settings in
                settings.hasAcceptedCloudParser = true
                settings.cloudParserEnabled = true
            }
        }
    }
}
