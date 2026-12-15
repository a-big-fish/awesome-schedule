package xyz.hunaochufang.awesomeinterview;

import android.Manifest;
import android.animation.ValueAnimator;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.Dialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Bundle;
import android.os.SystemClock;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.Locale;

/** Bottom-sheet quick capture with system speech recognition and a confirmation form. */
final class NativeQuickRecord {
    static final String SPEECH_EXAMPLE = "明天上午十点到中午十二点，开项目周会";
    interface Host { void interpret(String text); }

    static final int REQUEST_MIC = 21;

    private static final int INK = Color.rgb(23, 41, 61);
    private static final int MUTED = Color.rgb(97, 115, 131);
    private static final int TEAL = Color.rgb(0, 122, 127);
    private static final int TEAL_SOFT = Color.rgb(221, 245, 243);
    private static final int DANGER = Color.rgb(174, 45, 64);
    private static final int BORDER = Color.rgb(215, 226, 231);
    private static final int SURFACE = Color.rgb(246, 248, 250);

    private final Activity activity;
    private final Host host;
    private final boolean voiceEnabled;
    private Dialog dialog;
    private EditText input;
    private TextView status;
    private TextView micLabel;
    private LinearLayout micBar;
    private LinearLayout attachGroup;
    private CheckBox attachBox;
    private Button parseButton;
    private Button manualButton;
    private java.util.function.Consumer<String> manualEntry;
    private SpeechRecognizer recognizer;
    private ValueAnimator pulse;
    private boolean listening;
    private boolean busy;
    private String voiceTranscript = "";
    private String voiceTrace;
    private Runnable dismissAction;
    private boolean destroyed;
    private long pressedAt;
    private String initialText;
    private String initialNotice;

    NativeQuickRecord(Activity activity, Host host) {
        this(activity, host, false);
    }

    NativeQuickRecord(Activity activity, Host host, boolean voiceEnabled) {
        this.activity = activity;
        this.host = host;
        this.voiceEnabled = voiceEnabled;
    }

    void show() { show(null, null); }

    void show(String text) { show(text, null); }

    void setManualEntry(java.util.function.Consumer<String> action) { manualEntry = action; }

    @SuppressLint("ClickableViewAccessibility")
    void show(String text, String notice) {
        initialText = text;
        initialNotice = notice;
        showInternal();
    }

    private void showInternal() {
        if (dialog != null && dialog.isShowing()) return;
        dialog = new Dialog(activity);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dialog.setCanceledOnTouchOutside(true);

        FrameLayout root = new FrameLayout(activity);
        root.setPadding(dp(12), 0, dp(12), dp(12));
        LinearLayout sheet = new LinearLayout(activity);
        sheet.setOrientation(LinearLayout.VERTICAL);
        sheet.setPadding(dp(22), dp(10), dp(22), dp(22));
        sheet.setBackground(round(Color.WHITE, 24, 0, Color.TRANSPARENT));
        sheet.setElevation(dp(10));
        root.addView(sheet, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));

        View handle = new View(activity);
        handle.setBackground(round(Color.rgb(215, 226, 231), 2, 0, Color.TRANSPARENT));
        LinearLayout.LayoutParams handleParams = new LinearLayout.LayoutParams(dp(40), dp(4));
        handleParams.gravity = Gravity.CENTER_HORIZONTAL;
        handleParams.bottomMargin = dp(14);
        sheet.addView(handle, handleParams);

        LinearLayout header = new LinearLayout(activity);
        header.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = text("快速记录", 20, true);
        title.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        header.addView(title, new LinearLayout.LayoutParams(0, dp(40), 1));
        TextView close = text("关闭", 14, false);
        close.setTextColor(TEAL);
        close.setGravity(Gravity.CENTER);
        close.setMinWidth(dp(56));
        close.setOnClickListener(v -> dismissNow());
        header.addView(close, new LinearLayout.LayoutParams(-2, dp(40)));
        sheet.addView(header);

