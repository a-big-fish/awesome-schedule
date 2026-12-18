import Foundation

public struct Profile: Codable, Equatable, Sendable {
    public var userId: String
    public var displayName: String
    public var email: String
    public var workdayStart: String
    public var workdayEnd: String

    public init(
        userId: String,
        displayName: String = "",
        email: String = "",
        workdayStart: String = "08:00",
        workdayEnd: String = "18:00"
    ) {
        self.userId = userId
        self.displayName = displayName
        self.email = email
        self.workdayStart = workdayStart
        self.workdayEnd = workdayEnd
    }

    enum CodingKeys: String, CodingKey {
        case userId = "user_id"
        case displayName = "display_name"
        case email
        case workdayStart = "workday_start"
        case workdayEnd = "workday_end"
    }
}

public struct Todo: Codable, Equatable, Sendable, Identifiable {
    public var id: String
    public var title: String
    public var dueDate: String?
    public var completedAt: Date?
    public var createdAt: Date?
    public var updatedAt: Date?

    public init(
        id: String,
        title: String,
        dueDate: String? = nil,
        completedAt: Date? = nil,
        createdAt: Date? = nil,
        updatedAt: Date? = nil
    ) {
        self.id = id
        self.title = title
        self.dueDate = dueDate
        self.completedAt = completedAt
        self.createdAt = createdAt
        self.updatedAt = updatedAt
    }

    enum CodingKeys: String, CodingKey {
        case id
        case title
        case dueDate = "due_date"
        case completedAt = "completed_at"
        case createdAt = "created_at"
        case updatedAt = "updated_at"
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(String.self, forKey: .id)
        title = try container.decodeIfPresent(String.self, forKey: .title) ?? ""
        dueDate = try container.decodeIfPresent(String.self, forKey: .dueDate)
        completedAt = try container.decodeIfPresent(String.self, forKey: .completedAt).flatMap(ISO8601.parse)
        createdAt = try container.decodeIfPresent(String.self, forKey: .createdAt).flatMap(ISO8601.parse)
        updatedAt = try container.decodeIfPresent(String.self, forKey: .updatedAt).flatMap(ISO8601.parse)
    }
}

public struct Idea: Codable, Equatable, Sendable, Identifiable {
    public var id: String
    public var title: String
    public var note: String?
    public var status: String?
    public var arrangedEventId: String?
    public var createdAt: Date?
    public var updatedAt: Date?

    public init(
        id: String,
        title: String,
        note: String? = nil,
        status: String? = nil,
        arrangedEventId: String? = nil,
        createdAt: Date? = nil,
        updatedAt: Date? = nil
    ) {
        self.id = id
        self.title = title
        self.note = note
        self.status = status
        self.arrangedEventId = arrangedEventId
        self.createdAt = createdAt
        self.updatedAt = updatedAt
    }

    enum CodingKeys: String, CodingKey {
        case id
        case title
        case note
        case status
        case arrangedEventId = "arranged_event_id"
        case createdAt = "created_at"
        case updatedAt = "updated_at"
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(String.self, forKey: .id)
        title = try container.decodeIfPresent(String.self, forKey: .title) ?? ""
        note = try container.decodeIfPresent(String.self, forKey: .note)
        status = try container.decodeIfPresent(String.self, forKey: .status)
        arrangedEventId = try container.decodeIfPresent(String.self, forKey: .arrangedEventId)
        createdAt = try container.decodeIfPresent(String.self, forKey: .createdAt).flatMap(ISO8601.parse)
        updatedAt = try container.decodeIfPresent(String.self, forKey: .updatedAt).flatMap(ISO8601.parse)
    }
}

/// The full offline snapshot returned by `/api/mobile/v1/snapshot`.
public struct Snapshot: Codable, Equatable, Sendable {
    public var schemaVersion: Int
    public var userId: String
    public var isAdmin: Bool
    public var serverTime: Date?
    public var events: [Event]
    public var todos: [Todo]
    public var ideas: [Idea]
    public var profile: Profile?

    public init(
        schemaVersion: Int = 1,
        userId: String,
        isAdmin: Bool = false,
        serverTime: Date? = nil,
        events: [Event] = [],
        todos: [Todo] = [],
        ideas: [Idea] = [],
        profile: Profile? = nil
    ) {
        self.schemaVersion = schemaVersion
        self.userId = userId
        self.isAdmin = isAdmin
        self.serverTime = serverTime
        self.events = events
        self.todos = todos
        self.ideas = ideas
        self.profile = profile
    }

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case userId = "user_id"
        case isAdmin = "is_admin"
        case serverTime = "server_time"
        case events
        case todos
        case ideas
        case profile
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        schemaVersion = try container.decodeIfPresent(Int.self, forKey: .schemaVersion) ?? 1
        userId = try container.decodeIfPresent(String.self, forKey: .userId) ?? ""
        isAdmin = try container.decodeIfPresent(Bool.self, forKey: .isAdmin) ?? false
        serverTime = try container.decodeIfPresent(String.self, forKey: .serverTime).flatMap(ISO8601.parse)
        events = try container.decodeIfPresent([Event].self, forKey: .events) ?? []
        todos = try container.decodeIfPresent([Todo].self, forKey: .todos) ?? []
        ideas = try container.decodeIfPresent([Idea].self, forKey: .ideas) ?? []
        profile = try container.decodeIfPresent(Profile.self, forKey: .profile)
    }
}
