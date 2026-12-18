import Foundation
import AwesomeScheduleCore

/// Session-aware HTTP client for the Awesome Schedule server.
///
/// Cookies live in `HTTPCookieStorage.shared` so the `/auth/*` session and the
/// mobile API share one identity. The client never logs request bodies,
/// credentials, cookies or tokens.
public final class APIClient: @unchecked Sendable {
    /// Server origin used to build every request URL.
    let environment: APIEnvironment
    /// Session for the mobile API and business writes.
    let urlSession: URLSession
    /// Session for `/auth/*`; it keeps redirects observable.
    let authSession: URLSession
    /// Retained so the auth session keeps its redirect policy for its lifetime.
    private let redirectDelegate: NoRedirectDelegate
    private let stateLock = NSLock()
    private var storedCSRFToken: String?

    /// Creates a client. Pass `session` to inject a test transport.
    public init(environment: APIEnvironment = .current, session: URLSession? = nil) {
        self.environment = environment
        self.urlSession = session ?? URLSession(configuration: APIClient.makeConfiguration())
        let delegate = NoRedirectDelegate()
        self.redirectDelegate = delegate
        self.authSession = URLSession(
            configuration: APIClient.makeConfiguration(),
            delegate: delegate,
            delegateQueue: nil
        )
    }

    /// Session CSRF token used for business writes. `session()` refreshes it.
    public var csrfToken: String? {
        get {
            stateLock.lock()
            defer { stateLock.unlock() }
            return storedCSRFToken
        }
        set {
            stateLock.lock()
            defer { stateLock.unlock() }
            storedCSRFToken = newValue
        }
    }

    /// Shared transport settings: shared cookie storage, no local cache, and
    /// the request/resource timeouts from the PRD.
    static func makeConfiguration() -> URLSessionConfiguration {
        let configuration = URLSessionConfiguration.default
        configuration.httpCookieStorage = HTTPCookieStorage.shared
        configuration.httpShouldSetCookies = true
        configuration.requestCachePolicy = .reloadIgnoringLocalCacheData
        configuration.timeoutIntervalForRequest = 15
        configuration.timeoutIntervalForResource = 60
        return configuration
    }

    /// Removes every stored cookie and forgets the cached CSRF token.
    ///
    /// Called after a successful logout and when switching accounts, so the
    /// next account cannot inherit the previous session.
    public func clearCookies() {
        let storage = HTTPCookieStorage.shared
        for cookie in storage.cookies ?? [] {
            storage.deleteCookie(cookie)
        }
        csrfToken = nil
    }

    /// Reads the current session and refreshes the cached CSRF token.
    public func session() async throws -> SessionInfo {
        let request = try HTTPTransport.makeRequest(
            baseURL: environment.baseURL,
            method: "GET",
            path: "/api/mobile/v1/session"
        )
        let (data, response) = try await HTTPTransport.perform(request, using: urlSession)
        try HTTPTransport.requireSuccess(data: data, response: response)
        let info = try HTTPTransport.decode(SessionInfo.self, from: data)
        csrfToken = info.csrfToken
        return info
    }

    /// Fetches the offline snapshot, or validates the cached copy with `If-None-Match`.
    ///
    /// A 304 response returns `notModified` with the caller's ETag and no
    /// snapshot. The caller must already hold a complete copy for that ETag.
    public func snapshot(ifNoneMatch: String?) async throws -> SnapshotResult {
        var headers: [String: String] = [:]
        if let ifNoneMatch, !ifNoneMatch.isEmpty {
            headers[HTTPHeader.ifNoneMatch] = ifNoneMatch
        }
        let request = try HTTPTransport.makeRequest(
            baseURL: environment.baseURL,
            method: "GET",
            path: "/api/mobile/v1/snapshot",
            query: [URLQueryItem(name: "conditional", value: "true")],
            extraHeaders: headers
        )
        let (data, response) = try await HTTPTransport.perform(request, using: urlSession)
        if response.statusCode == 304 {
            return SnapshotResult(snapshot: nil, etag: ifNoneMatch, notModified: true)
        }
        try HTTPTransport.requireSuccess(data: data, response: response)
        let snapshot = try HTTPTransport.decode(Snapshot.self, from: data)
        return SnapshotResult(
            snapshot: snapshot,
            etag: response.value(forHTTPHeaderField: HTTPHeader.etag),
            notModified: false
        )
    }

