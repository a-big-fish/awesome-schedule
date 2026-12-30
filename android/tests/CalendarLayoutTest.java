package xyz.hunaochufang.awesomeinterview;

import java.util.HashSet;
import java.time.Instant;
import java.time.LocalDate;
import org.json.JSONObject;
import org.json.JSONArray;
import java.util.List;

/** Host-side checks for calendar rules that do not require an Android runtime. */
public final class CalendarLayoutTest {
    public static void main(String[] args) throws Exception {
        deadlinePriority();
        autoPriority();
        overlapLanes();
        priorityColors();
        weekWindow();
        draftSelection();
        System.out.println("PASS: deadline priority, auto priority, overlap lanes, OKLCH palette, "
                + "three-day window and drag-create selection");
    }

    private static void deadlinePriority() throws Exception {
        long end = 2_000_000L;
        long day = 86_400L;
        long sixHours = 6 * 3_600L;
        assert CalendarPriority.at(10, false, false, end, end - 3 * day - 1)
                .equals(new CalendarPriority.State(10, 10, 0, end - 3 * day));
        assert CalendarPriority.at(10, false, false, end, end - 3 * day)
                .equals(new CalendarPriority.State(10, 21, 0xfffff7e7, end - 48 * 3_600L));
        assert CalendarPriority.at(10, false, false, end, end - day)
                .equals(new CalendarPriority.State(10, 24, 0xfffff0d5, end - 18 * 3_600L));
        assert CalendarPriority.at(10, false, false, end, end - sixHours)
                .equals(new CalendarPriority.State(10, 27, 0xfffce4dc, end - 3 * 3_600L));
        for (long now : new long[]{end - 3600, end, end + day})
            assert CalendarPriority.at(10, false, false, end, now)
                    .equals(new CalendarPriority.State(10, 30, 0xfffbe1e5, Long.MAX_VALUE));
        assert CalendarPriority.at(10, true, false, end, end).deadlineFill() == 0;
        assert CalendarPriority.at(10, false, true, end, end).deadlineFill() == 0;
        assert CalendarPriority.at(20, false, false, end + 4 * day, end).deadlineFill() == 0;
        JSONObject event = new JSONObject().put("id", "test").put("priority", 11)
                .put("end_at", Instant.ofEpochSecond(end).toString());
        assert CalendarPriority.at(event, end + 1).deadlineFill() == 0xfffbe1e5;
        assert CalendarPriority.at(event, end + 1).effective() == 30;
        event.put("completed_at", Instant.ofEpochSecond(end).toString());
        assert CalendarPriority.at(event, end + 1).deadlineFill() == 0;
        assert CalendarPriority.at(event, end + 1).effective() == 11;
        event.remove("completed_at");
        event.put("end_at", Instant.ofEpochSecond(end + 4 * day).toString());
        assert CalendarPriority.at(event, end + 1).deadlineFill() == 0;
        assert CalendarPriority.at(event, end + 1).effective() == 11;
        event.put("end_at", Instant.ofEpochSecond(end).toString());
        event.put("repeat_weekdays", new JSONArray().put(1));
        assert CalendarPriority.at(event, end - 1).deadlineFill() == 0;
        assert CalendarPriority.at(event, end - 1).effective() == 11;
        event.remove("repeat_weekdays");
        assert CalendarPriority.at(event, end - 1).level() == 11;
        assert CalendarPriority.at(event, end - 1).effective() == 30;
    }

