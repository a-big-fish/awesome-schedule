package xyz.hunaochufang.awesomeinterview;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.view.animation.DecelerateInterpolator;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Full-screen hold-to-talk presentation. */
final class NativeVoiceCapture {
    interface Host {
        void onReleased();
        void onCancelled();
    }

    private static final int BLUE_TOP = 0x00FFFFFF;
    private static final int BLUE_MID = 0xFF5B93FF;
    private static final int BLUE_BOTTOM = 0xFF2F63E9;
    private static final int RED_MID = 0xFFFF8B8B;
    private static final int RED_BOTTOM = 0xFFFF4D6D;

    private final Context context;
    private final FrameLayout container;
    private final Host host;
    private final FrameLayout overlay;
    private final TextView title;
    private final TextView hint;
    private final TextView processing;
    private final Waveform waveform;
    private final float density;
    private boolean active;
    private boolean cancel;
    private float startY;

    NativeVoiceCapture(Context context, FrameLayout container, Host host) {
        this.context = context;
        this.container = container;
        this.host = host;
        this.density = context.getResources().getDisplayMetrics().density;

        overlay = new FrameLayout(context);
        overlay.setClickable(false);
        overlay.setFocusable(false);
        overlay.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        overlay.setElevation(dp(20));
        overlay.setVisibility(View.GONE);
        overlay.setBackground(gradient(BLUE_MID, BLUE_BOTTOM));

        LinearLayout content = new LinearLayout(context);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setGravity(Gravity.CENTER_HORIZONTAL);
        content.setPadding(dp(30), 0, dp(30), dp(70));
        FrameLayout.LayoutParams contentParams = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        overlay.addView(content, contentParams);

        ImageView mic = new ImageView(context);
        mic.setImageResource(R.drawable.ic_mic);
        mic.setColorFilter(Color.WHITE);
        mic.setAlpha(0.92f);
        LinearLayout.LayoutParams micParams = new LinearLayout.LayoutParams(dp(30), dp(30));
        micParams.bottomMargin = dp(18);
        content.addView(mic, micParams);

        title = new TextView(context);
        title.setText("松手转写，上滑取消");
        title.setTextColor(Color.WHITE);
        title.setTextSize(17);
        title.setGravity(Gravity.CENTER);
        title.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL));
        content.addView(title, new LinearLayout.LayoutParams(-1, -2));

        waveform = new Waveform(context);
        LinearLayout.LayoutParams waveParams = new LinearLayout.LayoutParams(-1, dp(64));
        waveParams.topMargin = dp(22);
        content.addView(waveform, waveParams);

        hint = new TextView(context);
        hint.setText("试着说： " + NativeQuickRecord.SPEECH_EXAMPLE);
        hint.setTextColor(0xCCFFFFFF);
        hint.setTextSize(13);
        hint.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams hintParams = new LinearLayout.LayoutParams(-1, -2);
        hintParams.topMargin = dp(10);
        content.addView(hint, hintParams);
        processing = new TextView(context);
        processing.setTextColor(0xE6FFFFFF);
        processing.setTextSize(12);
        processing.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams processingParams = new LinearLayout.LayoutParams(-1, -2);
        processingParams.topMargin = dp(8);
        content.addView(processing, processingParams);

        container.addView(overlay, new FrameLayout.LayoutParams(-1, -1));
        overlay.bringToFront();
    }

    void begin(float y, boolean cloud) {
        if (active) return;
        active = true;
        cancel = false;
        startY = y;
        processing.setText(cloud ? "松手后经应用服务器发送至百度云转写，失败时使用本机转写"
                : "未登录时使用本机转写");
        overlay.bringToFront();
        overlay.setVisibility(View.VISIBLE);
        overlay.setAlpha(0f);
        overlay.animate().alpha(1f).setDuration(140).setInterpolator(new DecelerateInterpolator()).start();
        applyCancelState(false);
        waveform.start();
        overlay.performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS);
    }

    void move(float y) {
        if (!active) return;
        boolean next = startY - y > dp(68);
        if (next != cancel) {
            cancel = next;
            applyCancelState(cancel);
            overlay.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY);
        }
    }

    void finish() {
        if (!active) return;
        active = false;
        waveform.stop();
        overlay.animate().cancel();
        overlay.setVisibility(View.GONE);
        if (cancel) host.onCancelled();
        else host.onReleased();
    }

    void reset() {
        if (!active) return;
        active = false;
        cancel = false;
        waveform.stop();
        overlay.animate().cancel();
        overlay.setVisibility(View.GONE);
        overlay.setAlpha(0f);
    }

    boolean isActive() {
        return active;
    }

    void setLevel(float level) {
        waveform.setLevel(level);
    }

    private void applyCancelState(boolean cancelled) {
        overlay.setBackground(gradient(cancelled ? RED_MID : BLUE_MID, cancelled ? RED_BOTTOM : BLUE_BOTTOM));
        title.setText(cancelled ? "松手取消" : "松手转写，上滑取消");
        hint.setText(cancelled ? "已进入取消区" : "试着说： " + NativeQuickRecord.SPEECH_EXAMPLE);
        hint.setTextColor(cancelled ? 0xFFFFE1E6 : Color.WHITE);
    }

    private GradientDrawable gradient(int middle, int bottom) {
        GradientDrawable drawable = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{BLUE_TOP, 0x225B93FF, middle, bottom});
        drawable.setGradientType(GradientDrawable.LINEAR_GRADIENT);
        return drawable;
    }

    private int dp(int value) {
        return (int) (value * density + 0.5f);
    }

    /** Lightweight native waveform; no third-party dependency. */
    private final class Waveform extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();
        private ValueAnimator animator;
        private float phase;
        private float level;
        private float targetLevel;

        Waveform(Context context) {
            super(context);
            paint.setColor(Color.WHITE);
            paint.setStyle(Paint.Style.FILL);
        }

        /** Start in the quiet state; bars only move after real audio arrives. */
        void start() {
            stopAnimation();
            level = 0f;
            targetLevel = 0f;
            invalidate();
        }

        void setLevel(float value) {
            targetLevel = Math.max(0f, Math.min(1f, value));
            if (targetLevel > 0.06f) {
                if (animator == null) startAnimation();
            } else if (targetLevel < 0.015f && animator != null) {
                stopAnimation();
            }
            invalidate();
        }

        private void startAnimation() {
            animator = ValueAnimator.ofFloat(0f, (float) (Math.PI * 2));
            animator.setDuration(900);
            animator.setRepeatCount(ValueAnimator.INFINITE);
            animator.setRepeatMode(ValueAnimator.RESTART);
            animator.addUpdateListener(a -> {
                phase = (float) a.getAnimatedValue();
                invalidate();
            });
            animator.start();
        }

        private void stopAnimation() {
            if (animator != null) {
                animator.cancel();
                animator = null;
            }
            phase = 0f;
        }

        void stop() {
            stopAnimation();
            level = 0f;
            targetLevel = 0f;
            invalidate();
        }

        @Override protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            level += (targetLevel - level) * 0.35f;
            boolean speaking = level > 0.035f;
            int bars = 34;
            float gap = getWidth() / (float) bars;
            float barWidth = Math.max(2f * dp(1), gap * 0.28f);
            float centerY = getHeight() / 2f;
            for (int i = 0; i < bars; i++) {
                float height;
                if (speaking) {
                    float wave = (float) Math.abs(Math.sin(phase + i * 0.62));
                    height = getHeight() * (0.10f + 0.68f * level * (0.35f + 0.65f * wave));
                } else {
                    // Quiet idle: a still, faint baseline instead of a perpetual shimmer.
                    height = getHeight() * (0.055f + 0.035f * (float) Math.abs(Math.sin(i * 0.7)));
                }
                float left = i * gap + (gap - barWidth) / 2f;
                rect.set(left, centerY - height / 2f, left + barWidth, centerY + height / 2f);
                paint.setAlpha(speaking ? (int) (120 + 130 * level) : 55);
                canvas.drawRoundRect(rect, barWidth / 2f, barWidth / 2f, paint);
            }
        }
    }
}
