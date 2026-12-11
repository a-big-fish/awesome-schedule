package xyz.hunaochufang.awesomeinterview;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.widget.FrameLayout;
import android.widget.ImageButton;

/** Floating voice entry. Dragging before the hold starts never opens the microphone. */
final class NativeVoiceButton extends ImageButton {
    interface Capture {
        boolean start(float y);
        void move(float y);
        void finish();
        void cancel();
    }

    private enum Gesture { IDLE, PRESSED, DRAGGING, RECORDING, UNAVAILABLE }

    private static final float DEFAULT_X = 1;
    private static final float DEFAULT_Y = 1;
    private final FrameLayout area;
    private final Capture capture;
    private final SharedPreferences position;
    private final String keyX, keyY;
    private final int margin;
    private final int touchSlop;
    private final Runnable startHold = this::startCapture;
    private Gesture gesture = Gesture.IDLE;
    private float downX, downY, startX, startY, fractionX, fractionY;

    NativeVoiceButton(FrameLayout area, Capture capture) {
        this(area, capture, "voice", DEFAULT_X, DEFAULT_Y);
    }

    /**
     * @param keyPrefix preference prefix so two floating entries keep separate positions
     * @param defaultX  horizontal fraction, 0 is left and 1 is right
     * @param defaultY  vertical fraction, 0 is top and 1 is bottom
     */
    NativeVoiceButton(FrameLayout area, Capture capture, String keyPrefix, float defaultX, float defaultY) {
        super(area.getContext());
        this.area = area;
        this.capture = capture;
        position = getContext().getSharedPreferences("calendar-controls", Context.MODE_PRIVATE);
        keyX = keyPrefix + "_x";
        keyY = keyPrefix + "_y";
        fractionX = clamp(position.getFloat(keyX, defaultX), 0, 1);
        fractionY = clamp(position.getFloat(keyY, defaultY), 0, 1);
        touchSlop = ViewConfiguration.get(getContext()).getScaledTouchSlop();
        margin = dp(12);

        GradientDrawable circle = new GradientDrawable();
        circle.setShape(GradientDrawable.OVAL);
        circle.setColor(0xffddf5f3);
        circle.setStroke(dp(1), 0xff9acbca);
        setBackground(new RippleDrawable(ColorStateList.valueOf(0x30007A7F), circle, null));
        setImageResource(R.drawable.ic_mic);
        setScaleType(ScaleType.CENTER_INSIDE);
        setPadding(dp(13), dp(13), dp(13), dp(13));
        setElevation(dp(4));
        setStateListAnimator(null);
        setContentDescription("按住麦克风说话，拖动可调整位置");
        setVisibility(GONE);
        area.addView(this, new FrameLayout.LayoutParams(dp(52), dp(52), Gravity.TOP | Gravity.LEFT));
        area.addOnLayoutChangeListener((view, l, t, r, b, oldL, oldT, oldR, oldB) -> restorePosition());
        addOnLayoutChangeListener((view, l, t, r, b, oldL, oldT, oldR, oldB) -> restorePosition());
    }

    @Override public boolean onTouchEvent(MotionEvent event) {
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                cancelGesture();
                downX = event.getRawX();
                downY = event.getRawY();
                startX = getTranslationX();
                startY = getTranslationY();
                gesture = Gesture.PRESSED;
                setPressed(true);
                postDelayed(startHold, 320);
                return true;
            case MotionEvent.ACTION_MOVE:
                float dx = event.getRawX() - downX;
                float dy = event.getRawY() - downY;
                if (gesture == Gesture.PRESSED && Math.hypot(dx, dy) > touchSlop) {
                    removeCallbacks(startHold);
                    setPressed(false);
                    gesture = Gesture.DRAGGING;
                }
                if (gesture == Gesture.DRAGGING) {
                    setTranslationX(clamp(startX + dx, margin, margin + travelX()));
                    setTranslationY(clamp(startY + dy, margin, margin + travelY()));
                } else if (gesture == Gesture.RECORDING) {
                    capture.move(event.getRawY());
                }
                return true;
            case MotionEvent.ACTION_UP:
                Gesture completed = gesture;
                gesture = Gesture.IDLE;
                removeCallbacks(startHold);
                setPressed(false);
                if (completed == Gesture.DRAGGING) {
                    savePosition();
                } else if (completed == Gesture.RECORDING) {
                    capture.finish();
                } else if (completed == Gesture.PRESSED) {
                    performClick();
                }
                return true;
            case MotionEvent.ACTION_CANCEL:
                cancelGesture();
                return true;
            default:
                return true;
        }
    }

    private void startCapture() {
        if (gesture == Gesture.PRESSED && isShown()) {
            gesture = capture.start(downY) ? Gesture.RECORDING : Gesture.UNAVAILABLE;
        }
    }

    void cancelGesture() {
        if (gesture == Gesture.IDLE) return;
        Gesture cancelled = gesture;
        gesture = Gesture.IDLE;
        removeCallbacks(startHold);
        setPressed(false);
        if (cancelled == Gesture.RECORDING) capture.cancel();
        if (cancelled == Gesture.DRAGGING) restorePosition();
    }

    @Override protected void onVisibilityChanged(View changedView, int visibility) {
        super.onVisibilityChanged(changedView, visibility);
        if (visibility != VISIBLE && startHold != null) cancelGesture();
    }

    private void restorePosition() {
        if (gesture == Gesture.DRAGGING) return;
        setTranslationX(margin + travelX() * fractionX);
        setTranslationY(margin + travelY() * fractionY);
    }

    private void savePosition() {
        if (travelX() > 0) fractionX = clamp((getTranslationX() - margin) / travelX(), 0, 1);
        if (travelY() > 0) fractionY = clamp((getTranslationY() - margin) / travelY(), 0, 1);
        position.edit().putFloat(keyX, fractionX).putFloat(keyY, fractionY).apply();
    }

    private int travelX() { return Math.max(0, area.getWidth() - getWidth() - 2 * margin); }
    private int travelY() { return Math.max(0, area.getHeight() - getHeight() - 2 * margin); }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }
}
