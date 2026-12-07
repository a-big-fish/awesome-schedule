package xyz.hunaochufang.awesomeinterview;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.TreeMap;

/** Packs a connected overlap group in presentation order, without changing its time coordinates. */
final class CalendarLanes {
    record Interval(int start, int end) { }
    record Group(int first, int last, int count) { }

    private CalendarLanes() { }

    static List<Group> place(List<Interval> intervals, Comparator<Integer> order, int[] result) {
        List<Group> groups = new ArrayList<>();
        int first = 0;
        while (first < intervals.size()) {
            int last = first + 1;
            int end = intervals.get(first).end;
            while (last < intervals.size() && intervals.get(last).start < end) {
                end = Math.max(end, intervals.get(last).end);
                last++;
            }
            List<Integer> ordered = new ArrayList<>();
            for (int index = first; index < last; index++) ordered.add(index);
            ordered.sort(order);
            List<TreeMap<Integer, Integer>> lanes = new ArrayList<>();
            for (int index : ordered) {
                Interval time = intervals.get(index);
                int lane = 0;
                while (lane < lanes.size() && overlaps(lanes.get(lane), time)) lane++;
                if (lane == lanes.size()) lanes.add(new TreeMap<>());
                lanes.get(lane).put(time.start, time.end);
                result[index] = lane;
            }
            groups.add(new Group(first, last, lanes.size()));
            first = last;
        }
        return groups;
    }

    private static boolean overlaps(TreeMap<Integer, Integer> lane, Interval time) {
        var prior = lane.floorEntry(time.start);
        if (prior != null && prior.getValue() > time.start) return true;
        Integer next = lane.ceilingKey(time.start);
        return next != null && next < time.end;
    }

    static int[] widths(int[] desired, int available, int gap) {
        int limit = Math.max(1, (available - (desired.length - 1) * gap) / desired.length);
        int[] widths = new int[desired.length];
        for (int i = 0; i < widths.length; i++) widths[i] = Math.min(limit, desired[i]);
        return widths;
    }
}
