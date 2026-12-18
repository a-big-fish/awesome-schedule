import Foundation
import Observation
import SwiftUI
import AwesomeScheduleCore

/// The app's single source of truth: session, snapshot, outbox and UI state.
///
/// Every mutation happens on the main actor. The model never logs event
/// content, credentials, cookies or tokens.
@MainActor
@Observable
public final class AppModel {
    public let api: APIClient
    public let persistence: PersistenceController
    public let accountStore: AccountStore
    public let outboxStore: OutboxStore
    public let speech: SpeechCoordinator
    public let notifications: NotificationScheduler

    public internal(set) var isSignedIn: Bool = false
    public internal(set) var userId: String?
    public internal(set) var displayName: String = ""
    public internal(set) var isOnline: Bool = true
    public internal(set) var sessionExpired: Bool = false
    public internal(set) var syncState: SyncState = .idle
    public internal(set) var lastSyncError: String?
    public internal(set) var pendingCount: Int = 0
    public internal(set) var toast: ToastMessage?
    public internal(set) var events: [Event] = []
    public internal(set) var confirmedEvents: [Event] = []
    public internal(set) var profile: Profile?
    public internal(set) var settings: AppSettings = .default
    public internal(set) var selectedDay: Date = Date()
    public internal(set) var appVersion: AppVersionInfo?
    public internal(set) var versionCheckUnavailable: Bool = false
    public internal(set) var pendingRoute: AppRoute?
    public internal(set) var isBootstrapped: Bool = false

    @ObservationIgnored var sseTask: Task<Void, Never>?
    @ObservationIgnored var lastRevision: String?
    @ObservationIgnored var isRefreshing = false
    @ObservationIgnored var isProcessingOutbox = false
    @ObservationIgnored var pendingConflict: (operationID: String, titles: [String])?
    @ObservationIgnored var lastErrorCode: String?
    let defaults: UserDefaults = .standard

    static let cachedVersionKey = "cached_app_version"

    public init(dependencies: Dependencies) {
        self.api = dependencies.api
        self.persistence = dependencies.persistence
        self.accountStore = dependencies.accountStore
        self.outboxStore = dependencies.outboxStore
        self.speech = dependencies.speech
        self.notifications = dependencies.notifications
        wireSpeech()
        wireRouter()
    }

    // MARK: - Wiring

    private func wireSpeech() {
        speech.personalKeyProvider = { [weak self] in
            guard let self else { return nil }
            return await self.personalKey()
        }
        speech.onPersonalCooldown = { [weak self] until in
            guard let self else { return }
            self.speech.settings.personalCooldownUntil = until
            self.persistCooldown(until)
        }
    }

    private func wireRouter() {
        AppRouter.shared.onNotification = { [weak self] eventID, day in
            Task { @MainActor in
                self?.handleNotificationResponse(eventID: eventID, occurrenceDay: day)
            }
        }
    }

    // MARK: - Lifecycle

    public func bootstrap() async {
        if ProcessInfo.processInfo.arguments.contains("-ui-testing") {
            isBootstrapped = true
            return
        }
        // A missing sandbox install ID means a fresh install or reinstall; the
        // store clears residual Keychain credentials before restoring a session.
        _ = accountStore.installID()
        loadCachedVersion()
        do {
            if let session = try accountStore.restoreSession() {
                await restore(owner: session.owner)
            } else {
                resetToSignedOut()
            }
        } catch {
            resetToSignedOut()
        }
        isBootstrapped = true
    }

    private func restore(owner: String) async {
        isSignedIn = true
        userId = owner
        displayName = (try? persistence.account(owner: owner))?.displayName ?? ""
        settings = (try? persistence.settings(owner: owner)) ?? .default
        profile = try? persistence.profile(owner: owner)
        confirmedEvents = (try? persistence.events(owner: owner)) ?? []
        events = (try? outboxStore.project(owner: owner)) ?? confirmedEvents
        pendingCount = (try? outboxStore.load(owner: owner))?.operations.count ?? 0
        speech.isSignedIn = true
        speech.isOnline = isOnline
        applySpeechSettings(owner: owner)
        if isOnline {
            _ = try? await api.session()
        }
        startSSE()
        await refresh()
        await scheduleNotifications()
        await checkAppVersion()
    }

    func resetToSignedOut() {
        isSignedIn = false
        userId = nil
        displayName = ""
        settings = .default
        events = []
        confirmedEvents = []
        pendingCount = 0
        profile = nil
        speech.isSignedIn = false
        speech.settings = SpeechSettings()
    }

    // MARK: - Refresh

