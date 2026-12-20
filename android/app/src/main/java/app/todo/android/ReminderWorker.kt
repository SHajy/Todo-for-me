package app.todo.android

import android.content.Context
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale
import java.util.concurrent.TimeUnit

/**
 * Polls the server every ~15 minutes.
 * 1. GET /api/v1/reminders/due/  (a bare array of {id,title}); each id is announced once.
 * 2. If that endpoint does not exist (404) fall back to ONE daily summary built from
 *    /api/v1/tasks/?view=today and ?view=overdue after 08:00.
 */
class ReminderWorker(ctx: Context, params: WorkerParameters) : Worker(ctx, params) {
    override fun doWork(): Result {
        val c = applicationContext
        if (!Prefs.notificationsEnabled(c) || !ApiClient.hasSession(c)) return Result.success()
        val due = ApiClient.get(c, "/api/v1/reminders/due/")
        when {
            due.ok -> announceDue(c, due.body)
            due.code == 404 -> dailySummary(c)
            due.code == -1 -> return Result.retry()
        }
        TodoWidget.requestRefresh(c)
        return Result.success()
    }

    private fun announceDue(c: Context, body: String) {
        val seen = Prefs.seen(c)
        for ((id, title) in ApiClient.tasks(body)) {
            if (seen.add(id)) NotificationHelper.notify(c, id.hashCode(), title, c.getString(R.string.notif_due))
        }
        Prefs.setSeen(c, seen)
    }

    private fun dailySummary(c: Context) {
        val day = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())
        if (Prefs.summaryDay(c) == day || Calendar.getInstance().get(Calendar.HOUR_OF_DAY) < 8) return
        val today = ApiClient.get(c, "/api/v1/tasks/?view=today")
        val late = ApiClient.get(c, "/api/v1/tasks/?view=overdue")
        if (!today.ok && !late.ok) return
        val titles = ApiClient.titles(late.body) + ApiClient.titles(today.body)
        Prefs.setSummaryDay(c, day)
        if (titles.isEmpty()) return
        NotificationHelper.notify(c, 1001, c.getString(R.string.notif_summary_title, titles.size), titles.take(3).joinToString(", "))
    }

    companion object {
        private const val NAME = "todo-reminders"

        fun schedule(c: Context) {
            val wm = WorkManager.getInstance(c)
            if (!Prefs.notificationsEnabled(c)) { wm.cancelUniqueWork(NAME); return }
            val req = PeriodicWorkRequestBuilder<ReminderWorker>(15, TimeUnit.MINUTES)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
            wm.enqueueUniquePeriodicWork(NAME, ExistingPeriodicWorkPolicy.UPDATE, req)
        }
    }
}
