import SwiftUI
import AwesomeScheduleCore

/// Persistent voice bar on the schedule home: press-and-hold to record, drag
/// up to cancel, release to transcribe. Tap buttons cover start/stop/cancel and
/// keyboard input so no core action depends on a gesture (PRD §3.2, §5.2.7).
struct VoiceBarView: View {
    @Environment(AppModel.self) private var model
    @State private var voiceModel = VoiceModel()
    @State private var isPressing = false
    @State private var isCancelling = false
    @State private var pressStart = Date()
    @State private var dragTranslation: CGFloat = 0

    private let cancelThreshold: CGFloat = 60
    private let minimumHold: TimeInterval = 0.25

    var body: some View {
        @Bindable var bindable = voiceModel
        VStack(spacing: Spacing.xs) {
            if let message = voiceModel.errorMessage {
                ErrorBanner(
                    message: message,
                    retry: { retryCapture() },
                    accessibilityIdentifier: "voice-error"
                )
            }
            if isRecording {
                VoiceCancelZone(isCancelling: isCancelling, progress: cancelProgress) {
                    cancelCapture()
                }
            }
            bar
        }
        .sheet(isPresented: $bindable.isPresentingQuickRecord) {
            QuickRecordView(
                initialText: voiceModel.pendingText,
                initialEngine: voiceModel.pendingEngine
            )
            .environment(model)
            .presentationDetents([.medium, .large])
            .presentationDragIndicator(.visible)
        }
        .onChange(of: model.speech.state) { _, newState in
            handleStateChange(newState)
        }
    }

    // MARK: - Bar

    private var bar: some View {
        HStack(spacing: Spacing.xs) {
            VoiceRecordButton(state: model.speech.state) {
                toggleRecording()
            }
            holdArea
            VoiceKeyboardButton {
                presentQuickRecord(text: nil, engine: nil)
            }
        }
        .padding(.horizontal, Spacing.xs)
        .padding(.vertical, Spacing.xs)
        .background(
            AppColor.secondaryBackground,
            in: RoundedRectangle(cornerRadius: Radius.card, style: .continuous)
        )
        .overlay(
            RoundedRectangle(cornerRadius: Radius.card, style: .continuous)
                .strokeBorder(AppColor.separator, lineWidth: 1)
        )
        .appShadow(Shadow.card)
        .accessibilityIdentifier("voice-bar")
    }

    private var holdArea: some View {
        holdContent
            .frame(maxWidth: .infinity, minHeight: TouchTarget.minimum)
            .contentShape(Rectangle())
            .gesture(holdGesture)
            .accessibilityElement(children: .combine)
            .accessibilityLabel(Text(holdAccessibilityLabel))
            .accessibilityHint(Text("按住录音，上滑取消"))
    }

    @ViewBuilder
    private var holdContent: some View {
        switch model.speech.state {
        case .recording(let elapsed, let level):
            HStack(spacing: Spacing.xs) {
                WaveformView(level: level)
                    .frame(maxWidth: 120)
                VStack(alignment: .leading, spacing: 0) {
                    Text(VoiceCopy.timer(elapsed))
                        .appTextStyle(.headline)
                        .monospacedDigit()
                        .foregroundStyle(AppColor.textPrimary)
                    Text(VoiceCopy.engineLabel(expectedEngine(elapsed)))
                        .appTextStyle(.caption)
                        .foregroundStyle(AppColor.textSecondary)
                }
            }
        case .transcribing(let engine):
            HStack(spacing: Spacing.xs) {
                ProgressView()
                    .controlSize(.small)
                Text("正在转写…")
                    .appTextStyle(.subheadline)
                    .foregroundStyle(AppColor.textPrimary)
                Text(VoiceCopy.engineLabel(engine))
                    .appTextStyle(.caption)
                    .foregroundStyle(AppColor.textSecondary)
            }
        case .failed, .ready, .idle:
            Text("按住说话")
                .appTextStyle(.subheadline)
                .foregroundStyle(AppColor.textSecondary)
        }
    }

