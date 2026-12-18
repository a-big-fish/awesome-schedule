package xyz.hunaochufang.awesomeinterview;

import java.util.HashSet;
import java.util.List;

/** Host-side checks for calendar rules that do not require an Android runtime. */
public final class CalendarLayoutTest {
    public static void main(String[] args) {
        deadlinePriority();
        overlapLanes();
        priorityColors();
        System.out.println("PASS: deadline priority, overlap lanes and OKLCH palette");
    }

    private static void deadlinePriority() {
        long end = 2_000_000L;
        long day = 86_400L;
        long sixHours = 6 * 3_600L;
        assert CalendarPriority.at(10, true, false, end, end - 8 * day)
                .equals(new CalendarPriority.State(10, false, end - 7 * day));
        assert CalendarPriority.at(10, true, false, end, end - 7 * day)
                .equals(new CalendarPriority.State(11, false, end - 3 * day));
        assert CalendarPriority.at(10, true, false, end, end - 3 * day)
                .equals(new CalendarPriority.State(12, false, end - day));
        assert CalendarPriority.at(10, true, false, end, end - day)
                .equals(new CalendarPriority.State(14, false, end - sixHours));
        assert CalendarPriority.at(10, true, false, end, end - sixHours)
                .equals(new CalendarPriority.State(20, true, end));
        assert CalendarPriority.at(1, true, false, end, end - sixHours)
                .equals(new CalendarPriority.State(20, true, end));
        assert CalendarPriority.at(18, true, false, end, end - day)
                .equals(new CalendarPriority.State(20, false, end - sixHours));
        assert CalendarPriority.at(19, true, false, end, end - 6 * day)
                .equals(new CalendarPriority.State(20, false, end - sixHours));
        assert CalendarPriority.at(20, true, false, end, end - 30 * day)
                .equals(new CalendarPriority.State(20, false, end - sixHours));
        assert CalendarPriority.at(20, true, false, end, end - sixHours)
                .equals(new CalendarPriority.State(20, true, end));
        assert CalendarPriority.at(10, true, true, end, end - 1).level() == 10;
        assert CalendarPriority.at(10, false, false, end, end - 1).level() == 10;
        assert CalendarPriority.at(10, true, false, end, end).level() == 10;
        assert !CalendarPriority.at(20, true, false, end, end).urgent();
    }

    private static void overlapLanes() {
        var times = List.of(
                new CalendarLanes.Interval(10, 25),
                new CalendarLanes.Interval(20, 80),
                new CalendarLanes.Interval(25, 40),
                new CalendarLanes.Interval(80, 100));
        int[] column = new int[times.size()];
        var groups = CalendarLanes.place(times, (left, right) -> {
            var a = times.get(left);
            var b = times.get(right);
            return Integer.compare(b.end() - b.start(), a.end() - a.start());
        }, column);
        assert groups.equals(List.of(new CalendarLanes.Group(0, 3, 2), new CalendarLanes.Group(3, 4, 1)));
        assert column[1] == 0 && column[0] == 1 && column[2] == 1 && column[3] == 0;
        int[] widths = CalendarLanes.widths(new int[]{78, 91}, 240, 3);
        assert widths[0] == 78 && widths[1] == 91;
        widths = CalendarLanes.widths(new int[]{120, 90, 110}, 240, 3);
        assert widths[0] + widths[1] + widths[2] + 6 <= 240;
    }

    private static void priorityColors() {
        var fills = new HashSet<Integer>();
        var accents = new HashSet<Integer>();
        for (int level = 1; level <= 20; level++) {
            var colors = CalendarPalette.forPriority(level);
            assert (colors.fill() >>> 24) == 255 && (colors.accent() >>> 24) == 255;
            assertGripContrast(colors);
            fills.add(colors.fill());
            accents.add(colors.accent());
        }
        assert fills.size() == 20 && accents.size() == 20;
        assert CalendarPalette.forPriority(21).equals(CalendarPalette.forPriority(20));
        var urgent = CalendarPalette.forEvent(new CalendarPriority.State(20, true, 0), false);
        assert urgent.fill() != CalendarPalette.forPriority(20).fill();
        assert urgent.title() == 0xffffed75;
        assertGripContrast(urgent);
        assertGripContrast(CalendarPalette.forEvent(new CalendarPriority.State(10, false, 0), true));
    }

    private static void assertGripContrast(CalendarPalette.Colors colors) {
        // Match the selected card's translucent 0x38007980 overlay.
        double fill = luminance(colors.fill(), 56);
        double grip = luminance(colors.grip(), 0);
        assert (Math.max(fill, grip) + .05) / (Math.min(fill, grip) + .05) >= 4.5;
    }

    private static double luminance(int rgb, int alpha) {
        return .2126 * channel(rgb >> 16, 0, alpha) + .7152 * channel(rgb >> 8, 121, alpha)
                + .0722 * channel(rgb, 128, alpha);
    }

    private static double channel(int value, int overlay, int alpha) {
        double v = ((value & 255) * (255 - alpha) + overlay * alpha) / (255d * 255);
        return v <= .04045 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4);
    }
}
