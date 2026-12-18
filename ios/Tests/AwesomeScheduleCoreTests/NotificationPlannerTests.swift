import Foundation
import XCTest
@testable import AwesomeScheduleCore

final class NotificationPlannerTests: XCTestCase {
    private func date(_ value: String) throws -> Date {
        try XCTUnwrap(ISO8601.parse(value), "invalid date \(value)")
    }

    private func event(
        id: String,
        start: Date,
        end: Date,
        offsets: [Int],
        repeatWeekdays: [Int] = [],
        completedAt: Date? = nil,
        cancelledAt: Date? = nil
    ) -> Event {
        Event(
            id: id,
            title: id,
            startAt: start,
            endAt: end,
            timezone: "Asia/Shanghai",
            repeatWeekdays: repeatWeekdays,
            reminderOffsetsMinutes: offsets,
            completedAt: completedAt,
            cancelledAt: cancelledAt
        )
    }

    func testNonRepeatingEventProducesAllowedTriggers() throws {
        let now = try date("2026-12-01T08:00:00+08:00")
        let start = try date("2026-12-01T09:00:00+08:00")
        let end = try date("2026-12-01T10:00:00+08:00")
        let horizonEnd = now.addingTimeInterval(30 * 86400)
        let item = event(id: "evt", start: start, end: end, offsets: [0, 10, 30, 60, 180, 1440])

        let plan = NotificationPlanner.plan(
            events: [item],
            owner: "fixture",
            now: now,
            horizonDays: 30,
            capacity: 60
        )

        XCTAssertFalse(plan.limited)
        XCTAssertEqual(plan.coverageUntil, horizonEnd)
        XCTAssertEqual(plan.items.map(\.offsetMinutes), [30, 10, 0])
        XCTAssertEqual(plan.items.map(\.trigger), [
            start.addingTimeInterval(-30 * 60),
            start.addingTimeInterval(-10 * 60),
            start,
        ])
        XCTAssertEqual(plan.items.map(\.key), [
            "fixture/evt/30",
            "fixture/evt/10",
            "fixture/evt/0",
        ])
        XCTAssertTrue(plan.items.allSatisfy { $0.eventID == "evt" })
        XCTAssertTrue(plan.items.allSatisfy { $0.occurrenceDay == nil })
    }

    func testCompletedAndCancelledEventsAreExcluded() throws {
        let now = try date("2026-12-01T08:00:00+08:00")
        let start = try date("2026-12-01T09:00:00+08:00")
        let end = try date("2026-12-01T10:00:00+08:00")
        let completed = event(
            id: "done",
            start: start,
            end: end,
            offsets: [0],
            completedAt: try date("2026-12-01T07:00:00+08:00")
        )
        let cancelled = event(
            id: "cancelled",
            start: start,
            end: end,
            offsets: [0],
            cancelledAt: try date("2026-12-01T07:00:00+08:00")
        )

        let plan = NotificationPlanner.plan(
            events: [completed, cancelled],
            owner: "fixture",
            now: now,
            horizonDays: 30,
            capacity: 60
        )

        XCTAssertTrue(plan.items.isEmpty)
        XCTAssertFalse(plan.limited)
        XCTAssertEqual(plan.coverageUntil, now.addingTimeInterval(30 * 86400))
    }

    func testUnsupportedOffsetsAreFilteredOut() throws {
        let now = try date("2026-12-01T08:00:00+08:00")
        let start = try date("2026-12-01T09:00:00+08:00")
        let end = try date("2026-12-01T10:00:00+08:00")
        let item = event(id: "evt", start: start, end: end, offsets: [5, 15, 45, 0, 10])

        let plan = NotificationPlanner.plan(
            events: [item],
            owner: "fixture",
            now: now,
            horizonDays: 30,
            capacity: 60
        )

        XCTAssertEqual(plan.items.map(\.offsetMinutes), [10, 0])
        XCTAssertEqual(Set(plan.items.map(\.offsetMinutes)), Set([0, 10]))
    }

