import Foundation

/// Bridges nonisolated system callbacks (notification taps, deep links) to the
/// `@MainActor` app model.
///
/// `AppDelegate` cannot touch the model directly, so it forwards through this
/// main-actor router. The model installs the closures during bootstrap.
@MainActor
public final class AppRouter {
    public static let shared = AppRouter()

    /// Called when the user taps a reminder notification.
    /// Arguments are `event_id` and `occurrence_day` from the notification's
    /// `userInfo` (PRD §7.6).
    public var onNotification: ((String, String?) -> Void)?

    /// Called when the app is opened through the `awesome-schedule://` scheme.
    public var onURL: ((URL) -> Void)?

    private init() {}
}
