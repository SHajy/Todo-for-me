package app.todo.android.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.AlertDialog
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
import app.todo.core.FilterQuery
import app.todo.core.FilterSyntaxError
import app.todo.core.Lists
import app.todo.core.Rec

/** Name (+ optional second field) dialog shared by project / label / filter editors. */
@Composable
fun NameDialog(title: String, name: String, second: String?, secondLabel: String = "", error: String? = null,
               onDismiss: () -> Unit, onSave: (String, String) -> Unit) {
    var n by remember { mutableStateOf(name) }
    var s by remember { mutableStateOf(second ?: "") }
    AlertDialog(onDismissRequest = onDismiss, title = { Text(title) }, text = {
        Column {
            OutlinedTextField(n, { n = it }, label = { Text(stringResource(R.string.name)) }, singleLine = true)
            if (second != null) OutlinedTextField(s, { s = it }, Modifier.padding(top = 8.dp), label = { Text(secondLabel) }, singleLine = true, isError = error != null,
                supportingText = error?.let { { Text(it) } })
        }
    }, confirmButton = { TextButton(onClick = { if (n.isNotBlank()) onSave(n, s) }) { Text(stringResource(R.string.save)) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.cancel)) } })
}

@Composable
private fun Organizer(title: String, nav: Nav, onAdd: () -> Unit, content: @Composable () -> Unit) {
    Column(Modifier.fillMaxSize()) {
        Bar(title, onBack = nav::back) { IconButton(onClick = onAdd) { Icon(Icons.Filled.Add, stringResource(R.string.add)) } }
        content()
    }
}

@Composable
fun ProjectsScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    var creating by remember { mutableStateOf(false) }
    Organizer(stringResource(R.string.projects), nav, { creating = true }) {
        if (snap.projects.isEmpty()) Empty(stringResource(R.string.empty_projects)) else LazyColumn {
            items(snap.projects, key = { it.uuid }) { p ->
                val n = Lists.byProject(snap.tasks, p.uuid).size
                ListItem(headlineContent = { Text(p.str("name")) }, supportingContent = { Text("$n") },
                    trailingContent = { IconButton({ app.write { deleteProject(p.uuid) } }) { Icon(Icons.Filled.Delete, stringResource(R.string.delete)) } },
                    modifier = Modifier.clickable { nav.go("list/project/${p.uuid}") })
            }
        }
    }
    if (creating) NameDialog(stringResource(R.string.new_project), "", null, onDismiss = { creating = false }) { n, _ -> app.write { createProject(n) }; creating = false }
}

@Composable
fun LabelsScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    var creating by remember { mutableStateOf(false) }
    Organizer(stringResource(R.string.labels), nav, { creating = true }) {
        if (snap.labels.isEmpty()) Empty(stringResource(R.string.empty_labels)) else LazyColumn {
            items(snap.labels, key = { it.uuid }) { l ->
                ListItem(headlineContent = { Text("@" + l.str("name")) }, supportingContent = { Text("${Lists.byLabel(snap.tasks, l.uuid).size}") },
                    trailingContent = { IconButton({ app.write { deleteLabel(l.uuid) } }) { Icon(Icons.Filled.Delete, stringResource(R.string.delete)) } },
                    modifier = Modifier.clickable { nav.go("list/label/${l.uuid}") })
            }
        }
    }
    if (creating) NameDialog(stringResource(R.string.new_label), "", null, onDismiss = { creating = false }) { n, _ -> app.write { labelByName(n) }; creating = false }
}

@Composable
fun FiltersScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    var editing by remember { mutableStateOf<Rec?>(null) }
    var creating by remember { mutableStateOf(false) }
    Organizer(stringResource(R.string.filters), nav, { creating = true }) {
        Column {
            Text(stringResource(R.string.filter_help), Modifier.padding(16.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            LazyColumn {
                items(snap.filters, key = { it.uuid }) { f ->
                    ListItem(headlineContent = { Text(f.str("name")) }, supportingContent = { Text(f.str("query")) },
                        trailingContent = { IconButton({ app.write { deleteFilter(f.uuid) } }) { Icon(Icons.Filled.Delete, stringResource(R.string.delete)) } },
                        modifier = Modifier.clickable { nav.go("list/filter/${f.uuid}") })
                }
            }
        }
    }
    if (creating || editing != null) {
        var err by remember { mutableStateOf<String?>(null) }
        NameDialog(stringResource(R.string.new_filter), editing?.str("name") ?: "", editing?.str("query") ?: "", stringResource(R.string.query), err,
            onDismiss = { creating = false; editing = null }) { n, q ->
            try { FilterQuery.parse(q); app.write { saveFilter(editing?.uuid, n, q) }; creating = false; editing = null }
            catch (e: FilterSyntaxError) { err = "${e.msg} (${e.pos})" }
        }
    }
}
