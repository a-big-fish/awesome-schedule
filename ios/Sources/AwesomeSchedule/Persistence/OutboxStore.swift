import Foundation
import AwesomeScheduleCore

/// Convenience facade over `PersistenceController` for the sync queue.
@MainActor
public final class OutboxStore {
    public let persistence: PersistenceController

    public init(persistence: PersistenceController) {
        self.persistence = persistence
    }

    public func load(owner: String) throws -> Outbox {
        try persistence.outbox(owner: owner)
    }

    public func enqueue(owner: String, operation: OutboxOperation) throws {
        try persistence.enqueue(owner: owner, operation: operation)
    }

    public func update(owner: String, operation: OutboxOperation) throws {
        try persistence.updateOperation(owner: owner, operation: operation)
    }

    public func remove(owner: String, id: String) throws {
        try persistence.removeOperation(owner: owner, id: id)
    }

    /// Confirmed events with every non-failed queued operation replayed on top.
    public func project(owner: String) throws -> [Event] {
        let confirmed = try persistence.events(owner: owner)
        let outbox = try persistence.outbox(owner: owner)
        return OutboxProjection.project(
            confirmedEvents: confirmed,
            operations: outbox.operations
        )
    }
}
