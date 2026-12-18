import Foundation
import AwesomeScheduleCore

/// Uploads one recorded utterance straight to the owner's GLM account.
///
/// Mirrors the Android `NativeGlmVoice` contract: a bounded WAV upload to
/// `/api/paas/v4/audio/transcriptions` using the `glm-asr-2512` model. The
/// request runs on its own cookie-free session, so no app session, cookie or
/// credential reaches the provider (PRD §3.2). The API key and the audio are
/// never logged.
public struct PersonalGLMTranscriber: Sendable {
    /// Model name used by the Android client (`NativeGlmVoice`).
    static let model = "glm-asr-2512"
    /// 16 kHz, 16-bit, mono PCM: 32,000 bytes per second.
    static let bytesPerSecond = 32_000
    /// The personal path only handles clips up to 30 seconds.
    static let maxPCMBytes = 30 * bytesPerSecond
    static let maxResponseBytes = 32 * 1024
    static let requestTimeout: TimeInterval = 6

    public let endpoint: URL

    public init(
        endpoint: URL = URL(string: "https://open.bigmodel.cn/api/paas/v4/audio/transcriptions")!
    ) {
        self.endpoint = endpoint
    }

    /// Sends `pcm` (16 kHz, 16-bit, mono) and returns the recognized text.
    public func transcribe(pcm: Data, apiKey: String) async throws -> String {
        let key = apiKey.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !key.isEmpty else { throw SpeechError.personalKeyMissing }
        guard Self.isValidKey(key) else { throw SpeechError.failed("个人 Key 格式无效") }
        guard !pcm.isEmpty, pcm.count % 2 == 0 else {
            throw SpeechError.failed("录音数据无效，请重录")
        }
        guard pcm.count <= Self.maxPCMBytes else {
            throw SpeechError.failed("录音超过 30 秒，请改用本机转写")
        }

        let boundary = "awesome-" + UUID().uuidString
        let request = makeRequest(boundary: boundary, pcm: pcm, apiKey: key)
        let session = makeSession()
        defer { session.finishTasksAndInvalidate() }

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch let error as URLError where error.code == .cancelled {
            throw SpeechError.failed("个人转写已取消")
        } catch let error as URLError where error.code == .timedOut {
            throw SpeechError.failed("个人转写超时")
        } catch is CancellationError {
            throw SpeechError.failed("个人转写已取消")
        } catch {
            throw SpeechError.failed("个人转写网络异常")
        }

        guard let http = response as? HTTPURLResponse else {
            throw SpeechError.failed("个人转写响应异常")
        }
        guard (200..<300).contains(http.statusCode) else {
            throw SpeechError.failed(Self.message(for: http.statusCode))
        }
        guard data.count <= Self.maxResponseBytes else {
            throw SpeechError.failed("个人转写响应过大")
        }
        return try Self.text(from: data)
    }

    // MARK: - Request

    /// A dedicated session: no shared cookies, no cached credentials and no
    /// default headers, so nothing from the app session can leak to GLM.
    private func makeSession() -> URLSession {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpCookieStorage = nil
        configuration.httpShouldSetCookies = false
        configuration.httpAdditionalHeaders = nil
        configuration.urlCache = nil
        configuration.requestCachePolicy = .reloadIgnoringLocalCacheData
        configuration.timeoutIntervalForRequest = Self.requestTimeout
        configuration.timeoutIntervalForResource = Self.requestTimeout * 2
        return URLSession(configuration: configuration)
    }

    private func makeRequest(boundary: String, pcm: Data, apiKey: String) -> URLRequest {
        var body = Data()
        body.append(Self.field(boundary: boundary, name: "model", value: Self.model))
        body.append(Self.field(boundary: boundary, name: "stream", value: "false"))
        body.append(Self.filePrefix(boundary: boundary))
        body.append(Self.wav(pcm: pcm))
        body.append(Data("\r\n--\(boundary)--\r\n".utf8))

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.timeoutInterval = Self.requestTimeout
        request.setValue(
            "multipart/form-data; boundary=\(boundary)",
            forHTTPHeaderField: "Content-Type"
        )
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.setValue("Bearer \(apiKey)", forHTTPHeaderField: "Authorization")
        request.httpBody = body
        return request
    }

    private static func field(boundary: String, name: String, value: String) -> Data {
        Data("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(name)\"\r\n\r\n\(value)\r\n".utf8)
    }

    private static func filePrefix(boundary: String) -> Data {
        Data(
            "--\(boundary)\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.wav\"\r\nContent-Type: audio/wav\r\n\r\n".utf8
        )
    }

    /// Wraps raw PCM in a 44-byte RIFF/WAVE header (16 kHz, 16-bit, mono).
    static func wav(pcm: Data) -> Data {
        var header = Data(capacity: 44)
        header.append(Data("RIFF".utf8))
        header.appendLE(UInt32(36 + pcm.count))
        header.append(Data("WAVE".utf8))
        header.append(Data("fmt ".utf8))
        header.appendLE(UInt32(16))
        header.appendLE(UInt16(1))       // PCM
        header.appendLE(UInt16(1))       // mono
        header.appendLE(UInt32(16_000))  // sample rate
        header.appendLE(UInt32(32_000))  // byte rate
        header.appendLE(UInt16(2))       // block align
        header.appendLE(UInt16(16))      // bits per sample
        header.append(Data("data".utf8))
        header.appendLE(UInt32(pcm.count))
        return header + pcm
    }

    // MARK: - Response

    private static func text(from data: Data) throws -> String {
        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let raw = object["text"] as? String else {
            throw SpeechError.failed("个人转写未返回文字")
        }
        let text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { throw SpeechError.failed("个人转写未返回文字") }
        return text
    }

    private static func message(for status: Int) -> String {
        switch status {
        case 401, 403: return "个人 Key 无效或已过期"
        case 429: return "个人转写请求过于频繁"
        case 400, 413, 422: return "个人转写未接受这段录音"
        case 500...599: return "个人转写服务暂不可用"
        default: return "个人转写失败"
        }
    }

    /// Mirrors `NativePersonalGlm.validKey`: printable ASCII, at most 512 chars.
    private static func isValidKey(_ value: String) -> Bool {
        guard value.count <= 512 else { return false }
        return value.unicodeScalars.allSatisfy { $0.value >= 0x21 && $0.value <= 0x7E }
    }
}

private extension Data {
    /// Appends a 16-bit little-endian value.
    mutating func appendLE(_ value: UInt16) {
        append(UInt8(truncatingIfNeeded: value))
        append(UInt8(truncatingIfNeeded: value >> 8))
    }

    /// Appends a 32-bit little-endian value.
    mutating func appendLE(_ value: UInt32) {
        append(UInt8(truncatingIfNeeded: value))
        append(UInt8(truncatingIfNeeded: value >> 8))
        append(UInt8(truncatingIfNeeded: value >> 16))
        append(UInt8(truncatingIfNeeded: value >> 24))
    }
}
