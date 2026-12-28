package xyz.hunaochufang.awesomeinterview;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Host regression test for the daily statistics contract parsing and chart geometry.
 * Compile with NativeStats.java and the Android org.json implementation.
 */
public final class NativeStatsTest {
    public static void main(String[] args) throws Exception {
        parsesContractResponse();
        fallsBackWhenFieldsAreMissing();
        clampsNegativeAndSkipsInvalidDays();
        handlesEmptyAndZeroSeries();
        computesNiceAxis();
        mapsPointsIntoThePlotArea();
        formatsLabels();
        System.out.println("PASS: 59 daily statistics checks for parsing, axis and geometry");
    }

    private static void parsesContractResponse() throws Exception {
        JSONObject response = new JSONObject()
                .put("timezone", "Asia/Shanghai")
                .put("range", new JSONObject().put("days", 3).put("start", "2026-11-25").put("end", "2026-11-27"))
                .put("days", new JSONArray()
                        .put(day("2026-11-25", 3, 1, 0, 2))
                        .put(day("2026-11-26", 0, 2, 1, 0))
                        .put(day("2026-11-27", 4, 0, 0, 3)))
                .put("totals", new JSONObject().put("completed", 7).put("unfinished", 3)
                        .put("expired", 1).put("created", 5));
        NativeStats.Daily daily = NativeStats.parse(response);
        check(!daily.empty(), "three days are not empty");
        check(daily.days.size() == 3, "day count");
        check("Asia/Shanghai".equals(daily.timezone), "timezone");
        check("2026-11-25".equals(daily.start) && "2026-11-27".equals(daily.end), "range bounds");
        check(daily.requestedDays == 3, "requested days");
        check(daily.days.get(0).value(0) == 3 && daily.days.get(0).value(1) == 1
                && daily.days.get(0).value(2) == 0 && daily.days.get(0).value(3) == 2, "first day values");
        check(daily.total(0) == 7 && daily.total(1) == 3 && daily.total(2) == 1 && daily.total(3) == 5,
                "totals from response");
        check(daily.maxValue() == 4, "max value across series");
        check(!daily.allZero(), "non-zero totals");
        check("合计：完成 7 · 未完成 3 · 过期未完成 1 · 新建 5".equals(NativeStats.summary(daily)), "summary text");
        check("2026-11-25 至 2026-11-27 · Asia/Shanghai".equals(NativeStats.rangeLabel(daily)), "range label");
        check(NativeStats.contentDescription(daily).contains("完成 7")
                && NativeStats.contentDescription(daily).contains("2026-11-25 至 2026-11-27"),
                "content description carries totals and range");
    }

    private static void fallsBackWhenFieldsAreMissing() throws Exception {
        JSONObject response = new JSONObject().put("days", new JSONArray()
                .put(day("2026-12-01", 1, 2, 3, 4))
                .put(day("2026-12-02", 2, 0, 0, 1)));
        NativeStats.Daily daily = NativeStats.parse(response);
        check(daily.total(0) == 3 && daily.total(1) == 2 && daily.total(2) == 3 && daily.total(3) == 5,
                "totals are summed when the response omits them");
        check("Asia/Shanghai".equals(daily.timezone), "default timezone");
        check("2026-12-01".equals(daily.start) && "2026-12-02".equals(daily.end),
                "range falls back to first and last day");
        check(daily.requestedDays == 2, "requested days fall back to day count");

        JSONObject totalsOnly = new JSONObject()
                .put("days", new JSONArray())
                .put("totals", new JSONObject().put("completed", 9).put("unfinished", 1)
                        .put("expired", 2).put("created", 4));
        NativeStats.Daily emptyDays = NativeStats.parse(totalsOnly);
        check(emptyDays.empty(), "empty days list");
        check(emptyDays.total(0) == 9 && emptyDays.total(1) == 1, "totals survive an empty day list");
        check(NativeStats.parse(null).empty(), "null response is empty");
        check(NativeStats.parse(new JSONObject()).empty(), "missing days is empty");
    }

    private static void clampsNegativeAndSkipsInvalidDays() throws Exception {
        JSONObject response = new JSONObject().put("days", new JSONArray()
                .put(day("2026-12-01", -3, 2, -1, 0))
                .put(new JSONObject().put("date", "").put("completed", 5))
                .put(new JSONObject().put("completed", 5))
                .put(day("2026-12-02", 1, 0, 0, 0)));
        NativeStats.Daily daily = NativeStats.parse(response);
        check(daily.days.size() == 2, "entries without a date are skipped");
        check(daily.days.get(0).value(0) == 0 && daily.days.get(0).value(2) == 0,
                "negative counts are clamped to zero");
        check(daily.total(0) == 1, "computed totals use clamped values");
        check(daily.days.get(1).value(0) == 1, "valid day after invalid entries is kept");
    }

