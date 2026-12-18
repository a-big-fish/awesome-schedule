import Foundation
import XCTest
@testable import AwesomeScheduleCore

final class SyncTests: XCTestCase {
    private let eventID = "fde6fc38-cfaa-53a0-9182-45b0d7f5f4e8"
    private let operationID = "00000000-0000-4000-8000-000000000001"

    private func decode(_ json: String) throws -> JSONValue {
        try JSONDecoder().decode(JSONValue.self, from: Data(json.utf8))
    }

    // MARK: - Deterministic identifiers

    func testCalendarEventIDMatchesPRDVector() {
        let id = UUID5.calendarEventID(owner: "fixture", operationID: operationID)
        XCTAssertEqual(id.uuidString.lowercased(), eventID)
    }

    // MARK: - Sync request bodies (PRD §8.2.1)

    func testSyncRequestBodiesMatchPRD() throws {
        let baseFields: [String: JSONValue] = [
            "title": .string("整理笔记"),
            "type": .string("personal"),
            "start_at": .string("2026-12-03T09:30:00+08:00"),
            "end_at": .string("2026-12-04T17:00:00+08:00"),
            "timezone": .string("Asia/Shanghai"),
        ]
        let editedFields: [String: JSONValue] = [
            "title": .string("整理会议笔记"),
            "type": .string("personal"),
            "start_at": .string("2026-12-03T09:30:00+08:00"),
            "end_at": .string("2026-12-04T17:00:00+08:00"),
            "timezone": .string("Asia/Shanghai"),
        ]

        let create = CalendarSyncCommand(
            action: .create,
            eventId: eventID,
            event: CalendarEventInput(fields: baseFields)
        )
        let edit = CalendarSyncCommand(
            action: .edit,
            eventId: eventID,
            event: CalendarEventInput(fields: editedFields),
            baseEvent: CalendarEventInput(fields: baseFields)
        )
        let priority = CalendarSyncCommand(
            action: .priority,
            eventId: eventID,
            priority: 13,
            priorityScale: 20
        )
        let completion = CalendarSyncCommand(
            action: .completion,
            eventId: eventID,
            completed: true,
            completionNote: "已整理"
        )
        let restore = CalendarSyncCommand(
            action: .completion,
            eventId: eventID,
            completed: false
        )
        let delete = CalendarSyncCommand(action: .delete, eventId: eventID)

        let expected: [(CalendarSyncCommand, String)] = [
            (
                create,
                #"{"action":"create","event":{"title":"整理笔记","type":"personal","start_at":"2026-12-03T09:30:00+08:00","end_at":"2026-12-04T17:00:00+08:00","timezone":"Asia/Shanghai"},"event_id":"fde6fc38-cfaa-53a0-9182-45b0d7f5f4e8"}"#
            ),
            (
                edit,
                #"{"action":"edit","base_event":{"title":"整理笔记","type":"personal","start_at":"2026-12-03T09:30:00+08:00","end_at":"2026-12-04T17:00:00+08:00","timezone":"Asia/Shanghai"},"event":{"title":"整理会议笔记","type":"personal","start_at":"2026-12-03T09:30:00+08:00","end_at":"2026-12-04T17:00:00+08:00","timezone":"Asia/Shanghai"},"event_id":"fde6fc38-cfaa-53a0-9182-45b0d7f5f4e8"}"#
            ),
            (
                priority,
                #"{"action":"priority","priority":13,"priority_scale":20,"event_id":"fde6fc38-cfaa-53a0-9182-45b0d7f5f4e8"}"#
            ),
            (
                completion,
                #"{"action":"completion","completed":true,"completion_note":"已整理","event_id":"fde6fc38-cfaa-53a0-9182-45b0d7f5f4e8"}"#
            ),
            (
                restore,
                #"{"action":"completion","completed":false,"event_id":"fde6fc38-cfaa-53a0-9182-45b0d7f5f4e8"}"#
            ),
            (
                delete,
                #"{"action":"delete","event_id":"fde6fc38-cfaa-53a0-9182-45b0d7f5f4e8"}"#
            ),
        ]

        for (command, json) in expected {
            let expectedValue = try decode(json)
            XCTAssertEqual(command.encode(), expectedValue)
        }
    }

