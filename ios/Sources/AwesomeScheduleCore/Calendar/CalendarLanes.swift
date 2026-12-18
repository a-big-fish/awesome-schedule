import Foundation

public struct LaneInterval: Equatable, Sendable {
    public var start: Int
    public var end: Int

    public init(start: Int, end: Int) {
        self.start = start
        self.end = end
    }
}

public struct LaneGroup: Equatable, Sendable {
    public var first: Int
    public var last: Int
    public var count: Int

    public init(first: Int, last: Int, count: Int) {
        self.first = first
        self.last = last
        self.count = count
    }
}

/// Packs a connected overlap group in presentation order without changing its
/// time coordinates.
public enum CalendarLanes {
    public static func place(
        intervals: [LaneInterval],
        order: (Int, Int) -> Bool,
        result: inout [Int]
    ) -> [LaneGroup] {
        var groups: [LaneGroup] = []
        var first = 0
        while first < intervals.count {
            var last = first + 1
            var end = intervals[first].end
            while last < intervals.count && intervals[last].start < end {
                end = max(end, intervals[last].end)
                last += 1
            }
            var ordered = Array(first..<last)
            ordered.sort(by: order)
            var lanes: [[LaneInterval]] = []
            for index in ordered {
                let time = intervals[index]
                var lane = 0
                while lane < lanes.count && overlaps(lanes[lane], time) {
                    lane += 1
                }
                if lane == lanes.count {
                    lanes.append([])
                }
                lanes[lane].append(time)
                result[index] = lane
            }
            groups.append(LaneGroup(first: first, last: last, count: lanes.count))
            first = last
        }
        return groups
    }

    public static func widths(desired: [Int], available: Int, gap: Int) -> [Int] {
        guard !desired.isEmpty else { return [] }
        let limit = max(1, (available - (desired.count - 1) * gap) / desired.count)
        return desired.map { min(limit, $0) }
    }

    private static func overlaps(_ lane: [LaneInterval], _ time: LaneInterval) -> Bool {
        lane.contains { $0.start < time.end && time.start < $0.end }
    }
}
