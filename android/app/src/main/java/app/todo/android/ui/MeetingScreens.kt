package app.todo.android.ui

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.AttachFile
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import app.todo.android.R
import app.todo.android.TodoApp
import app.todo.core.Clock
import app.todo.core.Rec
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

private fun local(m: Rec): LocalDateTime? = m.strOrNull("starts_at")?.let { Clock.parse(it).atZone(ZoneId.systemDefault()).toLocalDateTime() }

@Composable
fun MeetingsScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    val fmt = DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM, FormatStyle.SHORT)
    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(R.string.meetings), onBack = nav::back) {
            IconButton(onClick = {
                app.scope.launch(Dispatchers.IO) {
                    val rec = app.meetings.saveMeeting(null, mapOf("title" to "", "starts_at" to Clock.ts(java.time.Instant.now().plusSeconds(3600))))
                    withContext(Dispatchers.Main) { nav.go("meeting/${rec.uuid}") }
                }
            }) { Icon(Icons.Filled.Add, stringResource(R.string.add)) }
        }
        if (snap.meetings.isEmpty()) Empty(stringResource(R.string.empty_meetings)) else LazyColumn {
            items(snap.meetings, key = { it.uuid }) { m ->
                ListItem(headlineContent = { Text(m.str("title").ifBlank { stringResource(R.string.untitled) }) },
                    supportingContent = { Text(listOfNotNull(local(m)?.format(fmt), m.str("location").ifBlank { null }).joinToString(" · ")) },
                    modifier = Modifier.clickable { nav.go("meeting/${m.uuid}") })
            }
        }
    }
}

@Composable
fun MeetingDetailScreen(app: TodoApp, nav: Nav, id: String) {
    val snap by app.repo.snapshot.collectAsState()
    val ctx = LocalContext.current
    val m = snap.get("meetings.meeting", id)
    if (m == null || m.isTrashed) { Column(Modifier.fillMaxSize()) { Bar("", onBack = nav::back); Empty(stringResource(R.string.not_found)) }; return }
    var dateDlg by remember { mutableStateOf(false) }
    var timeDlg by remember { mutableStateOf(false) }
    var preview by remember { mutableStateOf(false) }
    val at = local(m)
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        uris.forEach { u -> attachUri(app, ctx, id, u) }
    }
    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(R.string.meeting), onBack = nav::back) {
            IconButton(onClick = { pick.launch(arrayOf("*/*")) }) { Icon(Icons.Filled.AttachFile, stringResource(R.string.attach)) }
            IconButton(onClick = { app.writeMeetings { deleteMeeting(id) }; nav.back() }) { Icon(Icons.Filled.Delete, stringResource(R.string.delete)) }
        }
        Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom = 32.dp)) {
            AutoSaveField(id, m.str("title"), stringResource(R.string.title), true) { v -> app.writeMeetings { saveMeeting(id, mapOf("title" to v)) } }
            ButtonRow {
                TextButton(onClick = { dateDlg = true }) { Text(at?.toLocalDate()?.format(DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM)) ?: stringResource(R.string.no_date)) }
                TextButton(onClick = { timeDlg = true }) { Text(at?.toLocalTime()?.format(DateTimeFormatter.ofPattern("HH:mm")) ?: stringResource(R.string.no_time)) }
            }
            AutoSaveField(id to "l", m.str("location"), stringResource(R.string.location), true) { v -> app.writeMeetings { saveMeeting(id, mapOf("location" to v)) } }
            AutoSaveField(id to "p", m.str("participants"), stringResource(R.string.participants), false) { v -> app.writeMeetings { saveMeeting(id, mapOf("participants" to v)) } }
            AutoSaveField(id to "a", m.str("agenda"), stringResource(R.string.agenda), false) { v -> app.writeMeetings { saveMeeting(id, mapOf("agenda" to v)) } }
            ButtonRow { TextButton(onClick = { preview = !preview }) { Text(stringResource(if (preview) R.string.edit else R.string.preview)) } }
            if (preview) MarkdownText(m.str("notes"), Modifier.padding(16.dp))
            else AutoSaveField(id to "n", m.str("notes"), stringResource(R.string.meeting_notes), false) { v -> app.writeMeetings { saveMeeting(id, mapOf("notes" to v)) } }
            RecorderSection(app, id)
            SectionLabel(stringResource(R.string.attachments))
            snap.attachments(id).forEach { a -> AttachmentRow(app, snap.blobBySha(a.str("sha256")), a) }
        }
    }
    if (dateDlg) DatePickerDlg(at?.toLocalDate(), { dateDlg = false }) { d -> dateDlg = false; setStart(app, id, d, at?.toLocalTime() ?: LocalTime.of(9, 0)) }
    if (timeDlg) TimePickerDlg(at?.toLocalTime(), { timeDlg = false }) { t -> timeDlg = false; setStart(app, id, at?.toLocalDate() ?: LocalDate.now(), t) }
}

