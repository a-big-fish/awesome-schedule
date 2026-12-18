import Foundation
import XCTest
@testable import AwesomeScheduleCore

// MARK: - Benchmark fixture decoding

private struct FixtureEntity: Decodable {
    let entityType: String
    let rawText: String
    let startOffset: Int
    let endOffset: Int

    enum CodingKeys: String, CodingKey {
        case entityType = "entity_type"
        case rawText = "raw_text"
        case startOffset = "start_offset"
        case endOffset = "end_offset"
    }
}

private struct FixtureData: Decodable {
    let title: String
    let location: String?
    let startTime: String
    let endTime: String
    let allDay: Bool

    enum CodingKeys: String, CodingKey {
        case title
        case location
        case startTime = "start_time"
        case endTime = "end_time"
        case allDay = "all_day"
    }
}

private struct FixtureCase: Decodable {
    let text: String
    let referenceTime: String
    let timezone: String
    let customLocations: [String]?
    let status: String
    let entities: [FixtureEntity]
    let data: FixtureData?
    let error: String?

    enum CodingKeys: String, CodingKey {
        case text
        case timezone
        case status
        case entities
        case data
        case error
        case referenceTime = "reference_time"
        case customLocations = "custom_locations"
    }
}

private struct EntityKey: Hashable {
    let entityType: String
    let startOffset: Int
    let endOffset: Int
    let rawText: String

    init(_ candidate: ParseCandidate) {
        entityType = candidate.entityType
        startOffset = candidate.startOffset
        endOffset = candidate.endOffset
        rawText = candidate.rawText
    }

    init(_ entity: FixtureEntity) {
        entityType = entity.entityType
        startOffset = entity.startOffset
        endOffset = entity.endOffset
        rawText = entity.rawText
    }
}

private struct SyntheticExtractor: EntityExtracting {
    func extract(text: String, referenceTime: Date) -> [EntityHint] {
        [EntityHint(entityType: "time", span: Span(start: 0, end: 5), source: "synthetic_encoder")]
    }
}

final class ScheduleParserTests: XCTestCase {
    private let shanghai = TimeZone(identifier: "Asia/Shanghai")!
    private let reference = ISO8601.parse("2026-12-02T10:30:00+08:00")!

    // MARK: - Helpers

    private func loadFixtureCases() throws -> [FixtureCase] {
        let bundle = Bundle.module
        let url = bundle.url(
            forResource: "schedule_nlp_benchmark",
            withExtension: "jsonl",
            subdirectory: "Fixtures"
        ) ?? bundle.url(forResource: "schedule_nlp_benchmark", withExtension: "jsonl")
        let fixtureURL = try XCTUnwrap(url, "schedule_nlp_benchmark.jsonl is missing from the test bundle")
        let contents = try String(contentsOf: fixtureURL, encoding: .utf8)
        let decoder = JSONDecoder()
        return try contents.split(whereSeparator: \.isNewline).map { line in
            try decoder.decode(FixtureCase.self, from: Data(line.utf8))
        }
    }

    /// Slices by Unicode scalar offsets, matching the parser's offset contract.
    private func scalarSlice(_ text: String, start: Int, end: Int) -> String {
        let scalars = Array(text.unicodeScalars)
        guard start >= 0, end >= start, end <= scalars.count else { return "" }
        var result = ""
        result.unicodeScalars.append(contentsOf: scalars[start..<end])
        return result
    }

    private func hour(_ date: Date, in zone: TimeZone) -> Int? {
        ISO8601.dateComponents(date, in: zone).hour
    }

    // MARK: - Annotated benchmark

