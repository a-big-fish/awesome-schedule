import Foundation
import AwesomeScheduleCore

/// The sync status shown by the shell (PRD §8.4).
public enum SyncState: Equatable, Sendable {
    case idle
    case syncing
    case offline
    case failed(String)
    case sessionExpired
}

public enum ToastStyle: Equatable, Sendable {
    case success
    case error
    case info
}

public struct ToastMessage: Equatable, Sendable, Identifiable {
    public let id: UUID
    public let text: String
    public let style: ToastStyle

    public init(text: String, style: ToastStyle) {
        self.id = UUID()
        self.text = text
        self.style = style
    }
}

public enum SaveOutcome: Equatable, Sendable {
    case saved(eventID: String)
    case queued(eventID: String)
    case conflict(titles: [String], operationID: String)
    case failed(message: String)
}

/// The editable fields of one event. The editor owns the draft; the model turns
/// it into a `CalendarSyncCommand`.
public struct EventEditorInput: Equatable, Sendable {
    public var title: String
    public var eventType: String
    public var startAt: Date
    public var endAt: Date
    public var timezone: String
    public var allDay: Bool
    public var workdayOnly: Bool
    public var skipWeekends: Bool
    public var locationText: String?
    public var locationUrl: String?
    public var note: String?
    public var position: String?
    public var priority: Int
    public var reminderOffsetsMinutes: [Int]
    public var referenceLinks: [ReferenceLink]
    public var repeatWeekdays: [Int]

    public init(
        title: String,
        eventType: String = EventType.personal.rawValue,
        startAt: Date,
        endAt: Date,
        timezone: String = "Asia/Shanghai",
        allDay: Bool = false,
        workdayOnly: Bool = true,
        skipWeekends: Bool = false,
        locationText: String? = nil,
        locationUrl: String? = nil,
        note: String? = nil,
        position: String? = nil,
        priority: Int = 10,
        reminderOffsetsMinutes: [Int] = [],
        referenceLinks: [ReferenceLink] = [],
        repeatWeekdays: [Int] = []
    ) {
        self.title = title
        self.eventType = eventType
        self.startAt = startAt
        self.endAt = endAt
        self.timezone = timezone
        self.allDay = allDay
        self.workdayOnly = workdayOnly
        self.skipWeekends = skipWeekends
        self.locationText = locationText
        self.locationUrl = locationUrl
        self.note = note
        self.position = position
        self.priority = priority
        self.reminderOffsetsMinutes = reminderOffsetsMinutes
        self.referenceLinks = referenceLinks
        self.repeatWeekdays = repeatWeekdays
    }

    /// Prefills the editor from a stored event.
    public init(event: Event) {
        self.init(
            title: event.title,
            eventType: event.type,
            startAt: event.startAt,
            endAt: event.endAt,
            timezone: event.timezone,
            allDay: event.allDay,
            workdayOnly: event.workdayOnly,
            skipWeekends: event.skipWeekends,
            locationText: event.locationText,
            locationUrl: event.locationUrl,
            note: event.note,
            position: event.position,
            priority: event.priority,
            reminderOffsetsMinutes: event.reminderOffsetsMinutes,
            referenceLinks: event.referenceLinks,
            repeatWeekdays: event.repeatWeekdays
        )
    }
}

public enum ParseOutcome: Equatable, Sendable {
    case parsed(EventDraft, engine: String, fallbackReason: String?)
    case needsInput(ParseResult)
    case failed(message: String)
}

public enum AppRoute: Equatable, Sendable {
    case event(id: String, day: String?)
    case day(String)
}

/// Errors the model raises before any network call.
public enum AppModelError: Error, Equatable, Sendable {
    case notSignedIn
    case emptyPersonalKey
}

extension CalendarEventInput {
    /// Builds the `event` payload from an editor draft.
    static func from(_ input: EventEditorInput) -> CalendarEventInput {
        create(
            title: input.title,
            type: input.eventType,
            startAt: input.startAt,
            endAt: input.endAt,
            timezone: input.timezone,
            allDay: input.allDay,
            skipWeekends: input.skipWeekends,
            workdayOnly: input.workdayOnly,
            repeatWeekdays: input.repeatWeekdays,
            reminderOffsetsMinutes: input.reminderOffsetsMinutes,
            locationText: input.locationText,
            locationUrl: input.locationUrl,
            note: input.note,
            position: input.position,
            referenceLinks: input.referenceLinks,
            priority: input.priority
        )
    }

