package xyz.hunaochufang.awesomeinterview;

import android.appwidget.AppWidgetManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.graphics.drawable.Icon;
import android.util.Log;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Launcher shortcuts only carry an allowlisted navigation action. */
final class LauncherEntries {
    static final String TODAY = "xyz.hunaochufang.awesomeinterview.OPEN_TODAY";
    static final String ADD = "xyz.hunaochufang.awesomeinterview.OPEN_ADD";
    static final String TODOS = "xyz.hunaochufang.awesomeinterview.OPEN_TODOS";
    static final String VOICE = "xyz.hunaochufang.awesomeinterview.OPEN_VOICE";
    static final String PLAZA = "xyz.hunaochufang.awesomeinterview.OPEN_PLAZA";

    private LauncherEntries() { }

    static Intent intent(Context context, String action) {
        return new Intent(context, MainActivity.class).setAction(action)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP |
                        Intent.FLAG_ACTIVITY_SINGLE_TOP);
    }

    static void publish(Context context) {
        ShortcutManager launcher = context.getSystemService(ShortcutManager.class);
        if (launcher == null) return;
        List<ShortcutInfo> shortcuts = Arrays.asList(
                shortcut(context, "today", TODAY, R.string.shortcut_today, R.drawable.nav_calendar),
                shortcut(context, "add", ADD, R.string.shortcut_add, R.drawable.nav_add),
                shortcut(context, "plaza", PLAZA, R.string.shortcut_plaza, R.drawable.nav_notes));
        try {
            int count = Math.min(launcher.getMaxShortcutCountPerActivity(), shortcuts.size());
            if (count > 0) launcher.setDynamicShortcuts(new ArrayList<>(shortcuts.subList(0, count)));
        } catch (IllegalStateException | IllegalArgumentException error) {
            Log.w("LauncherEntries", "Could not register launcher shortcuts", error);
        }
    }

    /**
     * Ask the launcher to place the agenda widget.
     *
     * @return true when the launcher accepted the request, false when the caller must
     *         explain how to add the widget by hand.
     */
    static boolean pinAgenda(Context context) {
        AppWidgetManager manager = AppWidgetManager.getInstance(context);
        try {
            return manager.isRequestPinAppWidgetSupported()
                    && manager.requestPinAppWidget(new ComponentName(context, AgendaWidgetReceiver.class), null, null);
        } catch (RuntimeException error) {
            Log.w("LauncherEntries", "Unable to pin agenda widget", error);
            return false;
        }
    }

    // Navigation vectors are white masks. A self-contained backdrop keeps them legible on any launcher.
    private static Icon shortcutIcon(Context context, int icon) {
        int size = Math.round(48 * context.getResources().getDisplayMetrics().density);
        android.graphics.Bitmap bitmap = android.graphics.Bitmap.createBitmap(size, size, android.graphics.Bitmap.Config.ARGB_8888);
        android.graphics.Canvas canvas = new android.graphics.Canvas(bitmap);
        android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        paint.setColor(NativeScheduleUi.TEAL);
        canvas.drawCircle(size / 2f, size / 2f, size / 2f, paint);
        android.graphics.drawable.Drawable glyph = context.getDrawable(icon).mutate();
        int inset = size / 5;
        glyph.setBounds(inset, inset, size - inset, size - inset);
        glyph.draw(canvas);
        return Icon.createWithBitmap(bitmap);
    }

    private static ShortcutInfo shortcut(Context context, String id, String action, int label, int icon) {
        return new ShortcutInfo.Builder(context, id).setShortLabel(context.getString(label))
                .setIcon(shortcutIcon(context, icon)).setIntent(intent(context, action)).build();
    }
}
