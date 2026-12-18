import Foundation

/// Formats and parses the "HH:mm" strings stored in `AppSettings`.
enum SettingsTime {
    static func date(from text: String) -> Date {
        let parts = text.split(separator: ":").compactMap { Int($0) }
        let hour = parts.count > 0 ? min(max(parts[0], 0), 23) : 8
        let minute = parts.count > 1 ? min(max(parts[1], 0), 59) : 0
        return Calendar.current.date(
            bySettingHour: hour,
            minute: minute,
            second: 0,
            of: Date()
        ) ?? Date()
    }

    static func string(from date: Date) -> String {
        let components = Calendar.current.dateComponents([.hour, .minute], from: date)
        let hour = components.hour ?? 0
        let minute = components.minute ?? 0
        return String(format: "%02d:%02d", hour, minute)
    }
}

/// The three default event types offered in Settings.
enum SettingsEventType: String, CaseIterable, Identifiable {
    case personal
    case interview
    case meeting

    var id: String { rawValue }

    var title: String {
        switch self {
        case .personal: "个人事项"
        case .interview: "面试"
        case .meeting: "会议"
        }
    }
}

/// Chinese copy shared by the Settings screens.
enum SettingsCopy {
    static let cloudASRConsent = "开启后，录音会经应用服务器转发至百度云转写。若配置了个人 Key 并开启个人转写，录音会直接发送至智谱。关闭云端语音或未同意时，仍使用随包模型在本机转写。"
    static let cloudParserConsent = "开启后，日程文本会经应用服务器发送至共享 GLM 解析；若配置了个人 Key，则优先直连智谱。关闭云端解析时，仅使用本机规则解析，断网也可用。"
    static let personalKeyNote = "Key 保存在系统钥匙串（Keychain），只发送给所选供应商，不进入快照、日志或诊断导出。"

    static func reminderOffsetLabel(_ minutes: Int) -> String {
        switch minutes {
        case 0: "准时"
        case 10: "提前 10 分钟"
        case 30: "提前 30 分钟"
        case 60: "提前 1 小时"
        case 180: "提前 3 小时"
        case 1440: "提前 1 天"
        default: "提前 \(minutes) 分钟"
        }
    }
}

/// Maps login failures to Chinese copy (PRD §7.4). Server `detail` text is
/// never shown raw and credentials are never logged.
enum LoginErrorCopy {
    static func message(for error: Error) -> String {
        if let apiError = error as? APIError {
            return message(for: apiError)
        }
        if String(describing: error).contains("invite_required") {
            return "当前仅支持邀请注册"
        }
        return "登录失败，请稍后重试"
    }

    static func message(for error: APIError) -> String {
        switch error {
        case .unauthorized:
            return "账号或密码不正确，或邮箱尚未验证"
        case .forbidden:
            return "登录表单已过期，请重试"
        case .rateLimited:
            return "尝试次数过多，请稍后再试"
        case .server(let status, let message):
            if message.contains("invite_required") {
                return "当前仅支持邀请注册"
            }
            if status == 503 {
                return "数据库暂时不可用，请稍后重试"
            }
            return "登录失败，请稍后重试"
        case .offline, .timeout, .network:
            return "网络不可用，请检查连接后重试"
        default:
            return "登录失败，请稍后重试"
        }
    }
}
