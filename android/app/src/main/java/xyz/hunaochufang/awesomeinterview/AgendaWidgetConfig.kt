package xyz.hunaochufang.awesomeinterview

import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.Context

/**
 * Java-side bridge for the in-app widget configuration sheet.
 *
 * The sheet edits every placed widget at once and remembers the same choice for widgets
 * added later, so a launcher that cannot pin widgets is not a dead end.
 */
object AgendaWidgetConfig {
    @JvmStatic fun ids(context: Context): IntArray = AppWidgetManager.getInstance(context)
        .getAppWidgetIds(ComponentName(context, AgendaWidgetReceiver::class.java))

    @JvmStatic fun todo(context: Context): Boolean = current(context).todo

    @JvmStatic fun titles(context: Context): Boolean = current(context).titles

    @JvmStatic fun save(context: Context, todo: Boolean, titles: Boolean) {
        val value = WidgetOptions(todo, titles)
        for (id in ids(context)) WidgetOptions.save(context, id, value)
        WidgetOptions.saveDefaults(context, value)
        AgendaWidget.refresh(context)
    }

    private fun current(context: Context): WidgetOptions {
        val placed = ids(context)
        return if (placed.isEmpty()) WidgetOptions.defaults(context) else WidgetOptions.read(context, placed[0])
    }
}
