package app.todo.android.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Repeat
import androidx.compose.material.icons.filled.Schedule
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.SwipeToDismissBox
import androidx.compose.material3.SwipeToDismissBoxValue
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.rememberSwipeToDismissBoxState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.todo.android.R
import app.todo.android.data.Snapshot
import app.todo.core.Lists
import app.todo.core.Rec
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.Locale

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Bar(title: String, onBack: (() -> Unit)? = null, actions: @Composable () -> Unit = {}) {
    TopAppBar(
        title = { Text(title, style = MaterialTheme.typography.titleLarge, maxLines = 1, overflow = TextOverflow.Ellipsis) },
        navigationIcon = { if (onBack != null) IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.back)) } },
        actions = { actions() },
    )
}

@Composable
fun Empty(text: String, modifier: Modifier = Modifier) {
    Box(modifier.fillMaxSize().padding(32.dp), contentAlignment = Alignment.Center) {
        Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyLarge)
    }
}

@Composable
fun SectionLabel(text: String, color: Color = MaterialTheme.colorScheme.onSurfaceVariant) {
    Text(text.uppercase(Locale.getDefault()), color = color, style = MaterialTheme.typography.labelMedium,
        modifier = Modifier.padding(start = 16.dp, end = 16.dp, top = 16.dp, bottom = 4.dp))
}

@Composable
fun Chip(text: String, fg: Color = MaterialTheme.colorScheme.onSurfaceVariant, bg: Color = MaterialTheme.colorScheme.surfaceVariant) {
    Surface(color = bg, shape = RoundedCornerShape(6.dp)) {
        Text(text, color = fg, style = MaterialTheme.typography.labelMedium, modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp), maxLines = 1)
    }
}

fun dateText(d: LocalDate, today: LocalDate = LocalDate.now()): String = when (d) {
    today -> ""
    else -> d.format(DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM))
}

@Composable
fun dueLabel(t: Rec, today: LocalDate): Pair<String, Boolean>? {
    val d = Lists.due(t) ?: return null
    val time = t.strOrNull("due_time")?.take(5)
    val base = when (d) { today -> stringResource(R.string.today); today.plusDays(1) -> stringResource(R.string.tomorrow); else -> dateText(d, today) }
    return (if (time != null) "$base $time" else base) to (d < today)
}

/** One task line: priority-coloured circle, title, meta chips; swipe right = complete, left = snooze to tomorrow. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TaskRow(t: Rec, snap: Snapshot, today: LocalDate, onOpen: () -> Unit, onComplete: () -> Unit, onSnooze: () -> Unit, onToggle: (() -> Unit)? = null) {
    val done = t.str("status") == "done"
    val state = rememberSwipeToDismissBoxState(confirmValueChange = { v ->
        when (v) {
            SwipeToDismissBoxValue.StartToEnd -> onComplete()
            SwipeToDismissBoxValue.EndToStart -> onSnooze()
            else -> {}
        }
        false // the row leaves (or moves) because the data changes, not because the swipe state is kept
    })
    SwipeToDismissBox(state, enableDismissFromStartToEnd = !done, enableDismissFromEndToStart = !done, backgroundContent = {
        val dir = state.dismissDirection
        val (bg, label) = when (dir) {
            SwipeToDismissBoxValue.StartToEnd -> extra.ok to stringResource(R.string.complete)
            SwipeToDismissBoxValue.EndToStart -> MaterialTheme.colorScheme.primary to stringResource(R.string.snooze_tomorrow)
            else -> Color.Transparent to ""
        }
        Row(Modifier.fillMaxSize().background(bg).padding(horizontal = 20.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = if (dir == SwipeToDismissBoxValue.StartToEnd) Arrangement.Start else Arrangement.End) {
            Text(label, color = Color.White, style = MaterialTheme.typography.labelLarge)
        }
    }) {
        Surface(color = MaterialTheme.colorScheme.background) {
            Row(Modifier.fillMaxWidth().clickable(onClick = onOpen).padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.Top) {
                val pc = extra.priority(t.long("priority").toInt())
                IconButton(onClick = { if (done) onToggle?.invoke() else onComplete() }, Modifier.size(32.dp)) {
                    Box(Modifier.size(22.dp), contentAlignment = Alignment.Center) {
                        androidx.compose.foundation.Canvas(Modifier.size(22.dp)) {
                            if (done) drawCircle(pc) else drawCircle(pc, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.dp.toPx()))
                        }
                        if (done) Icon(Icons.Filled.Check, null, tint = MaterialTheme.colorScheme.background, modifier = Modifier.size(14.dp))
                    }
                }
                Spacer(Modifier.width(8.dp))
                Column(Modifier.weight(1f)) {
                    Text(t.str("title"), style = MaterialTheme.typography.bodyLarge, maxLines = 2, overflow = TextOverflow.Ellipsis,
                        textDecoration = if (done) TextDecoration.LineThrough else null,
                        color = if (done) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface)
                    TaskMeta(t, snap, today)
                }
            }
        }
    }
}

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun TaskMeta(t: Rec, snap: Snapshot, today: LocalDate) {
    val due = dueLabel(t, today)
    val project = snap.project(t.strOrNull("project"))
    val labels = t.list("labels").mapNotNull { snap.labelNames[it] }
    val subs = snap.tasks.count { it.strOrNull("parent") == t.uuid }
    val rec = (t.fields["recurrence"] as? Map<*, *>)?.isNotEmpty() == true
    if (due == null && project == null && labels.isEmpty() && subs == 0 && !rec) return
    androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp),
        modifier = Modifier.padding(top = 4.dp)) {
        due?.let { (txt, overdue) ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.Schedule, null, Modifier.size(13.dp), tint = if (overdue) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
                Spacer(Modifier.width(3.dp))
                Text(txt, style = MaterialTheme.typography.bodySmall, fontWeight = if (overdue) FontWeight.SemiBold else null,
                    color = if (overdue) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        if (rec) Icon(Icons.Filled.Repeat, null, Modifier.size(14.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
        project?.let { Chip(it.str("name"), MaterialTheme.colorScheme.onPrimaryContainer, MaterialTheme.colorScheme.primaryContainer) }
        labels.forEach { Chip("@$it") }
        if (subs > 0) Chip("$subs ${stringResource(R.string.subtasks_short)}")
    }
}

@Composable
fun TaskList(tasks: List<Rec>, snap: Snapshot, today: LocalDate, nav: Nav, app: app.todo.android.TodoApp, modifier: Modifier = Modifier,
             header: @Composable () -> Unit = {}) {
    LazyColumn(modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 96.dp)) {
        item { header() }
        items(count = tasks.size, key = { tasks[it].uuid }) { i ->
            val t = tasks[i]
            TaskRow(t, snap, today, { nav.openTask(t.uuid) }, { app.write { complete(t.uuid) } },
                { app.write { snooze(t.uuid, LocalDate.now().plusDays(1)) } }, { app.write { uncomplete(t.uuid) } })
        }
    }
}
