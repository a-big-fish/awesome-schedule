package xyz.hunaochufang.awesomeinterview;

import android.app.Activity;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.function.Consumer;

/**
 * Full-screen sign-in surface: brand block, one clear form, one primary action and the
 * secondary account actions. Replaces the former compact dialog.
 */
final class NativeAuthScreen {
    enum Mode { LOGIN, REGISTER, FORGOT, RESET }

    interface Actions {
        void submit(Mode mode, String identifier, String password, String confirm, String invite,
                    boolean remember, Consumer<String> success, Consumer<String> failure);
        void close();
    }

    private static final int INK = Color.rgb(21, 38, 58);
    private static final int MUTED = Color.rgb(108, 124, 138);
    private static final int TEAL = Color.rgb(0, 122, 127);
    private static final int FIELD = Color.rgb(244, 247, 248);
    private static final int LINE = Color.rgb(228, 235, 238);
    private static final int ERROR = Color.rgb(184, 49, 65);

    private final Activity activity;
    private final Actions actions;
    private final FrameLayout root;
    private final ScrollView scroll;
    private final LinearLayout body;
    private Mode mode = Mode.LOGIN;
    private EditText identifier;
    private EditText password;
    private EditText confirm;
    private EditText invitation;
    private CheckBox remember;
    private Button primary;
    private TextView status;
    private boolean busy;

