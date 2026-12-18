import Foundation

public struct Span: Hashable, Equatable, Sendable {
    public var start: Int
    public var end: Int

    public init(start: Int, end: Int) {
        self.start = start
        self.end = end
    }

    public func overlaps(_ other: Span) -> Bool {
        start < other.end && other.start < end
    }

    public func contains(_ other: Span) -> Bool {
        start <= other.start && other.end <= end
    }
}

public enum ClockPolicy: String, Sendable {
    case strict
    case am
    case pm
}

public struct ParserConfig: Equatable, Sendable {
    public var defaultDuration: TimeInterval
    public var clockPolicy: ClockPolicy
    public var allowNoonRollover: Bool
    public var placeThreshold: Int
    public var placeMinGap: Int
    public var workdayStart: TimeOfDay
    public var workdayEnd: TimeOfDay
    public var weights: [String: Int]

    public init(
        defaultDuration: TimeInterval = 3600,
        clockPolicy: ClockPolicy = .strict,
        allowNoonRollover: Bool = true,
        placeThreshold: Int = 5,
        placeMinGap: Int = 2,
        workdayStart: TimeOfDay = TimeOfDay(hour: 8, minute: 0),
        workdayEnd: TimeOfDay = TimeOfDay(hour: 18, minute: 0),
        weights: [String: Int] = [
            "exact_dictionary": 5,
            "partial_dictionary": 2,
            "introducer": 3,
            "structure": 4,
            "event_boundary": 3,
            "clause_boundary": 1,
            "complete": 3,
            "external_hint": 1,
            "weak_structure": -2,
        ]
    ) {
        self.defaultDuration = defaultDuration
        self.clockPolicy = clockPolicy
        self.allowNoonRollover = allowNoonRollover
        self.placeThreshold = placeThreshold
        self.placeMinGap = placeMinGap
        self.workdayStart = workdayStart
        self.workdayEnd = workdayEnd
        self.weights = weights
    }
}

public enum ParseStatus: String, Sendable {
    case success
    case ambiguous
    case rejected
    case incomplete
    case unsupported
}

public struct ParseIssue: Equatable, Sendable {
    public var code: String
    public var message: String

    public init(code: String, message: String) {
        self.code = code
        self.message = message
    }
}

public struct ParseCandidate: Equatable, Sendable {
    public var entityType: String
    public var rawText: String
    public var startOffset: Int
    public var endOffset: Int
    public var normalizedValue: String
    public var sources: [String]
    public var features: [String]
    public var score: Int
    public var evidence: [String]
    public var rejected: Bool
    public var rejectReason: String?

    public init(
        entityType: String,
        rawText: String,
        startOffset: Int,
        endOffset: Int,
        normalizedValue: String,
        sources: [String],
        features: [String] = [],
        score: Int = 0,
        evidence: [String] = [],
        rejected: Bool = false,
        rejectReason: String? = nil
    ) {
        self.entityType = entityType
        self.rawText = rawText
        self.startOffset = startOffset
        self.endOffset = endOffset
        self.normalizedValue = normalizedValue
        self.sources = sources
        self.features = features
        self.score = score
        self.evidence = evidence
        self.rejected = rejected
        self.rejectReason = rejectReason
    }
}

public struct ParseCorrection: Equatable, Sendable {
    public var startOffset: Int
    public var endOffset: Int
    public var original: String
    public var replacement: String
    public var reason: String

    public init(startOffset: Int, endOffset: Int, original: String, replacement: String, reason: String) {
        self.startOffset = startOffset
        self.endOffset = endOffset
        self.original = original
        self.replacement = replacement
        self.reason = reason
    }
}

public struct ParsedSchedule: Equatable, Sendable {
    public var title: String
    public var location: String?
    public var startTime: Date
    public var endTime: Date
    public var allDay: Bool
    public var endInferred: Bool

    public init(
        title: String,
        location: String?,
        startTime: Date,
        endTime: Date,
        allDay: Bool,
        endInferred: Bool = false
    ) {
        self.title = title
        self.location = location
        self.startTime = startTime
        self.endTime = endTime
        self.allDay = allDay
        self.endInferred = endInferred
    }
}

public struct ParseResult: Equatable, Sendable {
    public var status: ParseStatus
    public var originalText: String
    public var data: ParsedSchedule?
    public var entities: [ParseCandidate]
    public var candidates: [ParseCandidate]
    public var warnings: [ParseIssue]
    public var errors: [ParseIssue]
    public var corrections: [ParseCorrection]

    public init(
        status: ParseStatus,
        originalText: String,
        data: ParsedSchedule? = nil,
        entities: [ParseCandidate] = [],
        candidates: [ParseCandidate] = [],
        warnings: [ParseIssue] = [],
        errors: [ParseIssue] = [],
        corrections: [ParseCorrection] = []
    ) {
        self.status = status
        self.originalText = originalText
        self.data = data
        self.entities = entities
        self.candidates = candidates
        self.warnings = warnings
        self.errors = errors
        self.corrections = corrections
    }
}

public struct EntityHint: Equatable, Sendable {
    public var entityType: String
    public var span: Span
    public var source: String

    public init(entityType: String, span: Span, source: String) {
        self.entityType = entityType
        self.span = span
        self.source = source
    }
}

public protocol EntityExtracting {
    func extract(text: String, referenceTime: Date) -> [EntityHint]
}

struct ParseFailure: Error {
    let status: ParseStatus
    let issue: ParseIssue
    let candidates: [ParseCandidate]

    init(_ status: ParseStatus, _ code: String, _ message: String, candidates: [ParseCandidate] = []) {
        self.status = status
        self.issue = ParseIssue(code: code, message: message)
        self.candidates = candidates
    }
}
