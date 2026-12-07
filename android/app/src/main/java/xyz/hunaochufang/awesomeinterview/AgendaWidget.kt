package xyz.hunaochufang.awesomeinterview

import android.app.Activity
import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.util.Log
import android.view.Gravity
import android.widget.LinearLayout
import android.widget.TextView
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.DpSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.ImageProvider
import androidx.glance.LocalSize
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetManager
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.ExperimentalGlanceRemoteViewsApi
import androidx.glance.appwidget.GlanceRemoteViews
import androidx.glance.appwidget.SizeMode
import androidx.glance.appwidget.action.actionStartActivity
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.updateAll
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalDate
import java.time.LocalTime
import java.time.format.DateTimeFormatter

internal data class WidgetOptions(val week: Boolean = false, val titles: Boolean = false) {
    companion object {
        private fun prefs(context: Context) =
            context.getSharedPreferences("agenda_widget", Context.MODE_PRIVATE)

        fun read(context: Context, id: Int): WidgetOptions {
            val settings = prefs(context)
            return WidgetOptions(settings.getBoolean("week:$id", false), settings.getBoolean("titles:$id", false))
        }

        fun save(context: Context, id: Int, value: WidgetOptions) {
            prefs(context).edit().putBoolean("week:$id", value.week)
                .putBoolean("titles:$id", value.titles).apply()
        }

        fun remove(context: Context, ids: IntArray) {
            val edit = prefs(context).edit()
            for (id in ids) edit.remove("week:$id").remove("titles:$id")
            edit.apply()
        }
    }
}

private data class AgendaRow(val time: String, val title: String)
private data class AgendaContent(val options: WidgetOptions, val signedIn: Boolean, val rows: List<AgendaRow>)

class AgendaWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = AgendaWidget

    override fun onDeleted(context: Context, appWidgetIds: IntArray) {
        WidgetOptions.remove(context, appWidgetIds)
        super.onDeleted(context, appWidgetIds)
    }
}

object AgendaWidget : GlanceAppWidget() {
    override val sizeMode: SizeMode = SizeMode.Exact
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val revision = MutableStateFlow(0L)
    private val ink = ColorProvider(Color(0xff172b38))
    private val muted = ColorProvider(Color(0xff52646b))
    private val accent = ColorProvider(Color(0xff00696c))
    private val dayFormat = DateTimeFormatter.ofPattern("M/d")