    /// Reads the account's calendar revision used to compare against a cached snapshot.
    public func syncVersion() async throws -> String {
        let request = try HTTPTransport.makeRequest(
            baseURL: environment.baseURL,
            method: "GET",
            path: "/api/mobile/v1/sync/version"
        )
        let (data, response) = try await HTTPTransport.perform(request, using: urlSession)
        try HTTPTransport.requireSuccess(data: data, response: response)
        return try HTTPTransport.decode(RevisionPayload.self, from: data).revision
    }

    /// Submits one outbox operation and returns the server receipt.
    ///
    /// The caller reuses the same `operationID` and body when retrying, so the
    /// request is idempotent. Overlap and edit conflicts surface as
    /// `APIError.conflict` and `APIError.editConflict`; 503 and 504 stay
    /// `.server` failures and never mean the session expired.
    public func calendarSync(operationID: String, command: CalendarSyncCommand) async throws -> JSONValue {
        try await calendarSync(operationID: operationID, body: command.encode())
    }

    /// Replays one stored outbox body exactly as it was first encoded.
    ///
    /// The outbox keeps the original `JSONValue` so retries preserve field
    /// presence, explicit nulls and default-value differences.
    public func calendarSync(operationID: String, body: JSONValue) async throws -> JSONValue {
        let encoded = try HTTPTransport.encodeJSON(body)
        let request = try HTTPTransport.makeRequest(
            baseURL: environment.baseURL,
            method: "POST",
            path: "/my-schedule/calendar-sync/\(operationID)",
            contentType: HTTPHeader.json,
            body: encoded,
            csrfToken: csrfToken
        )
        let (data, response) = try await HTTPTransport.perform(request, using: urlSession)
        try HTTPTransport.requireSuccess(data: data, response: response)
        return try HTTPTransport.decode(JSONValue.self, from: data)
    }

    /// Turns a short instruction into a validated draft. Never writes an event.
    ///
    /// `rulesOnly` asks the server to skip the shared model; `voice` marks the
    /// text as coming from speech so the server records the right metrics.
    /// A 422 means the text could not be parsed and the caller falls back to
    /// the local parser.
    public func interpret(
        _ request: EventInterpretRequest,
        rulesOnly: Bool,
        voice: Bool
    ) async throws -> EventInterpretResponse {
        var headers: [String: String] = [:]
        if rulesOnly { headers[HTTPHeader.parser] = "rules" }
        if voice { headers[HTTPHeader.capture] = "voice" }
        let body = try HTTPTransport.encodeJSON(request)
        let urlRequest = try HTTPTransport.makeRequest(
            baseURL: environment.baseURL,
            method: "POST",
            path: "/api/mobile/v1/events/interpret",
            contentType: HTTPHeader.json,
            body: body,
            csrfToken: csrfToken,
            extraHeaders: headers
        )
        let (data, response) = try await HTTPTransport.perform(urlRequest, using: urlSession)
        try HTTPTransport.requireSuccess(data: data, response: response)
        return try HTTPTransport.decode(EventInterpretResponse.self, from: data)
    }

    /// Uploads raw 16 kHz/16-bit/mono PCM for cloud transcription.
    ///
    /// Only `.baidu` is served by this endpoint; `.local` and `.personal` are
    /// handled inside SpeechKit and are rejected here. Recordings longer than
    /// 60 seconds are refused before any bytes leave the device.
    public func transcribe(pcm: Data, engine: SpeechEngine) async throws -> SpeechTranscription {
        guard engine == .baidu else { throw APIError.invalidResponse }
        guard pcm.count <= APIClient.maxPCMBytes else {
            throw APIError.server(status: 413, message: "录音太长，请控制在 60 秒以内")
        }
        let request = try HTTPTransport.makeRequest(
            baseURL: environment.baseURL,
            method: "POST",
            path: "/api/mobile/v1/speech/transcribe",
            query: [URLQueryItem(name: "engine", value: engine.rawValue)],
            contentType: HTTPHeader.octetStream,
            body: pcm,
            csrfToken: csrfToken
        )
        let (data, response) = try await HTTPTransport.perform(request, using: urlSession)
        try HTTPTransport.requireSuccess(data: data, response: response)
        return try HTTPTransport.decode(SpeechTranscription.self, from: data)
    }

    /// 60 seconds of 16 kHz 16-bit mono PCM, matching the server's limit.
    static let maxPCMBytes = 1_920_000
}
