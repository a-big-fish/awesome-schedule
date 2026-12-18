import SwiftUI
import AwesomeScheduleCore

/// Tap-to-start/stop record button. Mirrors the press-and-hold gesture so the
/// core action never depends on a gesture (PRD §5.2.7).
struct VoiceRecordButton: View {
    let state: SpeechCoordinatorState
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Image(systemName: icon)
                .font(.system(size: 20, weight: .semibold))
                .foregroundStyle(tint)
                .frame(width: TouchTarget.minimum, height: TouchTarget.minimum)
                .background(background, in: Circle())
        }
        .buttonStyle(.plain)
        .disabled(isTranscribing)
        .accessibilityIdentifier("voice-record-button")
        .accessibilityLabel(Text(label))
    }

    private var isTranscribing: Bool {
        if case .transcribing = state { return true }
        return false
    }

    private var icon: String {
        switch state {
        case .recording: "stop.fill"
        case .transcribing: "waveform"
        default: "mic.fill"
        }
    }

    private var tint: Color {
        switch state {
        case .recording: Color.white
        default: AppColor.accent
        }
    }

    private var background: Color {
        switch state {
        case .recording: AppColor.red
        default: AppColor.accentTint
        }
    }

    private var label: String {
        switch state {
        case .recording: "停止录音"
        case .transcribing: "正在转写"
        default: "开始录音"
        }
    }
}

/// Opens the quick-record sheet for typing.
struct VoiceKeyboardButton: View {
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Image(systemName: "keyboard")
                .font(.system(size: 20, weight: .semibold))
                .foregroundStyle(AppColor.accent)
                .frame(width: TouchTarget.minimum, height: TouchTarget.minimum)
                .background(AppColor.accentTint, in: Circle())
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("voice-keyboard-button")
        .accessibilityLabel(Text("键盘输入"))
    }
}

/// Cancel target shown while recording. Tapping it cancels without a gesture.
struct VoiceCancelZone: View {
    let isCancelling: Bool
    let progress: CGFloat
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: Spacing.xs) {
                Image(systemName: "chevron.up")
                    .accessibilityHidden(true)
                Text(isCancelling ? "松手取消" : "上滑取消")
                    .appTextStyle(.footnote)
            }
            .foregroundStyle(isCancelling ? AppColor.red : AppColor.textSecondary)
            .padding(.horizontal, Spacing.md)
            .frame(minHeight: TouchTarget.minimum)
            .background(
                isCancelling ? AppColor.red.opacity(0.15) : AppColor.secondaryBackground,
                in: Capsule()
            )
            .overlay(
                Capsule().strokeBorder(
                    isCancelling ? AppColor.red : AppColor.separator,
                    lineWidth: 1
                )
            )
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("voice-cancel-zone")
        .accessibilityLabel(Text("取消录音"))
        .opacity(0.6 + 0.4 * progress)
    }
}
