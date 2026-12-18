import Foundation
import SwiftData
import AwesomeScheduleCore

/// Owns the SwiftData stack and every account-partitioned read/write.
///
/// Every row carries `ownerId` and every query filters on it, so one account
/// can never read another account's data. All access is main-actor isolated.
@MainActor
public final class PersistenceController {
    public let container: ModelContainer
    /// Shared main context. Internal so the support extension can reuse it.
    let context: ModelContext

    public init(inMemory: Bool = false) throws {
        let schema = Schema([
            StoredEvent.self,
            StoredOutboxOperation.self,
            StoredProfile.self,
            StoredSnapshotMeta.self,
            StoredSettings.self,
            StoredAccount.self,
        ])
        let configuration = ModelConfiguration(schema: schema, isStoredInMemoryOnly: inMemory)
        let container = try ModelContainer(for: schema, configurations: [configuration])
        self.container = container
        self.context = ModelContext(container)
        if !inMemory {
            Self.applyFileProtection(to: configuration.url)
        }
    }

    // MARK: - Confirmed snapshot

    public func events(owner: String) throws -> [Event] {
        let rows = try context.fetch(
            FetchDescriptor<StoredEvent>(
                predicate: #Predicate<StoredEvent> { $0.ownerId == owner },
                sortBy: [SortDescriptor(\.eventId)]
            )
        )
        return try rows.map { try Self.decode(Event.self, from: $0.payload) }
    }

    public func replaceSnapshot(owner: String, snapshot: Snapshot, etag: String?) throws {
        do {
            let existing = try context.fetch(
                FetchDescriptor<StoredEvent>(
                    predicate: #Predicate<StoredEvent> { $0.ownerId == owner }
                )
            )
            for row in existing { context.delete(row) }

            let now = Date()
            var seen = Set<String>()
            for event in snapshot.events where seen.insert(event.id).inserted {
                let payload = try Self.encode(event)
                context.insert(
                    StoredEvent(ownerId: owner, eventId: event.id, payload: payload, updatedAt: now)
                )
            }

            if let profile = snapshot.profile {
                try upsertProfile(owner: owner, profile: profile)
                try upsertAccount(owner: owner, profile: profile, signedInAt: now)
            }

            try upsertSnapshotMeta(
                owner: owner,
                etag: etag,
                serverTime: snapshot.serverTime,
                updatedAt: now
            )

            try context.save()
        } catch {
            context.rollback()
            throw error
        }
    }

    public func applyReceipt(owner: String, receipt: JSONValue) throws {
        do {
            if let eventValue = receipt["event"], !eventValue.isNull {
                let data = try JSONEncoder().encode(eventValue)
                let event = try JSONDecoder().decode(Event.self, from: data)
                try upsertEvent(owner: owner, event: event)
            } else if let deletedId = receipt["deleted_id"]?.stringValue, !deletedId.isEmpty {
                try deleteEvent(owner: owner, eventId: deletedId)
            }
            try context.save()
        } catch {
            context.rollback()
            throw error
        }
    }

    // MARK: - Outbox

    public func outbox(owner: String) throws -> Outbox {
        let rows = try context.fetch(
            FetchDescriptor<StoredOutboxOperation>(
                predicate: #Predicate<StoredOutboxOperation> { $0.ownerId == owner }
            )
        )
        let operations = try rows.map { try Self.decode(OutboxOperation.self, from: $0.payload) }
        let sorted = operations.sorted { lhs, rhs in
            if lhs.createdAt != rhs.createdAt { return lhs.createdAt < rhs.createdAt }
            return lhs.id < rhs.id
        }
        return Outbox(operations: sorted)
    }

