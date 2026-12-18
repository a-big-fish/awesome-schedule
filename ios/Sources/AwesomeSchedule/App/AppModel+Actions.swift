import Foundation
import UIKit
import AwesomeScheduleCore

@MainActor
extension AppModel {
    // MARK: - Saving

    public func saveDraft(_ draft: EventDraft, existing: Event?) async -> SaveOutcome {
        guard let start = draft.startAt, let end = draft.endAt else {
            return .failed(message: AppCopy.missingTime)
        }
        let input = EventEditorInput(
            title: draft.title,
            eventType: draft.eventType,
            startAt: start,
            endAt: end,
            timezone: draft.timezone,
            allDay: draft.allDay,
            workdayOnly: draft.workdayOnly,
            skipWeekends: draft.skipWeekends,
            locationText: draft.locationText,
            locationUrl: draft.locationUrl,
            note: draft.note,
            position: draft.position,
            priority: draft.priority,
            reminderOffsetsMinutes: draft.reminderOffsetsMinutes,
            referenceLinks: draft.referenceLinks,
            repeatWeekdays: draft.repeatWeekdays
        )
        if let existing { return await updateEvent(existing, input: input) }
        return await createEvent(input)
    }

    public func saveVoiceDraft(_ draft: EventDraft) async -> SaveOutcome {
        await saveDraft(draft, existing: nil)
    }

    public func createEvent(_ input: EventEditorInput) async -> SaveOutcome {
        guard isSignedIn, let owner = userId else {
            return .failed(message: AppCopy.loginRequired)
        }
        let operationID = UUID().uuidString.lowercased()
        let eventID = UUID5.calendarEventID(owner: owner, operationID: operationID)
            .uuidString.lowercased()
        let command = CalendarSyncCommand(
            action: .create,
            eventId: eventID,
            event: CalendarEventInput.from(input)
        )
        return await enqueue(operationID: operationID, command: command, eventID: eventID, owner: owner)
    }

    public func updateEvent(_ event: Event, input: EventEditorInput) async -> SaveOutcome {
        guard isSignedIn, let owner = userId else {
            return .failed(message: AppCopy.loginRequired)
        }
        let parentID = event.parentID
        let operationID = UUID().uuidString.lowercased()
        var newInput = CalendarEventInput.from(input)
        // Clearing an optional field must be explicit: the server keeps the old
        // value when the key is omitted (PRD §8.2).
        if input.note == nil, event.note != nil { newInput.fields["note"] = .null }
        if input.locationText == nil, event.locationText != nil {
            newInput.fields["location_text"] = .null
        }
        if input.locationUrl == nil, event.locationUrl != nil {
            newInput.fields["location_url"] = .null
        }
        if input.position == nil, event.position != nil {
            newInput.fields["position"] = .null
        }
        let command = CalendarSyncCommand(
            action: .edit,
            eventId: parentID,
            event: newInput,
            baseEvent: CalendarEventInput.from(event)
        )
        return await enqueue(operationID: operationID, command: command, eventID: parentID, owner: owner)
    }

    public func deleteEvent(_ event: Event) async {
        guard isSignedIn, let owner = userId else { return }
        let parentID = event.parentID
        let operationID = UUID().uuidString.lowercased()
        let command = CalendarSyncCommand(action: .delete, eventId: parentID)
        _ = await enqueue(operationID: operationID, command: command, eventID: parentID, owner: owner)
    }

    public func setCompleted(_ event: Event, completed: Bool, note: String?) async {
        guard isSignedIn, let owner = userId else { return }
        let parentID = event.parentID
        let operationID = UUID().uuidString.lowercased()
        let command = CalendarSyncCommand(
            action: .completion,
            eventId: parentID,
            occurrenceDay: event.occurrenceDay,
            completed: completed,
            completionNote: completed ? note : nil
        )
        _ = await enqueue(operationID: operationID, command: command, eventID: parentID, owner: owner)
    }

