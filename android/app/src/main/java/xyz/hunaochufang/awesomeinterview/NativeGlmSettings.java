package xyz.hunaochufang.awesomeinterview;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

/** Device-only settings for the schedule parser, independent of server-side model settings. */
final class NativeGlmSettings {
    private static final Uri GUIDE = Uri.parse("https://bigmodel.cn/apikey/platform");

    private NativeGlmSettings() { }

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
        description.setText("服务端 GLM 解析并发量优先。配置个人 Key 后，手机直接调用智谱 GLM，"
                + "Key 加密保存在本机，不上传服务端。");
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
        steps.setText("登录智谱开放平台后，点击「新建 API Key」，填写名称并确认，再复制生成的 Key。"
                + "\n仅用于日程文本解析，可随时移除。");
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

        AlertDialog.Builder builder = new AlertDialog.Builder(activity)
                .setTitle("个人 GLM Key").setView(body)
                .setNegativeButton("取消", null)
                .setPositiveButton("保存", null);
        if (configured) builder.setNeutralButton("移除 Key", (dialog, which) ->
                new AlertDialog.Builder(activity).setTitle("移除本机的个人 Key？")
                        .setNegativeButton("取消", null).setPositiveButton("移除", (confirm, button) -> {
                            try {
                                OfflineStore.removePersonalGlmKey(activity, owner);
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
            if (!NativePersonalGlm.validKey(value)) {
                key.setError("请粘贴完整的 API Key");
                return;
            }
            try {
                OfflineStore.savePersonalGlmKey(activity, owner, value);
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
