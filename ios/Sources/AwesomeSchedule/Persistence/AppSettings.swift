import Foundation

/// Per-account preferences. The `hasAccepted...` flags gate the cloud switches:
/// the first external send requires explicit consent (PRD §3.7 / §8.6).
public struct AppSettings: Codable, Equatable, Sendable {
    public var cloudASREnabled: Bool
    public var personalASREnabled: Bool
    public var cloudParserEnabled: Bool
    public var personalParserEnabled: Bool
    public var workdayStart: String
    public var workdayEnd: String
    public var customLocations: [String]
    public var reminderOffsetsMinutes: [Int]
    public var defaultEventType: String
    public var defaultPriority: Int
    public var notificationCapacity: Int
    public var hasAcceptedCloudASR: Bool
    public var hasAcceptedCloudParser: Bool

    public init(
        cloudASREnabled: Bool = true,
        personalASREnabled: Bool = false,
        cloudParserEnabled: Bool = false,
        personalParserEnabled: Bool = false,
        workdayStart: String = "08:00",
        workdayEnd: String = "18:00",
        customLocations: [String] = [],
        reminderOffsetsMinutes: [Int] = [10],
        defaultEventType: String = "personal",
        defaultPriority: Int = 10,
        notificationCapacity: Int = 60,
        hasAcceptedCloudASR: Bool = false,
        hasAcceptedCloudParser: Bool = false
    ) {
        self.cloudASREnabled = cloudASREnabled
        self.personalASREnabled = personalASREnabled
        self.cloudParserEnabled = cloudParserEnabled
        self.personalParserEnabled = personalParserEnabled
        self.workdayStart = workdayStart
        self.workdayEnd = workdayEnd
        self.customLocations = customLocations
        self.reminderOffsetsMinutes = reminderOffsetsMinutes
        self.defaultEventType = defaultEventType
        self.defaultPriority = defaultPriority
        self.notificationCapacity = notificationCapacity
        self.hasAcceptedCloudASR = hasAcceptedCloudASR
        self.hasAcceptedCloudParser = hasAcceptedCloudParser
    }

    public static let `default` = AppSettings()
}
