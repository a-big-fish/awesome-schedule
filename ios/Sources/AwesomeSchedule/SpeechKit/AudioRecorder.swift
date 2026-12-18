import AVFoundation
import Foundation
import Observation
import AwesomeScheduleCore

/// Records mono 16 kHz / 16-bit linear PCM for speech capture.
///
/// Owns the audio session and engine for one recording, never logs audio or
/// transcripts, and returns at most 1,920,000 bytes (60 s) from `stop()`.
/// Interruptions and route loss stop the recording and notify the coordinator
/// so it can discard the in-flight audio instead of uploading or saving it.
@MainActor
@Observable
public final class AudioRecorder {
    public var isRecording: Bool = false
    public var elapsed: TimeInterval = 0
    public var level: Float = 0
    public var maxDuration: TimeInterval = 60
    public var onAutoStop: (() -> Void)?
    public var onInterruption: (() -> Void)?

    private let engine = AVAudioEngine()
    private let capture = PCMCapture()
    private var tickTask: Task<Void, Never>?
    private var observers: [NSObjectProtocol] = []
    private var startedAt: Date?
    private var isTapInstalled = false
    private var isSessionActive = false

    public init() {}
    /// Requests microphone access. Not called at init.
    public func requestPermission() async -> Bool {
        if #available(iOS 17.0, *) {
            return await AVAudioApplication.requestRecordPermission()
        }
        return await withCheckedContinuation { continuation in
            AVAudioSession.sharedInstance().requestRecordPermission { granted in
                continuation.resume(returning: granted)
            }
        }
    }
    /// Starts a new recording. Calling it while already recording is a no-op.
    public func start() throws {
        guard !isRecording else { return }
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.record, mode: .measurement, options: [])
        try session.setActive(true)
        isSessionActive = true

        let inputNode = engine.inputNode
        let inputFormat = inputNode.inputFormat(forBus: 0)
        guard inputFormat.sampleRate > 0, inputFormat.channelCount > 0 else {
            teardown()
            throw SpeechError.noAudio
        }
        guard let targetFormat = AVAudioFormat(
            commonFormat: .pcmFormatInt16,
            sampleRate: 16000,
            channels: 1,
            interleaved: true
        ) else {
            teardown()
            throw SpeechError.failed("audio format")
        }
        capture.configure(inputFormat: inputFormat, targetFormat: targetFormat)
        inputNode.installTap(onBus: 0, bufferSize: 1024, format: inputFormat) { [capture] buffer, _ in
            capture.append(buffer)
        }
        isTapInstalled = true
        engine.prepare()
        do {
            try engine.start()
        } catch {
            teardown()
            throw SpeechError.failed("audio engine")
        }
        startedAt = Date()
        elapsed = 0
        level = 0
        isRecording = true
        registerObservers()
        startTicking()
    }
    /// Stops recording and returns the captured PCM, or nil when nothing was
    /// captured. Safe to call after an auto-stop or interruption.
    public func stop() -> Data? {
        teardown()
        elapsed = 0
        level = 0
        return capture.takeData()
    }
    /// Stops recording and discards the captured PCM.
    public func cancel() {
        teardown()
        capture.reset()
        elapsed = 0
        level = 0
    }

    // MARK: - Private

    private func startTicking() {
        tickTask?.cancel()
        tickTask = Task { @MainActor [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .milliseconds(100))
                guard let self, self.isRecording else { return }
                self.tick()
            }
        }
    }
    private func tick() {
        guard isRecording, let startedAt else { return }
        let current = Date().timeIntervalSince(startedAt)
        elapsed = min(current, maxDuration)
        level = capture.currentLevel()
        if current >= maxDuration {
            teardown()
            onAutoStop?()
        }
    }
    private func teardown() {
        tickTask?.cancel()
        tickTask = nil
        if engine.isRunning { engine.stop() }
        if isTapInstalled {
            engine.inputNode.removeTap(onBus: 0)
            isTapInstalled = false
        }
        removeObservers()
        if isSessionActive {
            try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
            isSessionActive = false
        }
        isRecording = false
        startedAt = nil
    }
    private func registerObservers() {
        guard observers.isEmpty else { return }
        let center = NotificationCenter.default
        let session = AVAudioSession.sharedInstance()
        let interruption = center.addObserver(
            forName: AVAudioSession.interruptionNotification, object: session, queue: .main
        ) { [weak self] notification in
            let raw = (notification.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt) ?? 0
            let type = AVAudioSession.InterruptionType(rawValue: raw)
            Task { @MainActor in self?.handleInterruption(type) }
        }
        let route = center.addObserver(
            forName: AVAudioSession.routeChangeNotification, object: session, queue: .main
        ) { [weak self] notification in
            let raw = (notification.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt) ?? 0
            let reason = AVAudioSession.RouteChangeReason(rawValue: raw)
            Task { @MainActor in self?.handleRouteChange(reason) }
        }
        observers = [interruption, route]
    }
    private func removeObservers() {
        for observer in observers {
            NotificationCenter.default.removeObserver(observer)
        }
        observers.removeAll()
    }
    private func handleInterruption(_ type: AVAudioSession.InterruptionType?) {
        guard isRecording, type != .ended else { return }
        teardown()
        onInterruption?()
    }
    private func handleRouteChange(_ reason: AVAudioSession.RouteChangeReason?) {
        guard isRecording else { return }
        switch reason {
        case .oldDeviceUnavailable, .routeConfigurationChange:
            teardown()
            onInterruption?()
        default:
            break
        }
    }
}

