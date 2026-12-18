import Foundation
import AwesomeScheduleCore

/// The outcome of one transcription attempt, including the engine that
/// actually produced the text and why a fallback happened, if any.
public struct SpeechResult: Equatable, Sendable {
    public let text: String
    public let engine: SpeechEngine
    public let fallbackReason: String?

    public init(text: String, engine: SpeechEngine, fallbackReason: String? = nil) {
        self.text = text
        self.engine = engine
        self.fallbackReason = fallbackReason
    }
}

/// The outcome of a server-side transcription request. `engine` is the
/// provider name reported by the server, not a local routing decision.
public struct SpeechServerResult: Equatable, Sendable {
    public let text: String
    public let engine: String

    public init(text: String, engine: String) {
        self.text = text
        self.engine = engine
    }
}

/// A server transcription transport. Implementations must not log audio or
/// transcripts and must not forward application credentials to third parties.
public protocol SpeechServerTranscribing: Sendable {
    func transcribe(pcm: Data, engine: SpeechEngine) async throws -> SpeechServerResult
}

/// Errors surfaced by the speech pipeline. `failed` carries a short,
/// non-sensitive reason suitable for display.
public enum SpeechError: Error, Equatable, Sendable {
    case permissionDenied
    case tooShort
    case tooLong
    case noAudio
    case localUnavailable
    case localModelMissing
    case serverUnavailable
    case personalKeyMissing
    case cancelled
    case failed(String)
}

/// The observable state of the speech capture flow. The coordinator owns one
/// active request at a time; late callbacks must not overwrite `ready`.
public enum SpeechCoordinatorState: Equatable, Sendable {
    case idle
    case recording(elapsed: TimeInterval, level: Float)
    case transcribing(engine: SpeechEngine)
    case ready(text: String, engine: SpeechEngine)
    case failed(message: String)
}
