package app.todo.android

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ListItem
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import app.todo.android.ui.TodoTheme
import app.todo.android.ui.attachUri
import app.todo.core.Clock
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

/**
 * Share target. Text becomes a quick-add task right away; files, images and audio open a chooser
 * to attach them to a meeting (existing or new).
 */
class ShareActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val app = todo
        val uris = streams(intent)
        val text = intent.getStringExtra(Intent.EXTRA_TEXT)
        if (uris.isEmpty()) {
            if (text.isNullOrBlank()) { finish(); return }
            val line = (intent.getStringExtra(Intent.EXTRA_SUBJECT)?.takeIf { it.isNotBlank() && text.startsWith("http") }?.let { "$it $text" } ?: text).lineSequence().first { it.isNotBlank() }
            app.scope.launch(Dispatchers.IO) {
                val ok = app.services.quickAdd(line.take(500)) != null
                runOnUiThread { Toast.makeText(this@ShareActivity, if (ok) R.string.share_added else R.string.share_failed, Toast.LENGTH_SHORT).show(); finish() }
            }
            return
        }
        setContent {
            val snap by app.repo.snapshot.collectAsState()
            val theme by app.themeFlow.collectAsState()
            TodoTheme(theme) {
                AlertDialog(onDismissRequest = { finish() }, title = { Text(stringResource(R.string.share_attach_to)) }, text = {
                    LazyColumn {
                        item { ListItem(headlineContent = { Text(stringResource(R.string.new_meeting)) }, modifier = Modifier.clickable { attach(null, uris) }) }
                        items(snap.meetings.take(30), key = { it.uuid }) { m ->
                            ListItem(headlineContent = { Text(m.str("title").ifBlank { stringResource(R.string.untitled) }) }, modifier = Modifier.clickable { attach(m.uuid, uris) })
                        }
                    }
                }, confirmButton = {}, dismissButton = { TextButton(onClick = { finish() }) { Text(stringResource(R.string.cancel)) } })
            }
        }
    }

    private fun attach(meeting: String?, uris: List<Uri>) {
        val app = todo
        app.scope.launch(Dispatchers.IO) {
            val id = meeting ?: app.meetings.saveMeeting(null, mapOf("title" to getString(R.string.shared_files), "starts_at" to Clock.nowTs())).uuid
            uris.forEach { attachUri(app, this@ShareActivity, id, it) }
            runOnUiThread { Toast.makeText(this@ShareActivity, R.string.share_added, Toast.LENGTH_SHORT).show(); finish() }
        }
    }

    @Suppress("DEPRECATION")
    private fun streams(i: Intent): List<Uri> {
        fun one(): Uri? = if (Build.VERSION.SDK_INT >= 33) i.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java) else i.getParcelableExtra(Intent.EXTRA_STREAM)
        return when (i.action) {
            Intent.ACTION_SEND -> listOfNotNull(one())
            Intent.ACTION_SEND_MULTIPLE ->
                (if (Build.VERSION.SDK_INT >= 33) i.getParcelableArrayListExtra(Intent.EXTRA_STREAM, Uri::class.java) else i.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM)).orEmpty()
            else -> emptyList()
        }
    }
}
