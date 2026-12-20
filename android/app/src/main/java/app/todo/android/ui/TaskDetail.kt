package app.todo.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Timer
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import app.todo.android.R
import app.todo.android.TodoApp
import app.todo.core.QuickAdd
import kotlinx.coroutines.delay
import java.time.LocalDate
import java.time.LocalTime
import java.time.format.DateTimeFormatter

/** Text field that saves itself 600 ms after the last keystroke. */
@Composable
fun AutoSaveField(key: Any, value: String, label: String, singleLine: Boolean, onSave: (String) -> Unit) {
    var text by remember(key) { mutableStateOf(value) }
    LaunchedEffect(text) { if (text != value) { delay(600); onSave(text) } }
    OutlinedTextField(text, { text = it }, Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp), label = { Text(label) }, singleLine = singleLine, minLines = if (singleLine) 1 else 3)
}

@Composable
fun TaskDetailScreen(app: TodoApp, nav: Nav, id: String) {
    val snap by app.repo.snapshot.collectAsState()
    val t = snap.task(id)
    if (t == null || t.isTrashed) { Column(Modifier.fillMaxSize()) { Bar("", onBack = nav::back); Empty(stringResource(R.string.not_found)) }; return }
    var dateDlg by remember { mutableStateOf(false) }
    var timeDlg by remember { mutableStateOf(false) }
    val done = t.str("status") == "done"
    val due = t.strOrNull("due_date")?.let(LocalDate::parse)
    val time = t.strOrNull("due_time")?.let(LocalTime::parse)
    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(R.string.task), onBack = nav::back) {
            IconButton(onClick = { app.prefs.edit().putString("focus_task", id).apply(); nav.go("focus") }) { Icon(Icons.Filled.Timer, stringResource(R.string.focus)) }
            IconButton(onClick = { app.write { delete(id) }; nav.back() }) { Icon(Icons.Filled.Delete, stringResource(R.string.delete)) }
        }
        Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom = 32.dp)) {
            AutoSaveField(id, t.str("title"), stringResource(R.string.title), true) { v -> if (v.isNotBlank()) app.write { updateTask(id, mapOf("title" to v.trim())) } }
            ButtonRow {
                FilterChip(done, { app.write { if (done) uncomplete(id) else complete(id) } }, { Text(stringResource(if (done) R.string.completed else R.string.complete)) },
                    leadingIcon = { Icon(Icons.Filled.Check, null) })
                for (p in 1..4) FilterChip(t.long("priority").toInt() == p, { app.write { updateTask(id, mapOf("priority" to p.toLong())) } }, { Text("P$p") })
            }
            ButtonRow {
                TextButton(onClick = { dateDlg = true }) { Text(due?.format(DateTimeFormatter.ofLocalizedDate(java.time.format.FormatStyle.MEDIUM)) ?: stringResource(R.string.no_date)) }
                TextButton(onClick = { timeDlg = true }, enabled = due != null) { Text(time?.format(DateTimeFormatter.ofPattern("HH:mm")) ?: stringResource(R.string.no_time)) }
                if (due != null) TextButton(onClick = { app.write { updateTask(id, mapOf("due_date" to null, "due_time" to null)) } }) { Text(stringResource(R.string.clear)) }
            }
            ButtonRow {
                Choice(snap.project(t.strOrNull("project"))?.str("name") ?: stringResource(R.string.no_project),
                    listOf(stringResource(R.string.no_project) to null as String?) + snap.projects.map { it.str("name") to it.uuid },
                    { p -> app.write { updateTask(id, mapOf("project" to p, "section" to null)) } })
                RecurrenceChoice(app, t)
            }
            LabelPicker(app, t, snap)
            AutoSaveField(id to "d", t.str("description"), stringResource(R.string.description), false) { v -> app.write { updateTask(id, mapOf("description" to v)) } }
            Subtasks(app, nav, t, snap)
            ChecklistSection(app, t, snap)
            RemindersSection(app, t, snap)
            CommentsSection(app, t, snap)
        }
    }
    if (dateDlg) DatePickerDlg(due, { dateDlg = false }) { d -> dateDlg = false; app.write { updateTask(id, mapOf("due_date" to d.toString())) } }
    if (timeDlg) TimePickerDlg(time, { timeDlg = false }) { tm -> timeDlg = false; app.write { updateTask(id, mapOf("due_time" to tm.format(DateTimeFormatter.ofPattern("HH:mm:ss")))) } }
}

@Composable
private fun RecurrenceChoice(app: TodoApp, t: app.todo.core.Rec) {
    val rule = t.fields["recurrence"] as? Map<*, *>
    val label = if (rule.isNullOrEmpty()) stringResource(R.string.no_repeat) else t.str("recurrence_text").ifBlank { rule?.get("freq").toString() }
    val presets = listOf(R.string.no_repeat to "", R.string.daily to "her gün", R.string.weekly to "her hafta", R.string.monthly to "her ay", R.string.yearly to "her yıl",
        R.string.weekdays to "her iş günü").map { (r, txt) -> stringResource(r) to txt }
    Choice(label, presets, { txt ->
        val parsed = QuickAdd.parse(txt, LocalDate.now())
        app.write { updateTask(t.uuid, mapOf("recurrence" to parsed.recurrence, "recurrence_text" to parsed.recurrenceText)) }
    })
}
