package xyz.hunaochufang.awesomeinterview;

import android.app.AlertDialog;
import android.app.DatePickerDialog;
import android.content.Context;
import android.graphics.Color;
import android.os.Build;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.NumberPicker;
import android.widget.TextView;

import java.time.LocalDate;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.function.Consumer;

/** Date and optional time wheels with a live preview of the selected value. */
final class NativeDateTimePicker {
    private static final int INK = Color.rgb(23, 41, 61);
    private static final int TEAL = Color.rgb(0, 122, 127);
    private static final int MUTED = Color.rgb(97, 115, 131);
    private static final int DAY_RADIUS = 366;
    private static final DateTimeFormatter DAY = DateTimeFormatter.ofPattern("M月d日 E", Locale.SIMPLIFIED_CHINESE);
    private static final DateTimeFormatter FULL = DateTimeFormatter.ofPattern("yyyy年M月d日 E", Locale.SIMPLIFIED_CHINESE);

    private final Context context;
    private final ZonedDateTime initial;
    private final boolean timed;
    private final boolean timeOnly;
    private final NumberPicker days;
    private final NumberPicker hours;
    private final NumberPicker minutes;
    private final TextView selected;
    private LocalDate first;

    private NativeDateTimePicker(Context context, ZonedDateTime initial, boolean timed, boolean timeOnly) {
        this.context = context;
        this.initial = initial;
        this.timed = timed;
        this.timeOnly = timeOnly;
        days = timeOnly ? null : wheel("日期", 2 * DAY_RADIUS, 19);
        hours = timed || timeOnly ? clockWheel("小时", 23, initial.getHour()) : null;
        minutes = timed || timeOnly ? clockWheel("分钟", 59, initial.getMinute()) : null;
        selected = new TextView(context);
        selected.setTextSize(20);
        selected.setTextColor(TEAL);
        selected.setTypeface(android.graphics.Typeface.DEFAULT, android.graphics.Typeface.BOLD);
        selected.setGravity(Gravity.CENTER);
        selected.setMinHeight(dp(56));
        selected.setAccessibilityLiveRegion(TextView.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (timeOnly) updatePreview();
        else setDay(initial.toLocalDate());
    }

    static void show(Context context, String title, ZonedDateTime initial, boolean timed,
                     Consumer<ZonedDateTime> confirm) {
        new NativeDateTimePicker(context, initial, timed, false).show(title, confirm);
    }

    /** Time wheels only; the date stays fixed to the supplied value. */
    static void showTimeOnly(Context context, String title, ZonedDateTime initial,
                             Consumer<ZonedDateTime> confirm) {
        new NativeDateTimePicker(context, initial, true, true).show(title, confirm);
    }

    private void show(String title, Consumer<ZonedDateTime> confirm) {
        LinearLayout panel = new LinearLayout(context);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(16), 0, dp(16), dp(8));
        panel.addView(selected, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout columns = new LinearLayout(context);
        if (!timeOnly) addColumn(columns, "日期", days, timed ? 2.1f : 1);
        if (timed || timeOnly) {
            addColumn(columns, "小时", hours, 1);
            addColumn(columns, "分钟", minutes, 1);
        }
        panel.addView(columns);
        if (!timeOnly) {
            TextView jump = NativeButtons.make(context, "跳至日期", NativeButtons.Role.TEXT);
            jump.setOnClickListener(view -> {
                LocalDate day = first.plusDays(days.getValue());
                new DatePickerDialog(context, (picker, year, month, number) ->
                        setDay(LocalDate.of(year, month + 1, number)),
                        day.getYear(), day.getMonthValue() - 1, day.getDayOfMonth()).show();
            });
            panel.addView(jump, new LinearLayout.LayoutParams(-1, -2));
        }

        AlertDialog dialog = new AlertDialog.Builder(context).setTitle(title).setView(panel)
                .setNeutralButton(timed || timeOnly ? "现在" : "今天", null)
                .setNegativeButton("取消", null)
                .setPositiveButton("确定", (ignored, which) -> confirm.accept(value())).show();
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(view -> {
            ZonedDateTime now = ZonedDateTime.now(initial.getZone()).withSecond(0).withNano(0);
            if (timed || timeOnly) {
                hours.setValue(now.getHour());
                minutes.setValue(now.getMinute());
            }
            if (!timeOnly) setDay(now.toLocalDate());
        });
    }

    private NumberPicker wheel(String name, int max, int size) {
        NumberPicker picker = new NumberPicker(context);
        picker.setMinValue(0);
        picker.setMaxValue(max);
        picker.setWrapSelectorWheel(false);
        picker.setDescendantFocusability(ViewGroup.FOCUS_BLOCK_DESCENDANTS);
        picker.setContentDescription(name);
        if (Build.VERSION.SDK_INT >= 29) {
            picker.setSelectionDividerHeight(dp(1));
            picker.setTextSize(android.util.TypedValue.applyDimension(
                    android.util.TypedValue.COMPLEX_UNIT_SP, size, context.getResources().getDisplayMetrics()));
            picker.setTextColor(INK);
        }
        picker.setOnValueChangedListener((view, previous, next) -> updatePreview());
        return picker;
    }

    private NumberPicker clockWheel(String label, int max, int value) {
        NumberPicker picker = wheel(label, max, 23);
        picker.setFormatter(number -> String.format(Locale.ROOT, "%02d", number));
        picker.setValue(value);
        return picker;
    }

    private void addColumn(LinearLayout columns, String name, NumberPicker picker, float weight) {
        LinearLayout column = new LinearLayout(context);
        column.setOrientation(LinearLayout.VERTICAL);
        TextView label = new TextView(context);
        label.setText(name);
        label.setGravity(Gravity.CENTER);
        label.setTextColor(MUTED);
        label.setTextSize(13);
        column.addView(label, new LinearLayout.LayoutParams(-1, dp(30)));
        column.addView(picker, new LinearLayout.LayoutParams(-1, dp(150)));
        columns.addView(column, new LinearLayout.LayoutParams(0, -2, weight));
    }

    private void setDay(LocalDate day) {
        if (first == null || day.isBefore(first) || day.isAfter(first.plusDays(2 * DAY_RADIUS))) {
            first = day.minusDays(DAY_RADIUS);
            String[] labels = new String[2 * DAY_RADIUS + 1];
            LocalDate today = LocalDate.now(initial.getZone());
            for (int i = 0; i < labels.length; i++) {
                LocalDate date = first.plusDays(i);
                labels[i] = date.equals(today) ? "今天 " + date.format(DateTimeFormatter.ofPattern("M月d日"))
                        : date.format(DAY);
            }
            days.setDisplayedValues(labels);
        }
        days.setValue((int) java.time.temporal.ChronoUnit.DAYS.between(first, day));
        updatePreview();
    }

    private ZonedDateTime value() {
        if (timeOnly) {
            return initial.toLocalDate().atTime(hours.getValue(), minutes.getValue()).atZone(initial.getZone());
        }
        LocalDate date = first.plusDays(days.getValue());
        return timed ? date.atTime(hours.getValue(), minutes.getValue()).atZone(initial.getZone())
                : date.atStartOfDay(initial.getZone());
    }

    private void updatePreview() {
        ZonedDateTime value = value();
        if (timeOnly) {
            selected.setText(value.format(DateTimeFormatter.ofPattern("HH:mm")));
            return;
        }
        selected.setText(value.format(FULL) + (timed ? "  " + value.format(DateTimeFormatter.ofPattern("HH:mm")) : ""));
    }

    private int dp(int value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }
}