    private static void handlesEmptyAndZeroSeries() throws Exception {
        NativeStats.Daily empty = NativeStats.empty();
        check(empty.empty() && empty.allZero(), "empty daily is empty and zero");
        check("统计折线图：暂无数据".equals(NativeStats.contentDescription(empty)), "empty description");
        check("最近 0 天 · Asia/Shanghai".equals(NativeStats.rangeLabel(empty)), "empty range label");

        JSONObject zero = new JSONObject()
                .put("range", new JSONObject().put("days", 2).put("start", "2026-12-01").put("end", "2026-12-02"))
                .put("days", new JSONArray()
                        .put(day("2026-12-01", 0, 0, 0, 0))
                        .put(day("2026-12-02", 0, 0, 0, 0)))
                .put("totals", new JSONObject().put("completed", 0).put("unfinished", 0)
                        .put("expired", 0).put("created", 0));
        NativeStats.Daily daily = NativeStats.parse(zero);
        check(!daily.empty(), "zero days are still a series");
        check(daily.allZero(), "all-zero series is detected");
        check(daily.maxValue() == 0, "all-zero max value");
        check(NativeStats.niceMax(daily.maxValue()) == 5, "all-zero axis still has a non-zero ceiling");
    }

    private static void computesNiceAxis() {
        check(NativeStats.niceStep(0) == 1 && NativeStats.niceMax(0) == 5, "zero axis");
        check(NativeStats.niceStep(1) == 1 && NativeStats.niceMax(1) == 5, "one axis");
        check(NativeStats.niceStep(3) == 1 && NativeStats.niceMax(3) == 5, "three axis");
        check(NativeStats.niceStep(5) == 1 && NativeStats.niceMax(5) == 5, "five axis");
        check(NativeStats.niceStep(6) == 2 && NativeStats.niceMax(6) == 10, "six axis");
        check(NativeStats.niceStep(10) == 2 && NativeStats.niceMax(10) == 10, "ten axis");
        check(NativeStats.niceStep(12) == 5 && NativeStats.niceMax(12) == 25, "twelve axis");
        check(NativeStats.niceStep(30) == 10 && NativeStats.niceMax(30) == 50, "thirty axis");
        check(NativeStats.niceStep(100) == 20 && NativeStats.niceMax(100) == 100, "hundred axis");
        check(NativeStats.niceMax(7) % NativeStats.TICKS == 0, "axis divides into integer ticks");
    }

    private static void mapsPointsIntoThePlotArea() {
        check(NativeStats.xAt(0, 1, 10f, 110f) == 60f, "single day sits in the middle");
        check(NativeStats.xAt(0, 2, 10f, 110f) == 10f, "first of two days at the left edge");
        check(NativeStats.xAt(1, 2, 10f, 110f) == 110f, "last of two days at the right edge");
        check(NativeStats.xAt(1, 3, 10f, 110f) == 60f, "middle day is centred");
        check(NativeStats.xAt(-4, 3, 10f, 110f) == 10f, "negative index clamps to the left edge");
        check(NativeStats.xAt(9, 3, 10f, 110f) == 110f, "index past the end clamps to the right edge");
        check(NativeStats.yAt(0, 10, 20f, 120f) == 120f, "zero sits on the baseline");
        check(NativeStats.yAt(10, 10, 20f, 120f) == 20f, "max sits on the top line");
        check(NativeStats.yAt(5, 10, 20f, 120f) == 70f, "half value sits halfway");
        check(NativeStats.yAt(99, 10, 20f, 120f) == 20f, "value above max clamps to the top");
        check(NativeStats.yAt(-2, 10, 20f, 120f) == 120f, "negative value clamps to the baseline");
        check(NativeStats.yAt(3, 0, 20f, 120f) == 20f, "zero ceiling still maps safely");
    }

    private static void formatsLabels() {
        check("11-25".equals(NativeStats.shortDate("2026-11-25")), "short date");
        check("11-25".equals(NativeStats.shortDate(" 2026-11-25 ")), "short date trims whitespace");
        check("2026".equals(NativeStats.shortDate("2026")), "short input is unchanged");
        check("".equals(NativeStats.shortDate(null)), "null date is empty");
        check(NativeStats.LABELS.length == 4 && NativeStats.COLORS.length == 4 && NativeStats.KEYS.length == 4,
                "four series are defined");
        check(NativeStats.COLORS[0] != NativeStats.COLORS[1]
                && NativeStats.COLORS[1] != NativeStats.COLORS[2]
                && NativeStats.COLORS[2] != NativeStats.COLORS[3]
                && NativeStats.COLORS[0] != NativeStats.COLORS[3], "series colours are distinct");
    }

    private static JSONObject day(String date, int completed, int unfinished, int expired, int created)
            throws Exception {
        return new JSONObject().put("date", date).put("completed", completed)
                .put("unfinished", unfinished).put("expired", expired).put("created", created);
    }

    private static void check(boolean condition, String label) {
        if (!condition) throw new AssertionError("FAILED: " + label);
    }
}