private fun setStart(app: TodoApp, id: String, d: LocalDate, t: LocalTime) {
    val inst = LocalDateTime.of(d, t).atZone(ZoneId.systemDefault()).toInstant()
    app.writeMeetings { saveMeeting(id, mapOf("starts_at" to Clock.ts(inst))) }
}

fun attachUri(app: TodoApp, ctx: android.content.Context, meeting: String, u: Uri) {
    val cr = ctx.contentResolver
    val name = cr.query(u, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null } ?: "file"
    val mime = cr.getType(u)
    app.writeMeetings { cr.openInputStream(u)?.let { attach(meeting, name, mime, it) } }
}

@Composable
private fun AttachmentRow(app: TodoApp, blob: Rec?, a: Rec) {
    val ctx = LocalContext.current
    val file = app.meetings.blobFile(a.str("sha256"))
    val present = file.exists()
    val mime = blob?.str("content_type")?.ifBlank { null } ?: "application/octet-stream"
    fun uri() = FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", file)
    ListItem(headlineContent = { Text(a.str("original_name")) },
        supportingContent = { Text(if (present) "${a.str("kind")} · ${a.long("size") / 1024} KB" else stringResource(R.string.not_downloaded)) },
        modifier = Modifier.clickable(enabled = present) {
            ctx.startActivity(Intent.createChooser(Intent(Intent.ACTION_VIEW).setDataAndType(uri(), mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), null))
        },
        trailingContent = {
            Row {
                if (present) IconButton({ ctx.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType(mime).putExtra(Intent.EXTRA_STREAM, uri()).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), null)) }) { Icon(Icons.Filled.Share, stringResource(R.string.share)) }
                IconButton({ app.writeMeetings { deleteAttachment(a.uuid) } }) { Icon(Icons.Filled.Delete, stringResource(R.string.delete)) }
            }
        })
}

/** Audio recording with a consent notice. The file is stored locally, registered as a blob and travels to the PC on sync. */
@Composable
private fun RecorderSection(app: TodoApp, meeting: String) {
    val ctx = LocalContext.current
    val recorder = remember { AudioRecorder(ctx) }
    var recording by remember { mutableStateOf(false) }
    var consent by remember { mutableStateOf(false) }
    var secs by remember { mutableStateOf(0L) }
    val perm = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok -> if (ok) consent = true }
    LaunchedEffect(recording) { while (recording) { secs = recorder.elapsedSeconds; delay(500) } }
    androidx.compose.runtime.DisposableEffect(Unit) { onDispose { if (recorder.isRecording) recorder.cancel() } }
    SectionLabel(stringResource(R.string.recording))
    ButtonRow {
        if (!recording) Button(onClick = {
            if (androidx.core.content.ContextCompat.checkSelfPermission(ctx, Manifest.permission.RECORD_AUDIO) == android.content.pm.PackageManager.PERMISSION_GRANTED) consent = true
            else perm.launch(Manifest.permission.RECORD_AUDIO)
        }) { Icon(Icons.Filled.Mic, null); Text(stringResource(R.string.record)) }
        else Button(onClick = {
            recording = false
            recorder.stop()?.let { f ->
                val name = "${LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH.mm"))}.m4a"
                app.writeMeetings { f.inputStream().use { attach(meeting, name, "audio/mp4", it) }; f.delete() }
            }
        }) { Icon(Icons.Filled.Stop, null); Text("${stringResource(R.string.stop)}  %d:%02d".format(secs / 60, secs % 60)) }
    }
    if (consent) AlertDialog(onDismissRequest = { consent = false }, title = { Text(stringResource(R.string.record_consent_title)) },
        text = { Text(stringResource(R.string.record_consent)) },
        confirmButton = { TextButton({ consent = false; recording = recorder.start() }) { Text(stringResource(R.string.record_start)) } },
        dismissButton = { TextButton({ consent = false }) { Text(stringResource(R.string.cancel)) } })
}
