package app.todo.android.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Checkbox
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import app.todo.android.R
import app.todo.android.TodoApp
import app.todo.android.data.Snapshot
import app.todo.core.Clock
import app.todo.core.Rec
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

@Composable
private fun AddRow(hint: String, onAdd: (String) -> Unit) {
    var text by remember { mutableStateOf("") }
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
        OutlinedTextField(text, { text = it }, Modifier.weight(1f), placeholder = { Text(hint) }, singleLine = true)
        IconButton(onClick = { if (text.isNotBlank()) { onAdd(text); text = "" } }) { Icon(Icons.Filled.Add, stringResource(R.string.add)) }
    }
}

@Composable
fun Subtasks(app: TodoApp, nav: Nav, t: Rec, snap: Snapshot) {
    SectionLabel(stringResource(R.string.subtasks))
    snap.tasks.filter { it.strOrNull("parent") == t.uuid }.sortedBy { it.dbl("order") }.forEach { s ->
        val done = s.str("status") == "done"
        Row(Modifier.fillMaxWidth().clickable { nav.openTask(s.uuid) }.padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Checkbox(done, { app.write { if (done) uncomplete(s.uuid) else complete(s.uuid) } })
            Text(s.str("title"), color = if (done) androidx.compose.material3.MaterialTheme.colorScheme.onSurfaceVariant else androidx.compose.material3.MaterialTheme.colorScheme.onSurface)
        }
    }
    AddRow(stringResource(R.string.add_subtask)) { app.write { addSubtask(t.uuid, it) } }
}

@Composable
fun ChecklistSection(app: TodoApp, t: Rec, snap: Snapshot) {
    SectionLabel(stringResource(R.string.checklist))
    snap.checklist(t.uuid).forEach { c ->
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Checkbox(c.bool("done"), { app.write { toggleChecklist(c) } })
            Text(c.str("text"), Modifier.weight(1f))
            IconButton({ app.write { deleteChecklist(c.uuid) } }, Modifier.size(32.dp)) { Icon(Icons.Filled.Close, stringResource(R.string.delete), Modifier.size(16.dp)) }
        }
    }
    AddRow(stringResource(R.string.add_item)) { app.write { addChecklist(t.uuid, it) } }
}

@Composable
fun RemindersSection(app: TodoApp, t: Rec, snap: Snapshot) {
    SectionLabel(stringResource(R.string.reminders))
    val fmt = DateTimeFormatter.ofLocalizedDateTime(FormatStyle.SHORT)
    snap.reminders(t.uuid).forEach { r ->
        Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            val at = r.strOrNull("remind_at")?.let { Clock.parse(it).atZone(ZoneId.systemDefault()).format(fmt) } ?: stringResource(R.string.no_date)
            Text("$at  (-${r.long("minutes_before")} ${stringResource(R.string.minutes_short)})", Modifier.weight(1f))
            IconButton({ app.write { deleteReminder(r.uuid) } }, Modifier.size(32.dp)) { Icon(Icons.Filled.Close, stringResource(R.string.delete), Modifier.size(16.dp)) }
        }
    }
    if (t.strOrNull("due_date") == null) Text(stringResource(R.string.reminder_needs_date), Modifier.padding(horizontal = 16.dp), style = androidx.compose.material3.MaterialTheme.typography.bodySmall)
    else ButtonRow {
        for ((label, min) in listOf("0" to 0L, "10" to 10L, "60" to 60L, "1440" to 1440L)) FilterChip(false, { app.write { addReminder(t.uuid, min) } }, { Text(if (min == 0L) stringResource(R.string.at_time) else "-$label") })
    }
}

@Composable
fun CommentsSection(app: TodoApp, t: Rec, snap: Snapshot) {
    SectionLabel(stringResource(R.string.comments))
    snap.comments(t.uuid).forEach { c ->
        Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 2.dp), verticalAlignment = Alignment.Top) {
            Column(Modifier.weight(1f)) {
                Text(c.str("body"))
                Text(c.strOrNull("created_at")?.let { Clock.parse(it).atZone(ZoneId.systemDefault()).format(DateTimeFormatter.ofLocalizedDateTime(FormatStyle.SHORT)) } ?: "",
                    style = androidx.compose.material3.MaterialTheme.typography.bodySmall, color = androidx.compose.material3.MaterialTheme.colorScheme.onSurfaceVariant)
            }
            IconButton({ app.write { deleteComment(c.uuid) } }, Modifier.size(32.dp)) { Icon(Icons.Filled.Close, stringResource(R.string.delete), Modifier.size(16.dp)) }
        }
    }
    AddRow(stringResource(R.string.add_comment)) { app.write { addComment(t.uuid, it) } }
}

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun LabelPicker(app: TodoApp, t: Rec, snap: Snapshot) {
    if (snap.labels.isEmpty()) return
    SectionLabel(stringResource(R.string.labels))
    androidx.compose.foundation.layout.FlowRow(Modifier.padding(horizontal = 16.dp), horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp)) {
        val mine = t.list("labels")
        snap.labels.forEach { l ->
            FilterChip(l.uuid in mine, { app.write { updateTask(t.uuid, mapOf("labels" to if (l.uuid in mine) mine - l.uuid else mine + l.uuid)) } }, { Text("@" + l.str("name")) })
        }
    }
}