    func testAnnotatedScheduleDataAndSpans() throws {
        let cases = try loadFixtureCases()
        XCTAssertEqual(cases.count, 40, "benchmark fixture should contain 40 annotated cases")
        for (index, sample) in cases.enumerated() {
            let label = "case \(index + 1) \(sample.text)"
            let referenceTime = try XCTUnwrap(ISO8601.parse(sample.referenceTime), "\(label): bad reference_time")
            let zone = try XCTUnwrap(TimeZone(identifier: sample.timezone), "\(label): bad timezone")
            let result = ScheduleParser.parse(
                text: sample.text,
                referenceTime: referenceTime,
                timezone: sample.timezone,
                customLocations: sample.customLocations ?? []
            )
            XCTAssertEqual(result.status.rawValue, sample.status, label)
            guard let expected = sample.data else {
                XCTAssertNil(result.data, label)
                XCTAssertEqual(result.errors.first?.code, sample.error, label)
                continue
            }
            let data = try XCTUnwrap(result.data, label)
            XCTAssertEqual(data.title, expected.title, label)
            XCTAssertEqual(data.location, expected.location, label)
            XCTAssertEqual(ISO8601.format(data.startTime, timeZone: zone), expected.startTime, label)
            XCTAssertEqual(ISO8601.format(data.endTime, timeZone: zone), expected.endTime, label)
            XCTAssertEqual(data.allDay, expected.allDay, label)
            let actual = Set(result.entities.map { EntityKey($0) })
            for entity in sample.entities {
                XCTAssertTrue(
                    actual.contains(EntityKey(entity)),
                    "\(label): missing entity \(entity.entityType) \(entity.rawText)"
                )
            }
        }
    }

    // MARK: - Parser invariants ported from tests/test_schedule_nlp.py

    func testUnicodeCorrectionsAreLocalAndKeepOriginalOffsets() throws {
        let text = "📌下午吧点去吧台用餐"
        let result = ScheduleParser.parse(text: text, referenceTime: reference)
        let data = try XCTUnwrap(result.data)
        XCTAssertEqual(result.corrections.count, 1)
        let fix = try XCTUnwrap(result.corrections.first)
        XCTAssertEqual(fix.original, "吧")
        XCTAssertEqual(fix.replacement, "八")
        XCTAssertEqual(scalarSlice(text, start: fix.startOffset, end: fix.endOffset), "吧")
        XCTAssertEqual(data.location, "吧台")
        for entity in result.entities {
            XCTAssertEqual(
                entity.rawText,
                scalarSlice(text, start: entity.startOffset, end: entity.endOffset)
            )
        }
    }

    func testClockPolicyDefaultDurationAndExplicitTimeOverrides() throws {
        let config = ParserConfig(defaultDuration: 90 * 60, clockPolicy: .pm)
        let ranged = try XCTUnwrap(
            ScheduleParser.parse(text: "七点到八点开会", referenceTime: reference, config: config).data
        )
        XCTAssertEqual(hour(ranged.startTime, in: shanghai), 19)
        XCTAssertEqual(hour(ranged.endTime, in: shanghai), 20)

        let single = ScheduleParser.parse(text: "七点开会", referenceTime: reference, config: config)
        let singleData = try XCTUnwrap(single.data)
        XCTAssertTrue(singleData.endInferred)
        XCTAssertEqual(singleData.endTime.timeIntervalSince(singleData.startTime), TimeInterval(90 * 60))
        XCTAssertTrue(single.warnings.contains { $0.code == "end_inferred" })

        let explicit = ScheduleParser.parse(
            text: "上午十一点到一点开会",
            referenceTime: reference,
            config: ParserConfig(allowNoonRollover: false)
        )
        XCTAssertEqual(explicit.status, .rejected)
    }

    func testSoonWithSpokenClockUsesNextMatchingTime() throws {
        let cases: [(text: String, reference: String, expected: String)] = [
            ("过会儿1点开会", "2026-12-03T09:00:00+08:00", "2026-12-03T13:00:00+08:00"),
            ("过一会儿10点开会", "2026-12-03T09:00:00+08:00", "2026-12-03T10:00:00+08:00"),
            ("等会儿一点开会", "2026-12-03T23:00:00+08:00", "2026-12-04T01:00:00+08:00"),
            ("待会儿12点开会", "2026-12-03T09:00:00+08:00", "2026-12-03T12:00:00+08:00"),
        ]
        for sample in cases {
            let referenceTime = try XCTUnwrap(ISO8601.parse(sample.reference), sample.text)
            let result = ScheduleParser.parse(text: sample.text, referenceTime: referenceTime)
            let data = try XCTUnwrap(result.data, sample.text)
            XCTAssertEqual(ISO8601.format(data.startTime, timeZone: shanghai), sample.expected, sample.text)
            XCTAssertEqual(data.title, "开会", sample.text)
            XCTAssertTrue(result.warnings.contains { $0.code == "nearest_clock" }, sample.text)
        }
    }

