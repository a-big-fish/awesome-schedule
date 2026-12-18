import Foundation

/// Parses and formats the ISO 8601 timestamps used by the mobile API.
///
/// The server emits both UTC (`+00:00`) and offset (`+08:00`) timestamps, with
/// or without fractional seconds. Natural-day calculations always use the
/// event's own time zone, never the device's.
public enum ISO8601 {
    private static let lock = NSLock()

    public static func parse(_ value: String) -> Date? {
        lock.lock()
        defer { lock.unlock() }
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = formatter.date(from: value) {
            return date
        }
        formatter.formatOptions = [.withInternetDateTime]
        return formatter.date(from: value)
    }

    public static func format(_ date: Date, timeZone: TimeZone = TimeZone(identifier: "Asia/Shanghai") ?? .current) -> String {
        lock.lock()
        defer { lock.unlock() }
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        formatter.timeZone = timeZone
        return formatter.string(from: date)
    }

    public static func formatDate(_ date: Date, timeZone: TimeZone) -> String {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        let parts = calendar.dateComponents([.year, .month, .day], from: date)
        return String(format: "%04d-%02d-%02d", parts.year ?? 0, parts.month ?? 0, parts.day ?? 0)
    }

    public static func parseDate(_ value: String, timeZone: TimeZone) -> Date? {
        let parts = value.split(separator: "-").compactMap { Int($0) }
        guard parts.count == 3 else { return nil }
        return wallDate(
            year: parts[0], month: parts[1], day: parts[2],
            hour: 0, minute: 0, second: 0, in: timeZone
        )
    }

    /// Builds a wall-clock instant in `zone`, rejecting times that do not exist
    /// (spring-forward gap) and reporting ambiguity (fall-back overlap).
    public static func wallDate(
        year: Int, month: Int, day: Int,
        hour: Int, minute: Int, second: Int,
        in zone: TimeZone
    ) -> Date? {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        var components = DateComponents()
        components.timeZone = zone
        components.year = year
        components.month = month
        components.day = day
        components.hour = hour
        components.minute = minute
        components.second = second
        guard let date = calendar.date(from: components) else { return nil }
        let roundTrip = calendar.dateComponents(
            [.year, .month, .day, .hour, .minute, .second], from: date
        )
        guard roundTrip.year == year, roundTrip.month == month, roundTrip.day == day,
              roundTrip.hour == hour, roundTrip.minute == minute, roundTrip.second == second
        else { return nil }
        return date
    }

    /// Returns true when the wall-clock time occurs twice in `zone`.
    public static func isAmbiguousWallTime(
        year: Int, month: Int, day: Int,
        hour: Int, minute: Int, second: Int,
        in zone: TimeZone
    ) -> Bool {
        // Build the wall time as if it were UTC, then try every offset the zone
        // uses around that instant. A wall time that maps to two distinct
        // instants (fall-back overlap) is ambiguous.
        var utcCalendar = Calendar(identifier: .gregorian)
        utcCalendar.timeZone = TimeZone(secondsFromGMT: 0) ?? .current
        var components = DateComponents()
        components.year = year
        components.month = month
        components.day = day
        components.hour = hour
        components.minute = minute
        components.second = second
        guard let naive = utcCalendar.date(from: components) else { return false }

        let offsets = Set([
            zone.secondsFromGMT(for: naive.addingTimeInterval(-86_400)),
            zone.secondsFromGMT(for: naive),
            zone.secondsFromGMT(for: naive.addingTimeInterval(86_400)),
        ])
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        var matches = 0
        for offset in offsets {
            let candidate = naive.addingTimeInterval(TimeInterval(-offset))
            guard zone.secondsFromGMT(for: candidate) == offset else { continue }
            let parts = calendar.dateComponents(
                [.year, .month, .day, .hour, .minute, .second], from: candidate
            )
            if parts.year == year, parts.month == month, parts.day == day,
               parts.hour == hour, parts.minute == minute, parts.second == second {
                matches += 1
            }
        }
        return matches > 1
    }

    public static func startOfDay(_ date: Date, in zone: TimeZone) -> Date {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        return calendar.startOfDay(for: date)
    }

    public static func addDays(_ days: Int, to date: Date, in zone: TimeZone) -> Date {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        return calendar.date(byAdding: .day, value: days, to: date) ?? date
    }

    public static func weekday(_ date: Date, in zone: TimeZone) -> Int {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        // Calendar weekday: 1 = Sunday ... 7 = Saturday. Convert to Monday = 0.
        let value = calendar.component(.weekday, from: date)
        return (value + 5) % 7
    }

    public static func dateComponents(_ date: Date, in zone: TimeZone) -> DateComponents {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        return calendar.dateComponents([.year, .month, .day, .hour, .minute, .second], from: date)
    }
}
