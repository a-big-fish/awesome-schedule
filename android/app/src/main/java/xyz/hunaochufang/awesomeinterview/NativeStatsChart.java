package xyz.hunaochufang.awesomeinterview;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.util.AttributeSet;
import android.view.View;

/**
 * Hand-drawn multi-series smooth curve chart for the daily statistics dashboard.
 *
 * <p>Four coloured curves (completed, unfinished, expired, created) share one y axis, with a
 * wrapping legend that carries each series total, grid lines with integer tick labels and a few
 * date labels along the bottom. Each series is a Catmull-Rom curve converted to cubic Bezier
 * segments, so it passes through every daily point without sharp corners; the view measures its
 * own height from the available width, so it works in a vertical ScrollView at any screen width
 * and font scale. No chart library is used.
 */
final class NativeStatsChart extends View {
    private static final int INK = Color.rgb(18, 33, 64);
    private static final int MUTED = Color.rgb(92, 108, 122);
    private static final int GRID = Color.rgb(232, 240, 242);
    private static final int AXIS = Color.rgb(198, 212, 218);

    private final Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint dot = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint grid = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final float density;
    private final float scaledDensity;
    private NativeStats.Daily data = NativeStats.empty();
    private float[] xs = new float[0];
    private float[] ys = new float[0];

    NativeStatsChart(Context context) {
        this(context, null);
    }

    NativeStatsChart(Context context, AttributeSet attrs) {
        super(context, attrs);
        density = context.getResources().getDisplayMetrics().density;
        scaledDensity = context.getResources().getDisplayMetrics().scaledDensity;
        line.setStyle(Paint.Style.STROKE);
        line.setStrokeJoin(Paint.Join.ROUND);
        line.setStrokeCap(Paint.Cap.ROUND);
        dot.setStyle(Paint.Style.FILL);
        grid.setStyle(Paint.Style.STROKE);
        grid.setStrokeWidth(Math.max(1f, dp(1)));
        text.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
        setBackgroundColor(Color.TRANSPARENT);
    }

    void setData(NativeStats.Daily value) {
        data = value == null ? NativeStats.empty() : value;
        int count = data.days.size();
        if (xs.length != count) {
            xs = new float[count];
            ys = new float[count];
        }
        setContentDescription(NativeStats.contentDescription(data));
        requestLayout();
        invalidate();
    }

