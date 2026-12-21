package app.todo.android.widget

import android.content.Context
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.GlanceTheme
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.action.actionStartActivity
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.updateAll
import androidx.glance.background
import androidx.glance.layout.Column
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.padding
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import app.todo.android.MainActivity
import app.todo.android.R
import app.todo.android.todo
import app.todo.core.Lists
import app.todo.core.Rec
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.time.LocalDate

/** Home-screen widget "Bugün": overdue and today's tasks, read straight from the local database (works offline). */
class TodayWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val today = LocalDate.now()
        val (overdue, now) = withContext(Dispatchers.IO) {
            val tasks = context.todo.store.liveOf("tasks.task")
            Lists.overdue(tasks, today) to Lists.today(tasks, today)
        }
        provideContent { GlanceTheme { Content(context, overdue, now) } }
    }

    @Composable
    private fun Content(ctx: Context, overdue: List<Rec>, today: List<Rec>) {
        val open = actionStartActivity<MainActivity>()
        Column(GlanceModifier.fillMaxSize().background(GlanceTheme.colors.widgetBackground).padding(12.dp).clickable(open)) {
            Text(ctx.getString(R.string.widget_title) + "  " + (overdue.size + today.size),
                style = TextStyle(color = GlanceTheme.colors.primary, fontWeight = FontWeight.Bold, fontSize = 16.sp))
            if (overdue.isEmpty() && today.isEmpty())
                Text(ctx.getString(R.string.widget_empty), GlanceModifier.padding(top = 8.dp), style = TextStyle(color = GlanceTheme.colors.onSurface, fontSize = 13.sp))
            (overdue.map { it to true } + today.map { it to false }).take(7).forEach { (t, late) ->
                Text(t.str("title"), GlanceModifier.fillMaxWidth().padding(top = 4.dp), maxLines = 1,
                    style = TextStyle(color = if (late) ColorProvider(androidx.compose.ui.graphics.Color(0xFFC81E3A)) else GlanceTheme.colors.onSurface, fontSize = 14.sp))
            }
        }
    }

    companion object {
        suspend fun refresh(ctx: Context) { try { TodayWidget().updateAll(ctx) } catch (e: Exception) { /* no widget placed */ } }
    }
}

class TodayWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = TodayWidget()
}
