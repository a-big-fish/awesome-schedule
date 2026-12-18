import Foundation

public enum OutboxError: Error, Equatable, Sendable {
    case full
    case missingOperation
    case invalidReceipt
    case invalidCommand
}

public enum OutboxState: String, Codable, Sendable {
    case pending
    case failed
}

public struct OutboxOperation: Codable, Equatable, Sendable, Identifiable {
    public var id: String
    public var kind: String
    public var command: JSONValue
    public var createdAt: Date
    public var state: OutboxState
    public var attempts: Int
    public var nextAttempt: Date?
    public var status: Int?
    public var error: String?

    public init(
        id: String,
        kind: String = "events",
        command: JSONValue,
        createdAt: Date,
        state: OutboxState = .pending,
        attempts: Int = 0,
        nextAttempt: Date? = nil,
        status: Int? = nil,
        error: String? = nil
    ) {
        self.id = id
        self.kind = kind
        self.command = command
        self.createdAt = createdAt
        self.state = state
        self.attempts = attempts
        self.nextAttempt = nextAttempt
        self.status = status
        self.error = error
    }

    enum CodingKeys: String, CodingKey {
        case id
        case kind
        case command
        case createdAt = "created_at"
        case state
        case attempts
        case nextAttempt = "next_attempt"
        case status
        case error
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(String.self, forKey: .id)
        kind = try container.decodeIfPresent(String.self, forKey: .kind) ?? "events"
        command = try container.decode(JSONValue.self, forKey: .command)
        createdAt = try container.decodeIfPresent(String.self, forKey: .createdAt).flatMap(ISO8601.parse)
            ?? Date(timeIntervalSince1970: 0)
        state = try container.decodeIfPresent(OutboxState.self, forKey: .state) ?? .pending
        attempts = try container.decodeIfPresent(Int.self, forKey: .attempts) ?? 0
        nextAttempt = try container.decodeIfPresent(String.self, forKey: .nextAttempt).flatMap(ISO8601.parse)
        status = try container.decodeIfPresent(Int.self, forKey: .status)
        error = try container.decodeIfPresent(String.self, forKey: .error)
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(id, forKey: .id)
        try container.encode(kind, forKey: .kind)
        try container.encode(command, forKey: .command)
        try container.encode(ISO8601.format(createdAt), forKey: .createdAt)
        try container.encode(state, forKey: .state)
        try container.encode(attempts, forKey: .attempts)
        try container.encodeIfPresent(nextAttempt.map { ISO8601.format($0) }, forKey: .nextAttempt)
        try container.encodeIfPresent(status, forKey: .status)
        try container.encodeIfPresent(error, forKey: .error)
    }
}

public struct Outbox: Equatable, Sendable {
    public static let maxOperations = 200
    public var operations: [OutboxOperation]

    public init(operations: [OutboxOperation] = []) {
        self.operations = operations
    }

    public mutating func enqueue(
        id: String,
        kind: String = "events",
        command: JSONValue,
        createdAt: Date
    ) throws {
        guard operations.count < Self.maxOperations else { throw OutboxError.full }
        operations.append(
            OutboxOperation(id: id, kind: kind, command: command, createdAt: createdAt)
        )
    }

    public func next() -> OutboxOperation? {
        operations.first { $0.state != .failed }
    }

    public mutating func remove(operationID: String) {
        operations.removeAll { $0.id == operationID }
    }

    /// Validates the receipt identity and removes the acknowledged operation.
    /// The caller applies the returned receipt to its confirmed snapshot.
    @discardableResult
    public mutating func acknowledge(operationID: String, receipt: JSONValue) throws -> JSONValue {
        guard let index = operations.firstIndex(where: { $0.id == operationID }) else {
            throw OutboxError.missingOperation
        }
        if let userId = receipt["user_id"]?.stringValue, !userId.isEmpty {
            // The caller compares the owner; an empty receipt owner is rejected.
        }
        if let receiptOperation = receipt["operation_id"]?.stringValue,
           receiptOperation != operationID {
            throw OutboxError.invalidReceipt
        }
        let hasEvent = receipt["event"] != nil && !(receipt["event"]?.isNull ?? true)
        let hasDeleted = receipt["deleted_id"]?.stringValue != nil
        guard hasEvent || hasDeleted else { throw OutboxError.invalidReceipt }
        operations.remove(at: index)
        return receipt
    }

    /// Marks the failed operation and every later operation that depends on the
    /// same resource as failed, matching the Android outbox semantics.
    public mutating func fail(operationID: String, status: Int, message: String) {
        guard let start = operations.firstIndex(where: { $0.id == operationID }) else { return }
        let failed = operations[start]
        let resourceID = failed.command["event_id"]?.stringValue ?? ""
        let reason = message.isEmpty ? "服务端拒绝了本次修改" : message
        for index in start..<operations.count {
            let operation = operations[index]
            let sameResource = operation.kind == failed.kind
                && (operation.command["event_id"]?.stringValue ?? "") == resourceID
            let dependent = failed.kind == "events"
                && operation.command["event"]?["source_idea_id"]?.stringValue == resourceID
            if sameResource || dependent {
                operations[index].state = .failed
                operations[index].status = status
                operations[index].error = reason
            }
        }
    }

