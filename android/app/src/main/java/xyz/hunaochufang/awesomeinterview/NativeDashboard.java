package xyz.hunaochufang.awesomeinterview;

import android.animation.ValueAnimator;
import android.app.AlertDialog;
import android.app.Dialog;
import android.content.Context;
import android.content.res.ColorStateList;
import android.annotation.SuppressLint;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;
import android.view.ViewConfiguration;
import android.widget.CheckBox;
import android.widget.FrameLayout;
import android.widget.GridLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.HorizontalScrollView;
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
        default void toggleNavigation() {}
        default void createAt(LocalDate day, int minute) {
            createAt(day, minute, Math.min(1440, minute + 60));
        }
        /** Create an event with the start and end minutes selected on the timeline. */
        default void createAt(LocalDate day, int startMinute, int endMinute) { }
        void completeTodo(String id, boolean completed);
        void openIdeas();
        void deleteTodo(String id, String title);
        void openEvent(String id);
        /** Move a timeline card; the caller keeps the outbox and API contract. */
        void reschedule(String id, java.time.ZonedDateTime start, java.time.ZonedDateTime end);
        /** Change only the stored priority of an event or its repeat series. */
        void setPriority(String id, int priority);
    }

    private static final String OPTIONS = "calendar-controls";
    private static final String SHOW_COMPLETED = "show_completed";
    private static final int INK = Color.rgb(23, 41, 61);
    private static final int MUTED = Color.rgb(97, 115, 131);
    private static final int TEAL = Color.rgb(0, 139, 143);
    private static final int NOW_RED = Color.rgb(184, 49, 65);
    private static final int PALE = Color.rgb(226, 247, 245);
    private static final int LINE = Color.rgb(222, 231, 235);
    private static final int DRAFT_BLUE = Color.rgb(47, 111, 237);
    private static final int CALENDAR_INSET = 12;
    private static final int CURRENT_TIME_SP = 16;
    private static final int WEEK_CURRENT_TIME_SP = 12;
    private static final Typeface CLOCK_FACE = Typeface.create(Typeface.MONOSPACE, Typeface.BOLD);
    private static final String[] WEEKDAYS = {"一", "二", "三", "四", "五", "六", "日"};
    private static final String[] WEEK_HEADER = {"日", "1", "2", "3", "4", "5", "六"};
    private static final ZoneId ZONE = CalendarProjection.DISPLAY_ZONE;
    private final Actions actions;
    private final NativeNoteImages noteImages;
    private Dialog eventPreview;
    private final LinearLayout calendarHeader;
    private final LinearLayout periodHeader;
    private TextView dateHeading;
    private CalendarMode controlsMode;
    private boolean controlsDemo;
    private final FrameLayout canvas;
    private final ScrollView scroll;
    private final TextView todayButton;
    private final LinearLayout body;
    private final int touchSlop;
    private final int timeGutter;
    private final int weekTimeGutter;
    private final TextView[] hourLabels = new TextView[25];
    private JSONObject snapshot;
    private Runnable demoLogin;
    private Runnable readOnlyLogin;
    private boolean readOnly;
    private final java.util.Map<LocalDate, List<CalendarProjection.Segment>> segmentsByDay =
            new java.util.LinkedHashMap<>();
    private long priorityNow;
    private long nextPriorityChange;
    private final java.util.Map<CalendarProjection.Segment, CalendarPriority.State> priorities = new java.util.IdentityHashMap<>();
    private final List<Runnable> pinnedLabels = new ArrayList<>();
    private boolean calendarVisible;
    private LocalDate selected = LocalDate.now(ZONE);
    private enum CalendarMode { DAY, WEEK, MONTH, FULL_MONTH }
    private CalendarMode mode = CalendarMode.DAY;
    private boolean showCompleted;
    private boolean calendar;
    private LocalDate shownDay;
    private CalendarMode shownMode;
    private Integer focusMinute;
    private Integer pendingScroll;
    private ValueAnimator scrollAnimator;
    private float touchX, touchY;
    private boolean swiping, verticalDrag, resizing, resizeFromHeader, paging, draggingToday, pagingFromGrid;
    private int weekSpan = CalendarWindow.DEFAULT_WEEK_DAYS;
    private final ScaleGestureDetector scaleDetector;
    private boolean scaleActive;
    private float pinchStartDistance;
    private boolean pinchTracking;
    private HorizontalScrollView dayTimelineScroll;
    private boolean dayTimelineOverflow, timelineTouch;
    private View currentLine;
    private TextView currentTimeLabel;
    private int hiddenHour = -1;
    private LocalDate timelineToday = LocalDate.now(ZONE);
    private Drag drag;
    private TextView dragHint;
    private float rawX, rawY;

    /** A timeline card lifted by a long press: vertical moves time, horizontal moves priority. */
    private static final class Drag {
        final CalendarProjection.Segment segment;
        final View card;
        float downX, downY;
        final int height;
        int end;
        boolean waiting;
        enum Motion { NONE, START, END, MOVE, PRIORITY }
        Motion motion = Motion.NONE;
        final int baseStart, baseEnd, basePriority, effectivePriority;
        final boolean series, autoPriority;
        int start, priority;

        Drag(CalendarProjection.Segment segment, View card, float downX, float downY,
                CalendarPriority.State state) {
            this.segment = segment;
            this.card = card;
            this.height = card.getHeight();
            this.end = segment.endMinute;
            this.downX = downX;
            this.downY = downY;
            this.baseStart = segment.startMinute;
            this.baseEnd = segment.endMinute;
            this.basePriority = CalendarPriority.base(segment.event);
            this.effectivePriority = state.effective();
            this.autoPriority = state.effective() > 20 || state.effective() != basePriority;
            this.series = CalendarPriority.isRepeating(segment.event);
            this.start = baseStart;
            this.priority = basePriority;
        }

        boolean movedTime() { return start != baseStart || end != baseEnd; }

        boolean movedPriority() { return priority != basePriority; }
    }

    NativeDashboard(Context context, NativeNoteImages noteImages, Actions actions) {
        super(context);
        this.noteImages = noteImages;
        this.actions = actions;
        showCompleted = showsCompleted(context);
        setOrientation(VERTICAL);
        setBackgroundColor(Color.rgb(248, 251, 252));
        touchSlop = ViewConfiguration.get(context).getScaledTouchSlop();
        scaleDetector = new ScaleGestureDetector(context, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override public boolean onScale(ScaleGestureDetector detector) {
                if (mode != CalendarMode.WEEK) return false;
                if (detector.getScaleFactor() < 0.92f && weekSpan != CalendarWindow.FULL_WEEK_DAYS) {
                    weekSpan = CalendarWindow.FULL_WEEK_DAYS;
                    render();
                    return true;
                }
                if (detector.getScaleFactor() > 1.08f && weekSpan != CalendarWindow.DEFAULT_WEEK_DAYS) {
                    weekSpan = CalendarWindow.DEFAULT_WEEK_DAYS;
                    render();
                    return true;
                }
                return false;
            }
        });
        Paint clock = new Paint();
        clock.setTypeface(CLOCK_FACE);
        clock.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, CURRENT_TIME_SP,
                getResources().getDisplayMetrics()));
        timeGutter = Math.max(dp(56), (int) Math.ceil(clock.measureText("88:88")) + dp(12));
        clock.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, WEEK_CURRENT_TIME_SP,
                getResources().getDisplayMetrics()));
        weekTimeGutter = Math.max(dp(38), (int) Math.ceil(clock.measureText("88:88")) + dp(6));
        calendarHeader = vertical(CALENDAR_INSET, 8, CALENDAR_INSET, 0);
        calendarHeader.setBackgroundColor(Color.WHITE);
        periodHeader = vertical(0, 0, 0, 0);
        addView(calendarHeader, new LayoutParams(-1, -2));
        canvas = new FrameLayout(context);
        addView(canvas, new LayoutParams(-1, 0, 1));
        scroll = new ScrollView(context);
        scroll.setFillViewport(true);
        scroll.setVerticalScrollBarEnabled(false);
        canvas.addView(scroll, new FrameLayout.LayoutParams(-1, -1));
        scroll.setOnScrollChangeListener((view, x, y, oldX, oldY) -> {
            if (y != oldY) for (Runnable update : pinnedLabels) update.run();
        });
        body = vertical(0, 0, 0, 0);
        scroll.addView(body, new ScrollView.LayoutParams(-1, -2));
        todayButton = NativeButtons.make(context, "今", NativeButtons.Role.TONAL);
        todayButton.setBackground(background(PALE, 24, LINE));
        todayButton.setContentDescription("回到今天，可拖动");
        todayButton.setElevation(dp(4));
        todayButton.setOnClickListener(view -> {
            shownDay = null;
            focusMinute = minuteOfDay();
            selectDate(LocalDate.now(ZONE));
        });
        installTodayDrag();
        FrameLayout.LayoutParams todaySlot = new FrameLayout.LayoutParams(dp(48), dp(48), Gravity.BOTTOM | Gravity.END);
        todaySlot.setMargins(dp(12), dp(12), dp(16), dp(84));
        canvas.addView(todayButton, todaySlot);
        dragHint = new TextView(context);
        dragHint.setTextColor(Color.WHITE);
        dragHint.setTextSize(13);
        dragHint.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        dragHint.setPadding(dp(14), dp(8), dp(14), dp(8));
        GradientDrawable hintShape = new GradientDrawable();
        hintShape.setColor(0xff1b373a);
        hintShape.setCornerRadius(dp(16));
        dragHint.setBackground(hintShape);
        dragHint.setElevation(dp(10));
        dragHint.setClickable(false);
        dragHint.setFocusable(false);
        dragHint.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        dragHint.setVisibility(GONE);
        FrameLayout.LayoutParams hintSlot = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        hintSlot.bottomMargin = dp(84);
        canvas.addView(dragHint, hintSlot);
        render();
    }

    void setSnapshot(JSONObject value) {
        setSnapshot(value, null);
    }

    void setDemo(JSONObject value, Runnable login) { setSnapshot(value, login); }
    boolean showingDemo() { return demoLogin != null; }
    boolean showingCalendar() { return calendar; }

    /** Marks the cached calendar as read-only after the session expired; login is required to save. */
    void setReadOnly(boolean value, Runnable login) {
        readOnlyLogin = login;
        if (readOnly == value) return;
        readOnly = value;
        controlsMode = null;
        render();
    }

    boolean showingReadOnly() { return readOnly; }

    private void setSnapshot(JSONObject value, Runnable login) {
        if (eventPreview != null && (value == null || !NativeWorkspace.value(snapshot, "user_id")
                .equals(NativeWorkspace.value(value, "user_id")))) eventPreview.dismiss();
        snapshot = value;
        demoLogin = login;
        segmentsByDay.clear();
        render();
    }

    void showCalendar(boolean value) {
        if (calendar != value) {
            shownDay = null;
            scroll.scrollTo(0, 0);
        }
        calendar = value;
        render();
    }

    /** Calendar display choice, shared with the "My" sheet through the same preference. */
    static boolean showsCompleted(Context context) {
        return context.getSharedPreferences(OPTIONS, Context.MODE_PRIVATE).getBoolean(SHOW_COMPLETED, false);
    }

    static void setShowsCompleted(Context context, boolean value) {
        context.getSharedPreferences(OPTIONS, Context.MODE_PRIVATE).edit()
                .putBoolean(SHOW_COMPLETED, value).apply();
    }

    void applyShowsCompleted(boolean value) {
        if (showCompleted == value) return;
        showCompleted = value;
        render();
    }

    void showWeek() { changeMode(CalendarMode.WEEK); }

    void showToday() {
        selected = LocalDate.now(ZONE);
        mode = CalendarMode.DAY;
        shownDay = null;
        focusMinute = null;
        render();
    }

    void selectDate(LocalDate day) {
        selected = day;
        render();
    }

    void showSavedEvent(java.time.ZonedDateTime startsAt) {
        selected = startsAt.toLocalDate();
        mode = CalendarMode.DAY;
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
        cancelPeriodMotion();
        renderContents(false);
    }

    private int orientation = getResources().getConfiguration().orientation;
    private boolean landscape() {
        return orientation == android.content.res.Configuration.ORIENTATION_LANDSCAPE;
    }

    void refreshLayout(int newOrientation) {
        orientation = newOrientation;
        controlsMode = null;
        renderContents(true);
    }

    private void renderContents(boolean keepTimelineOffset) {
        clearDraft();
        body.setPadding(0, 0, 0, landscape() && calendar ? 0 : dp(84));
        if (landscape() && isMonth()) mode = CalendarMode.DAY;
        // 后台刷新会重建视图；先取消进行中的拖动，避免手势状态残留或误提交。
        if (drag != null) finishDrag(false);
        draggingToday = false;
        boolean sameCalendarPage = calendar && mode == shownMode && shownDay != null
                && (isMonth() ? java.time.YearMonth.from(selected).equals(java.time.YearMonth.from(shownDay))
                : selected.equals(shownDay));
        int previousOffset = sameCalendarPage || keepTimelineOffset
                ? (pendingScroll == null ? scroll.getScrollY() : pendingScroll) : -1;
        stopTimelineScroll();
        priorityNow = java.time.Instant.now().getEpochSecond();
        timelineToday = LocalDate.now(ZONE);
        nextPriorityChange = Long.MAX_VALUE;
        priorities.clear();
        pinnedLabels.clear();
        currentLine = null;
        currentTimeLabel = null;
        hiddenHour = -1;
        todayButton.setVisibility(calendar ? VISIBLE : GONE);
        calendarHeader.setVisibility(calendar ? VISIBLE : GONE);
        periodHeader.removeAllViews();
        body.removeAllViews();
        shownMode = mode;
        shownDay = calendar ? selected : null;
        if (calendar) renderCalendar(previousOffset);
        else renderHome();
        scheduleCalendarUpdate();
    }

    private void renderHome() {
        LinearLayout hero = new LinearLayout(getContext());
        hero.setOrientation(LinearLayout.VERTICAL);
        hero.setPadding(dp(20), dp(17), dp(20), dp(18));
        hero.setBackgroundColor(Color.WHITE);
        TextView title = text("本周待办", 24, INK, true);
        hero.addView(title);
        hero.addView(text(selected.format(DateTimeFormatter.ofPattern("yyyy 年 M 月 d 日")) +
                "  ·  周" + WEEKDAYS[selected.getDayOfWeek().getValue() - 1], 13,
                MUTED, false));
        addWeekStrip(hero);
        body.addView(hero);

        LinearLayout content = vertical(18, 18, 18, 26);
        body.addView(content);
        addTodoList(content);
        TextView agenda = text("当天日程", 19, INK, true);
        agenda.setPadding(0, dp(23), 0, dp(10));
        content.addView(agenda);
        addAgenda(content, selected);
        if (selected.equals(LocalDate.now(ZONE))) addHomeStatus(content);
    }

    private void addTodoList(LinearLayout content) {
        LinearLayout heading = new LinearLayout(getContext());
        heading.setGravity(Gravity.CENTER_VERTICAL);
        heading.addView(text("待办事项", 19, INK, true), new LinearLayout.LayoutParams(0, dp(45), 1));
        if (snapshot != null && !showingDemo()) {
            TextView add = NativeButtons.make(getContext(), "＋ 新建", NativeButtons.Role.TONAL);
            add.setOnClickListener(v -> actions.createTodo(selected));
            heading.addView(add, new LinearLayout.LayoutParams(-2, dp(48)));
        }
        content.addView(heading);
        if (!calendar && !showingDemo()) {
            TextView hint = text("勾选完成，长按可删除", 12, MUTED, false);
            hint.setPadding(0, 0, 0, dp(10));
            content.addView(hint);
        }
        LocalDate today = LocalDate.now(ZONE);
        int count = 0;
        for (JSONObject item : todos()) {
            LocalDate due = date(item.optString("due_date"));
            if (due == null || !(due.equals(selected) ||
                    (selected.equals(today) && due.isBefore(selected) && item.isNull("completed_at")))) continue;
            content.addView(todoRow(item, due.isBefore(selected)));
            count++;
        }
        if (count == 0) content.addView(empty(snapshot == null
                ? "正在同步待办…" : "这一天没有待办。"));
    }

    private void addHomeStatus(LinearLayout parent) {
        java.time.Instant now = java.time.Instant.now();
        List<JSONObject> upcoming = new ArrayList<>(), overdue = new ArrayList<>(), finished = new ArrayList<>();
        java.util.Set<String> todayIds = new java.util.HashSet<>();
        for (CalendarProjection.Segment segment : segments(selected)) todayIds.add(segment.event.optString("id"));
        for (JSONObject event : events()) {
            if (!event.isNull("cancelled_at")) continue;
            boolean deleted = CalendarProjection.isDeleted(event);
            JSONArray recurring = event.optJSONArray("repeat_weekdays");
            if (recurring != null && recurring.length() > 0) {
                try {
                    JSONObject occurrence = CalendarProjection.occurrence(event, selected);
                    if (occurrence == null || !CalendarProjection.isCompleted(occurrence)
                            || todayIds.contains(occurrence.optString("id"))) continue;
                    java.time.OffsetDateTime completion =
                            java.time.OffsetDateTime.parse(occurrence.getString("completed_at"));
                    if (completion.atZoneSameInstant(ZONE).toLocalDate().equals(selected)) finished.add(occurrence);
                } catch (java.time.DateTimeException | org.json.JSONException ignored) {}
                continue;
            }
            if (todayIds.contains(event.optString("id"))) continue;
            try {
                java.time.OffsetDateTime completion = event.isNull("completed_at")
                        ? null : java.time.OffsetDateTime.parse(event.optString("completed_at"));
                if (completion != null && completion.atZoneSameInstant(ZONE).toLocalDate().equals(selected)) {
                    finished.add(event);
                } else if (completion == null && !deleted) {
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
            var state = CalendarPriority.at(event, priorityNow);
            nextPriorityChange = Math.min(nextPriorityChange, state.nextChange());
            if (state.deadlineFill() != 0) row.setBackground(background(state.deadlineFill(), 12, LINE));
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
        row.setBackground(background(Color.WHITE, 16, LINE));
        CheckBox check = new CheckBox(getContext());
        check.setButtonTintList(ColorStateList.valueOf(TEAL));
        boolean done = !item.isNull("completed_at");
        check.setChecked(done);
        check.setContentDescription("完成待办：" + item.optString("title"));
        if (showingDemo()) {
            check.setEnabled(false);
        } else {
            check.setOnClickListener(v -> actions.completeTodo(item.optString("id"), item.isNull("completed_at")));
        }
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
        if (!showingDemo()) row.setOnLongClickListener(v -> {
            actions.deleteTodo(item.optString("id"), item.optString("title"));
            return true;
        });
        return row;
    }

    private void buildCalendarControls() {
        calendarHeader.removeAllViews();
        controlsMode = mode;
        controlsDemo = showingDemo();
        if (controlsDemo) {
            LinearLayout banner = new LinearLayout(getContext());
            banner.setGravity(Gravity.CENTER_VERTICAL);
            banner.setPadding(dp(12), 0, dp(4), 0);
            banner.setBackground(background(PALE, 12, Color.TRANSPARENT));
            banner.addView(text("示例日程", 13, INK, true), new LayoutParams(0, -2, 1));
            View login = NativeButtons.make(getContext(), "登录", NativeButtons.Role.TEXT);
            login.setOnClickListener(view -> { if (demoLogin != null) demoLogin.run(); });
            banner.addView(login, new LayoutParams(-2, dp(44)));
            calendarHeader.addView(banner, new LayoutParams(-1, -2));
        } else if (readOnly) {
            LinearLayout banner = new LinearLayout(getContext());
            banner.setGravity(Gravity.CENTER_VERTICAL);
            banner.setPadding(dp(12), 0, dp(4), 0);
            banner.setBackground(background(PALE, 12, Color.TRANSPARENT));
            banner.addView(text("只读缓存 · 登录后可保存修改", 13, INK, true), new LayoutParams(0, -2, 1));
            View login = NativeButtons.make(getContext(), "登录", NativeButtons.Role.TEXT);
            login.setOnClickListener(view -> { if (readOnlyLogin != null) readOnlyLogin.run(); });
            banner.addView(login, new LayoutParams(-2, dp(44)));
            calendarHeader.addView(banner, new LayoutParams(-1, -2));
        }
        LinearLayout dateRow = new LinearLayout(getContext());
        dateRow.setGravity(Gravity.CENTER_VERTICAL);
        dateHeading = text("", 19, INK, true);
        dateHeading.setMinimumHeight(dp(48));
        dateHeading.setOnClickListener(view -> new android.app.DatePickerDialog(getContext(),
                (picker, year, month, day) -> selectDate(LocalDate.of(year, month + 1, day)),
                selected.getYear(), selected.getMonthValue() - 1, selected.getDayOfMonth()).show());
        dateRow.addView(dateHeading, new LayoutParams(0, -2, 1));
        TextView urgency = NativeButtons.make(getContext(), "紧迫度", NativeButtons.Role.TEXT);
        urgency.setTextSize(13);
        urgency.setPadding(dp(6), 0, dp(6), 0);
        urgency.setContentDescription("查看期限紧迫度对照表");
        urgency.setOnClickListener(view -> showDeadlineLegend());
        dateRow.addView(urgency, new LayoutParams(-2, dp(48)));
        addPeriodArrow(dateRow, -1);
        addPeriodArrow(dateRow, 1);

        LinearLayout switcher = new LinearLayout(getContext());
        switcher.setBackground(background(Color.rgb(236, 244, 245), 12, Color.TRANSPARENT));
        addViewOption(switcher, "日视图", CalendarMode.DAY);
        addViewOption(switcher, "周视图", CalendarMode.WEEK);
        if (landscape()) {
            dateHeading.setTextSize(16);
            dateRow.addView(switcher, new LayoutParams(dp(148), -2));
            TextView menu = text("☰", 21, INK, true);
            menu.setGravity(Gravity.CENTER);
            menu.setContentDescription("显示或隐藏底部导航");
            menu.setOnClickListener(v -> actions.toggleNavigation());
            dateRow.addView(menu, new LayoutParams(dp(48), dp(48)));
            calendarHeader.addView(dateRow);
        } else {
            addViewOption(switcher, "月视图", CalendarMode.MONTH);
            calendarHeader.addView(dateRow);
            calendarHeader.addView(switcher);
        }
        if (mode == CalendarMode.FULL_MONTH)
            addResizeHandle(calendarHeader, "⌃", "收起全屏月视图", () -> changeMode(CalendarMode.MONTH));
        calendarHeader.addView(periodHeader, new LayoutParams(-1, -2));
    }

    private void showDeadlineLegend() {
        LinearLayout body = vertical(24, 12, 24, 8);
        String[] labels = {"超过72小时 · 常态色", "72小时内 · 浅黄", "24小时内 · 暖黄",
                "6小时内 · 浅橙", "1小时内 / 逾期 · 柔红"};
        for (int i = 0; i < labels.length; i++) {
            LinearLayout row = new LinearLayout(getContext());
            row.setGravity(Gravity.CENTER_VERTICAL);
            View swatch = new View(getContext());
            int fill = i == 0 ? CalendarPalette.forPriority(10).fill() : CalendarPriority.deadlineFillAt(i - 1);
            swatch.setBackground(background(fill, 4, LINE));
            LinearLayout.LayoutParams swatchParams = new LayoutParams(dp(28), dp(22));
            swatchParams.setMarginEnd(dp(12));
            row.addView(swatch, swatchParams);
            row.addView(text(labels[i], 15, INK, false));
            body.addView(row, new LayoutParams(-1, dp(44)));
        }
        TextView note = text("底色表示期限，细边线表示手动优先级。临期任务按剩余时间自动获得 21–30 的显示优先级并靠左排列，手动优先级 1–20 由细边线表示。重复、已完成及已废除的日程不参与期限变色。", 13, INK, false);
        note.setPadding(0, dp(8), 0, 0);
        body.addView(note, new LayoutParams(-1, -2));
        new AlertDialog.Builder(getContext()).setTitle("期限紧迫度对照表")
                .setView(body).setPositiveButton("关闭", null).show();
    }

    private void renderCalendar(int previousOffset) {
        if (controlsMode != mode || controlsDemo != showingDemo()) buildCalendarControls();
        String datePattern = isMonth() ? "yyyy年M月" : "yyyy年M月d日";
        String heading = selected.format(DateTimeFormatter.ofPattern(datePattern));
        if (mode == CalendarMode.WEEK) {
            LocalDate end = selected.plusDays(weekSpan - 1);
            heading = selected.format(DateTimeFormatter.ofPattern("yyyy年M月d日")) + "–"
                    + end.format(DateTimeFormatter.ofPattern(
                    end.getYear() == selected.getYear() ? "M月d日" : "yyyy年M月d日"));
        }
        dateHeading.setText(heading);
        dateHeading.setContentDescription("选择日期，当前 " + selected);

        if (isMonth()) {
            renderMonth(mode == CalendarMode.FULL_MONTH);
            restoreScroll(Math.max(0, previousOffset), false);
        } else if (mode == CalendarMode.WEEK) {
            renderWeek(previousOffset);
        } else {
            addCalendarStrip(periodHeader);
            List<CalendarProjection.Segment> entries = new ArrayList<>(segments(selected));
            entries.sort(java.util.Comparator.comparingInt(segment -> segment.startMinute));
            renderDayTimeline(entries, previousOffset);
        }
    }

    private boolean isMonth() {
        return mode == CalendarMode.MONTH || mode == CalendarMode.FULL_MONTH;
    }

    private void addPeriodArrow(LinearLayout row, int direction) {
        TextView arrow = NativeButtons.make(getContext(), direction < 0 ? "‹" : "›", NativeButtons.Role.TEXT);
        arrow.setTextSize(25);
        arrow.setContentDescription(isMonth() ? (direction < 0 ? "上个月" : "下个月")
                : mode == CalendarMode.WEEK ? (weekSpan == CalendarWindow.FULL_WEEK_DAYS
                    ? (direction < 0 ? "前一周" : "后一周")
                    : (direction < 0 ? "前三天" : "后三天"))
                : (direction < 0 ? "前一天" : "后一天"));
        arrow.setOnClickListener(view -> movePeriod(direction));
        row.addView(arrow, new LayoutParams(dp(48), dp(48)));
    }

    private void addViewOption(LinearLayout switcher, String label, CalendarMode optionMode) {
        boolean active = optionMode == mode || optionMode == CalendarMode.MONTH && isMonth();
        TextView option = NativeButtons.make(getContext(), label,
                active ? NativeButtons.Role.PRIMARY : NativeButtons.Role.TEXT);
        option.setPadding(dp(4), 0, dp(4), 0);
        option.setSelected(active);
        option.setOnClickListener(view -> {
            if (!active) changeMode(optionMode);
        });
        switcher.addView(option, new LayoutParams(0, -2, 1));
    }

    private void addCalendarStrip(LinearLayout parent) {
        LinearLayout strip = new LinearLayout(getContext());
        LocalDate monday = selected.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY));
        for (int i = 0; i < 7; i++) {
            LocalDate day = monday.plusDays(i);
            strip.addView(calendarDay(day, false, WEEKDAYS[i]), new LayoutParams(0, -2, 1));
        }
        LayoutParams layout = new LayoutParams(-1, -2);
        layout.topMargin = dp(4);
        parent.addView(strip, layout);
    }

    private void renderMonth(boolean full) {
        dayTimelineScroll = null;
        dayTimelineOverflow = false;
        LinearLayout month = vertical(CALENDAR_INSET, 2, CALENDAR_INSET, 4);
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
        long rows = (java.time.temporal.ChronoUnit.DAYS.between(first, last) + 1) / 7;
        for (int i = 0; !first.plusDays(i).isAfter(last); i++) {
            LocalDate day = first.plusDays(i);
            GridLayout.LayoutParams spec = new GridLayout.LayoutParams(
                    GridLayout.spec(i / 7), GridLayout.spec(i % 7, 1f));
            spec.width = 0;
            spec.height = -2;
            LinearLayout cell = calendarDay(day, day.getMonth() != visibleMonth.getMonth(), null);
            if (full) {
                cell.setGravity(Gravity.TOP | Gravity.CENTER_HORIZONTAL);
                cell.setMinimumHeight(Math.max(dp(70), (int) ((canvas.getHeight() - dp(154)) / rows)));
                addMonthEvents(cell, day);
            }
            grid.addView(cell, spec);
        }
        month.addView(grid);
        body.addView(month);
        if (full) return;
        addResizeHandle(month, "⌄", "展开全屏月视图", () -> changeMode(CalendarMode.FULL_MONTH));
        View shadow = new View(getContext());
        shadow.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{0x260f172a, 0x000f172a}));
        body.addView(shadow, new LayoutParams(-1, dp(8)));
        LinearLayout agenda = vertical(16, 8, 16, 20);
        String label = selected.format(DateTimeFormatter.ofPattern("M月d日"))
                + " 周" + WEEKDAYS[selected.getDayOfWeek().getValue() - 1];
        if (selected.equals(LocalDate.now(ZONE))) label += " · 今天";
        agenda.addView(text(label, 14, MUTED, true));
        addTodoList(agenda);
        TextView scheduleHeading = text("当天日程", 19, INK, true);
        scheduleHeading.setPadding(0, dp(12), 0, 0);
        agenda.addView(scheduleHeading);
        addAgenda(agenda, selected);
        body.addView(agenda);
    }

    private void addMonthEvents(LinearLayout cell, LocalDate day) {
        List<CalendarProjection.Segment> entries = byPriority(segments(day));
        for (int i = 0; i < Math.min(entries.size(), 2); i++) {
            var item = entries.get(i);
            JSONObject event = item.event;
            var palette = colors(item);
            TextView chip = text(event.optString("title"), 10, palette.title(), true);
            chip.setSingleLine(true);
            chip.setEllipsize(android.text.TextUtils.TruncateAt.END);
            chip.setPadding(dp(3), 0, dp(2), 0);
            chip.setBackground(background(palette.fill(), 4, Color.TRANSPARENT));
            chip.setOnClickListener(view -> previewEvent(event));
            LayoutParams chipSlot = new LayoutParams(-1, dp(19));
            chipSlot.setMargins(dp(2), dp(2), dp(2), 0);
            cell.addView(chip, chipSlot);
        }
        if (entries.size() > 2) {
            TextView more = text("+" + (entries.size() - 2), 10, MUTED, false);
            cell.addView(more);
            more.setOnClickListener(view -> {
                selected = day;
                changeMode(CalendarMode.MONTH);
            });
        }
    }

    private void addResizeHandle(LinearLayout parent, String mark, String description, Runnable change) {
        TextView handle = text(mark, 20, Color.rgb(146, 168, 171), true);
        handle.setGravity(Gravity.CENTER);
        handle.setContentDescription(description);
        handle.setOnClickListener(view -> change.run());
        handle.setFocusable(true);
        parent.addView(handle, new LayoutParams(-1, dp(38)));
    }

    private LinearLayout calendarDay(LocalDate day, boolean outside, String weekdayLabel) {
        return calendarDay(day, outside, weekdayLabel, false);
    }

    private LinearLayout calendarDay(LocalDate day, boolean outside, String weekdayLabel, boolean inline) {
        LinearLayout cell = vertical(0, 3, 0, 3);
        cell.setGravity(Gravity.CENTER);
        cell.setMinimumHeight(dp(48));
        boolean active = day.equals(selected);
        boolean today = day.equals(LocalDate.now(ZONE));
        int count = segments(day).size();
        TextView number = text(Integer.toString(day.getDayOfMonth()), 14,
                active ? Color.WHITE : today ? TEAL : outside ? MUTED : INK, active || today);
        number.setGravity(Gravity.CENTER);
        if (active || today) number.setBackground(background(active ? Color.rgb(0, 122, 127) : PALE, 20, Color.TRANSPARENT));
        if (weekdayLabel != null && inline) {
            LinearLayout row = new LinearLayout(getContext());
            row.setGravity(Gravity.CENTER);
            TextView weekday = text(weekdayLabel, 11, MUTED, false);
            weekday.setGravity(Gravity.CENTER);
            row.addView(weekday);
            LayoutParams numberSlot = new LayoutParams(dp(32), dp(28));
            numberSlot.leftMargin = dp(4);
            row.addView(number, numberSlot);
            cell.addView(row);
        } else {
            if (weekdayLabel != null) {
                TextView weekday = text(weekdayLabel, 11, MUTED, false);
                weekday.setGravity(Gravity.CENTER);
                cell.addView(weekday);
            }
            cell.addView(number, new LayoutParams(dp(32), dp(28)));
        }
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

    private void chooseSpanning(List<CalendarProjection.Segment> events, String heading) {
        if (events.size() == 1) {
            previewEvent(events.get(0).event);
            return;
        }
        NativeScheduleUi.sheet(getContext(), heading, (dialog, body) -> {
            for (CalendarProjection.Segment segment : events) {
                JSONObject event = segment.event;
                body.addView(NativeScheduleUi.choice(getContext(), event,
                        colors(segment).accent(), priority(segment).deadlineFill(), () -> {
                            dialog.dismiss();
                            previewEvent(event);
                        }));
            }
        });
    }

    private void previewEvent(JSONObject event) {
        if (!showingDemo()) {
            actions.openEvent(event.optString("id"));
            return;
        }
        NativeScheduleUi.sheet(getContext(), event.optString("title"), (dialog, content) -> {
            eventPreview = dialog;
            dialog.setOnDismissListener(ignored -> {
                if (eventPreview == dialog) eventPreview = null;
            });
            content.addView(NativeScheduleUi.timeCard(getContext(), event));
            String location = NativeWorkspace.value(event, "location_text");
            if (!location.trim().isEmpty()) {
                TextView detail = text(location, 14, INK, false);
                detail.setMaxLines(2);
                detail.setEllipsize(android.text.TextUtils.TruncateAt.END);
                detail.setPadding(dp(4), dp(8), dp(4), 0);
                content.addView(detail);
            }
            noteImages.render(content, NativeWorkspace.value(event, "note"), true);
            String remark = NativeWorkspace.value(event, "completion_note");
            if (!remark.isEmpty() && !event.isNull("completed_at")) {
                content.addView(text("完成注释", 14, INK, true));
                noteImages.render(content, remark, true);
            }
        });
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
            var palette = colors(segment);
            line.setBackground(background(palette.fill(), 16, LINE));
            View stripe = new View(getContext());
            stripe.setBackground(background(palette.accent(), 4, Color.TRANSPARENT));
            line.addView(stripe, new LinearLayout.LayoutParams(dp(4), dp(38)));
            LinearLayout words = new LinearLayout(getContext());
            words.setPadding(dp(12), 0, 0, 0);
            words.setOrientation(LinearLayout.VERTICAL);
            String status = item.optBoolean("awaiting_sync") ? " · 待同步" : !item.isNull("cancelled_at") ? " · 已废除" : "";
            TextView title = text((completed(item) ? "✓ " : "") + item.optString("title") + status, 15,
                    completed(item) ? MUTED : palette.title(), true);
            words.addView(title);
            String when = String.format(java.util.Locale.ROOT, "%02d:%02d–%02d:%02d",
                    segment.startMinute / 60, segment.startMinute % 60, segment.endMinute / 60, segment.endMinute % 60);
            if (segment.before) when += " · 从前一天延续";
            if (segment.after) when += " · 延续到次日";
            if (item.optBoolean("all_day")) when = "全天";
            words.addView(text(when, 12, palette.secondary(), false));
            line.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
            line.setOnClickListener(v -> previewEvent(item));
            parent.addView(line);
        }
        if (count == 0) parent.addView(empty(snapshot == null
                ? "正在同步日程…" : "这一天没有日程。"));
    }

    private void renderDayTimeline(List<CalendarProjection.Segment> day, int previousOffset) {
        FrameLayout axes = new FrameLayout(getContext());
        axes.setBackgroundColor(Color.WHITE);
        axes.setClipChildren(false);
        addTimeGrid(axes, false);
        List<CalendarProjection.Segment> ordinary = new ArrayList<>();
        List<CalendarProjection.Segment> recurring = new ArrayList<>();
        for (var segment : day) (CalendarPriority.isRepeating(segment.event) ? recurring : ordinary).add(segment);
        FrameLayout columns = new FrameLayout(getContext());
        columns.setClipChildren(false);
        FrameLayout.LayoutParams gridColumns = new FrameLayout.LayoutParams(-1, -1);
        gridColumns.leftMargin = timeGutter + dp(2);
        axes.addView(columns, gridColumns);
        enableDraft(columns, selected);
        FrameLayout normalColumn = new FrameLayout(getContext());
        FrameLayout repeatColumn = new FrameLayout(getContext());
        int normalWidth = addTimelineCards(normalColumn, ordinary, false);
        int repeatWidth = addTimelineCards(repeatColumn, recurring, true);
        if (normalWidth > 0)
            columns.addView(normalColumn, new FrameLayout.LayoutParams(normalWidth, -1, Gravity.LEFT));
        if (repeatWidth > 0)
            columns.addView(repeatColumn, new FrameLayout.LayoutParams(repeatWidth, -1, Gravity.RIGHT));
        enableDraft(normalColumn, selected);
        enableDraft(repeatColumn, selected);
        int spacing = normalWidth > 0 && repeatWidth > 0 ? dp(6) : 0;
        axes.setMinimumWidth(timeGutter + dp(2) + normalWidth + repeatWidth + spacing);
        if (selected.equals(LocalDate.now(ZONE))) addCurrentTime(axes, false);
        HorizontalScrollView wideTimeline = new HorizontalScrollView(getContext());
        wideTimeline.setFillViewport(true);
        wideTimeline.setHorizontalScrollBarEnabled(true);
        wideTimeline.setScrollbarFadingEnabled(false);
        wideTimeline.addView(axes, new FrameLayout.LayoutParams(-2, -1));
        dayTimelineScroll = wideTimeline;
        dayTimelineOverflow = false;
        TextView scrollHint = text("左右滑动查看全部任务", 12, MUTED, false);
        scrollHint.setPadding(dp(12), dp(4), dp(12), dp(4));
        scrollHint.setVisibility(GONE);
        periodHeader.addView(scrollHint, new LayoutParams(-1, -2));
        body.addView(wideTimeline, new LayoutParams(-1, timelinePosition(1440) + dp(36)));
        wideTimeline.post(() -> {
            dayTimelineOverflow = axes.getWidth() > wideTimeline.getWidth();
            scrollHint.setVisibility(dayTimelineOverflow ? VISIBLE : GONE);
        });
        int firstTimed = day.isEmpty() ? 8 * 60 : day.get(0).startMinute;
        int initialMinute = selected.equals(LocalDate.now(ZONE)) ? minuteOfDay() : firstTimed;
        focusTimeline(previousOffset, initialMinute);
    }

    private void renderWeek(int previousOffset) {
        dayTimelineScroll = null;
        dayTimelineOverflow = false;
        LocalDate[] days = CalendarWindow.week(selected, weekSpan);
        LinearLayout dates = new LinearLayout(getContext());
        dates.setPadding(weekTimeGutter, 0, 0, 0);
        LinearLayout allDayRow = new LinearLayout(getContext());
        allDayRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView allDayLabel = text("全天", 10, MUTED, true);
        allDayLabel.setGravity(Gravity.CENTER);
        allDayRow.addView(allDayLabel, new LayoutParams(weekTimeGutter, -2));
        boolean hasAllDay = false;
        FrameLayout axes = new FrameLayout(getContext());
        axes.setBackgroundColor(Color.WHITE);
        addTimeGrid(axes, true);
        LinearLayout columns = new LinearLayout(getContext());
        FrameLayout.LayoutParams columnsSlot = new FrameLayout.LayoutParams(-1, -1);
        columnsSlot.leftMargin = weekTimeGutter;
        axes.addView(columns, columnsSlot);
        var chronological = java.util.Comparator.comparingInt((CalendarProjection.Segment item) -> item.startMinute);
        for (int i = 0; i < days.length; i++) {
            LocalDate day = days[i];
            List<CalendarProjection.Segment> entries = segments(day);
            View dateCell = weekSpan == CalendarWindow.FULL_WEEK_DAYS
                    ? calendarDay(day, false, WEEK_HEADER[i])
                    : calendarDay(day, false, "周" + WEEKDAYS[day.getDayOfWeek().getValue() - 1], true);
            if (day.equals(selected) && !entries.isEmpty()) {
                String heading = day.format(DateTimeFormatter.ofPattern("M月d日")) + "的日程";
                dateCell.setContentDescription(dateCell.getContentDescription() + "，点按查看当天日程");
                dateCell.setOnClickListener(v -> chooseSpanning(entries, heading));
            }
            dates.addView(dateCell, new LayoutParams(0, -2, 1));
            FrameLayout column = new FrameLayout(getContext());
            View divider = new View(getContext());
            divider.setBackgroundColor(LINE);
            column.addView(divider, new FrameLayout.LayoutParams(dp(1), -1));
            List<CalendarProjection.Segment> timed = new ArrayList<>();
            List<CalendarProjection.Segment> allDay = new ArrayList<>();
            for (var segment : entries) {
                if (segment.event.optBoolean("all_day")) allDay.add(segment);
                else timed.add(segment);
            }
            hasAllDay |= !allDay.isEmpty();
            addWeekAllDayCell(allDayRow, day, allDay);
            timed.sort(chronological);
            enableDraft(column, day);
            List<CalendarProjection.Segment> normal = new ArrayList<>();
            List<CalendarProjection.Segment> repeats = new ArrayList<>();
            for (var entry : timed) (CalendarPriority.isRepeating(entry.event) ? repeats : normal).add(entry);
            if (!normal.isEmpty() && !repeats.isEmpty()) {
                LinearLayout lanes = new LinearLayout(getContext());
                FrameLayout left = new FrameLayout(getContext());
                FrameLayout right = new FrameLayout(getContext());
                lanes.addView(left, new LayoutParams(0, -1, 1));
                lanes.addView(right, new LayoutParams(0, -1, 1));
                column.addView(lanes, new FrameLayout.LayoutParams(-1, -1));
                addWeekCards(left, normal);
                addWeekCards(right, repeats);
                enableDraft(left, day);
                enableDraft(right, day);
            } else addWeekCards(column, timed);
            columns.addView(column, new LayoutParams(0, -1, 1));
        }
        periodHeader.addView(dates);
        if (hasAllDay) {
            periodHeader.addView(allDayRow, new LayoutParams(-1, -2));
            View separator = new View(getContext());
            separator.setBackgroundColor(LINE);
            periodHeader.addView(separator, new LayoutParams(-1, dp(1)));
        }
        LocalDate today = LocalDate.now(ZONE);
        boolean currentWindow = CalendarWindow.contains(selected, today, weekSpan);
        if (currentWindow) addCurrentTime(axes, true);
        LayoutParams grid = new LayoutParams(-1, timelinePosition(1440) + dp(36));
        grid.setMargins(dp(CALENDAR_INSET), 0, dp(CALENDAR_INSET), 0);
        body.addView(axes, grid);
        focusTimeline(previousOffset, currentWindow ? minuteOfDay() : 8 * 60);
    }

    private void addWeekAllDayCell(LinearLayout row, LocalDate day, List<CalendarProjection.Segment> entries) {
        FrameLayout cell = new FrameLayout(getContext());
        row.addView(cell, new LayoutParams(0, -2, 1));
        if (entries.isEmpty()) return;
        var ordered = byPriority(entries);
        var first = ordered.get(0);
        var palette = colors(first);
        String title = first.event.optString("title");
        boolean multiple = ordered.size() > 1;
        TextView bar = text(multiple ? ordered.size() + " 项 ›" : title, 11, palette.title(), true);
        bar.setMinHeight(dp(22));
        bar.setPadding(0, dp(2), 0, dp(2));
        bar.setGravity(Gravity.CENTER);
        bar.setSingleLine(true);
        bar.setEllipsize(android.text.TextUtils.TruncateAt.END);
        bar.setBackground(background(palette.fill(), 4, Color.TRANSPARENT));
        bar.setContentDescription(day + "，全天，" + (multiple ? ordered.size() + " 项日程" : title));
        bar.setOnClickListener(v -> chooseSpanning(ordered, day.format(DateTimeFormatter.ofPattern("M月d日")) + "全天日程"));
        FrameLayout.LayoutParams position = new FrameLayout.LayoutParams(-1, -2);
        position.setMargins(dp(1), dp(1), dp(1), dp(3));
        cell.addView(bar, position);
    }

    private void addTimeGrid(FrameLayout axes, boolean week) {
        int gutter = week ? weekTimeGutter : timeGutter;
        for (int hour = 0; hour <= 24; hour++) {
            TextView time = text(String.format(java.util.Locale.ROOT, "%02d:00", hour), week ? 11 : 12, MUTED, false);
            time.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
            time.setPadding(dp(week ? 1 : 4), 0, dp(week ? 5 : 8), 0);
            FrameLayout.LayoutParams hourLabel = new FrameLayout.LayoutParams(gutter, dp(20));
            hourLabel.topMargin = dp(hour * 52);
            axes.addView(time, hourLabel);
            hourLabels[hour] = time;
            View rule = new View(getContext());
            rule.setBackgroundColor(LINE);
            FrameLayout.LayoutParams ruleLayout = new FrameLayout.LayoutParams(-1, dp(1));
            ruleLayout.leftMargin = gutter;
            ruleLayout.topMargin = dp(hour * 52 + 9);
            axes.addView(rule, ruleLayout);
        }
    }

    private void addWeekCards(FrameLayout column, List<CalendarProjection.Segment> entries) {
        List<CalendarProjection.Segment> grouped = new ArrayList<>();
        int groupEnd = 0;
        for (CalendarProjection.Segment event : entries) {
            int top = timelinePosition(event.startMinute);
            if (!grouped.isEmpty() && top >= groupEnd) {
                addWeekCard(column, grouped, groupEnd);
                grouped = new ArrayList<>();
                groupEnd = 0;
            }
            grouped.add(event);
            groupEnd = Math.max(groupEnd, Math.max(top + dp(32), timelinePosition(event.endMinute)));
        }
        if (!grouped.isEmpty()) addWeekCard(column, grouped, groupEnd);
    }

    private void addWeekCard(FrameLayout column, List<CalendarProjection.Segment> entries, int bottom) {
        int top = timelinePosition(entries.get(0).startMinute);
        int height = bottom - top;
        LinearLayout card = vertical(2, 3, 2, 3);
        var ordered = entries.size() > 1 ? byPriority(entries) : entries;
        var first = ordered.get(0);
        var palette = colors(first);
        String firstTitle = first.event.optString("title");
        card.setBackground(new android.graphics.drawable.RippleDrawable(ColorStateList.valueOf(0x26007a7f),
                background(palette.fill(), 5, palette.accent()), null));
        TextView title = weekCardTitle(firstTitle, palette.title(), true);
        int budget = Math.max(1, (height - dp(8)) / title.getLineHeight());
        int visibleTitles = entries.size() > 1 && budget >= 6 ? 2 : 1;
        int remaining = entries.size() - visibleTitles;
        boolean showCount = remaining > 0 && budget >= 3;
        if (showCount) budget--;
        title.setMaxLines(Math.min(3, budget / visibleTitles));
        card.addView(title, new LayoutParams(-1, -2));
        if (visibleTitles == 2) {
            TextView second = weekCardTitle(ordered.get(1).event.optString("title"), palette.title(), false);
            second.setMaxLines(Math.min(3, budget - title.getMaxLines()));
            LayoutParams secondSlot = new LayoutParams(-1, -2);
            secondSlot.topMargin = dp(2);
            card.addView(second, secondSlot);
        }
        if (showCount)
            card.addView(weekCardTitle("+" + remaining, palette.secondary(), false), new LayoutParams(-1, -2));
        String heading = entries.size() > 1 ? entries.size() + " 项日程" : firstTitle;
        card.setContentDescription(heading + (entries.size() > 1 ? "，" + firstTitle : "")
                + "，" + formatTime(entries.get(0).startMinute));

        FrameLayout.LayoutParams slot = new FrameLayout.LayoutParams(-1, height);
        slot.setMargins(dp(1), top, dp(1), 0);
        FrameLayout frame = new FrameLayout(getContext());
        frame.setBackground(card.getBackground());
        card.setBackground(null);
        frame.setContentDescription(card.getContentDescription());
        frame.setOnClickListener(view -> chooseSpanning(ordered, heading));
        if (ordered.size() == 1 && !showingDemo())
            frame.setOnLongClickListener(view -> beginDrag(first, view));
        frame.addView(card, new FrameLayout.LayoutParams(-1, -2));
        pinLabel(frame, card, top);
        column.addView(frame, slot);
    }

    private TextView weekCardTitle(String title, int color, boolean bold) {
        TextView label = text(title, 11, color, bold);
        label.setIncludeFontPadding(false);
        label.setEllipsize(android.text.TextUtils.TruncateAt.END);
        label.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return label;
    }

    private void addCurrentTime(FrameLayout axes, boolean week) {
        LinearLayout marker = new LinearLayout(getContext());
        marker.setGravity(Gravity.CENTER_VERTICAL);
        int minute = minuteOfDay();
        currentTimeLabel = text(formatTime(minute), week ? WEEK_CURRENT_TIME_SP : CURRENT_TIME_SP, NOW_RED, true);
        currentTimeLabel.setTypeface(CLOCK_FACE);
        currentTimeLabel.setSingleLine(true);
        currentTimeLabel.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        currentTimeLabel.setIncludeFontPadding(false);
        currentTimeLabel.setPadding(dp(week ? 1 : 4), 0, dp(week ? 5 : 8), 0);
        marker.addView(currentTimeLabel, new LayoutParams(week ? weekTimeGutter : timeGutter, -2));
        View stroke = new View(getContext());
        stroke.setBackgroundColor(NOW_RED);
        marker.addView(stroke, new LayoutParams(0, dp(1), 1));
        marker.setContentDescription("当前时间 " + currentTimeLabel.getText());
        currentTimeLabel.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        FrameLayout.LayoutParams position = new FrameLayout.LayoutParams(-1, -2);
        position.topMargin = timelinePosition(minute) - dp(8);
        axes.addView(marker, position);
        marker.addOnLayoutChangeListener((view, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            if (bottom - top != oldBottom - oldTop) positionCurrentTime(view, minuteOfDay());
        });
        currentLine = marker;
        hideNearestHour(minute);
    }

    private void hideNearestHour(int minute) {
        int nearest = (minute + 30) / 60;
        if (nearest == hiddenHour) return;
        if (hiddenHour >= 0) hourLabels[hiddenHour].setVisibility(VISIBLE);
        hourLabels[nearest].setVisibility(INVISIBLE);
        hiddenHour = nearest;
    }

    private void positionCurrentTime(View marker, int minute) {
        FrameLayout.LayoutParams params = (FrameLayout.LayoutParams) marker.getLayoutParams();
        int top = Math.max(0, timelinePosition(minute) - marker.getHeight() / 2);
        if (params.topMargin != top) {
            params.topMargin = top;
            marker.setLayoutParams(params);
        }
    }

    private void focusTimeline(int previousOffset, int initialMinute) {
        boolean focus = previousOffset < 0 || focusMinute != null;
        int offsetOrAnchor = focus ? timelinePosition(focusMinute == null ? initialMinute : focusMinute) : previousOffset;
        focusMinute = null;
        restoreScroll(offsetOrAnchor, focus);
    }

    private void restoreScroll(int offsetOrAnchor, boolean center) {
        View firstChild = body.getChildAt(0);
        scroll.getViewTreeObserver().addOnGlobalLayoutListener(new android.view.ViewTreeObserver.OnGlobalLayoutListener() {
            @Override public void onGlobalLayout() {
                if (body.getChildAt(0) == firstChild && !scroll.isShown()) return;
                scroll.getViewTreeObserver().removeOnGlobalLayoutListener(this);
                if (body.getChildAt(0) != firstChild || firstChild == null) return;
                if (!center) { scroll.scrollTo(0, offsetOrAnchor); return; }
                int visible = Math.max(0, scroll.getHeight() - body.getPaddingBottom());
                int max = Math.max(0, body.getHeight() - scroll.getHeight());
                int target = Math.max(0, Math.min(max, offsetOrAnchor - visible / 2));
                animateTimelineTo(target);
            }
        });
    }

    private void animateTimelineTo(int target) {
        int from = scroll.getScrollY();
        if (from == target) return;
        pendingScroll = target;
        scrollAnimator = ValueAnimator.ofInt(from, target);
        scrollAnimator.setDuration(Math.min(1000, 540 + Math.abs(target - from) / 3));
        scrollAnimator.setInterpolator(new android.view.animation.AccelerateDecelerateInterpolator());
        scrollAnimator.addUpdateListener(animator -> scroll.scrollTo(0, (int) animator.getAnimatedValue()));
        scrollAnimator.addListener(new android.animation.AnimatorListenerAdapter() {
            @Override public void onAnimationEnd(android.animation.Animator animation) {
                if (animation == scrollAnimator) {
                    pendingScroll = null;
                    scrollAnimator = null;
                }
            }
        });
        scrollAnimator.start();
    }

    private void stopTimelineScroll() {
        if (scrollAnimator != null) scrollAnimator.cancel();
        pendingScroll = null;
    }

    private int addTimelineCards(FrameLayout axes, List<CalendarProjection.Segment> entries, boolean alignEnd) {
        if (entries.isEmpty()) return 0;
        List<CalendarLanes.Interval> intervals = new ArrayList<>();
        List<View> cards = new ArrayList<>();
        int[] desiredWidths = new int[entries.size()];
        for (int index = 0; index < entries.size(); index++) {
            var item = entries.get(index);
            int top = timelinePosition(item.startMinute);
            int height = Math.max(dp(34), timelinePosition(item.endMinute) - top);
            intervals.add(new CalendarLanes.Interval(top, top + height));
            var state = priority(item);
            var palette = colors(item);
            String title = item.event.optString("title");
            boolean allDay = item.event.optBoolean("all_day");
            String time = allDay ? "全天" : (item.isSpanning() ? "跨天 · " : "")
                    + formatTime(item.startMinute) + "–" + formatTime(item.endMinute);
            String detail = time;

            FrameLayout card = new FrameLayout(getContext());
            var shape = background(palette.fill(), 7, palette.accent());
            float radius = dp(7);
            float start = item.before ? 0 : radius;
            float end = item.after ? 0 : radius;
            shape.setCornerRadii(new float[]{start, start, start, start, end, end, end, end});
            card.setBackground(shape);
            card.setContentDescription(title + "，" + time + "，优先级 " + state.effective());
            card.setOnClickListener(view -> previewEvent(item.event));
            if (!showingDemo()) {
                card.setOnLongClickListener(view -> beginDrag(item, view));
                card.setContentDescription(card.getContentDescription() + (state.effective() > 20
                        ? "，长按后上下改时间，自动优先级不可拖动，请在编辑器修改手动优先级"
                        : alignEnd
                        ? "，长按后上下改时间，右移提高优先级，左移降低"
                        : "，长按后上下改时间，左移提高优先级，右移降低"));
            }
            FrameLayout.LayoutParams position = new FrameLayout.LayoutParams(1, height);
            position.topMargin = top;
            axes.addView(card, position);
            cards.add(card);

            boolean spanning = item.isSpanning();
            int padding = dp(spanning ? 4 : 5);
            LinearLayout words = new LinearLayout(getContext());
            words.setOrientation(VERTICAL);
            words.setPadding(padding, padding, padding, padding);
            words.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            TextView label = text(title, 12, palette.title(), true);
            label.setIncludeFontPadding(false);
            label.setEllipsize(android.text.TextUtils.TruncateAt.END);
            boolean extraTime = height >= dp(42);
            TextView subtitle = null;
            if (extraTime) {
                subtitle = text(detail, 10, palette.secondary(), false);
                subtitle.setSingleLine(true);
                subtitle.setIncludeFontPadding(false);
                subtitle.setEllipsize(android.text.TextUtils.TruncateAt.END);
            }
            int twoLineHeight = 2 * padding + 2 * label.getLineHeight()
                    + (subtitle == null ? 0 : subtitle.getLineHeight());
            if (spanning && height >= twoLineHeight) label.setMaxLines(2);
            else label.setSingleLine(true);
            words.addView(label, new LayoutParams(-1, -2));
            if (subtitle != null) words.addView(subtitle, new LayoutParams(-1, -2));
            card.addView(words, new FrameLayout.LayoutParams(-1, -2));
            float textWidth = Math.max(label.getPaint().measureText(title),
                    extraTime ? label.getPaint().measureText(detail) * .8f : 0);
            desiredWidths[index] = Math.max(dp(62), Math.min(dp(100), (int) Math.ceil(textWidth) + 2 * padding));

            pinLabel(card, words, top);
        }
        int[] lanes = new int[entries.size()];
        var order = priorityOrder();
        var groups = CalendarLanes.place(intervals, (a, b) -> order.compare(entries.get(a), entries.get(b)), lanes);
        int gap = dp(2.5f);
        int requiredWidth = 0;
        for (CalendarLanes.Group group : groups) {
            int[] desired = new int[group.count()];
            for (int index = group.first(); index < group.last(); index++)
                desired[lanes[index]] = Math.max(desired[lanes[index]], desiredWidths[index]);
            requiredWidth = Math.max(requiredWidth, java.util.Arrays.stream(desired).sum()
                    + (desired.length - 1) * gap);
        }
        axes.addOnLayoutChangeListener((view, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            if (right - left == oldRight - oldLeft) return;
            int available = Math.max(1, right - left);
            for (CalendarLanes.Group group : groups) {
                int[] desired = new int[group.count()];
                for (int index = group.first(); index < group.last(); index++)
                    desired[lanes[index]] = Math.max(desired[lanes[index]], desiredWidths[index]);
                int groupGap = group.count() == 1 ? 0
                        : Math.min(gap, Math.max(0, (available - group.count()) / (group.count() - 1)));
                int[] widths = CalendarLanes.widths(desired, available, groupGap);
                int[] offsets = new int[group.count()];
                offsets[0] = alignEnd ? available - widths[0] : 0;
                for (int lane = 1; lane < offsets.length; lane++)
                    offsets[lane] = alignEnd ? offsets[lane - 1] - groupGap - widths[lane]
                            : offsets[lane - 1] + widths[lane - 1] + groupGap;
                for (int index = group.first(); index < group.last(); index++) {
                    View card = cards.get(index);
                    int lane = lanes[index];
                    FrameLayout.LayoutParams params = (FrameLayout.LayoutParams) card.getLayoutParams();
                    params.width = widths[lane];
                    params.leftMargin = offsets[lane];
                    card.setLayoutParams(params);
                }
            }
        });
        return requiredWidth;
    }

    private int timelinePosition(int minute) { return dp(9 + minute * 52f / 60); }

    private void pinLabel(View card, View words, int top) {
        Runnable pin = () -> words.setTranslationY(Math.max(0,
                Math.min(scroll.getScrollY() - top, card.getHeight() - words.getHeight())));
        pinnedLabels.add(pin);
        words.addOnLayoutChangeListener((view, l, t, r, b, oldL, oldT, oldR, oldB) -> pin.run());
    }

    private View draft;
    private LocalDate draftDay;
    private int draftStart, draftEnd, draftBaseStart, draftBaseEnd, draftDragMode;
    private float draftDownY;

    private void clearDraft() {
        if (draft != null && draft.getParent() instanceof FrameLayout parent) parent.removeView(draft);
        draft = null;
        draftDay = null;
        draftDragMode = 0;
    }

    private void enableDraft(FrameLayout column, LocalDate day) {
        if (showingDemo()) return;
        column.setClipChildren(false);
        final int[] pending = {480};
        final float[] pendingX = {0};
        column.setOnTouchListener((view, event) -> {
            if (event.getActionMasked() == MotionEvent.ACTION_DOWN) {
                pending[0] = draftMinute(event.getY());
                pendingX[0] = event.getX();
            }
            return false;
        });
        column.setContentDescription(day + "，点按空白时段新建日程");
        column.setOnClickListener(v -> {
            int minute = pending[0];
            if (mode == CalendarMode.WEEK) {
                clearDraft();
                TextView plus = text("＋", 13, INK, true);
                plus.setGravity(Gravity.CENTER);
                plus.setBackground(background(0xffdff5f5, 6, 0xff8acccc));
                plus.setContentDescription(day + " " + formatTime(minute) + " 新建日程");
                plus.setOnClickListener(button -> {
                    clearDraft();
                    actions.createAt(day, minute);
                });
                int duration = Math.min(60, 1440 - minute);
                FrameLayout.LayoutParams slot = new FrameLayout.LayoutParams(-1,
                        timelinePosition(minute + duration) - timelinePosition(minute));
                slot.topMargin = timelinePosition(minute);
                draft = plus;
                column.addView(plus, 0, slot);
            } else {
                int[] range = CalendarDraft.initial(minute);
                showDraftSelection(column, day, range[0], range[1], pendingX[0]);
            }
        });
    }

    private int draftMinute(float y) {
        int minute = Math.round((y - timelinePosition(0)) * 60f / dp(52));
        return CalendarDraft.snap(minute, mode == CalendarMode.WEEK ? 30 : CalendarDraft.SNAP);
    }

    /** Day-view selection box: blue outline, centered label and circular top/bottom handles. */
    @SuppressLint("ClickableViewAccessibility") // Handles are dragged, not clicked.
    private void showDraftSelection(FrameLayout column, LocalDate day, int start, int end, float touchX) {
        clearDraft();
        draftDay = day;
        draftStart = Math.max(0, Math.min(1440 - CalendarDraft.MIN, start));
        draftEnd = Math.max(draftStart + CalendarDraft.MIN, Math.min(1440, end));
        FrameLayout box = new FrameLayout(getContext());
        box.setClipChildren(false);
        box.setBackground(draftBackground());
        box.setContentDescription(draftDescription());
        TextView label = text("添加日程", 13, DRAFT_BLUE, true);
        label.setGravity(Gravity.CENTER);
        label.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        box.addView(label, new FrameLayout.LayoutParams(-1, -1));
        View top = draftHandle();
        FrameLayout.LayoutParams topSlot = new FrameLayout.LayoutParams(dp(16), dp(16),
                Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        topSlot.topMargin = -dp(8);
        box.addView(top, topSlot);
        View bottom = draftHandle();
        FrameLayout.LayoutParams bottomSlot = new FrameLayout.LayoutParams(dp(16), dp(16),
                Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        bottomSlot.bottomMargin = -dp(8);
        box.addView(bottom, bottomSlot);
        box.setOnTouchListener((view, event) -> handleDraftTouch(view, event));
        draft = box;
        int boxWidth = Math.min(dp(132), Math.max(dp(72), column.getWidth()));
        FrameLayout.LayoutParams slot = new FrameLayout.LayoutParams(boxWidth, draftHeight());
        slot.leftMargin = Math.max(0, Math.min(Math.max(0, column.getWidth() - boxWidth),
                Math.round(touchX - boxWidth / 2f)));
        slot.topMargin = timelinePosition(draftStart);
        column.addView(box, 0, slot);
    }

    private GradientDrawable draftBackground() {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(0x1a2f6fed);
        shape.setCornerRadius(dp(8));
        shape.setStroke(dp(2), DRAFT_BLUE);
        return shape;
    }

    private View draftHandle() {
        View handle = new View(getContext());
        GradientDrawable circle = new GradientDrawable();
        circle.setShape(GradientDrawable.OVAL);
        circle.setColor(DRAFT_BLUE);
        circle.setStroke(dp(2), Color.WHITE);
        handle.setBackground(circle);
        handle.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return handle;
    }

    private int draftHeight() {
        return Math.max(dp(20), timelinePosition(draftEnd) - timelinePosition(draftStart));
    }

    private String draftDescription() {
        return draftDay + " " + formatTime(draftStart) + " 到 " + formatTime(draftEnd)
                + "，拖动上下圆点调整时间，点按添加日程";
    }

    private boolean handleDraftTouch(View view, MotionEvent event) {
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                if (view.getParent() != null) view.getParent().requestDisallowInterceptTouchEvent(true);
                draftDownY = event.getRawY();
                draftBaseStart = draftStart;
                draftBaseEnd = draftEnd;
                draftDragMode = draftZone(view, event.getX(), event.getY());
                return true;
            case MotionEvent.ACTION_MOVE:
                if (draftDragMode == 0) return true;
                int delta = CalendarDraft.delta(Math.round((event.getRawY() - draftDownY) * 60f / dp(52)));
                if (draftDragMode == 1)
                    draftStart = CalendarDraft.moveStart(draftBaseStart, delta, draftEnd);
                else
                    draftEnd = CalendarDraft.moveEnd(draftBaseEnd, delta, draftStart);
                updateDraftBox(view);
                return true;
            case MotionEvent.ACTION_UP:
                if (draftDragMode == 0) {
                    LocalDate day = draftDay;
                    int start = draftStart, end = draftEnd;
                    clearDraft();
                    actions.createAt(day, start, end);
                }
                draftDragMode = 0;
                if (view.getParent() != null) view.getParent().requestDisallowInterceptTouchEvent(false);
                return true;
            case MotionEvent.ACTION_CANCEL:
                draftDragMode = 0;
                if (view.getParent() != null) view.getParent().requestDisallowInterceptTouchEvent(false);
                return true;
            default:
                return true;
        }
    }

    /** 0 = tap inside the box, 1 = top handle, 2 = bottom handle. */
    private int draftZone(View view, float x, float y) {
        int height = view.getHeight();
        if (height <= 0) return 0;
        float centerX = view.getWidth() / 2f;
        float radius = dp(12);
        if (Math.hypot(x - centerX, y) <= radius) return 1;
        if (Math.hypot(x - centerX, y - height) <= radius) return 2;
        return 0;
    }

    private void updateDraftBox(View box) {
        FrameLayout.LayoutParams params = (FrameLayout.LayoutParams) box.getLayoutParams();
        params.topMargin = timelinePosition(draftStart);
        params.height = draftHeight();
        box.setLayoutParams(params);
        box.setContentDescription(draftDescription());
    }

    // ---- drag a timeline card ------------------------------------------------

    private boolean beginDrag(CalendarProjection.Segment segment, View card) {
        if (drag != null) return false;
        clearDraft();
        stopTimelineScroll();
        scroll.requestDisallowInterceptTouchEvent(true);
        drag = new Drag(segment, card, rawX, rawY, priority(segment));
        card.setPressed(false);
        int gripColor = colors(segment).grip();
        card.setForeground(new android.graphics.drawable.Drawable() {
            private final android.graphics.Path grip = new android.graphics.Path();
            private final android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);

            @Override public void draw(android.graphics.Canvas surface) {
                int width = getBounds().width(), height = getBounds().height();
                paint.setStyle(android.graphics.Paint.Style.FILL);
                paint.setColor(0x38007980);
                surface.drawRoundRect(0, 0, width, height, dp(6), dp(6), paint);
                if (segment.event.optBoolean("all_day")) return;
                float inset = dp(4);
                float span = Math.min(dp(18), Math.min(width, height) - 2 * inset);
                if (span < dp(4)) return;
                float radius = Math.min(dp(5), span / 2);
                paint.setColor(gripColor);
                paint.setStrokeWidth(dp(3));
                paint.setStyle(android.graphics.Paint.Style.STROKE);
                paint.setStrokeCap(android.graphics.Paint.Cap.ROUND);
                grip.rewind();
                if (!segment.before) {
                    float right = width - inset;
                    grip.moveTo(right - span, inset);
                    grip.lineTo(right - radius, inset);
                    grip.quadTo(right, inset, right, inset + radius);
                    grip.lineTo(right, inset + span);
                }
                if (!segment.after) {
                    float bottom = height - inset;
                    grip.moveTo(inset, bottom - span);
                    grip.lineTo(inset, bottom - radius);
                    grip.quadTo(inset, bottom, inset + radius, bottom);
                    grip.lineTo(inset + span, bottom);
                }
                surface.drawPath(grip, paint);
            }

            @Override public void setAlpha(int alpha) { paint.setAlpha(alpha); }
            @Override public void setColorFilter(android.graphics.ColorFilter filter) { paint.setColorFilter(filter); }
            @Override public int getOpacity() { return android.graphics.PixelFormat.TRANSLUCENT; }
        });
        card.setElevation(dp(12));
        card.setTranslationZ(dp(12));
        dragHint.setText(dragLabel(drag));
        dragHint.setVisibility(VISIBLE);
        performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS);
        return true;
    }

    private boolean resumeDrag(Drag current) {
        int[] location = new int[2];
        scroll.getLocationOnScreen(location);
        if (rawY < location[1] || rawY >= location[1] + scroll.getHeight()) return false;
        current.card.getLocationOnScreen(location);
        float x = rawX - location[0], y = rawY - location[1];
        int w = current.card.getWidth(), h = current.height;
        current.motion = Drag.Motion.NONE;
        if (!current.segment.event.optBoolean("all_day")) {
            if (!current.segment.before && Math.hypot(x - w + dp(7), y - dp(7)) <= dp(20))
                current.motion = Drag.Motion.START;
            else if (!current.segment.after && Math.hypot(x - dp(7), y - h + dp(7)) <= dp(20))
                current.motion = Drag.Motion.END;
        }
        if (current.motion == Drag.Motion.NONE && (x < 0 || x > w || y < 0 || y > h)) return false;
        current.downX = rawX;
        current.downY = rawY;
        current.waiting = false;
        return true;
    }

    private void updateDrag(MotionEvent event) {
        Drag current = drag;
        if (current == null) return;
        float dx = event.getRawX() - current.downX;
        float dy = event.getRawY() - current.downY;
        if (current.motion == Drag.Motion.NONE) {
            if (Math.max(Math.abs(dx), Math.abs(dy)) < dp(7)) return;
            current.motion = Math.abs(dx) > Math.abs(dy) ? Drag.Motion.PRIORITY : Drag.Motion.MOVE;
        }
        if (current.motion == Drag.Motion.PRIORITY) {
            if (current.autoPriority) {
                current.motion = Drag.Motion.NONE;
                current.card.setTranslationX(0);
                dragHint.setText(dragLabel(current));
                return;
            }
            current.priority = CalendarPriority.clamp(current.basePriority + Math.round((current.series ? dx : -dx) / dp(14)));
            current.card.setTranslationX(Math.max(-dp(96), Math.min(dp(96), dx)));
        } else if (!current.segment.event.optBoolean("all_day")) {
            int delta = Math.round(dy * 12 / dp(52)) * 5;
            int limit = current.series ? 1439 : 1440;
            switch (current.motion) {
                case START -> current.start = Math.max(0, Math.min(current.baseEnd - 1, current.baseStart + delta));
                case END -> current.end = Math.min(limit, Math.max(current.baseStart + 1, current.baseEnd + delta));
                case MOVE -> {
                    delta = Math.max(-current.baseStart, Math.min(limit - current.baseEnd, delta));
                    current.start = current.baseStart + delta;
                    current.end = current.baseEnd + delta;
                }
                default -> { }
            }
            current.card.setTranslationY(timelinePosition(current.start) - timelinePosition(current.baseStart));
            var params = current.card.getLayoutParams();
            params.height = Math.max(dp(26), timelinePosition(current.end) - timelinePosition(current.start));
            current.card.setLayoutParams(params);
        }
        dragHint.setText(dragLabel(current));
    }

    private String dragLabel(Drag current) {
        String time = formatTime(current.start) + "–" + formatTime(current.end);
        if (current.autoPriority) {
            String priority = "优先级 " + current.effectivePriority + "（自动，不可拖动，请在编辑器修改手动优先级）";
            return current.series ? time + " · " + priority + " · 整组重复日程" : time + " · " + priority;
        }
        String priority = "优先级 " + current.priority;
        return current.series ? time + " · " + priority + " · 整组重复日程" : time + " · " + priority;
    }

    private void finishDrag(boolean commit) {
        Drag current = drag;
        if (current == null) return;
        scroll.requestDisallowInterceptTouchEvent(false);
        if (commit && !current.movedTime() && !current.movedPriority()) {
            current.waiting = true;
            return;
        }
        drag = null;
        current.card.setForeground(null);
        var params = current.card.getLayoutParams();
        params.height = current.height;
        current.card.setLayoutParams(params);
        dragHint.setVisibility(GONE);
        current.card.animate().translationX(0).translationY(0).scaleX(1).scaleY(1)
                .setDuration(140).start();
        current.card.setElevation(0);
        current.card.setTranslationZ(0);
        if (!commit) return;
        String id = current.segment.event.optString("id");
        if (current.movedTime()) {
            ZoneId zone = zone(current.segment.event);
            java.time.ZonedDateTime start = current.segment.startsAt.atZone(zone)
                    .plusMinutes(current.start - current.baseStart);
            java.time.ZonedDateTime end = current.segment.endsAt.atZone(zone)
                    .plusMinutes(current.end - current.baseEnd);
            actions.reschedule(id, start, end);
        }
        if (current.movedPriority()) actions.setPriority(id, current.priority);
    }

    private static ZoneId zone(JSONObject event) {
        try {
            return ZoneId.of(event.optString("timezone", CalendarProjection.DISPLAY_ZONE.getId()));
        } catch (java.time.DateTimeException error) {
            return CalendarProjection.DISPLAY_ZONE;
        }
    }

    private int minuteOfDay() {
        java.time.LocalTime now = java.time.LocalTime.now(ZONE);
        return now.getHour() * 60 + now.getMinute();
    }

    private final Runnable updateCalendar = this::updateCalendarTime;

    private void updateCalendarTime() {
        if (!calendarVisible) return;
        var now = java.time.ZonedDateTime.now(ZONE);
        if (!now.toLocalDate().equals(timelineToday) || now.toEpochSecond() >= nextPriorityChange || now.toEpochSecond() < priorityNow) {
            timelineToday = now.toLocalDate();
            render();
            return;
        }
        if (currentLine != null) {
            int minute = now.getHour() * 60 + now.getMinute();
            positionCurrentTime(currentLine, minute);
            hideNearestHour(minute);
            String value = formatTime(minute);
            currentLine.setContentDescription("当前时间 " + value);
            currentTimeLabel.setText(value);
        }
        scheduleCalendarUpdate();
    }

    private void scheduleCalendarUpdate() {
        removeCallbacks(updateCalendar);
        if (!calendarVisible) return;
        var now = java.time.ZonedDateTime.now(ZONE);
        long nowMillis = now.toInstant().toEpochMilli();
        long next = timelineToday.plusDays(1).atStartOfDay(ZONE).toInstant().toEpochMilli();
        if (nextPriorityChange != Long.MAX_VALUE) next = Math.min(next, nextPriorityChange * 1_000);
        if (currentLine != null) next = Math.min(next, nowMillis + 60_000 - nowMillis % 60_000);
        postDelayed(updateCalendar, Math.max(1, next - nowMillis));
    }

    @Override public void onVisibilityAggregated(boolean visible) {
        super.onVisibilityAggregated(visible);
        calendarVisible = visible;
        removeCallbacks(updateCalendar);
        if (visible) post(updateCalendar);
    }

    @Override protected void onDetachedFromWindow() {
        calendarVisible = false;
        removeCallbacks(updateCalendar);
        stopTimelineScroll();
        cancelPeriodMotion();
        super.onDetachedFromWindow();
    }

    private String formatTime(int minute) {
        return String.format(java.util.Locale.ROOT, "%02d:%02d", minute / 60, minute % 60);
    }

    private TextView empty(String message) {
        TextView view = text(message, 14, MUTED, false);
        view.setPadding(dp(14), dp(16), dp(14), dp(16));
        view.setBackground(background(Color.WHITE, 16, LINE));
        return view;
    }

    private LinearLayout vertical(int left, int top, int right, int bottom) {
        LinearLayout view = new LinearLayout(getContext());
        view.setOrientation(LinearLayout.VERTICAL);
        view.setPadding(dp(left), dp(top), dp(right), dp(bottom));
        return view;
    }

    private void movePeriod(int direction) {
        if (paging) return;
        LocalDate target = isMonth() ? selected.plusMonths(direction)
                : mode == CalendarMode.WEEK ? CalendarWindow.moveWeek(selected, direction, weekSpan)
                : selected.plusDays(direction);
        paging = true;
        float travel = scroll.getWidth() * .4f;
        scroll.animate().translationX(-direction * travel)
                .setDuration(90)
                .setInterpolator(new android.view.animation.AccelerateInterpolator())
                .withLayer()
                .withEndAction(() -> {
                    selected = target;
                    renderContents(!isMonth());
                    scroll.setTranslationX(direction * travel);
                    scroll.animate().translationX(0)
                            .setDuration(120)
                            .setInterpolator(new android.view.animation.DecelerateInterpolator())
                            .withEndAction(() -> paging = false).start();
                }).start();
    }

    private void cancelPeriodMotion() {
        scroll.animate().cancel();
        scroll.setTranslationX(0);
        paging = false;
        swiping = false;
        pagingFromGrid = false;
    }

    private void changeMode(CalendarMode next) {
        if (next == mode) return;
        pendingScroll = null;
        if (next == CalendarMode.WEEK && mode != CalendarMode.WEEK) weekSpan = CalendarWindow.DEFAULT_WEEK_DAYS;
        mode = next;
        render();
    }

    private CalendarMode resizedMode(float displacement) {
        if (landscape()) return mode;
        if (displacement > 0 && mode == CalendarMode.WEEK) return CalendarMode.MONTH;
        if (displacement > 0 && mode == CalendarMode.MONTH) return CalendarMode.FULL_MONTH;
        if (displacement < 0 && mode == CalendarMode.FULL_MONTH) return CalendarMode.MONTH;
        return mode;
    }

    private void installTodayDrag() {
        todayButton.setOnTouchListener(new OnTouchListener() {
            private float pressedX, pressedY, originalX, originalY;
            private boolean moved;

            @Override public boolean onTouch(View view, MotionEvent event) {
                switch (event.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        draggingToday = true;
                        moved = false;
                        pressedX = event.getRawX();
                        pressedY = event.getRawY();
                        originalX = view.getTranslationX();
                        originalY = view.getTranslationY();
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        float x = event.getRawX() - pressedX;
                        float y = event.getRawY() - pressedY;
                        if (!moved && Math.hypot(x, y) < touchSlop) return true;
                        moved = true;
                        view.setTranslationX(Math.max(dp(8) - view.getLeft(), Math.min(originalX + x,
                                canvas.getWidth() - dp(8) - view.getRight())));
                        view.setTranslationY(Math.max(dp(8) - view.getTop(), Math.min(originalY + y,
                                canvas.getHeight() - dp(72) - view.getBottom())));
                        return true;
                    case MotionEvent.ACTION_UP:
                        draggingToday = false;
                        if (!moved) view.performClick();
                        return true;
                    case MotionEvent.ACTION_CANCEL:
                        draggingToday = false;
                        return true;
                    default:
                        return true;
                }
            }
        });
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
        List<CalendarProjection.Segment> visible = new ArrayList<>();
        for (CalendarProjection.Segment segment : result)
            if (CalendarProjection.visibleInCalendar(segment.event, calendar, showCompleted)) visible.add(segment);
        return visible;
    }

    static java.time.LocalTime workTime(JSONObject profile, String field, String fallback) {
        try { return java.time.LocalTime.parse(profile == null ? fallback : profile.optString(field, fallback)); }
        catch (java.time.DateTimeException error) { return java.time.LocalTime.parse(fallback); }
    }

    private static boolean completed(JSONObject item) {
        return !item.isNull("completed_at") && !item.optString("completed_at").isEmpty();
    }

    private CalendarPriority.State priority(CalendarProjection.Segment segment) {
        return priorities.computeIfAbsent(segment, entry -> {
            var state = CalendarPriority.at(entry, priorityNow);
            nextPriorityChange = Math.min(nextPriorityChange, state.nextChange());
            return state;
        });
    }

    private CalendarPalette.Colors colors(CalendarProjection.Segment segment) {
        return CalendarPalette.forEvent(priority(segment),
                completed(segment.event) || !segment.event.isNull("cancelled_at"));
    }

    private java.util.Comparator<CalendarProjection.Segment> priorityOrder() {
        return java.util.Comparator.comparingInt((CalendarProjection.Segment entry) -> priority(entry).effective()).reversed()
                .thenComparing(java.util.Comparator.comparingInt((CalendarProjection.Segment entry) -> priority(entry).level()).reversed())
                .thenComparing(java.util.Comparator.comparingLong(CalendarProjection.Segment::durationSeconds).reversed())
                .thenComparing(segment -> segment.event.optString("priority_order", "~"))
                .thenComparing(segment -> segment.startsAt)
                .thenComparing(segment -> segment.event.optString("id"));
    }

    private List<CalendarProjection.Segment> byPriority(List<CalendarProjection.Segment> events) {
        var sorted = new ArrayList<>(events);
        sorted.sort(priorityOrder());
        return sorted;
    }

    @Override public boolean dispatchTouchEvent(MotionEvent event) {
        rawX = event.getRawX();
        rawY = event.getRawY();
        if (drag != null && event.getActionMasked() == MotionEvent.ACTION_DOWN) {
            if (drag.waiting && resumeDrag(drag)) return true;
            finishDrag(false);
        }
        if (drag != null) {
            if (event.getActionMasked() == MotionEvent.ACTION_UP || event.getActionMasked() == MotionEvent.ACTION_CANCEL)
                cancelChildGesture(event);
            switch (event.getActionMasked()) {
                case MotionEvent.ACTION_MOVE: updateDrag(event); break;
                case MotionEvent.ACTION_UP: finishDrag(true); break;
                case MotionEvent.ACTION_CANCEL: finishDrag(false); break;
                default: break;
            }
            return true;
        }
        if (!calendar) return super.dispatchTouchEvent(event);
        int action = event.getActionMasked();
        if (event.getPointerCount() >= 2 && action != MotionEvent.ACTION_POINTER_UP) {
            float dx = event.getX(0) - event.getX(1);
            float dy = event.getY(0) - event.getY(1);
            float distance = (float) Math.hypot(dx, dy);
            if (!pinchTracking) {
                pinchStartDistance = distance;
                pinchTracking = true;
            }
            if (pinchStartDistance > 0) {
                float ratio = distance / pinchStartDistance;
                if (ratio < 0.8f && weekSpan != CalendarWindow.FULL_WEEK_DAYS) {
                    weekSpan = CalendarWindow.FULL_WEEK_DAYS;
                    render();
                } else if (ratio > 1.2f && weekSpan != CalendarWindow.DEFAULT_WEEK_DAYS) {
                    weekSpan = CalendarWindow.DEFAULT_WEEK_DAYS;
                    render();
                }
            }
            scaleActive = true;
        }
        scaleDetector.onTouchEvent(event);
        if (scaleDetector.isInProgress()) scaleActive = true;
        if (scaleActive) {
            swiping = false;
            verticalDrag = false;
            pagingFromGrid = false;
            if (action == MotionEvent.ACTION_POINTER_DOWN) cancelChildGesture(event);
            if (action == MotionEvent.ACTION_POINTER_UP) pinchTracking = false;
            if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                scaleActive = false;
                pinchTracking = false;
            }
            return true;
        }
        if (draggingToday && event.getActionMasked() != MotionEvent.ACTION_DOWN) return super.dispatchTouchEvent(event);
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                stopTimelineScroll();
                touchX = event.getX();
                touchY = event.getY();
                swiping = false;
                timelineTouch = false;
                if (dayTimelineScroll != null && dayTimelineOverflow) {
                    Rect timelineBounds = new Rect();
                    timelineTouch = dayTimelineScroll.getGlobalVisibleRect(timelineBounds)
                            && timelineBounds.contains((int) event.getRawX(), (int) event.getRawY());
                }
                pagingFromGrid = touchY >= canvas.getTop() && touchY < canvas.getBottom() && !timelineTouch;
                verticalDrag = false;
                resizing = false;
                resizeFromHeader = isMonth() ? scroll.getScrollY() <= dp(4)
                        : mode == CalendarMode.WEEK && touchY <= calendarHeader.getHeight();
                super.dispatchTouchEvent(event);
                return true;
            case MotionEvent.ACTION_MOVE:
                if (resizing) return true;
                float dx = event.getX() - touchX;
                float dy = event.getY() - touchY;
                if (swiping) {
                    scroll.setTranslationX(dx * .36f);
                    return true;
                }
                float x = Math.abs(dx);
                float y = Math.abs(dy);
                if (resizeFromHeader && y >= dp(28) && y > x * 1.4f && resizedMode(dy) != mode) {
                    resizing = true;
                    cancelChildGesture(event);
                    return true;
                }
                if (y > touchSlop && y >= x) verticalDrag = true;
                if (pagingFromGrid && !paging && !verticalDrag && x > touchSlop && x > y * 1.35f) {
                    swiping = true;
                    scroll.animate().cancel();
                    cancelChildGesture(event);
                    return true;
                }
                break;
            case MotionEvent.ACTION_UP:
                if (resizing) {
                    resizing = false;
                    float distance = event.getY() - touchY;
                    if (Math.abs(distance) >= dp(42)) changeMode(resizedMode(distance));
                    return true;
                }
                if (swiping) {
                    float delta = event.getX() - touchX;
                    swiping = false;
                    if (Math.abs(delta) >= dp(56)) movePeriod(delta < 0 ? 1 : -1);
                    else scroll.animate().translationX(0).setDuration(140).start();
                    return true;
                }
                break;
            case MotionEvent.ACTION_CANCEL:
                if (swiping) scroll.animate().translationX(0).setDuration(140).start();
                swiping = false;
                resizing = false;
                break;
        }
        super.dispatchTouchEvent(event);
        return true;
    }

    private void cancelChildGesture(MotionEvent event) {
        MotionEvent cancel = MotionEvent.obtain(event);
        cancel.setAction(MotionEvent.ACTION_CANCEL);
        super.dispatchTouchEvent(cancel);
        cancel.recycle();
    }
}
