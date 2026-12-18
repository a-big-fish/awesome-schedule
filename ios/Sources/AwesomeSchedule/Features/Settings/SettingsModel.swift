import Foundation
import Observation
import UserNotifications

/// View-local state for the Settings screen. Account, settings and session
/// state stay in `AppModel`; this model only owns transient UI state.
@MainActor
@Observable
final class SettingsModel {
    var isShowingLogin = false
    var personalKeyInput = ""
    var isSavingKey = false
    var diagnosticsURL: URL?
    var isExporting = false
    var isShowingDiagnostics = false
    var notificationStatus: UNAuthorizationStatus = .notDetermined
    var pendingNotificationCount = 0
    var isRequestingNotifications = false
    var isShowingLogoutConfirm = false
    var isShowingCloudASRConsent = false
    var isShowingCloudParserConsent = false
    var isShowingKeyClearConfirm = false
    var isLoggingOut = false
    var isCheckingVersion = false
    var errorMessage: String?
    var newLocationInput = ""

    /// Reads the system notification permission and the pending request count.
    func refreshNotifications(using scheduler: NotificationScheduler) async {
        notificationStatus = await scheduler.authorizationStatus()
        pendingNotificationCount = (await scheduler.pendingIdentifiers()).count
    }
}