    func testCreateInputIncludesRequiredFieldsAndOmitsEventType() throws {
        let start = try XCTUnwrap(ISO8601.parse("2026-12-03T09:30:00+08:00"))
        let end = try XCTUnwrap(ISO8601.parse("2026-12-04T17:00:00+08:00"))
        let input = CalendarEventInput.create(
            title: "整理笔记",
            type: "personal",
            startAt: start,
            endAt: end,
            timezone: "Asia/Shanghai"
        )
        let encoded = input.encode()

        XCTAssertEqual(encoded["title"], JSONValue.string("整理笔记"))
        XCTAssertEqual(encoded["type"], JSONValue.string("personal"))
        XCTAssertEqual(encoded["start_at"], JSONValue.string("2026-12-03T09:30:00+08:00"))
        XCTAssertEqual(encoded["end_at"], JSONValue.string("2026-12-04T17:00:00+08:00"))
        XCTAssertEqual(encoded["timezone"], JSONValue.string("Asia/Shanghai"))
        XCTAssertNil(encoded["event_type"])
        XCTAssertEqual(encoded["all_day"], JSONValue.bool(false))
        XCTAssertEqual(encoded["skip_weekends"], JSONValue.bool(false))
        XCTAssertEqual(encoded["workday_only"], JSONValue.bool(false))
        XCTAssertEqual(encoded["repeat_weekdays"], JSONValue.array([]))
        XCTAssertEqual(encoded["reminder_offsets_minutes"], JSONValue.array([]))
        XCTAssertEqual(encoded["reference_links"], JSONValue.array([]))
    }

    func testExplicitNullIsPreservedAndOmittedKeyIsAbsent() throws {
        let withNull = CalendarEventInput(fields: [
            "title": JSONValue.string("整理笔记"),
            "note": JSONValue.null,
        ])
        let encodedNull = withNull.encode()
        XCTAssertEqual(encodedNull["note"], JSONValue.null)
        XCTAssertNotNil(encodedNull["note"])

        let without = CalendarEventInput(fields: [
            "title": JSONValue.string("整理笔记"),
        ])
        let encodedWithout = without.encode()
        XCTAssertNil(encodedWithout["note"])

        let edit = CalendarSyncCommand(
            action: .edit,
            eventId: eventID,
            event: withNull,
            baseEvent: without
        )
        let encodedEdit = edit.encode()
        XCTAssertEqual(encodedEdit["event"]?["note"], JSONValue.null)
        XCTAssertNil(encodedEdit["base_event"]?["note"])
    }

    // MARK: - Outbox

    func testOutboxEnforcesCapacity() throws {
        var outbox = Outbox()
        let createdAt = Date(timeIntervalSince1970: 1_800_000_000)
        for index in 0..<Outbox.maxOperations {
            try outbox.enqueue(
                id: "op-\(index)",
                command: .object([
                    "action": .string("delete"),
                    "event_id": .string("e-\(index)"),
                ]),
                createdAt: createdAt
            )
        }
        XCTAssertEqual(outbox.operations.count, 200)

        XCTAssertThrowsError(
            try outbox.enqueue(
                id: "op-overflow",
                command: .object([
                    "action": .string("delete"),
                    "event_id": .string("e-overflow"),
                ]),
                createdAt: createdAt
            )
        ) { error in
            XCTAssertEqual(error as? OutboxError, OutboxError.full)
        }
        XCTAssertEqual(outbox.operations.count, 200)
    }

    func testOutboxNextSkipsFailedOperations() {
        let createdAt = Date(timeIntervalSince1970: 1_800_000_000)
        let failed = OutboxOperation(
            id: "failed",
            command: .object(["action": .string("delete"), "event_id": .string("a")]),
            createdAt: createdAt,
            state: .failed
        )
        let pending = OutboxOperation(
            id: "pending",
            command: .object(["action": .string("delete"), "event_id": .string("b")]),
            createdAt: createdAt
        )
        let outbox = Outbox(operations: [failed, pending])
        XCTAssertEqual(outbox.next()?.id, "pending")
    }