    public func setPriority(_ event: Event, priority: Int) async {
        guard isSignedIn, let owner = userId else { return }
        let parentID = event.parentID
        let operationID = UUID().uuidString.lowercased()
        let command = CalendarSyncCommand(
            action: .priority,
            eventId: parentID,
            priority: priority,
            priorityScale: 20
        )
        _ = await enqueue(operationID: operationID, command: command, eventID: parentID, owner: owner)
    }

    // MARK: - Queue

    private func enqueue(
        operationID: String,
        command: CalendarSyncCommand,
        eventID: String,
        owner: String
    ) async -> SaveOutcome {
        let operation = OutboxOperation(
            id: operationID,
            kind: "events",
            command: command.encode(),
            createdAt: Date()
        )
        do {
            try outboxStore.enqueue(owner: owner, operation: operation)
        } catch {
            let message = (error as? OutboxError) == .full ? AppCopy.outboxFull : AppCopy.saveFailed
            toast = ToastMessage(text: message, style: .error)
            return .failed(message: message)
        }
        refreshProjection(owner: owner)
        await scheduleNotifications()
        if isOnline { await processOutbox() }
        return outcome(for: operationID, eventID: eventID, owner: owner)
    }

    private func outcome(for operationID: String, eventID: String, owner: String) -> SaveOutcome {
        guard let outbox = try? outboxStore.load(owner: owner),
              let operation = outbox.operations.first(where: { $0.id == operationID })
        else { return .saved(eventID: eventID) }
        if let conflict = pendingConflict, conflict.operationID == operationID {
            return .conflict(titles: conflict.titles, operationID: operationID)
        }
        if operation.state == .failed {
            return .failed(message: operation.error ?? AppCopy.saveFailed)
        }
        return .queued(eventID: eventID)
    }

    // MARK: - Parsing

