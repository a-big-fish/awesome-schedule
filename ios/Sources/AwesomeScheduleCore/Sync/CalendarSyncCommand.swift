import Foundation

public enum SyncAction: String, Codable, Sendable {
    case create
    case edit
    case priority
    case completion
    case delete
    case deferAction = "defer"
    case cancel
    case closeRepeat = "close_repeat"
}

/// Editable event fields with explicit presence. A missing key means "not
/// sent"; a key mapped to `.null` means "explicitly cleared".
public struct CalendarEventInput: Equatable, Sendable {
    public var fields: [String: JSONValue]

    public init(fields: [String: JSONValue] = [:]) {
        self.fields = fields
    }

    public subscript(key: String) -> JSONValue? {
        get { fields[key] }
        set { fields[key] = newValue }
    }

    public func encode() -> JSONValue {
        .object(fields)
    }

    public static func create(
        title: String,
        type: String,
        startAt: Date,
        endAt: Date,
        timezone: String,
        allDay: Bool = false,
        skipWeekends: Bool = false,
        workdayOnly: Bool = false,
        repeatWeekdays: [Int] = [],
        reminderOffsetsMinutes: [Int] = [],
        locationText: String? = nil,
        locationUrl: String? = nil,
        note: String? = nil,
        position: String? = nil,
        referenceLinks: [ReferenceLink] = [],
        priority: Int? = nil
    ) -> CalendarEventInput {
        var fields: [String: JSONValue] = [
            "title": .string(title),
            "type": .string(type),
            "start_at": .string(ISO8601.format(startAt)),
            "end_at": .string(ISO8601.format(endAt)),
            "timezone": .string(timezone),
            "all_day": .bool(allDay),
            "skip_weekends": .bool(skipWeekends),
            "workday_only": .bool(workdayOnly),
            "repeat_weekdays": .array(repeatWeekdays.map { .number(Double($0)) }),
            "reminder_offsets_minutes": .array(reminderOffsetsMinutes.map { .number(Double($0)) }),
            "reference_links": .array(referenceLinks.map {
                .object(["title": .string($0.title), "url": .string($0.url)])
            }),
        ]
        if let locationText { fields["location_text"] = .string(locationText) }
        if let locationUrl { fields["location_url"] = .string(locationUrl) }
        if let note { fields["note"] = .string(note) }
        if let position { fields["position"] = .string(position) }
        if let priority { fields["priority"] = .number(Double(priority)) }
        return CalendarEventInput(fields: fields)
    }
}

public struct CalendarSyncCommand: Equatable, Sendable {
    public var action: SyncAction
    public var eventId: String
    public var occurrenceDay: String?
    public var event: CalendarEventInput?
    public var baseEvent: CalendarEventInput?
    public var completed: Bool?
    public var completionNote: String?
    public var endAt: Date?
    public var confirmOverlap: Bool?
    public var priority: Int?
    public var priorityScale: Int?
    public var priorityOrder: String?

    public init(
        action: SyncAction,
        eventId: String,
        occurrenceDay: String? = nil,
        event: CalendarEventInput? = nil,
        baseEvent: CalendarEventInput? = nil,
        completed: Bool? = nil,
        completionNote: String? = nil,
        endAt: Date? = nil,
        confirmOverlap: Bool? = nil,
        priority: Int? = nil,
        priorityScale: Int? = nil,
        priorityOrder: String? = nil
    ) {
        self.action = action
        self.eventId = eventId
        self.occurrenceDay = occurrenceDay
        self.event = event
        self.baseEvent = baseEvent
        self.completed = completed
        self.completionNote = completionNote
        self.endAt = endAt
        self.confirmOverlap = confirmOverlap
        self.priority = priority
        self.priorityScale = priorityScale
        self.priorityOrder = priorityOrder
    }

    /// Encodes only fields that are actually present. The server hashes the
    /// request body, so omitted fields and explicit defaults must not be mixed.
    public func encode() -> JSONValue {
        var object: [String: JSONValue] = [
            "action": .string(action.rawValue),
            "event_id": .string(eventId),
        ]
        if let occurrenceDay { object["occurrence_day"] = .string(occurrenceDay) }
        if let event { object["event"] = event.encode() }
        if let baseEvent { object["base_event"] = baseEvent.encode() }
        if let completed { object["completed"] = .bool(completed) }
        if let completionNote { object["completion_note"] = .string(completionNote) }
        if let endAt { object["end_at"] = .string(ISO8601.format(endAt)) }
        if let confirmOverlap { object["confirm_overlap"] = .bool(confirmOverlap) }
        if let priority { object["priority"] = .number(Double(priority)) }
        if let priorityScale { object["priority_scale"] = .number(Double(priorityScale)) }
        if let priorityOrder { object["priority_order"] = .string(priorityOrder) }
        return .object(object)
    }
}
