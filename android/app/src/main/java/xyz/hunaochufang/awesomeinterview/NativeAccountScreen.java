package xyz.hunaochufang.awesomeinterview;

import android.app.Activity;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.LocalTime;
import java.util.function.Consumer;

/** Full-page "My" surface: profile, switches, sync, account and version. */
final class NativeAccountScreen {
    interface Actions {
        void saveProfile(String nickname, String start, String end, Consumer<JSONObject> saved,
                         Consumer<String> failed);
        void syncNow();
        void pendingChanges();
        void clearCache();
        void openModels();
        void login();
        void logout();
        void calendarOptions(boolean showCompleted);
        void openIdeas();
        void weekTodos();
        void interviews();
        void deviceStatus();
        void admin();
        void reminderChanged(boolean enabled);
        void notificationPermission();
        void dailyStats(Consumer<JSONObject> loaded, Consumer<String> failed);
    }

    private static final int INK = Color.rgb(18, 33, 64);
    private static final int MUTED = Color.rgb(92, 108, 122);
    private static final int TEAL = Color.rgb(0, 122, 127);
    private static final int LINE = Color.rgb(226, 235, 238);
    private static final int PAGE = Color.rgb(245, 250, 250);

    private final Activity activity;
    private final Actions actions;
    private final ScrollView root;
    private final LinearLayout body;
    private NativeAppUpdate update;
    private View versionBadge;
    private View checkUpdateBadge;
    private TextView updateStatus;
    private View updateNotesPanel;
    private TextView updateNotes;
    private TextView updateBytes;
    private android.widget.ProgressBar updateProgress;
    private Button checkUpdate;
    private Button installUpdate;
    private TextView calendarOptionValue;
    private TextView widgetValue;
    private TextView syncPendingValue;
    private TextView calendarSyncValue;
    private TextView baguSyncValue;
    private LinearLayout statsContainer;
    private int statsGeneration;
    private boolean statsLoading;

