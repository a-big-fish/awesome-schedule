package xyz.hunaochufang.awesomeinterview;

import android.app.Dialog;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.content.res.ColorStateList;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.function.BiConsumer;

/** Shared calendar presentation for compact previews and the event detail screen. */
final class NativeScheduleUi {
    static final int INK = 0xff192b3d, MUTED = 0xff526875, TEAL = 0xff007a7f;
    /** Cards and sheets use 16dp, controls and fields use 12dp. */
    static final int CARD_RADIUS = 16, CONTROL_RADIUS = 12;
    private static final int BORDER = 0xffdce7eb;
    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("M月d日");
    private static final DateTimeFormatter TIME = DateTimeFormatter.ofPattern("HH:mm");

    private NativeScheduleUi() { }

    static String type(JSONObject event) {
        return switch (event.optString("type")) {
            case "interview" -> "面试";
            case "exam" -> "笔试";
            case "course" -> "课程";
            case "recruiting" -> "招聘活动";
            case "meeting" -> "会议";
            default -> "个人事项";
        };
    }

    record Timing(String date, String time) { }

    static Timing timing(JSONObject event) {
        try {
            ZoneId zone = event.optBoolean("all_day")
                    ? ZoneId.of(event.optString("timezone", CalendarProjection.DISPLAY_ZONE.getId()))
                    : CalendarProjection.DISPLAY_ZONE;
            var start = OffsetDateTime.parse(event.getString("start_at")).atZoneSameInstant(zone);
            var end = OffsetDateTime.parse(event.getString("end_at")).atZoneSameInstant(zone);
            boolean allDay = event.optBoolean("all_day");
            if (allDay) end = end.minusNanos(1);
            String day = start.format(DATE);
            return start.toLocalDate().equals(end.toLocalDate()) ? new Timing(day, allDay ? "全天" :
                    start.format(TIME) + " – " + end.format(TIME)) :
                    allDay ? new Timing(day + " – " + end.format(DATE), "全天") :
                            new Timing(day + " – " + end.format(DATE),
                                    day + " " + start.format(TIME) + " → " + end.format(DATE) + " " + end.format(TIME));
        } catch (Exception invalid) {
            return new Timing("", "时间待确认");
        }
    }

    static View timeCard(Context context, JSONObject event) {
        Timing timing = timing(event);
        LinearLayout box = vertical(context);
        box.setPadding(dp(context, 14), dp(context, 10), dp(context, 14), dp(context, 12));
        box.setBackground(shape(context, 0xffeef7f7));
        TextView date = text(context, (timing.date().isEmpty() ? "" : timing.date() + "  ·  ") + type(event),
                13, MUTED, true);
        box.addView(date);
        TextView time = text(context, timing.time(), timing.time().length() > 20 ? 17 : 24, INK, true);
        time.setPadding(0, dp(context, 3), 0, 0);
        box.addView(time);
        return box;
    }

    static View choice(Context context, JSONObject event, int accent, int deadlineFill, Runnable open) {
        Timing timing = timing(event);
        LinearLayout row = new LinearLayout(context);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(dp(context, 62));
        row.setPadding(dp(context, 12), dp(context, 9), dp(context, 10), dp(context, 9));
        row.setBackground(new RippleDrawable(ColorStateList.valueOf(0x22007a7f),
                shape(context, deadlineFill == 0 ? Color.WHITE : deadlineFill), null));
        View stripe = new View(context);
        GradientDrawable mark = new GradientDrawable();
        mark.setColor(accent);
        mark.setCornerRadius(dp(context, 2));
        stripe.setBackground(mark);
        LinearLayout.LayoutParams accentSlot = new LinearLayout.LayoutParams(dp(context, 3), dp(context, 34));
        accentSlot.rightMargin = dp(context, 10);
        row.addView(stripe, accentSlot);
        LinearLayout labels = vertical(context);
        labels.addView(text(context, event.optString("title"), 15, INK, true));
        labels.addView(text(context, timing.time().length() > 20 ? timing.time() :
                timing.date() + " · " + timing.time(), 12, MUTED, false));
        row.addView(labels, new LinearLayout.LayoutParams(0, -2, 1));
        TextView arrow = text(context, "›", 24, TEAL, false);
        arrow.setGravity(Gravity.CENTER);
        arrow.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        row.addView(arrow, new LinearLayout.LayoutParams(dp(context, 28), -2));
        row.setOnClickListener(v -> open.run());
        row.setFocusable(true);
        LinearLayout.LayoutParams slot = new LinearLayout.LayoutParams(-1, -2);
        slot.bottomMargin = dp(context, 8);
        row.setLayoutParams(slot);
        return row;
    }

