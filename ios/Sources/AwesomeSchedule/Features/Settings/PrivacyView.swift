import SwiftUI

/// Static summary of every data flow the app can use (PRD §3.2, §7.1).
struct PrivacyView: View {
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Spacing.lg) {
                SectionHeader(title: "隐私与数据流", subtitle: "本机优先，云端可选")
                privacyCard(
                    title: "本机处理（不上传）",
                    lines: [
                        "语音转写默认使用随安装包内置的模型，在本机完成。",
                        "文本解析默认使用本机规则，断网也可用。",
                    ]
                )
                privacyCard(
                    title: "云端语音（百度）",
                    lines: [
                        "开启云端语音后，录音经应用服务器转发至百度云转写。",
                        "未同意或关闭云端语音时，不会发送音频。",
                    ]
                )
                privacyCard(
                    title: "个人 Key 直连（智谱）",
                    lines: [
                        "配置个人 Key 并开启个人转写后，录音或文本直接发送至智谱。",
                        "Key 保存在系统钥匙串，只发送给智谱，不进入快照、日志、诊断导出或应用后端。",
                    ]
                )
                privacyCard(
                    title: "共享 GLM 解析",
                    lines: [
                        "开启云端解析且未配置个人 Key 时，文本经应用服务器发送至共享 GLM。",
                        "云端语音授权不等于云端文字授权，两者分别控制。",
                    ]
                )
                privacyCard(
                    title: "日程同步范围",
                    lines: [
                        "日程标题、时间、地点、备注、优先级、提醒等随账号同步到应用服务器。",
                        "语音原文按备注同步，保存前会明确提示。",
                    ]
                )
                privacyCard(
                    title: "留存与清理",
                    lines: [
                        "录音仅在当前操作内使用，取消或完成后清理。",
                        "本地日志滚动保留 7 天，单文件不超过 2MB。",
                        "导出诊断前移除账号、原文、日程、密钥和音频。",
                    ]
                )
                privacyCard(
                    title: "如何撤销",
                    lines: [
                        "在「我的 → 模型与解析」关闭云端语音或云端解析开关。",
                        "删除个人 Key，或退出登录以清理本地分区、Keychain 会话和个人 Key、Cookie。",
                    ]
                )
            }
            .padding(Spacing.md)
        }
        .background(AppColor.groupedBackground)
        .navigationTitle("隐私与数据流")
        .navigationBarTitleDisplayMode(.inline)
        .accessibilityIdentifier("privacy-screen")
    }

    private func privacyCard(title: String, lines: [String]) -> some View {
        Card {
            VStack(alignment: .leading, spacing: Spacing.xs) {
                Text(title)
                    .appTextStyle(.headline)
                    .foregroundStyle(AppColor.textPrimary)
                ForEach(lines, id: \.self) { line in
                    Text(line)
                        .appTextStyle(.footnote)
                        .foregroundStyle(AppColor.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }
}

#Preview("PrivacyView") {
    NavigationStack {
        PrivacyView()
    }
}
