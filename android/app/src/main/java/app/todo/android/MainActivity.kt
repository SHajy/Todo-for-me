package app.todo.android

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import app.todo.android.notify.Reminders
import app.todo.android.ui.AppRoot
import app.todo.android.ui.TodoTheme
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue

class MainActivity : AppCompatActivity() {
    private var openTask by mutableStateOf<String?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Reminders.ensureChannel(this)
        openTask = intent.getStringExtra("task")
        setContent {
            val app = todo
            val theme by app.themeFlow.collectAsState()
            val askNotif = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
            androidx.compose.runtime.LaunchedEffect(Unit) {
                if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
                    askNotif.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
            TodoTheme(theme) { AppRoot(app, openTask) { openTask = null } }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        openTask = intent.getStringExtra("task")
    }

    override fun onStart() {
        super.onStart()
        todo.sync.syncSoon() // sync on app open
    }
}
