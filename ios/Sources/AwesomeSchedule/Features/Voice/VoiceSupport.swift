import Foundation
import UIKit
import AwesomeScheduleCore

/// Copy and formatting shared by the voice bar and the quick-record sheet.
enum VoiceCopy {
    static let maxCharacters = 500
    static let emptyText = "请先输入或说出日程内容"
    static let tooLong = "超过 500 字，请缩短或手动填写"
    static let needsInput = "请补充或修改后再解析"
    static let emptyDraft = "没有可保存的草稿，请重新解析"
    static let microphoneUnavailable = "无法使用麦克风，请检查系统设置或改用键盘输入"
    static let loginPrompt = "请先登录后再保存。草稿已保留，可在「我的」中登录后重试。"
    static let saved = "日程已保存"
    static let queued = "已保存到本地，联网后同步"

    static func engineLabel(_ engine: SpeechEngine) -> String {
        switch engine {
        case .local: "本机"
        case .baidu: "百度"
        case .personal: "个人"
        }
    }

    static func parseEngineLabel(_ engine: String) -> String {
        switch engine.lowercased() {
        case "rules", "rule", "local": "本机规则"
        case "glm", "cloud", "shared_glm": "云端 GLM"
        case "personal", "personal_glm": "个人 GLM"
        default: engine
        }
    }

    static func timer(_ elapsed: TimeInterval) -> String {
        let total = max(0, Int(elapsed))
        return String(format: "%02d:%02d", total / 60, total % 60)
    }

    static func eventTypeLabel(_ type: String) -> String {
        switch type {
        case EventType.personal.rawValue: "个人事项"
        case EventType.interview.rawValue: "面试"
        case EventType.meeting.rawValue: "会议"
        case EventType.exam.rawValue: "考试"
        case EventType.course.rawValue: "课程"
        case EventType.recruiting.rawValue: "招聘"
        default: type
        }
    }

    static func reminderLabel(_ minutes: Int) -> String {
        minutes == 0 ? "准时" : "提前 \(minutes) 分钟"
    }

    /// The engine the router would pick right now, shown while recording so the
    /// user sees the current path before the audio is sent (PRD §3.2).
    static func expectedEngine(
        settings: SpeechSettings,
        signedIn: Bool,
        online: Bool,
        elapsed: TimeInterval
    ) -> SpeechEngine {
        SpeechRouting.route(
            settings: settings,
            context: SpeechContext(
                signedIn: signedIn,
                online: online,
                duration: elapsed,
                now: Date()
            )
        )
    }
}

/// Haptic feedback used by the voice controls. Generators are created per call
/// so no state outlives the interaction.
@MainActor
enum VoiceHaptics {
    static func impact(_ style: UIImpactFeedbackGenerator.FeedbackStyle) {
        let generator = UIImpactFeedbackGenerator(style: style)
        generator.prepare()
        generator.impactOccurred()
    }

    static func notify(_ type: UINotificationFeedbackGenerator.FeedbackType) {
        let generator = UINotificationFeedbackGenerator()
        generator.prepare()
        generator.notificationOccurred(type)
    }
}
