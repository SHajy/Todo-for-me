package app.todo.android.notify

import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import app.todo.android.MainActivity
import app.todo.android.R
import app.todo.android.data.Snapshot
import app.todo.android.todo
import app.todo.core.Clock
import app.todo.core.Rec
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

/** Local, offline reminders: one AlarmManager alarm per pending reminder (rebuilt whenever the data changes). */
object Reminders {
    const val CHANNEL = "reminders"
    const val EXTRA_REMINDER = "reminder"
    private const val MAX_ALARMS = 60

    fun ensureChannel(ctx: Context) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CHANNEL, ctx.getString(R.string.channel_reminders), NotificationManager.IMPORTANCE_HIGH))
    }

    private fun intent(ctx: Context, uuid: String) = PendingIntent.getBroadcast(
        ctx, uuid.hashCode(), Intent(ctx, ReminderReceiver::class.java).setAction("remind:$uuid").putExtra(EXTRA_REMINDER, uuid),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

    @Synchronized
    fun reschedule(ctx: Context, snap: Snapshot) {
        val am = ctx.getSystemService(AlarmManager::class.java)
        val prefs = ctx.todo.prefs
        val now = Clock.nowTs()
        val due = snap.live("reminders.reminder").filter { r ->
            r.bool("use_in_app") && r.strOrNull("seen_at") == null && (r.strOrNull("remind_at") ?: "") > now &&
                snap.task(r.strOrNull("task"))?.let { !it.isTrashed && it.str("status") != "done" } == true
        }.sortedBy { it.str("remind_at") }.take(MAX_ALARMS)
        val old = prefs.getStringSet("alarms", emptySet()).orEmpty()
        val keep = due.map { it.uuid }.toSet()
        (old - keep).forEach { am.cancel(intent(ctx, it)) }
        for (r in due) am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, Clock.parse(r.str("remind_at")).toEpochMilli(), intent(ctx, r.uuid))
        prefs.edit().putStringSet("alarms", keep).apply()
    }

    fun notify(ctx: Context, r: Rec, taskTitle: String, taskUuid: String) {
        ensureChannel(ctx)
        val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java).putExtra("task", taskUuid),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val n = NotificationCompat.Builder(ctx, CHANNEL).setSmallIcon(R.drawable.ic_stat_check).setContentTitle(taskTitle)
            .setContentText(ctx.getString(R.string.notif_due)).setContentIntent(open).setAutoCancel(true).build()
        try { ctx.getSystemService(NotificationManager::class.java).notify(r.uuid.hashCode(), n) } catch (e: SecurityException) { /* permission denied */ }
    }
}

class ReminderReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val uuid = intent.getStringExtra(Reminders.EXTRA_REMINDER) ?: return
        val app = ctx.todo
        val pending = goAsync()
        app.scope.launch(Dispatchers.IO) {
            try {
                val r = app.store.get("reminders.reminder", uuid)
                val t = r?.strOrNull("task")?.let { app.store.get("tasks.task", it) }
                if (r != null && !r.isTombstone && r.strOrNull("seen_at") == null && t != null && !t.isTombstone && t.str("status") != "done") {
                    Reminders.notify(ctx, r, t.str("title"), t.uuid)
                    app.services.markReminderSeen(uuid)
                }
            } finally { pending.finish() }
        }
    }
}

/** Starting the process is enough: TodoApp reschedules all alarms from the database. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) { ctx.todo }
}
