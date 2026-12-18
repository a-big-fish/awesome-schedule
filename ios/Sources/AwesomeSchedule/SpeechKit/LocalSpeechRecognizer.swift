import Foundation
import AwesomeScheduleCore

#if canImport(sherpa_onnx)
import sherpa_onnx
#endif

/// On-device streaming Zipformer recognizer backed by sherpa-onnx.
///
/// The bundled model matches Android's pinned
/// `sherpa-onnx-streaming-zipformer-small-bilingual-zh-en-2023-02-16`:
/// `encoder.onnx`, `decoder.onnx`, `joiner.onnx` and `tokens.txt` in the app
/// bundle root or a `Models/` subdirectory. Audio and transcripts stay in
/// memory and are never logged.
///
/// The sherpa-onnx C API is used directly. Its exact Swift signatures depend
/// on the pinned runtime and must be verified on macOS/Xcode; this file is the
/// only place that touches the native library.
public final class LocalSpeechRecognizer: @unchecked Sendable {
    #if canImport(sherpa_onnx)
    /// Serial queue that owns the native recognizer and every stream.
    private let queue = DispatchQueue(
        label: "xyz.hunaochufang.awesomeinterview.local-asr",
        qos: .userInitiated
    )
    private let model: ModelFiles?
    private var recognizer: OpaquePointer?

    public init() {
        self.model = ModelFiles.locate()
    }

    deinit {
        if let recognizer = recognizer {
            SherpaOnnxDestroyOnlineRecognizer(recognizer)
        }
    }

    public var isAvailable: Bool { model != nil }

    /// Creates the recognizer off the main thread so the first utterance does
    /// not pay for model loading. Safe to call repeatedly.
    public func warmUp() {
        guard model != nil else { return }
        queue.async { [self] in
            _ = try? self.ensureRecognizer()
        }
    }

