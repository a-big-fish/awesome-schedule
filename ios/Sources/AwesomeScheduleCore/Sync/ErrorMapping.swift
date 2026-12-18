import Foundation

public enum SyncErrorAction: Equatable, Sendable {
    case retry(after: TimeInterval?)
    case refreshCSRF
    case sessionExpired
    case conflict(titles: [String])
    case editConflict(fields: [String])
    case failed(message: String)
    case fallbackLocal
}

public enum ErrorMapping {
    public static func map(
        status: Int,
        body: JSONValue?,
        retryAfter: TimeInterval?
    ) -> SyncErrorAction {
        switch status {
        case 401:
            return .sessionExpired
        case 403:
            return .refreshCSRF
        case 409:
            return .conflict(titles: conflictTitles(body))
        case 412:
            return .editConflict(fields: editConflictFields(body))
        case 429:
            return .retry(after: retryAfter)
        case 503:
            return .retry(after: retryAfter)
        case 504:
            return .fallbackLocal
        case 400, 404, 422:
            return .failed(message: message(body))
        case 500...599:
            return .retry(after: nil)
        default:
            return .failed(message: message(body))
        }
    }

    private static func conflictTitles(_ body: JSONValue?) -> [String] {
        if let detail = body?["detail"] {
            if let titles = detail["conflicts"]?.arrayValue {
                return titles.compactMap(\.stringValue)
            }
            if let titles = detail.arrayValue {
                return titles.compactMap(\.stringValue)
            }
        }
        if let titles = body?["conflicts"]?.arrayValue {
            return titles.compactMap(\.stringValue)
        }
        return []
    }

    private static func editConflictFields(_ body: JSONValue?) -> [String] {
        if let fields = body?["detail"]?["fields"]?.arrayValue {
            return fields.compactMap(\.stringValue)
        }
        return []
    }

    private static func message(_ body: JSONValue?) -> String {
        if let detail = body?["detail"] {
            if let text = detail.stringValue { return text }
            if let text = detail["message"]?.stringValue { return text }
        }
        return "操作未完成，请稍后重试"
    }
}

public enum SyncPolicy {
    public static func backoff(attempt: Int) -> TimeInterval {
        let exponent = min(max(attempt - 1, 0), 9)
        return TimeInterval(min(300, 1 << exponent))
    }

    public static func shouldRetry(status: Int) -> Bool {
        status == 0 || status == 429 || (500...599).contains(status)
    }
}
