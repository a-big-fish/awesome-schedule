package xyz.hunaochufang.awesomeinterview;

import android.app.AlertDialog;
import android.content.Context;
import android.content.res.ColorStateList;
import android.annotation.SuppressLint;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.widget.CheckBox;
import android.widget.FrameLayout;
import android.widget.GridLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.time.temporal.TemporalAdjusters;
import java.util.ArrayList;
import java.util.List;

/** Native home and calendar backed by the same owner-scoped snapshot as offline reading. */
@SuppressLint("ViewConstructor") // Constructed only in Java with its action callbacks.
final class NativeDashboard extends LinearLayout {
    interface Actions {
        void createTodo(LocalDate date);
        void completeTodo(String id, boolean completed);
        void openIdeas();
        void deleteTodo(String id, String title);
        void openEvent(String id);
    }

    private static final int INK = Color.rgb(23, 41, 61);
    private static final int MUTED = Color.rgb(97, 115, 131);
    private static final int TEAL = Color.rgb(0, 139, 143);
    private static final int PALE = Color.rgb(226, 247, 245);
    private static final int LINE = Color.rgb(222, 231, 235);
    private static final String[] WEEKDAYS = {"一", "二", "三", "四", "五", "六", "日"};
    private static final ZoneId ZONE = CalendarProjection.DISPLAY_ZONE;
    private static final DateTimeFormatter EVENT_DATE_TIME = DateTimeFormatter.ofPattern("M月d日 HH:mm");
    private final Actions actions;
    private final LinearLayout calendarHeader;
    private final ScrollView scroll;
    private final LinearLayout body;
    private final int touchSlop;
    private JSONObject snapshot;
    private final java.util.Map<LocalDate, List<CalendarProjection.Segment>> segmentsByDay =
            new java.util.LinkedHashMap<>();
    private LocalDate selected = LocalDate.now(ZONE);
    private boolean monthView;
    private boolean showCompleted;
    private boolean calendar;
    private LocalDate shownDay;
    private boolean monthShown;
    private Integer focusMinute;
    private Integer pendingScroll;
    private float touchX, touchY;
    private boolean swiping, verticalDrag;
    private View currentLine;

    NativeDashboard(Context context, Actions actions) {
        super(context);
        this.actions = actions;
        setOrientation(VERTICAL);
        setBackgroundColor(Color.rgb(248, 251, 252));
        touchSlop = ViewConfiguration.get(context).getScaledTouchSlop();
        calendarHeader = vertical(12, 0, 12, 0);
        calendarHeader.setBackgroundColor(Color.WHITE);
        addView(calendarHeader, new LayoutParams(-1, -2));
        scroll = new ScrollView(context);
        scroll.setFillViewport(true);
        scroll.setVerticalScrollBarEnabled(false);
        addView(scroll, new LayoutParams(-1, 0, 1));
        body = vertical(0, 0, 0, 0);
        scroll.addView(body, new ScrollView.LayoutParams(-1, -2));
        render();
    }

    void setSnapshot(JSONObject value) {
        snapshot = value;
        segmentsByDay.clear();
        render();
    }

    void showCalendar(boolean value) {
        if (calendar != value) {
            shownDay = null;
            scroll.scrollTo(0, 0);
        }
        calendar = value;
        body.setPadding(0, 0, 0, value ? 0 : dp(84));
        render();
    }

    void selectDate(LocalDate day) {
        selected = day;
        render();
    }

    void showSavedEvent(java.time.ZonedDateTime startsAt) {
        selected = startsAt.toLocalDate();
        monthView = false;
        focusMinute = startsAt.getHour() * 60 + startsAt.getMinute();
    }

    private int dp(float value) {
        return (int) (value * getResources().getDisplayMetrics().density + .5f);
    }

