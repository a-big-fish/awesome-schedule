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
import androidx.glance.action.Action
import androidx.glance.action.ActionParameters
import androidx.glance.action.actionParametersOf
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetManager
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.ExperimentalGlanceRemoteViewsApi
import androidx.glance.appwidget.GlanceRemoteViews
import androidx.glance.appwidget.SizeMode
import androidx.glance.appwidget.action.ActionCallback
import androidx.glance.appwidget.action.actionRunCallback
import androidx.glance.appwidget.action.actionStartActivity
import androidx.glance.appwidget.lazy.LazyColumn
import androidx.glance.appwidget.lazy.items
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.updateAll
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Box
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.layout.width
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
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.util.Locale

internal data class WidgetOptions(val todo: Boolean = false, val titles: Boolean = false) {
    companion object {
        /** Choices made in the app apply to new widgets until one is configured on its own. */
        private const val FALLBACK = "default"

        private fun prefs(context: Context) =
            context.getSharedPreferences("agenda_widget", Context.MODE_PRIVATE)

        fun read(context: Context, id: Int): WidgetOptions {
            val settings = prefs(context)
            if (!settings.contains("todos:$id") && !settings.contains("titles:$id")) return defaults(context)
            return WidgetOptions(settings.getBoolean("todos:$id", false), settings.getBoolean("titles:$id", false))
        }

        fun defaults(context: Context): WidgetOptions {
            val settings = prefs(context)
            return WidgetOptions(settings.getBoolean("todos:$FALLBACK", false),
                settings.getBoolean("titles:$FALLBACK", false))
        }

        fun save(context: Context, id: Int, value: WidgetOptions) {
            prefs(context).edit().putBoolean("todos:$id", value.todo)
                .putBoolean("titles:$id", value.titles).apply()
        }

        fun saveDefaults(context: Context, value: WidgetOptions) {
            prefs(context).edit().putBoolean("todos:$FALLBACK", value.todo)
                .putBoolean("titles:$FALLBACK", value.titles).apply()
        }

        fun remove(context: Context, ids: IntArray) {
            val edit = prefs(context).edit()
            for (id in ids) edit.remove("todos:$id").remove("titles:$id").remove("week:$id")
            edit.apply()
        }
    }
}

private data class AgendaRow(
    val title: String,
    val priority: Int,
    val manualPriority: Int,
    val order: String,
    val start: Int? = null,
    val end: Int? = null,
    val allDay: Boolean = false,
    val startBeforeToday: Boolean = false,
    val endAfterToday: Boolean = false,
    val deadlineFill: Int = 0,
)
private data class AgendaContent(
    val options: WidgetOptions, val signedIn: Boolean,
    val events: List<AgendaRow> = emptyList(), val todos: List<AgendaRow> = emptyList(),
)

class AgendaModeAction : ActionCallback {
    override suspend fun onAction(context: Context, glanceId: GlanceId, parameters: ActionParameters) {
        val id = GlanceAppWidgetManager(context).getAppWidgetId(glanceId)
        val todo = parameters[Todo] ?: return
        WidgetOptions.save(context, id, WidgetOptions.read(context, id).copy(todo = todo))
        AgendaWidget.refresh(context)
    }

