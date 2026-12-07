package xyz.hunaochufang.awesomeinterview

import android.app.Activity
import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.widget.CheckBox
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.TextView

class AgendaWidgetSettings : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val extras = intent
        val id = extras.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID)
        val reply = Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id)
        setResult(RESULT_CANCELED, reply)
        val provider = AppWidgetManager.getInstance(this).getAppWidgetInfo(id)?.provider
        if (provider != ComponentName(this, AgendaWidgetReceiver::class.java)) {
            finish()
            return
        }

        val previous = WidgetOptions.read(this, id)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val scroll = ScrollView(this)
        scroll.addView(root)
        root.setPadding(dp(20), dp(20), dp(20), dp(16))
        if (Build.VERSION.SDK_INT >= 30) {
            window.setDecorFitsSystemWindows(false)
            scroll.setOnApplyWindowInsetsListener { view, insets ->
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
                insets
            }
        }
        setContentView(scroll)
        root.addView(TextView(this).apply {
            setText(R.string.widget_settings)
            setTextColor(0xff172b38.toInt())
            textSize = 25f
        })
        root.addView(TextView(this).apply {
            setText(R.string.widget_options_hint)
            setTextColor(0xff52646b.toInt())
            setPadding(0, dp(8), 0, dp(10))
        })
        val modes = RadioGroup(this).apply { orientation = RadioGroup.VERTICAL }
        val schedule = choice(R.string.widget_agenda_mode)
        val todos = choice(R.string.widget_todo_mode)
        modes.addView(schedule)
        modes.addView(todos)
        modes.check(if (previous.todo) todos.id else schedule.id)
        root.addView(modes)
        val titles = CheckBox(this).apply {
            setText(R.string.widget_privacy)
            isChecked = previous.titles
            minHeight = dp(48)
        }
        root.addView(titles)
        root.addView(NativeButtons.make(this, getString(R.string.widget_save), NativeButtons.Role.PRIMARY).apply {
            setOnClickListener {
                WidgetOptions.save(this@AgendaWidgetSettings, id, WidgetOptions(modes.checkedRadioButtonId == todos.id, titles.isChecked))
                AgendaWidget.refresh(this@AgendaWidgetSettings)
                setResult(RESULT_OK, reply)
                finish()
            }
        })
        root.addView(NativeButtons.make(this, getString(R.string.widget_cancel), NativeButtons.Role.TEXT).apply {
            setOnClickListener { finish() }
        })
    }

    private fun choice(label: Int) = RadioButton(this).apply {
        id = View.generateViewId()
        setText(label)
        minHeight = dp(48)
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density + .5f).toInt()
}
