import Foundation
import SwiftData

/// A confirmed event. The full `Event` is stored as JSON so every field
/// round-trips without mirroring the 30+ properties in the SwiftData schema.
@Model
public final class StoredEvent {
    @Attribute(.unique) public var key: String
    public var ownerId: String
    public var eventId: String
    public var payload: Data
    public var updatedAt: Date

    public init(ownerId: String, eventId: String, payload: Data, updatedAt: Date) {
        self.key = "\(ownerId):\(eventId)"
        self.ownerId = ownerId
        self.eventId = eventId
        self.payload = payload
        self.updatedAt = updatedAt
    }
}

/// A queued calendar-sync operation. `payload` is a JSON-encoded
/// `OutboxOperation`; the original request body and retry state live inside it.
@Model
public final class StoredOutboxOperation {
    @Attribute(.unique) public var key: String
    public var ownerId: String
    public var operationId: String
    public var payload: Data
    public var createdAt: Date

    public init(ownerId: String, operationId: String, payload: Data, createdAt: Date) {
        self.key = "\(ownerId):\(operationId)"
        self.ownerId = ownerId
        self.operationId = operationId
        self.payload = payload
        self.createdAt = createdAt
    }
}

/// The account profile from the last successful snapshot.
@Model
public final class StoredProfile {
    @Attribute(.unique) public var ownerId: String
    public var payload: Data

    public init(ownerId: String, payload: Data) {
        self.ownerId = ownerId
        self.payload = payload
    }
}

/// Conditional-request and revision metadata for the confirmed snapshot.
@Model
public final class StoredSnapshotMeta {
    @Attribute(.unique) public var ownerId: String
    public var etag: String?
    public var revision: String?
    public var serverTime: Date?
    public var updatedAt: Date

    public init(
        ownerId: String,
        etag: String? = nil,
        revision: String? = nil,
        serverTime: Date? = nil,
        updatedAt: Date = Date()
    ) {
        self.ownerId = ownerId
        self.etag = etag
        self.revision = revision
        self.serverTime = serverTime
        self.updatedAt = updatedAt
    }
}

/// Per-account app settings.
@Model
public final class StoredSettings {
    @Attribute(.unique) public var ownerId: String
    public var payload: Data

    public init(ownerId: String, payload: Data) {
        self.ownerId = ownerId
        self.payload = payload
    }
}

/// A signed-in account summary. Used to list accounts and to know whether a
/// partition has been initialized.
@Model
public final class StoredAccount {
    @Attribute(.unique) public var ownerId: String
    public var displayName: String
    public var email: String
    public var lastSignedInAt: Date

    public init(
        ownerId: String,
        displayName: String = "",
        email: String = "",
        lastSignedInAt: Date = Date()
    ) {
        self.ownerId = ownerId
        self.displayName = displayName
        self.email = email
        self.lastSignedInAt = lastSignedInAt
    }
}
