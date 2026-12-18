import Foundation
import AwesomeScheduleCore

/// Header names and fixed values used by every request.
enum HTTPHeader {
    static let accept = "Accept"
    static let contentType = "Content-Type"
    static let client = "X-Awesome-Client"
    static let csrf = "X-CSRF-Token"
    static let ifNoneMatch = "If-None-Match"
    static let parser = "X-Awesome-Parser"
    static let capture = "X-Awesome-Capture"
    static let retryAfter = "Retry-After"
    static let etag = "ETag"

    static let clientValue = "ios"
    static let json = "application/json"
    static let eventStream = "text/event-stream"
    static let form = "application/x-www-form-urlencoded"
    static let octetStream = "application/octet-stream"
}

/// Stateless request building, transport and error mapping shared by the
/// `APIClient` extensions.
enum HTTPTransport {
    /// Shown only when the server sent no usable `detail`; the UI still maps
    /// every failure to its own Chinese copy (PRD §7.4).
    static let fallbackMessage = "操作未完成，请稍后重试"

    // MARK: - Requests

    /// Builds a request for `path` under the configured origin.
    ///
    /// Every request carries `X-Awesome-Client: ios`. Business writes under the
    /// mobile API and the personal schedule router also carry the session CSRF
    /// token; auth forms send it as a form field instead.
    static func makeRequest(
        baseURL: URL,
        method: String,
        path: String,
        query: [URLQueryItem] = [],
        accept: String = HTTPHeader.json,
        contentType: String? = nil,
        body: Data? = nil,
        csrfToken: String? = nil,
        extraHeaders: [String: String] = [:]
    ) throws -> URLRequest {
        guard var components = URLComponents(url: baseURL, resolvingAgainstBaseURL: false) else {
            throw APIError.invalidResponse
        }
        let basePath = components.path
        let prefix = basePath.hasSuffix("/") ? String(basePath.dropLast()) : basePath
        components.path = prefix + path
        components.queryItems = query.isEmpty ? nil : query
        guard let url = components.url else { throw APIError.invalidResponse }

        var request = URLRequest(url: url)
        request.httpMethod = method
        request.setValue(accept, forHTTPHeaderField: HTTPHeader.accept)
        request.setValue(HTTPHeader.clientValue, forHTTPHeaderField: HTTPHeader.client)
        if let contentType {
            request.setValue(contentType, forHTTPHeaderField: HTTPHeader.contentType)
        }
        if let body {
            request.httpBody = body
        }
        if let token = csrfToken, !token.isEmpty, requiresCSRF(method: method, path: path) {
            request.setValue(token, forHTTPHeaderField: HTTPHeader.csrf)
        }
        for (name, value) in extraHeaders {
            request.setValue(value, forHTTPHeaderField: name)
        }
        return request
    }

    /// True for state-changing requests that the server guards with CSRF.
    static func requiresCSRF(method: String, path: String) -> Bool {
        guard method != "GET", method != "HEAD", method != "OPTIONS" else { return false }
        return path.hasPrefix("/api/mobile/v1") || path.hasPrefix("/my-schedule")
    }

    // MARK: - Transport

    /// Sends a request and maps transport failures to `APIError`.
    static func perform(
        _ request: URLRequest,
        using session: URLSession
    ) async throws -> (data: Data, response: HTTPURLResponse) {
        do {
            let (data, response) = try await session.data(for: request)
            guard let http = response as? HTTPURLResponse else { throw APIError.invalidResponse }
            return (data, http)
        } catch let error as APIError {
            throw error
        } catch let error as URLError {
            throw APIError.from(error)
        } catch is CancellationError {
            throw APIError.cancelled
        } catch {
            throw APIError.network(error.localizedDescription)
        }
    }

    /// Throws the mapped business error unless the response is 2xx.
    static func requireSuccess(data: Data, response: HTTPURLResponse) throws {
        guard (200..<300).contains(response.statusCode) else {
            throw businessError(status: response.statusCode, data: data, response: response)
        }
    }

    // MARK: - Coding

    static func decode<T: Decodable>(_ type: T.Type, from data: Data) throws -> T {
        do {
            return try JSONDecoder().decode(type, from: data)
        } catch {
            throw APIError.decoding(describe(error))
        }
    }

    static func encodeJSON<T: Encodable>(_ value: T) throws -> Data {
        do {
            return try JSONEncoder().encode(value)
        } catch {
            throw APIError.decoding(describe(error))
        }
    }

    /// Encodes form fields for `/auth/login` and `/auth/logout`.
    static func formBody(_ fields: [(String, String)]) -> Data {
        let pairs = fields.map { name, value in
            "\(percentEncode(name))=\(percentEncode(value))"
        }
        return Data(pairs.joined(separator: "&").utf8)
    }