    private static void autoPriority() {
        long end = 2_000_000L;
        long hour = 3_600L;
        long[] limits = {72, 48, 36, 24, 18, 12, 6, 3, 2, 1};
        for (int index = 0; index < limits.length; index++) {
            long remaining = limits[index] * hour;
            var state = CalendarPriority.at(10, false, false, end, end - remaining);
            assert state.level() == 10;
            assert state.effective() == 21 + index;
            assert CalendarPriority.autoPriority(remaining) == 21 + index;
        }
        // 上界包含：刚好超过上界时落到下一档。
        assert CalendarPriority.autoPriority(72 * hour + 1) == 0;
        assert CalendarPriority.autoPriority(48 * hour + 1) == 21;
        assert CalendarPriority.autoPriority(1) == 30;
        assert CalendarPriority.autoPriority(0) == 30;
        assert CalendarPriority.autoPriority(-hour) == 30;
        // 逾期、超过 72h、重复、已完成、已废除。
        assert CalendarPriority.at(10, false, false, end, end + 1).effective() == 30;
        assert CalendarPriority.at(10, false, false, end, end - 72 * hour - 1).effective() == 10;
        assert CalendarPriority.at(10, true, false, end, end).effective() == 10;
        assert CalendarPriority.at(10, false, true, end, end).effective() == 10;
        // 自动优先级只影响显示，不改变手动 level。
        assert CalendarPriority.at(10, false, false, end, end - hour).level() == 10;
        // 下次自动变化时间。
        assert CalendarPriority.nextAutoChange(end, 72 * hour + 1) == end - 72 * hour;
        assert CalendarPriority.nextAutoChange(end, 72 * hour) == end - 48 * hour;
        assert CalendarPriority.nextAutoChange(end, 48 * hour) == end - 36 * hour;
        assert CalendarPriority.nextAutoChange(end, 6 * hour) == end - 3 * hour;
        assert CalendarPriority.nextAutoChange(end, 2 * hour) == end - hour;
        assert CalendarPriority.nextAutoChange(end, hour) == Long.MAX_VALUE;
        assert CalendarPriority.nextAutoChange(end, 0) == Long.MAX_VALUE;
        // 期限色与自动阈值取较早者。
        assert CalendarPriority.at(10, false, false, end, end - 24 * hour).nextChange() == end - 18 * hour;
        assert CalendarPriority.at(10, false, false, end, end - 6 * hour).nextChange() == end - 3 * hour;
        // 生效优先级排序：自动优先于手动，同值再按手动优先级。
        var states = List.of(
                CalendarPriority.at(5, false, false, end, end - 2 * hour),
                CalendarPriority.at(20, false, false, end, end - 2 * hour),
                CalendarPriority.at(20, false, false, end, end - 10 * hour),
                CalendarPriority.at(20, false, false, end, end - 4 * 86_400L));
        var ordered = new java.util.ArrayList<>(states);
        ordered.sort(java.util.Comparator.comparingInt(CalendarPriority.State::effective).reversed()
                .thenComparing(java.util.Comparator.comparingInt(CalendarPriority.State::level).reversed()));
        assert ordered.get(0).level() == 20 && ordered.get(0).effective() == 29;
        assert ordered.get(1).level() == 5 && ordered.get(1).effective() == 29;
        assert ordered.get(2).effective() == 26;
        assert ordered.get(3).effective() == 20;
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
        assert fills.size() == 1 && accents.size() == 20;
        assert CalendarPalette.forPriority(21).equals(CalendarPalette.forPriority(20));
        for (int fill : new int[]{0xfffff7e7, 0xfffff0d5, 0xfffce4dc, 0xfffbe1e5}) {
            for (int level = 1; level <= 20; level++) {
                var deadline = CalendarPalette.forEvent(new CalendarPriority.State(level, level, fill, 0), false);
                assert deadline.fill() == fill;
                assert deadline.title() == CalendarPalette.forPriority(level).title();
                assert deadline.accent() == CalendarPalette.forPriority(level).accent();
                assert (luminance(fill, 0) + .05) / (luminance(deadline.secondary(), 0) + .05) >= 4.5;
                assertGripContrast(deadline);
            }
        }
        assertGripContrast(CalendarPalette.forEvent(new CalendarPriority.State(10, 10, 0, 0), true));
        // 自动优先级只换底色，细边线仍取手动 level。
        var auto = CalendarPriority.at(7, false, false, 2_000_000L, 2_000_000L - 3_600L);
        var autoColors = CalendarPalette.forEvent(auto, false);
        assert autoColors.fill() == 0xfffbe1e5;
        assert autoColors.accent() == CalendarPalette.forPriority(7).accent();
    }

    private static void weekWindow() {
        LocalDate selected = LocalDate.of(2026, 12, 30);
        LocalDate[] days = CalendarWindow.week(selected);
        assert days.length == 3;
        assert days[0].equals(selected);
        assert days[1].equals(LocalDate.of(2026, 12, 31));
        assert days[2].equals(LocalDate.of(2027, 1, 1));
        assert CalendarWindow.moveWeek(selected, 1).equals(LocalDate.of(2027, 1, 2));
        assert CalendarWindow.moveWeek(selected, -1).equals(LocalDate.of(2026, 12, 27));
        assert CalendarWindow.contains(selected, selected);
        assert CalendarWindow.contains(selected, LocalDate.of(2027, 1, 1));
        assert !CalendarWindow.contains(selected, LocalDate.of(2027, 1, 2));
        assert !CalendarWindow.contains(selected, LocalDate.of(2026, 12, 29));
        LocalDate[] full = CalendarWindow.week(selected, CalendarWindow.FULL_WEEK_DAYS);
        assert full.length == 7;
        assert full[0].equals(LocalDate.of(2026, 12, 27));
        assert full[6].equals(LocalDate.of(2027, 1, 2));
        assert CalendarWindow.moveWeek(selected, 1, CalendarWindow.FULL_WEEK_DAYS)
                .equals(LocalDate.of(2027, 1, 6));
        assert CalendarWindow.contains(selected, LocalDate.of(2026, 12, 27), CalendarWindow.FULL_WEEK_DAYS);
        assert !CalendarWindow.contains(selected, LocalDate.of(2027, 1, 3), CalendarWindow.FULL_WEEK_DAYS);
    }

    private static void draftSelection() {
        assert CalendarDraft.snap(0, 15) == 0;
        assert CalendarDraft.snap(7, 15) == 0;
        assert CalendarDraft.snap(8, 15) == 15;
        assert CalendarDraft.snap(1439, 15) == 1410;
        assert CalendarDraft.snap(-20, 15) == 0;
        assert CalendarDraft.snap(1420, 30) == 1410;
        int[] initial = CalendarDraft.initial(14 * 60 + 30);
        assert initial[0] == 870 && initial[1] == 930;
        initial = CalendarDraft.initial(23 * 60 + 50);
        assert initial[0] == 1410 && initial[1] == 1440;
        assert CalendarDraft.moveStart(870, -30, 930) == 840;
        assert CalendarDraft.moveStart(870, 120, 930) == 900;
        assert CalendarDraft.moveStart(30, -60, 120) == 0;
        assert CalendarDraft.moveEnd(930, 30, 870) == 960;
        assert CalendarDraft.moveEnd(930, -120, 870) == 900;
        assert CalendarDraft.moveEnd(1410, 60, 1380) == 1440;
        assert CalendarDraft.delta(7) == 0;
        assert CalendarDraft.delta(8) == 15;
        assert CalendarDraft.delta(-8) == -15;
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