    public func enqueue(owner: String, operation: OutboxOperation) throws {
        do {
            let key = "\(owner):\(operation.id)"
            let existing = try context.fetch(
                FetchDescriptor<StoredOutboxOperation>(
                    predicate: #Predicate<StoredOutboxOperation> { $0.key == key }
                )
            ).first
            if let existing {
                existing.payload = try Self.encode(operation)
                existing.createdAt = operation.createdAt
            } else {
                let count = try context.fetchCount(
                    FetchDescriptor<StoredOutboxOperation>(
                        predicate: #Predicate<StoredOutboxOperation> { $0.ownerId == owner }
                    )
                )
                guard count < Outbox.maxOperations else { throw OutboxError.full }
                context.insert(
                    StoredOutboxOperation(
                        ownerId: owner,
                        operationId: operation.id,
                        payload: try Self.encode(operation),
                        createdAt: operation.createdAt
                    )
                )
            }
            try context.save()
        } catch {
            context.rollback()
            throw error
        }
    }

    public func updateOperation(owner: String, operation: OutboxOperation) throws {
        do {
            let key = "\(owner):\(operation.id)"
            let payload = try Self.encode(operation)
            let existing = try context.fetch(
                FetchDescriptor<StoredOutboxOperation>(
                    predicate: #Predicate<StoredOutboxOperation> { $0.key == key }
                )
            ).first
            if let existing {
                existing.payload = payload
                existing.createdAt = operation.createdAt
            } else {
                context.insert(
                    StoredOutboxOperation(
                        ownerId: owner,
                        operationId: operation.id,
                        payload: payload,
                        createdAt: operation.createdAt
                    )
                )
            }
            try context.save()
        } catch {
            context.rollback()
            throw error
        }
    }

    public func removeOperation(owner: String, id: String) throws {
        do {
            let key = "\(owner):\(id)"
            let rows = try context.fetch(
                FetchDescriptor<StoredOutboxOperation>(
                    predicate: #Predicate<StoredOutboxOperation> { $0.key == key }
                )
            )
            for row in rows { context.delete(row) }
            try context.save()
        } catch {
            context.rollback()
            throw error
        }
    }

    // MARK: - Snapshot metadata

    public func etag(owner: String) throws -> String? {
        try fetchSnapshotMeta(owner: owner)?.etag
    }

    public func setETag(owner: String, etag: String?) throws {
        do {
            if let meta = try fetchSnapshotMeta(owner: owner) {
                meta.etag = etag
                meta.updatedAt = Date()
            } else {
                context.insert(StoredSnapshotMeta(ownerId: owner, etag: etag, updatedAt: Date()))
            }
            try context.save()
        } catch {
            context.rollback()
            throw error
        }
    }

    // MARK: - Profile and settings

    public func profile(owner: String) throws -> Profile? {
        guard let row = try fetchProfile(owner: owner) else { return nil }
        return try Self.decode(Profile.self, from: row.payload)
    }

    public func settings(owner: String) throws -> AppSettings? {
        guard let row = try fetchSettings(owner: owner) else { return nil }
        return try Self.decode(AppSettings.self, from: row.payload)
    }

    public func saveSettings(owner: String, settings: AppSettings) throws {
        do {
            let payload = try Self.encode(settings)
            if let row = try fetchSettings(owner: owner) {
                row.payload = payload
            } else {
                context.insert(StoredSettings(ownerId: owner, payload: payload))
            }
            try context.save()
        } catch {
            context.rollback()
            throw error
        }
    }

    // MARK: - File protection

    /// Best-effort protection for the on-disk store. A failure here must not
    /// prevent the app from launching.
    private static func applyFileProtection(to storeURL: URL) {
        let manager = FileManager.default
        let attributes: [FileAttributeKey: Any] = [
            .protectionKey: FileProtectionType.completeUntilFirstUserAuthentication,
        ]
        let candidates = [
            storeURL,
            URL(fileURLWithPath: storeURL.path + "-wal"),
            URL(fileURLWithPath: storeURL.path + "-shm"),
        ]
        for url in candidates where manager.fileExists(atPath: url.path) {
            try? manager.setAttributes(attributes, ofItemAtPath: url.path)
        }
    }
}