    public func transcribe(pcm: Data) async throws -> String {
        try Task.checkCancellation()
        guard model != nil else { throw SpeechError.localModelMissing }
        let flag = CancellationFlag()
        let text = try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<String, Error>) in
                queue.async {
                    do {
                        let samples = Self.samples(fromPCM: pcm)
                        guard !samples.isEmpty else {
                            throw SpeechError.failed("录音过短，请重录。")
                        }
                        continuation.resume(returning: try self.decode(samples: samples, cancelled: flag))
                    } catch {
                        continuation.resume(throwing: error)
                    }
                }
            }
        } onCancel: {
            flag.cancel()
        }
        try Task.checkCancellation()
        return text
    }

    // MARK: - Native engine

    private func ensureRecognizer() throws -> OpaquePointer {
        if let existing = recognizer { return existing }
        guard let model = self.model else { throw SpeechError.localModelMissing }
        let encoder = strdup(model.encoder)
        let decoder = strdup(model.decoder)
        let joiner = strdup(model.joiner)
        let tokens = strdup(model.tokens)
        let provider = strdup("cpu")
        let decoding = strdup("greedy_search")
        defer {
            free(encoder)
            free(decoder)
            free(joiner)
            free(tokens)
            free(provider)
            free(decoding)
        }
        var config = SherpaOnnxOnlineRecognizerConfig()
        config.feat_config.sample_rate = 16000
        config.feat_config.feature_dim = 80
        config.model_config.transducer.encoder = encoder
        config.model_config.transducer.decoder = decoder
        config.model_config.transducer.joiner = joiner
        config.model_config.tokens = tokens
        config.model_config.num_threads = 2
        config.model_config.provider = provider
        config.model_config.debug = 0
        config.decoding_method = decoding
        config.enable_endpoint = 0
        config.max_active_paths = 4
        guard let created = SherpaOnnxCreateOnlineRecognizer(&config) else {
            throw SpeechError.failed("本机语音识别初始化失败，请重试或改用键盘。")
        }
        recognizer = created
        return created
    }

    private func decode(samples: [Float], cancelled: CancellationFlag) throws -> String {
        if cancelled.isCancelled { throw CancellationError() }
        let recognizer = try ensureRecognizer()
        guard let stream = SherpaOnnxCreateOnlineStream(recognizer) else {
            throw SpeechError.failed("本机语音识别暂不可用，请重试或改用键盘。")
        }
        defer { SherpaOnnxDestroyOnlineStream(stream) }

        let chunkSize = 1600  // 0.1 s at 16 kHz.
        var offset = 0
        while offset < samples.count {
            if cancelled.isCancelled { throw CancellationError() }
            let end = min(offset + chunkSize, samples.count)
            samples[offset..<end].withUnsafeBufferPointer { buffer in
                SherpaOnnxOnlineStreamAcceptWaveform(stream, 16000, buffer.baseAddress, Int32(buffer.count))
            }
            try decodeReady(recognizer: recognizer, stream: stream, cancelled: cancelled)
            offset = end
        }

        // Flush the final partial chunk before reading the result.
        SherpaOnnxOnlineStreamInputFinished(stream)
        try decodeReady(recognizer: recognizer, stream: stream, cancelled: cancelled)
        if cancelled.isCancelled { throw CancellationError() }

        guard let result = SherpaOnnxGetOnlineStreamResult(recognizer, stream) else {
            throw SpeechError.failed("本机语音识别暂不可用，请重试或改用键盘。")
        }
        defer { SherpaOnnxDestroyOnlineRecognizerResult(result) }
        let text = (result.pointee.text.map { String(cString: $0) } ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else {
            throw SpeechError.failed("没有识别到文字，请重录或改用键盘。")
        }
        return text
    }

    private func decodeReady(
        recognizer: OpaquePointer,
        stream: OpaquePointer,
        cancelled: CancellationFlag
    ) throws {
        while SherpaOnnxIsOnlineStreamReady(recognizer, stream) != 0 {
            if cancelled.isCancelled { throw CancellationError() }
            SherpaOnnxDecodeOnlineStream(recognizer, stream)
        }
    }

    // MARK: - Helpers

    /// Raw 16 kHz/16-bit/mono little-endian PCM to normalized float samples.
    private static func samples(fromPCM pcm: Data) -> [Float] {
        let count = pcm.count / 2
        guard count > 0 else { return [] }
        var samples = [Float](repeating: 0, count: count)
        pcm.withUnsafeBytes { raw in
            for index in 0..<count {
                let bits = UInt16(raw[index * 2]) | (UInt16(raw[index * 2 + 1]) << 8)
                samples[index] = Float(Int16(bitPattern: bits)) / 32768.0
            }
        }
        return samples
    }

    private struct ModelFiles {
        let encoder: String
        let decoder: String
        let joiner: String
        let tokens: String

        static func locate(in bundle: Bundle = .main) -> ModelFiles? {
            for directory in [nil, "Models"] {
                if let encoder = bundle.path(forResource: "encoder", ofType: "onnx", inDirectory: directory),
                   let decoder = bundle.path(forResource: "decoder", ofType: "onnx", inDirectory: directory),
                   let joiner = bundle.path(forResource: "joiner", ofType: "onnx", inDirectory: directory),
                   let tokens = bundle.path(forResource: "tokens", ofType: "txt", inDirectory: directory) {
                    return ModelFiles(encoder: encoder, decoder: decoder, joiner: joiner, tokens: tokens)
                }
            }
            return nil
        }
    }

    private final class CancellationFlag: @unchecked Sendable {
        private let lock = NSLock()
        private var cancelled = false

        var isCancelled: Bool {
            lock.lock()
            defer { lock.unlock() }
            return cancelled
        }

        func cancel() {
            lock.lock()
            defer { lock.unlock() }
            cancelled = true
        }
    }
    #else
    public init() {}

    public var isAvailable: Bool { false }

    public func warmUp() {}

    public func transcribe(pcm: Data) async throws -> String {
        throw SpeechError.localUnavailable
    }
    #endif
}
