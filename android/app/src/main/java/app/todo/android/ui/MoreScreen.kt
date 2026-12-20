package app.todo.android.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Event
import androidx.compose.material.icons.filled.FilterAlt
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Label
import androidx.compose.material.icons.filled.Notes
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material.icons.filled.Timer
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import app.todo.android.R
import app.todo.android.TodoApp

@Composable
fun MoreScreen(app: TodoApp, nav: Nav) {
    val peers by app.repo.peers.collectAsState()
    val items: List<Triple<Int, ImageVector, String>> = listOf(
        Triple(R.string.tab_upcoming, Icons.Filled.DateRange, "upcoming"), Triple(R.string.search, Icons.Filled.Search, "search"),
        Triple(R.string.projects, Icons.Filled.Folder, "projects"), Triple(R.string.labels, Icons.Filled.Label, "labels"),
        Triple(R.string.filters, Icons.Filled.FilterAlt, "filters"), Triple(R.string.notes, Icons.Filled.Notes, "notes"),
        Triple(R.string.meetings, Icons.Filled.Event, "meetings"), Triple(R.string.focus, Icons.Filled.Timer, "focus"),
        Triple(R.string.trash, Icons.Filled.Delete, "trash"), Triple(R.string.sync, Icons.Filled.Sync, "sync"),
        Triple(R.string.settings, Icons.Filled.Settings, "settings"),
    )
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        Bar(stringResource(R.string.tab_more))
        items.forEachIndexed { i, (label, icon, route) ->
            if (i == 2 || i == 8) HorizontalDivider()
            ListItem(headlineContent = { Text(stringResource(label)) }, leadingContent = { Icon(icon, null) },
                supportingContent = if (route == "sync") ({ Text(if (peers.isEmpty()) stringResource(R.string.sync_none) else peers.joinToString { it.name }) }) else null,
                modifier = Modifier.clickable { nav.go(route) })
        }
    }
}
