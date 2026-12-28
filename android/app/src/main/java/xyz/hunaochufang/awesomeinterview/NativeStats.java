package xyz.hunaochufang.awesomeinterview;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Pure parsing and geometry for the daily statistics dashboard.
 *
 * <p>The server contract is {@code GET /api/mobile/v1/stats/daily?days=30}: days ordered from old
 * to new, one entry per day in {@code Asia/Shanghai}, with completed / unfinished / expired /
 * created counts. Everything here is plain Java plus org.json so host tests can cover it without
 * an Android device.
 */
final class NativeStats {
    static final String[] KEYS = {"completed", "unfinished", "expired", "created"};
    static final String[] LABELS = {"完成", "未完成", "过期未完成", "新建"};
    /** Green, orange, grey and blue: one colour per series, matching the legend. */
    static final int[] COLORS = {0xFF2E9E6B, 0xFFE07A2E, 0xFF8A97A3, 0xFF2F6FD0};
    static final String DEFAULT_ZONE = "Asia/Shanghai";
    static final int TICKS = 5;

    private NativeStats() {}

    static final class Day {
        final String date;
        final int[] values;

        Day(String date, int[] values) {
            this.date = date;
            this.values = values;
        }

        int value(int series) {
            return series >= 0 && series < values.length ? values[series] : 0;
        }
    }

    static final class Daily {
        final String timezone;
        final String start;
        final String end;
        final int requestedDays;
        final List<Day> days;
        final int[] totals;

        Daily(String timezone, String start, String end, int requestedDays, List<Day> days, int[] totals) {
            this.timezone = timezone;
            this.start = start;
            this.end = end;
            this.requestedDays = requestedDays;
            this.days = days;
            this.totals = totals;
        }

        boolean empty() {
            return days.isEmpty();
        }

        int total(int series) {
            return series >= 0 && series < totals.length ? totals[series] : 0;
        }

        int maxValue() {
            int max = 0;
            for (Day day : days) {
                for (int series = 0; series < KEYS.length; series++) max = Math.max(max, day.value(series));
            }
            return max;
        }

        boolean allZero() {
            for (int series = 0; series < KEYS.length; series++) if (total(series) > 0) return false;
            return true;
        }
    }

    static Daily empty() {
        return new Daily(DEFAULT_ZONE, "", "", 0, Collections.emptyList(), new int[KEYS.length]);
    }

    /** Parses the stats response; missing or malformed fields fall back to safe zero values. */
    static Daily parse(JSONObject response) {
        if (response == null) return empty();
        JSONArray array = response.optJSONArray("days");
        List<Day> days = new ArrayList<>();
        int[] computed = new int[KEYS.length];
        for (int index = 0; array != null && index < array.length(); index++) {
            JSONObject item = array.optJSONObject(index);
            if (item == null) continue;
            String date = item.optString("date", "").trim();
            if (date.isEmpty()) continue;
            int[] values = new int[KEYS.length];
            for (int series = 0; series < KEYS.length; series++) {
                values[series] = Math.max(0, item.optInt(KEYS[series], 0));
                computed[series] += values[series];
            }
            days.add(new Day(date, values));
        }
        JSONObject totalsObject = response.optJSONObject("totals");
        int[] totals = new int[KEYS.length];
        for (int series = 0; series < KEYS.length; series++) {
            totals[series] = totalsObject == null
                    ? computed[series]
                    : Math.max(0, totalsObject.optInt(KEYS[series], computed[series]));
        }
        JSONObject range = response.optJSONObject("range");
        String start = range == null ? "" : range.optString("start", "").trim();
        String end = range == null ? "" : range.optString("end", "").trim();
        if (start.isEmpty() && !days.isEmpty()) start = days.get(0).date;
        if (end.isEmpty() && !days.isEmpty()) end = days.get(days.size() - 1).date;
        int requested = range == null ? days.size() : range.optInt("days", days.size());
        if (requested <= 0) requested = days.size();
        String zone = response.optString("timezone", "").trim();
        if (zone.isEmpty()) zone = DEFAULT_ZONE;
        return new Daily(zone, start, end, requested, Collections.unmodifiableList(days), totals);
    }

    /** Smallest step from 1/2/5 × 10^n whose five intervals cover {@code max}. */
    static int niceStep(int max) {
        if (max <= 0) return 1;
        int magnitude = 1;
        while (true) {
            for (int multiplier : new int[]{1, 2, 5}) {
                int step = multiplier * magnitude;
                if (step * TICKS >= max) return step;
            }
            magnitude *= 10;
        }
    }