    @Override
    protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
        int width = MeasureSpec.getSize(widthMeasureSpec);
        if (MeasureSpec.getMode(widthMeasureSpec) == MeasureSpec.UNSPECIFIED) width = (int) dp(320);
        int height = (int) (legendHeight(width) + dp(190) + dp(22));
        setMeasuredDimension(resolveSize(width, widthMeasureSpec), resolveSize(height, heightMeasureSpec));
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        float width = getWidth();
        float height = getHeight();
        if (width <= 0 || height <= 0) return;
        float legendBottom = drawLegend(canvas, width);
        if (data.empty()) {
            drawCentered(canvas, "暂无统计数据", width / 2f, legendBottom + (height - legendBottom) / 2f, sp(13));
            return;
        }
        float top = legendBottom + dp(8);
        float bottom = height - dp(22);
        float left = yLabelWidth() + dp(8);
        float right = width - dp(6);
        if (right - left < dp(40) || bottom - top < dp(40)) {
            drawCentered(canvas, "图表区域过窄", width / 2f, (top + bottom) / 2f, sp(12));
            return;
        }
        int max = NativeStats.niceMax(data.maxValue());
        int step = max / NativeStats.TICKS;
        text.setTextSize(sp(11));
        text.setTextAlign(Paint.Align.RIGHT);
        for (int tick = 0; tick <= NativeStats.TICKS; tick++) {
            int value = step * tick;
            float y = NativeStats.yAt(value, max, top, bottom);
            grid.setColor(tick == 0 ? AXIS : GRID);
            canvas.drawLine(left, y, right, y, grid);
            text.setColor(MUTED);
            canvas.drawText(String.valueOf(value), left - dp(4), y + text.getTextSize() * 0.36f, text);
        }
        drawDateLabels(canvas, left, right, bottom);
        int count = data.days.size();
        for (int series = 0; series < NativeStats.KEYS.length; series++) {
            line.setColor(NativeStats.COLORS[series]);
            line.setStrokeWidth(dp(2));
            for (int index = 0; index < count; index++) {
                xs[index] = NativeStats.xAt(index, count, left, right);
                ys[index] = NativeStats.yAt(data.days.get(index).value(series), max, top, bottom);
            }
            path.reset();
            float[][] segments = NativeStats.smoothSegments(xs, ys, top, bottom);
            if (segments.length > 0) {
                path.moveTo(segments[0][0], segments[0][1]);
                for (float[] segment : segments) {
                    path.cubicTo(segment[2], segment[3], segment[4], segment[5], segment[6], segment[7]);
                }
                canvas.drawPath(path, line);
            }
            dot.setColor(NativeStats.COLORS[series]);
            float radius = count == 1 ? dp(3.2f) : count <= 14 ? dp(2.4f) : dp(1.6f);
            for (int index = 0; index < count; index++) {
                canvas.drawCircle(xs[index], ys[index], radius, dot);
            }
        }
        if (data.allZero()) {
            drawCentered(canvas, "区间内暂无记录", (left + right) / 2f, (top + bottom) / 2f, sp(12));
        }
    }

    // ---- legend -------------------------------------------------------------

    private float legendItemWidth(int series) {
        text.setTextSize(sp(12));
        float label = text.measureText(NativeStats.LABELS[series]);
        float value = text.measureText(String.valueOf(data.total(series)));
        return dp(14) + dp(4) + label + dp(3) + value;
    }

    private int legendRows(float width) {
        int rows = 1;
        float x = 0;
        for (int series = 0; series < NativeStats.KEYS.length; series++) {
            float item = legendItemWidth(series);
            if (x > 0 && x + item > width) {
                rows++;
                x = 0;
            }
            x += item + dp(10);
        }
        return rows;
    }

    private float legendHeight(float width) {
        return legendRows(width) * dp(20) + dp(4);
    }

    private float drawLegend(Canvas canvas, float width) {
        float x = 0;
        float rowTop = 0;
        float rowHeight = dp(20);
        for (int series = 0; series < NativeStats.KEYS.length; series++) {
            float item = legendItemWidth(series);
            if (x > 0 && x + item > width) {
                x = 0;
                rowTop += rowHeight;
            }
            float centerY = rowTop + rowHeight / 2f;
            line.setColor(NativeStats.COLORS[series]);
            line.setStrokeWidth(dp(2.5f));
            canvas.drawLine(x, centerY, x + dp(14), centerY, line);
            dot.setColor(NativeStats.COLORS[series]);
            canvas.drawCircle(x + dp(7), centerY, dp(2.6f), dot);
            text.setTextSize(sp(12));
            text.setTextAlign(Paint.Align.LEFT);
            float baseline = centerY + text.getTextSize() * 0.36f;
            float labelX = x + dp(14) + dp(4);
            text.setColor(INK);
            canvas.drawText(NativeStats.LABELS[series], labelX, baseline, text);
            float valueX = labelX + text.measureText(NativeStats.LABELS[series]) + dp(3);
            text.setColor(MUTED);
            canvas.drawText(String.valueOf(data.total(series)), valueX, baseline, text);
            x += item + dp(10);
        }
        return rowTop + rowHeight + dp(4);
    }

    // ---- axes ---------------------------------------------------------------

    private float yLabelWidth() {
        text.setTextSize(sp(11));
        return text.measureText(String.valueOf(NativeStats.niceMax(data.maxValue())));
    }

    private void drawDateLabels(Canvas canvas, float left, float right, float bottom) {
        int count = data.days.size();
        if (count <= 0) return;
        text.setTextSize(sp(11));
        text.setColor(MUTED);
        float baseline = bottom + dp(15);
        int maxLabels = Math.max(2, (int) ((right - left) / dp(52)));
        if (count <= maxLabels) {
            for (int index = 0; index < count; index++) {
                drawDateLabel(canvas, index, count, left, right, baseline, index == 0, index == count - 1);
            }
            return;
        }
        int previous = -1;
        for (int slot = 0; slot < maxLabels; slot++) {
            int index = Math.round(slot * (count - 1) / (float) (maxLabels - 1));
            if (index == previous) continue;
            previous = index;
            drawDateLabel(canvas, index, count, left, right, baseline, slot == 0, slot == maxLabels - 1);
        }
    }

    private void drawDateLabel(Canvas canvas, int index, int count, float left, float right, float baseline,
                               boolean first, boolean last) {
        String label = NativeStats.shortDate(data.days.get(index).date);
        float x = NativeStats.xAt(index, count, left, right);
        float labelWidth = text.measureText(label);
        float drawX = x;
        if (first) {
            text.setTextAlign(Paint.Align.LEFT);
            drawX = Math.max(left, x - labelWidth / 2f);
        } else if (last) {
            text.setTextAlign(Paint.Align.RIGHT);
            drawX = Math.min(right, x + labelWidth / 2f);
        } else {
            text.setTextAlign(Paint.Align.CENTER);
        }
        canvas.drawText(label, drawX, baseline, text);
    }

    private void drawCentered(Canvas canvas, String message, float centerX, float centerY, float size) {
        text.setTextSize(size);
        text.setColor(MUTED);
        text.setTextAlign(Paint.Align.CENTER);
        canvas.drawText(message, centerX, centerY + text.getTextSize() * 0.36f, text);
    }

    private float dp(float value) {
        return value * density;
    }

    private float sp(float value) {
        return value * scaledDensity;
    }
}
