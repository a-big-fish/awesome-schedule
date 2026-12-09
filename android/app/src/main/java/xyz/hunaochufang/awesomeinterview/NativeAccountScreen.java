package xyz.hunaochufang.awesomeinterview;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.LocalTime;
import java.util.function.Consumer;

/** Full-page "My" surface: profile, sync, model settings, account and version. */
final class NativeAccountScreen {
    interface Actions {
        void saveProfile(String nickname, String start, String end, Consumer<JSONObject> saved);
        void syncNow();
        void pendingChanges();
        void clearCache();
        void openModels();
        void addWidget();
        void login();
        void logout();
    }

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

    NativeAccountScreen(Activity activity, Actions actions) {
        this.activity = activity;
        this.actions = actions;
        root = new ScrollView(activity);
        root.setFillViewport(true);
        root.setBackgroundColor(Color.rgb(245, 250, 250));
        body = new LinearLayout(activity);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(20), dp(18), dp(20), dp(96));
        root.addView(body, new ScrollView.LayoutParams(-1, -2));
    }

    View view() {
        return root;
    }

    void show(JSONObject snapshot, boolean loggedIn) {
        body.removeAllViews();
        addTitle("我的", "账号、工作时间与同步设置");
        addWidgetCard();

        if (!loggedIn) {
            LinearLayout card = card();
            addLabel(card, "尚未登录");
            addCaption(card, "登录后可以同步日程、待办与面经。");
            android.widget.Button login = NativeButtons.make(activity, "登录", NativeButtons.Role.PRIMARY);
            login.setOnClickListener(v -> actions.login());
            card.addView(login, new LinearLayout.LayoutParams(-1, dp(48)));
            body.addView(card);
            addVersionCard();
            return;
        }

        JSONObject profile = snapshot == null ? null : snapshot.optJSONObject("profile");
        String email = value(profile, "email");
        String nickname = value(profile, "display_name");
        String start = value(profile, "workday_start");
        if (start.isEmpty()) start = "08:00";
        String end = value(profile, "workday_end");
        if (end.isEmpty()) end = "18:00";

        LinearLayout profileCard = card();
        addLabel(profileCard, "个人资料");
        addCaption(profileCard, email.isEmpty() ? "当前账号" : email);
        addFieldLabel(profileCard, "昵称");
        EditText name = input(nickname, "昵称");
        profileCard.addView(name, new LinearLayout.LayoutParams(-1, -2));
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
        profileCard.addView(times);
        android.widget.Button save = NativeButtons.make(activity, "保存设置", NativeButtons.Role.PRIMARY);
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
            });
        });
        LinearLayout.LayoutParams saveParams = new LinearLayout.LayoutParams(-1, dp(48));
        saveParams.topMargin = dp(14);
        profileCard.addView(save, saveParams);
        body.addView(profileCard);

        addModelAndParseCard(value(snapshot, "user_id"));

        LinearLayout syncCard = card();
        addLabel(syncCard, "同步");
        int pending = snapshot == null || snapshot.optJSONArray("outbox") == null
                ? 0 : snapshot.optJSONArray("outbox").length();
        addCaption(syncCard, "后台任务约每 1 分钟同步（系统可能延迟）" +
                (pending > 0 ? " · " + pending + " 条待同步修改" : " · 全部已同步"));
        LinearLayout syncButtons = new LinearLayout(activity);
        syncButtons.setOrientation(LinearLayout.HORIZONTAL);
        android.widget.Button now = NativeButtons.make(activity, "立即同步", NativeButtons.Role.TONAL);
        now.setOnClickListener(v -> actions.syncNow());
        android.widget.Button pendingButton = NativeButtons.make(activity, "待同步修改", NativeButtons.Role.OUTLINED);
        pendingButton.setOnClickListener(v -> actions.pendingChanges());
        syncButtons.addView(now, new LinearLayout.LayoutParams(0, dp(46), 1));
        LinearLayout.LayoutParams pendingParams = new LinearLayout.LayoutParams(0, dp(46), 1);
        pendingParams.leftMargin = dp(10);
        syncButtons.addView(pendingButton, pendingParams);
        syncCard.addView(syncButtons);
        Button clearCache = NativeButtons.make(activity, "清空本机缓存", NativeButtons.Role.OUTLINED);
        clearCache.setOnClickListener(view -> actions.clearCache());
        LinearLayout.LayoutParams clearParams = new LinearLayout.LayoutParams(-1, dp(46));
        clearParams.topMargin = dp(10);
        syncCard.addView(clearCache, clearParams);
        body.addView(syncCard);

        addVersionCard();

        LinearLayout accountCard = card();
        addLabel(accountCard, "账号");
        android.widget.Button logout = NativeButtons.make(activity, "退出登录", NativeButtons.Role.DANGER);
        logout.setOnClickListener(v -> actions.logout());
        accountCard.addView(logout, new LinearLayout.LayoutParams(-1, dp(48)));
        body.addView(accountCard);
    }

    private void addModelAndParseCard(String owner) {
        LinearLayout settings = card();
        addLabel(settings, "模型与解析");
        addCaption(settings, "简历助手模型与 Web 共用同一份配置。");
        Button models = NativeButtons.make(activity, "管理简历助手模型", NativeButtons.Role.OUTLINED);
        models.setOnClickListener(view -> actions.openModels());
        settings.addView(models, new LinearLayout.LayoutParams(-1, dp(46)));

        View divider = new View(activity);
        divider.setBackgroundColor(Color.rgb(225, 235, 238));
        LinearLayout.LayoutParams dividerParams = new LinearLayout.LayoutParams(-1, dp(1));
        dividerParams.topMargin = dp(16);
        settings.addView(divider, dividerParams);

        LinearLayout glmArea = new LinearLayout(activity);
        glmArea.setOrientation(LinearLayout.VERTICAL);
        settings.addView(glmArea, new LinearLayout.LayoutParams(-1, -2));
        renderGlmArea(glmArea, owner);
        body.addView(settings);
    }

    private void renderGlmArea(LinearLayout area, String owner) {
        area.removeAllViews();
        addLabel(area, "语音转文字 ASR");
        android.widget.CheckBox cloudAsr = new android.widget.CheckBox(activity);
        cloudAsr.setText("使用云端语音识别（关闭后只用本机 Zipformer）");
        cloudAsr.setTextSize(13);
        cloudAsr.setChecked(NativeGlmSettings.usesCloudAsr(activity));
        cloudAsr.setOnCheckedChangeListener((button, checked) -> NativeGlmSettings.setUsesCloudAsr(activity, checked));
        area.addView(cloudAsr);
        addCaption(area, "云端识别：共享 Key 经应用服务器转发；个人 Key 可让录音直连智谱。失败一次后 30 分钟改用本机。");

        addLabel(area, "文字转日程");
        android.widget.CheckBox cloudParser = new android.widget.CheckBox(activity);
        cloudParser.setText("使用云端 GLM 解析（共享 Key 可能 10 秒以上）");
        cloudParser.setTextSize(13);
        cloudParser.setChecked(NativeGlmSettings.usesCloudParser(activity));
        cloudParser.setOnCheckedChangeListener((button, checked) -> NativeGlmSettings.setUsesCloudParser(activity, checked));
        area.addView(cloudParser);
        addCaption(area, "关闭时走本机 JioNLP 规则，默认且更快；开启后才请求共享/个人 GLM，失败仍回退规则。");

        boolean configured = OfflineStore.hasPersonalGlmKey(activity, owner);
        addLabel(area, "个人 GLM Key（可选，语音和文字解析共用）");
        addCaption(area, configured ? "状态：已配置 · 优先使用个人 GLM"
                : "状态：未配置 · 使用服务端共享 Key");
        if (configured && NativeGlmSettings.personalAsrCooling(activity, owner)) {
            addCaption(area, "个人语音直连刚失败，30 分钟内改用本机 Zipformer；更新 Key 可立即重试。");
        }
        Button settings = NativeButtons.make(activity, configured ? "管理个人 GLM Key" : "新增 / 粘贴个人 GLM Key",
                NativeButtons.Role.OUTLINED);
        settings.setOnClickListener(view -> NativeGlmSettings.show(activity, owner, () -> renderGlmArea(area, owner)));
        area.addView(settings, new LinearLayout.LayoutParams(-1, dp(46)));
    }

    private void addWidgetCard() {
        LinearLayout card = card();
        addLabel(card, "桌面组件");
        addCaption(card, "可在手机桌面长按空白处，从「小组件」添加「日程一览」。长按组件并拖动边缘可切换高度。");
        Button add = NativeButtons.make(activity, activity.getString(R.string.widget_add_to_home), NativeButtons.Role.TONAL);
        add.setOnClickListener(view -> actions.addWidget());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(48));
        params.topMargin = dp(10);
        card.addView(add, params);
        body.addView(card);
    }

    private void addVersionCard() {
        LinearLayout versionCard = card();
        addLabel(versionCard, "关于");
        LinearLayout version = new LinearLayout(activity);
        version.setGravity(Gravity.CENTER_VERTICAL);
        // Let long preview versions wrap without pushing the badge beyond the right edge.
        addCaption(version, "版本 " + BuildConfig.VERSION_NAME)
                .setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1));
        versionBadge = updateBadge(activity);
        LinearLayout.LayoutParams dot = new LinearLayout.LayoutParams(dp(8), dp(8));
        dot.setMarginStart(dp(8));
        version.addView(versionBadge, dot);
        versionCard.addView(version, new LinearLayout.LayoutParams(-1, -2));
        addCaption(versionCard, "版本号 " + BuildConfig.VERSION_CODE +
                "\n服务端 " + BuildConfig.SERVER_ORIGIN);
        updateStatus = addCaption(versionCard, "");
        updateStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        LinearLayout notes = new LinearLayout(activity);
        notes.setOrientation(LinearLayout.VERTICAL);
        notes.setPadding(dp(12), dp(8), dp(12), dp(4));
        notes.setBackground(round(0xfff0f7f7, 10, Color.TRANSPARENT));
        addLabel(notes, "本版更新内容");
        updateNotes = addCaption(notes, "");
        updateNotes.setTextSize(13);
        updateNotes.setLineSpacing(dp(2), 1);
        LinearLayout.LayoutParams notesSlot = new LinearLayout.LayoutParams(-1, -2);
        notesSlot.bottomMargin = dp(10);
        versionCard.addView(notes, notesSlot);
        updateNotesPanel = notes;
        updateProgress = new android.widget.ProgressBar(activity, null, android.R.attr.progressBarStyleHorizontal);
        updateProgress.setMax(100);
        updateProgress.setProgressTintList(android.content.res.ColorStateList.valueOf(0xff007a7f));
        updateProgress.setProgressBackgroundTintList(android.content.res.ColorStateList.valueOf(0xffdce9ec));
        updateProgress.setContentDescription("安装包下载进度");
        versionCard.addView(updateProgress, new LinearLayout.LayoutParams(-1, dp(10)));
        updateBytes = addCaption(versionCard, "");
        checkUpdate = NativeButtons.make(activity, "检查更新", NativeButtons.Role.OUTLINED);
        checkUpdate.setOnClickListener(view -> { if (update != null) update.check(true); });
        FrameLayout checkRow = new FrameLayout(activity);
        checkRow.addView(checkUpdate, new FrameLayout.LayoutParams(-1, -1));
        checkUpdateBadge = updateBadge(activity);
        FrameLayout.LayoutParams badgePosition = new FrameLayout.LayoutParams(dp(8), dp(8),
                Gravity.END | Gravity.CENTER_VERTICAL);
        badgePosition.setMarginEnd(dp(16));
        checkRow.addView(checkUpdateBadge, badgePosition);
        versionCard.addView(checkRow, new LinearLayout.LayoutParams(-1, dp(48)));
        installUpdate = NativeButtons.make(activity, "下载并安装", NativeButtons.Role.PRIMARY);
        installUpdate.setOnClickListener(view -> { if (update != null) update.install(); });
        LinearLayout.LayoutParams install = new LinearLayout.LayoutParams(-1, dp(48));
        install.topMargin = dp(8);
        versionCard.addView(installUpdate, install);
        renderUpdate(update);
        body.addView(versionCard);
    }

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

    private void addTitle(String title, String subtitle) {
        TextView heading = new TextView(activity);
        heading.setText(title);
        heading.setTextColor(Color.rgb(18, 33, 64));
        heading.setTextSize(26);
        heading.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        body.addView(heading);
        TextView caption = new TextView(activity);
        caption.setText(subtitle);
        caption.setTextColor(Color.rgb(92, 108, 122));
        caption.setTextSize(13);
        caption.setPadding(0, dp(4), 0, dp(18));
        body.addView(caption);
    }

    private LinearLayout card() {
        LinearLayout card = new LinearLayout(activity);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(14), dp(16), dp(14));
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(Color.WHITE);
        shape.setCornerRadius(dp(18));
        shape.setStroke(dp(1), Color.rgb(220, 232, 235));
        card.setBackground(shape);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(14);
        card.setLayoutParams(params);
        return card;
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
        label.setTextColor(Color.rgb(18, 33, 64));
        label.setTextSize(16);
        label.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        label.setPadding(0, dp(2), 0, dp(4));
        parent.addView(label);
    }

    private TextView addCaption(LinearLayout parent, String value) {
        TextView caption = new TextView(activity);
        caption.setText(value);
        caption.setTextColor(Color.rgb(92, 108, 122));
        caption.setTextSize(12);
        caption.setPadding(0, 0, 0, dp(8));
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
}