    /// ASCII unreserved characters only, so non-ASCII input is percent-encoded
    /// as UTF-8 instead of being sent raw.
    private static let formAllowed: CharacterSet = {
        var set = CharacterSet()
        set.insert(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
        return set
    }()

    private static func percentEncode(_ value: String) -> String {
        value.addingPercentEncoding(withAllowedCharacters: formAllowed) ?? ""
    }

    /// Decodes an error body without failing on HTML or empty responses.
    static func jsonBody(_ data: Data) -> JSONValue? {
        guard !data.isEmpty else { return nil }
        return try? JSONDecoder().decode(JSONValue.self, from: data)
    }

    /// Extracts the server `detail`, accepting both the string and object shapes.
    static func detailMessage(
        _ body: JSONValue?,
        fallback: String = HTTPTransport.fallbackMessage
    ) -> String {
        if let detail = body?["detail"] {
            if let text = detail.stringValue, !text.isEmpty { return text }
            if let text = detail["message"]?.stringValue, !text.isEmpty { return text }
        }
        return fallback
    }

    /// Reads `Retry-After` in seconds. The server only sends the delay form.
    static func retryAfter(_ response: HTTPURLResponse) -> TimeInterval? {
        guard let raw = response.value(forHTTPHeaderField: HTTPHeader.retryAfter) else { return nil }
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let seconds = TimeInterval(trimmed), seconds.isFinite else { return nil }
        return max(0, seconds)
    }

    /// Describes a decoding failure by field path and error kind only, so no
    /// payload value can reach a log (PRD §7.4).
    static func describe(_ error: Error) -> String {
        guard let decoding = error as? DecodingError else {
            return String(describing: type(of: error))
        }
        switch decoding {
        case .keyNotFound(let key, let context):
            return "missing \(path(context.codingPath + [key]))"
        case .typeMismatch(_, let context):
            return "type mismatch at \(path(context.codingPath))"
        case .valueNotFound(_, let context):
            return "null at \(path(context.codingPath))"
        case .dataCorrupted(let context):
            return "corrupt at \(path(context.codingPath))"
        @unknown default:
            return "decoding failed"
        }
    }

    private static func path(_ codingPath: [any CodingKey]) -> String {
        let joined = codingPath.map { key -> String in
            if let index = key.intValue { return "[\(index)]" }
            return key.stringValue
        }.joined(separator: ".")
        return joined.isEmpty ? "<root>" : joined
    }

    // MARK: - Error mapping

    /// Maps a business response through the shared `ErrorMapping` table.
    ///
    /// 503 and 504 stay `.server` failures: they mean the database or the
    /// upstream service is unavailable, never that the session expired.
    static func businessError(status: Int, data: Data, response: HTTPURLResponse) -> APIError {
        let body = jsonBody(data)
        let retry = retryAfter(response)
        switch ErrorMapping.map(status: status, body: body, retryAfter: retry) {
        case .sessionExpired:
            return .unauthorized
        case .refreshCSRF:
            return .forbidden
        case .conflict(let titles):
            return .conflict(titles: titles)
        case .editConflict(let fields):
            return .editConflict(fields: fields)
        case .retry(let after):
            if status == 429 { return .rateLimited(retryAfter: after) }
            return .server(status: status, message: detailMessage(body))
        case .fallbackLocal:
            return .server(status: status, message: detailMessage(body))
        case .failed(let message):
            return .server(status: status, message: message)
        }
    }

    /// Maps an `/auth/*` response. The auth endpoints answer with the login
    /// page payload `{detail, csrf_token, invite_required}` on failure.
    static func authError(status: Int, data: Data, response: HTTPURLResponse) -> APIError {
        let body = jsonBody(data)
        let message = detailMessage(body)
        switch status {
        case 401:
            return .unauthorized
        case 403:
            return .forbidden
        case 429:
            return .rateLimited(retryAfter: retryAfter(response))
        default:
            return .server(status: status, message: message)
        }
    }

    /// Reads the revision out of an SSE `data` payload.
    static func revision(from event: SSEEvent) -> String? {
        guard let data = event.data.data(using: .utf8) else { return nil }
        guard let payload = try? JSONDecoder().decode(RevisionPayload.self, from: data) else {
            return nil
        }
        return payload.revision
    }
}

extension APIError {
    /// Maps transport failures to the cases the UI distinguishes.
    static func from(_ error: URLError) -> APIError {
        switch error.code {
        case .timedOut:
            return .timeout
        case .notConnectedToInternet, .networkConnectionLost, .cannotConnectToHost:
            return .offline
        case .cancelled:
            return .cancelled
        default:
            return .network(error.localizedDescription)
        }
    }
}
