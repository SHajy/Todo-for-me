package app.todo.android.ui

import androidx.navigation.NavHostController

/** Route table and small navigation helpers shared by all screens. */
class Nav(val c: NavHostController, val openQuickAdd: (String) -> Unit) {
    fun openTask(uuid: String) = c.navigate("task/$uuid")
    fun go(route: String) = c.navigate(route)
    fun back() { c.popBackStack() }
    fun tab(route: String) = c.navigate(route) {
        popUpTo("today") { saveState = true }
        launchSingleTop = true
        restoreState = true
    }

    companion object {
        val TABS = listOf("today", "inbox", "matrix", "calendar", "more")
    }
}
