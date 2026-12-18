import Foundation

/// A wall-clock time without a date, used for workday preferences.
public struct TimeOfDay: Equatable, Hashable, Sendable, Codable {
    public var hour: Int
    public var minute: Int

    public init(hour: Int, minute: Int) {
        self.hour = hour
        self.minute = minute
    }

    public var minutes: Int { hour * 60 + minute }

    public var text: String {
        String(format: "%02d:%02d", hour, minute)
    }

    public static func parse(_ value: String) -> TimeOfDay? {
        let parts = value.split(separator: ":")
        guard parts.count == 2,
              let hour = Int(parts[0]),
              let minute = Int(parts[1]),
              (0...23).contains(hour),
              (0...59).contains(minute)
        else { return nil }
        return TimeOfDay(hour: hour, minute: minute)
    }
}