    static void sheet(Context context, String title, BiConsumer<Dialog, LinearLayout> bind) {
        Dialog dialog = new Dialog(context);
        dialog.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
        LinearLayout frame = vertical(context);
        frame.setPadding(dp(context, 16), dp(context, 8), dp(context, 16), dp(context, 12));
        frame.setBackground(sheetShape(context));
        LinearLayout header = new LinearLayout(context);
        header.setGravity(Gravity.CENTER_VERTICAL);
        TextView heading = text(context, title, 20, INK, true);
        header.addView(heading, new LinearLayout.LayoutParams(0, -2, 1));
        var close = NativeButtons.make(context, "关闭", NativeButtons.Role.TEXT);
        close.setOnClickListener(v -> dialog.dismiss());
        header.addView(close);
        frame.addView(header);
        LinearLayout body = vertical(context);
        ScrollView scroll = new ScrollView(context) {
            @Override protected void onMeasure(int width, int height) {
                int limit = (int) (getResources().getDisplayMetrics().heightPixels * .62);
                int available = MeasureSpec.getMode(height) == MeasureSpec.UNSPECIFIED
                        ? limit : Math.min(limit, MeasureSpec.getSize(height));
                super.onMeasure(width, MeasureSpec.makeMeasureSpec(available, MeasureSpec.AT_MOST));
            }
        };
        scroll.addView(body);
        frame.addView(scroll, new LinearLayout.LayoutParams(-1, -2));
        bind.accept(dialog, body);
        dialog.setContentView(frame);
        var window = dialog.getWindow();
        if (window != null) {
            window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            window.setGravity(Gravity.BOTTOM);
        }
        dialog.show();
        if (window != null) window.setLayout(-1, -2);
    }

    static LinearLayout vertical(Context context) {
        LinearLayout view = new LinearLayout(context);
        view.setOrientation(LinearLayout.VERTICAL);
        return view;
    }

    static TextView text(Context context, String value, int size, int color, boolean bold) {
        TextView view = new TextView(context);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        if (bold) view.setTypeface(null, Typeface.BOLD);
        return view;
    }

    static GradientDrawable shape(Context context, int color) {
        GradientDrawable result = new GradientDrawable();
        result.setColor(color);
        result.setStroke(dp(context, 1), BORDER);
        result.setCornerRadius(dp(context, CARD_RADIUS));
        return result;
    }

    /** Bottom sheets round the top corners only, so the panel still meets the screen edge. */
    static GradientDrawable sheetShape(Context context) {
        GradientDrawable result = new GradientDrawable();
        result.setColor(0xfff7fafa);
        float radius = dp(context, CARD_RADIUS);
        result.setCornerRadii(new float[]{radius, radius, radius, radius, 0, 0, 0, 0});
        return result;
    }

    /** White card used inside a sheet or a page so rows keep one visual rhythm. */
    static LinearLayout card(Context context) {
        LinearLayout card = vertical(context);
        card.setBackground(shape(context, Color.WHITE));
        card.setClipToOutline(true);
        return card;
    }

    static LinearLayout card(Context context, LinearLayout parent) {
        LinearLayout card = card(context);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(context, 4);
        params.bottomMargin = dp(context, 8);
        parent.addView(card, params);
        return card;
    }

    static void divider(Context context, LinearLayout parent) {
        View divider = new View(context);
        divider.setBackgroundColor(BORDER);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, Math.max(1, dp(context, 1)));
        params.leftMargin = dp(context, 16);
        parent.addView(divider, params);
    }

    /**
     * One row of a settings card: title, explanation and a Switch that owns the whole row.
     * Every on/off choice in the app uses this row so the pattern stays identical.
     */
    static LinearLayout switchRow(Context context, String title, String caption, boolean checked,
                                  java.util.function.Consumer<Boolean> changed) {
        LinearLayout row = new LinearLayout(context);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(context, 16), dp(context, 12), dp(context, 14), dp(context, 12));
        row.setMinimumHeight(dp(context, 58));
        row.setBackground(new RippleDrawable(ColorStateList.valueOf(0x1A007A7F), clear(context), null));
        row.setClickable(true);
        row.setFocusable(true);

        LinearLayout words = vertical(context);
        words.addView(text(context, title, 16, INK, true));
        if (caption != null && !caption.isEmpty()) {
            TextView hint = text(context, caption, 12, MUTED, false);
            hint.setLineSpacing(dp(context, 2), 1);
            hint.setPadding(0, dp(context, 3), 0, 0);
            words.addView(hint);
        }
        row.addView(words, new LinearLayout.LayoutParams(0, -2, 1));

        android.widget.Switch toggle = new android.widget.Switch(context);
        toggle.setChecked(checked);
        toggle.setShowText(false);
        toggle.setClickable(false);
        toggle.setFocusable(false);
        toggle.setThumbTintList(new ColorStateList(
                new int[][]{new int[]{android.R.attr.state_checked}, new int[]{}},
                new int[]{Color.WHITE, Color.rgb(252, 253, 253)}));
        toggle.setTrackTintList(new ColorStateList(
                new int[][]{new int[]{android.R.attr.state_checked}, new int[]{}},
                new int[]{TEAL, 0xFFD6E0E3}));
        toggle.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams toggleParams = new LinearLayout.LayoutParams(dp(context, 46), dp(context, 30));
        toggleParams.leftMargin = dp(context, 12);
        row.addView(toggle, toggleParams);
        row.setContentDescription(title + (checked ? "，已开启" : "，已关闭"));
        row.setOnClickListener(view -> {
            boolean next = !toggle.isChecked();
            toggle.setChecked(next);
            row.setContentDescription(title + (next ? "，已开启" : "，已关闭"));
            changed.accept(next);
        });
        return row;
    }

    /** Transparent fill without a border, for rows that sit inside a card. */
    static GradientDrawable clear(Context context) {
        GradientDrawable result = new GradientDrawable();
        result.setColor(Color.TRANSPARENT);
        result.setCornerRadius(dp(context, CONTROL_RADIUS));
        return result;
    }

    static int dp(Context context, int value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }
}