    public func refresh() async {
        guard isSignedIn, let owner = userId else {
            syncState = .idle
            return
        }
        guard isOnline else {
            syncState = .offline
            return
        }
        guard !isRefreshing else { return }
        isRefreshing = true
        defer { isRefreshing = false }
        syncState = .syncing
        do {
            let etag = try? persistence.etag(owner: owner)
            let result = try await api.snapshot(ifNoneMatch: etag)
            if let snapshot = result.snapshot, !result.notModified {
                try persistence.replaceSnapshot(owner: owner, snapshot: snapshot, etag: result.etag)
                confirmedEvents = try persistence.events(owner: owner)
                if let profile = snapshot.profile {
                    self.profile = profile
                    displayName = profile.displayName
                    settings.workdayStart = profile.workdayStart
                    settings.workdayEnd = profile.workdayEnd
                    try? persistence.saveSettings(owner: owner, settings: settings)
                }
                events = try outboxStore.project(owner: owner)
                pendingCount = try outboxStore.load(owner: owner).operations.count
                await scheduleNotifications()
            }
            syncState = .idle
            sessionExpired = false
            lastSyncError = nil
            lastErrorCode = nil
        } catch let error as APIError {
            handleRefreshError(error)
        } catch {
            syncState = .failed(AppCopy.generic)
            lastSyncError = AppCopy.generic
            lastErrorCode = "persistence"
        }
        await processOutbox()
    }

    private func handleRefreshError(_ error: APIError) {
        lastErrorCode = error.errorCode
        switch error {
        case .unauthorized:
            sessionExpired = true
            syncState = .sessionExpired
        case .offline, .timeout, .network:
            syncState = .offline
        case .cancelled:
            syncState = .idle
        default:
            let message = error.userMessage
            syncState = .failed(message)
            lastSyncError = message
        }
    }

    // MARK: - Scene, links and notifications

    public func handleScenePhase(_ phase: ScenePhase) async {
        switch phase {
        case .active:
            await refresh()
            await scheduleNotifications()
            await checkAppVersion()
        case .background:
            speech.handleInterruption()
        case .inactive:
            break
        @unknown default:
            break
        }
    }

    public func handleOpenURL(_ url: URL) {
        guard url.scheme?.lowercased() == "awesome-schedule" else { return }
        let parts = url.pathComponents.filter { $0 != "/" }
        switch url.host?.lowercased() ?? "" {
        case "event":
            guard let id = parts.first, !id.isEmpty else { return }
            let day = URLComponents(url: url, resolvingAgainstBaseURL: false)?
                .queryItems?.first(where: { $0.name == "day" })?.value
            pendingRoute = .event(id: id, day: day)
        case "day":
            guard let day = parts.first, !day.isEmpty else { return }
            pendingRoute = .day(day)
        default:
            break
        }
    }

    public func handleNotificationResponse(eventID: String, occurrenceDay: String?) {
        pendingRoute = .event(id: eventID, day: occurrenceDay)
    }

    public func clearRoute() {
        pendingRoute = nil
    }

    public func dismissToast() {
        toast = nil
    }

    public func selectDay(_ day: Date) {
        selectedDay = day
    }

    public func jumpToToday() {
        selectedDay = Date()
    }

    /// Mirrors connectivity into the speech router. The shell may also set
    /// `isOnline` directly; this keeps both flags in step.
    public func setOnline(_ online: Bool) {
        isOnline = online
        speech.isOnline = online
        if !online { syncState = .offline }
    }

    // MARK: - Helpers

    func personalKey() -> String? {
        guard let owner = userId else { return nil }
        return (try? accountStore.personalKey(owner: owner)) ?? nil
    }

    func applySpeechSettings(owner: String?) {
        let key = owner.flatMap { (try? accountStore.personalKey(owner: $0)) ?? nil }
        speech.settings = SpeechSettings(
            cloudASREnabled: settings.cloudASREnabled && settings.hasAcceptedCloudASR,
            personalASREnabled: settings.personalASREnabled,
            personalKeyConfigured: key?.isEmpty == false,
            personalCooldownUntil: owner.flatMap { cooldownUntil(owner: $0) }
        )
    }

    func cooldownUntil(owner: String) -> Date? {
        guard let interval = defaults.object(forKey: "personal_cooldown_\(owner)") as? Double else {
            return nil
        }
        let date = Date(timeIntervalSince1970: interval)
        return date > Date() ? date : nil
    }

    func persistCooldown(_ until: Date) {
        guard let owner = userId else { return }
        defaults.set(until.timeIntervalSince1970, forKey: "personal_cooldown_\(owner)")
    }

    func refreshProjection(owner: String) {
        confirmedEvents = (try? persistence.events(owner: owner)) ?? confirmedEvents
        events = (try? outboxStore.project(owner: owner)) ?? confirmedEvents
        pendingCount = (try? outboxStore.load(owner: owner))?.operations.count ?? 0
    }

    private func loadCachedVersion() {
        guard let data = defaults.data(forKey: Self.cachedVersionKey),
              let info = try? JSONDecoder().decode(AppVersionInfo.self, from: data)
        else { return }
        appVersion = info
    }
}