/// Thread-safe PCM accumulator shared between the audio tap and the main actor.
private final class PCMCapture: @unchecked Sendable {
    private static let maxBytes = 1_920_000
    private let lock = NSLock()
    private var storage = Data()
    private var converter: AVAudioConverter?
    private var targetFormat: AVAudioFormat?
    private var level: Float = 0

    func configure(inputFormat: AVAudioFormat, targetFormat: AVAudioFormat) {
        lock.lock()
        defer { lock.unlock() }
        self.targetFormat = targetFormat
        self.converter = AVAudioConverter(from: inputFormat, to: targetFormat)
        storage.removeAll(keepingCapacity: true)
        level = 0
    }
    func append(_ buffer: AVAudioPCMBuffer) {
        lock.lock()
        defer { lock.unlock() }
        guard storage.count < Self.maxBytes, let converter, let targetFormat else { return }
        let ratio = targetFormat.sampleRate / buffer.format.sampleRate
        let capacity = AVAudioFrameCount(Double(buffer.frameLength) * ratio) + 1024
        guard let output = AVAudioPCMBuffer(pcmFormat: targetFormat, frameCapacity: capacity) else { return }
        do {
            try converter.convert(to: output, from: buffer)
        } catch {
            return
        }
        guard let samples = output.int16ChannelData?[0] else { return }
        let count = Int(output.frameLength)
        guard count > 0 else { return }
        let byteCount = count * MemoryLayout<Int16>.size
        samples.withMemoryRebound(to: UInt8.self, capacity: byteCount) { pointer in
            storage.append(pointer, count: byteCount)
        }
        level = Self.rms(samples, count: count)
    }
    func currentLevel() -> Float {
        lock.lock()
        defer { lock.unlock() }
        return level
    }
    func takeData() -> Data? {
        lock.lock()
        defer { lock.unlock() }
        guard !storage.isEmpty else { return nil }
        let data = storage.count > Self.maxBytes ? Data(storage.prefix(Self.maxBytes)) : storage
        storage.removeAll(keepingCapacity: false)
        level = 0
        return data
    }
    func reset() {
        lock.lock()
        defer { lock.unlock() }
        storage.removeAll(keepingCapacity: false)
        level = 0
    }
    private static func rms(_ samples: UnsafePointer<Int16>, count: Int) -> Float {
        var sum = 0.0
        for index in 0..<count {
            let value = Double(samples[index]) / 32768.0
            sum += value * value
        }
        return Float(min(1.0, (sum / Double(count)).squareRoot() * 4.0))
    }
}
