package xyz.hunaochufang.awesomeinterview;

import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.OffsetDateTime;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;

/** Native event detail and manual editor backed by the personal schedule API. */
final class NativeEventScreen extends LinearLayout {
    interface Actions {
        void save(String eventId, JSONObject payload, JSONObject original);
        void parse(String rawText);
        void delete(String eventId);
        void complete(String eventId, boolean completed, String note);
        void uploadImage(android.net.Uri uri, java.util.function.Consumer<String> result);
        void resolve(String eventId, String action, ZonedDateTime end);
        void openResume();
        java.time.LocalTime workTime(boolean starting);
        void openSeries(String eventId, boolean edit);
        void back();
    }

    private static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");
    private static final String[] TYPES = {"个人事项", "面试", "会议"};
    private static final String[] VALUES = {"personal", "interview", "meeting"};
    private static final String[] REMINDER_LABELS =
            {"开始时", "提前 10 分钟", "提前 30 分钟", "提前 1 小时", "提前 3 小时", "提前 1 天"};
    private final Actions actions;
    private final NativeNoteImages noteImages;
    private final LinearLayout detailHeader;
    private final ScrollView scroll;
    private final LinearLayout body;
    private final FrameLayout editorArea;
    private final LinearLayout footer;
    private JSONObject event;
    private String eventId;
    private ZonedDateTime start;
    private ZonedDateTime end;
    private LocalTime timedStart;
    private LocalTime timedEnd;
    private TextView startLabel;
    private TextView endLabel;
    private String rawInvitation;
    private JSONObject sourceIdea;
    private boolean dateOnly;
    private boolean allDay;
    private JSONObject interpretation;
    private String interpretationSource;
    private View reminderControl;
    private android.widget.Switch workdayControl;
    private android.widget.Switch repeatControl;
    private android.widget.Switch dateModeControl;
    private TextView repeatHint;
    private boolean repeatMode;
    private boolean editing;

    NativeEventScreen(Context context, NativeNoteImages noteImages, Actions actions) {
        super(context);
        this.noteImages = noteImages;
        this.actions = actions;
        setOrientation(VERTICAL);
        setBackgroundColor(Color.rgb(248, 251, 252));
        detailHeader = new LinearLayout(context);
        detailHeader.setOrientation(VERTICAL);
        detailHeader.setBackgroundColor(Color.WHITE);
        detailHeader.setPadding(dp(12), dp(4), dp(12), dp(10));
        detailHeader.setVisibility(GONE);
        addView(detailHeader, new LayoutParams(-1, -2));
        scroll = new ScrollView(context);
        scroll.setFillViewport(true);
        scroll.setVerticalScrollBarEnabled(false);
        editorArea = new FrameLayout(context);
        editorArea.addView(scroll, new FrameLayout.LayoutParams(-1, -1));
        addView(editorArea, new LayoutParams(-1, 0, 1));
        body = new LinearLayout(context);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setFocusableInTouchMode(true);
        body.setPadding(dp(20), dp(16), dp(20), dp(16));
        scroll.addView(body, new ScrollView.LayoutParams(-1, -2));
        footer = new LinearLayout(context);
        footer.setPadding(dp(20), dp(8), dp(20), dp(8));
        footer.setBackgroundColor(Color.WHITE);
        footer.setVisibility(GONE);
        addView(footer, new LayoutParams(-1, -2));
    }

    String editingEventId() { return eventId; }

    /** True while the new/edit form (not the detail view) fills the screen. */
    boolean isEditingForm() { return editing; }

    /** Primary save button label for the current form, used in login/retry wording. */
    String saveLabel() { return interpretation == null ? "保存日程" : "确认并保存"; }

    FrameLayout editorArea() { return editorArea; }

    void openReminderChoices() {
        if (reminderControl != null) reminderControl.performClick();
    }

    void showNew() {
        showNew("");
    }

    void showNew(String note) {
        ZonedDateTime next = ZonedDateTime.now(ZONE).plusHours(1).withMinute(0).withSecond(0).withNano(0);
        showNew(note, next, next.plusHours(1));
    }

    void showNewAt(java.time.LocalDate day, int minute) {
        showNewAt(day, minute, Math.min(1440, minute + 60));
    }

    void showNewAt(java.time.LocalDate day, int startMinute, int endMinute) {
        int start = Math.max(0, Math.min(1439, startMinute));
        int end = Math.max(start + 1, Math.min(1440, endMinute));
        ZonedDateTime midnight = day.atStartOfDay(ZONE);
        showNew("", midnight.plusMinutes(start), midnight.plusMinutes(end));
    }

    private void showNew(String note, ZonedDateTime from, ZonedDateTime to) {
        dateOnly = false;
        sourceIdea = null;
        event = null;
        eventId = null;
        rawInvitation = null;
        interpretation = null;
        interpretationSource = null;
        start = from;
        end = to;
        showForm(note.isEmpty() ? null : NativeWorkspace.object("note", note), false);
    }

    void arrangeIdea(JSONObject idea) {
        dateOnly = false;
        event = null;
        eventId = null;
        rawInvitation = null;
        interpretation = null;
        interpretationSource = null;
        sourceIdea = idea;
        start = ZonedDateTime.now(ZONE).plusHours(1).withMinute(0).withSecond(0).withNano(0);
        end = start.plusHours(1);
        showForm(idea, false);
    }

    void showEvent(JSONObject value) {
        showEvent(value, false);
    }

    void showEvent(JSONObject value, boolean editSeries) {
        dateOnly = false;
        editing = false;
        event = value;
        eventId = value.optString("id");
        rawInvitation = null;
        interpretation = null;
        interpretationSource = null;
        footer.setVisibility(GONE);
        reminderControl = null;
        workdayControl = null;
        if (editSeries) showForm(event, false);
        else renderDetail();
    }

    void showDraft(JSONObject draft, String id, JSONObject original) {
        dateOnly = false;
        event = original;
        eventId = id;
        interpretation = null;
        interpretationSource = null;
        rawInvitation = draft.optString("raw_text", "");
        if (rawInvitation.isEmpty()) rawInvitation = null;
        sourceIdea = draft.isNull("source_idea_id") ? null :
                NativeWorkspace.object("id", draft.optString("source_idea_id"));
        showForm(draft, false);
    }

    void showInterpreted(JSONObject draft, String source, JSONObject meta) {
        dateOnly = draft.optBoolean("date_only", false);
        event = null;
        eventId = null;
        rawInvitation = null;
        sourceIdea = null;
        interpretation = meta;
        interpretationSource = source;
        if (draft.has("start_at") && !draft.isNull("start_at")) {
            start = parseDate(draft.optString("start_at"), ZonedDateTime.now(ZONE));
            end = parseDate(draft.optString("end_at"), start.plusHours(1));
        } else {
            start = ZonedDateTime.now(ZONE).plusHours(1).withMinute(0).withSecond(0).withNano(0);
            end = start.plusHours(1);
        }
        try {
            JSONObject form = new JSONObject(draft.toString());
            if (!form.has("type")) form.put("type", draft.optString("event_type", "personal"));
            showForm(form, true);
        } catch (org.json.JSONException error) {
            showNew();
        }
    }

    int correctionMask(JSONObject payload) {
        if (interpretation == null || payload == null) return -1;
        int mask = sameTime("start_at", payload) ? 0 : 1;
        if (!sameTime("end_at", payload)) mask |= 2;
        if (!interpretation.optString("event_type", "personal").equals(payload.optString("event_type"))) mask |= 4;
        return mask;
    }

    String interpretationNode() {
        return interpretation == null ? "event_interpret"
                : interpretation.optString("capture_node", "event_interpret");
    }

    private boolean sameTime(String key, JSONObject payload) {
        try {
            return OffsetDateTime.parse(interpretation.getString(key))
                    .isEqual(OffsetDateTime.parse(payload.getString(key)));
        } catch (org.json.JSONException | java.time.DateTimeException error) {
            return false;
        }
    }

