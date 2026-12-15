package xyz.hunaochufang.awesomeinterview;

import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;

/** Host-side checks for the workday-only rule used by the native event editor. */
public final class WorkdayWindowTest {
    private static final ZoneId SHANGHAI = ZoneId.of("Asia/Shanghai");
    private static final ZoneId TOKYO = ZoneId.of("Asia/Tokyo");
    private static final LocalTime WORK_START = LocalTime.of(9, 0);
    private static final LocalTime WORK_END = LocalTime.of(17, 0);
    private static int checks;

    private static ZonedDateTime shanghai(int day, int hour, int minute) {
        return ZonedDateTime.of(2026, 12, day, hour, minute, 0, 0, SHANGHAI);
    }

    private static void expect(String label, boolean expected, ZonedDateTime start, ZonedDateTime end) {
        checks++;
        boolean actual = WorkdayWindow.shouldClear(true, false, false, start, end, WORK_START, WORK_END);
        if (actual != expected) throw new AssertionError(label + ": expected " + expected + ", got " + actual
                + " (" + start + " -> " + end + ")");
    }

    private static void expectSameDay(String label, boolean expected, int startHour, int startMinute,
                                      int endHour, int endMinute) {
        expect(label, expected, shanghai(16, startHour, startMinute), shanghai(16, endHour, endMinute));
    }

    public static void main(String[] args) {
        // Boundary equality is inside; only strictly outside triggers, on either end.
        expectSameDay("inside", false, 10, 0, 11, 0);
        expectSameDay("start equals workday start", false, 9, 0, 10, 0);
        expectSameDay("end equals workday end", false, 16, 0, 17, 0);
        expectSameDay("both boundaries", false, 9, 0, 17, 0);
        expectSameDay("start one minute early", true, 8, 59, 10, 0);
        expectSameDay("start after workday end, end after workday end", true, 17, 1, 18, 0);
        expectSameDay("end one minute late", true, 10, 0, 17, 1);
        expectSameDay("end before workday start", true, 7, 0, 8, 59);
        expectSameDay("range entirely before workday", true, 6, 0, 7, 0);

        // Cross-midnight ranges compare each end's own wall-clock time.
        expect("cross-midnight 23:00 -> 00:30", true, shanghai(16, 23, 0), shanghai(17, 0, 30));
        expect("cross-midnight start after workday end", true, shanghai(16, 23, 0), shanghai(17, 10, 0));
        expect("cross-midnight end before workday start", true, shanghai(16, 10, 0), shanghai(17, 7, 0));
        expect("cross-midnight end just before workday start", true, shanghai(16, 16, 0), shanghai(17, 8, 59));
        expect("cross-midnight end just after workday start", false, shanghai(16, 16, 0), shanghai(17, 9, 1));
        expect("cross-midnight end just after workday end", true, shanghai(16, 16, 0), shanghai(17, 17, 1));
        expect("cross-midnight both wall times inside", false, shanghai(16, 10, 0), shanghai(17, 10, 0));
        expect("cross-midnight both boundaries inside", false, shanghai(16, 9, 0), shanghai(17, 17, 0));
        expect("cross-midnight start boundary, end boundary", false, shanghai(16, 17, 0), shanghai(17, 9, 0));
        expect("cross-midnight both wall times outside", true, shanghai(16, 23, 0), shanghai(17, 8, 0));

        // All-day and date-only keep their existing behavior; workday-only off never clears.
        checks++;
        if (WorkdayWindow.shouldClear(true, true, false, shanghai(16, 0, 0), shanghai(17, 0, 0),
                WORK_START, WORK_END)) throw new AssertionError("all-day must not clear workday-only");
        checks++;
        if (WorkdayWindow.shouldClear(true, false, true, shanghai(16, 7, 0), shanghai(16, 8, 0),
                WORK_START, WORK_END)) throw new AssertionError("date-only must not clear workday-only");
        checks++;
        if (WorkdayWindow.shouldClear(false, false, false, shanghai(16, 7, 0), shanghai(16, 8, 0),
                WORK_START, WORK_END)) throw new AssertionError("unchecked workday-only stays unchecked");
        checks++;
        if (WorkdayWindow.shouldClear(true, false, false, null, shanghai(16, 8, 0),
                WORK_START, WORK_END)) throw new AssertionError("missing start must not clear");

        // Wall-clock comparisons use the display zone, not the event zone or UTC.
        // 09:00+09:00 is 08:00 in Shanghai: strictly early even though its own clock reads 09:00.
        expect("Tokyo 09:00 starts before Shanghai workday", true,
                ZonedDateTime.of(2026, 12, 16, 9, 0, 0, 0, TOKYO),
                ZonedDateTime.of(2026, 12, 16, 10, 0, 0, 0, TOKYO));
        // 10:00+09:00 -> 18:00+09:00 is 09:00 -> 17:00 in Shanghai, both boundaries inside.
        expect("Tokyo range maps onto Shanghai boundaries", false,
                ZonedDateTime.of(2026, 12, 16, 10, 0, 0, 0, TOKYO),
                ZonedDateTime.of(2026, 12, 16, 18, 0, 0, 0, TOKYO));
        // Next-day 09:30+09:00 is 08:30 in Shanghai and therefore early.
        expect("Tokyo cross-midnight end maps before Shanghai workday", true,
                ZonedDateTime.of(2026, 12, 16, 18, 0, 0, 0, TOKYO),
                ZonedDateTime.of(2026, 12, 17, 9, 30, 0, 0, TOKYO));
        // 01:00Z -> 09:00Z is 09:00 -> 17:00 in Shanghai; a naive UTC comparison would clear.
        expect("UTC range maps onto Shanghai boundaries", false,
                ZonedDateTime.parse("2026-12-16T01:00:00Z"), ZonedDateTime.parse("2026-12-16T09:00:00Z"));
        expect("UTC start maps one minute early", true,
                ZonedDateTime.parse("2026-12-16T00:59:00Z"), ZonedDateTime.parse("2026-12-16T09:00:00Z"));
        expect("UTC end maps one minute late", true,
                ZonedDateTime.parse("2026-12-16T01:00:00Z"), ZonedDateTime.parse("2026-12-16T09:01:00Z"));

        // Direct edge helper used by both ends.
        checks++;
        if (WorkdayWindow.outside(WORK_START, WORK_START, WORK_END)
                || WorkdayWindow.outside(WORK_END, WORK_START, WORK_END)
                || !WorkdayWindow.outside(WORK_START.minusMinutes(1), WORK_START, WORK_END)
                || !WorkdayWindow.outside(WORK_END.plusMinutes(1), WORK_START, WORK_END))
            throw new AssertionError("outside() must treat both boundaries as inside");

        System.out.println("PASS: " + checks + " workday-only boundary, cross-midnight and display-zone checks");
    }
}
