import Foundation
import AwesomeScheduleCore

/// Errors surfaced by the networking layer.
///
/// The UI maps every case to a Chinese message (PRD §7.4). Associated strings
/// are server `detail` values or diagnostics and are never shown raw.
public enum APIError: Error, Equatable, Sendable {
    case network(String)
    case timeout
    case offline
    case cancelled
    case unauthorized
    case forbidden
    case conflict(titles: [String])
    case editConflict(fields: [String])
    case rateLimited(retryAfter: TimeInterval?)
    case server(status: Int, message: String)
    case decoding(String)
    case invalidResponse
}

/// Server origin plus the transport defaults shared by every request.
public struct APIEnvironment: Sendable {
    /// Origin of the FastAPI server, without a trailing slash.
    public var baseURL: URL

    public init(baseURL: URL) {
        self.baseURL = baseURL
    }

    /// Reads `AwesomeScheduleServerOrigin` from Info.plist.
    ///
    /// ATS only allows HTTPS, so the origin must be an `https://` URL. When the
    /// key is missing or blank the client falls back to an unroutable host
    /// instead of silently talking to a development server.
    public static var current: APIEnvironment {
        let configured = Bundle.main.object(forInfoDictionaryKey: "AwesomeScheduleServerOrigin") as? String
        let origin = normalized(configured) ?? fallbackOrigin
        let url = URL(string: origin) ?? URL(string: fallbackOrigin) ?? URL(fileURLWithPath: "/")
        return APIEnvironment(baseURL: url)
    }

    private static let fallbackOrigin = "https://example.invalid"

    private static func normalized(_ raw: String?) -> String? {
        guard let raw else { return nil }
        var value = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        while value.hasSuffix("/") {
            value.removeLast()
        }
        return value.isEmpty ? nil : value
    }
}

/// The signed-in session returned by `GET /api/mobile/v1/session`.
public struct SessionInfo: Codable, Equatable, Sendable {
    public let userId: String
    public let csrfToken: String
    public let isAdmin: Bool

    public init(userId: String, csrfToken: String, isAdmin: Bool) {
        self.userId = userId
        self.csrfToken = csrfToken
        self.isAdmin = isAdmin
    }

    enum CodingKeys: String, CodingKey {
        case userId = "user_id"
        case csrfToken = "csrf_token"
        case isAdmin = "is_admin"
    }
}

/// The guest CSRF token and invite policy for the login form.
public struct FormConfig: Codable, Equatable, Sendable {
    public let csrfToken: String
    public let inviteRequired: Bool

    public init(csrfToken: String, inviteRequired: Bool) {
        self.csrfToken = csrfToken
        self.inviteRequired = inviteRequired
    }

    enum CodingKeys: String, CodingKey {
        case csrfToken = "csrf_token"
        case inviteRequired = "invite_required"
    }
}

/// The outcome of a conditional snapshot request.
public struct SnapshotResult: Equatable, Sendable {
    /// The decoded snapshot, or `nil` when the server answered 304.
    public let snapshot: Snapshot?
    /// The ETag to send back on the next conditional request.
    public let etag: String?
    /// True when the cached copy is still current.
    public let notModified: Bool

    public init(snapshot: Snapshot?, etag: String?, notModified: Bool) {
        self.snapshot = snapshot
        self.etag = etag
        self.notModified = notModified
    }
}

/// The text and engine reported by `POST /api/mobile/v1/speech/transcribe`.
public struct SpeechTranscription: Codable, Equatable, Sendable {
    public let text: String
    public let engine: String

    public init(text: String, engine: String) {
        self.text = text
        self.engine = engine
    }
}

/// Version and cloud capability switches from `GET /api/mobile/v1/app/version`.
///
/// The first four keys are camelCase in the server payload; the two capability
/// switches are snake_case. Both shapes are part of the PRD §6 contract.
public struct AppVersionInfo: Codable, Equatable, Sendable {
    public let minSupportedVersion: String
    public let latestVersion: String
    public let updateUrl: String?
    public let releaseNotes: String?
    public let cloudASREnabled: Bool?
    public let cloudParserEnabled: Bool?

    public init(
        minSupportedVersion: String,
        latestVersion: String,
        updateUrl: String? = nil,
        releaseNotes: String? = nil,
        cloudASREnabled: Bool? = nil,
        cloudParserEnabled: Bool? = nil
    ) {
        self.minSupportedVersion = minSupportedVersion
        self.latestVersion = latestVersion
        self.updateUrl = updateUrl
        self.releaseNotes = releaseNotes
        self.cloudASREnabled = cloudASREnabled
        self.cloudParserEnabled = cloudParserEnabled
    }

    enum CodingKeys: String, CodingKey {
        case minSupportedVersion
        case latestVersion
        case updateUrl
        case releaseNotes
        case cloudASREnabled = "cloud_asr_enabled"
        case cloudParserEnabled = "cloud_parser_enabled"
    }
}

/// `{"revision":"123"}` payload shared by the version endpoint and the SSE feed.
struct RevisionPayload: Decodable {
    let revision: String
}
