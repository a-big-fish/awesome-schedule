import SwiftUI
import AwesomeScheduleCore

/// Quick record: proofread the transcript, parse it and hand the draft to the
/// preview form. Typing uses the same entry point as speech (PRD §3.2).
struct QuickRecordView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var voiceModel = VoiceModel()

    private let initialText: String?
    private let initialEngine: SpeechEngine?

    init(initialText: String? = nil, initialEngine: SpeechEngine? = nil) {
        self.initialText = initialText
        self.initialEngine = initialEngine
    }

    var body: some View {
        NavigationStack {
            Group {
                switch voiceModel.phase {
                case .editing, .parsing:
                    editor
                case .previewing, .saving:
                    QuickRecordPreviewView(voiceModel: voiceModel)
                case .saved:
                    savedView
                }
            }
            .navigationTitle("快速记录")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("取消") { cancel() }
                        .accessibilityIdentifier("quick-record-cancel")
                }
            }
        }
        .accessibilityIdentifier("quick-record-screen")
        .task {
            voiceModel.configure(initialText: initialText, initialEngine: initialEngine)
        }
        .onDisappear {
            if voiceModel.isRecording {
                model.speech.cancelRecording()
                voiceModel.isRecording = false
            }
        }
    }

    // MARK: - Editor

    private var editor: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Spacing.md) {
                engineRow
                transcriptCard
                if let message = voiceModel.errorMessage {
                    ErrorBanner(
                        message: message,
                        retry: { retry() },
                        accessibilityIdentifier: "quick-record-error"
                    )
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
                if !voiceModel.warnings.isEmpty {
                    VoiceIssueCard(
                        title: "提示",
                        items: voiceModel.warnings,
                        systemImage: "exclamationmark.triangle.fill",
                        tint: AppColor.orange
                    )
                }
                recordingPanel
                actions
            }
            .padding(Spacing.md)
        }
        .background(AppColor.groupedBackground)
    }

    private var engineRow: some View {
        HStack(spacing: Spacing.xs) {
            Image(systemName: "waveform")
                .foregroundStyle(AppColor.accent)
                .accessibilityHidden(true)
            Text(engineText)
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textSecondary)
            Spacer(minLength: 0)
        }
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("quick-record-engine")
    }

    private var engineText: String {
        if let engine = voiceModel.engine {
            return "转写引擎：\(VoiceCopy.engineLabel(engine))"
        }
        return "键盘输入"
    }

    private var transcriptCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Spacing.xs) {
                SectionHeader(title: "识别文字", subtitle: "可删改后再解析")
                ZStack(alignment: .topLeading) {
                    if voiceModel.text.isEmpty {
                        Text("说出或输入日程，例如：明天下午三点和产品经理开会")
                            .appTextStyle(.body)
                            .foregroundStyle(AppColor.placeholderText)
                            .padding(.top, Spacing.xs)
                            .padding(.leading, Spacing.xxs)
                            .allowsHitTesting(false)
                    }
                    TextEditor(text: textBinding)
                        .appTextStyle(.body)
                        .frame(minHeight: 140)
                        .scrollContentBackground(.hidden)
                        .background(Color.clear)
                        .accessibilityIdentifier("quick-record-text")
                        .accessibilityLabel(Text("识别文字"))
                }
                characterCount
            }
        }
    }

    private var textBinding: Binding<String> {
        Binding(
            get: { voiceModel.text },
            set: { voiceModel.text = $0 }
        )
    }

    private var characterCount: some View {
        let count = voiceModel.text.count
        let over = count > VoiceCopy.maxCharacters
        return VStack(alignment: .leading, spacing: Spacing.xxs) {
            Text("\(count)/\(VoiceCopy.maxCharacters)")
                .appTextStyle(.caption)
                .monospacedDigit()
                .foregroundStyle(over ? AppColor.red : AppColor.textSecondary)
            if over {
                Text(VoiceCopy.tooLong)
                    .appTextStyle(.caption)
                    .foregroundStyle(AppColor.red)
            }
        }
        .accessibilityElement(children: .combine)
    }

    // MARK: - In-sheet recording

    @ViewBuilder
    private var recordingPanel: some View {
        switch model.speech.state {
        case .recording(let elapsed, let level):
            Card {
                HStack(spacing: Spacing.sm) {
                    WaveformView(level: level)
                        .frame(maxWidth: 120)
                    Text(VoiceCopy.timer(elapsed))
                        .appTextStyle(.headline)
                        .monospacedDigit()
                        .foregroundStyle(AppColor.textPrimary)
                    Spacer(minLength: 0)
                    stopButton
                }
            }
        case .transcribing:
            Card {
                HStack(spacing: Spacing.sm) {
                    ProgressView()
                    Text("正在转写…")
                        .appTextStyle(.subheadline)
                        .foregroundStyle(AppColor.textPrimary)
                }
            }
        default:
            EmptyView()
        }
    }

    private var stopButton: some View {
        Button {
            Task { await voiceModel.stopRecording(using: model) }
        } label: {
            Text("停止")
                .appTextStyle(.subheadline)
                .foregroundStyle(AppColor.onAccent)
                .padding(.horizontal, Spacing.md)
                .frame(minHeight: TouchTarget.minimum)
                .background(AppColor.accent, in: Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("quick-record-stop")
    }

    // MARK: - Actions

    private var actions: some View {
        VStack(spacing: Spacing.sm) {
            PrimaryButton(
                title: "解析并预览",
                systemImage: "sparkles",
                isLoading: voiceModel.phase == .parsing,
                accessibilityIdentifier: "quick-record-parse"
            ) {
                Task { await voiceModel.parse(using: model) }
            }
            .disabled(voiceModel.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)

            HStack(spacing: Spacing.sm) {
                SecondaryButton(
                    title: "重录",
                    systemImage: "mic.fill",
                    accessibilityIdentifier: "quick-record-rerecord"
                ) {
                    Task { await voiceModel.startRecording(using: model) }
                }
                SecondaryButton(
                    title: "重试",
                    systemImage: "arrow.clockwise",
                    accessibilityIdentifier: "quick-record-retry"
                ) {
                    retry()
                }
            }
        }
    }

    private var savedView: some View {
        VStack(spacing: Spacing.md) {
            Image(systemName: "checkmark.circle.fill")
                .font(.system(size: 44))
                .foregroundStyle(AppColor.green)
                .accessibilityHidden(true)
            Text("日程已保存")
                .appTextStyle(.headline)
                .foregroundStyle(AppColor.textPrimary)
            SecondaryButton(
                title: "继续记录",
                systemImage: "plus",
                accessibilityIdentifier: "quick-record-continue"
            ) {
                voiceModel.reset()
            }
        }
        .padding(Spacing.lg)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(AppColor.groupedBackground)
    }

    private func retry() {
        Task {
            if voiceModel.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                await voiceModel.startRecording(using: model)
            } else {
                await voiceModel.parse(using: model)
            }
        }
    }

    private func cancel() {
        if voiceModel.isRecording {
            model.speech.cancelRecording()
        }
        voiceModel.reset()
        dismiss()
    }
}

#Preview("QuickRecordView") {
    QuickRecordView(initialText: "明天下午三点和产品经理开会", initialEngine: .local)
        .environment(AppModel(dependencies: Dependencies.make()))
}
