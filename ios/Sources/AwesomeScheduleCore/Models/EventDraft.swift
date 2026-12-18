import Foundation

public struct EventInterpretRequest: Codable, Equatable, Sendable {
    public var text: String
    public var timezone: String
    public var now: Date?
    public var workdayStart: String
    public var workdayEnd: String
    public var customLocations: [String]

    public init(
        text: String,
        timezone: String = "Asia/Shanghai",
        now: Date? = nil,
        workdayStart: String = "08:00",
        workdayEnd: String = "18:00",
        customLocations: [String] = []
    ) {
        self.text = text
        self.timezone = timezone
        self.now = now
        self.workdayStart = workdayStart
        self.workdayEnd = workdayEnd
        self.customLocations = customLocations
    }

    enum CodingKeys: String, CodingKey {
        case text
        case timezone
        case now
        case workdayStart = "workday_start"
        case workdayEnd = "workday_end"
        case customLocations = "custom_locations"
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(text, forKey: .text)
        try container.encode(timezone, forKey: .timezone)
        if let now {
            try container.encode(ISO8601.format(now), forKey: .now)
        }
        try container.encode(workdayStart, forKey: .workdayStart)
        try container.encode(workdayEnd, forKey: .workdayEnd)
        try container.encode(customLocations, forKey: .customLocations)
    }
}

public struct EventDraft: Codable, Equatable, Sendable {
    public var title: String
    public var eventType: String
    public var startAt: Date?
    public var endAt: Date?
    public var dateOnly: Bool
    public var allDay: Bool
    public var timezone: String
    public var workdayOnly: Bool
    public var skipWeekends: Bool
    public var locationText: String?
    public var locationUrl: String?
    public var position: String?
    public var note: String?
    public var priority: Int
    public var reminderOffsetsMinutes: [Int]
    public var repeatWeekdays: [Int]
    public var referenceLinks: [ReferenceLink]
    public var sourceText: String
    public var confidence: Double
    public var assumptions: [String]
    public var missingFields: [String]
    public var warnings: [String]

    public init(
        title: String,
        eventType: String = EventType.personal.rawValue,
        startAt: Date? = nil,
        endAt: Date? = nil,
        dateOnly: Bool = false,
        allDay: Bool = false,
        timezone: String = "Asia/Shanghai",
        workdayOnly: Bool = true,
        skipWeekends: Bool = false,
        locationText: String? = nil,
        locationUrl: String? = nil,
        position: String? = nil,
        note: String? = nil,
        priority: Int = 10,
        reminderOffsetsMinutes: [Int] = [],
        repeatWeekdays: [Int] = [],
        referenceLinks: [ReferenceLink] = [],
        sourceText: String = "",
        confidence: Double = 0,
        assumptions: [String] = [],
        missingFields: [String] = [],
        warnings: [String] = []
    ) {
        self.title = title
        self.eventType = eventType
        self.startAt = startAt
        self.endAt = endAt
        self.dateOnly = dateOnly
        self.allDay = allDay
        self.timezone = timezone
        self.workdayOnly = workdayOnly
        self.skipWeekends = skipWeekends
        self.locationText = locationText
        self.locationUrl = locationUrl
        self.position = position
        self.note = note
        self.priority = priority
        self.reminderOffsetsMinutes = reminderOffsetsMinutes
        self.repeatWeekdays = repeatWeekdays
        self.referenceLinks = referenceLinks
        self.sourceText = sourceText
        self.confidence = confidence
        self.assumptions = assumptions
        self.missingFields = missingFields
        self.warnings = warnings
    }

    enum CodingKeys: String, CodingKey {
        case title
        case eventType = "event_type"
        case startAt = "start_at"
        case endAt = "end_at"
        case dateOnly = "date_only"
        case allDay = "all_day"
        case timezone
        case workdayOnly = "workday_only"
        case skipWeekends = "skip_weekends"
        case locationText = "location_text"
        case locationUrl = "location_url"
        case position
        case note
        case priority
        case reminderOffsetsMinutes = "reminder_offsets_minutes"
        case repeatWeekdays = "repeat_weekdays"
        case referenceLinks = "reference_links"
        case sourceText = "source_text"
        case confidence
        case assumptions
        case missingFields = "missing_fields"
        case warnings
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        title = try container.decodeIfPresent(String.self, forKey: .title) ?? ""
        eventType = try container.decodeIfPresent(String.self, forKey: .eventType) ?? EventType.personal.rawValue
        startAt = try container.decodeIfPresent(String.self, forKey: .startAt).flatMap(ISO8601.parse)
        endAt = try container.decodeIfPresent(String.self, forKey: .endAt).flatMap(ISO8601.parse)
        dateOnly = try container.decodeIfPresent(Bool.self, forKey: .dateOnly) ?? false
        allDay = try container.decodeIfPresent(Bool.self, forKey: .allDay) ?? false
        timezone = try container.decodeIfPresent(String.self, forKey: .timezone) ?? "Asia/Shanghai"
        workdayOnly = try container.decodeIfPresent(Bool.self, forKey: .workdayOnly) ?? true
        skipWeekends = try container.decodeIfPresent(Bool.self, forKey: .skipWeekends) ?? false
        locationText = try container.decodeIfPresent(String.self, forKey: .locationText)
        locationUrl = try container.decodeIfPresent(String.self, forKey: .locationUrl)
        position = try container.decodeIfPresent(String.self, forKey: .position)
        note = try container.decodeIfPresent(String.self, forKey: .note)
        priority = try container.decodeIfPresent(Int.self, forKey: .priority) ?? 10
        reminderOffsetsMinutes = try container.decodeIfPresent([Int].self, forKey: .reminderOffsetsMinutes) ?? []
        repeatWeekdays = try container.decodeIfPresent([Int].self, forKey: .repeatWeekdays) ?? []
        referenceLinks = try container.decodeIfPresent([ReferenceLink].self, forKey: .referenceLinks) ?? []
        sourceText = try container.decodeIfPresent(String.self, forKey: .sourceText) ?? ""
        confidence = try container.decodeIfPresent(Double.self, forKey: .confidence) ?? 0
        assumptions = try container.decodeIfPresent([String].self, forKey: .assumptions) ?? []
        missingFields = try container.decodeIfPresent([String].self, forKey: .missingFields) ?? []
        warnings = try container.decodeIfPresent([String].self, forKey: .warnings) ?? []
    }
}

public struct EventInterpretResponse: Codable, Equatable, Sendable {
    public var schemaVersion: Int
    public var engine: String
    public var fallbackReason: String?
    public var status: String
    public var draft: EventDraft

    public init(
        schemaVersion: Int = 1,
        engine: String,
        fallbackReason: String? = nil,
        status: String = "success",
        draft: EventDraft
    ) {
        self.schemaVersion = schemaVersion
        self.engine = engine
        self.fallbackReason = fallbackReason
        self.status = status
        self.draft = draft
    }

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case engine
        case fallbackReason = "fallback_reason"
        case status
        case draft
    }
}