    public func parseText(_ text: String, voice: Bool) async -> ParseOutcome {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return .failed(message: AppCopy.emptyText) }
        guard trimmed.count <= 500 else { return .failed(message: AppCopy.textTooLong) }
        let local = localParse(trimmed)
        guard settings.cloudParserEnabled, settings.hasAcceptedCloudParser,
              isOnline, isSignedIn
        else { return local }
        do {
            let request = EventInterpretRequest(
                text: trimmed,
                timezone: "Asia/Shanghai",
                now: Date(),
                workdayStart: settings.workdayStart,
                workdayEnd: settings.workdayEnd,
                customLocations: settings.customLocations
            )
            let response = try await api.interpret(request, rulesOnly: false, voice: voice)
            return .parsed(
                response.draft,
                engine: response.engine,
                fallbackReason: response.fallbackReason
            )
        } catch {
            if case .parsed(let draft, _, _) = local {
                return .parsed(draft, engine: "local_rules", fallbackReason: AppCopy.cloudParserFallback)
            }
            return local
        }
    }

    private func localParse(_ text: String) -> ParseOutcome {
        let config = ParserConfig(
            defaultDuration: 3600,
            clockPolicy: .strict,
            workdayStart: TimeOfDay.parse(settings.workdayStart) ?? TimeOfDay(hour: 8, minute: 0),
            workdayEnd: TimeOfDay.parse(settings.workdayEnd) ?? TimeOfDay(hour: 18, minute: 0)
        )
        let result = ScheduleParser.parse(
            text: text,
            referenceTime: Date(),
            timezone: "Asia/Shanghai",
            customLocations: settings.customLocations,
            config: config
        )
        guard result.status == .success, let data = result.data else {
            return .needsInput(result)
        }
        let draft = EventDraft(
            title: data.title,
            eventType: "personal",
            startAt: data.startTime,
            endAt: data.endTime,
            dateOnly: data.allDay,
            allDay: data.allDay,
            timezone: "Asia/Shanghai",
            workdayOnly: true,
            skipWeekends: false,
            locationText: data.location,
            locationUrl: nil,
            position: nil,
            note: nil,
            priority: settings.defaultPriority,
            reminderOffsetsMinutes: settings.reminderOffsetsMinutes,
            repeatWeekdays: [],
            referenceLinks: [],
            sourceText: text,
            confidence: 1.0,
            assumptions: result.warnings.map(\.message),
            missingFields: result.errors.map(\.message),
            warnings: result.warnings.map(\.message)
        )
        return .parsed(draft, engine: "local_rules", fallbackReason: nil)
    }

    // MARK: - Settings and keys

    public func updateSettings(_ transform: (inout AppSettings) -> Void) async {
        var updated = settings
        transform(&updated)
        settings = updated
        if isSignedIn, let owner = userId {
            try? persistence.saveSettings(owner: owner, settings: updated)
        }
        applySpeechSettings(owner: userId)
        await scheduleNotifications()
    }

    public func savePersonalKey(_ key: String) async throws {
        let trimmed = key.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { throw AppModelError.emptyPersonalKey }
        guard let owner = userId else { throw AppModelError.notSignedIn }
        try accountStore.savePersonalKey(owner: owner, key: trimmed)
        speech.settings.personalKeyConfigured = true
    }

    public func deletePersonalKey() async {
        guard let owner = userId else { return }
        try? accountStore.deletePersonalKey(owner: owner)
        speech.settings.personalKeyConfigured = false
        speech.settings.personalASREnabled = false
        settings.personalASREnabled = false
        try? persistence.saveSettings(owner: owner, settings: settings)
    }

    // MARK: - Diagnostics and version

    public func exportDiagnostics() async -> URL? {
        let manager = FileManager.default
        let folder = manager.temporaryDirectory
            .appendingPathComponent("diagnostics-\(UUID().uuidString)", isDirectory: true)
        do {
            try manager.createDirectory(at: folder, withIntermediateDirectories: true)
            let jsonURL = folder.appendingPathComponent("diagnostics.json")
            try JSONEncoder().encode(diagnosticsPayload()).write(to: jsonURL, options: [.atomic])
            if let zip = zipDirectory(folder) {
                try? manager.removeItem(at: folder)
                return zip
            }
            return jsonURL
        } catch {
            return nil
        }
    }

    public func checkAppVersion() async {
        guard isOnline else { return }
        do {
            let info = try await api.appVersion()
            appVersion = info
            versionCheckUnavailable = false
            if let data = try? JSONEncoder().encode(info) {
                defaults.set(data, forKey: Self.cachedVersionKey)
            }
        } catch let error as APIError {
            if case .server(let status, _) = error, status == 404 {
                versionCheckUnavailable = true
            }
        } catch {}
    }

    /// Redacted diagnostics: no account, event content, keys, cookies or tokens.
    private func diagnosticsPayload() -> [String: JSONValue] {
        [
            "app_version": .string(AppInfo.versionString),
            "os_version": .string(ProcessInfo.processInfo.operatingSystemVersionString),
            "device_model": .string(UIDevice.current.model),
            "sync_state": .string(syncStateCode),
            "pending_count": .number(Double(pendingCount)),
            "last_error_code": .string(lastErrorCode ?? "none"),
            "signed_in": .bool(isSignedIn),
            "session_expired": .bool(sessionExpired),
            "cloud_asr_enabled": .bool(settings.cloudASREnabled),
            "cloud_parser_enabled": .bool(settings.cloudParserEnabled),
            "personal_asr_enabled": .bool(settings.personalASREnabled),
            "personal_key_configured": .bool(speech.settings.personalKeyConfigured),
            "notification_capacity": .number(Double(settings.notificationCapacity)),
        ]
    }

    private var syncStateCode: String {
        switch syncState {
        case .idle: return "idle"
        case .syncing: return "syncing"
        case .offline: return "offline"
        case .failed: return "failed"
        case .sessionExpired: return "session_expired"
        }
    }

    private func zipDirectory(_ directory: URL) -> URL? {
        var coordinatorError: NSError?
        var result: URL?
        let destination = directory.deletingLastPathComponent()
            .appendingPathComponent("diagnostics-\(UUID().uuidString).zip")
        NSFileCoordinator().coordinate(
            readingItemAt: directory,
            options: [.forUploading],
            error: &coordinatorError
        ) { zipURL in
            do {
                try FileManager.default.copyItem(at: zipURL, to: destination)
                result = destination
            } catch {
                result = nil
            }
        }
        return result
    }
}