    NativeAuthScreen(Activity activity, Actions actions) {
        this.activity = activity;
        this.actions = actions;
        root = new FrameLayout(activity);
        root.setBackgroundColor(Color.WHITE);
        root.setVisibility(View.GONE);
        scroll = new ScrollView(activity);
        scroll.setFillViewport(true);
        scroll.setVerticalScrollBarEnabled(false);
        scroll.setClipToPadding(false);
        root.addView(scroll, new FrameLayout.LayoutParams(-1, -1));
        body = new LinearLayout(activity);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(24), dp(4), dp(24), dp(28));
        scroll.addView(body, new ScrollView.LayoutParams(-1, -2));
    }

    View view() {
        return root;
    }

    boolean showing() {
        return root.getVisibility() == View.VISIBLE;
    }

    void open(Mode next) {
        mode = next;
        busy = false;
        render();
        root.setVisibility(View.VISIBLE);
        root.setAlpha(0f);
        root.animate().alpha(1f).setDuration(160).start();
        scroll.scrollTo(0, 0);
    }

    void close() {
        busy = false;
        root.setVisibility(View.GONE);
    }

    /** Shows the server answer without leaving the page, used by password recovery. */
    private void notice(String message) {
        status.setTextColor(TEAL);
        status.setText(message);
        status.setVisibility(TextUtils.isEmpty(message) ? View.GONE : View.VISIBLE);
    }

    private void fail(String message) {
        status.setTextColor(ERROR);
        status.setText(message == null || message.isEmpty() ? "请求失败，请稍后重试" : message);
        status.setVisibility(View.VISIBLE);
        status.announceForAccessibility(status.getText());
    }

    private void render() {
        body.removeAllViews();
        identifier = null;
        password = null;
        confirm = null;
        invitation = null;
        remember = null;
        primary = null;

        body.addView(backRow());
        body.addView(brandRow());
        body.addView(title(), margin(dp(30), 0, 0, 0));
        body.addView(subtitle(), margin(dp(8), 0, 0, 0));

        LinearLayout fields = new LinearLayout(activity);
        fields.setOrientation(LinearLayout.VERTICAL);
        body.addView(fields, margin(dp(26), 0, 0, 0));
        buildFields(fields);

        status = new TextView(activity);
        status.setTextSize(13);
        status.setTextColor(ERROR);
        status.setLineSpacing(dp(2), 1);
        status.setVisibility(View.GONE);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        body.addView(status, margin(dp(12), 0, 0, 0));

        primary = NativeButtons.make(activity, primaryLabel(), NativeButtons.Role.PRIMARY);
        primary.setTextSize(17);
        primary.setBackground(primaryBackground());
        primary.setOnClickListener(view -> submit());
        body.addView(primary, sized(dp(54), dp(20)));

        body.addView(secondaryRow(), margin(dp(6), 0, 0, 0));
        // Keep the agreement at the bottom of the page while the form stays near the top.
        body.addView(new View(activity), new LinearLayout.LayoutParams(-1, 0, 1f));
        body.addView(agreement(), margin(dp(28), 0, dp(10), 0));

        if (mode == Mode.LOGIN) prefill();
    }

    private View backRow() {
        LinearLayout row = new LinearLayout(activity);
        row.setGravity(Gravity.CENTER_VERTICAL);
        TextView back = new TextView(activity);
        back.setText("‹");
        back.setTextSize(30);
        back.setTextColor(INK);
        back.setGravity(Gravity.CENTER);
        back.setContentDescription("返回，关闭登录页");
        back.setBackground(ripple(Color.TRANSPARENT, 22));
        back.setOnClickListener(view -> actions.close());
        row.addView(back, new LinearLayout.LayoutParams(dp(48), dp(48)));
        return row;
    }

    private View brandRow() {
        LinearLayout row = new LinearLayout(activity);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(6), 0, 0);
        android.widget.ImageView mark = new android.widget.ImageView(activity);
        mark.setImageResource(R.mipmap.ic_app);
        mark.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        row.addView(mark, new LinearLayout.LayoutParams(dp(30), dp(30)));
        TextView name = new TextView(activity);
        name.setText(R.string.app_name);
        name.setTextSize(14);
        name.setTextColor(INK);
        name.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        LinearLayout.LayoutParams nameParams = new LinearLayout.LayoutParams(-2, -2);
        nameParams.leftMargin = dp(9);
        row.addView(name, nameParams);
        return row;
    }

    private TextView title() {
        TextView view = new TextView(activity);
        view.setText(mode == Mode.REGISTER ? "创建账号"
                : mode == Mode.FORGOT ? "找回密码"
                : mode == Mode.RESET ? "重置密码" : "欢迎回来");
        view.setTextSize(30);
        view.setTextColor(INK);
        view.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        view.setLetterSpacing(0.01f);
        return view;
    }

    private TextView subtitle() {
        TextView view = new TextView(activity);
        view.setText(mode == Mode.REGISTER ? "注册后可在手机和网页使用同一份日程与面经。"
                : mode == Mode.FORGOT ? "填写注册邮箱，我们会发送一封重置邮件。"
                : mode == Mode.RESET ? "粘贴邮件里的重置链接，或直接填写令牌。"
                : "登录后同步日程、待办与面经，离线也能继续查看。");
        view.setTextSize(14);
        view.setTextColor(MUTED);
        view.setLineSpacing(dp(4), 1);
        return view;
    }

    private void buildFields(LinearLayout parent) {
        switch (mode) {
            case REGISTER -> {
                identifier = field(parent, "邮箱", "you@example.com", InputType.TYPE_CLASS_TEXT
                        | InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
                password = field(parent, "密码", "至少 8 位，建议字母与数字组合", InputType.TYPE_CLASS_TEXT
                        | InputType.TYPE_TEXT_VARIATION_PASSWORD);
                confirm = field(parent, "确认密码", "再次输入密码", InputType.TYPE_CLASS_TEXT
                        | InputType.TYPE_TEXT_VARIATION_PASSWORD);
                invitation = field(parent, "邀请码（按站点要求填写）", "没有可以留空", InputType.TYPE_CLASS_TEXT);
            }
            case FORGOT -> identifier = field(parent, "注册邮箱", "you@example.com", InputType.TYPE_CLASS_TEXT
                    | InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
            case RESET -> {
                identifier = field(parent, "重置链接或令牌", "粘贴邮件里的链接", InputType.TYPE_CLASS_TEXT);
                password = field(parent, "新密码", "至少 8 位", InputType.TYPE_CLASS_TEXT
                        | InputType.TYPE_TEXT_VARIATION_PASSWORD);
                confirm = field(parent, "确认新密码", "再次输入新密码", InputType.TYPE_CLASS_TEXT
                        | InputType.TYPE_TEXT_VARIATION_PASSWORD);
            }
            default -> {
                identifier = field(parent, "邮箱或用户名", "you@example.com", InputType.TYPE_CLASS_TEXT
                        | InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
                password = field(parent, "密码", "输入登录密码", InputType.TYPE_CLASS_TEXT
                        | InputType.TYPE_TEXT_VARIATION_PASSWORD);
                parent.addView(rememberRow(), margin(dp(14), 0, 0, 0));
            }
        }
        if (password != null) password.setImeOptions(EditorInfo.IME_ACTION_DONE);
        if (confirm != null) confirm.setImeOptions(EditorInfo.IME_ACTION_DONE);
    }

    private EditText field(LinearLayout parent, String label, String hint, int inputType) {
        TextView caption = new TextView(activity);
        caption.setText(label);
        caption.setTextSize(13);
        caption.setTextColor(MUTED);
        caption.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        parent.addView(caption, margin(parent.getChildCount() == 0 ? 0 : dp(16), 0, 0, 0));
        EditText input = new EditText(activity);
        input.setId(View.generateViewId());
        caption.setLabelFor(input.getId());
        input.setSingleLine(true);
        input.setHint(hint);
        input.setHintTextColor(Color.rgb(158, 172, 182));
        input.setTextSize(16);
        input.setTextColor(INK);
        input.setInputType(inputType);
        input.setBackground(fieldBackground());
        input.setPadding(dp(16), 0, dp(16), 0);
        input.setMinHeight(dp(54));
        input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_YES);
        parent.addView(input, margin(dp(6), 0, 0, 0));
        return input;
    }

    private View rememberRow() {
        LinearLayout column = new LinearLayout(activity);
        column.setOrientation(LinearLayout.VERTICAL);
        remember = new CheckBox(activity);
        remember.setText("记住账号密码");
        remember.setTextSize(15);
        remember.setTextColor(INK);
        remember.setButtonTintList(ColorStateList.valueOf(TEAL));
        remember.setPadding(0, 0, 0, 0);
        remember.setMinHeight(dp(40));
        remember.setContentDescription("记住账号密码，下次自动填入");
        column.addView(remember);
        TextView caption = new TextView(activity);
        caption.setText("勾选后加密保存在本机，下次打开自动填入；不勾选会清除已保存的账号密码。");
        caption.setTextSize(12);
        caption.setTextColor(MUTED);
        caption.setLineSpacing(dp(2), 1);
        caption.setPadding(dp(2), 0, 0, 0);
        column.addView(caption, margin(dp(2), 0, 0, 0));
        return column;
    }

    private View secondaryRow() {
        LinearLayout row = new LinearLayout(activity);
        row.setGravity(Gravity.CENTER);
        if (mode == Mode.LOGIN) {
            row.addView(link("注册账号", () -> switchTo(Mode.REGISTER)), new LinearLayout.LayoutParams(0, dp(46), 1));
            row.addView(link("忘记密码", () -> switchTo(Mode.FORGOT)), new LinearLayout.LayoutParams(0, dp(46), 1));
        } else if (mode == Mode.FORGOT) {
            row.addView(link("我已收到邮件", () -> switchTo(Mode.RESET)), new LinearLayout.LayoutParams(0, dp(46), 1));
            row.addView(link("返回登录", () -> switchTo(Mode.LOGIN)), new LinearLayout.LayoutParams(0, dp(46), 1));
        } else {
            row.addView(link("返回登录", () -> switchTo(Mode.LOGIN)), new LinearLayout.LayoutParams(0, dp(46), 1));
        }
        return row;
    }

    private TextView link(String label, Runnable action) {
        TextView view = NativeButtons.make(activity, label, NativeButtons.Role.TEXT);
        view.setTextSize(14);
        view.setOnClickListener(ignored -> action.run());
        return view;
    }

    private View agreement() {
        TextView view = new TextView(activity);
        view.setText("登录即表示同意《用户协议》与《隐私政策》。\n账号与密码只用于登录，日程数据保存在账号下。");
        view.setTextSize(12);
        view.setTextColor(Color.rgb(139, 152, 162));
        view.setGravity(Gravity.CENTER);
        view.setLineSpacing(dp(4), 1);
        return view;
    }

    private void switchTo(Mode next) {
        mode = next;
        busy = false;
        render();
        scroll.scrollTo(0, 0);
    }

    private void prefill() {
        String[] saved = NativeCredentialStore.load(activity);
        if (saved == null) return;
        identifier.setText(saved[0]);
        password.setText(saved[1]);
        remember.setChecked(true);
    }

    private String primaryLabel() {
        return switch (mode) {
            case REGISTER -> "注册";
            case FORGOT -> "发送重置邮件";
            case RESET -> "保存新密码";
            default -> "登录";
        };
    }

    private void submit() {
        if (busy) return;
        status.setVisibility(View.GONE);
        String account = identifier.getText().toString().trim();
        if (account.isEmpty()) {
            identifier.setError(mode == Mode.RESET ? "请粘贴重置链接或令牌" : "请填写账号");
            identifier.requestFocus();
            return;
        }
        String token = account;
        if (mode == Mode.RESET && account.contains("://")) {
            token = android.net.Uri.parse(account).getQueryParameter("token");
        }
        if (mode == Mode.RESET && (token == null || !token.matches("[A-Za-z0-9_-]+"))) {
            identifier.setError("重置链接或令牌格式无效");
            identifier.requestFocus();
            return;
        }
        String secret = password == null ? "" : password.getText().toString();
        String confirmation = confirm == null ? "" : confirm.getText().toString();
        if (password != null && secret.isEmpty()) {
            password.setError("请填写密码");
            password.requestFocus();
            return;
        }
        if ((mode == Mode.REGISTER || mode == Mode.RESET) && !secret.equals(confirmation)) {
            confirm.setError("两次密码不一致");
            confirm.requestFocus();
            return;
        }
        boolean keep = remember != null && remember.isChecked();
        setBusy(true);
        actions.submit(mode, token, secret, confirmation,
                invitation == null ? "" : invitation.getText().toString().trim(), keep,
                message -> {
                    if (message == null) return;
                    setBusy(false);
                    notice(message);
                    if (mode == Mode.RESET) switchTo(Mode.LOGIN);
                },
                message -> {
                    setBusy(false);
                    fail(message);
                });
    }

    private void setBusy(boolean value) {
        busy = value;
        if (primary == null) return;
        primary.setEnabled(!value);
        primary.setText(value ? "处理中…" : primaryLabel());
    }

    private android.graphics.drawable.Drawable primaryBackground() {
        GradientDrawable enabled = new GradientDrawable();
        enabled.setColor(TEAL);
        enabled.setCornerRadius(dp(16));
        GradientDrawable disabled = new GradientDrawable();
        disabled.setColor(Color.rgb(214, 224, 227));
        disabled.setCornerRadius(dp(16));
        android.graphics.drawable.StateListDrawable states = new android.graphics.drawable.StateListDrawable();
        states.addState(new int[]{-android.R.attr.state_enabled}, disabled);
        states.addState(new int[]{}, enabled);
        return new RippleDrawable(ColorStateList.valueOf(0x66FFFFFF), states, null);
    }

    private android.graphics.drawable.Drawable fieldBackground() {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(FIELD);
        shape.setCornerRadius(dp(14));
        shape.setStroke(dp(1), LINE);
        return new RippleDrawable(ColorStateList.valueOf(0x14007A7F), shape, null);
    }

    private android.graphics.drawable.Drawable ripple(int color, int radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(radius));
        return new RippleDrawable(ColorStateList.valueOf(0x28007A7F), shape, null);
    }

    private LinearLayout.LayoutParams margin(int top, int right, int bottom, int left) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = top;
        params.rightMargin = right;
        params.bottomMargin = bottom;
        params.leftMargin = left;
        return params;
    }

    private LinearLayout.LayoutParams sized(int height, int top) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, height);
        params.topMargin = top;
        return params;
    }

    private int dp(int value) {
        return (int) (value * activity.getResources().getDisplayMetrics().density + .5f);
    }
}