    /// Builds the `base_event` payload from the stored event.
    static func from(_ event: Event) -> CalendarEventInput {
        create(
            title: event.title,
            type: event.type,
            startAt: event.startAt,
            endAt: event.endAt,
            timezone: event.timezone,
            allDay: event.allDay,
            skipWeekends: event.skipWeekends,
            workdayOnly: event.workdayOnly,
            repeatWeekdays: event.repeatWeekdays,
            reminderOffsetsMinutes: event.reminderOffsetsMinutes,
            locationText: event.locationText,
            locationUrl: event.locationUrl,
            note: event.note,
            position: event.position,
            referenceLinks: event.referenceLinks,
            priority: event.priority
        )
    }
}

extension Event {
    /// Projected occurrences carry `parent~YYYY-MM-DD`; sync targets the parent.
    var parentID: String {
        guard let range = id.range(of: "~") else { return id }
        return String(id[..<range.lowerBound])
    }

    /// The occurrence day of a projected instance, or nil for a plain event.
    var occurrenceDay: String? {
        guard let range = id.range(of: "~") else { return nil }
        let day = String(id[range.upperBound...])
        return day.isEmpty ? nil : day
    }
}

/// Build metadata for diagnostics and the version check.
enum AppInfo {
    static var versionString: String {
        let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
        let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? ""
        return build.isEmpty ? version : "\(version) (\(build))"
    }
}

/// Chinese copy for every failure (PRD §7.4). Server `detail` text is never
/// shown raw.
enum AppCopy {
    static let generic = "操作未完成，请稍后重试"
    static let offline = "当前离线，更改会在恢复网络后同步。"
    static let timeout = "网络超时，请稍后重试"
    static let cancelled = "操作已取消"
    static let sessionExpired = "登录已过期，请重新登录"
    static let forbidden = "没有权限执行此操作"
    static let conflictPrefix = "与已有日程时间重叠"
    static let editConflict = "草稿已保留，请核对最新日程后再修改"
    static let rateLimited = "操作过于频繁，请稍后再试"
    static let server = "服务暂时不可用，请稍后重试"
    static let decoding = "服务返回了无法识别的内容"
    static let loginRequired = "请先登录后再保存"
    static let emptyKey = "请输入个人 Key"
    static let outboxFull = "待同步操作已满，请先联网同步"
    static let saveFailed = "保存失败，请稍后重试"
    static let cloudParserFallback = "云端解析不可用，已改用本机规则"
    static let emptyText = "请先输入或说出日程内容"
    static let textTooLong = "内容超过 500 字，请缩短或手动填写"
    static let missingTime = "请补充开始和结束时间"

    /// Keeps a server message only when it is already Chinese; anything else
    /// falls back to local copy so English never reaches the user.
    static func sanitized(_ message: String) -> String {
        let trimmed = message.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return generic }
        let hasCJK = trimmed.unicodeScalars.contains { (0x4E00...0x9FFF).contains($0.value) }
        return hasCJK ? trimmed : generic
    }

    static func conflictMessage(_ titles: [String]) -> String {
        let shown = titles.prefix(3).joined(separator: "、")
        return shown.isEmpty ? conflictPrefix : "\(conflictPrefix)：\(shown)"
    }
}

extension APIError {
    /// User-facing Chinese copy. Server `detail` strings are never shown raw.
    var userMessage: String {
        switch self {
        case .network, .offline: return AppCopy.offline
        case .timeout: return AppCopy.timeout
        case .cancelled: return AppCopy.cancelled
        case .unauthorized: return AppCopy.sessionExpired
        case .forbidden: return AppCopy.forbidden
        case .conflict: return AppCopy.conflictPrefix
        case .editConflict: return AppCopy.editConflict
        case .rateLimited: return AppCopy.rateLimited
        case .server(let status, let message):
            return (500...599).contains(status) ? AppCopy.server : AppCopy.sanitized(message)
        case .decoding, .invalidResponse: return AppCopy.decoding
        }
    }

    /// Stable code for diagnostics; never contains user content.
    var errorCode: String {
        switch self {
        case .network: return "network"
        case .timeout: return "timeout"
        case .offline: return "offline"
        case .cancelled: return "cancelled"
        case .unauthorized: return "unauthorized"
        case .forbidden: return "forbidden"
        case .conflict: return "conflict"
        case .editConflict: return "edit_conflict"
        case .rateLimited: return "rate_limited"
        case .server(let status, _): return "server_\(status)"
        case .decoding: return "decoding"
        case .invalidResponse: return "invalid_response"
        }
    }
}