    private GradientDrawable background(int color, int radius, int stroke) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(radius));
        if (stroke != Color.TRANSPARENT) shape.setStroke(dp(1), stroke);
        return shape;
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(getContext());
        view.setText(value);
        view.setTextColor(color);
        view.setTextSize(size);
        if (bold) view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        view.setGravity(Gravity.CENTER_VERTICAL);
        return view;
    }

    private void render() {
        boolean sameCalendarPage = calendar && monthView == monthShown && selected.equals(shownDay);
        int previousOffset = sameCalendarPage ? (pendingScroll == null ? scroll.getScrollY() : pendingScroll) : -1;
        currentLine = null;
        calendarHeader.removeAllViews();
        calendarHeader.setVisibility(calendar ? VISIBLE : GONE);
        body.removeAllViews();
        monthShown = monthView;
        shownDay = calendar ? selected : null;
        if (calendar) renderCalendar(previousOffset);
        else renderHome();
    }

    private void renderHome() {
        LinearLayout hero = new LinearLayout(getContext());
        hero.setOrientation(LinearLayout.VERTICAL);
        hero.setPadding(dp(20), dp(17), dp(20), dp(18));
        hero.setBackgroundColor(Color.WHITE);
        TextView title = text("安排好每一天", 24, INK, true);
        hero.addView(title);
        hero.addView(text(selected.format(DateTimeFormatter.ofPattern("yyyy 年 M 月 d 日")) +
                "  ·  周" + WEEKDAYS[selected.getDayOfWeek().getValue() - 1], 13,
                MUTED, false));
        addWeekStrip(hero);
        body.addView(hero);

        LinearLayout content = vertical(18, 18, 18, 26);
        body.addView(content);
        LinearLayout heading = new LinearLayout(getContext());
        heading.setGravity(Gravity.CENTER_VERTICAL);
        heading.addView(text("待办事项", 19, INK, true), new LinearLayout.LayoutParams(0, dp(45), 1));
        TextView add = text("＋ 新建", 14, TEAL, true);
        NativeButtons.style(add, NativeButtons.Role.TONAL);
        add.setOnClickListener(v -> actions.createTodo(selected));
        heading.addView(add, new LinearLayout.LayoutParams(-2, dp(48)));
        content.addView(heading);
        TextView hint = text("勾选完成，长按可删除", 12, MUTED, false);
        hint.setPadding(0, 0, 0, dp(10));
        content.addView(hint);
        int count = 0;
        for (JSONObject item : todos()) {
            LocalDate due = date(item.optString("due_date"));
            if (due == null || !(due.equals(selected) ||
                    (selected.equals(LocalDate.now(ZONE)) && due.isBefore(selected) && item.isNull("completed_at")))) continue;
            content.addView(todoRow(item, due.isBefore(selected)));
            count++;
        }
        if (count == 0) content.addView(empty(snapshot == null
                ? "正在同步待办…" : "这一天还没有待办，点击“新建”添加。"));

        TextView agenda = text("当天日程", 19, INK, true);
        agenda.setPadding(0, dp(23), 0, dp(10));
        content.addView(agenda);
        addAgenda(content, selected);
        if (selected.equals(LocalDate.now(ZONE))) addHomeStatus(content);
    }

    private void addHomeStatus(LinearLayout parent) {
        java.time.Instant now = java.time.Instant.now();
        List<JSONObject> upcoming = new ArrayList<>(), overdue = new ArrayList<>(), finished = new ArrayList<>();
        java.util.Set<String> todayIds = new java.util.HashSet<>();
        for (CalendarProjection.Segment segment : segments(selected)) todayIds.add(segment.event.optString("id"));
        for (JSONObject event : events()) {
            if (todayIds.contains(event.optString("id")) || !event.isNull("cancelled_at")) continue;
            JSONArray recurring = event.optJSONArray("repeat_weekdays");
            if (recurring != null && recurring.length() > 0) continue;
            try {
                java.time.OffsetDateTime completion = event.isNull("completed_at")
                        ? null : java.time.OffsetDateTime.parse(event.optString("completed_at"));
                if (completion != null && completion.atZoneSameInstant(ZONE).toLocalDate().equals(selected)) {
                    finished.add(event);
                } else if (completion == null) {
                    var start = java.time.OffsetDateTime.parse(event.optString("start_at")).toInstant();
                    var end = java.time.OffsetDateTime.parse(event.optString("end_at")).toInstant();
                    if (!end.isAfter(now)) overdue.add(event);
                    else if (start.isAfter(now)) upcoming.add(event);
                }
            } catch (java.time.DateTimeException ignored) {}
        }
        addStatusSection(parent, "未完成日程", overdue);
        addStatusSection(parent, "接下来的安排", upcoming);
        addStatusSection(parent, "今日已完成", finished);
    }

    private void addStatusSection(LinearLayout parent, String title, List<JSONObject> events) {
        if (events.isEmpty()) return;
        TextView heading = text(title, 19, INK, true);
        heading.setPadding(0, dp(22), 0, dp(8));
        parent.addView(heading);
        for (JSONObject event : events.subList(0, Math.min(events.size(), 5))) {
            TextView row = text(event.optString("title"), 15, INK, false);
            NativeButtons.style(row, NativeButtons.Role.OUTLINED);
            row.setOnClickListener(view -> actions.openEvent(event.optString("id")));
            parent.addView(row, new LinearLayout.LayoutParams(-1, dp(48)));
        }
    }

    private void addWeekStrip(LinearLayout parent) {
        LinearLayout strip = new LinearLayout(getContext());
        strip.setPadding(0, dp(18), 0, 0);
        LocalDate monday = selected.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY));
        for (int i = 0; i < 7; i++) {
            LocalDate day = monday.plusDays(i);
            TextView cell = text("周" + WEEKDAYS[i] + "\n" + day.getDayOfMonth(), 13,
                    day.equals(selected) ? Color.WHITE : MUTED, day.equals(selected));
            cell.setGravity(Gravity.CENTER);
            cell.setMinHeight(dp(58));
            if (day.equals(selected)) cell.setBackground(background(TEAL, 16, Color.TRANSPARENT));
            cell.setContentDescription(day + (day.equals(selected) ? "，已选择" : "，查看当天安排"));
            cell.setOnClickListener(v -> selectDate(day));
            strip.addView(cell, new LinearLayout.LayoutParams(0, dp(58), 1));
        }
        parent.addView(strip);
    }

    private View todoRow(JSONObject item, boolean overdue) {
        LinearLayout row = new LinearLayout(getContext());
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(10), dp(6), dp(8), dp(6));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(65));
        params.bottomMargin = dp(8);
        row.setLayoutParams(params);
        row.setBackground(background(Color.WHITE, 14, LINE));
        CheckBox check = new CheckBox(getContext());
        check.setButtonTintList(ColorStateList.valueOf(TEAL));
        boolean done = !item.isNull("completed_at");
        check.setChecked(done);
        check.setContentDescription("完成待办：" + item.optString("title"));
        check.setOnClickListener(v -> actions.completeTodo(item.optString("id"), item.isNull("completed_at")));
        row.addView(check, new LinearLayout.LayoutParams(dp(44), dp(48)));
        LinearLayout words = new LinearLayout(getContext());
        words.setOrientation(LinearLayout.VERTICAL);
        TextView label = text(item.optString("title"), 15, done ? MUTED : INK, !done);
        if (done) label.setPaintFlags(label.getPaintFlags() | Paint.STRIKE_THRU_TEXT_FLAG);
        label.setMaxLines(2);
        words.addView(label);
        if (overdue) words.addView(text("已逾期", 11, Color.rgb(188, 83, 57), false));
        if (item.optBoolean("awaiting_sync")) words.addView(text("待同步", 11, TEAL, false));
        row.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        row.setOnLongClickListener(v -> {
            actions.deleteTodo(item.optString("id"), item.optString("title"));
            return true;
        });
        return row;
    }

    private void renderCalendar(int previousOffset) {
        LinearLayout dateRow = new LinearLayout(getContext());
        dateRow.setGravity(Gravity.CENTER_VERTICAL);
        String datePattern = monthView ? "yyyy年M月" : "yyyy年M月d日";
        TextView date = text(selected.format(DateTimeFormatter.ofPattern(datePattern)), 20, INK, true);
        date.setMinimumHeight(dp(48));
        date.setContentDescription("选择日期，当前 " + selected);
        date.setOnClickListener(view -> new android.app.DatePickerDialog(getContext(),
                (picker, year, month, day) -> selectDate(LocalDate.of(year, month + 1, day)),
                selected.getYear(), selected.getMonthValue() - 1, selected.getDayOfMonth()).show());
        dateRow.addView(date, new LayoutParams(0, -2, 1));
        addPeriodArrow(dateRow, -1);
        addPeriodArrow(dateRow, 1);
        calendarHeader.addView(dateRow);

        LinearLayout options = new LinearLayout(getContext());
        LinearLayout switcher = new LinearLayout(getContext());
        switcher.setBackground(background(Color.rgb(236, 244, 245), 12, Color.TRANSPARENT));
        addViewOption(switcher, "日视图", false);
        addViewOption(switcher, "月视图", true);
        options.addView(switcher, new LayoutParams(0, -2, 1));
        TextView today = NativeButtons.make(getContext(), "今天", NativeButtons.Role.TEXT);
        today.setOnClickListener(view -> {
            shownDay = null;
            monthView = false;
            focusMinute = minuteOfDay();
            selectDate(LocalDate.now(ZONE));
        });
        options.addView(today, new LayoutParams(-2, -2));
        calendarHeader.addView(options);

        if (monthView) {
            renderMonth();
            restoreScroll(Math.max(0, previousOffset), false);
        } else {
            addCalendarStrip(calendarHeader);
            List<CalendarProjection.Segment> timed = new ArrayList<>();
            List<CalendarProjection.Segment> spanning = new ArrayList<>();
            for (CalendarProjection.Segment segment : segments(selected)) {
                (segment.before || segment.after || segment.event.optBoolean("all_day") ? spanning : timed).add(segment);
            }
            if (!spanning.isEmpty()) addSpanningSummary(spanning);
            timed.sort(java.util.Comparator.comparingInt(segment -> segment.startMinute));
            renderDayTimeline(timed, previousOffset);
        }
    }

    private void addPeriodArrow(LinearLayout row, int direction) {
        TextView arrow = NativeButtons.make(getContext(), direction < 0 ? "‹" : "›", NativeButtons.Role.TEXT);
        arrow.setTextSize(25);
        arrow.setContentDescription(monthView ? (direction < 0 ? "上个月" : "下个月")
                : (direction < 0 ? "前一天" : "后一天"));
        arrow.setOnClickListener(view -> movePeriod(direction));
        row.addView(arrow, new LayoutParams(dp(48), dp(48)));
    }

    private void addViewOption(LinearLayout switcher, String label, boolean showMonth) {
        boolean active = showMonth == monthView;
        TextView option = NativeButtons.make(getContext(), label,
                active ? NativeButtons.Role.PRIMARY : NativeButtons.Role.TEXT);
        option.setPadding(dp(4), 0, dp(4), 0);
        option.setSelected(active);
        option.setOnClickListener(view -> {
            if (monthView == showMonth) return;
            monthView = showMonth;
            render();
        });
        switcher.addView(option, new LayoutParams(0, -2, 1));
    }

    private void addCalendarStrip(LinearLayout parent) {
        LinearLayout strip = new LinearLayout(getContext());
        LocalDate monday = selected.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY));
        for (int i = 0; i < 7; i++) {
            LocalDate day = monday.plusDays(i);
            strip.addView(calendarDay(day, false, true), new LayoutParams(0, -2, 1));
        }
        LayoutParams layout = new LayoutParams(-1, -2);
        layout.topMargin = dp(4);
        parent.addView(strip, layout);
    }

    private void renderMonth() {
        LinearLayout month = vertical(12, 2, 12, 12);
        month.setBackgroundColor(Color.WHITE);
        LinearLayout weekdays = new LinearLayout(getContext());
        for (String weekday : WEEKDAYS) {
            TextView label = text(weekday, 12, MUTED, true);
            label.setGravity(Gravity.CENTER);
            weekdays.addView(label, new LayoutParams(0, dp(28), 1));
        }
        month.addView(weekdays);
        GridLayout grid = new GridLayout(getContext());
        grid.setColumnCount(7);
        LocalDate visibleMonth = selected.withDayOfMonth(1);
        LocalDate first = visibleMonth.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY));
        LocalDate last = visibleMonth.plusMonths(1).minusDays(1)
                .with(TemporalAdjusters.nextOrSame(DayOfWeek.SUNDAY));
        for (int i = 0; !first.plusDays(i).isAfter(last); i++) {
            LocalDate day = first.plusDays(i);
            GridLayout.LayoutParams spec = new GridLayout.LayoutParams(
                    GridLayout.spec(i / 7), GridLayout.spec(i % 7, 1f));
            spec.width = 0;
            spec.height = -2;
            grid.addView(calendarDay(day, day.getMonth() != visibleMonth.getMonth(), false), spec);
        }
        month.addView(grid);
        body.addView(month);
        LinearLayout agenda = vertical(16, 14, 16, 20);
        String label = selected.format(DateTimeFormatter.ofPattern("M月d日"))
                + " 周" + WEEKDAYS[selected.getDayOfWeek().getValue() - 1];
        if (selected.equals(LocalDate.now(ZONE))) label += " · 今天";
        agenda.addView(text(label, 18, INK, true));
        addAgenda(agenda, selected);
        body.addView(agenda);
    }

    private LinearLayout calendarDay(LocalDate day, boolean outside, boolean showWeekday) {
        LinearLayout cell = vertical(0, 3, 0, 3);
        cell.setGravity(Gravity.CENTER);
        cell.setMinimumHeight(dp(48));
        boolean active = day.equals(selected);
        boolean today = day.equals(LocalDate.now(ZONE));
        int count = segments(day).size();
        if (showWeekday) {
            TextView weekday = text(WEEKDAYS[day.getDayOfWeek().getValue() - 1], 11, MUTED, false);
            weekday.setGravity(Gravity.CENTER);
            cell.addView(weekday);
        }
        TextView number = text(Integer.toString(day.getDayOfMonth()), 14,
                active ? Color.WHITE : today ? TEAL : outside ? MUTED : INK, active || today);
        number.setGravity(Gravity.CENTER);
        if (active || today) number.setBackground(background(active ? Color.rgb(0, 122, 127) : PALE, 20, Color.TRANSPARENT));
        cell.addView(number, new LayoutParams(dp(32), dp(28)));
        View marker = new View(getContext());
        if (count > 0) marker.setBackground(background(TEAL, 3, Color.TRANSPARENT));
        LayoutParams dot = new LayoutParams(dp(4), dp(4));
        dot.topMargin = dp(2);
        cell.addView(marker, dot);
        cell.setSelected(active);
        cell.setContentDescription(day + "，" + count + " 项日程" + (active ? "，已选择" : ""));
        cell.setOnClickListener(view -> selectDate(day));
        cell.setFocusable(true);
        return cell;
    }

    private void addSpanningSummary(List<CalendarProjection.Segment> spanning) {
        String first = spanning.get(0).event.optString("title");
        boolean hasAllDay = spanning.stream().anyMatch(item -> item.event.optBoolean("all_day"));
        boolean hasTimed = spanning.stream().anyMatch(item -> !item.event.optBoolean("all_day"));
        String section = hasAllDay ? (hasTimed ? "全天与跨天" : "全天") : "跨天";
        String heading = section + " · " + spanning.size() + " 项";
        TextView summary = NativeButtons.make(getContext(), "", NativeButtons.Role.TONAL);
        summary.setText(heading + "　" + first + (spanning.size() > 1 ? " 等  ›" : "  ›"));
        summary.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        summary.setSingleLine(true);
        summary.setEllipsize(android.text.TextUtils.TruncateAt.END);
        summary.setContentDescription(heading + "，查看" + section + "安排");
        summary.setOnClickListener(view -> {
            String[] rows = spanning.stream().map(segment -> segment.event.optString("title") + "\n"
                    + eventDateTime(segment.event, "start_at") + " — " + eventDateTime(segment.event, "end_at"))
                    .toArray(String[]::new);
            new AlertDialog.Builder(getContext()).setTitle(section + "安排")
                    .setItems(rows, (dialog, index) -> actions.openEvent(spanning.get(index).event.optString("id")))
                    .setNegativeButton("关闭", null).show();
        });
        LayoutParams position = new LayoutParams(-1, -2);
        position.topMargin = dp(4);
        position.bottomMargin = dp(6);
        calendarHeader.addView(summary, position);
    }

    private String eventDateTime(JSONObject event, String field) {
        return java.time.OffsetDateTime.parse(event.optString(field)).atZoneSameInstant(ZONE).format(EVENT_DATE_TIME);
    }

    void showCalendarOptions() {
        long count = items("ideas").stream().filter(item -> item.isNull("arranged_event_id") &&
                !"abandoned".equals(item.optString("status"))).count();
        String[] options = {showCompleted ? "隐藏已完成日程" : "显示已完成日程",
                count == 0 ? "待安排" : "待安排 · " + count};
        new AlertDialog.Builder(getContext()).setTitle("日历选项")
                .setItems(options, (dialog, index) -> {
                    if (index == 0) {
                        showCompleted = !showCompleted;
                        render();
                    } else actions.openIdeas();
                }).show();
    }

    private void addAgenda(LinearLayout parent, LocalDate day) {
        int count = 0;
        for (CalendarProjection.Segment segment : segments(day)) {
            JSONObject item = segment.event;
            count++;
            LinearLayout line = new LinearLayout(getContext());
            line.setGravity(Gravity.CENTER_VERTICAL);
            line.setPadding(dp(12), dp(11), dp(12), dp(11));
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
            params.topMargin = dp(8);
            line.setLayoutParams(params);
            line.setBackground(background(Color.WHITE, 12, LINE));
            View stripe = new View(getContext());
            stripe.setBackground(background(eventColor(item.optString("type")), 4, Color.TRANSPARENT));
            line.addView(stripe, new LinearLayout.LayoutParams(dp(4), dp(38)));
            LinearLayout words = new LinearLayout(getContext());
            words.setPadding(dp(12), 0, 0, 0);
            words.setOrientation(LinearLayout.VERTICAL);
            String status = item.optBoolean("awaiting_sync") ? " · 待同步" : !item.isNull("cancelled_at") ? " · 已废除" : "";
            TextView title = text((completed(item) ? "✓ " : "") + item.optString("title") + status, 15,
                    completed(item) ? MUTED : INK, true);
            words.addView(title);
            String when = String.format(java.util.Locale.ROOT, "%02d:%02d–%02d:%02d",
                    segment.startMinute / 60, segment.startMinute % 60, segment.endMinute / 60, segment.endMinute % 60);
            if (segment.before) when += " · 从前一天延续";
            if (segment.after) when += " · 延续到次日";
            if (item.optBoolean("all_day")) when = "全天";
            words.addView(text(when, 12, MUTED, false));
            line.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
            line.setOnClickListener(v -> actions.openEvent(item.optString("id")));
            parent.addView(line);
        }
        if (count == 0) parent.addView(empty(snapshot == null
                ? "正在同步日程…" : "这一天没有日程。"));
    }

    private void renderDayTimeline(List<CalendarProjection.Segment> day, int previousOffset) {
        FrameLayout axes = new FrameLayout(getContext());
        axes.setBackgroundColor(Color.WHITE);
        for (int hour = 0; hour <= 24; hour++) {
            TextView time = text(String.format(java.util.Locale.ROOT, "%02d:00", hour), 12, MUTED, false);
            FrameLayout.LayoutParams hourLabel = new FrameLayout.LayoutParams(dp(45), dp(20));
            hourLabel.topMargin = dp(hour * 52);
            axes.addView(time, hourLabel);
            View rule = new View(getContext());
            rule.setBackgroundColor(LINE);
            FrameLayout.LayoutParams ruleLayout = new FrameLayout.LayoutParams(-1, dp(1));
            ruleLayout.leftMargin = dp(45);
            ruleLayout.topMargin = dp(hour * 52 + 9);
            axes.addView(rule, ruleLayout);
        }
        addTimedCards(axes, day);
        if (selected.equals(LocalDate.now(ZONE))) {
            var time = java.time.LocalTime.now(ZONE);
            View now = new View(getContext());
            now.setBackgroundColor(Color.rgb(192, 63, 77));
            now.setContentDescription("当前时间 " + formatTime(time.getHour() * 60 + time.getMinute()));
            FrameLayout.LayoutParams position = new FrameLayout.LayoutParams(-1, dp(2));
            position.leftMargin = dp(45);
            position.topMargin = timelinePosition(time.getHour() * 60 + time.getMinute());
            axes.addView(now, position);
            currentLine = now;
        }
        body.addView(axes, new LayoutParams(-1, timelinePosition(1440) + dp(36)));
        int initialMinute = selected.equals(LocalDate.now(ZONE)) ? minuteOfDay()
                : day.isEmpty() ? 8 * 60 : day.get(0).startMinute;
        boolean animateToFocus = previousOffset < 0 || focusMinute != null;
        int offset = previousOffset >= 0 && focusMinute == null ? previousOffset
                : Math.max(0, timelinePosition(focusMinute == null ? initialMinute : focusMinute) - dp(42));
        focusMinute = null;
        restoreScroll(offset, animateToFocus);
    }

    private void restoreScroll(int offset, boolean animate) {
        View firstChild = body.getChildAt(0);
        pendingScroll = offset;
        scroll.getViewTreeObserver().addOnGlobalLayoutListener(new android.view.ViewTreeObserver.OnGlobalLayoutListener() {
            @Override public void onGlobalLayout() {
                if (body.getChildAt(0) == firstChild && !scroll.isShown()) return;
                scroll.getViewTreeObserver().removeOnGlobalLayoutListener(this);
                if (body.getChildAt(0) != firstChild) return;
                if (animate && !monthView) {
                    // Let the new day layout settle, then glide to the current time.
                    scroll.postDelayed(() -> {
                        if (body.getChildAt(0) == firstChild) {
                            scroll.smoothScrollTo(0, offset);
                            pendingScroll = null;
                        }
                    }, 260);
                } else {
                    scroll.scrollTo(0, offset);
                    pendingScroll = null;
                }
            }
        });
    }

    private void addTimedCards(FrameLayout axes, List<CalendarProjection.Segment> day) {
        List<Integer> laneEnds = new ArrayList<>();
        List<Integer> lanes = new ArrayList<>();
        List<Integer> widths = new ArrayList<>();
        List<View> cards = new ArrayList<>();
        int groupEnd = 0;
        for (CalendarProjection.Segment item : day) {
            int top = timelinePosition(item.startMinute);
            if (top >= groupEnd) {
                while (widths.size() < cards.size()) widths.add(laneEnds.size());
                laneEnds.clear();
                groupEnd = top;
            }
            int height = Math.max(dp(34), timelinePosition(item.endMinute) - top);
            int lane = 0;
            while (lane < laneEnds.size() && laneEnds.get(lane) > top) lane++;
            if (lane == laneEnds.size()) laneEnds.add(top + height);
            else laneEnds.set(lane, top + height);
            lanes.add(lane);
            groupEnd = Math.max(groupEnd, top + height);

            String title = item.event.optString("title");
            String when = formatTime(item.startMinute) + "–" + formatTime(item.endMinute);
            int accent = eventColor(item.event.optString("type"));
            TextView card = text(title + (height >= dp(50) ? "\n" + when : ""), 13, INK, true);
            card.setGravity(Gravity.TOP | Gravity.START);
            card.setPadding(dp(8), dp(5), dp(4), 0);
            card.setMaxLines(height >= dp(50) ? 2 : 1);
            card.setEllipsize(android.text.TextUtils.TruncateAt.END);
            card.setBackground(background(0xfff3f8fa, 7, accent));
            card.setContentDescription(title + "，" + when);
            card.setOnClickListener(view -> actions.openEvent(item.event.optString("id")));
            FrameLayout.LayoutParams params = new FrameLayout.LayoutParams(1, height);
            params.topMargin = top;
            axes.addView(card, params);
            cards.add(card);
        }
        while (widths.size() < cards.size()) widths.add(laneEnds.size());
        int leftGutter = dp(48);
        axes.addOnLayoutChangeListener((view, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            if (right - left == oldRight - oldLeft) return;
            int available = Math.max(1, right - left - leftGutter);
            for (int index = 0; index < cards.size(); index++) {
                View card = cards.get(index);
                int lane = lanes.get(index);
                int width = available / widths.get(index);
                FrameLayout.LayoutParams params = (FrameLayout.LayoutParams) card.getLayoutParams();
                params.width = Math.max(1, width - dp(5));
                params.leftMargin = leftGutter + lane * width;
                card.setLayoutParams(params);
            }
        });
    }

    private int timelinePosition(int minute) { return dp(9 + minute * 52f / 60); }

    private int minuteOfDay() {
        java.time.LocalTime now = java.time.LocalTime.now(ZONE);
        return now.getHour() * 60 + now.getMinute();
    }

    private final Runnable tickTime = new Runnable() {
        @Override public void run() {
            if (currentLine != null) {
                var position = (FrameLayout.LayoutParams) currentLine.getLayoutParams();
                int minute = minuteOfDay();
                position.topMargin = timelinePosition(minute);
                currentLine.setLayoutParams(position);
                currentLine.setContentDescription("当前时间 " + formatTime(minute));
            }
            postDelayed(this, 60_000 - System.currentTimeMillis() % 60_000);
        }
    };

    @Override protected void onAttachedToWindow() {super.onAttachedToWindow(); post(tickTime);}

    @Override protected void onDetachedFromWindow() {removeCallbacks(tickTime); super.onDetachedFromWindow();}

    private String formatTime(int minute) {
        return String.format(java.util.Locale.ROOT, "%02d:%02d", minute / 60, minute % 60);
    }

    private TextView empty(String message) {
        TextView view = text(message, 14, MUTED, false);
        view.setPadding(dp(14), dp(16), dp(14), dp(16));
        view.setBackground(background(Color.WHITE, 12, LINE));
        return view;
    }

    private LinearLayout vertical(int left, int top, int right, int bottom) {
        LinearLayout view = new LinearLayout(getContext());
        view.setOrientation(LinearLayout.VERTICAL);
        view.setPadding(dp(left), dp(top), dp(right), dp(bottom));
        return view;
    }

    private void movePeriod(int direction) {
        selectDate(monthView ? selected.plusMonths(direction).withDayOfMonth(1) : selected.plusDays(direction));
    }

    private List<JSONObject> events() {
        List<JSONObject> result = items("events");
        result.sort((left, right) -> left.optString("start_at").compareTo(right.optString("start_at")));
        return result;
    }
    private List<JSONObject> todos() { return items("todos"); }

    private List<JSONObject> items(String key) {
        List<JSONObject> result = new ArrayList<>();
        JSONArray array = snapshot == null ? null : snapshot.optJSONArray(key);
        if (array != null) for (int i = 0; i < array.length(); i++) {
            JSONObject item = array.optJSONObject(i);
            if (item != null) result.add(item);
        }
        return result;
    }

    private static LocalDate date(String value) {
        try { return LocalDate.parse(value); } catch (Exception ignored) { return null; }
    }

    private List<CalendarProjection.Segment> segments(LocalDate day) {
        if (segmentsByDay.size() >= 90) segmentsByDay.clear();
        List<CalendarProjection.Segment> result = segmentsByDay.computeIfAbsent(day, date -> {
            JSONObject profile = snapshot == null ? null : snapshot.optJSONObject("profile");
            return CalendarProjection.forDay(events(), date, workTime(profile, "workday_start", "08:00"),
                    workTime(profile, "workday_end", "18:00"));
        });
        if (!calendar || showCompleted) return result;
        List<CalendarProjection.Segment> active = new ArrayList<>(result);
        active.removeIf(segment -> completed(segment.event));
        return active;
    }

    static java.time.LocalTime workTime(JSONObject profile, String field, String fallback) {
        try { return java.time.LocalTime.parse(profile == null ? fallback : profile.optString(field, fallback)); }
        catch (java.time.DateTimeException error) { return java.time.LocalTime.parse(fallback); }
    }

    private static boolean completed(JSONObject item) {
        return !item.isNull("completed_at") && !item.optString("completed_at").isEmpty();
    }

    private static int eventColor(String type) {
        switch (type) {
            case "interview": return Color.rgb(70, 99, 218);
            case "exam": return Color.rgb(202, 100, 62);
            case "course": return Color.rgb(124, 91, 176);
            case "meeting": return Color.rgb(0, 139, 143);
            default: return Color.rgb(91, 112, 128);
        }
    }

    @Override public boolean dispatchTouchEvent(MotionEvent event) {
        if (!calendar) return super.dispatchTouchEvent(event);
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                touchX = event.getX();
                touchY = event.getY();
                swiping = false;
                verticalDrag = false;
                super.dispatchTouchEvent(event);
                return true;
            case MotionEvent.ACTION_MOVE:
                if (swiping) return true;
                float x = Math.abs(event.getX() - touchX);
                float y = Math.abs(event.getY() - touchY);
                if (y > touchSlop && y >= x) verticalDrag = true;
                if (!verticalDrag && x > touchSlop && x > y * 1.35f) {
                    swiping = true;
                    MotionEvent cancel = MotionEvent.obtain(event);
                    cancel.setAction(MotionEvent.ACTION_CANCEL);
                    super.dispatchTouchEvent(cancel);
                    cancel.recycle();
                    return true;
                }
                break;
            case MotionEvent.ACTION_UP:
                if (swiping) {
                    float delta = event.getX() - touchX;
                    swiping = false;
                    if (Math.abs(delta) >= dp(56)) movePeriod(delta < 0 ? 1 : -1);
                    return true;
                }
                break;
            case MotionEvent.ACTION_CANCEL:
                swiping = false;
                break;
        }
        super.dispatchTouchEvent(event);
        return true;
    }
}
