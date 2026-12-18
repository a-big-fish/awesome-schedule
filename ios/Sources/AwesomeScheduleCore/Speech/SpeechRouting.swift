import Foundation

public enum SpeechEngine: String, Equatable, Sendable {
    case local
    case baidu
    case personal
}

public struct SpeechSettings: Equatable, Sendable {
    public var cloudASREnabled: Bool
    public var personalASREnabled: Bool
    public var personalKeyConfigured: Bool
    public var personalCooldownUntil: Date?

    public init(
        cloudASREnabled: Bool = true,
        personalASREnabled: Bool = false,
        personalKeyConfigured: Bool = false,
        personalCooldownUntil: Date? = nil
    ) {
        self.cloudASREnabled = cloudASREnabled
        self.personalASREnabled = personalASREnabled
        self.personalKeyConfigured = personalKeyConfigured
        self.personalCooldownUntil = personalCooldownUntil
    }
}

public struct SpeechContext: Equatable, Sendable {
    public var signedIn: Bool
    public var online: Bool
    public var duration: TimeInterval
    public var now: Date

    public init(signedIn: Bool, online: Bool, duration: TimeInterval, now: Date) {
        self.signedIn = signedIn
        self.online = online
        self.duration = duration
        self.now = now
    }
}

/// Chooses the transcription engine without silently switching providers.
public enum SpeechRouting {
    public static func route(settings: SpeechSettings, context: SpeechContext) -> SpeechEngine {
        if !context.signedIn || !context.online || !settings.cloudASREnabled {
            return .local
        }
        if let cooldown = settings.personalCooldownUntil, cooldown > context.now {
            return .local
        }
        if settings.personalASREnabled && settings.personalKeyConfigured && context.duration <= 30 {
            return .personal
        }
        return .baidu
    }

    /// A failed cloud attempt retries the same audio locally once. A personal
    /// failure never falls through to the other cloud provider.
    public static func fallback(
        from engine: SpeechEngine,
        settings: SpeechSettings,
        context: SpeechContext
    ) -> SpeechEngine {
        engine == .local ? .local : .local
    }

    public static func personalCooldown(until now: Date) -> Date {
        now.addingTimeInterval(30 * 60)
    }
}
