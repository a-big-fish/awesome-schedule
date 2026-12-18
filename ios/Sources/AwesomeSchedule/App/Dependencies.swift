import Foundation
import AwesomeScheduleCore

/// Bridges `SpeechCoordinator` to the server transcription endpoint.
///
/// The coordinator only knows the `SpeechServerTranscribing` protocol; this
/// adapter keeps the networking types out of SpeechKit.
struct APISpeechTranscriber: SpeechServerTranscribing {
    let api: APIClient

    func transcribe(pcm: Data, engine: SpeechEngine) async throws -> SpeechServerResult {
        let result = try await api.transcribe(pcm: pcm, engine: engine)
        return SpeechServerResult(text: result.text, engine: result.engine)
    }
}

/// The object graph the app shell builds once and hands to `AppModel`.
@MainActor
public final class Dependencies {
    public let api: APIClient
    public let persistence: PersistenceController
    public let keychain: KeychainStore
    public let accountStore: AccountStore
    public let outboxStore: OutboxStore
    public let speech: SpeechCoordinator
    public let notifications: NotificationScheduler

    public init(inMemory: Bool = false) throws {
        let api = APIClient()
        let persistence = try PersistenceController(
            inMemory: inMemory || ProcessInfo.processInfo.arguments.contains("-ui-testing")
        )
        let keychain = KeychainStore()
        let accountStore = AccountStore(keychain: keychain, persistence: persistence)
        let outboxStore = OutboxStore(persistence: persistence)
        let speech = SpeechCoordinator()
        let notifications = NotificationScheduler()
        speech.serverTranscriber = APISpeechTranscriber(api: api)

        self.api = api
        self.persistence = persistence
        self.keychain = keychain
        self.accountStore = accountStore
        self.outboxStore = outboxStore
        self.speech = speech
        self.notifications = notifications
    }

    /// Builds the graph, falling back to an in-memory store when the on-disk
    /// container cannot be opened.
    public static func make() -> Dependencies {
        do {
            return try Dependencies()
        } catch {
            do {
                return try Dependencies(inMemory: true)
            } catch {
                fatalError("Unable to create the in-memory persistence container")
            }
        }
    }
}