    void applyParsed(JSONObject value, String rawText) {
        dateOnly = false;
        interpretation = null;
        interpretationSource = null;
        rawInvitation = rawText;
        showForm(value, true);
    }

    private int dp(int value) {
        return (int) (value * getResources().getDisplayMetrics().density + .5f);
    }

    private GradientDrawable background(int color) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(12));
        shape.setStroke(dp(1), Color.rgb(215, 225, 231));
        return shape;
    }

    private LinearLayout detailCard() {
        LinearLayout card = new LinearLayout(getContext());
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(12), dp(16), dp(12));
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(Color.WHITE);
        shape.setCornerRadius(dp(NativeScheduleUi.CARD_RADIUS));
        shape.setStroke(dp(1), Color.rgb(219, 231, 236));
        card.setBackground(shape);
        return card;
    }

    /** Cards stack with one 12dp gap so the detail page reads as a single column. */
    private void addDetailCard(View card, int bottomMargin) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(bottomMargin);
        body.addView(card, params);
    }

    private TextView chip(String value) {
        TextView chip = text(value, 12, false);
        chip.setTextColor(Color.rgb(0, 122, 127));
        chip.setPadding(dp(10), dp(5), dp(10), dp(5));
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(Color.rgb(226, 246, 245));
        shape.setCornerRadius(dp(12));
        chip.setBackground(shape);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        params.rightMargin = dp(8);
        chip.setLayoutParams(params);
        return chip;
    }

    private TextView text(String value, int size, boolean bold) {
        TextView view = new TextView(getContext());
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(Color.rgb(25, 40, 65));
        if (bold) view.setTypeface(null, Typeface.BOLD);
        return view;
    }

    private void addHeading(String title) {
        body.removeAllViews();
        TextView heading = text(title, 24, true);
        heading.setPadding(0, 0, 0, dp(12));
        body.addView(heading);
    }

    private void addLabel(String label) {
        addLabel(body, label);
    }

    private void addLabel(LinearLayout parent, String label) {
        TextView view = text(label, 14, true);
        view.setPadding(0, dp(10), 0, dp(4));
        parent.addView(view);
    }

    private EditText field(String label, String value) {
        return field(body, label, value);
    }

    private EditText field(LinearLayout parent, String label, String value) {
        addLabel(parent, label);
        EditText input = new EditText(getContext());
        input.setSingleLine(true);
        input.setId(View.generateViewId());
        ((TextView) parent.getChildAt(parent.getChildCount() - 1)).setLabelFor(input.getId());
        input.setHint("请输入" + label.replace("（面试可选）", ""));
        input.setText(value);
        input.setTextSize(16);
        input.setPadding(dp(12), dp(10), dp(12), dp(10));
        input.setBackground(background(Color.WHITE));
        parent.addView(input, new LinearLayout.LayoutParams(-1, dp(48)));
        return input;
    }

    private void multiline(EditText input) {
        input.setSingleLine(false);
        input.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setHorizontallyScrolling(false);
        input.setGravity(Gravity.TOP | Gravity.START);
        input.setMinLines(3);
        input.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
    }

    private LinearLayout optionalSection(String title) {
        LinearLayout group = new LinearLayout(getContext());
        group.setOrientation(VERTICAL);
        Button control = NativeButtons.make(getContext(), title + "  ▾", NativeButtons.Role.OUTLINED);
        control.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        LayoutParams params = new LayoutParams(-1, -2);
        params.topMargin = dp(8);
        body.addView(control, params);
        body.addView(group);
        group.setVisibility(GONE);
        control.setOnClickListener(view -> {
            boolean open = group.getVisibility() != VISIBLE;
            group.setVisibility(open ? VISIBLE : GONE);
            control.setText(title + (open ? "  ▴" : "  ▾"));
        });
        group.setTag(control);
        return group;
    }

    private void showFieldError(LinearLayout section, EditText field, String message) {
        if (section.getVisibility() != VISIBLE) ((View) section.getTag()).performClick();
        field.setError(message);
        field.requestFocus();
    }

    private Button button(String label, NativeButtons.Role role) {
        Button view = NativeButtons.make(getContext(), label, role);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(52));
        params.topMargin = dp(16);
        body.addView(view, params);
        return view;
    }

    /** Every on/off choice in the form is a labelled Switch row, not a checkbox. */
    private android.widget.Switch toggleRow(LinearLayout parent, String label, boolean checked, boolean enabled) {
        LinearLayout row = new LinearLayout(getContext());
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(dp(48));
        row.setPadding(0, dp(2), 0, dp(2));
        row.setClickable(true);
        row.setFocusable(false);
        TextView words = text(label, 15, false);
        row.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        android.widget.Switch toggle = new android.widget.Switch(getContext());
        toggle.setChecked(checked);
        toggle.setEnabled(enabled);
        toggle.setShowText(false);
        toggle.setContentDescription(label);
        row.addView(toggle, new LinearLayout.LayoutParams(-2, dp(48)));
        row.setOnClickListener(view -> {
            if (toggle.isEnabled()) toggle.setChecked(!toggle.isChecked());
        });
        parent.addView(row, new LinearLayout.LayoutParams(-1, dp(48)));
        return toggle;
    }

    private ZonedDateTime parseDate(String value, ZonedDateTime fallback) {
        try { return OffsetDateTime.parse(value).atZoneSameInstant(ZONE); }
        catch (Exception ignored) { return fallback; }
    }

    private String displayDate(ZonedDateTime value) {
        String pattern = value.getYear() == ZonedDateTime.now(ZONE).getYear()
                ? "M月d日 HH:mm" : "yyyy年M月d日 HH:mm";
        return value.format(DateTimeFormatter.ofPattern(pattern, java.util.Locale.SIMPLIFIED_CHINESE));
    }

    private void pickDateTime(boolean starting) {
        ZonedDateTime current = starting ? start : end;
        if (repeatMode) {
            NativeDateTimePicker.showTimeOnly(getContext(), starting ? "开始时间" : "结束时间", current,
                    picked -> acceptDateTime(starting, picked));
            return;
        }
        ZonedDateTime pickerDate = allDay && !starting ? current.minusDays(1) : current;
        NativeDateTimePicker.show(getContext(), starting ? "开始时间" : "结束时间", pickerDate, !allDay && !dateOnly, picked -> {
            var date = picked.toLocalDate();
            if (allDay) {
                acceptDateTime(starting, (starting ? date : date.plusDays(1)).atStartOfDay(current.getZone()));
            } else if (dateOnly) {
                acceptDateTime(starting, date.atTime(actions.workTime(starting)).atZone(current.getZone()));
            } else acceptDateTime(starting, picked);
        });
    }

    private void acceptDateTime(boolean starting, ZonedDateTime picked) {
        if (repeatMode) {
            LocalDate day = start.toLocalDate();
            if (starting) {
                start = day.atTime(picked.toLocalTime()).atZone(start.getZone());
                if (!end.isAfter(start) || !end.toLocalDate().equals(day)) end = repeatEndAfter(start);
            } else {
                ZonedDateTime candidate = day.atTime(picked.toLocalTime()).atZone(end.getZone());
                if (!candidate.isAfter(start)) {
                    android.widget.Toast.makeText(getContext(), "结束时间必须晚于开始时间",
                            android.widget.Toast.LENGTH_SHORT).show();
                    return;
                }
                end = candidate;
            }
        } else if (starting) {
            start = picked;
            if (allDay && !end.isAfter(start)) end = start.plusDays(1);
            else if (!allDay && eventId == null) end = dateOnly
                    ? picked.toLocalDate().atTime(actions.workTime(false)).atZone(picked.getZone())
                    : picked.plusHours(1);
        } else end = picked;
        updateTimeLabels();
        clearWorkdayIfOutside();
    }

    /** A repeat task must end on its start day; keep the end after the start when possible. */
    private ZonedDateTime repeatEndAfter(ZonedDateTime from) {
        LocalDate day = from.toLocalDate();
        ZonedDateTime candidate = from.plusHours(1);
        if (candidate.toLocalDate().equals(day)) return candidate;
        ZonedDateTime endOfDay = day.atTime(23, 59, 59).atZone(from.getZone());
        return endOfDay.isAfter(from) ? endOfDay : from.plusSeconds(59);
    }

    /** Repeat tasks only choose a clock time; the date stays on the series start day. */
    private void updateRepeatMode() {
        repeatMode = repeatControl != null && repeatControl.isChecked();
        if (repeatMode && dateOnly && dateModeControl != null) dateModeControl.setChecked(false);
        if (repeatMode) {
            LocalDate day = start.toLocalDate();
            if (!end.toLocalDate().equals(day)) end = day.atTime(end.toLocalTime()).atZone(end.getZone());
            if (!end.isAfter(start)) end = repeatEndAfter(start);
        }
        if (dateModeControl != null) dateModeControl.setEnabled(!allDay && !repeatMode);
        updateTimeLabels();
        updateRepeatHint();
        updateTimeFieldState();
    }

    private void updateRepeatHint() {
        if (repeatHint == null) return;
        if (!repeatMode) {
            repeatHint.setVisibility(GONE);
            return;
        }
        String day = start.format(DateTimeFormatter.ofPattern("M月d日", java.util.Locale.SIMPLIFIED_CHINESE));
        repeatHint.setText(dateOnly
                ? "重复任务日期固定为 " + day + "，时间使用工作时段"
                : "重复任务日期固定为 " + day + "，仅可选择时间");
        repeatHint.setVisibility(VISIBLE);
    }

    private void updateTimeFieldState() {
        boolean locked = repeatMode && dateOnly;
        for (TextView field : new TextView[]{startLabel, endLabel}) {
            if (field == null) continue;
            field.setEnabled(!locked);
            field.setClickable(!locked);
            field.setAlpha(locked ? 0.55f : 1f);
        }
    }

    /**
     * Clears workday-only after an active time change, or when a freshly interpreted or parsed
     * form opens outside the account workday. Inside and boundary times are left untouched.
     */
    private void clearWorkdayIfOutside() {
        if (workdayControl == null) return;
        if (!WorkdayWindow.shouldClear(workdayControl.isChecked(), allDay, dateOnly, start, end,
                actions.workTime(true), actions.workTime(false))) return;
        workdayControl.setChecked(false);
    }

    private String boundaryLabel(ZonedDateTime value, boolean ending, boolean wholeDay) {
        if (repeatMode) return value.format(DateTimeFormatter.ofPattern("HH:mm"));
        if (!wholeDay) return displayDate(value);
        return (ending ? value.minusDays(1) : value).format(DateTimeFormatter.ofPattern("yyyy年M月d日"));
    }

    private String dayRange(ZonedDateTime first, ZonedDateTime exclusiveEnd) {
        ZonedDateTime last = exclusiveEnd.minusDays(1);
        String pattern = first.getYear() == ZonedDateTime.now(first.getZone()).getYear() && first.getYear() == last.getYear()
                ? "M月d日" : "yyyy年M月d日";
        DateTimeFormatter formatter = DateTimeFormatter.ofPattern(pattern);
        String firstDate = first.format(formatter);
        String lastDate = last.format(formatter);
        return "全天 · " + firstDate + (firstDate.equals(lastDate) ? "" : " — " + lastDate);
    }

    private void updateTimeLabels() {
        startLabel.setText(boundaryLabel(start, false, allDay));
        endLabel.setText(boundaryLabel(end, true, allDay));
        endLabel.setError(null);
        startLabel.setContentDescription("开始时间 " + startLabel.getText());
        endLabel.setContentDescription("结束时间 " + endLabel.getText());
    }

    private void rememberClockTimes() {
        timedStart = start.toLocalTime();
        timedEnd = end.toLocalTime();
    }

    private void restoreClockTimes(java.time.LocalDate lastDay) {
        start = start.toLocalDate().atTime(timedStart).atZone(start.getZone());
        end = lastDay.atTime(timedEnd).atZone(start.getZone());
        if (!end.isAfter(start)) end = start.plusHours(1);
    }

    private TextView timeField(LinearLayout row, String label, boolean starting) {
        LinearLayout column = new LinearLayout(getContext());
        column.setOrientation(VERTICAL);
        TextView caption = text(label, 13, true);
        caption.setPadding(0, dp(10), 0, dp(4));
        column.addView(caption);
        TextView value = text("", 15, false);
        value.setId(View.generateViewId());
        caption.setLabelFor(value.getId());
        value.setGravity(Gravity.CENTER_VERTICAL);
        value.setPadding(dp(10), dp(4), dp(10), dp(4));
        value.setMinHeight(dp(48));
        value.setBackground(background(Color.WHITE));
        value.setOnClickListener(view -> pickDateTime(starting));
        column.addView(value, new LayoutParams(-1, -2));
        LayoutParams slot = new LayoutParams(0, -2, 1);
        if (!starting) slot.leftMargin = dp(8);
        row.addView(column, slot);
        return value;
    }

    /**
     * @param clearWorkdayOnOpen true only for newly interpreted or parsed drafts; existing
     *        events and restored offline drafts keep their saved workday-only choice on open.
     */
    private void showForm(JSONObject initial, boolean clearWorkdayOnOpen) {
        editing = true;
        detailHeader.setVisibility(GONE);
        body.setPadding(dp(20), dp(16), dp(20), dp(16));
        workdayControl = null;
        allDay = initial != null && initial.optBoolean("all_day");
        if (initial != null && initial.has("start_at")) {
            start = parseDate(initial.optString("start_at"), ZonedDateTime.now(ZONE));
            end = parseDate(initial.optString("end_at"), start.plusHours(1));
            try {
                ZoneId zone = ZoneId.of(initial.optString("timezone", ZONE.getId()));
                start = start.withZoneSameInstant(zone);
                end = end.withZoneSameInstant(zone);
            } catch (java.time.DateTimeException ignored) { }
        }
        boolean editingSeries = eventId != null && initial != null && initial.optJSONArray("repeat_weekdays") != null
                && initial.optJSONArray("repeat_weekdays").length() > 0;
        repeatMode = editingSeries;
        addHeading(eventId == null ? "添加日程" : editingSeries ? "编辑重复系列" : "编辑日程");
        if (editingSeries) body.addView(text("保存后将修改整个系列。", 13, false));
        timedStart = allDay || dateOnly ? actions.workTime(true) : start.toLocalTime();
        timedEnd = allDay || dateOnly ? actions.workTime(false) : end.toLocalTime();
        if (interpretation != null) body.addView(interpretationCard());
        android.widget.Switch reviewBox = null;
        if (interpretation != null && interpretation.optJSONArray("missing_fields") != null
                && interpretation.optJSONArray("missing_fields").length() > 0) {
            reviewBox = toggleRow(body, "我已确认待核对的字段", false, true);
        }
        android.widget.Switch finalReview = reviewBox;
        Button invitationAction = null;
        LinearLayout invitationFields = null;
        if (eventId == null && sourceIdea == null && interpretation == null) {
            LinearLayout header = new LinearLayout(getContext());
            header.setGravity(Gravity.CENTER_VERTICAL);
            TextView heading = (TextView) body.getChildAt(0);
            body.removeViewAt(0);
            heading.setPadding(0, 0, 0, 0);
            header.addView(heading, new LayoutParams(0, -2, 1));
            body.addView(header, 0, new LayoutParams(-1, -2));
            Button expand = NativeButtons.make(getContext(), "导入邀请", NativeButtons.Role.TEXT);
            header.addView(expand, new LayoutParams(-2, -2));
            invitationAction = expand;

            LinearLayout fields = new LinearLayout(getContext());
            fields.setOrientation(VERTICAL);
            invitationFields = fields;
            body.addView(fields);
            EditText invitation = field(fields, "粘贴面试邀请（可选）", rawInvitation == null ? "" : rawInvitation);
            invitation.setSingleLine(false);
            invitation.setMinLines(3);
            invitation.setGravity(Gravity.TOP);
            invitation.getLayoutParams().height = dp(116);
            Button parse = NativeButtons.make(getContext(), "解析并填写", NativeButtons.Role.TONAL);
            LayoutParams parseSlot = new LayoutParams(-1, -2);
            parseSlot.topMargin = dp(8);
            fields.addView(parse, parseSlot);
            parse.setOnClickListener(v -> {
                String raw = invitation.getText().toString().trim();
                if (raw.isEmpty()) invitation.setError("请先粘贴邀请内容");
                else actions.parse(raw);
            });
            fields.setVisibility(GONE);
            expand.setOnClickListener(v -> {
                boolean open = fields.getVisibility() != VISIBLE;
                fields.setVisibility(open ? VISIBLE : GONE);
                expand.setText(open ? "收起邀请" : "导入邀请");
            });
        }
        EditText title = field("日程标题", initial == null ? "" : initial.optString("title"));
        title.setHint("例如：后端开发二面");
        addLabel("类型");
        Spinner type = new Spinner(getContext());
        String initialType = initial == null ? "personal" : initial.optString("type", "personal");
        // Only the event being edited may retain its retired category.
        boolean legacy = eventId != null && java.util.Arrays.asList("exam", "course", "recruiting").contains(initialType);
        String[] values = legacy ? new String[]{"personal", "interview", "meeting", initialType} : VALUES;
        String[] labels = legacy ? new String[]{"个人事项", "面试", "会议", NativeScheduleUi.type(initial)} : TYPES;
        type.setAdapter(new ArrayAdapter<>(getContext(), android.R.layout.simple_spinner_dropdown_item, labels));
        type.setSelection(Math.max(0, java.util.Arrays.asList(values).indexOf(initialType)));
        body.addView(type, new LinearLayout.LayoutParams(-1, dp(48)));
        android.widget.Switch workday = toggleRow(body, "仅上班时段显示",
                initial != null && initial.optBoolean("workday_only"), !allDay);
        workdayControl = workday;
        if (clearWorkdayOnOpen && eventId == null) clearWorkdayIfOutside();
        android.widget.Switch dateMode = toggleRow(body, "起止时间使用工作时段", dateOnly, !allDay);
        dateModeControl = dateMode;
        dateMode.setOnCheckedChangeListener((button, checked) -> {
            if (checked && !allDay) rememberClockTimes();
            dateOnly = checked;
            if (checked) {
                start = start.toLocalDate().atTime(actions.workTime(true)).atZone(start.getZone());
                end = end.toLocalDate().atTime(actions.workTime(false)).atZone(end.getZone());
            } else if (!allDay) restoreClockTimes(end.toLocalDate());
            updateTimeLabels();
            updateRepeatHint();
            updateTimeFieldState();
            clearWorkdayIfOutside();
        });
        android.widget.Switch allDayMode = toggleRow(body, "全天日程", allDay, true);
        LinearLayout timeRow = new LinearLayout(getContext());
        startLabel = timeField(timeRow, "开始时间", true);
        endLabel = timeField(timeRow, "结束时间", false);
        updateTimeLabels();
        body.addView(timeRow);
        repeatHint = text("", 12, false);
        repeatHint.setTextColor(Color.rgb(97, 115, 131));
        repeatHint.setPadding(0, dp(4), 0, 0);
        repeatHint.setVisibility(GONE);
        body.addView(repeatHint);
        JSONArray saved = initial == null ? null : initial.optJSONArray("reminder_offsets_minutes");
        if (saved == null && eventId == null) saved = new JSONArray().put(0);
        boolean[] reminders = addReminderChoices(saved);
        android.widget.Switch phoneReminder = toggleRow(body, "手机提醒",
                initial == null || ReminderPolicy.phoneEnabled(initial), true);
        android.widget.Switch windowsReminder = toggleRow(body, "WinApp 提醒",
                initial == null || ReminderPolicy.windowsEnabled(initial), true);
        TextView reminderHint = text("Android 13 及以上需允许通知权限，精确提醒可能还需开启闹钟/提醒权限；可在「我的 → 提醒」查看通知权限状态。",
                12, false);
        reminderHint.setTextColor(Color.rgb(97, 115, 131));
        reminderHint.setPadding(0, dp(4), 0, dp(8));
        body.addView(reminderHint);
        LinearLayout essentials = optionalSection("地点与备注");
        EditText location = field(essentials, "地点", NativeWorkspace.value(initial, "location_text"));
        EditText note = field(essentials, "备注", NativeWorkspace.value(initial, "note"));
        note.setHint("补充准备事项或其他信息（选填）");
        multiline(note);
        note.setMaxLines(6);
        LinearLayout details = optionalSection("更多设置");
        EditText position = field(details, "应聘岗位（面试可选）", NativeWorkspace.value(initial, "position"));
        View positionLabel = details.getChildAt(details.getChildCount() - 2);
        Button invitationButton = invitationAction;
        LinearLayout invitationPanel = invitationFields;
        type.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view, int selected, long id) {
                position.setVisibility("interview".equals(values[selected]) ? View.VISIBLE : View.GONE);
                positionLabel.setVisibility("interview".equals(values[selected]) ? View.VISIBLE : View.GONE);
                if (invitationButton != null) {
                    boolean supportsInvite = "interview".equals(values[selected]) || "meeting".equals(values[selected]);
                    invitationButton.setVisibility(supportsInvite ? VISIBLE : GONE);
                    if (!supportsInvite) {
                        invitationPanel.setVisibility(GONE);
                        invitationButton.setText("导入邀请");
                    }
                }
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) { }
        });
        EditText room = field(details, "会议号", NativeWorkspace.value(initial, "room_number"));
        EditText meeting = field(details, "入会链接", NativeWorkspace.value(initial, "meeting_url"));
        EditText zoneField = field(details, "时区（例如 Asia/Shanghai）", initial == null ? ZONE.getId() : initial.optString("timezone", ZONE.getId()));
        EditText map = field(details, "地图链接", initial == null || initial.isNull("location_url") ? "" : initial.optString("location_url"));
        android.widget.Switch skipWeekend = toggleRow(details, "任务跳过周末",
                initial != null && initial.optBoolean("skip_weekends"), !allDay);
        JSONArray oldDays = initial == null ? null : initial.optJSONArray("repeat_weekdays");
        android.widget.Switch repeatTask = toggleRow(details, "添加为重复任务",
                oldDays != null && oldDays.length() > 0, !allDay);
        repeatControl = repeatTask;
        LinearLayout repeatDays = new LinearLayout(getContext());
        repeatDays.setOrientation(LinearLayout.VERTICAL);
        android.widget.Switch[] weekdays = new android.widget.Switch[7];
        for (int i = 0; i < weekdays.length; i++) {
            boolean checked = false;
            for (int j = 0; oldDays != null && j < oldDays.length(); j++)
                if (oldDays.optInt(j) == i) checked = true;
            weekdays[i] = toggleRow(repeatDays, "周" + "一二三四五六日".charAt(i), checked, true);
        }
        repeatDays.setVisibility(repeatTask.isChecked() ? VISIBLE : GONE);
        repeatTask.setOnCheckedChangeListener((button, enabled) -> {
            repeatDays.setVisibility(enabled ? VISIBLE : GONE);
            updateRepeatMode();
        });
        allDayMode.setOnCheckedChangeListener((button, checked) -> {
            if (checked && !dateOnly) rememberClockTimes();
            allDay = checked;
            dateMode.setEnabled(!checked && !repeatMode);
            workday.setEnabled(!checked);
            skipWeekend.setEnabled(!checked);
            repeatTask.setEnabled(!checked);
            if (checked) {
                dateMode.setChecked(false);
                workday.setChecked(false);
                skipWeekend.setChecked(false);
                repeatTask.setChecked(false);
                start = start.toLocalDate().atStartOfDay(start.getZone());
                end = end.minusNanos(1).toLocalDate().plusDays(1).atStartOfDay(start.getZone());
            } else restoreClockTimes(end.minusDays(1).toLocalDate());
            updateTimeLabels();
            updateRepeatHint();
            updateTimeFieldState();
            clearWorkdayIfOutside();
        });
        details.addView(repeatDays);
        updateRepeatMode();
        EditText references = field(details, "参考资料（每行一条，可用 名称 | 链接）", referenceText(initial));
        multiline(references);
        references.setHint("例如：面试资料 | https://example.com");
        footer.removeAllViews();
        Button back = NativeButtons.make(getContext(), "返回", NativeButtons.Role.TEXT);
        back.setOnClickListener(v -> actions.back());
        footer.addView(back, new LayoutParams(-2, dp(48)));
        Button save = NativeButtons.make(getContext(), interpretation == null ? "保存日程" : "确认并保存", NativeButtons.Role.PRIMARY);
        LayoutParams saveSlot = new LayoutParams(0, dp(48), 1);
        saveSlot.leftMargin = dp(8);
        footer.addView(save, saveSlot);
        footer.setVisibility(VISIBLE);
        if (finalReview != null) {
            save.setEnabled(false);
            finalReview.setOnCheckedChangeListener((button, checked) -> save.setEnabled(checked));
        }
        save.setOnClickListener(v -> {
            if (title.getText().toString().trim().isEmpty()) {
                title.setError("请填写日程标题");
                title.requestFocus();
                return;
            }
            if (!end.isAfter(start)) {
                endLabel.setError("结束时间必须晚于开始时间");
                android.widget.Toast.makeText(getContext(), "结束时间必须晚于开始时间", android.widget.Toast.LENGTH_SHORT).show();
                return;
            }
            try {
                JSONObject payload = new JSONObject();
                payload.put("title", title.getText().toString().trim());
                payload.put("event_type", values[type.getSelectedItemPosition()]);
                ZoneId zone;
                try {zone = ZoneId.of(zoneField.getText().toString().trim());}
                catch (java.time.DateTimeException error) {showFieldError(details, zoneField, "请输入有效时区"); return;}
                ZonedDateTime localStart = start.toLocalDateTime().atZone(zone);
                ZonedDateTime localEnd = end.toLocalDateTime().atZone(zone);
                JSONArray repeat = new JSONArray();
                if (repeatTask.isChecked()) {
                    for (int i = 0; i < weekdays.length; i++) if (weekdays[i].isChecked()) repeat.put(i);
                    if (repeat.length() == 0 || !localStart.toLocalDate().equals(localEnd.toLocalDate())) {
                        if (details.getVisibility() != VISIBLE) ((View) details.getTag()).performClick();
                        repeatTask.setError("请选择星期，重复任务的起止必须在同一天");
                        return;
                    }
                }
                payload.put("start_at", localStart.format(DateTimeFormatter.ISO_OFFSET_DATE_TIME));
                payload.put("end_at", localEnd.format(DateTimeFormatter.ISO_OFFSET_DATE_TIME));
                payload.put("timezone", zone.getId());
                payload.put("repeat_weekdays", repeat);
                payload.put("workday_only", workday.isChecked());
                payload.put("all_day", allDay);
                payload.put("skip_weekends", !repeatTask.isChecked() && skipWeekend.isChecked());
                String roomNumber = room.getText().toString().trim();
                String meetingUrl = meeting.getText().toString().trim();
                if (!meetingUrl.isEmpty() && !isWebUrl(meetingUrl)) {
                    showFieldError(details, meeting, "请输入有效的 HTTP 或 HTTPS 链接");
                    return;
                }
                payload.put("room_number", roomNumber.isEmpty() ? JSONObject.NULL : roomNumber);
                payload.put("meeting_url", meetingUrl.isEmpty() ? JSONObject.NULL : meetingUrl);
                payload.put("location_url", map.getText().toString().trim().isEmpty() ? JSONObject.NULL : map.getText().toString().trim());
                JSONArray links = new JSONArray();
                for (String line : references.getText().toString().split("\n")) {
                    if (line.trim().isEmpty()) continue;
                    String[] parts = line.split("\\|", 2);
                    String url = parts[parts.length - 1].trim();
                    android.net.Uri uri = android.net.Uri.parse(url);
                    if (links.length() >= 20 || uri.getHost() == null ||
                            (!"http".equals(uri.getScheme()) && !"https".equals(uri.getScheme())) || uri.getUserInfo() != null) {
                        showFieldError(details, references, "请输入最多 20 条有效的 HTTP 或 HTTPS 链接");
                        return;
                    }
                    links.put(new JSONObject().put("title", parts.length == 2 ? parts[0].trim() : "").put("url", url));
                }
                payload.put("reference_links", links);
                payload.put("position", position.getText().toString().trim());
                payload.put("location_text", location.getText().toString().trim());
                payload.put("note", note.getText().toString().trim());
                if (rawInvitation != null && eventId == null) payload.put("raw_invitation", rawInvitation);
                if (sourceIdea != null && eventId == null) {
                    payload.put("source_idea_id", sourceIdea.getString("id"));
                }
                JSONArray choices = new JSONArray();
                for (int i = 0; i < reminders.length; i++)
                    if (reminders[i]) choices.put(ReminderScheduler.OFFSETS_MINUTES[i]);
                payload.put("reminder_offsets_minutes", choices);
                payload.put("reminder_phone_enabled", phoneReminder.isChecked());
                payload.put("reminder_windows_enabled", windowsReminder.isChecked());
                actions.save(eventId, payload, event);
            } catch (Exception error) { title.setError("无法保存日程"); }
        });
        body.requestFocus();
        scroll.scrollTo(0, 0);
    }

    private boolean[] addReminderChoices(JSONArray saved) {
        boolean[] checked = new boolean[ReminderScheduler.OFFSETS_MINUTES.length];
        for (int i = 0; saved != null && i < saved.length(); i++) {
            int index = java.util.Arrays.binarySearch(ReminderScheduler.OFFSETS_MINUTES, saved.optInt(i, -1));
            if (index >= 0) checked[index] = true;
        }
        int visibleCount = checked[checked.length - 1] ? checked.length : checked.length - 1;
        String[] labels = java.util.Arrays.copyOf(REMINDER_LABELS, visibleCount);
        addLabel("系统提醒");
        Button control = NativeButtons.make(getContext(), reminderSummary(checked), NativeButtons.Role.OUTLINED);
        control.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        control.setSingleLine(true);
        control.setEllipsize(android.text.TextUtils.TruncateAt.END);
        control.setOnClickListener(view -> NativeScheduleUi.sheet(getContext(), "系统提醒", (dialog, sheetBody) -> {
            LinearLayout card = NativeScheduleUi.card(getContext(), sheetBody);
            for (int i = 0; i < visibleCount; i++) {
                final int index = i;
                if (i > 0) NativeScheduleUi.divider(getContext(), card);
                card.addView(NativeScheduleUi.switchRow(getContext(), labels[i], "", checked[i], enabled -> {
                    checked[index] = enabled;
                    control.setText(reminderSummary(checked));
                }));
            }
            TextView hint = text("提醒由系统通知发出，可在「我的 → 提醒」关闭。", 12, false);
            hint.setTextColor(Color.rgb(97, 115, 131));
            hint.setPadding(dp(4), dp(10), dp(4), dp(4));
            sheetBody.addView(hint);
        }));
        body.addView(control, new LayoutParams(-1, -2));
        reminderControl = control;
        return checked;
    }

    private String reminderSummary(boolean[] checked) {
        java.util.List<String> selected = new java.util.ArrayList<>();
        for (int i = 0; i < checked.length; i++) if (checked[i]) selected.add(REMINDER_LABELS[i]);
        if (selected.isEmpty()) return "不提醒  ›";
        if (selected.size() > 2) return "已选 " + selected.size() + " 项提醒  ›";
        return String.join("、", selected) + "  ›";
    }

    private View interpretationCard() {
        LinearLayout card = new LinearLayout(getContext());
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(14), dp(12), dp(14), dp(12));
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(Color.rgb(241, 250, 248));
        shape.setCornerRadius(dp(NativeScheduleUi.CARD_RADIUS));
        shape.setStroke(dp(1), Color.rgb(205, 232, 228));
        card.setBackground(shape);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(16);
        card.setLayoutParams(params);

        LinearLayout top = new LinearLayout(getContext());
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView badge = text("快速记录", 12, true);
        badge.setTextColor(Color.rgb(0, 122, 127));
        top.addView(badge, new LinearLayout.LayoutParams(0, -2, 1));
        JSONArray fields = interpretation.optJSONArray("missing_fields");
        String missing = labels(fields);
        TextView review = text(missing.isEmpty() ? "待核对" : "请确认 " + missing, 12, false);
        review.setTextColor(missing.isEmpty() ? Color.rgb(97, 115, 131) : Color.rgb(174, 45, 64));
        top.addView(review, new LinearLayout.LayoutParams(-2, -2));
        card.addView(top);

        int typeIndex = 0;
        for (int i = 0; i < VALUES.length; i++) if (VALUES[i].equals(interpretation.optString("event_type"))) typeIndex = i;
        boolean timePending = lines(fields).contains("time");
        String startText = timePending && interpretation.isNull("start_at") ? "开始时间待确认" : displayDate(start);
        String endText = interpretation.isNull("end_at") || lines(fields).contains("end_at")
                ? "结束时间待确认" : displayDate(end);
        String timeSummary = allDay ? dayRange(start, end) : startText + " — " + endText;
        TextView summary = text(TYPES[typeIndex] + " · " + timeSummary, 15, true);
        summary.setPadding(0, dp(6), 0, 0);
        card.addView(summary);

        String location = NativeWorkspace.value(interpretation, "location_text");
        if (!location.isEmpty()) {
            TextView place = text("地点 " + location, 13, false);
            place.setPadding(0, dp(6), 0, 0);
            card.addView(place);
        }

        String original = interpretation.optString("source_text", "");
        if (!original.isEmpty()) {
            TextView source = text("原文：" + (original.length() > 80 ? original.substring(0, 80) + "…" : original),
                    12, false);
            source.setTextColor(Color.rgb(97, 115, 131));
            source.setMaxLines(2);
            source.setEllipsize(android.text.TextUtils.TruncateAt.END);
            source.setPadding(0, dp(6), 0, 0);
            card.addView(source);
        }
        String voiceTranscript = interpretation.optString("voice_transcript", "");
        if (!voiceTranscript.isEmpty()) {
            boolean attached = interpretation.optBoolean("voice_attach", false);
            TextView voice = text(attached
                            ? "语音原文：已附到备注，随日程保存并同步；可在备注中修改或删除。"
                            : "语音原文：未附到备注，仅用于解析；如需保留请在快速记录中勾选附带。",
                    12, false);
            voice.setTextColor(attached ? Color.rgb(0, 122, 127) : Color.rgb(97, 115, 131));
            voice.setPadding(0, dp(6), 0, 0);
            card.addView(voice);
        }
        for (String line : lines(interpretation.optJSONArray("assumptions"))) {
            TextView note = text("· " + line, 12, false);
            note.setTextColor(Color.rgb(97, 115, 131));
            note.setPadding(0, dp(4), 0, 0);
            card.addView(note);
        }
        for (String line : lines(interpretation.optJSONArray("warnings"))) {
            TextView warning = text("· " + line, 12, false);
            warning.setTextColor(Color.rgb(160, 96, 0));
            warning.setPadding(0, dp(4), 0, 0);
            card.addView(warning);
        }
        TextView hint = text("请核对字段；可直接修改后再保存。", 12, false);
        hint.setTextColor(Color.rgb(0, 122, 127));
        hint.setPadding(0, dp(8), 0, 0);
        card.addView(hint);
        return card;
    }

    private static String labels(JSONArray values) {
        if (values == null) return "";
        StringBuilder result = new StringBuilder();
        for (int i = 0; i < values.length(); i++) {
            String value = values.optString(i);
            String label = switch (value) {
                case "date" -> "日期";
                case "time" -> "时间";
                case "title" -> "标题";
                case "end_at" -> "结束时间";
                default -> value;
            };
            if (result.length() > 0) result.append("、");
            result.append(label);
        }
        return result.toString();
    }

    private static java.util.List<String> lines(JSONArray values) {
        java.util.ArrayList<String> result = new java.util.ArrayList<>();
        for (int i = 0; values != null && i < values.length(); i++) {
            String value = values.optString(i);
            if (!value.isEmpty()) result.add(value);
        }
        return result;
    }

    private String referenceText(JSONObject initial) {
        JSONArray links = initial == null ? null : initial.optJSONArray("reference_links");
        StringBuilder result = new StringBuilder();
        for (int i = 0; links != null && i < links.length(); i++) {
            JSONObject link = links.optJSONObject(i);
            if (link == null) continue;
            if (!link.optString("title").isEmpty()) result.append(link.optString("title")).append(" | ");
            result.append(link.optString("url")).append('\n');
        }
        return result.toString();
    }

    private void completionSheet(String target) {
        NativeScheduleUi.sheet(getContext(), "备注完成", (dialog, panel) -> {
            Button paste = NativeButtons.make(getContext(), "粘贴图片", NativeButtons.Role.OUTLINED);
            Button save = NativeButtons.make(getContext(), "完成并保存", NativeButtons.Role.TONAL);
            LinearLayout preview = NativeScheduleUi.vertical(getContext());
            EditText input = new EditText(getContext()) {
                @Override public boolean onTextContextMenuItem(int id) {
                    if (id == android.R.id.paste) {
                        var clipboard = getContext().getSystemService(android.content.ClipboardManager.class);
                        var description = clipboard.getPrimaryClipDescription();
                        if (description != null && description.hasMimeType("image/*")) return paste.performClick();
                    }
                    return super.onTextContextMenuItem(id);
                }
            };
            input.setHint("记录完成情况，可粘贴图片");
            input.setMinLines(3);
            input.setMaxLines(7);
            input.setGravity(Gravity.TOP | Gravity.START);
            input.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(100000)});
            panel.addView(input);
            panel.addView(preview);
            noteImages.bindPreviews(input, preview);
            LinearLayout buttons = new LinearLayout(getContext());
            buttons.addView(paste, new LinearLayout.LayoutParams(0, dp(48), 1));
            buttons.addView(save, new LinearLayout.LayoutParams(0, dp(48), 1));
            panel.addView(buttons);
            paste.setOnClickListener(v -> {
                var clip = getContext().getSystemService(android.content.ClipboardManager.class).getPrimaryClip();
                var uri = clip == null || clip.getItemCount() == 0 ? null : clip.getItemAt(0).getUri();
                if (uri == null || !"content".equals(uri.getScheme()) || !clip.getDescription().hasMimeType("image/*")) {
                    input.setError("请先复制一张图片");
                    return;
                }
                int at = Math.max(0, input.getSelectionEnd());
                paste.setEnabled(false);
                save.setEnabled(false);
                input.setEnabled(false);
                paste.setText("上传中…");
                actions.uploadImage(uri, marker -> {
                    if (!dialog.isShowing()) return;
                    input.setEnabled(true);
                    paste.setEnabled(true);
                    save.setEnabled(true);
                    paste.setText("粘贴图片");
                    input.requestFocus();
                    if (marker == null) {
                        input.setError("上传失败，请检查登录、网络和图片大小（最多 8 MB）");
                    } else if (input.length() + marker.length() > 100000) {
                        input.setError("完成注释过长");
                    } else {
                        input.getText().insert(at, marker);
                        input.setSelection(at + marker.length());
                        input.post(() -> input.bringPointIntoView(input.getSelectionEnd()));
                    }
                });
            });
            save.setOnClickListener(v -> {
                String value = input.getText().toString().trim();
                if (value.isEmpty()) {
                    input.setError("请填写完成注释或粘贴图片");
                    return;
                }
                if (target.equals(eventId)) actions.complete(target, true, value);
                dialog.dismiss();
            });
        });
    }

    private TextView heroLine(String label, int icon) {
        TextView line = text(label, 15, false);
        line.setTextColor(Color.WHITE);
        line.setPadding(0, dp(8), 0, 0);
        line.setCompoundDrawablePadding(dp(8));
        line.setCompoundDrawablesRelativeWithIntrinsicBounds(icon, 0, 0, 0);
        return line;
    }

    private LinearLayout detailSheet(String state) {
        LinearLayout sheet = detailCard();
        sheet.setPadding(0, 0, 0, 0);
        sheet.setClipToOutline(true);
        sheet.setElevation(dp(3));
        LinearLayout hero = new LinearLayout(getContext());
        hero.setOrientation(VERTICAL);
        hero.setPadding(dp(20), dp(22), dp(20), dp(22));
        hero.setBackgroundColor(NativeScheduleUi.TEAL);
        TextView category = text(NativeScheduleUi.type(event) + "  ·  " + state, 14, false);
        category.setTextColor(Color.WHITE);
        hero.addView(category);
        TextView title = text(event.optString("title", "日程详情"), 26, true);
        title.setTextColor(Color.WHITE);
        title.setPadding(0, dp(8), 0, dp(6));
        title.setTextIsSelectable(true);
        hero.addView(title);
        NativeScheduleUi.Timing timing = NativeScheduleUi.timing(event);
        String when = timing.time().contains("→") || timing.date().isEmpty() ? timing.time() : timing.date() + "  " + timing.time();
        hero.addView(heroLine(when, R.drawable.detail_clock));
        String location = NativeWorkspace.value(event, "location_text");
        if (!location.isEmpty()) {
            TextView place = heroLine(location, R.drawable.detail_pin);
            place.setTextIsSelectable(true);
            hero.addView(place);
        }
        sheet.addView(hero, new LayoutParams(-1, -2));
        LinearLayout content = new LinearLayout(getContext());
        content.setOrientation(VERTICAL);
        content.setPadding(dp(20), dp(18), dp(20), dp(18));
        sheet.addView(content, new LayoutParams(-1, -2));
        addDetailCard(sheet, 16);
        return content;
    }

    private void separateDetailRows(LinearLayout content) {
        if (content.getChildCount() == 0) return;
        View line = new View(getContext());
        line.setBackgroundColor(Color.rgb(228, 236, 239));
        LayoutParams params = new LayoutParams(-1, dp(1));
        params.setMargins(0, dp(16), 0, dp(16));
        content.addView(line, params);
    }

    private String detailReminders() {
        JSONArray offsets = event.optJSONArray("reminder_offsets_minutes");
        java.util.List<String> result = new java.util.ArrayList<>();
        for (int i = 0; offsets != null && i < offsets.length(); i++) {
            int minutes = offsets.optInt(i, -1);
            if (minutes < 0) continue;
            int index = java.util.Arrays.binarySearch(ReminderScheduler.OFFSETS_MINUTES, minutes);
            result.add(index >= 0 ? REMINDER_LABELS[index] : "提前 " + minutes + " 分钟");
        }
        return result.isEmpty() ? "不提醒" : String.join("、", result);
    }

    private void renderDetail() {
        boolean done = !event.isNull("completed_at") && !event.optString("completed_at").isEmpty();
        boolean cancelled = !event.isNull("cancelled_at");
        boolean deleted = CalendarProjection.isDeleted(event);
        boolean occurrence = eventId.contains("~");
        JSONArray repeat = event.optJSONArray("repeat_weekdays");
        boolean series = repeat != null && repeat.length() > 0 && !occurrence;
        boolean overdue = !done && !cancelled && !series && !occurrence
                && parseDate(event.optString("end_at"), ZonedDateTime.now(ZONE)).isBefore(ZonedDateTime.now(ZONE));
        boolean canEndSeries = series && event.isNull("repeat_closed_on");

        buildDetailHeader(occurrence, series, canEndSeries, overdue, deleted);
        body.removeAllViews();
        body.setPadding(dp(20), dp(12), dp(20), dp(24));

        String state = cancelled ? "已废除" : done ? "已完成" : deleted ? "已删除" : overdue ? "已到期" : "待完成";
        LinearLayout card = detailSheet(state);
        for (String key : new String[]{"position", "note", "completion_note"}) {
            if (key.equals("completion_note") && !done) continue;
            String value = event.optString(key);
            if (!value.isEmpty() && !"null".equals(value)) {
                separateDetailRows(card);
                TextView caption = text(key.equals("position") ? "应聘岗位" : key.equals("completion_note") ? "完成注释" : "备注",
                        16, true);
                card.addView(caption);
                if (key.equals("note") || key.equals("completion_note")) {
                    noteImages.render(card, value, false);
                } else {
                    TextView content = text(value, 16, false);
                    content.setLineSpacing(dp(4), 1f);
                    content.setTextIsSelectable(true);
                    content.setPadding(0, dp(4), 0, 0);
                    card.addView(content);
                }
            }
        }
        separateDetailRows(card);
        LinearLayout reminders = new LinearLayout(getContext());
        reminders.setGravity(Gravity.CENTER_VERTICAL);
        reminders.addView(text("提醒", 16, true));
        TextView summary = text(detailReminders(), 15, false);
        summary.setTextColor(NativeScheduleUi.MUTED);
        summary.setGravity(Gravity.END);
        reminders.addView(summary, new LayoutParams(0, -2, 1));
        card.addView(reminders, new LayoutParams(-1, -2));
        if (!cancelled && !deleted) {
            LinearLayout alarmRow = new LinearLayout(getContext());
            alarmRow.setPadding(0, dp(12), 0, 0);
            Button alarm = NativeButtons.make(getContext(), "设为系统闹钟", NativeButtons.Role.OUTLINED);
            alarm.setOnClickListener(v -> setSystemAlarm());
            alarmRow.addView(alarm, new LinearLayout.LayoutParams(-1, -2));
            card.addView(alarmRow, new LinearLayout.LayoutParams(-1, -2));
        }
        if (!cancelled && !deleted) {
            LinearLayout status = new LinearLayout(getContext());
            status.setPadding(0, dp(16), 0, 0);
            card.addView(status, new LayoutParams(-1, -2));
            Button complete = NativeButtons.make(getContext(), done ? "恢复未完成" : "✓ 标记完成",
                    done ? NativeButtons.Role.OUTLINED : NativeButtons.Role.TONAL);
            complete.setOnClickListener(v -> actions.complete(eventId, !done, null));
            if (!done && !series) {
                Button annotate = NativeButtons.make(getContext(), "备注完成", NativeButtons.Role.OUTLINED);
                String target = eventId;
                annotate.setOnClickListener(v -> completionSheet(target));
                LinearLayout.LayoutParams slot = new LinearLayout.LayoutParams(0, -2, 1);
                slot.setMarginEnd(dp(6));
                status.addView(annotate, slot);
            }
            status.addView(complete, new LinearLayout.LayoutParams(0, -2, 1));
        }
        if (deleted || event.optBoolean("workday_only") || event.optBoolean("skip_weekends")) {
            LinearLayout chips = new LinearLayout(getContext());
            chips.setOrientation(LinearLayout.HORIZONTAL);
            if (deleted) chips.addView(chip("已删除"));
            if (event.optBoolean("workday_only")) chips.addView(chip("仅上班时段显示"));
            if (event.optBoolean("skip_weekends")) chips.addView(chip("跳过周末"));
            LinearLayout.LayoutParams chipRow = new LinearLayout.LayoutParams(-1, -2);
            chipRow.bottomMargin = dp(12);
            body.addView(chips, chipRow);
        }
        addLink("查看地图", NativeWorkspace.value(event, "location_url"));
        String room = NativeWorkspace.value(event, "room_number");
        if (!room.isEmpty()) {addLabel("会议号"); body.addView(text(room, 16, false));}
        addLink("加入会议", NativeWorkspace.value(event, "meeting_url"));
        for (JSONObject link : NativeWorkspace.rows(event, "reference_links")) {
            String title = NativeWorkspace.value(link, "title");
            String url = NativeWorkspace.value(link, "url");
            addLink(title.isEmpty() ? url : title, url);
        }
        body.requestFocus();
        scroll.scrollTo(0, 0);
    }

    /** Keep navigation and actions reachable while long notes scroll. */
    private void buildDetailHeader(boolean occurrence, boolean series, boolean canEndSeries, boolean overdue,
                                   boolean deleted) {
        detailHeader.removeAllViews();
        LinearLayout controls = new LinearLayout(getContext());
        controls.setGravity(Gravity.CENTER_VERTICAL);
        Button back = NativeButtons.make(getContext(), "‹ 日历", NativeButtons.Role.TEXT);
        back.setOnClickListener(v -> actions.back());
        controls.addView(back, new LinearLayout.LayoutParams(-2, dp(48)));
        controls.addView(new View(getContext()), new LinearLayout.LayoutParams(0, 1, 1));
        if (!deleted) {
            Button edit = NativeButtons.make(getContext(), occurrence || series ? "编辑系列" : "编辑", NativeButtons.Role.TONAL);
            edit.setOnClickListener(v -> {
                if (occurrence) actions.openSeries(eventId.split("~", 2)[0], true);
                else showForm(event, false);
            });
            controls.addView(edit, new LinearLayout.LayoutParams(-2, dp(48)));
        }
        {
            Button more = NativeButtons.make(getContext(), "⋯", NativeButtons.Role.TEXT);
            more.setContentDescription("更多日程操作");
            more.setOnClickListener(v -> showMoreMenu(more, occurrence, series, canEndSeries, overdue, deleted));
            LinearLayout.LayoutParams moreSlot = new LinearLayout.LayoutParams(dp(44), dp(44));
            moreSlot.leftMargin = dp(2);
            controls.addView(more, moreSlot);
        }
        detailHeader.addView(controls, new LinearLayout.LayoutParams(-1, -2));

        detailHeader.setVisibility(VISIBLE);
    }

    private void showMoreMenu(View anchor, boolean occurrence, boolean series, boolean canEndSeries, boolean overdue,
                              boolean deleted) {
        android.widget.PopupMenu menu = new android.widget.PopupMenu(getContext(), anchor);
        if (!deleted) menu.getMenu().add("设为系统闹钟").setOnMenuItemClickListener(item -> { setSystemAlarm(); return true; });
        if (occurrence) menu.getMenu().add("查看重复系列").setOnMenuItemClickListener(item -> {
            actions.openSeries(eventId.split("~", 2)[0], false);
            return true;
        });
        if ("interview".equals(event.optString("type")))
            menu.getMenu().add("查看当前简历").setOnMenuItemClickListener(item -> { actions.openResume(); return true; });
        if (overdue && !deleted) {
            menu.getMenu().add("延期").setOnMenuItemClickListener(item -> { chooseDeadline(); return true; });
            menu.getMenu().add("废除日程").setOnMenuItemClickListener(item -> {
                confirm("废除已到期日程？", () -> actions.resolve(eventId, "cancel", null));
                return true;
            });
        }
        if (canEndSeries && !deleted) menu.getMenu().add("结束重复系列").setOnMenuItemClickListener(item -> {
            confirm("结束重复系列？", () -> actions.resolve(eventId, "close_repeat", null));
            return true;
        });
        if (!occurrence && !deleted) menu.getMenu().add(series ? "删除重复系列" : "删除日程").setOnMenuItemClickListener(item -> {
            actions.delete(eventId);
            return true;
        });
        menu.show();
    }

    /** Opens the phone's own clock app with this event's start time prefilled. */
    private void setSystemAlarm() {
        ZonedDateTime when = parseDate(event.optString("start_at"), ZonedDateTime.now(ZONE));
        android.content.Intent intent = new android.content.Intent(android.provider.AlarmClock.ACTION_SET_ALARM);
        intent.putExtra(android.provider.AlarmClock.EXTRA_HOUR, when.getHour());
        intent.putExtra(android.provider.AlarmClock.EXTRA_MINUTES, when.getMinute());
        String title = event.optString("title", "日程提醒");
        intent.putExtra(android.provider.AlarmClock.EXTRA_MESSAGE, title);
        intent.putExtra(android.provider.AlarmClock.EXTRA_SKIP_UI, true);
        JSONArray repeat = event.optJSONArray("repeat_weekdays");
        if (repeat != null && repeat.length() > 0) {
            java.util.ArrayList<Integer> days = new java.util.ArrayList<>();
            for (int i = 0; i < repeat.length(); i++) {
                int weekday = repeat.optInt(i, -1); // 0 = Monday .. 6 = Sunday
                if (weekday < 0 || weekday > 6) continue;
                int calendarDay = ((weekday + 1) % 7) + 1; // Calendar.MONDAY=2 .. SUNDAY=1
                if (!days.contains(calendarDay)) days.add(calendarDay);
            }
            if (!days.isEmpty()) intent.putExtra(android.provider.AlarmClock.EXTRA_DAYS, days);
        }
        intent.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            getContext().startActivity(intent);
            android.widget.Toast.makeText(getContext(),
                    "已设为系统闹钟 " + String.format(java.util.Locale.ROOT, "%02d:%02d", when.getHour(), when.getMinute()),
                    android.widget.Toast.LENGTH_SHORT).show();
        } catch (android.content.ActivityNotFoundException | SecurityException error) {
            // Some ROMs only accept the clock app's own intent; try without skipping the UI.
            intent.removeExtra(android.provider.AlarmClock.EXTRA_SKIP_UI);
            try {
                getContext().startActivity(intent);
            } catch (android.content.ActivityNotFoundException | SecurityException ignored) {
                android.widget.Toast.makeText(getContext(), "未找到系统时钟应用", android.widget.Toast.LENGTH_SHORT).show();
            }
        }
    }

    private void addLink(String title, String url) {
        if (!isWebUrl(url)) return;
        android.net.Uri link = android.net.Uri.parse(url);
        button(title, NativeButtons.Role.TEXT).setOnClickListener(view -> {
            try {getContext().startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW, link));}
            catch (android.content.ActivityNotFoundException ignored) {
                android.widget.Toast.makeText(getContext(), "无法打开链接", android.widget.Toast.LENGTH_SHORT).show();
            }
        });
    }

    private boolean isWebUrl(String url) {
        android.net.Uri link = android.net.Uri.parse(url);
        return ("https".equalsIgnoreCase(link.getScheme()) || "http".equalsIgnoreCase(link.getScheme()))
                && link.getHost() != null && link.getUserInfo() == null;
    }

    private void chooseDeadline() {
        ZonedDateTime initial = ZonedDateTime.now(ZONE).plusHours(1);
        NativeDateTimePicker.show(getContext(), "新结束时间", initial, true, deadline -> {
            if (!deadline.isAfter(ZonedDateTime.now(ZONE))) {
                android.widget.Toast.makeText(getContext(), "新结束时间必须晚于当前时间", android.widget.Toast.LENGTH_SHORT).show();
            } else actions.resolve(eventId, "defer", deadline);
        });
    }

    private void confirm(String title, Runnable action) {
        new android.app.AlertDialog.Builder(getContext()).setTitle(title).setNegativeButton("取消", null)
                .setPositiveButton("确认", (dialog, button) -> action.run()).show();
    }
}
