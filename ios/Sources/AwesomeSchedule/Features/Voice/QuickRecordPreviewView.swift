import SwiftUI
import AwesomeScheduleCore

/// Editable preview of a parsed voice draft. Nothing is written until the user
/// taps save; the draft stays in memory on failure (PRD §3.2).
struct QuickRecordPreviewView: View {
    @Bindable var voiceModel: VoiceModel
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss

    let priorityPresets = [1, 5, 10, 15, 20]
    let reminderPresets = [0, 5, 10, 15, 30, 60]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Spacing.md) {
                banners
                basicCard
                timeCard
                detailCard
                priorityCard
                reminderCard
                actions
            }
            .padding(Spacing.md)
        }
        .background(AppColor.groupedBackground)
        .accessibilityIdentifier("quick-record-preview")
        .alert("时间重叠", isPresented: $voiceModel.isShowingConflict) {
            Button("确认重叠并保存") { confirmOverlap() }
            Button("取消", role: .cancel) { voiceModel.clearConflict() }
        } message: {
            Text(AppCopy.conflictMessage(voiceModel.conflictTitles))
        }
        .alert("需要登录", isPresented: $voiceModel.isShowingLoginPrompt) {
            Button("知道了", role: .cancel) { voiceModel.isShowingLoginPrompt = false }
        } message: {
            Text(VoiceCopy.loginPrompt)
        }
    }

    // MARK: - Banners

    @ViewBuilder
    private var banners: some View {
        if let message = voiceModel.errorMessage {
            ErrorBanner(message: message, accessibilityIdentifier: "quick-record-save-error")
        }
        if let engine = voiceModel.parseEngine {
            Text("解析引擎：\(VoiceCopy.parseEngineLabel(engine))")
                .appTextStyle(.caption)
                .foregroundStyle(AppColor.textSecondary)
        }
        if let fallback = voiceModel.fallbackReason {
            VoiceNoteBanner(
                text: fallback,
                systemImage: "arrow.triangle.2.circlepath",
                tint: AppColor.orange
            )
        }
        if !voiceModel.missingFields.isEmpty {
            VoiceIssueCard(
                title: "待补字段",
                items: voiceModel.missingFields,
                systemImage: "questionmark.circle.fill",
                tint: AppColor.orange
            )
        }
        if !voiceModel.assumptions.isEmpty {
            VoiceIssueCard(
                title: "解析假设",
                items: voiceModel.assumptions,
                systemImage: "info.circle.fill",
                tint: AppColor.accent
            )
        }
        if !voiceModel.warnings.isEmpty {
            VoiceIssueCard(
                title: "提示",
                items: voiceModel.warnings,
                systemImage: "exclamationmark.triangle.fill",
                tint: AppColor.orange
            )
        }
    }

    // MARK: - Actions

    private var actions: some View {
        VStack(spacing: Spacing.sm) {
            PrimaryButton(
                title: "保存",
                systemImage: "checkmark",
                isLoading: voiceModel.phase == .saving,
                accessibilityIdentifier: "quick-record-save"
            ) {
                Task { await save() }
            }
            SecondaryButton(
                title: "返回校对",
                systemImage: "chevron.left",
                accessibilityIdentifier: "quick-record-back"
            ) {
                voiceModel.returnToEditing()
            }
        }
    }

    private func save() async {
        let result = await voiceModel.save(using: model)
        switch result {
        case .saved:
            VoiceHaptics.notify(.success)
            model.toast = ToastMessage(text: VoiceCopy.saved, style: .success)
            dismiss()
        case .queued:
            VoiceHaptics.notify(.success)
            model.toast = ToastMessage(text: VoiceCopy.queued, style: .info)
            dismiss()
        case .conflict, .failed:
            break
        }
    }

    private func confirmOverlap() {
        guard let operationID = voiceModel.conflictOperationID else {
            voiceModel.clearConflict()
            return
        }
        Task {
            _ = await model.confirmOverlapAndRetry(operationID: operationID)
            voiceModel.clearConflict()
            voiceModel.phase = .saved
            dismiss()
        }
    }
}

private extension VoiceModel {
    /// Sample draft used by the SwiftUI preview only.
    static var previewDraft: VoiceModel {
        let model = VoiceModel()
        model.draft = EventDraft(
            title: "和产品经理开会",
            eventType: EventType.meeting.rawValue,
            startAt: Date().addingTimeInterval(3600),
            endAt: Date().addingTimeInterval(7200),
            locationText: "会议室 A",
            note: "[语音识别结果] 明天下午三点和产品经理开会",
            priority: 12,
            reminderOffsetsMinutes: [10],
            sourceText: "明天下午三点和产品经理开会",
            assumptions: ["未说明结束时间，按 1 小时处理"],
            missingFields: ["结束时间"]
        )
        model.phase = .previewing
        model.parseEngine = "rules"
        return model
    }
}

#Preview("QuickRecordPreviewView") {
    NavigationStack {
        QuickRecordPreviewView(voiceModel: .previewDraft)
            .environment(AppModel(dependencies: Dependencies.make()))
    }
}
