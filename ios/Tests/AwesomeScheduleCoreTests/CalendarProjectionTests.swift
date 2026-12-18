import Foundation
import XCTest
@testable import AwesomeScheduleCore

final class CalendarProjectionTests: XCTestCase {
    private struct ProjectionFixture: Decodable {
        let now: String
        let workdayStart: String
        let workdayEnd: String
        let events: [Event]
        let days: [String: [[JSONValue]]]
        let overdue: [String]

        enum CodingKeys: String, CodingKey {
            case now
            case workdayStart = "workday_start"
            case workdayEnd = "workday_end"
            case events
            case days
            case overdue
        }
    }

    private func loadFixture() throws -> ProjectionFixture {
        let url = Bundle.module.url(
            forResource: "calendar_projection_v1",
            withExtension: "json",
            subdirectory: "Fixtures"
        ) ?? Bundle.module.url(forResource: "calendar_projection_v1", withExtension: "json")
        let fixtureURL = try XCTUnwrap(url, "calendar_projection_v1.json is missing from the test bundle")
        let data = try Data(contentsOf: fixtureURL)
        return try JSONDecoder().decode(ProjectionFixture.self, from: data)
    }

    func testProjectionMatchesFixture() throws {
        let fixture = try loadFixture()
        let now = try XCTUnwrap(ISO8601.parse(fixture.now))
        let workStart = try XCTUnwrap(TimeOfDay.parse(fixture.workdayStart))
        let workEnd = try XCTUnwrap(TimeOfDay.parse(fixture.workdayEnd))

        for key in fixture.days.keys.sorted() {
            let expected = try XCTUnwrap(fixture.days[key])
            let day = try XCTUnwrap(
                ISO8601.parseDate(key, timeZone: CalendarProjection.displayZone),
                "invalid fixture day \(key)"
            )
            let segments = CalendarProjection.forDay(
                events: fixture.events,
                day: day,
                workStart: workStart,
                workEnd: workEnd
            )
            let actual = segments.map { segment -> [JSONValue] in
                [
                    .string(segment.event.id),
                    .number(Double(segment.startMinute)),
                    .number(Double(segment.endMinute)),
                    .bool(segment.event.completedAt != nil),
                ]
            }
            XCTAssertEqual(actual, expected, "projection mismatch for \(key)")
        }

        let overdue = CalendarProjection.overdue(events: fixture.events, now: now).map(\.id)
        XCTAssertEqual(overdue, fixture.overdue)
    }

    func testLanesPlacePacksOverlapsIntoColumns() {
        let intervals = [
            LaneInterval(start: 0, end: 60),
            LaneInterval(start: 30, end: 90),
            LaneInterval(start: 45, end: 120),
            LaneInterval(start: 200, end: 260),
        ]
        var lanes = [Int](repeating: -1, count: intervals.count)
        let groups = CalendarLanes.place(intervals: intervals, order: { $0 < $1 }, result: &lanes)

        XCTAssertEqual(lanes, [0, 1, 2, 0])
        XCTAssertEqual(groups, [
            LaneGroup(first: 0, last: 3, count: 3),
            LaneGroup(first: 3, last: 4, count: 1),
        ])
    }

    func testLanesWidthsShareAvailableSpace() {
        XCTAssertEqual(CalendarLanes.widths(desired: [100, 100, 100], available: 300, gap: 10), [93, 93, 93])
        XCTAssertEqual(CalendarLanes.widths(desired: [40, 200], available: 300, gap: 10), [40, 145])
        XCTAssertEqual(CalendarLanes.widths(desired: [100, 100], available: 50, gap: 10), [20, 20])
        XCTAssertEqual(CalendarLanes.widths(desired: [], available: 300, gap: 10), [])
    }

    func testPriorityBoostOnlyAppliesToSpanningActiveEvents() {
        let now = Date(timeIntervalSince1970: 1_800_000_000)
        let end = now.addingTimeInterval(2 * 3600)

        let plain = CalendarPriority.at(base: 10, spansDays: false, inactive: false, end: end, now: now)
        XCTAssertEqual(plain, PriorityState(level: 10, urgent: false, nextChange: nil))

        let inactive = CalendarPriority.at(base: 10, spansDays: true, inactive: true, end: end, now: now)
        XCTAssertEqual(inactive, PriorityState(level: 10, urgent: false, nextChange: nil))

        let urgent = CalendarPriority.at(base: 10, spansDays: true, inactive: false, end: end, now: now)
        XCTAssertEqual(urgent, PriorityState(level: 20, urgent: true, nextChange: end))

        let expired = CalendarPriority.at(base: 10, spansDays: true, inactive: false, end: now, now: now)
        XCTAssertEqual(expired, PriorityState(level: 10, urgent: false, nextChange: nil))
    }

    func testPriorityLevelsFollowRemainingTime() {
        let now = Date(timeIntervalSince1970: 1_800_000_000)

        let twoDays = CalendarPriority.at(
            base: 10,
            spansDays: true,
            inactive: false,
            end: now.addingTimeInterval(48 * 3600),
            now: now
        )
        XCTAssertEqual(twoDays.level, 12)
        XCTAssertFalse(twoDays.urgent)
        XCTAssertEqual(twoDays.nextChange, now.addingTimeInterval(48 * 3600 - 24 * 3600))

        let twelveHours = CalendarPriority.at(
            base: 10,
            spansDays: true,
            inactive: false,
            end: now.addingTimeInterval(12 * 3600),
            now: now
        )
        XCTAssertEqual(twelveHours.level, 14)
        XCTAssertFalse(twelveHours.urgent)
        XCTAssertEqual(twelveHours.nextChange, now.addingTimeInterval(12 * 3600 - 6 * 3600))

        let tenDays = CalendarPriority.at(
            base: 10,
            spansDays: true,
            inactive: false,
            end: now.addingTimeInterval(10 * 86400),
            now: now
        )
        XCTAssertEqual(tenDays.level, 10)
        XCTAssertFalse(tenDays.urgent)
        XCTAssertEqual(tenDays.nextChange, now.addingTimeInterval(10 * 86400 - 7 * 86400))
    }

    func testPriorityClampsToScale() {
        XCTAssertEqual(CalendarPriority.clamp(0), 1)
        XCTAssertEqual(CalendarPriority.clamp(21), 20)
        XCTAssertEqual(CalendarPriority.clamp(13), 13)
    }

    func testPriorityUsesSegmentSpan() {
        let now = Date(timeIntervalSince1970: 1_800_000_000)
        let event = Event(
            id: "span",
            title: "跨天",
            priority: 10,
            startAt: now.addingTimeInterval(-3600),
            endAt: now.addingTimeInterval(3600)
        )
        let segment = CalendarSegment(
            event: event,
            startMinute: 0,
            endMinute: 60,
            before: true,
            after: false,
            startsAt: event.startAt,
            endsAt: event.endAt
        )
        let state = CalendarPriority.at(segment: segment, now: now)
        XCTAssertEqual(state, PriorityState(level: 20, urgent: true, nextChange: event.endAt))
    }
}