    @JvmStatic fun refresh(context: Context) {
        val app = context.applicationContext
        scope.launch {
            try {
                val manager = AppWidgetManager.getInstance(app)
                if (manager.getAppWidgetIds(ComponentName(app, AgendaWidgetReceiver::class.java)).isEmpty())
                    return@launch
                revision.update { it + 1 }
                updateAll(app)
            } catch (error: Exception) {
                Log.w("AgendaWidget", "Unable to refresh widget", error)
            }
        }
    }

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val widgetId = GlanceAppWidgetManager(context).getAppWidgetId(id)
        val initial = withContext(Dispatchers.IO) { readAgenda(context, WidgetOptions.read(context, widgetId)) }
        provideContent {
            val generation by revision.collectAsState()
            val content by produceState(initial, generation, LocalDate.now(CalendarProjection.DISPLAY_ZONE)) {
                value = withContext(Dispatchers.IO) { readAgenda(context, WidgetOptions.read(context, widgetId)) }
            }
            Agenda(context, widgetId, content)
        }
    }

    private fun readAgenda(context: Context, options: WidgetOptions): AgendaContent {
        val owner = OfflineStore.prefs(context).getString("user_id", null)
        if (owner == null) return AgendaContent(options, false, emptyList())
        val snapshot = try {
            OfflineStore.load(context)
        } catch (_: Exception) {
            return AgendaContent(options, false, emptyList())
        }
        val events = snapshot.optJSONArray("events")
        val scheduled = (0 until (events?.length() ?: 0)).mapNotNull { events?.optJSONObject(it) }
            .filter { it.isNull("completed_at") && it.isNull("abandoned_at") }
        val profile = snapshot.optJSONObject("profile")
        fun workTime(field: String, default: String): LocalTime = try {
            LocalTime.parse(profile?.optString(field, default) ?: default)
        } catch (_: RuntimeException) {
            LocalTime.parse(default)
        }
        val start = workTime("workday_start", "08:00")
        val end = workTime("workday_end", "18:00")
        val today = LocalDate.now(CalendarProjection.DISPLAY_ZONE)
        val rows = (0 until if (options.week) 7 else 1).flatMap { offset ->
            val day = today.plusDays(offset.toLong())
            CalendarProjection.forDay(scheduled, day, start, end).map { segment ->
                val time = if (segment.event.optBoolean("all_day")) context.getString(R.string.widget_all_day)
                    else "%02d:%02d".format(java.util.Locale.ROOT, segment.startMinute / 60, segment.startMinute % 60)
                AgendaRow(if (options.week) day.format(dayFormat) + "  " + time else time,
                    if (options.titles) segment.event.optString("title", context.getString(R.string.widget_hidden_event))
                    else context.getString(R.string.widget_hidden_event))
            }
        }
        if (OfflineStore.prefs(context).getString("user_id", null) != owner)
            return AgendaContent(options, false, emptyList())
        return AgendaContent(options, true, rows)
    }

    @OptIn(ExperimentalGlanceRemoteViewsApi::class)
    @JvmStatic fun showFixturePreview(activity: Activity, week: Boolean, titles: Boolean) {
        if (!BuildConfig.DEBUG || !BuildConfig.APPLICATION_ID.endsWith(".acceptance")) return
        val density = activity.resources.displayMetrics.density
        val width = (activity.resources.configuration.screenWidthDp - 28).coerceIn(190, 380)
        val height = if (week) 200 else 155
        val panel = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(0xffe4efed.toInt())
            addView(TextView(activity).apply {
                text = "桌面组件预览 · 合成日程"
                setPadding(0, 0, 0, (12 * density).toInt())
                setTextColor(0xff172b38.toInt())
                textSize = 16f
            })
        }
        activity.setContentView(panel)
        scope.launch {
            try {
                val content = readAgenda(activity, WidgetOptions(week, titles))
                val preview = GlanceRemoteViews().compose(activity, DpSize(width.dp, height.dp)) {
                    Agenda(activity, AppWidgetManager.INVALID_APPWIDGET_ID, content)
                }
                withContext(Dispatchers.Main) {
                    if (!activity.isDestroyed) {
                        panel.addView(preview.remoteViews.apply(activity, panel), LinearLayout.LayoutParams(
                            (width * density).toInt(), (height * density).toInt()))
                    }
                }
            } catch (error: Exception) {
                Log.e("AgendaWidget", "Could not render the acceptance preview", error)
            }
        }
    }

    @Composable private fun Agenda(context: Context, widgetId: Int, content: AgendaContent) {
        val size = LocalSize.current
        val open = actionStartActivity(LauncherEntries.intent(context, LauncherEntries.TODAY))
        val settings = actionStartActivity(Intent(context, AgendaWidgetSettings::class.java)
            .setData(Uri.fromParts("agenda-widget", widgetId.toString(), null))
            .putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, widgetId))
        val period = context.getString(if (content.options.week) R.string.widget_week else R.string.widget_today)
        val room = ((size.height.value - 78) / 27).toInt().coerceIn(1, 6)
        Column(GlanceModifier.fillMaxSize().background(ImageProvider(R.drawable.widget_surface))
            .padding(horizontal = 13.dp, vertical = 9.dp)) {
            Row(GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(context.getString(R.string.widget_title),
                    modifier = GlanceModifier.defaultWeight().clickable(open),
                    style = TextStyle(color = ink, fontSize = 17.sp, fontWeight = FontWeight.Bold), maxLines = 1)
                Text(context.getString(R.string.widget_settings_short), GlanceModifier.clickable(settings).padding(7.dp),
                    style = TextStyle(color = accent, fontSize = 13.sp))
            }
            if (!content.signedIn || content.rows.isEmpty()) {
                Text(if (content.signedIn) context.getString(R.string.widget_empty)
                    else context.getString(R.string.widget_login),
                    GlanceModifier.fillMaxWidth().clickable(open).padding(top = 8.dp),
                    style = TextStyle(color = muted, fontSize = 13.sp), maxLines = 2)
            } else {
                Text(context.getString(R.string.widget_summary, period, content.rows.size),
                    GlanceModifier.fillMaxWidth().clickable(open),
                    style = TextStyle(color = muted, fontSize = 12.sp), maxLines = 1)
                Spacer(GlanceModifier.height(4.dp))
                for (row in content.rows.take(room)) {
                    Text(row.time + "   " + row.title,
                        GlanceModifier.fillMaxWidth().clickable(open).padding(vertical = 3.dp),
                        style = TextStyle(color = ink, fontSize = 13.sp), maxLines = 1)
                }
                if (content.rows.size > room && size.height.value >= 140) {
                    Text(context.getString(R.string.widget_more, content.rows.size - room),
                        GlanceModifier.fillMaxWidth().clickable(open),
                        style = TextStyle(color = accent, fontSize = 11.sp), maxLines = 1)
                }
            }
        }
    }
}
