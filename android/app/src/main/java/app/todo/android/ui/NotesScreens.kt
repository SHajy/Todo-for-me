package app.todo.android.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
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
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

@Composable
fun NotesScreen(app: TodoApp, nav: Nav) {
    val snap by app.repo.snapshot.collectAsState()
    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(R.string.notes), onBack = nav::back) { IconButton(onClick = { nav.go("note/new") }) { Icon(Icons.Filled.Add, stringResource(R.string.add)) } }
        if (snap.notes.isEmpty()) Empty(stringResource(R.string.empty_notes)) else LazyColumn {
            items(snap.notes, key = { it.uuid }) { n ->
                ListItem(headlineContent = { Text(n.str("title").ifBlank { stringResource(R.string.untitled) }) },
                    supportingContent = { Text(n.str("body").lineSequence().firstOrNull { it.isNotBlank() } ?: "", maxLines = 2) },
                    trailingContent = { if (n.bool("pinned")) Icon(Icons.Filled.PushPin, null) },
                    modifier = Modifier.clickable { nav.go("note/${n.uuid}") })
            }
        }
    }
}

/** Markdown note editor with live preview; saves 600 ms after the last edit (a new note is created on first input). */
@Composable
fun NoteEditScreen(app: TodoApp, nav: Nav, id: String) {
    val snap by app.repo.snapshot.collectAsState()
    var uuid by remember { mutableStateOf(if (id == "new") null else id) }
    val rec = uuid?.let { snap.get("notes.note", it) }
    var title by remember { mutableStateOf(rec?.str("title") ?: "") }
    var body by remember { mutableStateOf(rec?.str("body") ?: "") }
    var preview by remember { mutableStateOf(false) }
    LaunchedEffect(title, body) {
        val cur = uuid?.let { app.repo.snapshot.value.get("notes.note", it) }
        if (cur == null && title.isBlank() && body.isBlank()) return@LaunchedEffect
        if (cur != null && cur.str("title") == title && cur.str("body") == body) return@LaunchedEffect
        delay(600)
        uuid = withContext(Dispatchers.IO) { app.services.saveNote(uuid, title, body).uuid }
    }
    Column(Modifier.fillMaxSize()) {
        Bar(stringResource(R.string.notes), onBack = nav::back) {
            IconButton(onClick = { preview = !preview }) { Icon(Icons.Filled.Edit, stringResource(R.string.preview)) }
            rec?.let { n ->
                IconButton(onClick = { app.write { pinNote(n) } }) { Icon(Icons.Filled.PushPin, stringResource(R.string.pin)) }
                IconButton(onClick = { app.write { deleteNote(n.uuid) }; nav.back() }) { Icon(Icons.Filled.Delete, stringResource(R.string.delete)) }
            }
        }
        OutlinedTextField(title, { title = it }, Modifier.fillMaxWidth().padding(12.dp), label = { Text(stringResource(R.string.title)) }, singleLine = true)
        if (preview) MarkdownText(body, Modifier.verticalScroll(rememberScrollState()).padding(16.dp))
        else OutlinedTextField(body, { body = it }, Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 4.dp), label = { Text(stringResource(R.string.markdown)) })
    }
}
