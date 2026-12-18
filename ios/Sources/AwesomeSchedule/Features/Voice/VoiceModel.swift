import Foundation
import Observation
import AwesomeScheduleCore

/// View-local state for one quick-record session: the transcript, the parse
/// phase, the editable draft and the save/conflict state. It never talks to the
/// network itself; `AppModel` owns parsing and saving.
@MainActor
@Observable
final class VoiceModel {
    enum Phase: Equatable {
        case editing
        case parsing
        case previewing
        case saving
        case saved
    }

    enum SaveResult: Equatable {
        case saved
        case queued
        case conflict
        case failed
    }

    /// Marker Android uses to merge the transcript into the ordinary note once.
    static let voiceNoteMarker = "[语音识别结果]"

    // MARK: - Transcript

    var text: String = ""
    var engine: SpeechEngine?
    var fallbackReason: String?
    var isRecording = false

    // MARK: - Parse and preview

    var draft: EventDraft?
    var phase: Phase = .editing
    var errorMessage: String?
    var assumptions: [String] = []
    var missingFields: [String] = []
    var warnings: [String] = []
    var parseEngine: String?

    // MARK: - Save

    var isShowingConflict = false
    var conflictTitles: [String] = []
    var conflictOperationID: String?
    var isShowingLoginPrompt = false

    // MARK: - Bar presentation

    var isPresentingQuickRecord = false
    var pendingText: String?
    var pendingEngine: SpeechEngine?

    @ObservationIgnored private var parsedText = ""
    @ObservationIgnored private var hasMergedVoiceNote = false
    @ObservationIgnored private var hasConfigured = false

    // MARK: - Setup

    func configure(initialText: String?, initialEngine: SpeechEngine?) {
        guard !hasConfigured else { return }
        hasConfigured = true
        if let initialText { text = initialText }
        engine = initialEngine
    }

    func reset() {
        text = ""
        engine = nil
        fallbackReason = nil
        isRecording = false
        draft = nil
        phase = .editing
        errorMessage = nil
        assumptions = []
        missingFields = []
        warnings = []
        parseEngine = nil
        isShowingConflict = false
        conflictTitles = []
        conflictOperationID = nil
        isShowingLoginPrompt = false
        parsedText = ""
        hasMergedVoiceNote = false
    }

    // MARK: - Recording

    func startRecording(using app: AppModel) async {
        errorMessage = nil
        do {
            try await app.speech.startRecording()
            isRecording = true
        } catch {
            isRecording = false
            errorMessage = VoiceCopy.microphoneUnavailable
        }
    }

    func stopRecording(using app: AppModel) async {
        isRecording = false
        if let result = await app.speech.stopRecording() {
            applyTranscript(result)
        } else if case .failed(let message) = app.speech.state {
            errorMessage = message
        }
    }

    func applyTranscript(_ result: SpeechResult) {
        text = result.text
        engine = result.engine
        fallbackReason = result.fallbackReason
        draft = nil
        phase = .editing
        errorMessage = nil
        assumptions = []
        missingFields = []
        warnings = []
        parseEngine = nil
        parsedText = ""
        hasMergedVoiceNote = false
    }

    // MARK: - Parse

    func parse(using app: AppModel) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            errorMessage = VoiceCopy.emptyText
            phase = .editing
            return
        }
        phase = .parsing
        errorMessage = nil
        parsedText = trimmed
        let outcome = await app.parseText(trimmed, voice: true)
        apply(outcome)
    }

    private func apply(_ outcome: ParseOutcome) {
        switch outcome {
        case .parsed(let draft, let engine, let fallbackReason):
            self.draft = draft
            self.parseEngine = engine
            self.fallbackReason = fallbackReason
            self.assumptions = draft.assumptions
            self.missingFields = draft.missingFields
            self.warnings = draft.warnings
            self.errorMessage = nil
            self.phase = .previewing
            mergeVoiceNoteIfNeeded()
        case .needsInput(let result):
            self.draft = nil
            self.assumptions = []
            self.missingFields = result.errors.map(\.message)
            self.warnings = result.warnings.map(\.message)
            self.errorMessage = result.errors.first?.message ?? VoiceCopy.needsInput
            self.phase = .editing
        case .failed(let message):
            self.errorMessage = message
            self.phase = .editing
        }
    }

    func returnToEditing() {
        phase = .editing
        errorMessage = nil
    }

    // MARK: - Voice note merge

    /// Appends `[语音识别结果] <transcript>` to the ordinary note exactly once.
    /// An existing note is never overwritten and a note that already carries the
    /// marker is left alone, so the user can delete the merged line.
    func mergeVoiceNoteIfNeeded() {
        guard !hasMergedVoiceNote, var draft else { return }
        let transcript = parsedText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !transcript.isEmpty else { return }
        hasMergedVoiceNote = true
        if let note = draft.note, note.contains(Self.voiceNoteMarker) { return }
        let entry = "\(Self.voiceNoteMarker) \(transcript)"
        if let note = draft.note, !note.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            draft.note = "\(note)\n\(entry)"
        } else {
            draft.note = entry
        }
        self.draft = draft
    }

    // MARK: - Save

    func save(using app: AppModel) async -> SaveResult {
        mergeVoiceNoteIfNeeded()
        guard let draft else {
            errorMessage = VoiceCopy.emptyDraft
            return .failed
        }
        phase = .saving
        errorMessage = nil
        let outcome = await app.saveVoiceDraft(draft)
        switch outcome {
        case .saved:
            phase = .saved
            return .saved
        case .queued:
            phase = .saved
            return .queued
        case .conflict(let titles, let operationID):
            conflictTitles = titles
            conflictOperationID = operationID
            isShowingConflict = true
            phase = .previewing
            return .conflict
        case .failed(let message):
            errorMessage = message
            if message == AppCopy.loginRequired || message.contains("登录") {
                isShowingLoginPrompt = true
            }
            phase = .previewing
            return .failed
        }
    }

    func clearConflict() {
        isShowingConflict = false
        conflictTitles = []
        conflictOperationID = nil
    }
}
