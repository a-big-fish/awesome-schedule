import Foundation
import AwesomeScheduleCore

@MainActor
extension AppModel {
    // MARK: - Outbox

    /// Replays the queue in order. A failed operation blocks everything behind
    /// it, matching the server's dependency rules (PRD §8.2).
    public func processOutbox() async {
        guard isSignedIn, let owner = userId else { return }
        guard !sessionExpired else { return }
        guard isOnline else {
            syncState = .offline
            return
        }
        guard !isProcessingOutbox else { return }
        isProcessingOutbox = true
        pendingConflict = nil
        defer { isProcessingOutbox = false }

        var outbox: Outbox
        do {
            outbox = try outboxStore.load(owner: owner)
        } catch {
            lastSyncError = AppCopy.saveFailed
            return
        }

        while let operation = outbox.next() {
            if let next = operation.nextAttempt, next > Date() { break }
            do {
                let receipt = try await api.calendarSync(
                    operationID: operation.id,
                    body: operation.command
                )
                try outbox.acknowledge(operationID: operation.id, receipt: receipt)
                try persistence.applyReceipt(owner: owner, receipt: receipt)
                try outboxStore.remove(owner: owner, id: operation.id)
                refreshProjection(owner: owner)
                await scheduleNotifications()
                outbox = try outboxStore.load(owner: owner)
            } catch let error as APIError {
                let keepGoing = await handleOutboxFailure(error, operation: operation, owner: owner)
                if !keepGoing { break }
                outbox = (try? outboxStore.load(owner: owner)) ?? outbox
            } catch {
                lastSyncError = AppCopy.saveFailed
                break
            }
        }
        if syncState == .syncing { syncState = .idle }
    }

    /// Returns true when the same operation should be retried immediately.
    private func handleOutboxFailure(
        _ error: APIError,
        operation: OutboxOperation,
        owner: String
    ) async -> Bool {
        lastErrorCode = error.errorCode
        switch error {
        case .conflict(let titles):
            let action = operation.command["action"]?.stringValue ?? ""
            let message = AppCopy.conflictMessage(titles)
            if action == "edit" {
                var outbox = (try? outboxStore.load(owner: owner)) ?? Outbox()
                if outbox.retryOverlappingEdit(
                    operationID: operation.id,
                    status: 409,
                    titles: titles
                ), let updated = outbox.operations.first(where: { $0.id == operation.id }) {
                    do {
                        try outboxStore.update(owner: owner, operation: updated)
                        return true
                    } catch {
                        // Fall through and mark the operation failed.
                    }
                }
                markFailed(operationID: operation.id, status: 409, message: message, owner: owner)
                lastSyncError = message
                syncState = .failed(message)
                return false
            }
            lastSyncError = message
            if action == "create" {
                // A create conflict is never retried automatically; the UI asks
                // the user to confirm the overlap first.
                pendingConflict = (operation.id, titles)
                toast = ToastMessage(text: message, style: .error)
                syncState = .failed(message)
                return false
            }
            markFailed(operationID: operation.id, status: 409, message: message, owner: owner)
            syncState = .failed(message)
            return false
        case .editConflict:
            markFailed(operationID: operation.id, status: 412, message: AppCopy.editConflict, owner: owner)
            lastSyncError = AppCopy.editConflict
            syncState = .failed(AppCopy.editConflict)
            return false
        case .unauthorized:
            sessionExpired = true
            syncState = .sessionExpired
            return false
        case .rateLimited(let retryAfter):
            let delay = retryAfter ?? SyncPolicy.backoff(attempt: operation.attempts + 1)
            scheduleRetry(operation: operation, owner: owner, delay: delay)
            syncState = .failed(AppCopy.rateLimited)
            return false
        case .offline, .timeout, .network:
            scheduleRetry(
                operation: operation,
                owner: owner,
                delay: SyncPolicy.backoff(attempt: operation.attempts + 1)
            )
            syncState = .offline
            return false
        case .server(let status, let message):
            if (500...599).contains(status) {
                scheduleRetry(
                    operation: operation,
                    owner: owner,
                    delay: SyncPolicy.backoff(attempt: operation.attempts + 1)
                )
                syncState = .failed(AppCopy.server)
                return false
            }
            let copy = AppCopy.sanitized(message)
            markFailed(operationID: operation.id, status: status, message: copy, owner: owner)
            lastSyncError = copy
            syncState = .failed(copy)
            return false
        case .forbidden:
            // 403 means the CSRF token is stale; refresh it and stop so the
            // next pass replays the same body.
            await refreshSession()
            return false
        case .cancelled:
            return false
        case .decoding, .invalidResponse:
            markFailed(operationID: operation.id, status: 0, message: AppCopy.decoding, owner: owner)
            lastSyncError = AppCopy.decoding
            syncState = .failed(AppCopy.decoding)
            return false
        }
    }

    private func markFailed(operationID: String, status: Int, message: String, owner: String) {
        guard var outbox = try? outboxStore.load(owner: owner) else { return }
        outbox.fail(operationID: operationID, status: status, message: message)
        for operation in outbox.operations {
            try? outboxStore.update(owner: owner, operation: operation)
        }
        refreshProjection(owner: owner)
    }