    func testRepeatingEventProducesOccurrencesWithinHorizon() throws {
        let now = try date("2026-12-01T08:00:00+08:00")
        let start = try date("2026-12-01T09:00:00+08:00")
        let end = try date("2026-12-01T10:00:00+08:00")
        let item = event(
            id: "rep",
            start: start,
            end: end,
            offsets: [0],
            repeatWeekdays: [1, 3]
        )

        let plan = NotificationPlanner.plan(
            events: [item],
            owner: "fixture",
            now: now,
            horizonDays: 7,
            capacity: 60
        )

        XCTAssertEqual(plan.items.map(\.eventID), ["rep~2026-12-01", "rep~2026-12-03"])
        XCTAssertEqual(plan.items.map(\.occurrenceDay), ["2026-12-01", "2026-12-03"] as [String?])
        XCTAssertEqual(plan.items.map(\.key), [
            "fixture/rep~2026-12-01/0",
            "fixture/rep~2026-12-03/0",
        ])
        XCTAssertEqual(plan.items.map(\.trigger), [
            try date("2026-12-01T09:00:00+08:00"),
            try date("2026-12-03T09:00:00+08:00"),
        ])
    }

    func testCapacityLimitsItemsAndCoverage() throws {
        let now = try date("2026-12-01T08:00:00+08:00")
        let start = try date("2026-12-01T09:00:00+08:00")
        let end = try date("2026-12-01T10:00:00+08:00")
        let item = event(id: "evt", start: start, end: end, offsets: [0, 10, 30])

        let plan = NotificationPlanner.plan(
            events: [item],
            owner: "fixture",
            now: now,
            horizonDays: 30,
            capacity: 2
        )

        XCTAssertTrue(plan.limited)
        XCTAssertEqual(plan.items.count, 2)
        XCTAssertEqual(plan.items.map(\.offsetMinutes), [30, 10])
        XCTAssertEqual(plan.coverageUntil, plan.items.last?.trigger)
        XCTAssertEqual(plan.coverageUntil, start.addingTimeInterval(-10 * 60))
    }

    func testCoverageReachesHorizonWhenNotLimited() throws {
        let now = try date("2026-12-01T08:00:00+08:00")
        let start = try date("2026-12-01T09:00:00+08:00")
        let end = try date("2026-12-01T10:00:00+08:00")
        let item = event(id: "evt", start: start, end: end, offsets: [0, 10, 30])

        let plan = NotificationPlanner.plan(
            events: [item],
            owner: "fixture",
            now: now,
            horizonDays: 30,
            capacity: 60
        )

        XCTAssertFalse(plan.limited)
        XCTAssertEqual(plan.items.count, 3)
        XCTAssertEqual(plan.coverageUntil, now.addingTimeInterval(30 * 86400))
    }

    func testKeysAreStableAndUnique() throws {
        let now = try date("2026-12-01T08:00:00+08:00")
        let start = try date("2026-12-01T09:00:00+08:00")
        let end = try date("2026-12-01T10:00:00+08:00")
        let first = event(id: "a", start: start, end: end, offsets: [0, 10])
        let second = event(id: "b", start: start, end: end, offsets: [0, 10])

        let plan = NotificationPlanner.plan(
            events: [first, second],
            owner: "fixture",
            now: now,
            horizonDays: 30,
            capacity: 60
        )
        let repeated = NotificationPlanner.plan(
            events: [first, second],
            owner: "fixture",
            now: now,
            horizonDays: 30,
            capacity: 60
        )

        XCTAssertEqual(plan.items.map(\.key), repeated.items.map(\.key))
        XCTAssertEqual(Set(plan.items.map(\.key)).count, plan.items.count)
        XCTAssertTrue(plan.items.allSatisfy { $0.key == "fixture/\($0.eventID)/\($0.offsetMinutes)" })
        XCTAssertEqual(plan.items.count, 4)
    }

    func testEventsOutsideHorizonAreIgnored() throws {
        let now = try date("2026-12-01T08:00:00+08:00")
        let start = try date("2027-01-05T09:00:00+08:00")
        let end = try date("2027-01-05T10:00:00+08:00")
        let item = event(id: "late", start: start, end: end, offsets: [0])

        let plan = NotificationPlanner.plan(
            events: [item],
            owner: "fixture",
            now: now,
            horizonDays: 30,
            capacity: 60
        )

        XCTAssertTrue(plan.items.isEmpty)
    }
}