    private var holdGesture: some Gesture {
        DragGesture(minimumDistance: 0)
            .onChanged { value in
                if !isPressing {
                    isPressing = true
                    pressStart = Date()
                    VoiceHaptics.impact(.medium)
                    Task { await beginRecording() }
                }
                dragTranslation = value.translation.height
                if value.translation.height < -cancelThreshold {
                    if !isCancelling {
                        isCancelling = true
                        VoiceHaptics.impact(.rigid)
                        model.speech.cancelRecording()
                    }
                } else if value.translation.height > -cancelThreshold / 2, isCancelling {
                    isCancelling = false
                    Task { await beginRecording() }
                }
            }
            .onEnded { _ in
                let wasCancelling = isCancelling
                let held = Date().timeIntervalSince(pressStart)
                isPressing = false
                isCancelling = false
                dragTranslation = 0
                guard !wasCancelling else { return }
                if held < minimumHold {
                    model.speech.cancelRecording()
                    return
                }
                Task { await finishRecording() }
            }
    }

    // MARK: - Derived state

    private var isRecording: Bool {
        if case .recording = model.speech.state { return true }
        return false
    }

    private var cancelProgress: CGFloat {
        min(1, max(0, -dragTranslation / cancelThreshold))
    }

    private var holdAccessibilityLabel: String {
        switch model.speech.state {
        case .recording(let elapsed, _):
            return "正在录音 \(VoiceCopy.timer(elapsed))，\(VoiceCopy.engineLabel(expectedEngine(elapsed)))"
        case .transcribing(let engine):
            return "正在转写，\(VoiceCopy.engineLabel(engine))"
        case .failed:
            return "录音失败"
        case .ready:
            return "转写完成"
        case .idle:
            return "按住说话"
        }
    }

    private func expectedEngine(_ elapsed: TimeInterval) -> SpeechEngine {
        VoiceCopy.expectedEngine(
            settings: model.speech.settings,
            signedIn: model.speech.isSignedIn,
            online: model.speech.isOnline,
            elapsed: elapsed
        )
    }

    // MARK: - Actions

    private func beginRecording() async {
        voiceModel.errorMessage = nil
        do {
            try await model.speech.startRecording()
        } catch {
            voiceModel.errorMessage = VoiceCopy.microphoneUnavailable
        }
    }

    private func finishRecording() async {
        if let result = await model.speech.stopRecording() {
            presentQuickRecord(text: result.text, engine: result.engine)
        } else if case .failed(let message) = model.speech.state {
            voiceModel.errorMessage = message
        }
    }

    private func retryCapture() {
        voiceModel.errorMessage = nil
        Task { await beginRecording() }
    }

    private func toggleRecording() {
        switch model.speech.state {
        case .recording:
            Task { await finishRecording() }
        case .transcribing:
            break
        default:
            Task { await beginRecording() }
        }
    }

    private func cancelCapture() {
        VoiceHaptics.impact(.rigid)
        model.speech.cancelRecording()
        isPressing = false
        isCancelling = false
        dragTranslation = 0
    }

    private func presentQuickRecord(text: String?, engine: SpeechEngine?) {
        guard !voiceModel.isPresentingQuickRecord else { return }
        voiceModel.pendingText = text
        voiceModel.pendingEngine = engine
        voiceModel.errorMessage = nil
        voiceModel.isPresentingQuickRecord = true
        model.speech.reset()
    }

    private func handleStateChange(_ state: SpeechCoordinatorState) {
        switch state {
        case .ready(let text, let engine):
            if voiceModel.isPresentingQuickRecord {
                model.speech.reset()
            } else {
                presentQuickRecord(text: text, engine: engine)
            }
        case .failed(let message):
            // Auto-stop and interruption failures never return from
            // `stopRecording`, so surface them from the state change.
            voiceModel.errorMessage = message
        default:
            break
        }
    }
}

#Preview("VoiceBarView") {
    VoiceBarView()
        .environment(AppModel(dependencies: Dependencies.make()))
        .padding()
        .background(AppColor.groupedBackground)
}
