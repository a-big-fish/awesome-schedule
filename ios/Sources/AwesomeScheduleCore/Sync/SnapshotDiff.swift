import Foundation

public enum SnapshotDiff {
    /// Deletions have no tombstones, so they are only inferred from a complete
    /// successful snapshot for the same owner.
    public static func deletedEventIDs(previous: [Event], next: [Event]) -> [String] {
        let nextIDs = Set(next.map(\.id))
        return previous.map(\.id).filter { !nextIDs.contains($0) }
    }

    public static func merge(confirmed: [Event], next: [Event]) -> [Event] {
        next
    }
}
