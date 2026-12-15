package xyz.hunaochufang.awesomeinterview;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.Context;
import android.net.Uri;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

/** Device-only settings for the schedule parser, independent of server-side model settings. */
final class NativeGlmSettings {
    private static final Uri GUIDE = Uri.parse("https://bigmodel.cn/apikey/platform");

    private NativeGlmSettings() { }

    static boolean usesPersonalAsr(Context context, String owner) {
        return owner != null && !owner.isEmpty() && OfflineStore.hasPersonalGlmKey(context, owner)
                && context.getSharedPreferences("glm-options", Context.MODE_PRIVATE).getBoolean(owner, false);
    }

    static boolean usesCloudParser(Context context) {
        return context.getSharedPreferences("glm-options", Context.MODE_PRIVATE)
                .getBoolean("parser-cloud", false);
    }

    static void setUsesCloudParser(Context context, boolean value) {
        context.getSharedPreferences("glm-options", Context.MODE_PRIVATE)
                .edit().putBoolean("parser-cloud", value).apply();
    }

    static boolean usesCloudAsr(Context context) {
        return context.getSharedPreferences("glm-options", Context.MODE_PRIVATE)
                .getBoolean("asr-cloud", true);
    }

    static void setUsesCloudAsr(Context context, boolean value) {
        context.getSharedPreferences("glm-options", Context.MODE_PRIVATE)
                .edit().putBoolean("asr-cloud", value).apply();
    }

    /** After one real direct-ASR request failure, keep using the on-device model for 30 minutes. */
    static boolean personalAsrCooling(Context context, String owner) {
        if (owner == null || owner.isEmpty()) return false;
        long until = context.getSharedPreferences("glm-options", Context.MODE_PRIVATE)
                .getLong("asr-cooldown-" + owner, 0L);
        return PersonalAsrPolicy.cooling(until, System.currentTimeMillis());
    }

    static void markPersonalAsrFailure(Context context, String owner) {
        if (owner == null || owner.isEmpty()) return;
        context.getSharedPreferences("glm-options", Context.MODE_PRIVATE).edit()
                .putLong("asr-cooldown-" + owner, PersonalAsrPolicy.cooldownUntil(System.currentTimeMillis())).apply();
    }

    static void clearPersonalAsrCooldown(Context context, String owner) {
        if (owner == null || owner.isEmpty()) return;
        context.getSharedPreferences("glm-options", Context.MODE_PRIVATE).edit()
                .remove("asr-cooldown-" + owner).apply();
    }

    static void show(Activity activity, String owner, Runnable changed) {
        if (owner == null || owner.isEmpty()) {
            notify(activity, "请先同步当前账号，再配置个人 Key");
            return;
        }
        boolean configured = OfflineStore.hasPersonalGlmKey(activity, owner);
        LinearLayout body = new LinearLayout(activity);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(activity, 24), dp(activity, 8), dp(activity, 24), dp(activity, 6));

        TextView description = new TextView(activity);
        description.setText("使用个人 Key 可在手机上直接调用智谱。Key 加密保存在本机。");
        description.setTextSize(14);
        body.addView(description);

        Button guide = NativeButtons.make(activity, "获取 API Key →", NativeButtons.Role.TONAL);
        guide.setOnClickListener(view -> {
            try {
                activity.startActivity(new Intent(Intent.ACTION_VIEW, GUIDE));
            } catch (ActivityNotFoundException error) {
                notify(activity, "请在浏览器打开 bigmodel.cn/apikey/platform");
            }
        });
        LinearLayout.LayoutParams spaced = new LinearLayout.LayoutParams(-1, -2);
        spaced.topMargin = dp(activity, 8);
        body.addView(guide, spaced);

        TextView steps = new TextView(activity);
        steps.setText("在智谱开放平台注册并完成实名认证，再创建并复制「模型标准 API」Key。"
                + "\n新用户可在控制台查看免费资源包，是否发放 2,000 万 Tokens、适用模型及有效期以账号页面为准。");
        steps.setTextSize(13);
        steps.setPadding(0, dp(activity, 6), 0, dp(activity, 8));
        body.addView(steps);

        EditText key = new EditText(activity);
        key.setSingleLine(true);
        key.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        key.setImeOptions(android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        key.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        key.setFilters(new InputFilter[]{new InputFilter.LengthFilter(513)});
        key.setHint(configured ? "粘贴新 Key 以替换" : "粘贴 API Key");
        body.addView(key, new LinearLayout.LayoutParams(-1, -2));

        CheckBox directAsr = new CheckBox(activity);
        directAsr.setText("用个人 Key 直连智谱语音转写");
        directAsr.setChecked(usesPersonalAsr(activity, owner));
        body.addView(directAsr);
        TextView disclosure = new TextView(activity);
        disclosure.setText("开启后录音直接发给智谱，ASR 可能产生费用。直连请求失败（HTTP 错误、超时或空结果）后 30 分钟内改用本机 Zipformer；取消、无效或超长录音不会触发冷却，更新或移除 Key 可立即重试。");
        disclosure.setTextSize(12);
        disclosure.setPadding(0, 0, 0, dp(activity, 6));
        body.addView(disclosure);

        android.widget.ScrollView scroll = new android.widget.ScrollView(activity);
        scroll.addView(body);
        AlertDialog.Builder builder = new AlertDialog.Builder(activity)
                .setTitle("个人 GLM Key").setView(scroll)
                .setNegativeButton("取消", null)
                .setPositiveButton("保存", null);
        if (configured) builder.setNeutralButton("移除 Key", (dialog, which) ->
                new AlertDialog.Builder(activity).setTitle("移除本机的个人 Key？")
                        .setNegativeButton("取消", null).setPositiveButton("移除", (confirm, button) -> {
                            try {
                                OfflineStore.removePersonalGlmKey(activity, owner);
                                clearPersonalAsrCooldown(activity, owner);
                                activity.getSharedPreferences("glm-options", Context.MODE_PRIVATE)
                                        .edit().remove(owner).apply();
                                changed.run();
                                notify(activity, "已移除个人 Key");
                            } catch (Exception error) {
                                notify(activity, "无法移除个人 Key，请重试");
                            }
                        }).show());
        AlertDialog dialog = builder.create();
        if (dialog.getWindow() != null) dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            String value = key.getText().toString().trim();
            if (!(configured && value.isEmpty()) && !NativePersonalGlm.validKey(value)) {
                key.setError("请粘贴完整的 API Key");
                return;
            }
            try {
                if (!value.isEmpty()) {
                    OfflineStore.savePersonalGlmKey(activity, owner, value);
                    clearPersonalAsrCooldown(activity, owner);
                }
                activity.getSharedPreferences("glm-options", Context.MODE_PRIVATE)
                        .edit().putBoolean(owner, directAsr.isChecked()).apply();
                changed.run();
                dialog.dismiss();
                notify(activity, "个人 Key 已加密保存在本机");
            } catch (Exception error) {
                key.setError("本机保存失败，请重试");
            }
        });
        dialog.setOnDismissListener(ignored -> key.getText().clear());
    }

    private static int dp(Activity activity, int value) {
        return Math.round(value * activity.getResources().getDisplayMetrics().density);
    }

    private static void notify(Activity activity, String message) {
        Toast.makeText(activity, message, Toast.LENGTH_SHORT).show();
    }
}