    func testSoonWithoutAClockRequestsConfirmation() {
        let result = ScheduleParser.parse(text: "等会儿开会", referenceTime: reference)
        XCTAssertEqual(result.status, .ambiguous)
        XCTAssertEqual(result.errors.first?.code, "vague_time")
    }

    func testThisWeekEveryDayIsAMultiDayTask() throws {
        let referenceTime = try XCTUnwrap(ISO8601.parse("2026-12-09T10:00:00+08:00"))
        let result = ScheduleParser.parse(
            text: "这周每天都使用claude润色开题报告",
            referenceTime: referenceTime
        )
        XCTAssertEqual(result.status, .success)
        let data = try XCTUnwrap(result.data)
        XCTAssertEqual(data.title, "使用claude润色开题报告")
        XCTAssertEqual(ISO8601.format(data.startTime, timeZone: shanghai), "2026-12-07T00:00:00+08:00")
        XCTAssertEqual(ISO8601.format(data.endTime, timeZone: shanghai), "2026-12-14T00:00:00+08:00")
        XCTAssertTrue(data.allDay)
        XCTAssertTrue(result.warnings.contains { $0.code == "long_task" })
    }

    func testThisWeekEveryDayWithATimeIsOneLongTask() throws {
        let referenceTime = try XCTUnwrap(ISO8601.parse("2026-12-09T10:00:00+08:00"))
        let result = ScheduleParser.parse(text: "这周每天19点到20点开会", referenceTime: referenceTime)
        XCTAssertEqual(result.status, .success)
        let data = try XCTUnwrap(result.data)
        XCTAssertEqual(ISO8601.format(data.startTime, timeZone: shanghai), "2026-12-07T19:00:00+08:00")
        XCTAssertEqual(ISO8601.format(data.endTime, timeZone: shanghai), "2026-12-13T20:00:00+08:00")
    }

    func testDSTCrossChecksWallClock() {
        let cases: [(text: String, code: String)] = [
            ("2026年3月8日02:30开会", "invalid_local_clock"),
            ("2026年11月1日01:30开会", "ambiguous_local_clock"),
        ]
        for sample in cases {
            let result = ScheduleParser.parse(
                text: sample.text,
                referenceTime: reference,
                timezone: "America/New_York"
            )
            XCTAssertNil(result.data, sample.text)
            XCTAssertEqual(result.errors.first?.code, sample.code, sample.text)
        }
    }

    func testPlaceScoresHaveNoDuplicateFeaturesAndConflictIsStructured() throws {
        let combined = ScheduleParser.parse(
            text: "下午三点在天府三街十二楼会议室AB开会",
            referenceTime: reference
        )
        let candidate = try XCTUnwrap(combined.entities.first { $0.entityType == "location" })
        XCTAssertEqual(candidate.features.count, Set(candidate.features).count)
        XCTAssertEqual(candidate.sources.count, Set(candidate.sources).count)
        let weights = ParserConfig().weights
        for feature in candidate.features {
            XCTAssertNotNil(weights[feature], "unknown place feature \(feature)")
        }
        XCTAssertEqual(candidate.score, candidate.features.reduce(0) { $0 + (weights[$1] ?? 0) })
        XCTAssertEqual(candidate.normalizedValue, "天府三街十二楼会议室AB")

        let clash = ScheduleParser.parse(
            text: "下午三点开会，地点是望京，地址是中关村",
            referenceTime: reference
        )
        XCTAssertEqual(clash.status, .ambiguous)
        XCTAssertEqual(clash.errors.first?.code, "ambiguous_location")
        let values = Set(clash.candidates.filter { !$0.rejected }.map { $0.normalizedValue })
        XCTAssertTrue(values.contains("望京"))
        XCTAssertTrue(values.contains("中关村"))
    }