    func testOutboxAcknowledgeValidatesReceiptAndRemovesOperation() throws {
        let createdAt = Date(timeIntervalSince1970: 1_800_000_000)
        let command = JSONValue.object([
            "action": .string("create"),
            "event_id": .string("a"),
        ])
        var outbox = Outbox()
        try outbox.enqueue(id: "op-1", command: command, createdAt: createdAt)

        XCTAssertThrowsError(
            try outbox.acknowledge(
                operationID: "op-1",
                receipt: .object(["operation_id": .string("other")])
            )
        ) { error in
            XCTAssertEqual(error as? OutboxError, OutboxError.invalidReceipt)
        }
        XCTAssertThrowsError(
            try outbox.acknowledge(
                operationID: "op-1",
                receipt: .object(["operation_id": .string("op-1")])
            )
        ) { error in
            XCTAssertEqual(error as? OutboxError, OutboxError.invalidReceipt)
        }
        XCTAssertThrowsError(
            try outbox.acknowledge(
                operationID: "missing",
                receipt: .object(["event": .object([:])])
            )
        ) { error in
            XCTAssertEqual(error as? OutboxError, OutboxError.missingOperation)
        }
        XCTAssertEqual(outbox.operations.count, 1)

        let receipt = JSONValue.object([
            "operation_id": .string("op-1"),
            "event": .object(["id": .string("a")]),
        ])
        let returned = try outbox.acknowledge(operationID: "op-1", receipt: receipt)
        XCTAssertEqual(returned, receipt)
        XCTAssertTrue(outbox.operations.isEmpty)

        var deleteOutbox = Outbox()
        try deleteOutbox.enqueue(
            id: "op-2",
            command: .object(["action": .string("delete"), "event_id": .string("b")]),
            createdAt: createdAt
        )
        let deleteReceipt = JSONValue.object([
            "operation_id": .string("op-2"),
            "deleted_id": .string("b"),
        ])
        XCTAssertNoThrow(try deleteOutbox.acknowledge(operationID: "op-2", receipt: deleteReceipt))
        XCTAssertTrue(deleteOutbox.operations.isEmpty)
    }

    func testOutboxFailMarksSameResourceOperations() {
        let createdAt = Date(timeIntervalSince1970: 1_800_000_000)
        let commandA = JSONValue.object([
            "action": .string("edit"),
            "event_id": .string("a"),
        ])
        let commandB = JSONValue.object([
            "action": .string("edit"),
            "event_id": .string("b"),
        ])
        var outbox = Outbox(operations: [
            OutboxOperation(id: "op-1", command: commandA, createdAt: createdAt),
            OutboxOperation(id: "op-2", command: commandA, createdAt: createdAt),
            OutboxOperation(id: "op-3", command: commandB, createdAt: createdAt),
        ])

        outbox.fail(operationID: "op-1", status: 409, message: "时间重叠")

        XCTAssertEqual(outbox.operations.map(\.state.rawValue), ["failed", "failed", "pending"])
        XCTAssertEqual(outbox.operations[0].status, 409)
        XCTAssertEqual(outbox.operations[0].error, "时间重叠")
        XCTAssertEqual(outbox.operations[1].status, 409)
        XCTAssertEqual(outbox.operations[1].error, "时间重叠")
        XCTAssertNil(outbox.operations[2].status)
        XCTAssertNil(outbox.operations[2].error)
    }

