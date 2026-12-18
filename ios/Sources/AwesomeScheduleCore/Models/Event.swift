import Foundation

public enum EventType: String, Codable, Sendable, CaseIterable {
    case interview
    case exam
    case course
    case recruiting
    case meeting
    case personal
}

public struct ReferenceLink: Codable, Equatable, Sendable {
    public var title: String
    public var url: String

    public init(title: String = "", url: String) {
        self.title = title
        self.url = url
    }
}

/// A personal schedule event as returned by `/api/mobile/v1/snapshot`.
public struct Event: Codable, Equatable, Sendable, Identifiable {
    public var id: String
    public var ownerId: String?
    public var type: String
    public var title: String
    public var priority: Int
    public var priorityScale: Int?
    public var priorityOrder: String?
    public var startAt: Date
    public var endAt: Date
    public var timezone: String
    public var allDay: Bool
    public var skipWeekends: Bool
    public var workdayOnly: Bool
    public var repeatWeekdays: [Int]
    public var repeatClosedOn: String?
    public var repeatCompletions: [String: Date]
    public var completionNote: String?
    public var repeatCompletionNotes: [String: String]
    public var repeatStreak: Int
    public var repeatMissed: Int
    public var locationText: String?
    public var locationUrl: String?
    public var referenceLinks: [ReferenceLink]
    public var note: String?
    public var source: String?
    public var rawInvitation: String?
    public var position: String?
    public var platform: String?
    public var roomNumber: String?
    public var meetingUrl: String?
    public var resumeId: String?
    public var legacyEntryId: String?
    public var attachmentRefs: [String]
    public var reminderOffsetsMinutes: [Int]
    public var completedAt: Date?
    public var cancelledAt: Date?
    public var createdAt: Date?
    public var updatedAt: Date?
    public var awaitingSync: Bool?

    public init(
        id: String,
        ownerId: String? = nil,
        type: String = EventType.personal.rawValue,
        title: String,
        priority: Int = 10,
        priorityScale: Int? = 20,
        priorityOrder: String? = nil,
        startAt: Date,
        endAt: Date,
        timezone: String = "Asia/Shanghai",
        allDay: Bool = false,
        skipWeekends: Bool = false,
        workdayOnly: Bool = false,
        repeatWeekdays: [Int] = [],
        repeatClosedOn: String? = nil,
        repeatCompletions: [String: Date] = [:],
        completionNote: String? = nil,
        repeatCompletionNotes: [String: String] = [:],
        repeatStreak: Int = 0,
        repeatMissed: Int = 0,
        locationText: String? = nil,
        locationUrl: String? = nil,
        referenceLinks: [ReferenceLink] = [],
        note: String? = nil,
        source: String? = nil,
        rawInvitation: String? = nil,
        position: String? = nil,
        platform: String? = nil,
        roomNumber: String? = nil,
        meetingUrl: String? = nil,
        resumeId: String? = nil,
        legacyEntryId: String? = nil,
        attachmentRefs: [String] = [],
        reminderOffsetsMinutes: [Int] = [],
        completedAt: Date? = nil,
        cancelledAt: Date? = nil,
        createdAt: Date? = nil,
        updatedAt: Date? = nil,
        awaitingSync: Bool? = nil
    ) {
        self.id = id
        self.ownerId = ownerId
        self.type = type
        self.title = title
        self.priority = priority
        self.priorityScale = priorityScale
        self.priorityOrder = priorityOrder
        self.startAt = startAt
        self.endAt = endAt
        self.timezone = timezone
        self.allDay = allDay
        self.skipWeekends = skipWeekends
        self.workdayOnly = workdayOnly
        self.repeatWeekdays = repeatWeekdays
        self.repeatClosedOn = repeatClosedOn
        self.repeatCompletions = repeatCompletions
        self.completionNote = completionNote
        self.repeatCompletionNotes = repeatCompletionNotes
        self.repeatStreak = repeatStreak
        self.repeatMissed = repeatMissed
        self.locationText = locationText
        self.locationUrl = locationUrl
        self.referenceLinks = referenceLinks
        self.note = note
        self.source = source
        self.rawInvitation = rawInvitation
        self.position = position
        self.platform = platform
        self.roomNumber = roomNumber
        self.meetingUrl = meetingUrl
        self.resumeId = resumeId
        self.legacyEntryId = legacyEntryId
        self.attachmentRefs = attachmentRefs
        self.reminderOffsetsMinutes = reminderOffsetsMinutes
        self.completedAt = completedAt
        self.cancelledAt = cancelledAt
        self.createdAt = createdAt
        self.updatedAt = updatedAt
        self.awaitingSync = awaitingSync
    }

