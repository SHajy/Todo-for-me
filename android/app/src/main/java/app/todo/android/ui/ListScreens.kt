package app.todo.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DeleteForever
import androidx.compose.material.icons.filled.RestoreFromTrash
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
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
import app.todo.android.data.Snapshot
import app.todo.core.FilterEval
import app.todo.core.FilterQuery
import app.todo.core.FilterSyntaxError
import app.todo.core.Lists
import app.todo.core.LiteProject
import app.todo.core.Rec
import java.time.LocalDate

class Section(val title: String?, val tasks: List<Rec>, val danger: Boolean = false)

@Composable
fun SectionedList(sections: List<Section>, snap: Snapshot, today: LocalDate, nav: Nav, app: TodoApp, empty: String) {
    val shown = sections.filter { it.tasks.isNotEmpty() }
    if (shown.isEmpty()) { Empty(empty); return }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 96.dp)) {
        for (sec in shown) {
            if (sec.title != null) item(key = "h-${sec.title}") {
                SectionLabel("${sec.title} (${sec.tasks.size})", if (sec.danger) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
            }
            items(sec.tasks, key = { it.uuid }) { t ->
                TaskRow(t, snap, today, { nav.openTask(t.uuid) }, { app.write { complete(t.uuid) } },
                    { app.write { snooze(t.uuid, LocalDate.now().plusDays(1)) } }, { app.write { uncomplete(t.uuid) } })
            }
        }
    }
}

/** Bugün (overdue in red on top, then today / my day) and Yaklaşan (next 7 days grouped by date). */
@Composable
fun TodayScreen(app: TodoApp, nav: Nav, upcoming: Boolean) {
    val snap by app.repo.snapshot.collectAsState()
    val today = LocalDate.now()
    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(if (upcoming) R.string.tab_upcoming else R.string.tab_today)) {
            IconButton(onClick = { nav.go("search") }) { Icon(Icons.Filled.Search, stringResource(R.string.search)) }
        }
        Row(Modifier.padding(horizontal = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(!upcoming, { nav.tab("today") }, { Text(stringResource(R.string.tab_today)) })
            FilterChip(upcoming, { nav.go("upcoming") }, { Text(stringResource(R.string.tab_upcoming)) })
        }
        val sections = if (!upcoming) listOf(
            Section(stringResource(R.string.overdue), Lists.overdue(snap.tasks, today), danger = true),
            Section(stringResource(R.string.tab_today), Lists.today(snap.tasks, today)),
        ) else Lists.upcoming(snap.tasks, today).groupBy { Lists.due(it)!! }.toSortedMap().map { (d, l) ->
            Section(if (d == today.plusDays(1)) stringResource(R.string.tomorrow) else dateText(d, today), l)
        }
        SectionedList(sections, snap, today, nav, app, stringResource(R.string.empty_today))
    }
}

@Composable
fun InboxScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(R.string.tab_inbox)) { IconButton(onClick = { nav.go("search") }) { Icon(Icons.Filled.Search, stringResource(R.string.search)) } }
        SectionedList(listOf(Section(null, Lists.inbox(snap.tasks))), snap, LocalDate.now(), nav, app, stringResource(R.string.empty_inbox))
    }
}

/** Project / label / saved-filter task lists: route `list/{kind}/{id}`. */
@Composable
fun ListScreen(app: TodoApp, nav: Nav, kind: String, id: String) {
    val snap by app.repo.snapshot.collectAsState()
    val today = LocalDate.now()
    var error: String? = null
    val title: String
    val sections: List<Section>
    when (kind) {
        "project" -> {
            val p = snap.project(id)
            title = p?.str("name") ?: ""
            val all = Lists.byProject(snap.tasks, id)
            val secs = snap.sections(id)
            sections = secs.map { s -> Section(s.str("name"), all.filter { it.strOrNull("section") == s.uuid }) } +
                Section(if (secs.isEmpty()) null else stringResource(R.string.no_section), all.filter { t -> secs.none { it.uuid == t.strOrNull("section") } })
        }
        "label" -> { title = "@" + (snap.labelNames[id] ?: ""); sections = listOf(Section(null, Lists.byLabel(snap.tasks, id))) }
        else -> {
            val f = snap.get(Snapshot.FILTER, id)
            title = f?.str("name") ?: ""
            val res = runCatching {
                val ast = FilterQuery.parse(f?.str("query") ?: "")
                val ev = FilterEval(today, snap.labelNames, snap.projects.map { LiteProject(it.uuid, it.str("name"), it.strOrNull("parent")) })
                Lists.open(snap.tasks).filter { ev.matches(ast, it) }
            }
            error = (res.exceptionOrNull() as? FilterSyntaxError)?.let { "${it.msg} (${it.pos})" }
            sections = listOf(Section(null, res.getOrDefault(emptyList())))
        }
    }
    Column(Modifier.fillMaxSize()) {
        Bar(title, onBack = nav::back)
        error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(16.dp)) }
        SectionedList(sections, snap, today, nav, app, stringResource(R.string.empty_list))
    }
}

@Composable
fun SearchScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    var q by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(R.string.search), onBack = nav::back)
        OutlinedTextField(q, { q = it }, Modifier.fillMaxWidth().padding(12.dp), singleLine = true,
            placeholder = { Text(stringResource(R.string.search_hint)) })
        if (q.isNotBlank()) {
            val tasks = Lists.search(snap.allTasks, snap.labelNames, q)
            val notes = snap.notes.filter { n -> app_fold(n.str("title") + " " + n.str("body")).contains(app_fold(q)) }
            val meetings = snap.meetings.filter { m -> app_fold(m.str("title") + " " + m.str("notes")).contains(app_fold(q)) }
            LazyColumn(contentPadding = PaddingValues(bottom = 96.dp)) {
                items(tasks, key = { it.uuid }) { t ->
                    TaskRow(t, snap, LocalDate.now(), { nav.openTask(t.uuid) }, { app.write { complete(t.uuid) } }, { app.write { snooze(t.uuid, LocalDate.now().plusDays(1)) } })
                }
                items(notes, key = { "n" + it.uuid }) { n -> ListItem(headlineContent = { Text(n.str("title").ifBlank { stringResource(R.string.untitled) }) }, overlineContent = { Text(stringResource(R.string.notes)) }) }
                items(meetings, key = { "m" + it.uuid }) { m -> ListItem(headlineContent = { Text(m.str("title")) }, overlineContent = { Text(stringResource(R.string.meetings)) }) }
            }
        }
    }
}

private fun app_fold(s: String) = app.todo.core.Text.fold(s)

@Composable
fun TrashScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    val trashed = snap.trashed(Snapshot.TASK).filter { snap.task(it.strOrNull("parent"))?.isTrashed != true }
    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(R.string.trash), onBack = nav::back) {
            if (trashed.isNotEmpty()) TextButton(onClick = { app.write { emptyTrash() } }) { Text(stringResource(R.string.empty_trash)) }
        }
        if (trashed.isEmpty()) Empty(stringResource(R.string.trash_empty)) else LazyColumn {
            items(trashed, key = { it.uuid }) { t ->
                ListItem(headlineContent = { Text(t.str("title")) }, trailingContent = {
                    Row {
                        IconButton(onClick = { app.write { restore(t.uuid) } }) { Icon(Icons.Filled.RestoreFromTrash, stringResource(R.string.restore)) }
                        IconButton(onClick = { app.write { purge(t.uuid) } }) { Icon(Icons.Filled.DeleteForever, stringResource(R.string.delete_forever)) }
                    }
                })
            }
        }
    }
}
