package xyz.hunaochufang.awesomeinterview;

import java.util.HashSet;
import java.time.Instant;
import org.json.JSONObject;
import org.json.JSONArray;
import java.util.List;

/** Host-side checks for calendar rules that do not require an Android runtime. */
public final class CalendarLayoutTest {
    public static void main(String[] args) throws Exception {
        deadlinePriority();
        overlapLanes();
        priorityColors();
        System.out.println("PASS: deadline priority, overlap lanes and OKLCH palette");
    }

    private static void deadlinePriority() throws Exception {
        long end = 2_000_000L;
        long day = 86_400L;
        long sixHours = 6 * 3_600L;
        assert CalendarPriority.at(10, false, false, end, end - 3 * day - 1)
                .equals(new CalendarPriority.State(10, 0, end - 3 * day));
        assert CalendarPriority.at(10, false, false, end, end - 3 * day)
                .equals(new CalendarPriority.State(10, 0xfffff7e7, end - day));
        assert CalendarPriority.at(10, false, false, end, end - day)
                .equals(new CalendarPriority.State(10, 0xfffff0d5, end - sixHours));
        assert CalendarPriority.at(10, false, false, end, end - sixHours)
                .equals(new CalendarPriority.State(10, 0xfffce4dc, end - 3600));
        for (long now : new long[]{end - 3600, end, end + day})
            assert CalendarPriority.at(10, false, false, end, now)
                    .equals(new CalendarPriority.State(10, 0xfffbe1e5, Long.MAX_VALUE));
        assert CalendarPriority.at(10, true, false, end, end).deadlineFill() == 0;
        assert CalendarPriority.at(10, false, true, end, end).deadlineFill() == 0;
        assert CalendarPriority.at(20, false, false, end + 4 * day, end).deadlineFill() == 0;
        JSONObject event = new JSONObject().put("id", "test").put("priority", 11)
                .put("end_at", Instant.ofEpochSecond(end).toString());
        assert CalendarPriority.at(event, end + 1).deadlineFill() == 0xfffbe1e5;
        event.put("completed_at", Instant.ofEpochSecond(end).toString());
        assert CalendarPriority.at(event, end + 1).deadlineFill() == 0;
        event.remove("completed_at");
        event.put("end_at", Instant.ofEpochSecond(end + 4 * day).toString());
        assert CalendarPriority.at(event, end + 1).deadlineFill() == 0;
        event.put("end_at", Instant.ofEpochSecond(end).toString());
        event.put("repeat_weekdays", new JSONArray().put(1));
        assert CalendarPriority.at(event, end - 1).deadlineFill() == 0;
        event.remove("repeat_weekdays");
        assert CalendarPriority.at(event, end - 1).level() == 11;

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
        for (int fill : new int[]{0xfffff7e7, 0xfffff0d5, 0xfffce4dc, 0xfffbe1e5}) {
            for (int level = 1; level <= 20; level++) {
                var deadline = CalendarPalette.forEvent(new CalendarPriority.State(level, fill, 0), false);
                assert deadline.fill() == fill;
                assert deadline.title() == CalendarPalette.forPriority(level).title();
                assert deadline.accent() == CalendarPalette.forPriority(level).accent();
                assert (luminance(fill, 0) + .05) / (luminance(deadline.secondary(), 0) + .05) >= 4.5;
                assertGripContrast(deadline);
            }
        }
        assertGripContrast(CalendarPalette.forEvent(new CalendarPriority.State(10, 0, 0), true));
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