        TextView subtitle = text("可以说出日期、起止时间和事项，也可以直接输入。", 13, false);
        subtitle.setTextColor(MUTED);
        subtitle.setLineSpacing(dp(3), 1f);
        LinearLayout.LayoutParams subtitleParams = new LinearLayout.LayoutParams(-1, -2);
        subtitleParams.bottomMargin = dp(14);
        sheet.addView(subtitle, subtitleParams);
        TextView parserMode = text(NativeGlmSettings.usesCloudParser(activity)
                ? "当前解析：云端 GLM（共享 Key 可能 10 秒以上）"
                : "当前解析：本机规则（快，可在「我的 → 模型与解析」切换）", 12, false);
        parserMode.setTextColor(TEAL);
        LinearLayout.LayoutParams modeParams = new LinearLayout.LayoutParams(-1, -2);
        modeParams.bottomMargin = dp(10);
        sheet.addView(parserMode, modeParams);

        input = new EditText(activity);
        input.setHint("例如：" + SPEECH_EXAMPLE);
        input.setTextSize(15);
        input.setTextColor(INK);
        input.setHintTextColor(Color.rgb(145, 158, 168));
        input.setGravity(Gravity.TOP | Gravity.START);
        input.setMinLines(3);
        input.setMaxLines(6);
        input.setPadding(dp(16), dp(14), dp(16), dp(14));
        input.setBackground(round(SURFACE, 12, dp(1), BORDER));
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE
                | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        if (initialText != null && !initialText.isEmpty()) {
            input.setText(initialText);
            input.setSelection(input.getText().length());
        }
        sheet.addView(input, new LinearLayout.LayoutParams(-1, -2));

        status = text("", 12, false);
        status.setTextColor(MUTED);
        status.setMinHeight(dp(22));
        status.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams statusParams = new LinearLayout.LayoutParams(-1, -2);
        statusParams.topMargin = dp(8);
        sheet.addView(status, statusParams);

        // Raw speech text is opt-in: never attach it silently, and say where it goes.
        attachGroup = new LinearLayout(activity);
        attachGroup.setOrientation(LinearLayout.VERTICAL);
        attachGroup.setPadding(dp(2), dp(6), dp(2), dp(2));
        attachBox = new CheckBox(activity);
        attachBox.setText("将语音原文附到备注并同步");
        attachBox.setTextSize(14);
        attachBox.setTextColor(INK);
        attachBox.setButtonTintList(ColorStateList.valueOf(TEAL));
        attachBox.setChecked(false);
        attachBox.setContentDescription("将语音原文附到备注并同步，默认不附带");
        attachGroup.addView(attachBox);
        TextView attachHint = text("原文会随备注一起保存并同步；默认不附带，可在备注中修改或删除。", 12, false);
        attachHint.setTextColor(MUTED);
        attachHint.setLineSpacing(dp(2), 1);
        attachHint.setPadding(0, 0, 0, dp(4));
        attachGroup.addView(attachHint);
        attachGroup.setVisibility(View.GONE);
        sheet.addView(attachGroup, new LinearLayout.LayoutParams(-1, -2));