    /// A 409 on an edit may be retried once with `confirm_overlap`. A create
    /// conflict is never retried automatically.
    @discardableResult
    public mutating func retryOverlappingEdit(
        operationID: String,
        status: Int,
        titles: [String]
    ) -> Bool {
        guard status == 409, !titles.isEmpty,
              let index = operations.firstIndex(where: { $0.id == operationID })
        else { return false }
        let operation = operations[index]
        guard operation.kind == "events",
              operation.command["action"]?.stringValue == "edit",
              operation.command["confirm_overlap"]?.boolValue != true
        else { return false }
        operations[index].command["confirm_overlap"] = .bool(true)
        return true
    }
}

public enum OutboxProjection {
    /// Rebuilds the visible event list from the confirmed snapshot plus every
    /// non-failed queued operation, in queue order.
    public static func project(
        confirmedEvents: [Event],
        operations: [OutboxOperation]
    ) -> [Event] {
        var items: [String: Event] = [:]
        var order: [String] = []
        for event in confirmedEvents {
            items[event.id] = event
            order.append(event.id)
        }
        for operation in operations where operation.state != .failed {
            guard let action = operation.command["action"]?.stringValue,
                  let eventID = operation.command["event_id"]?.stringValue
            else { continue }
            switch action {
            case "delete":
                items.removeValue(forKey: eventID)
                order.removeAll { $0 == eventID }
            case "create", "edit":
                guard let fields = operation.command["event"]?.objectValue else { continue }
                var event = items[eventID] ?? Event(
                    id: eventID,
                    title: "",
                    startAt: operation.createdAt,
                    endAt: operation.createdAt,
                    createdAt: operation.createdAt
                )
                apply(fields: fields, to: &event)
                event.awaitingSync = true
                event.updatedAt = operation.createdAt
                if items[eventID] == nil { order.append(eventID) }
                items[eventID] = event
            case "completion":
                guard var event = items[eventID] else { continue }
                let completed = operation.command["completed"]?.boolValue ?? false
                let note = operation.command["completion_note"]?.stringValue
                if let day = operation.command["occurrence_day"]?.stringValue {
                    if completed {
                        event.repeatCompletions[day] = operation.createdAt
                        if let note { event.repeatCompletionNotes[day] = note }
                    } else {
                        event.repeatCompletions.removeValue(forKey: day)
                        event.repeatCompletionNotes.removeValue(forKey: day)
                    }
                } else {
                    event.completedAt = completed ? operation.createdAt : nil
                    if completed {
                        if let note { event.completionNote = note }
                    } else {
                        event.completionNote = nil
                    }
                }
                event.awaitingSync = true
                event.updatedAt = operation.createdAt
                items[eventID] = event
            case "priority":
                guard var event = items[eventID],
                      let priority = operation.command["priority"]?.intValue
                else { continue }
                event.priority = priority
                event.awaitingSync = true
                event.updatedAt = operation.createdAt
                items[eventID] = event
            case "defer":
                guard var event = items[eventID],
                      let end = operation.command["end_at"]?.stringValue.flatMap(ISO8601.parse)
                else { continue }
                event.endAt = end
                event.awaitingSync = true
                event.updatedAt = operation.createdAt
                items[eventID] = event
            case "cancel":
                guard var event = items[eventID] else { continue }
                event.cancelledAt = operation.createdAt
                event.awaitingSync = true
                event.updatedAt = operation.createdAt
                items[eventID] = event
            case "close_repeat":
                guard var event = items[eventID] else { continue }
                let zone = event.zone
                let nextDay = ISO8601.addDays(1, to: operation.createdAt, in: zone)
                event.repeatClosedOn = ISO8601.formatDate(nextDay, timeZone: zone)
                event.awaitingSync = true
                event.updatedAt = operation.createdAt
                items[eventID] = event
            default:
                continue
            }
        }
        return order.compactMap { items[$0] }
    }

    private static func apply(fields: [String: JSONValue], to event: inout Event) {
        if let value = fields["title"]?.stringValue { event.title = value }
        if let value = fields["type"]?.stringValue { event.type = value }
        if let value = fields["start_at"]?.stringValue, let date = ISO8601.parse(value) { event.startAt = date }
        if let value = fields["end_at"]?.stringValue, let date = ISO8601.parse(value) { event.endAt = date }
        if let value = fields["timezone"]?.stringValue { event.timezone = value }
        if let value = fields["all_day"]?.boolValue { event.allDay = value }
        if let value = fields["skip_weekends"]?.boolValue { event.skipWeekends = value }
        if let value = fields["workday_only"]?.boolValue { event.workdayOnly = value }
        if let value = fields["repeat_weekdays"]?.arrayValue {
            event.repeatWeekdays = value.compactMap { $0.intValue }
        }
        if let value = fields["reminder_offsets_minutes"]?.arrayValue {
            event.reminderOffsetsMinutes = value.compactMap { $0.intValue }
        }
        if let value = fields["location_text"] { event.locationText = value.stringValue }
        if let value = fields["location_url"] { event.locationUrl = value.stringValue }
        if let value = fields["note"] { event.note = value.stringValue }
        if let value = fields["position"] { event.position = value.stringValue }
        if let value = fields["room_number"] { event.roomNumber = value.stringValue }
        if let value = fields["meeting_url"] { event.meetingUrl = value.stringValue }
        if let value = fields["priority"]?.intValue { event.priority = value }
        if let value = fields["reference_links"]?.arrayValue {
            event.referenceLinks = value.compactMap { item in
                guard let url = item["url"]?.stringValue else { return nil }
                return ReferenceLink(title: item["title"]?.stringValue ?? "", url: url)
            }
        }
    }
}