    /** Top of the y axis: five equal integer intervals, never zero. */
    static int niceMax(int max) {
        return niceStep(max) * TICKS;
    }

    /** Horizontal position of one day inside the plot area; a single day sits in the middle. */
    static float xAt(int index, int count, float left, float right) {
        if (count <= 1) return (left + right) / 2f;
        float ratio = Math.max(0f, Math.min(1f, index / (float) (count - 1)));
        return left + (right - left) * ratio;
    }

    /** Vertical position of a value inside the plot area; values are clamped to the axis. */
    static float yAt(int value, int max, float top, float bottom) {
        int ceiling = max <= 0 ? 1 : max;
        float ratio = Math.max(0f, Math.min(1f, value / (float) ceiling));
        return bottom - (bottom - top) * ratio;
    }

    /**
     * Builds a smooth Catmull-Rom curve through the given points, expressed as cubic Bezier
     * segments. Each returned row is {@code {x0, y0, c1x, c1y, c2x, c2y, x1, y1}} for one
     * {@code cubicTo} command, so the curve passes through every input point. Control points are
     * clamped to {@code [top, bottom]} and to the segment's x span, which keeps the drawn curve
     * inside the plot area. Fewer than two points produce no segments (the chart draws a dot).
     */
    static float[][] smoothSegments(float[] xs, float[] ys, float top, float bottom) {
        if (xs == null || ys == null) return new float[0][];
        int count = Math.min(xs.length, ys.length);
        if (count < 2) return new float[0][];
        float low = Math.min(top, bottom);
        float high = Math.max(top, bottom);
        float[][] segments = new float[count - 1][8];
        for (int index = 0; index < count - 1; index++) {
            float x1 = xs[index];
            float y1 = ys[index];
            float x2 = xs[index + 1];
            float y2 = ys[index + 1];
            float x0 = index == 0 ? x1 : xs[index - 1];
            float y0 = index == 0 ? y1 : ys[index - 1];
            float x3 = index + 2 >= count ? x2 : xs[index + 2];
            float y3 = index + 2 >= count ? y2 : ys[index + 2];
            float c1x = x1 + (x2 - x0) / 6f;
            float c1y = y1 + (y2 - y0) / 6f;
            float c2x = x2 - (x3 - x1) / 6f;
            float c2y = y2 - (y3 - y1) / 6f;
            float minX = Math.min(x1, x2);
            float maxX = Math.max(x1, x2);
            segments[index][0] = x1;
            segments[index][1] = clamp(y1, low, high);
            segments[index][2] = clamp(c1x, minX, maxX);
            segments[index][3] = clamp(c1y, low, high);
            segments[index][4] = clamp(c2x, minX, maxX);
            segments[index][5] = clamp(c2y, low, high);
            segments[index][6] = x2;
            segments[index][7] = clamp(y2, low, high);
        }
        return segments;
    }

    private static float clamp(float value, float low, float high) {
        return Math.max(low, Math.min(high, value));
    }

    /** "2026-11-25" becomes "11-25"; anything shorter is returned unchanged. */
    static String shortDate(String date) {
        if (date == null) return "";
        String trimmed = date.trim();
        return trimmed.length() >= 10 ? trimmed.substring(5, 10) : trimmed;
    }

    static String rangeLabel(Daily daily) {
        if (daily == null) return "";
        String span = daily.start.isEmpty() || daily.end.isEmpty()
                ? "最近 " + daily.requestedDays + " 天"
                : daily.start + " 至 " + daily.end;
        return span + " · " + daily.timezone;
    }

    static String summary(Daily daily) {
        if (daily == null) return "";
        StringBuilder text = new StringBuilder("合计：");
        for (int series = 0; series < KEYS.length; series++) {
            if (series > 0) text.append(" · ");
            text.append(LABELS[series]).append(' ').append(daily.total(series));
        }
        return text.toString();
    }

    static String contentDescription(Daily daily) {
        if (daily == null || daily.empty()) return "统计折线图：暂无数据";
        StringBuilder text = new StringBuilder("最近 ").append(daily.requestedDays).append(" 天统计折线图：");
        for (int series = 0; series < KEYS.length; series++) {
            if (series > 0) text.append("，");
            text.append(LABELS[series]).append(' ').append(daily.total(series));
        }
        if (!daily.start.isEmpty() && !daily.end.isEmpty()) {
            text.append("；").append(daily.start).append(" 至 ").append(daily.end);
        }
        return text.append("（").append(daily.timezone).append("）").toString();
    }
}
