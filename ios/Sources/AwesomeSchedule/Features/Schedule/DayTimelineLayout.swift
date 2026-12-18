import Foundation
import AwesomeScheduleCore

/// One connected overlap group of timeline segments, split into lane columns.
struct DayTimelineGroup: Identifiable {
    let id: Int
    let lanes: [[CalendarSegment]]
}

/// Lane assignment for the day timeline, backed by the shared `CalendarLanes`.
enum DayTimelineLayout {
    /// Sorts segments by start time then id, packs overlapping ones into lanes
    /// and returns one group per connected overlap cluster.
    static func groups(for segments: [CalendarSegment]) -> [DayTimelineGroup] {
        let sorted = segments.sorted { lhs, rhs in
            if lhs.startMinute != rhs.startMinute { return lhs.startMinute < rhs.startMinute }
            return lhs.event.id < rhs.event.id
        }
        guard !sorted.isEmpty else { return [] }

        let intervals = sorted.map { LaneInterval(start: $0.startMinute, end: $0.endMinute) }
        var lanes = Array(repeating: 0, count: sorted.count)
        let groups = CalendarLanes.place(
            intervals: intervals,
            order: { lhs, rhs in
                if sorted[lhs].startMinute != sorted[rhs].startMinute {
                    return sorted[lhs].startMinute < sorted[rhs].startMinute
                }
                return sorted[lhs].event.id < sorted[rhs].event.id
            },
            result: &lanes
        )

        return groups.enumerated().map { index, group in
            var columns = Array(repeating: [CalendarSegment](), count: max(group.count, 1))
            for offset in group.first..<group.last {
                let lane = min(max(lanes[offset], 0), columns.count - 1)
                columns[lane].append(sorted[offset])
            }
            return DayTimelineGroup(id: index, lanes: columns)
        }
    }
}