    private func scheduleRetry(operation: OutboxOperation, owner: String, delay: TimeInterval) {
        var updated = operation
        updated.attempts += 1
        updated.nextAttempt = Date().addingTimeInterval(delay)
        try? outboxStore.update(owner: owner, operation: updated)
    }

    // MARK: - Live updates

    func startSSE() {
        sseTask?.cancel()
        sseTask = Task { [weak self] in
            await self?.runSSE()
        }
    }

    func stopSSE() {
        sseTask?.cancel()
        sseTask = nil
        lastRevision = nil
    }

    private func runSSE() async {
        while !Task.isCancelled {
            guard isSignedIn, isOnline else {
                try? await Task.sleep(for: .seconds(2))
                continue
            }
            do {
                for try await revision in api.syncEvents() {
                    if Task.isCancelled { return }
                    if revision != lastRevision {
                        lastRevision = revision
                        await refresh()
                    }
                }
            } catch {
                // The feed ended with a transport or HTTP failure; reconnect below.
            }
            if Task.isCancelled { return }
            if let revision = try? await api.syncVersion(), revision != lastRevision {
                lastRevision = revision
                await refresh()
            }
            try? await Task.sleep(for: .seconds(2))
        }
    }

    // MARK: - Notifications

    func scheduleNotifications() async {
        guard isSignedIn, let owner = userId else { return }
        _ = await notifications.reschedule(
            events: events,
            owner: owner,
            capacity: settings.notificationCapacity
        )
    }

    // MARK: - Retry and conflict resolution

    public func retrySync() async {
        guard isSignedIn, let owner = userId else { return }
        if var outbox = try? outboxStore.load(owner: owner) {
            for index in outbox.operations.indices where outbox.operations[index].state != .failed {
                outbox.operations[index].nextAttempt = nil
            }
            for operation in outbox.operations {
                try? outboxStore.update(owner: owner, operation: operation)
            }
        }
        await refresh()
    }

    public func confirmOverlapAndRetry(operationID: String) async {
        guard isSignedIn, let owner = userId else { return }
        guard var outbox = try? outboxStore.load(owner: owner),
              let index = outbox.operations.firstIndex(where: { $0.id == operationID })
        else { return }
        outbox.operations[index].command["confirm_overlap"] = .bool(true)
        outbox.operations[index].nextAttempt = nil
        try? outboxStore.update(owner: owner, operation: outbox.operations[index])
        pendingConflict = nil
        await processOutbox()
    }

    public func discardFailedOperation(operationID: String) async {
        guard isSignedIn, let owner = userId else { return }
        try? outboxStore.remove(owner: owner, id: operationID)
        if pendingConflict?.operationID == operationID { pendingConflict = nil }
        refreshProjection(owner: owner)
        await scheduleNotifications()
    }

    // MARK: - Session

    public func login(identifier: String, password: String) async throws {
        let config = try await api.formConfig()
        try await api.login(identifier: identifier, password: password, csrfToken: config.csrfToken)
        let session = try await api.session()
        api.csrfToken = session.csrfToken
        if let current = userId, current != session.userId {
            // Never merge two accounts' queues; the caller must log out first.
            throw APIError.forbidden
        }
        let cookies = HTTPCookieStorage.shared.cookies(for: api.environment.baseURL) ?? []
        guard let cookie = cookies.first(where: { $0.name == "schedule_session" }) else {
            throw APIError.invalidResponse
        }
        let expiresAt = cookie.expiresDate ?? Date().addingTimeInterval(7 * 86_400)
        try accountStore.saveSession(
            owner: session.userId,
            cookie: cookie.value,
            expiresAt: expiresAt
        )
        isSignedIn = true
        userId = session.userId
        sessionExpired = false
        speech.isSignedIn = true
        displayName = (try? persistence.account(owner: session.userId))?.displayName ?? ""
        settings = (try? persistence.settings(owner: session.userId)) ?? .default
        applySpeechSettings(owner: session.userId)
        await refresh()
        startSSE()
        await checkAppVersion()
    }

    public func logout(force: Bool = false) async -> Bool {
        if pendingCount > 0 && !force { return false }
        stopSSE()
        speech.cancelRecording()
        if let owner = userId {
            await notifications.cancel(owner: owner)
        }
        try? await api.logout(csrfToken: api.csrfToken ?? "")
        if let owner = userId {
            try? accountStore.logout(owner: owner)
        }
        api.clearCookies()
        resetToSignedOut()
        sessionExpired = false
        syncState = .idle
        lastSyncError = nil
        lastErrorCode = nil
        pendingConflict = nil
        toast = nil
        return true
    }

    public func refreshSession() async {
        guard isSignedIn else { return }
        do {
            let session = try await api.session()
            if let owner = userId, session.userId != owner {
                sessionExpired = true
                syncState = .sessionExpired
                return
            }
            sessionExpired = false
        } catch let error as APIError {
            if error == .unauthorized {
                sessionExpired = true
                syncState = .sessionExpired
            }
        } catch {}
    }
}
