import Foundation
import Observation
import AwesomeScheduleCore

/// Drives one voice capture: permission, recording, routing, transcription and
/// the single local retry. Every asynchronous step is guarded by a generation
/// token, so a cancelled, reset or superseded request can never publish a late
/// result or overwrite the user's proofreading (PRD §3.2).
@MainActor
@Observable
public final class SpeechCoordinator {
    public var state: SpeechCoordinatorState = .idle
    public var settings: SpeechSettings = SpeechSettings()
    public var serverTranscriber: (any SpeechServerTranscribing)?
    public var personalKeyProvider: (@Sendable () async -> String?)?
    public var onPersonalCooldown: ((Date) -> Void)?
    public var isSignedIn: Bool = false
    public var isOnline: Bool = true

    private let recorder: AudioRecorder
    private let localRecognizer: LocalSpeechRecognizer
    @ObservationIgnored private var generation = 0
    @ObservationIgnored private var isRecordingSession = false
    @ObservationIgnored private var tickTask: Task<Void, Never>?

    private static let maxPCMBytes = 1_920_000
    private static let minDuration: TimeInterval = 0.2
    private static let cloudFallbackReason = "云端语音不可用，已改用本机转写"
    private static let failureMessage = "转写失败，请重录或直接输入文字"

    public init(
        recorder: AudioRecorder = AudioRecorder(),
        localRecognizer: LocalSpeechRecognizer = LocalSpeechRecognizer()
    ) {
        self.recorder = recorder
        self.localRecognizer = localRecognizer
    }

    // MARK: - Recording

    public func startRecording() async throws {
        if isRecordingSession || recorder.isRecording {
            recorder.cancel()
        }
        stopTicking()
        isRecordingSession = false
        generation += 1
        let token = generation

        let granted = await recorder.requestPermission()
        guard token == generation else { return }
        guard granted else { throw SpeechError.permissionDenied }

        recorder.onAutoStop = { [weak self] in
            Task { @MainActor in await self?.handleAutoStop() }
        }
        recorder.onInterruption = { [weak self] in
            Task { @MainActor in self?.handleInterruption() }
        }

        do {
            try recorder.start()
        } catch {
            state = .failed(message: "无法开始录音，请重试")
            throw error
        }
        guard token == generation else {
            recorder.cancel()
            return
        }
        isRecordingSession = true
        state = .recording(elapsed: 0, level: 0)
        startTicking()
    }

    public func stopRecording() async -> SpeechResult? {
        stopTicking()
        isRecordingSession = false
        let duration = recorder.elapsed
        let data = recorder.stop()
        let pcm = data ?? Data()

        if duration < Self.minDuration {
            state = .failed(message: "录音太短，请重录")
            return nil
        }
        if pcm.isEmpty {
            state = .failed(message: "没有录到声音，请重试")
            return nil
        }
        let context = SpeechContext(
            signedIn: isSignedIn, online: isOnline, duration: duration, now: Date()
        )
        return await transcribe(pcm: pcm, duration: duration, context: context)
    }

    public func cancelRecording() {
        generation += 1
        stopTicking()
        isRecordingSession = false
        recorder.cancel()
        state = .idle
    }

    public func reset() {
        cancelRecording()
    }

    public func handleInterruption() {
        generation += 1
        stopTicking()
        isRecordingSession = false
        recorder.cancel()
        state = .failed(message: "录音已中断，请重试")
    }

    // MARK: - Transcription

    public func transcribe(pcm: Data, duration: TimeInterval, context: SpeechContext) async -> SpeechResult? {
        generation += 1
        let token = generation

        if pcm.count > Self.maxPCMBytes {
            state = .failed(message: "录音太长，请控制在 60 秒以内")
            return nil
        }
        if duration < Self.minDuration {
            state = .failed(message: "录音太短，请重录")
            return nil
        }

        let engine = SpeechRouting.route(settings: settings, context: context)
        state = .transcribing(engine: engine)

        switch engine {
        case .local:
            return await runLocal(pcm: pcm, token: token, fallbackReason: nil)

        case .baidu:
            let text = await baiduText(pcm: pcm)
            guard token == generation else { return nil }
            if let text {
                state = .ready(text: text, engine: .baidu)
                return SpeechResult(text: text, engine: .baidu, fallbackReason: nil)
            }
            return await runFallback(pcm: pcm, token: token, from: engine, context: context)

        case .personal:
            let key = await personalKeyProvider?()
            guard token == generation else { return nil }
            if let key, !key.isEmpty {
                let text = await personalText(pcm: pcm, apiKey: key)
                guard token == generation else { return nil }
                if let text {
                    state = .ready(text: text, engine: .personal)
                    return SpeechResult(text: text, engine: .personal, fallbackReason: nil)
                }
                onPersonalCooldown?(SpeechRouting.personalCooldown(until: Date()))
            }
            return await runFallback(pcm: pcm, token: token, from: engine, context: context)
        }
    }

    // MARK: - Engines

    private func baiduText(pcm: Data) async -> String? {
        guard let serverTranscriber else { return nil }
        do {
            let result = try await serverTranscriber.transcribe(pcm: pcm, engine: .baidu)
            return Self.cleaned(result.text)
        } catch {
            return nil
        }
    }

    private func personalText(pcm: Data, apiKey: String) async -> String? {
        do {
            let text = try await PersonalGLMTranscriber().transcribe(pcm: pcm, apiKey: apiKey)
            return Self.cleaned(text)
        } catch {
            return nil
        }
    }

    /// Retries the same audio locally once. A cloud failure never switches to
    /// the other cloud provider (PRD §3.2).
    private func runFallback(
        pcm: Data, token: Int, from engine: SpeechEngine, context: SpeechContext
    ) async -> SpeechResult? {
        guard token == generation else { return nil }
        let fallback = SpeechRouting.fallback(from: engine, settings: settings, context: context)
        guard fallback == .local else {
            state = .failed(message: Self.failureMessage)
            return nil
        }
        return await runLocal(pcm: pcm, token: token, fallbackReason: Self.cloudFallbackReason)
    }

    private func runLocal(pcm: Data, token: Int, fallbackReason: String?) async -> SpeechResult? {
        state = .transcribing(engine: .local)
        do {
            let text = try await localRecognizer.transcribe(pcm: pcm)
            guard token == generation else { return nil }
            guard let text = Self.cleaned(text) else {
                state = .failed(message: Self.failureMessage)
                return nil
            }
            state = .ready(text: text, engine: .local)
            return SpeechResult(text: text, engine: .local, fallbackReason: fallbackReason)
        } catch {
            guard token == generation else { return nil }
            state = .failed(message: Self.failureMessage)
            return nil
        }
    }

    private static func cleaned(_ text: String) -> String? {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? nil : trimmed
    }

    // MARK: - Recorder callbacks

    private func handleAutoStop() async {
        guard isRecordingSession else { return }
        _ = await stopRecording()
    }

    /// Mirrors the recorder's elapsed time and level into `state` while a
    /// session is active, so the UI can render the timer and waveform.
    private func startTicking() {
        tickTask?.cancel()
        tickTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .milliseconds(100))
                guard let self, self.isRecordingSession else { return }
                self.state = .recording(elapsed: self.recorder.elapsed, level: self.recorder.level)
            }
        }
    }

    private func stopTicking() {
        tickTask?.cancel()
        tickTask = nil
    }
}
