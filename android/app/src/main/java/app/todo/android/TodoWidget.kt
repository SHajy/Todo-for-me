package app.todo.android

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.view.View
import android.widget.RemoteViews
import kotlin.concurrent.thread

/** Home-screen widget "Bugün": up to 5 titles from /api/v1/tasks/?view=today (graceful when logged out/offline). */
class TodoWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        val pending = goAsync()
        val app = context.applicationContext
        thread {
            try {
                val state = load(app)
                ids.forEach { manager.updateAppWidget(it, render(app, state)) }
            } finally {
                pending.finish()
            }
        }
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action == ACTION_REFRESH) {
            val m = AppWidgetManager.getInstance(context)
            val ids = m.getAppWidgetIds(ComponentName(context, TodoWidget::class.java))
            onUpdate(context, m, ids)
        }
    }

    private sealed interface State {
        data class Tasks(val titles: List<String>) : State
        object LoggedOut : State
        object Offline : State
    }

    private fun load(c: Context): State {
        if (!ApiClient.hasSession(c)) return State.LoggedOut
        val r = ApiClient.get(c, "/api/v1/tasks/?view=today")
        return when {
            r.ok -> State.Tasks(ApiClient.titles(r.body))
            r.code == 401 || r.code == 403 -> State.LoggedOut
            else -> State.Offline
        }
    }

    private fun render(c: Context, state: State): RemoteViews {
        val v = RemoteViews(c.packageName, R.layout.widget_today)
        val rows = intArrayOf(R.id.row1, R.id.row2, R.id.row3, R.id.row4, R.id.row5)
        rows.forEach { v.setViewVisibility(it, View.GONE) }
        v.setViewVisibility(R.id.empty, View.GONE)
        when (state) {
            is State.Tasks -> {
                if (state.titles.isEmpty()) {
                    v.setTextViewText(R.id.empty, c.getString(R.string.widget_empty)); v.setViewVisibility(R.id.empty, View.VISIBLE)
                }
                state.titles.take(rows.size).forEachIndexed { i, t ->
                    v.setTextViewText(rows[i], "•  $t"); v.setViewVisibility(rows[i], View.VISIBLE)
                }
                v.setTextViewText(R.id.count, if (state.titles.isEmpty()) "" else state.titles.size.toString())
            }
            State.LoggedOut -> { v.setTextViewText(R.id.empty, c.getString(R.string.widget_login)); v.setViewVisibility(R.id.empty, View.VISIBLE) }
            State.Offline -> { v.setTextViewText(R.id.empty, c.getString(R.string.widget_offline)); v.setViewVisibility(R.id.empty, View.VISIBLE) }
        }
        val open = Intent(c, MainActivity::class.java).apply {
            data = Uri.parse(Prefs.serverUrl(c) + "/bugun/")
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        v.setOnClickPendingIntent(R.id.root, PendingIntent.getActivity(c, 0, open, flags))
        val refresh = Intent(c, TodoWidget::class.java).setAction(ACTION_REFRESH)
        v.setOnClickPendingIntent(R.id.refresh, PendingIntent.getBroadcast(c, 1, refresh, flags))
        return v
    }

    companion object {
        const val ACTION_REFRESH = "app.todo.android.WIDGET_REFRESH"

        fun requestRefresh(c: Context) {
            c.sendBroadcast(Intent(c, TodoWidget::class.java).setAction(ACTION_REFRESH))
        }
    }
}