    companion object {
        val Todo = ActionParameters.Key<Boolean>("todo")
    }
}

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
    private val rule = ColorProvider(Color(0xffcbdfdc))
    private val background = ColorProvider(Color(0xffd8eeea))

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
        if (owner == null) return AgendaContent(options, false)
        val snapshot = try {
            OfflineStore.load(context)
        } catch (_: Exception) {
            return AgendaContent(options, false)
        }
        val events = snapshot.optJSONArray("events")
        val scheduled = (0 until (events?.length() ?: 0)).mapNotNull { events?.optJSONObject(it) }
            .filter { it.isNull("completed_at") && it.isNull("cancelled_at") && it.isNull("deleted_at") }
        val profile = snapshot.optJSONObject("profile")
        fun workTime(field: String, default: String): LocalTime = try {
            LocalTime.parse(profile?.optString(field, default) ?: default)
        } catch (_: RuntimeException) {
            LocalTime.parse(default)
        }
        val start = workTime("workday_start", "08:00")
        val end = workTime("workday_end", "18:00")
        val now = Instant.now()
        val today = now.atZone(CalendarProjection.DISPLAY_ZONE).toLocalDate()
        val calendar = CalendarProjection.forDay(scheduled, today, start, end)
            .filter { it.event.isNull("completed_at") }.map { segment ->
            val event = segment.event
            val priority = CalendarPriority.at(segment, now.epochSecond)
            AgendaRow(
                if (options.titles) event.optString("title") else context.getString(R.string.widget_hidden_event),
                priority.effective(), priority.level(), rank(event.optString("priority_order")),
                segment.startMinute, segment.endMinute, event.optBoolean("all_day"),
                segment.before, segment.after, priority.deadlineFill(),
            )
        }
        val due = snapshot.optJSONArray("todos")
        val todos = (0 until (due?.length() ?: 0)).mapNotNull { due?.optJSONObject(it) }
            .filter { it.isNull("completed_at") && it.optString("due_date") <= today.toString()
                      && it.optString("due_date").isNotEmpty() }
            .map { item ->
                AgendaRow(
                    if (options.titles) item.optString("title") else context.getString(R.string.widget_todo_hidden),
                    item.optInt("priority", 10), item.optInt("priority", 10),
                    rank(item.optString("priority_order")),
                )
            }
        if (OfflineStore.prefs(context).getString("user_id", null) != owner)
            return AgendaContent(options, false)
        return AgendaContent(options, true, calendar, todos)
    }

    @OptIn(ExperimentalGlanceRemoteViewsApi::class)
    @JvmStatic fun showFixturePreview(activity: Activity, mode: String) {
        if (!BuildConfig.DEBUG || !BuildConfig.APPLICATION_ID.endsWith(".acceptance")) return
        val density = activity.resources.displayMetrics.density
        val width = (activity.resources.configuration.screenWidthDp - 28).coerceIn(190, 380)
        val height = when (mode) {
            "launcher-widget-compact" -> 64
            "launcher-widget-large" -> 400
            else -> 228
        }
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
                val content = readAgenda(activity, WidgetOptions(mode == "launcher-widget-todos", true))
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
        val openTodos = actionStartActivity(LauncherEntries.intent(context, LauncherEntries.TODOS))
        val voice = actionStartActivity(LauncherEntries.intent(context, LauncherEntries.VOICE))
        val settings = actionStartActivity(Intent(context, AgendaWidgetSettings::class.java)
            .setData(Uri.fromParts("agenda-widget", widgetId.toString(), null))
            .putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, widgetId))
        val compact = size.height.value < 90
        val expanded = size.height.value >= 236
        Column(GlanceModifier.fillMaxSize().background(ImageProvider(R.drawable.widget_surface))
            .padding(horizontal = 12.dp, vertical = if (compact) 4.dp else 8.dp),
            verticalAlignment = if (compact) Alignment.CenterVertically else Alignment.Top) {
            if (compact) {
                val top = (content.events + content.todos).minWithOrNull(
                    compareByDescending<AgendaRow> { it.priority }.thenBy { it.order }.thenBy { it.start ?: 1440 },
                )
                Row(GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Label(R.string.widget_priority_title, context, accent, 13)
                    val title = top?.title ?: context.getString(
                        if (content.signedIn) R.string.widget_empty else R.string.widget_login,
                    )
                    Text(title, GlanceModifier.defaultWeight().clickable(open).padding(horizontal = 7.dp),
                        style = TextStyle(color = ink, fontSize = 14.sp, fontWeight = FontWeight.Bold), maxLines = 1)
                    if (top?.start != null && !top.allDay)
                        Text(time(top.start), style = TextStyle(color = muted, fontSize = 12.sp), maxLines = 1)
                }
            } else {
                Row(GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(context.getString(R.string.widget_title),
                        GlanceModifier.defaultWeight().clickable(open),
                        style = TextStyle(color = ink, fontSize = 17.sp, fontWeight = FontWeight.Bold), maxLines = 1)
                    Text(context.getString(R.string.widget_settings_short),
                        GlanceModifier.clickable(settings).padding(7.dp),
                        style = TextStyle(color = accent, fontSize = 13.sp), maxLines = 1)
                }
                if (!content.signedIn) {
                    Text(context.getString(R.string.widget_login),
                        GlanceModifier.fillMaxWidth().clickable(open).padding(vertical = 5.dp),
                        style = TextStyle(color = muted, fontSize = 13.sp), maxLines = 2)
                } else if (expanded) {
                    val timelineWidth = (size.width.value - 30).coerceAtLeast(120f)
                    if (widgetId == AppWidgetManager.INVALID_APPWIDGET_ID) {
                        // RemoteViews previews outside a launcher cannot bind a scrolling collection.
                        Column(GlanceModifier.defaultWeight().fillMaxWidth()) {
                            ExpandedPreview(context, content, timelineWidth, open, openTodos)
                        }
                    } else {
                        LazyColumn(GlanceModifier.defaultWeight().fillMaxWidth()) {
                            item { Label(R.string.widget_agenda_mode, context, accent, 13) }
                            if (content.events.isEmpty()) item { Label(R.string.widget_agenda_empty, context, muted, 13) }
                            items(content.events) { ScheduleLine(context, it, timelineWidth, open) }
                            item { Spacer(GlanceModifier.height(8.dp)); Label(R.string.widget_todo_mode, context, accent, 13) }
                            if (content.todos.isEmpty()) item { Label(R.string.widget_todo_empty, context, muted, 13) }
                            items(content.todos) { TodoLine(it, openTodos) }
                        }
                    }
                } else {
                    Row(GlanceModifier.fillMaxWidth().padding(bottom = 1.dp)) {
                        Mode(context, R.string.widget_agenda_mode, false, !content.options.todo, widgetId)
                        Spacer(GlanceModifier.width(6.dp))
                        Mode(context, R.string.widget_todo_mode, true, content.options.todo, widgetId)
                    }
                    val rows = if (content.options.todo) content.todos else content.events
                    val selectedAction = if (content.options.todo) openTodos else open
                    val width = (size.width.value - 24).coerceAtLeast(120f)
                    if (rows.isEmpty()) {
                        Label(if (content.options.todo) R.string.widget_todo_empty else R.string.widget_agenda_empty,
                            context, muted, 13)
                    } else if (widgetId != AppWidgetManager.INVALID_APPWIDGET_ID) {
                        LazyColumn(GlanceModifier.defaultWeight().fillMaxWidth()) {
                            items(rows) { row ->
                                if (content.options.todo) TodoLine(row, selectedAction)
                                else ScheduleLine(context, row, width, selectedAction)
                            }
                        }
                    } else {
                        val room = ((size.height.value - 72) / 25).toInt().coerceIn(1, 9)
                        val visible = if (rows.size > room && room > 1) room - 1 else room
                        for (row in rows.take(visible))
                            if (content.options.todo) TodoLine(row, selectedAction)
                            else ScheduleLine(context, row, width, selectedAction)
                        if (rows.size > visible) {
                            Text(context.getString(R.string.widget_more, rows.size - visible),
                                GlanceModifier.clickable(selectedAction),
                                style = TextStyle(color = accent, fontSize = 11.sp), maxLines = 1)
                        }
                    }
                }
                if (expanded) {
                    Row(GlanceModifier.fillMaxWidth().background(background).clickable(voice)
                        .padding(horizontal = 10.dp, vertical = 7.dp), verticalAlignment = Alignment.CenterVertically) {
                        androidx.glance.Image(ImageProvider(R.drawable.ic_mic), null,
                            GlanceModifier.width(18.dp).height(18.dp))
                        Spacer(GlanceModifier.width(6.dp))
                        Label(R.string.widget_record, context, accent, 14)
                    }
                }
            }
        }
    }

    @Composable private fun ExpandedPreview(
        context: Context, content: AgendaContent, width: Float, open: Action, openTodos: Action,
    ) {
        Column(GlanceModifier.fillMaxWidth()) {
            Label(R.string.widget_agenda_mode, context, accent, 13)
            for (event in content.events.take(8)) ScheduleLine(context, event, width, open)
        }
        Spacer(GlanceModifier.height(8.dp))
        Column(GlanceModifier.fillMaxWidth()) {
            Label(R.string.widget_todo_mode, context, accent, 13)
            for (todo in content.todos.take(3)) TodoLine(todo, openTodos)
        }
    }

    @Composable private fun Mode(context: Context, label: Int, todo: Boolean, selected: Boolean, widgetId: Int) {
        var modifier = GlanceModifier.padding(horizontal = 8.dp, vertical = 4.dp)
        if (selected) modifier = modifier.background(background)
        if (widgetId != AppWidgetManager.INVALID_APPWIDGET_ID) modifier = modifier.clickable(
            actionRunCallback<AgendaModeAction>(actionParametersOf(AgendaModeAction.Todo to todo)),
        )
        Text(context.getString(label), modifier,
            style = TextStyle(color = if (selected) accent else muted, fontSize = 12.sp), maxLines = 1)
    }

    @Composable private fun ScheduleLine(context: Context, row: AgendaRow, width: Float, open: Action) {
        val label = if (row.allDay) context.getString(R.string.widget_all_day) else buildString {
            if (row.startBeforeToday) append("‹")
            append(time(row.start ?: 0)).append("–").append(time(row.end ?: 0))
            if (row.endAfterToday) append("›")
        }
        val priorityColor = ColorProvider(Color(CalendarPalette.forPriority(row.manualPriority).accent()))
        val from = if (row.allDay) 0f else ((row.start ?: 0) / 1440f).coerceIn(0f, 1f)
        val until = if (row.allDay) 1f else ((row.end ?: 0) / 1440f).coerceIn(0f, 1f)
        var modifier = GlanceModifier.fillMaxWidth().clickable(open).padding(vertical = 3.dp)
        if (row.deadlineFill != 0) modifier = modifier.background(ColorProvider(Color(row.deadlineFill)))
        Column(modifier) {
            Row(GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(label, GlanceModifier.width(91.dp), style = TextStyle(color = muted, fontSize = 11.sp), maxLines = 1)
                Text(row.title, GlanceModifier.defaultWeight(),
                    style = TextStyle(color = ink, fontSize = 12.sp), maxLines = 1)
            }
            Row(GlanceModifier.fillMaxWidth().height(2.dp).background(rule)) {
                Spacer(GlanceModifier.width((width * from).dp))
                Box(GlanceModifier.width((width * (until - from)).coerceAtLeast(2f).dp).height(2.dp)
                    .background(priorityColor)) {}
            }
        }
    }

    @Composable private fun TodoLine(row: AgendaRow, open: Action) {
        Text("□  " + row.title, GlanceModifier.fillMaxWidth().clickable(open).padding(vertical = 4.dp),
            style = TextStyle(color = ink, fontSize = 13.sp), maxLines = 1)
    }

    @Composable private fun Label(resource: Int, context: Context, color: ColorProvider, size: Int) {
        Text(context.getString(resource), style = TextStyle(color = color, fontSize = size.sp), maxLines = 1)
    }

    private fun rank(order: String): String = if (order.isBlank() || order == "null") "~" else order

    private fun time(minute: Int): String = "%02d:%02d".format(Locale.ROOT, minute / 60, minute % 60)
}