    enum CodingKeys: String, CodingKey {
        case id
        case ownerId = "owner_id"
        case type
        case title
        case priority
        case priorityScale = "priority_scale"
        case priorityOrder = "priority_order"
        case startAt = "start_at"
        case endAt = "end_at"
        case timezone
        case allDay = "all_day"
        case skipWeekends = "skip_weekends"
        case workdayOnly = "workday_only"
        case repeatWeekdays = "repeat_weekdays"
        case repeatClosedOn = "repeat_closed_on"
        case repeatCompletions = "repeat_completions"
        case completionNote = "completion_note"
        case repeatCompletionNotes = "repeat_completion_notes"
        case repeatStreak = "repeat_streak"
        case repeatMissed = "repeat_missed"
        case locationText = "location_text"
        case locationUrl = "location_url"
        case referenceLinks = "reference_links"
        case note
        case source
        case rawInvitation = "raw_invitation"
        case position
        case platform
        case roomNumber = "room_number"
        case meetingUrl = "meeting_url"
        case resumeId = "resume_id"
        case legacyEntryId = "legacy_entry_id"
        case attachmentRefs = "attachment_refs"
        case reminderOffsetsMinutes = "reminder_offsets_minutes"
        case completedAt = "completed_at"
        case cancelledAt = "cancelled_at"
        case createdAt = "created_at"
        case updatedAt = "updated_at"
        case awaitingSync = "awaiting_sync"
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(String.self, forKey: .id)
        ownerId = try container.decodeIfPresent(String.self, forKey: .ownerId)
        type = try container.decodeIfPresent(String.self, forKey: .type) ?? EventType.personal.rawValue
        title = try container.decodeIfPresent(String.self, forKey: .title) ?? ""
        priority = try container.decodeIfPresent(Int.self, forKey: .priority) ?? 10
        priorityScale = try container.decodeIfPresent(Int.self, forKey: .priorityScale)
        priorityOrder = try container.decodeIfPresent(String.self, forKey: .priorityOrder)
        startAt = try Self.decodeDate(container, .startAt) ?? Date(timeIntervalSince1970: 0)
        endAt = try Self.decodeDate(container, .endAt) ?? Date(timeIntervalSince1970: 0)
        timezone = try container.decodeIfPresent(String.self, forKey: .timezone) ?? "Asia/Shanghai"
        allDay = try container.decodeIfPresent(Bool.self, forKey: .allDay) ?? false
        skipWeekends = try container.decodeIfPresent(Bool.self, forKey: .skipWeekends) ?? false
        workdayOnly = try container.decodeIfPresent(Bool.self, forKey: .workdayOnly) ?? false
        repeatWeekdays = try container.decodeIfPresent([Int].self, forKey: .repeatWeekdays) ?? []
        repeatClosedOn = try container.decodeIfPresent(String.self, forKey: .repeatClosedOn)
        repeatCompletions = try Self.decodeDateMap(container, .repeatCompletions)
        completionNote = try container.decodeIfPresent(String.self, forKey: .completionNote)
        repeatCompletionNotes = try container.decodeIfPresent([String: String].self, forKey: .repeatCompletionNotes) ?? [:]
        repeatStreak = try container.decodeIfPresent(Int.self, forKey: .repeatStreak) ?? 0
        repeatMissed = try container.decodeIfPresent(Int.self, forKey: .repeatMissed) ?? 0
        locationText = try container.decodeIfPresent(String.self, forKey: .locationText)
        locationUrl = try container.decodeIfPresent(String.self, forKey: .locationUrl)
        referenceLinks = try container.decodeIfPresent([ReferenceLink].self, forKey: .referenceLinks) ?? []
        note = try container.decodeIfPresent(String.self, forKey: .note)
        source = try container.decodeIfPresent(String.self, forKey: .source)
        rawInvitation = try container.decodeIfPresent(String.self, forKey: .rawInvitation)
        position = try container.decodeIfPresent(String.self, forKey: .position)
        platform = try container.decodeIfPresent(String.self, forKey: .platform)
        roomNumber = try container.decodeIfPresent(String.self, forKey: .roomNumber)
        meetingUrl = try container.decodeIfPresent(String.self, forKey: .meetingUrl)
        resumeId = try container.decodeIfPresent(String.self, forKey: .resumeId)
        legacyEntryId = try container.decodeIfPresent(String.self, forKey: .legacyEntryId)
        attachmentRefs = try container.decodeIfPresent([String].self, forKey: .attachmentRefs) ?? []
        reminderOffsetsMinutes = try container.decodeIfPresent([Int].self, forKey: .reminderOffsetsMinutes) ?? []
        completedAt = try Self.decodeDate(container, .completedAt)
        cancelledAt = try Self.decodeDate(container, .cancelledAt)
        createdAt = try Self.decodeDate(container, .createdAt)
        updatedAt = try Self.decodeDate(container, .updatedAt)
        awaitingSync = try container.decodeIfPresent(Bool.self, forKey: .awaitingSync)
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(id, forKey: .id)
        try container.encodeIfPresent(ownerId, forKey: .ownerId)
        try container.encode(type, forKey: .type)
        try container.encode(title, forKey: .title)
        try container.encode(priority, forKey: .priority)
        try container.encodeIfPresent(priorityScale, forKey: .priorityScale)
        try container.encodeIfPresent(priorityOrder, forKey: .priorityOrder)
        try container.encode(ISO8601.format(startAt), forKey: .startAt)
        try container.encode(ISO8601.format(endAt), forKey: .endAt)
        try container.encode(timezone, forKey: .timezone)
        try container.encode(allDay, forKey: .allDay)
        try container.encode(skipWeekends, forKey: .skipWeekends)
        try container.encode(workdayOnly, forKey: .workdayOnly)
        try container.encode(repeatWeekdays, forKey: .repeatWeekdays)
        try container.encodeIfPresent(repeatClosedOn, forKey: .repeatClosedOn)
        try container.encode(repeatCompletions.mapValues { ISO8601.format($0) }, forKey: .repeatCompletions)
        try container.encodeIfPresent(completionNote, forKey: .completionNote)
        try container.encode(repeatCompletionNotes, forKey: .repeatCompletionNotes)
        try container.encode(repeatStreak, forKey: .repeatStreak)
        try container.encode(repeatMissed, forKey: .repeatMissed)
        try container.encodeIfPresent(locationText, forKey: .locationText)
        try container.encodeIfPresent(locationUrl, forKey: .locationUrl)
        try container.encode(referenceLinks, forKey: .referenceLinks)
        try container.encodeIfPresent(note, forKey: .note)
        try container.encodeIfPresent(source, forKey: .source)
        try container.encodeIfPresent(rawInvitation, forKey: .rawInvitation)
        try container.encodeIfPresent(position, forKey: .position)
        try container.encodeIfPresent(platform, forKey: .platform)
        try container.encodeIfPresent(roomNumber, forKey: .roomNumber)
        try container.encodeIfPresent(meetingUrl, forKey: .meetingUrl)
        try container.encodeIfPresent(resumeId, forKey: .resumeId)
        try container.encodeIfPresent(legacyEntryId, forKey: .legacyEntryId)
        try container.encode(attachmentRefs, forKey: .attachmentRefs)
        try container.encode(reminderOffsetsMinutes, forKey: .reminderOffsetsMinutes)
        try container.encodeIfPresent(completedAt.map { ISO8601.format($0) }, forKey: .completedAt)
        try container.encodeIfPresent(cancelledAt.map { ISO8601.format($0) }, forKey: .cancelledAt)
        try container.encodeIfPresent(createdAt.map { ISO8601.format($0) }, forKey: .createdAt)
        try container.encodeIfPresent(updatedAt.map { ISO8601.format($0) }, forKey: .updatedAt)
        try container.encodeIfPresent(awaitingSync, forKey: .awaitingSync)
    }

    private static func decodeDate(
        _ container: KeyedDecodingContainer<CodingKeys>,
        _ key: CodingKeys
    ) throws -> Date? {
        guard let value = try container.decodeIfPresent(String.self, forKey: key) else { return nil }
        return ISO8601.parse(value)
    }

    private static func decodeDateMap(
        _ container: KeyedDecodingContainer<CodingKeys>,
        _ key: CodingKeys
    ) throws -> [String: Date] {
        guard let raw = try container.decodeIfPresent([String: String].self, forKey: key) else { return [:] }
        var result: [String: Date] = [:]
        for (day, value) in raw {
            if let date = ISO8601.parse(value) {
                result[day] = date
            }
        }
        return result
    }
}

public extension Event {
    var isCompleted: Bool { completedAt != nil }
    var isCancelled: Bool { cancelledAt != nil }
    var isRepeating: Bool { !repeatWeekdays.isEmpty }
    var eventType: EventType { EventType(rawValue: type) ?? .personal }

    /// The event's own time zone, falling back to the display zone.
    var zone: TimeZone {
        TimeZone(identifier: timezone) ?? TimeZone(identifier: "Asia/Shanghai") ?? .current
    }
}
