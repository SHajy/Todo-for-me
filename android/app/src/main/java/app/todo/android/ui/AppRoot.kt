package app.todo.android.ui

import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.CalendarMonth
import androidx.compose.material.icons.filled.GridView
import androidx.compose.material.icons.filled.Inbox
import androidx.compose.material.icons.filled.MoreHoriz
import androidx.compose.material.icons.filled.Today
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.FabPosition
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import app.todo.android.R
import app.todo.android.TodoApp

@Composable
fun AppRoot(app: TodoApp, openTask: String?, consumed: () -> Unit) {
    val controller = rememberNavController()
    var quickAdd by remember { mutableStateOf<String?>(null) }
    val nav = remember(controller) { Nav(controller) { quickAdd = it } }
    val entry by controller.currentBackStackEntryAsState()
    val route = entry?.destination?.route
    LaunchedEffect(openTask) { openTask?.let { nav.openTask(it); consumed() } }
    val tabs = listOf(
        Triple("today", R.string.tab_today, Icons.Filled.Today), Triple("inbox", R.string.tab_inbox, Icons.Filled.Inbox),
        Triple("matrix", R.string.tab_matrix, Icons.Filled.GridView), Triple("calendar", R.string.tab_calendar, Icons.Filled.CalendarMonth),
        Triple("more", R.string.tab_more, Icons.Filled.MoreHoriz),
    )
    val onTab = route in Nav.TABS || route == "upcoming"
    Scaffold(
        bottomBar = {
            if (onTab) NavigationBar {
                tabs.forEach { (r, label, icon) ->
                    NavigationBarItem(selected = route == r, onClick = { nav.tab(r) }, icon = { Icon(icon, null) }, label = { Text(stringResource(label)) })
                }
            }
        },
        floatingActionButton = {
            if (onTab && route != "more") FloatingActionButton(onClick = { quickAdd = "" }) { Icon(Icons.Filled.Add, stringResource(R.string.add_task)) }
        },
        floatingActionButtonPosition = FabPosition.End,
    ) { pad ->
        NavHost(controller, startDestination = "today", modifier = Modifier.padding(bottom = pad.calculateBottomPadding())) {
            composable("today") { TodayScreen(app, nav, upcoming = false) }
            composable("upcoming") { TodayScreen(app, nav, upcoming = true) }
            composable("inbox") { InboxScreen(app, nav) }
            composable("matrix") { MatrixScreen(app, nav) }
            composable("calendar") { CalendarScreen(app, nav) }
            composable("more") { MoreScreen(app, nav) }
            composable("task/{id}") { TaskDetailScreen(app, nav, it.arguments?.getString("id") ?: "") }
            composable("search") { SearchScreen(app, nav) }
            composable("trash") { TrashScreen(app, nav) }
            composable("projects") { ProjectsScreen(app, nav) }
            composable("labels") { LabelsScreen(app, nav) }
            composable("filters") { FiltersScreen(app, nav) }
            composable("list/{kind}/{id}") { ListScreen(app, nav, it.arguments?.getString("kind") ?: "", it.arguments?.getString("id") ?: "") }
            composable("notes") { NotesScreen(app, nav) }
            composable("note/{id}") { NoteEditScreen(app, nav, it.arguments?.getString("id") ?: "new") }
            composable("meetings") { MeetingsScreen(app, nav) }
            composable("meeting/{id}") { MeetingDetailScreen(app, nav, it.arguments?.getString("id") ?: "") }
            composable("focus") { FocusScreen(app, nav) }
            composable("settings") { SettingsScreen(app, nav) }
            composable("sync") { SyncScreen(app, nav) }
        }
    }
    quickAdd?.let { QuickAddSheet(app, it) { quickAdd = null } }
}
