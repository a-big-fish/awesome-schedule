import UIKit
import UserNotifications

/// Owns the notification center delegate and registers the reminder category
/// used by `NotificationScheduler`.
final class AppDelegate: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate {
    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
        let center = UNUserNotificationCenter.current()
        center.delegate = self
        let category = UNNotificationCategory(
            identifier: NotificationScheduler.categoryIdentifier,
            actions: [],
            intentIdentifiers: [],
            options: []
        )
        center.setNotificationCategories([category])
        return true
    }

    /// Shows reminders while the app is in the foreground.
    nonisolated func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification,
        withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
    ) {
        completionHandler([.banner, .sound, .badge])
    }

    /// Routes a reminder tap to the schedule detail (PRD §7.6).
    nonisolated func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse,
        withCompletionHandler completionHandler: @escaping () -> Void
    ) {
        let userInfo = response.notification.request.content.userInfo
        let eventID = userInfo["event_id"] as? String ?? ""
        let rawDay = userInfo["occurrence_day"] as? String
        // The scheduler writes an empty string when the event is not recurring.
        let day = rawDay?.isEmpty == false ? rawDay : nil
        Task { @MainActor in
            if !eventID.isEmpty {
                AppRouter.shared.onNotification?(eventID, day)
            }
            completionHandler()
        }
    }
}