    NativeAccountScreen(Activity activity, Actions actions) {
        this.activity = activity;
        this.actions = actions;
        root = new ScrollView(activity);
        root.setFillViewport(true);
        root.setBackgroundColor(PAGE);
        body = new LinearLayout(activity);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(18), dp(16), dp(18), dp(96));
        root.addView(body, new ScrollView.LayoutParams(-1, -2));
    }

    View view() {
        return root;
    }

    void show(JSONObject snapshot, boolean loggedIn) {
        statsGeneration++;
        statsLoading = false;
        body.removeAllViews();
        addTitle("我的", "账号、提醒与同步设置");

        JSONObject profile = snapshot == null ? null : snapshot.optJSONObject("profile");
        String email = value(profile, "email");
        String nickname = value(profile, "display_name");
        String start = value(profile, "workday_start");
        if (start.isEmpty()) start = "08:00";
        String end = value(profile, "workday_end");
        if (end.isEmpty()) end = "18:00";

        for (String section : NativeAccountSections.order(loggedIn)) {
            switch (section) {
                case NativeAccountSections.ACCOUNT:
                    addAccountGroup(snapshot);
                    break;
                case NativeAccountSections.STATS:
                    addStatsGroup(loggedIn);
                    break;
                case NativeAccountSections.PROFILE:
                    addProfileGroup(email, nickname, start, end);
                    break;
                case NativeAccountSections.INTERVIEW:
                    addInterviewGroup();
                    break;
                case NativeAccountSections.REMINDER:
                    addReminderGroup();
                    break;
                case NativeAccountSections.MODEL:
                    addModelGroup(value(snapshot, "user_id"));
                    break;
                case NativeAccountSections.ENTRY:
                    addEntryGroup(snapshot);
                    break;
                case NativeAccountSections.SYNC:
                    addSyncGroup(snapshot);
                    break;
                case NativeAccountSections.VERSION:
                    addVersionGroup();
                    break;
                case NativeAccountSections.SIGNOUT:
                    addSignOutGroup();
                    break;
                default:
                    break;
            }
        }
    }

    // ---- groups -------------------------------------------------------------

    /** Signed-out prompt: explains the read-only cache and offers the login button. */
    private void addAccountGroup(JSONObject snapshot) {
        LinearLayout account = group("账号");
        addCaption(account, snapshot == null
                ? "尚未登录。登录后可以同步日程、待办与面经。"
                : "登录已过期，当前为本机只读缓存。保存修改前需要重新登录；重新登录后未保存的表单草稿仍会保留，可再次确认保存。");
        Button login = NativeButtons.make(activity, "登录", NativeButtons.Role.PRIMARY);
        login.setOnClickListener(v -> actions.login());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(48));
        params.setMargins(dp(16), dp(4), dp(16), dp(14));
        account.addView(login, params);
        body.addView(account);
    }

    private void addProfileGroup(String email, String nickname, String start, String end) {
        LinearLayout card = group("个人资料");
        addCaption(card, email.isEmpty() ? "当前账号" : email);
        LinearLayout fields = new LinearLayout(activity);
        fields.setOrientation(LinearLayout.VERTICAL);
        fields.setPadding(dp(16), 0, dp(16), dp(14));
        addFieldLabel(fields, "昵称");
        EditText name = input(nickname, "昵称");
        fields.addView(name, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout times = new LinearLayout(activity);
        times.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout startColumn = new LinearLayout(activity);
        startColumn.setOrientation(LinearLayout.VERTICAL);
        addFieldLabel(startColumn, "上班时间");
        EditText workStart = input(start, "HH:mm");
        startColumn.addView(workStart, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout endColumn = new LinearLayout(activity);
        endColumn.setOrientation(LinearLayout.VERTICAL);
        addFieldLabel(endColumn, "下班时间");
        EditText workEnd = input(end, "HH:mm");
        endColumn.addView(workEnd, new LinearLayout.LayoutParams(-1, -2));
        times.addView(startColumn, new LinearLayout.LayoutParams(0, -2, 1));
        LinearLayout.LayoutParams endParams = new LinearLayout.LayoutParams(0, -2, 1);
        endParams.leftMargin = dp(10);
        times.addView(endColumn, endParams);
        fields.addView(times);
        Button save = NativeButtons.make(activity, "保存设置", NativeButtons.Role.PRIMARY);
        save.setOnClickListener(v -> {
            String from = workStart.getText().toString().trim();
            String until = workEnd.getText().toString().trim();
            try {
                if (!LocalTime.parse(from).isBefore(LocalTime.parse(until))) {
                    workEnd.setError("下班时间必须晚于上班时间");
                    return;
                }
            } catch (java.time.DateTimeException error) {
                workEnd.setError("请用 HH:mm 格式填写");
                return;
            }
            save.setEnabled(false);
            actions.saveProfile(name.getText().toString().trim(), from, until, updated -> {
                save.setEnabled(true);
                Toast.makeText(activity, "设置已保存", Toast.LENGTH_SHORT).show();
            }, error -> {
                save.setEnabled(true);
                Toast.makeText(activity, error == null || error.isEmpty() ? "设置保存失败，请重试" : error,
                        Toast.LENGTH_SHORT).show();
            });
        });
        LinearLayout.LayoutParams saveParams = new LinearLayout.LayoutParams(-1, dp(48));
        saveParams.topMargin = dp(14);
        fields.addView(save, saveParams);
        card.addView(fields);
        body.addView(card);
    }

    private void addReminderGroup() {
        LinearLayout card = group("提醒");
        boolean enabled = ReminderScheduler.enabled(activity);
        addSwitchRow(card, "日程提醒", "到点用系统通知提醒；关闭后不再安排本机提醒。", enabled,
                checked -> actions.reminderChanged(checked));
        addDivider(card);
        boolean granted = android.os.Build.VERSION.SDK_INT < 33
                || activity.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                == android.content.pm.PackageManager.PERMISSION_GRANTED;
        addLinkRow(card, "通知权限", "系统允许通知后，提醒才能显示在锁屏与通知栏。",
                granted ? "已允许" : "未允许", actions::notificationPermission);
        body.addView(card);
    }

    private void addModelGroup(String owner) {
        LinearLayout card = group("模型与解析");
        addSwitchRow(card, "云端语音识别", "关闭后只用本机 Zipformer 转写。开启时共享 Key 经应用服务器转发。",
                NativeGlmSettings.usesCloudAsr(activity), checked -> NativeGlmSettings.setUsesCloudAsr(activity, checked));
        addDivider(card);
        addSwitchRow(card, "云端 GLM 解析", "关闭时走设备端规则，断网也可解析；开启后才请求共享或个人 GLM。",
                NativeGlmSettings.usesCloudParser(activity),
                checked -> NativeGlmSettings.setUsesCloudParser(activity, checked));
        addDivider(card);
        final TextView[] personalState = new TextView[1];
        personalState[0] = addLinkRow(card, "个人 GLM Key",
                "语音与文字解析共用；Key 只加密保存在本机。语音直连失败后冷却 30 分钟，更新 Key 可立即重试。",
                personalKeyState(owner), () -> NativeGlmSettings.show(activity, owner, () -> {
                    TextView state = personalState[0];
                    if (state == null) return;
                    state.setText(personalKeyState(owner));
                }));
        addDivider(card);
        addLinkRow(card, "简历助手模型", "与网页版共用同一份配置。", "管理", actions::openModels);
        body.addView(card);
    }

    private void addInterviewGroup() {
        LinearLayout card = group("面试");
        addLinkRow(card, "我的面试", "本机保存的面试记录与简历，按日期查看。", "", actions::interviews);
        body.addView(card);
    }

    // ---- daily statistics ---------------------------------------------------

    /** Daily completion trend for the last 30 days, drawn by {@link NativeStatsChart}. */
    private void addStatsGroup(boolean loggedIn) {
        LinearLayout card = group("统计看板");
        addCaption(card, "最近 30 天每日完成、未完成、过期未完成与新建数量，按 Asia/Shanghai 统计；需要联网读取。");
        statsContainer = new LinearLayout(activity);
        statsContainer.setOrientation(LinearLayout.VERTICAL);
        statsContainer.setPadding(dp(16), 0, dp(16), dp(4));
        card.addView(statsContainer, new LinearLayout.LayoutParams(-1, -2));
        if (loggedIn) {
            addDivider(card);
            addLinkRow(card, "刷新统计", "重新读取最近 30 天的每日统计。", "", this::loadStats);
        } else {
            renderStatsMessage("登录后查看最近 30 天的完成与未完成趋势。");
        }
        body.addView(card);
        if (loggedIn) loadStats();
    }

    private void loadStats() {
        if (statsContainer == null || statsLoading) return;
        statsLoading = true;
        final int generation = ++statsGeneration;
        renderStatsLoading();
        actions.dailyStats(data -> {
            if (generation != statsGeneration) return;
            statsLoading = false;
            renderStats(data);
        }, error -> {
            if (generation != statsGeneration) return;
            statsLoading = false;
            renderStatsError(error);
        });
    }

    private void renderStatsLoading() {
        if (statsContainer == null) return;
        statsContainer.removeAllViews();
        LinearLayout row = new LinearLayout(activity);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(8), 0, dp(10));
        android.widget.ProgressBar progress = new android.widget.ProgressBar(activity);
        progress.setIndeterminate(true);
        row.addView(progress, new LinearLayout.LayoutParams(dp(22), dp(22)));
        TextView label = new TextView(activity);
        label.setText("正在加载统计…");
        label.setTextColor(MUTED);
        label.setTextSize(13);
        LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(-2, -2);
        labelParams.leftMargin = dp(10);
        row.addView(label, labelParams);
        row.setContentDescription("正在加载统计");
        statsContainer.addView(row);
    }

    private void renderStats(JSONObject response) {
        if (statsContainer == null) return;
        NativeStats.Daily daily = NativeStats.parse(response);
        statsContainer.removeAllViews();
        NativeStatsChart chart = new NativeStatsChart(activity);
        chart.setData(daily);
        statsContainer.addView(chart, new LinearLayout.LayoutParams(-1, -2));
        TextView summary = new TextView(activity);
        summary.setText(NativeStats.summary(daily));
        summary.setTextColor(INK);
        summary.setTextSize(13);
        summary.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        summary.setPadding(0, dp(6), 0, 0);
        statsContainer.addView(summary);
        TextView range = new TextView(activity);
        range.setText(NativeStats.rangeLabel(daily));
        range.setTextColor(MUTED);
        range.setTextSize(12);
        range.setPadding(0, dp(2), 0, dp(8));
        statsContainer.addView(range);
    }

    private void renderStatsError(String error) {
        if (statsContainer == null) return;
        statsContainer.removeAllViews();
        String message = error == null || error.trim().isEmpty() ? "暂时无法加载统计，请重试" : error.trim();
        TextView label = new TextView(activity);
        label.setText("统计加载失败：" + message);
        label.setTextColor(Color.rgb(180, 60, 40));
        label.setTextSize(13);
        label.setLineSpacing(dp(2), 1);
        label.setPadding(0, dp(8), 0, dp(4));
        statsContainer.addView(label);
        Button retry = NativeButtons.make(activity, "重试", NativeButtons.Role.OUTLINED);
        retry.setOnClickListener(view -> loadStats());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(44));
        params.setMargins(0, dp(4), 0, dp(8));
        statsContainer.addView(retry, params);
    }

    private void renderStatsMessage(String message) {
        if (statsContainer == null) return;
        statsContainer.removeAllViews();
        TextView label = new TextView(activity);
        label.setText(message);
        label.setTextColor(MUTED);
        label.setTextSize(13);
        label.setLineSpacing(dp(2), 1);
        label.setPadding(0, dp(6), 0, dp(10));
        statsContainer.addView(label);
    }

    private void addEntryGroup(JSONObject snapshot) {
        LinearLayout card = group("日历与入口");
        calendarOptionValue = addLinkRow(card, "日历选项",
                "显示或隐藏已完成日程，查看待安排。",
                NativeDashboard.showsCompleted(activity) ? "显示已完成" : "隐藏已完成",
                () -> showCalendarOptions(snapshot));
        addDivider(card);
        addLinkRow(card, "本周待办", "查看本周待办与当天日程。", "", actions::weekTodos);
        addDivider(card);
        widgetValue = addLinkRow(card, "桌面组件", "在手机桌面添加「日程一览」，并设置显示方式。",
                widgetStatus(), this::showWidgetOptions);
        if (snapshot != null && snapshot.optBoolean("is_admin")) {
            addDivider(card);
            addLinkRow(card, "管理员看板", "查看全部账号的日程与语音指标。", "", actions::admin);
        }
        body.addView(card);
    }

    // ---- sheets -------------------------------------------------------------

    /** Calendar display choices live in a bottom sheet with switches, not a list dialog. */
    private void showCalendarOptions(JSONObject snapshot) {
        long pending = pendingIdeas(snapshot);
        NativeScheduleUi.sheet(activity, "日历选项", (dialog, body) -> {
            LinearLayout card = NativeScheduleUi.card(activity, body);
            card.addView(NativeScheduleUi.switchRow(activity, "显示已完成日程",
                    "关闭后日历与当天日程只显示未完成的安排。",
                    NativeDashboard.showsCompleted(activity), checked -> {
                        NativeDashboard.setShowsCompleted(activity, checked);
                        actions.calendarOptions(checked);
                        if (calendarOptionValue != null)
                            calendarOptionValue.setText(checked ? "显示已完成" : "隐藏已完成");
                    }));
            NativeScheduleUi.divider(activity, card);
            addLinkRow(card, "待安排", "从快速记录里攒下、还没定时间的事项。",
                    pending == 0 ? "" : pending + " 项", () -> {
                        dialog.dismiss();
                        actions.openIdeas();
                    });
        });
    }

    /** In-app widget configuration, so a launcher that cannot pin widgets is not a dead end. */
    private void showWidgetOptions() {
        boolean[] state = {AgendaWidgetConfig.todo(activity), AgendaWidgetConfig.titles(activity)};
        NativeScheduleUi.sheet(activity, "桌面组件", (dialog, body) -> {
            TextView intro = addCaption(body, "组件显示今天的日程或待办，高度决定内容多少。");
            intro.setPadding(dp(4), dp(2), dp(4), dp(6));

            LinearLayout card = NativeScheduleUi.card(activity, body);
            card.addView(NativeScheduleUi.switchRow(activity, "待办清单模式",
                    "开启后中等高度默认显示待办，关闭时显示日程表。", state[0], checked -> {
                        state[0] = checked;
                        AgendaWidgetConfig.save(activity, state[0], state[1]);
                        refreshWidgetStatus();
                    }));
            NativeScheduleUi.divider(activity, card);
            card.addView(NativeScheduleUi.switchRow(activity, "显示日程标题",
                    "关闭时桌面上只显示「日程」「待办」，适合公开场合。", state[1], checked -> {
                        state[1] = checked;
                        AgendaWidgetConfig.save(activity, state[0], state[1]);
                        refreshWidgetStatus();
                    }));

            TextView status = addCaption(body, widgetStatus());
            status.setPadding(dp(4), dp(8), dp(4), dp(2));

            Button pin = NativeButtons.make(activity, "添加到桌面", NativeButtons.Role.PRIMARY);
            LinearLayout.LayoutParams pinSlot = new LinearLayout.LayoutParams(-1, dp(48));
            pinSlot.setMargins(0, dp(6), 0, dp(6));
            body.addView(pin, pinSlot);

            // Several Chinese launchers accept the pin request without placing anything, so the
            // manual steps stay visible instead of appearing only after a failure.
            TextView manual = addCaption(body, "手动添加：长按桌面空白处 → 小组件 → 找到「日程一览」→ 拖到桌面。");
            manual.setPadding(dp(4), dp(2), dp(4), dp(4));
            TextView fallback = addCaption(body, activity.getString(R.string.widget_pin_unavailable));
            fallback.setPadding(dp(4), dp(0), dp(4), dp(10));
            pin.setOnClickListener(view -> {
                status.setText(LauncherEntries.pinAgenda(activity)
                        ? "已请求系统添加组件；如果没有出现，请按下面的步骤手动添加。"
                        : "这个桌面不支持应用内添加，请按下面的步骤手动添加。");
                refreshWidgetStatus();
            });
            dialog.setOnDismissListener(ignored -> refreshWidgetStatus());
        });
    }

    private String widgetStatus() {
        int count = AgendaWidgetConfig.ids(activity).length;
        if (count == 0) return "未添加";
        return "已添加 " + count + " 个";
    }

    private void refreshWidgetStatus() {
        if (widgetValue == null) return;
        widgetValue.setText(widgetStatus());
    }

    private long pendingIdeas(JSONObject snapshot) {
        JSONArray ideas = snapshot == null ? null : snapshot.optJSONArray("ideas");
        long count = 0;
        for (int i = 0; ideas != null && i < ideas.length(); i++) {
            JSONObject item = ideas.optJSONObject(i);
            if (item == null) continue;
            if (!item.isNull("arranged_event_id")) continue;
            if ("abandoned".equals(item.optString("status"))) continue;
            count++;
        }
        return count;
    }

    private void addSyncGroup(JSONObject snapshot) {
        LinearLayout card = group("同步");
        SyncStatus.Summary summary = syncSummary(snapshot);
        if (BuildConfig.DEBUG) android.util.Log.i("SyncPanel", "snapshot=" + (snapshot != null)
                + " calendar=" + summary.calendar().value() + " bagu=" + summary.bagu().value()
                + " summary=" + summary.value());
        addLinkRow(card, "立即同步",
                "后台任务由系统调度，可能延迟或合并；打开应用或点此可立即同步补传。", "", actions::syncNow);
        addDivider(card);
        syncPendingValue = addLinkRow(card, "待同步修改",
                "查看日程/待办与八股收藏中尚未推送或失败的操作。", summary.value(), actions::pendingChanges);
        addDivider(card);
        calendarSyncValue = addStatusRow(card, "日程与待办",
                "快速记录、编辑日程与待办产生的本机队列。", summary.calendar().value());
        addDivider(card);
        baguSyncValue = addStatusRow(card, "八股收藏",
                "收藏题卡产生的独立队列，与日程分开计数。", summary.bagu().value());
        addDivider(card);
        addLinkRow(card, "本机与同步", "最近同步时间、通知与精确提醒状态。", "", actions::deviceStatus);
        addDivider(card);
        addLinkRow(card, "清空本机缓存", "清除本机日历、面经、八股与简历，不会退出登录。", "", actions::clearCache);
        body.addView(card);
    }

    /** Re-read the outbox and bagu queue after a sync without rebuilding the whole page. */
    void refreshSync(JSONObject snapshot) {
        if (syncPendingValue == null) return;
        SyncStatus.Summary summary = syncSummary(snapshot);
        updateSyncValue(syncPendingValue, "待同步修改", summary.value());
        updateSyncValue(calendarSyncValue, "日程与待办", summary.calendar().value());
        updateSyncValue(baguSyncValue, "八股收藏", summary.bagu().value());
    }

    private void updateSyncValue(TextView value, String title, String text) {
        if (value == null) return;
        if (!text.contentEquals(value.getText())) value.setText(text);
        if (value.getParent() instanceof View row) row.setContentDescription(title + "，" + text);
    }

    private SyncStatus.Summary syncSummary(JSONObject snapshot) {
        String owner = snapshot == null ? "" : value(snapshot, "user_id");
        if (owner.isEmpty()) owner = OfflineStore.prefs(activity).getString("user_id", "");
        boolean ownerKnown = !owner.isEmpty();
        int baguPending = ownerKnown ? NativeBaguStore.pendingCount(activity, owner) : 0;
        boolean baguFailed = ownerKnown && OfflineStore.syncFlag(activity, SyncStatus.baguFailedKey(owner));
        boolean calendarConfirmed = ownerKnown && OfflineStore.syncFlag(activity, SyncStatus.calendarConfirmedKey(owner));
        boolean baguConfirmed = ownerKnown && OfflineStore.syncFlag(activity, SyncStatus.baguConfirmedKey(owner));
        JSONArray outbox = snapshot == null ? null : snapshot.optJSONArray("outbox");
        return SyncStatus.summarize(snapshot != null, outbox, ownerKnown, baguPending, baguFailed,
                calendarConfirmed, baguConfirmed);
    }

    private String personalKeyState(String owner) {
        if (!OfflineStore.hasPersonalGlmKey(activity, owner)) return "未配置";
        return NativeGlmSettings.personalAsrCooling(activity, owner) ? "冷却中" : "已配置";
    }

    private void addSignOutGroup() {
        LinearLayout card = group("账号");
        TextView caption = addCaption(card, "退出会清除本机缓存与尚未同步的日程、收藏修改，保留已记住的账号密码。");
        caption.setPadding(dp(16), dp(10), dp(16), dp(4));
        Button logout = NativeButtons.make(activity, "退出登录", NativeButtons.Role.DANGER);
        logout.setOnClickListener(view -> actions.logout());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(48));
        params.setMargins(dp(16), dp(6), dp(16), dp(14));
        card.addView(logout, params);
        body.addView(card);
    }

    private void addVersionGroup() {
        LinearLayout versionCard = group("关于");
        LinearLayout version = row(false);
        TextView label = rowTitle("版本");
        version.addView(label, new LinearLayout.LayoutParams(0, -2, 1));
        versionBadge = updateBadge(activity);
        LinearLayout.LayoutParams dot = new LinearLayout.LayoutParams(dp(8), dp(8));
        dot.setMarginStart(dp(8));
        dot.setMarginEnd(dp(10));
        version.addView(versionBadge, dot);
        TextView number = rowValue(BuildConfig.VERSION_NAME);
        version.addView(number);
        versionCard.addView(version);
        addDivider(versionCard);

        LinearLayout build = row(false);
        build.addView(rowTitle("版本号"), new LinearLayout.LayoutParams(0, -2, 1));
        build.addView(rowValue(BuildConfig.VERSION_CODE + ""));
        versionCard.addView(build);

        updateStatus = addCaption(versionCard, "");
        updateStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);

        LinearLayout notes = new LinearLayout(activity);
        notes.setOrientation(LinearLayout.VERTICAL);
        notes.setPadding(dp(12), dp(8), dp(12), dp(6));
        notes.setBackground(round(0xfff0f7f7, 10, Color.TRANSPARENT));
        addLabel(notes, "本版更新内容");
        updateNotes = addCaption(notes, "");
        updateNotes.setTextSize(13);
        updateNotes.setLineSpacing(dp(2), 1);
        LinearLayout.LayoutParams notesSlot = new LinearLayout.LayoutParams(-1, -2);
        notesSlot.setMargins(dp(16), dp(4), dp(16), dp(10));
        versionCard.addView(notes, notesSlot);
        updateNotesPanel = notes;

        updateProgress = new android.widget.ProgressBar(activity, null, android.R.attr.progressBarStyleHorizontal);
        updateProgress.setMax(100);
        updateProgress.setProgressTintList(ColorStateList.valueOf(TEAL));
        updateProgress.setProgressBackgroundTintList(ColorStateList.valueOf(0xffdce9ec));
        updateProgress.setContentDescription("安装包下载进度");
        LinearLayout.LayoutParams progressParams = new LinearLayout.LayoutParams(-1, dp(10));
        progressParams.setMargins(dp(16), dp(4), dp(16), 0);
        versionCard.addView(updateProgress, progressParams);
        updateBytes = addCaption(versionCard, "");

        checkUpdate = NativeButtons.make(activity, "检查更新", NativeButtons.Role.OUTLINED);
        checkUpdate.setOnClickListener(view -> { if (update != null) update.check(true); });
        FrameLayoutRow checkRow = new FrameLayoutRow();
        checkRow.add(checkUpdate);
        checkUpdateBadge = updateBadge(activity);
        checkRow.addBadge(checkUpdateBadge);
        LinearLayout.LayoutParams checkParams = new LinearLayout.LayoutParams(-1, dp(48));
        checkParams.setMargins(dp(16), dp(6), dp(16), dp(6));
        versionCard.addView(checkRow.view(), checkParams);

        installUpdate = NativeButtons.make(activity, "下载并安装", NativeButtons.Role.PRIMARY);
        installUpdate.setOnClickListener(view -> { if (update != null) update.install(); });
        LinearLayout.LayoutParams install = new LinearLayout.LayoutParams(-1, dp(48));
        install.setMargins(dp(16), 0, dp(16), dp(14));
        versionCard.addView(installUpdate, install);
        renderUpdate(update);
        body.addView(versionCard);
    }

    // ---- rows ---------------------------------------------------------------

    private void addSwitchRow(LinearLayout card, String title, String caption, boolean checked,
                              java.util.function.Consumer<Boolean> changed) {
        card.addView(NativeScheduleUi.switchRow(activity, title, caption, checked, changed));
    }

    private TextView addLinkRow(LinearLayout card, String title, String caption, String value, Runnable action) {
        LinearLayout row = row();
        LinearLayout words = new LinearLayout(activity);
        words.setOrientation(LinearLayout.VERTICAL);
        TextView label = new TextView(activity);
        label.setText(title);
        label.setTextColor(INK);
        label.setTextSize(16);
        label.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        words.addView(label);
        if (caption != null && !caption.isEmpty()) {
            TextView hint = new TextView(activity);
            hint.setText(caption);
            hint.setTextColor(MUTED);
            hint.setTextSize(12);
            hint.setLineSpacing(dp(2), 1);
            hint.setPadding(0, dp(3), 0, 0);
            words.addView(hint);
        }
        row.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        TextView state = null;
        if (value != null && !value.isEmpty()) {
            state = new TextView(activity);
            state.setText(value);
            state.setTextColor(MUTED);
            state.setTextSize(13);
            state.setMaxLines(1);
            state.setEllipsize(android.text.TextUtils.TruncateAt.END);
            LinearLayout.LayoutParams stateParams = new LinearLayout.LayoutParams(-2, -2);
            stateParams.leftMargin = dp(10);
            row.addView(state, stateParams);
        }
        TextView arrow = new TextView(activity);
        arrow.setText("›");
        arrow.setTextSize(20);
        arrow.setTextColor(Color.rgb(160, 174, 184));
        LinearLayout.LayoutParams arrowParams = new LinearLayout.LayoutParams(-2, -2);
        arrowParams.leftMargin = dp(6);
        row.addView(arrow, arrowParams);
        row.setContentDescription(title + (value == null || value.isEmpty() ? "" : "，" + value));
        row.setOnClickListener(view -> action.run());
        card.addView(row);
        return state;
    }

    /** A read-only status row: state on the right, explanation on the left, no arrow. */
    private TextView addStatusRow(LinearLayout card, String title, String caption, String value) {
        LinearLayout row = row(false);
        LinearLayout words = new LinearLayout(activity);
        words.setOrientation(LinearLayout.VERTICAL);
        TextView label = new TextView(activity);
        label.setText(title);
        label.setTextColor(INK);
        label.setTextSize(16);
        label.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        words.addView(label);
        if (caption != null && !caption.isEmpty()) {
            TextView hint = new TextView(activity);
            hint.setText(caption);
            hint.setTextColor(MUTED);
            hint.setTextSize(12);
            hint.setLineSpacing(dp(2), 1);
            hint.setPadding(0, dp(3), 0, 0);
            words.addView(hint);
        }
        row.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        TextView state = new TextView(activity);
        state.setText(value);
        state.setTextColor(MUTED);
        state.setTextSize(13);
        state.setMaxLines(2);
        state.setGravity(Gravity.END);
        state.setEllipsize(android.text.TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams stateParams = new LinearLayout.LayoutParams(-2, -2);
        stateParams.leftMargin = dp(10);
        row.addView(state, stateParams);
        row.setContentDescription(title + "，" + value);
        card.addView(row);
        return state;
    }

    private LinearLayout row() {
        return row(true);
    }

    private LinearLayout row(boolean clickable) {
        LinearLayout row = new LinearLayout(activity);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(16), dp(12), dp(14), dp(12));
        row.setMinimumHeight(dp(58));
        row.setClickable(clickable);
        row.setFocusable(clickable);
        if (clickable) row.setBackground(new RippleDrawable(ColorStateList.valueOf(0x1A007A7F),
                round(Color.TRANSPARENT, 0, Color.TRANSPARENT), null));
        return row;
    }

    private TextView rowTitle(String title) {
        TextView label = new TextView(activity);
        label.setText(title);
        label.setTextColor(INK);
        label.setTextSize(16);
        label.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return label;
    }

    private TextView rowValue(String value) {
        TextView state = new TextView(activity);
        state.setText(value);
        state.setTextColor(MUTED);
        state.setTextSize(13);
        state.setMaxLines(1);
        state.setEllipsize(android.text.TextUtils.TruncateAt.END);
        return state;
    }

    private void addDivider(LinearLayout card) {
        View divider = new View(activity);
        divider.setBackgroundColor(LINE);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(1));
        params.leftMargin = dp(16);
        card.addView(divider, params);
    }

    private LinearLayout group(String title) {
        TextView heading = new TextView(activity);
        heading.setText(title);
        heading.setTextColor(MUTED);
        heading.setTextSize(13);
        heading.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        heading.setPadding(dp(4), dp(18), 0, dp(8));
        body.addView(heading);
        LinearLayout card = new LinearLayout(activity);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(round(Color.WHITE, 16, LINE));
        card.setClipToOutline(true);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(2);
        card.setLayoutParams(params);
        return card;
    }

    // ---- update -------------------------------------------------------------

    void renderUpdate(NativeAppUpdate updater) {
        update = updater;
        if (versionBadge == null) return;
        boolean available = update != null && update.available();
        String status = update == null ? "" : update.status();
        int badgeVisibility = available ? View.VISIBLE : View.GONE;
        versionBadge.setVisibility(badgeVisibility);
        checkUpdateBadge.setVisibility(badgeVisibility);
        checkUpdate.setContentDescription(available ? "检查更新，有新版本" : "检查更新");
        if (!status.contentEquals(updateStatus.getText())) updateStatus.setText(status);
        updateStatus.setVisibility(status.isEmpty() ? View.GONE : View.VISIBLE);
        String notes = available ? update.releaseNotes() : "";
        if (!notes.contentEquals(updateNotes.getText())) updateNotes.setText(notes);
        updateNotesPanel.setVisibility(notes.isEmpty() ? View.GONE : View.VISIBLE);
        NativeAppUpdate.DownloadProgress progress = update == null ? null : update.progress();
        updateProgress.setVisibility(progress == null ? View.GONE : View.VISIBLE);
        updateBytes.setVisibility(progress == null ? View.GONE : View.VISIBLE);
        if (progress != null) {
            updateProgress.setProgress(progress.percent());
            updateBytes.setText(String.format(java.util.Locale.ROOT, "%d%% · %.1f / %.1f MB", progress.percent(),
                    progress.received() / 1_000_000.0, progress.total() / 1_000_000.0));
        }
        checkUpdate.setEnabled(update != null && !update.busy());
        installUpdate.setVisibility(available ? View.VISIBLE : View.GONE);
        installUpdate.setEnabled(available && !update.busy());
        String action = available && update.readyToInstall() ? "安装更新"
                : progress != null && !update.busy() ? "继续下载" : "下载并安装";
        if (!action.contentEquals(installUpdate.getText())) installUpdate.setText(action);
    }

    static View updateBadge(Activity activity) {
        View badge = new View(activity);
        GradientDrawable circle = new GradientDrawable();
        circle.setShape(GradientDrawable.OVAL);
        circle.setColor(Color.rgb(206, 38, 59));
        badge.setBackground(circle);
        badge.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        badge.setVisibility(View.GONE);
        return badge;
    }

    // ---- helpers ------------------------------------------------------------

    private void addTitle(String title, String subtitle) {
        TextView heading = new TextView(activity);
        heading.setText(title);
        heading.setTextColor(INK);
        heading.setTextSize(26);
        heading.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        body.addView(heading);
        TextView caption = new TextView(activity);
        caption.setText(subtitle);
        caption.setTextColor(MUTED);
        caption.setTextSize(13);
        caption.setPadding(0, dp(4), 0, dp(2));
        body.addView(caption);
    }

    private void addFieldLabel(LinearLayout parent, String label) {
        TextView view = new TextView(activity);
        view.setText(label);
        view.setTextColor(Color.rgb(37, 55, 77));
        view.setTextSize(13);
        view.setPadding(0, dp(10), 0, dp(4));
        parent.addView(view);
    }

    private EditText input(String value, String hint) {
        EditText input = new EditText(activity);
        input.setSingleLine(true);
        input.setHint(hint);
        input.setText(value);
        input.setTextSize(15);
        input.setInputType(InputType.TYPE_CLASS_TEXT);
        input.setBackground(round(Color.rgb(249, 252, 252), 12, Color.rgb(220, 232, 235)));
        input.setPadding(dp(12), dp(8), dp(12), dp(8));
        return input;
    }

    private void addLabel(LinearLayout parent, String value) {
        TextView label = new TextView(activity);
        label.setText(value);
        label.setTextColor(INK);
        label.setTextSize(14);
        label.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        label.setPadding(0, dp(2), 0, dp(4));
        parent.addView(label);
    }

    private TextView addCaption(LinearLayout parent, String value) {
        TextView caption = new TextView(activity);
        caption.setText(value);
        caption.setTextColor(MUTED);
        caption.setTextSize(12);
        caption.setLineSpacing(dp(2), 1);
        caption.setPadding(dp(16), dp(6), dp(16), dp(8));
        parent.addView(caption);
        return caption;
    }

    private GradientDrawable round(int color, int radius, int stroke) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(radius));
        if (stroke != Color.TRANSPARENT) shape.setStroke(dp(1), stroke);
        return shape;
    }

    private int dp(float value) {
        return (int) (value * activity.getResources().getDisplayMetrics().density + .5f);
    }

    private static String value(JSONObject object, String key) {
        if (object == null) return "";
        String result = object.optString(key, "").trim();
        return "null".equals(result) ? "" : result;
    }

    /** Small helper so the update row can hold a button and its badge. */
    private final class FrameLayoutRow {
        private final android.widget.FrameLayout layout = new android.widget.FrameLayout(activity);

        void add(View view) {
            layout.addView(view, new android.widget.FrameLayout.LayoutParams(-1, -1));
        }

        void addBadge(View badge) {
            android.widget.FrameLayout.LayoutParams params = new android.widget.FrameLayout.LayoutParams(
                    dp(8), dp(8), Gravity.END | Gravity.CENTER_VERTICAL);
            params.setMarginEnd(dp(16));
            layout.addView(badge, params);
        }

        View view() {
            return layout;
        }
    }
}