    func testEncoderSeamAcceptsHintsWithoutDelegatingTimeValidation() {
        let result = ScheduleParser.parse(
            text: "下午三点开会",
            referenceTime: reference,
            extractor: SyntheticExtractor()
        )
        XCTAssertEqual(result.status, .success)
        XCTAssertTrue(result.entities.first?.sources.contains("synthetic_encoder") ?? false)
    }

    func testRangeAroundVerbAndTitleAroundTime() throws {
        let aroundVerb = try XCTUnwrap(
            ScheduleParser.parse(text: "12/20下午三点开会到四点", referenceTime: reference).data
        )
        XCTAssertEqual(aroundVerb.title, "开会")
        let start = ISO8601.dateComponents(aroundVerb.startTime, in: shanghai)
        let end = ISO8601.dateComponents(aroundVerb.endTime, in: shanghai)
        XCTAssertEqual(start.day, 20)
        XCTAssertEqual(start.hour, 15)
        XCTAssertEqual(end.hour, 16)

        let aroundTime = ScheduleParser.parse(text: "和张三今天下午三点讨论项目", referenceTime: reference)
        let aroundTimeData = try XCTUnwrap(aroundTime.data)
        XCTAssertEqual(aroundTimeData.title, "和张三讨论项目")
        XCTAssertEqual(
            aroundTime.entities.filter { $0.entityType == "title" }.map { $0.rawText },
            ["和张三", "讨论项目"]
        )

        let filler = try XCTUnwrap(
            ScheduleParser.parse(
                text: "明天下午三点到四点需要在天府三街十二楼会议室AB开会",
                referenceTime: reference
            ).data
        )
        XCTAssertEqual(filler.title, "开会")
    }

    func testSpokenTaskRanges() throws {
        let title = "看一下额度能不能上调一点"
        let config = ParserConfig(
            workdayStart: TimeOfDay(hour: 9, minute: 30),
            workdayEnd: TimeOfDay(hour: 17, minute: 0)
        )
        let cases: [(phrase: String, first: Int, last: Int)] = [
            ("明后天", 3, 4),
            ("明天后天", 3, 4),
            ("这两天", 2, 3),
            ("这周", 2, 6),
        ]
        for sample in cases {
            let result = ScheduleParser.parse(
                text: sample.phrase + title,
                referenceTime: reference,
                config: config
            )
            XCTAssertEqual(result.status, .success, sample.phrase)
            let data = try XCTUnwrap(result.data, sample.phrase)
            XCTAssertEqual(data.title, title, sample.phrase)
            let expectedStart = try XCTUnwrap(
                ISO8601.wallDate(
                    year: 2026, month: 12, day: sample.first,
                    hour: 9, minute: 30, second: 0, in: shanghai
                )
            )
            let expectedEnd = try XCTUnwrap(
                ISO8601.wallDate(
                    year: 2026, month: 12, day: sample.last,
                    hour: 17, minute: 0, second: 0, in: shanghai
                )
            )
            XCTAssertEqual(data.startTime, expectedStart, sample.phrase)
            XCTAssertEqual(data.endTime, expectedEnd, sample.phrase)
            XCTAssertFalse(data.allDay, sample.phrase)
        }
    }

    // MARK: - Timezone validation

    func testInvalidTimezoneIsRejected() {
        let result = ScheduleParser.parse(
            text: "明天下午三点开会",
            referenceTime: reference,
            timezone: "Not/AZone"
        )
        XCTAssertEqual(result.status, .rejected)
        XCTAssertEqual(result.errors.first?.code, "invalid_timezone")
    }
}
