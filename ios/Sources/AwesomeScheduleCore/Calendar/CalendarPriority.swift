import Foundation

public struct PriorityState: Equatable, Sendable {
    public var level: Int
    public var urgent: Bool
    public var nextChange: Date?

    public init(level: Int, urgent: Bool, nextChange: Date?) {
        self.level = level
        self.urgent = urgent
        self.nextChange = nextChange
    }
}

/// The persisted priority is the base; a deadline boost only affects local
/// presentation and never rewrites the stored value.
public enum CalendarPriority {
    private static let limits: [TimeInterval] = [6 * 3600, 24 * 3600, 3 * 86400, 7 * 86400]
    private static let boosts: [Int] = [0, 4, 2, 1]

    public static func clamp(_ priority: Int) -> Int {
        min(20, max(1, priority))
    }

    public static func base(_ event: Event) -> Int {
        clamp(event.priority)
    }

    public static func at(segment: CalendarSegment, now: Date) -> PriorityState {
        let event = segment.event
        return at(
            base: base(event),
            spansDays: segment.before || segment.after || segment.durationSeconds >= 86400,
            inactive: event.completedAt != nil || event.cancelledAt != nil,
            end: segment.endsAt,
            now: now
        )
    }

    public static func at(
        base: Int,
        spansDays: Bool,
        inactive: Bool,
        end: Date,
        now: Date
    ) -> PriorityState {
        let base = clamp(base)
        let remaining = end.timeIntervalSince(now)
        if !spansDays || inactive || remaining <= 0 {
            return PriorityState(level: base, urgent: false, nextChange: nil)
        }
        if remaining <= limits[0] {
            return PriorityState(level: 20, urgent: true, nextChange: end)
        }
        var level = base
        var next = end.addingTimeInterval(-limits[0])
        for index in stride(from: limits.count - 1, through: 1, by: -1) {
            let boosted = clamp(base + boosts[index])
            if remaining <= limits[index] {
                level = boosted
            } else if boosted > level && next == end.addingTimeInterval(-limits[0]) {
                next = end.addingTimeInterval(-limits[index])
            }
        }
        return PriorityState(level: level, urgent: false, nextChange: next)
    }
}
