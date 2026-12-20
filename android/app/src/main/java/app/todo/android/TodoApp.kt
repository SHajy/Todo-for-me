package app.todo.android

import android.app.Application
import android.content.Context
import app.todo.android.data.MeetingServices
import app.todo.android.data.Repo
import app.todo.android.data.RoomStore
import app.todo.android.data.Services
import app.todo.android.data.TodoDb
import app.todo.android.notify.Reminders
import app.todo.android.sync.SyncManager
import app.todo.android.sync.SyncScheduler
import app.todo.core.LocalOps
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import java.io.File
import java.util.UUID

/** Process-wide singletons (no DI framework: the object graph is small). */
class TodoApp : Application() {
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    lateinit var db: TodoDb; private set
    lateinit var store: RoomStore; private set
    lateinit var repo: Repo; private set
    lateinit var services: Services; private set
    lateinit var meetings: MeetingServices; private set
    lateinit var sync: SyncManager; private set
    lateinit var deviceId: String; private set
    val prefs get() = getSharedPreferences("prefs", Context.MODE_PRIVATE)

    override fun onCreate() {
        super.onCreate()
        db = TodoDb.open(this)
        store = RoomStore(db)
        deviceId = prefs.getString("device_id", null) ?: UUID.randomUUID().toString().also { prefs.edit().putString("device_id", it).apply() }
        val ops = LocalOps(store, deviceId)
        repo = Repo(db, scope)
        services = Services(ops) { repo.snapshot.value }
        meetings = MeetingServices(ops, { repo.snapshot.value }, File(filesDir, "blobs"))
        themeFlow.value = prefs.getString("theme", "system") ?: "system"
        sync = SyncManager(this)
        SyncScheduler.schedulePeriodic(this)
        scope.launch { repo.snapshot.collect { Reminders.reschedule(this@TodoApp, it) } }
        sync.watchNetwork()
    }

    /** Runs a write on the IO dispatcher and then nudges the widget and background sync. */
    fun write(block: Services.() -> Unit) {
        scope.launch(Dispatchers.IO) {
            services.block()
            app.todo.android.widget.TodayWidget.refresh(this@TodoApp)
        }
    }

    fun writeMeetings(block: MeetingServices.() -> Unit) { scope.launch(Dispatchers.IO) { meetings.block() } }

    val themeFlow = kotlinx.coroutines.flow.MutableStateFlow("system")

    fun setTheme(mode: String) { prefs.edit().putString("theme", mode).apply(); themeFlow.value = mode }

    var deviceName: String
        get() = prefs.getString("device_name", null) ?: android.os.Build.MODEL ?: "Android"
        set(v) { prefs.edit().putString("device_name", v).apply() }
}

val Context.todo: TodoApp get() = applicationContext as TodoApp
