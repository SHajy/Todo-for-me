package app.todo.android

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** WorkManager survives reboots by itself; this just makes sure the schedule exists after an app update. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        ReminderWorker.schedule(context)
    }
}