        micBar = new LinearLayout(activity);
        micBar.setOrientation(LinearLayout.HORIZONTAL);
        micBar.setGravity(Gravity.CENTER);
        micBar.setPadding(dp(18), 0, dp(18), 0);
        GradientDrawable barShape = round(TEAL, 28, 0, Color.TRANSPARENT);
        micBar.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33FFFFFF), barShape, null));
        micBar.setClickable(true);
        micBar.setFocusable(true);
        micBar.setContentDescription("按住说话，松手结束；点按可开始或结束");
        ImageView icon = new ImageView(activity);
        icon.setImageResource(R.drawable.ic_mic);
        icon.setColorFilter(Color.WHITE);
        micBar.addView(icon, new LinearLayout.LayoutParams(dp(22), dp(22)));
        micLabel = text("按住说话", 15, true);
        micLabel.setTextColor(Color.WHITE);
        LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(-2, -2);
        labelParams.leftMargin = dp(9);
        micBar.addView(micLabel, labelParams);
        LinearLayout.LayoutParams barParams = new LinearLayout.LayoutParams(-1, dp(56));
        barParams.topMargin = dp(10);
        sheet.addView(micBar, barParams);

        TextView tapToggle = text("也可点按开始 / 结束", 12, false);
        tapToggle.setTextColor(TEAL);
        tapToggle.setGravity(Gravity.CENTER);
        tapToggle.setMinHeight(dp(40));
        tapToggle.setOnClickListener(v -> toggleListening());
        LinearLayout.LayoutParams toggleParams = new LinearLayout.LayoutParams(-1, dp(40));
        toggleParams.topMargin = dp(2);
        sheet.addView(tapToggle, toggleParams);

        parseButton = NativeButtons.make(activity, "解析并预览", NativeButtons.Role.PRIMARY);
        parseButton.setOnClickListener(v -> submit());
        LinearLayout.LayoutParams parseParams = new LinearLayout.LayoutParams(-1, dp(52));
        parseParams.topMargin = dp(8);
        sheet.addView(parseButton, parseParams);
        manualButton = NativeButtons.make(activity, "手动填写", NativeButtons.Role.OUTLINED);
        manualButton.setVisibility(View.GONE);
        manualButton.setOnClickListener(view -> {
            String corrected = input == null ? "" : input.getText().toString().trim();
            String note = VoiceNote.manual(corrected, voiceTranscript, attachTranscript());
            dismissNow();
            if (manualEntry != null) manualEntry.accept(note);
        });
        LinearLayout.LayoutParams manualParams = new LinearLayout.LayoutParams(-1, dp(48));
        manualParams.topMargin = dp(8);
        sheet.addView(manualButton, manualParams);

        micBar.setOnTouchListener(this::onMicTouch);
        micBar.setOnClickListener(v -> toggleListening());
        if (!voiceEnabled) {
            micBar.setVisibility(View.GONE);
            tapToggle.setVisibility(View.GONE);
        }
        if (initialNotice != null && !initialNotice.isEmpty()) {
            status(initialNotice, MUTED);
        }
        input.setOnEditorActionListener((v, actionId, event) -> {
            submit();
            return true;
        });

        if (voiceEnabled) {
            micBar.setEnabled(SpeechRecognizer.isRecognitionAvailable(activity));
            if (!SpeechRecognizer.isRecognitionAvailable(activity)) {
                micLabel.setText("系统未提供语音识别");
                micBar.setAlpha(0.45f);
                status.setText("可继续用键盘输入；语音识别需系统支持。");
            }
        }

        dialog.setContentView(root);
        Window window = dialog.getWindow();
        if (window != null) {
            window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            window.setLayout(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.WRAP_CONTENT);
            window.setGravity(Gravity.BOTTOM);
            window.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            window.setDimAmount(0.45f);
            window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE
                    | WindowManager.LayoutParams.SOFT_INPUT_STATE_UNSPECIFIED);
            window.setNavigationBarColor(Color.TRANSPARENT);
        }
        dialog.setOnDismissListener(d -> {
            cleanup();
            if (dismissAction != null) dismissAction.run();
        });
        dialog.show();
    }

    void dismissNow() {
        if (dialog != null) dialog.dismiss();
    }

    boolean isShowing() {
        return dialog != null && dialog.isShowing();
    }

    void setBusy(boolean value) {
        busy = value;
        if (parseButton != null) parseButton.setEnabled(!value);
        if (value && manualButton != null) manualButton.setVisibility(View.GONE);
        if (micBar != null) micBar.setEnabled(!value && SpeechRecognizer.isRecognitionAvailable(activity));
        if (value) status("正在解析，请稍候…", MUTED);
    }

    void beginTranscription(String trace, Runnable dismissed) {
        voiceTrace = trace;
        dismissAction = dismissed;
        setBusy(true);
        if (input != null) input.setEnabled(false);
        status("正在转写…", MUTED);
    }

    void showLocalTranscription() { status("正在使用本机转写…", MUTED); }

    boolean setTranscript(String text, String recognizer) {
        if (dialog == null || !dialog.isShowing()) return false;
        voiceTranscript = text == null ? "" : text;
        busy = false;
        if (parseButton != null) parseButton.setEnabled(true);
        if (micBar != null) micBar.setEnabled(voiceEnabled && SpeechRecognizer.isRecognitionAvailable(activity));
        if (input != null) {
            input.setEnabled(true);
            input.setText(text);
            input.setSelection(input.getText().length());
        }
        if (attachBox != null) attachBox.setChecked(false);
        showAttachOption(voiceTranscript);
        status(text == null || text.isEmpty() ? "没有听清，请重试或直接输入。" :
                        recognizer + "转写完成，请核对后解析。",
                text == null || text.isEmpty() ? DANGER : MUTED);
        return true;
    }

    String voiceTranscript() { return voiceTranscript; }
    String voiceTrace() { return voiceTrace; }

    /** True only when a raw transcript exists and the user explicitly checked the option. */
    boolean attachTranscript() {
        return attachBox != null && attachBox.isChecked()
                && voiceTranscript != null && !voiceTranscript.trim().isEmpty();
    }

    /**
     * Debug acceptance only: injects a synthetic raw transcript and the user's edited text, using
     * the same completion path as a real recognition callback.
     */
    void acceptanceTranscript(String raw, String edited) {
        setTranscript(raw, "合成");
        if (input != null && edited != null) {
            input.setText(edited);
            input.setSelection(input.getText().length());
        }
    }

    private void showAttachOption(String raw) {
        if (attachGroup == null) return;
        boolean hasTranscript = raw != null && !raw.trim().isEmpty();
        attachGroup.setVisibility(hasTranscript ? View.VISIBLE : View.GONE);
    }

    void showError(String message) {
        setBusy(false);
        if (input != null) input.setEnabled(true);
        status(message == null || message.isEmpty() ? "解析失败，请重试" : message, DANGER);
        if (manualButton != null && manualEntry != null) manualButton.setVisibility(View.VISIBLE);
    }

    void onPermissionResult(boolean granted) {
        if (!voiceEnabled) return;
        if (granted) startListening();
        else status("需要麦克风权限才能语音输入；也可以直接键入文字。", DANGER);
    }

    private boolean onMicTouch(View view, MotionEvent event) {
        if (busy) return true;
        if (event.getActionMasked() == MotionEvent.ACTION_DOWN) {
            pressedAt = SystemClock.elapsedRealtime();
            view.setPressed(true);
            startListening();
            return true;
        }
        if (event.getActionMasked() == MotionEvent.ACTION_UP
                || event.getActionMasked() == MotionEvent.ACTION_CANCEL) {
            view.setPressed(false);
            long held = SystemClock.elapsedRealtime() - pressedAt;
            if (listening) stopListening();
            if (held < 250 && status != null && !listening) {
                status("按住时间太短；也可以点按“开始 / 结束”。", MUTED);
            }
            return true;
        }
        return false;
    }

    private void toggleListening() {
        if (listening) stopListening();
        else startListening();
    }

    private void startListening() {
        if (!voiceEnabled || busy || destroyed) return;
        if (!SpeechRecognizer.isRecognitionAvailable(activity)) {
            status("系统未提供语音识别，请使用键盘输入。", DANGER);
            return;
        }
        if (activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            status("正在请求麦克风权限…", MUTED);
            activity.requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQUEST_MIC);
            return;
        }
        if (recognizer == null) {
            recognizer = SpeechRecognizer.createSpeechRecognizer(activity);
            recognizer.setRecognitionListener(new Listener());
        }
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.SIMPLIFIED_CHINESE.toLanguageTag());
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, Locale.SIMPLIFIED_CHINESE.toLanguageTag());
        intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 3);
        try {
            recognizer.startListening(intent);
            listening = true;
            micLabel.setText("松手结束");
            status("正在听… 说完后松开。", MUTED);
            startPulse();
        } catch (RuntimeException error) {
            listening = false;
            stopPulse();
            status("语音识别暂时不可用，请改用键盘。", DANGER);
        }
    }

    private void stopListening() {
        if (!listening) return;
        listening = false;
        if (recognizer != null) {
            try { recognizer.stopListening(); } catch (RuntimeException ignored) { }
        }
        micLabel.setText("正在识别…");
        stopPulse();
    }

    private void submit() {
        if (busy) return;
        if (listening) stopListening();
        String value = input.getText().toString().trim();
        if (value.isEmpty()) {
            status("先输入一句话，或按住麦克风说一句。", DANGER);
            input.requestFocus();
            return;
        }
        setBusy(true);
        host.interpret(value);
    }

    private void status(String value, int color) {
        if (status == null) return;
        status.setText(value);
        status.setTextColor(color);
    }

    private void startPulse() {
        stopPulse();
        pulse = ValueAnimator.ofFloat(0.78f, 1f);
        pulse.setDuration(620);
        pulse.setRepeatMode(ValueAnimator.REVERSE);
        pulse.setRepeatCount(ValueAnimator.INFINITE);
        pulse.addUpdateListener(a -> micBar.setAlpha((float) a.getAnimatedValue()));
        pulse.start();
    }

    private void stopPulse() {
        if (pulse != null) {
            pulse.cancel();
            pulse = null;
        }
        if (micBar != null) micBar.setAlpha(micBar.isEnabled() ? 1f : 0.45f);
    }

    private void cleanup() {
        destroyed = true;
        listening = false;
        stopPulse();
        if (recognizer != null) {
            try { recognizer.destroy(); } catch (RuntimeException ignored) { }
            recognizer = null;
        }
    }

    private final class Listener implements RecognitionListener {
        @Override public void onReadyForSpeech(Bundle params) { status("请说…", MUTED); }
        @Override public void onBeginningOfSpeech() { status("正在听…", MUTED); }
        @Override public void onRmsChanged(float rmsdB) { }
        @Override public void onBufferReceived(byte[] buffer) { }
        @Override public void onEndOfSpeech() { micLabel.setText("正在识别…"); stopPulse(); }
        @Override public void onError(int error) {
            listening = false;
            stopPulse();
            micLabel.setText("按住说话");
            status(errorText(error), DANGER);
        }
        @Override public void onResults(Bundle results) {
            listening = false;
            stopPulse();
            micLabel.setText("按住说话");
            ArrayList<String> matches = results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            String value = matches == null || matches.isEmpty() ? "" : matches.get(0);
            if (TextUtils.isEmpty(value)) {
                status("没听清，请再说一次或改用键盘。", DANGER);
                return;
            }
            input.setText(value);
            input.setSelection(input.getText().length());
            voiceTranscript = value;
            if (attachBox != null) attachBox.setChecked(false);
            showAttachOption(voiceTranscript);
            status("正在解析…", MUTED);
            input.postDelayed(NativeQuickRecord.this::submit, 180);
        }
        @Override public void onPartialResults(Bundle partialResults) {
            ArrayList<String> matches = partialResults.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            if (matches == null || matches.isEmpty()) return;
            input.setText(matches.get(0));
            input.setSelection(input.getText().length());
        }
        @Override public void onEvent(int eventType, Bundle params) { }
    }

    private static String errorText(int error) {
        switch (error) {
            case SpeechRecognizer.ERROR_AUDIO: return "录音失败，请检查麦克风。";
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS: return "需要麦克风权限才能语音输入。";
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_NETWORK_TIMEOUT: return "语音服务网络不可用，请改用键盘。";
            case SpeechRecognizer.ERROR_NO_MATCH: return "没听清，请再说一次。";
            case SpeechRecognizer.ERROR_RECOGNIZER_BUSY: return "语音识别忙，请稍后再试。";
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT: return "没有听到声音，请重试。";
            case SpeechRecognizer.ERROR_SERVER: return "语音服务暂时不可用，请改用键盘。";
            case SpeechRecognizer.ERROR_CLIENT: return "语音识别已中断，请重试。";
            default: return "语音识别失败，请重试或改用键盘。";
        }
    }

    private TextView text(String value, int size, boolean bold) {
        TextView view = new TextView(activity);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(INK);
        if (bold) view.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        view.setIncludeFontPadding(false);
        return view;
    }

    private GradientDrawable round(int color, int radius, int strokeWidth, int strokeColor) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(radius));
        if (strokeWidth > 0) shape.setStroke(strokeWidth, strokeColor);
        return shape;
    }

    private int dp(int value) {
        return (int) (value * activity.getResources().getDisplayMetrics().density + 0.5f);
    }
}