    func testRetryOverlappingEditOnlyRetriesEditOnce() {
        let createdAt = Date(timeIntervalSince1970: 1_800_000_000)
        let editCommand = JSONValue.object([
            "action": .string("edit"),
            "event_id": .string("a"),
            "event": .object(["title": .string("A")]),
        ])
        var outbox = Outbox(operations: [
            OutboxOperation(id: "edit", command: editCommand, createdAt: createdAt),
        ])

        XCTAssertTrue(outbox.retryOverlappingEdit(operationID: "edit", status: 409, titles: ["重叠"]))
        XCTAssertEqual(outbox.operations[0].command["confirm_overlap"], JSONValue.bool(true))
        XCTAssertFalse(outbox.retryOverlappingEdit(operationID: "edit", status: 409, titles: ["重叠"]))
        XCTAssertFalse(outbox.retryOverlappingEdit(operationID: "edit", status: 400, titles: ["重叠"]))
        XCTAssertFalse(outbox.retryOverlappingEdit(operationID: "edit", status: 409, titles: []))
        XCTAssertFalse(outbox.retryOverlappingEdit(operationID: "missing", status: 409, titles: ["重叠"]))

        var createOutbox = Outbox(operations: [
            OutboxOperation(
                id: "create",
                command: .object(["action": .string("create"), "event_id": .string("a")]),
                createdAt: createdAt
            ),
        ])
        XCTAssertFalse(createOutbox.retryOverlappingEdit(operationID: "create", status: 409, titles: ["重叠"]))
    }

    func testOutboxProjectionAppliesOperationsInOrderAndSkipsFailed() {
        let t1 = Date(timeIntervalSince1970: 1_800_000_000)
        let t2 = t1.addingTimeInterval(60)
        let t3 = t1.addingTimeInterval(120)
        let t4 = t1.addingTimeInterval(180)
        let t5 = t1.addingTimeInterval(240)

        let existing = Event(
            id: "a",
            title: "A",
            priority: 10,
            startAt: t1,
            endAt: t2
        )
        let removed = Event(
            id: "b",
            title: "B",
            startAt: t1,
            endAt: t2
        )

        let operations = [
            OutboxOperation(
                id: "create",
                command: .object([
                    "action": .string("create"),
                    "event_id": .string("c"),
                    "event": .object([
                        "title": .string("C"),
                        "type": .string("personal"),
                        "start_at": .string(ISO8601.format(t1)),
                        "end_at": .string(ISO8601.format(t2)),
                        "timezone": .string("Asia/Shanghai"),
                    ]),
                ]),
                createdAt: t1
            ),
            OutboxOperation(
                id: "edit",
                command: .object([
                    "action": .string("edit"),
                    "event_id": .string("a"),
                    "event": .object(["title": .string("A2")]),
                ]),
                createdAt: t2
            ),
            OutboxOperation(
                id: "completion",
                command: .object([
                    "action": .string("completion"),
                    "event_id": .string("a"),
                    "completed": .bool(true),
                    "completion_note": .string("done"),
                ]),
                createdAt: t3
            ),
            OutboxOperation(
                id: "priority",
                command: .object([
                    "action": .string("priority"),
                    "event_id": .string("a"),
                    "priority": .number(13),
                ]),
                createdAt: t4
            ),
            OutboxOperation(
                id: "delete",
                command: .object([
                    "action": .string("delete"),
                    "event_id": .string("b"),
                ]),
                createdAt: t5
            ),
            OutboxOperation(
                id: "failed-delete",
                command: .object([
                    "action": .string("delete"),
                    "event_id": .string("c"),
                ]),
                createdAt: t5,
                state: .failed
            ),
        ]

        let projected = OutboxProjection.project(
            confirmedEvents: [existing, removed],
            operations: operations
        )
        XCTAssertEqual(projected.map(\.id), ["a", "c"])

        let first = projected[0]
        XCTAssertEqual(first.title, "A2")
        XCTAssertEqual(first.completedAt, t3)
        XCTAssertEqual(first.completionNote, "done")
        XCTAssertEqual(first.priority, 13)
        XCTAssertEqual(first.awaitingSync, true)
        XCTAssertEqual(first.updatedAt, t4)

        let second = projected[1]
        XCTAssertEqual(second.title, "C")
        XCTAssertEqual(second.type, "personal")
        XCTAssertEqual(second.startAt, t1)
        XCTAssertEqual(second.endAt, t2)
        XCTAssertEqual(second.awaitingSync, true)
        XCTAssertEqual(second.updatedAt, t1)
    }

