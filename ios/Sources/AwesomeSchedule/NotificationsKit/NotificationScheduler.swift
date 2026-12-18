import Foundation
import UserNotifications
import AwesomeScheduleCore

/// The outcome of one rolling reschedule pass.
///
/// `pendingIdentifiers` and `pendingCount` are read back from the system after
/// the pass, so they reflect what is actually scheduled rather than what the
/// scheduler attempted to add.
public struct NotificationScheduleResult: Equatable, Sendable {
    public let plan: ReminderPlan
    public let pendingIdentifiers: [String]
    public let pendingCount: Int

    public init(plan: ReminderPlan, pendingIdentifiers: [String], pendingCount: Int) {
        self.plan = plan
        self.pendingIdentifiers = pendingIdentifiers
        self.pendingCount = pendingCount
    }
}

/// Schedules the rolling local-notification plan produced by
/// `NotificationPlanner` and keeps the system's pending requests in sync.
///
/// The scheduler is `@MainActor` because `UNUserNotificationCenter` is not
/// `Sendable`. It never logs event titles or other user data.
@MainActor
public final class NotificationScheduler {
    /// Category identifier the App shell registers for reminder actions.
    public nonisolated static let categoryIdentifier = "SCHEDULE_REMINDER"

    private let center: UNUserNotificationCenter

    public init(center: UNUserNotificationCenter = .current()) {
        self.center = center
    }

    /// Asks for alert, sound and badge permission.
    ///
    /// The App shell calls this when the user enables reminders or saves an
    /// event with reminders; it is not called at app launch.
    public func requestAuthorization() async -> Bool {
        (try? await center.requestAuthorization(options: [.alert, .sound, .badge])) ?? false
    }

    public func authorizationStatus() async -> UNAuthorizationStatus {
        await center.notificationSettings().authorizationStatus
    }

    /// Rebuilds the rolling plan and reconciles the system's pending requests
    /// for `owner`. Requests belonging to other owners are left untouched.
    public func reschedule(
        events: [Event],
        owner: String,
        now: Date = Date(),
        capacity: Int = 60
    ) async -> NotificationScheduleResult {
        let plan = NotificationPlanner.plan(
            events: events,
            owner: owner,
            now: now,
            capacity: capacity
        )
        let prefix = "\(owner)/"
        let plannedKeys = Set(plan.items.map(\.key))

        let pendingBefore = await center.pendingNotificationRequests()
        let staleIdentifiers = pendingBefore
            .map(\.identifier)
            .filter { $0.hasPrefix(prefix) && !plannedKeys.contains($0) }
        if !staleIdentifiers.isEmpty {
            center.removePendingNotificationRequests(withIdentifiers: staleIdentifiers)
        }

        for item in plan.items {
            let request = makeRequest(for: item, owner: owner)
            try? await center.add(request)
        }

        let pendingAfter = await center.pendingNotificationRequests()
        let identifiers = pendingAfter.map(\.identifier).sorted()
        return NotificationScheduleResult(
            plan: plan,
            pendingIdentifiers: identifiers,
            pendingCount: identifiers.count
        )
    }

    public func pendingIdentifiers() async -> [String] {
        await center.pendingNotificationRequests().map(\.identifier).sorted()
    }

    /// Removes every pending request owned by `owner`.
    public func cancel(owner: String) async {
        let prefix = "\(owner)/"
        let pending = await center.pendingNotificationRequests()
        let identifiers = pending.map(\.identifier).filter { $0.hasPrefix(prefix) }
        if !identifiers.isEmpty {
            center.removePendingNotificationRequests(withIdentifiers: identifiers)
        }
    }

    public func cancelAll() async {
        center.removeAllPendingNotificationRequests()
    }

    private func makeRequest(for item: ReminderPlanItem, owner: String) -> UNNotificationRequest {
        let content = UNMutableNotificationContent()
        content.title = item.title
        content.body = "日程即将开始"
        content.sound = .default
        content.userInfo = [
            "event_id": item.eventID,
            "occurrence_day": item.occurrenceDay ?? "",
        ]
        content.threadIdentifier = "schedule-\(owner)"
        content.categoryIdentifier = Self.categoryIdentifier

        let components = Calendar.current.dateComponents(
            [.year, .month, .day, .hour, .minute, .second],
            from: item.trigger
        )
        let trigger = UNCalendarNotificationTrigger(dateMatching: components, repeats: false)
        return UNNotificationRequest(identifier: item.key, content: content, trigger: trigger)
    }
}
