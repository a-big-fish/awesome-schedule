import Foundation
import SwiftData
import AwesomeScheduleCore

@MainActor
extension PersistenceController {
    // MARK: - Account partition

    /// Deletes every row owned by `owner` across all models in one save.
    public func deleteAccount(owner: String) throws {
        do {
            let events = try context.fetch(
                FetchDescriptor<StoredEvent>(predicate: #Predicate<StoredEvent> { $0.ownerId == owner })
            )
            for row in events { context.delete(row) }

            let operations = try context.fetch(
                FetchDescriptor<StoredOutboxOperation>(
                    predicate: #Predicate<StoredOutboxOperation> { $0.ownerId == owner }
                )
            )
            for row in operations { context.delete(row) }

            let profiles = try context.fetch(
                FetchDescriptor<StoredProfile>(predicate: #Predicate<StoredProfile> { $0.ownerId == owner })
            )
            for row in profiles { context.delete(row) }

            let metas = try context.fetch(
                FetchDescriptor<StoredSnapshotMeta>(
                    predicate: #Predicate<StoredSnapshotMeta> { $0.ownerId == owner }
                )
            )
            for row in metas { context.delete(row) }

            let settingsRows = try context.fetch(
                FetchDescriptor<StoredSettings>(predicate: #Predicate<StoredSettings> { $0.ownerId == owner })
            )
            for row in settingsRows { context.delete(row) }

            let accounts = try context.fetch(
                FetchDescriptor<StoredAccount>(predicate: #Predicate<StoredAccount> { $0.ownerId == owner })
            )
            for row in accounts { context.delete(row) }

            try context.save()
        } catch {
            context.rollback()
            throw error
        }
    }

    // MARK: - Accounts

    public func hasAccount(owner: String) throws -> Bool {
        try fetchAccount(owner: owner) != nil
    }

    public func accounts() throws -> [StoredAccount] {
        try context.fetch(
            FetchDescriptor<StoredAccount>(
                sortBy: [SortDescriptor(\.lastSignedInAt, order: .reverse)]
            )
        )
    }

    /// Upserts the account summary. `hasAccount`/`accounts` need a writer, so
    /// this is exposed in addition to the original contract.
    public func saveAccount(
        owner: String,
        displayName: String,
        email: String,
        lastSignedInAt: Date = Date()
    ) throws {
        do {
            if let row = try fetchAccount(owner: owner) {
                row.displayName = displayName
                row.email = email
                row.lastSignedInAt = lastSignedInAt
            } else {
                context.insert(
                    StoredAccount(
                        ownerId: owner,
                        displayName: displayName,
                        email: email,
                        lastSignedInAt: lastSignedInAt
                    )
                )
            }
            try context.save()
        } catch {
            context.rollback()
            throw error
        }
    }

    public func account(owner: String) throws -> StoredAccount? {
        try fetchAccount(owner: owner)
    }

    // MARK: - Revision metadata

    public func revision(owner: String) throws -> String? {
        try fetchSnapshotMeta(owner: owner)?.revision
    }

    public func setRevision(owner: String, revision: String?) throws {
        do {
            if let meta = try fetchSnapshotMeta(owner: owner) {
                meta.revision = revision
                meta.updatedAt = Date()
            } else {
                context.insert(
                    StoredSnapshotMeta(ownerId: owner, revision: revision, updatedAt: Date())
                )
            }
            try context.save()
        } catch {
            context.rollback()
            throw error
        }
    }

    // MARK: - Internal helpers

    func upsertEvent(owner: String, event: Event) throws {
        let key = "\(owner):\(event.id)"
        let payload = try Self.encode(event)
        let existing = try context.fetch(
            FetchDescriptor<StoredEvent>(predicate: #Predicate<StoredEvent> { $0.key == key })
        ).first
        if let existing {
            existing.payload = payload
            existing.updatedAt = Date()
        } else {
            context.insert(
                StoredEvent(ownerId: owner, eventId: event.id, payload: payload, updatedAt: Date())
            )
        }
    }

    func deleteEvent(owner: String, eventId: String) throws {
        let key = "\(owner):\(eventId)"
        let rows = try context.fetch(
            FetchDescriptor<StoredEvent>(predicate: #Predicate<StoredEvent> { $0.key == key })
        )
        for row in rows { context.delete(row) }
    }

    func upsertProfile(owner: String, profile: Profile) throws {
        let payload = try Self.encode(profile)
        if let row = try fetchProfile(owner: owner) {
            row.payload = payload
        } else {
            context.insert(StoredProfile(ownerId: owner, payload: payload))
        }
    }

    func upsertSnapshotMeta(
        owner: String,
        etag: String?,
        serverTime: Date?,
        updatedAt: Date
    ) throws {
        if let meta = try fetchSnapshotMeta(owner: owner) {
            meta.etag = etag
            meta.serverTime = serverTime
            meta.updatedAt = updatedAt
        } else {
            context.insert(
                StoredSnapshotMeta(
                    ownerId: owner,
                    etag: etag,
                    serverTime: serverTime,
                    updatedAt: updatedAt
                )
            )
        }
    }

    func upsertAccount(owner: String, profile: Profile, signedInAt: Date) throws {
        if let row = try fetchAccount(owner: owner) {
            row.displayName = profile.displayName
            row.email = profile.email
        } else {
            context.insert(
                StoredAccount(
                    ownerId: owner,
                    displayName: profile.displayName,
                    email: profile.email,
                    lastSignedInAt: signedInAt
                )
            )
        }
    }

    func fetchProfile(owner: String) throws -> StoredProfile? {
        try context.fetch(
            FetchDescriptor<StoredProfile>(predicate: #Predicate<StoredProfile> { $0.ownerId == owner })
        ).first
    }

    func fetchSettings(owner: String) throws -> StoredSettings? {
        try context.fetch(
            FetchDescriptor<StoredSettings>(predicate: #Predicate<StoredSettings> { $0.ownerId == owner })
        ).first
    }

    func fetchSnapshotMeta(owner: String) throws -> StoredSnapshotMeta? {
        try context.fetch(
            FetchDescriptor<StoredSnapshotMeta>(
                predicate: #Predicate<StoredSnapshotMeta> { $0.ownerId == owner }
            )
        ).first
    }

    func fetchAccount(owner: String) throws -> StoredAccount? {
        try context.fetch(
            FetchDescriptor<StoredAccount>(predicate: #Predicate<StoredAccount> { $0.ownerId == owner })
        ).first
    }

    static func encode<T: Encodable>(_ value: T) throws -> Data {
        try JSONEncoder().encode(value)
    }

    static func decode<T: Decodable>(_ type: T.Type, from data: Data) throws -> T {
        try JSONDecoder().decode(type, from: data)
    }
}