    // MARK: - Error mapping

    func testErrorMappingCoversDocumentedStatuses() throws {
        XCTAssertEqual(ErrorMapping.map(status: 401, body: nil, retryAfter: nil), .sessionExpired)
        XCTAssertEqual(ErrorMapping.map(status: 403, body: nil, retryAfter: nil), .refreshCSRF)
        XCTAssertEqual(
            ErrorMapping.map(
                status: 409,
                body: try decode(#"{"detail":{"conflicts":["重叠甲","重叠乙"]}}"#),
                retryAfter: nil
            ),
            .conflict(titles: ["重叠甲", "重叠乙"])
        )
        XCTAssertEqual(
            ErrorMapping.map(
                status: 409,
                body: try decode(#"{"detail":"时间重叠","conflicts":["重叠丙"]}"#),
                retryAfter: nil
            ),
            .conflict(titles: ["重叠丙"])
        )
        XCTAssertEqual(
            ErrorMapping.map(
                status: 412,
                body: try decode(#"{"detail":{"code":"edit_conflict","fields":["title","start_at"]}}"#),
                retryAfter: nil
            ),
            .editConflict(fields: ["title", "start_at"])
        )
        XCTAssertEqual(ErrorMapping.map(status: 429, body: nil, retryAfter: 30), .retry(after: 30))
        XCTAssertEqual(ErrorMapping.map(status: 503, body: nil, retryAfter: nil), .retry(after: nil))
        XCTAssertEqual(ErrorMapping.map(status: 504, body: nil, retryAfter: nil), .fallbackLocal)
        XCTAssertEqual(
            ErrorMapping.map(
                status: 422,
                body: try decode(#"{"detail":"字段错误"}"#),
                retryAfter: nil
            ),
            .failed(message: "字段错误")
        )
        XCTAssertEqual(
            ErrorMapping.map(status: 422, body: nil, retryAfter: nil),
            .failed(message: "操作未完成，请稍后重试")
        )
    }

    // MARK: - SSE and snapshot diff

    func testSSEParserParsesBlocksAndIgnoresComments() {
        var parser = SSEParser()
        let first = parser.feed(": keep-alive\n\nevent: revision\ndata: {\"version\":1}\n\n")
        XCTAssertEqual(first, [
            SSEEvent(event: "revision", data: "{\"version\":1}"),
        ])

        let second = parser.feed("id: 7\ndata: line1\ndata: line2\n\n")
        XCTAssertEqual(second, [
            SSEEvent(id: "7", data: "line1\nline2"),
        ])
    }

    func testSSEParserBuffersPartialBlocks() {
        var parser = SSEParser()
        XCTAssertTrue(parser.feed("event: revision\ndata: 1\n").isEmpty)
        let events = parser.feed("\n")
        XCTAssertEqual(events, [SSEEvent(event: "revision", data: "1")])
    }

    func testSSEParserNormalizesCRLF() {
        var parser = SSEParser()
        let events = parser.feed("event: revision\r\ndata: 2\r\n\r\n")
        XCTAssertEqual(events, [SSEEvent(event: "revision", data: "2")])
    }

    func testSnapshotDiffReportsRemovedEventIDs() {
        let epoch = Date(timeIntervalSince1970: 0)
        let previous = [
            Event(id: "a", title: "A", startAt: epoch, endAt: epoch),
            Event(id: "b", title: "B", startAt: epoch, endAt: epoch),
            Event(id: "c", title: "C", startAt: epoch, endAt: epoch),
        ]
        let next = [
            Event(id: "b", title: "B", startAt: epoch, endAt: epoch),
            Event(id: "c", title: "C", startAt: epoch, endAt: epoch),
            Event(id: "d", title: "D", startAt: epoch, endAt: epoch),
        ]

        XCTAssertEqual(SnapshotDiff.deletedEventIDs(previous: previous, next: next), ["a"])
        XCTAssertEqual(SnapshotDiff.merge(confirmed: previous, next: next).map(\.id), ["b", "c", "d"])
    }
}
