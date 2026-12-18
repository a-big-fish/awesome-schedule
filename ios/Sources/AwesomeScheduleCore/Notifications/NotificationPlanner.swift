import Foundation

public struct ReminderPlanItem: Equatable, Sendable {
    public var key: String
    public var eventID: String
    public var title: String
    public var trigger: Date
    public var offsetMinutes: Int
    public var occurrenceDay: String?

    public init(
        key: String,
        eventID: String,
        title: String,
        trigger: Date,
        offsetMinutes: Int,
        occurrenceDay: String?
    ) {
        self.key = key
        self.eventID = eventID
        self.title = title
        self.trigger = trigger
        self.offsetMinutes = offsetMinutes
        self.occurrenceDay = occurrenceDay
    }
}

public struct ReminderPlan: Equatable, Sendable {
    public var items: [ReminderPlanItem]
    public var coverageUntil: Date
    public var limited: Bool

    public init(items: [ReminderPlanItem], coverageUntil: Date, limited: Bool) {
        self.items = items
        self.coverageUntil = coverageUntil
        self.limited = limited
    }
}

/// Builds the rolling local-notification plan. The capacity is supplied by the
/// caller from the M0 measurement; the default is a conservative placeholder.
public enum NotificationPlanner {
    public static let allowedOffsets: [Int] = [0, 10, 30, 60, 180, 1440]

    public static func plan(
        events: [Event],
        owner: String,
        now: Date,
        horizonDays: Int = 30,
        capacity: Int = 60
    ) -> ReminderPlan {
        let horizonEnd = now.addingTimeInterval(TimeInterval(horizonDays) * 86400)
        var items: [ReminderPlanItem] = []

        for event in events {
            if event.cancelledAt != nil || event.completedAt != nil { continue }
            let offsets = event.reminderOffsetsMinutes.filter { allowedOffsets.contains($0) }
            if offsets.isEmpty { continue }

            if event.repeatWeekdays.isEmpty {
                append(
                    &items, event: event, eventID: event.id, start: event.startAt,
                    offsets: offsets, now: now, horizonEnd: horizonEnd,
                    owner: owner, occurrenceDay: nil
                )
                continue
            }

            let zone = event.zone
            let lastDay = ISO8601.startOfDay(horizonEnd, in: zone)
            var cursor = ISO8601.startOfDay(now, in: zone)
            while cursor <= lastDay {
                if let occurrence = CalendarProjection.occurrence(event: event, day: cursor, in: zone) {
                    let day = ISO8601.formatDate(cursor, timeZone: zone)
                    append(
                        &items, event: occurrence, eventID: occurrence.id,
                        start: occurrence.startAt, offsets: offsets, now: now,
                        horizonEnd: horizonEnd, owner: owner, occurrenceDay: day
                    )
                }
                cursor = ISO8601.addDays(1, to: cursor, in: zone)
            }
        }

        items.sort { lhs, rhs in
            if lhs.trigger != rhs.trigger { return lhs.trigger < rhs.trigger }
            return lhs.key < rhs.key
        }
        let limited = items.count > capacity
        let selected = Array(items.prefix(max(0, capacity)))
        let coverage = limited ? (selected.last?.trigger ?? now) : horizonEnd
        return ReminderPlan(items: selected, coverageUntil: coverage, limited: limited)
    }

    private static func append(
        _ items: inout [ReminderPlanItem],
        event: Event,
        eventID: String,
        start: Date,
        offsets: [Int],
        now: Date,
        horizonEnd: Date,
        owner: String,
        occurrenceDay: String?
    ) {
        guard start > now, start <= horizonEnd else { return }
        for offset in offsets {
            let trigger = start.addingTimeInterval(-TimeInterval(offset) * 60)
            guard trigger > now else { continue }
            items.append(
                ReminderPlanItem(
                    key: "\(owner)/\(eventID)/\(offset)",
                    eventID: eventID,
                    title: event.title,
                    trigger: trigger,
                    offsetMinutes: offset,
                    occurrenceDay: occurrenceDay
                )
            )
        }
    }
}
