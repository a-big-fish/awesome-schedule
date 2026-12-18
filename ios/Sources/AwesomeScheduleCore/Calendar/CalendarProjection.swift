import Foundation

public struct CalendarSegment: Equatable, Sendable {
    public let event: Event
    public let startMinute: Int
    public let endMinute: Int
    public let before: Bool
    public let after: Bool
    public let startsAt: Date
    public let endsAt: Date

    public init(
        event: Event,
        startMinute: Int,
        endMinute: Int,
        before: Bool,
        after: Bool,
        startsAt: Date,
        endsAt: Date
    ) {
        self.event = event
        self.startMinute = startMinute
        self.endMinute = endMinute
        self.before = before
        self.after = after
        self.startsAt = startsAt
        self.endsAt = endsAt
    }

    public var durationSeconds: Int {
        Int(endsAt.timeIntervalSince(startsAt))
    }

    public var isSpanning: Bool {
        before || after || event.allDay
    }
}

/// Projects events onto one display day. Days use Shanghai time; a repeated
/// instance keeps its series wall time in the event's own time zone.
public enum CalendarProjection {
    public static let displayZone: TimeZone =
        TimeZone(identifier: "Asia/Shanghai") ?? TimeZone(secondsFromGMT: 8 * 3600) ?? .current

    public static func forDay(
        events: [Event],
        day: Date,
        workStart: TimeOfDay,
        workEnd: TimeOfDay
    ) -> [CalendarSegment] {
        let dayStart = ISO8601.startOfDay(day, in: displayZone)
        let dayEnd = ISO8601.addDays(1, to: dayStart, in: displayZone)
        var result: [CalendarSegment] = []

        for event in events {
            if event.skipWeekends && ISO8601.weekday(dayStart, in: displayZone) >= 5 {
                continue
            }
            if event.repeatWeekdays.isEmpty {
                add(
                    &result, event: event, start: event.startAt, end: event.endAt,
                    dayStart: dayStart, dayEnd: dayEnd, workStart: workStart, workEnd: workEnd
                )
                continue
            }
            let zone = event.zone
            let lastInstant = dayEnd.addingTimeInterval(-0.001)
            let lastDay = ISO8601.startOfDay(lastInstant, in: zone)
            var cursor = ISO8601.startOfDay(dayStart, in: zone)
            while cursor <= lastDay {
                if let occurrence = occurrence(event: event, day: cursor, in: zone) {
                    add(
                        &result, event: occurrence,
                        start: occurrence.startAt, end: occurrence.endAt,
                        dayStart: dayStart, dayEnd: dayEnd, workStart: workStart, workEnd: workEnd
                    )
                }
                cursor = ISO8601.addDays(1, to: cursor, in: zone)
            }
        }
        result.sort { lhs, rhs in
            if lhs.startsAt != rhs.startsAt { return lhs.startsAt < rhs.startsAt }
            return lhs.event.id < rhs.event.id
        }
        return result
    }

    /// Builds the occurrence of a repeating event on the local day containing
    /// `day` in `zone`. Returns nil when the weekday is not selected, the day
    /// precedes the series, or the series is closed on or before that day.
    public static func occurrence(event: Event, day: Date, in zone: TimeZone) -> Event? {
        guard !event.repeatWeekdays.isEmpty else { return nil }
        let localDay = ISO8601.startOfDay(day, in: zone)
        let weekday = ISO8601.weekday(localDay, in: zone)
        guard event.repeatWeekdays.contains(weekday) else { return nil }

        let startLocal = ISO8601.dateComponents(event.startAt, in: zone)
        let endLocal = ISO8601.dateComponents(event.endAt, in: zone)
        let dayParts = ISO8601.dateComponents(localDay, in: zone)
        guard let year = dayParts.year, let month = dayParts.month, let dayOfMonth = dayParts.day else {
            return nil
        }
        let dayString = String(format: "%04d-%02d-%02d", year, month, dayOfMonth)

        let seriesStartDay = ISO8601.startOfDay(event.startAt, in: zone)
        guard localDay >= seriesStartDay else { return nil }
        if let closed = event.repeatClosedOn, !closed.isEmpty, dayString >= closed {
            return nil
        }

        guard let startHour = startLocal.hour, let startMinute = startLocal.minute,
              let startSecond = startLocal.second,
              let endHour = endLocal.hour, let endMinute = endLocal.minute,
              let endSecond = endLocal.second,
              let start = ISO8601.wallDate(
                  year: year, month: month, day: dayOfMonth,
                  hour: startHour, minute: startMinute, second: startSecond, in: zone
              ),
              let end = ISO8601.wallDate(
                  year: year, month: month, day: dayOfMonth,
                  hour: endHour, minute: endMinute, second: endSecond, in: zone
              )
        else { return nil }

        var copy = event
        copy.id = "\(event.id)~\(dayString)"
        copy.startAt = start
        copy.endAt = end
        copy.completedAt = event.repeatCompletions[dayString]
        if copy.completedAt != nil {
            copy.completionNote = event.repeatCompletionNotes[dayString]
        } else {
            copy.completionNote = nil
        }
        return copy
    }

    /// Overdue items: unfinished, uncancelled, non-repeating events whose end
    /// time is at or before `now`, ordered by end time then id.
    public static func overdue(events: [Event], now: Date) -> [Event] {
        events
            .filter { event in
                event.completedAt == nil
                    && event.cancelledAt == nil
                    && event.repeatWeekdays.isEmpty
                    && event.endAt <= now
            }
            .sorted { lhs, rhs in
                if lhs.endAt != rhs.endAt { return lhs.endAt < rhs.endAt }
                return lhs.id < rhs.id
            }
    }

    private static func add(
        _ result: inout [CalendarSegment],
        event: Event,
        start: Date,
        end: Date,
        dayStart: Date,
        dayEnd: Date,
        workStart: TimeOfDay,
        workEnd: TimeOfDay
    ) {
        let lower: Date
        let upper: Date
        if event.workdayOnly {
            let parts = ISO8601.dateComponents(dayStart, in: displayZone)
            let year = parts.year ?? 1970
            let month = parts.month ?? 1
            let day = parts.day ?? 1
            lower = ISO8601.wallDate(
                year: year, month: month, day: day,
                hour: workStart.hour, minute: workStart.minute, second: 0, in: displayZone
            ) ?? dayStart
            upper = ISO8601.wallDate(
                year: year, month: month, day: day,
                hour: workEnd.hour, minute: workEnd.minute, second: 0, in: displayZone
            ) ?? dayEnd
        } else {
            lower = dayStart
            upper = dayEnd
        }
        let clippedStart = max(start, lower)
        let clippedEnd = min(end, upper)
        guard clippedStart < clippedEnd else { return }
        let startMinute = Int(clippedStart.timeIntervalSince(dayStart) / 60)
        let endMinute = Int(clippedEnd.timeIntervalSince(dayStart) / 60)
        result.append(
            CalendarSegment(
                event: event,
                startMinute: startMinute,
                endMinute: endMinute,
                before: start < dayStart,
                after: end > dayEnd,
                startsAt: start,
                endsAt: end
            )
        )
    }
}
