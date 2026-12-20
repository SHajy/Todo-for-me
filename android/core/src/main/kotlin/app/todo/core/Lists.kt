package app.todo.core

import java.time.LocalDate

/** Read-side selectors over task records (mirror of apps/tasks/selectors.py). All inputs are live records. */
object Lists {
    fun isOpen(t: Rec) = !t.isTombstone && !t.isTrashed && t.strOrNull("status") != "done"

    fun due(t: Rec): LocalDate? = t.strOrNull("due_date")?.let { runCatching { LocalDate.parse(it) }.getOrNull() }
    fun myDay(t: Rec): LocalDate? = t.strOrNull("my_day_date")?.let { runCatching { LocalDate.parse(it) }.getOrNull() }

    /** due date (nulls last), due time (nulls last), priority, order. */
    val DATE_ORDER: Comparator<Rec> = Comparator { a, b ->
        val da = due(a); val db = due(b)
        val c1 = when { da == null && db == null -> 0; da == null -> 1; db == null -> -1; else -> da.compareTo(db) }
        if (c1 != 0) return@Comparator c1
        val ta = a.strOrNull("due_time"); val tb = b.strOrNull("due_time")
        val c2 = when { ta == null && tb == null -> 0; ta == null -> 1; tb == null -> -1; else -> ta.compareTo(tb) }
        if (c2 != 0) return@Comparator c2
        val c3 = a.long("priority").compareTo(b.long("priority"))
        if (c3 != 0) c3 else a.dbl("order").compareTo(b.dbl("order"))
    }

    fun open(tasks: Collection<Rec>) = tasks.filter(::isOpen).sortedWith(DATE_ORDER)
    fun inbox(tasks: Collection<Rec>) = open(tasks).filter { it.strOrNull("project") == null && it.strOrNull("parent") == null }
    fun today(tasks: Collection<Rec>, today: LocalDate) = open(tasks).filter { due(it) == today || myDay(it) == today }
    fun overdue(tasks: Collection<Rec>, today: LocalDate) = open(tasks).filter { due(it)?.let { d -> d < today } == true }
    fun upcoming(tasks: Collection<Rec>, today: LocalDate, days: Long = 7) =
        open(tasks).filter { due(it)?.let { d -> d > today && d <= today.plusDays(days) } == true }
    fun byProject(tasks: Collection<Rec>, project: String) = open(tasks).filter { it.strOrNull("project") == project && it.strOrNull("parent") == null }
    fun byLabel(tasks: Collection<Rec>, label: String) = open(tasks).filter { label in it.list("labels") }
    fun subtasks(tasks: Collection<Rec>, parent: String) = tasks.filter { !it.isTrashed && it.strOrNull("parent") == parent }.sortedBy { it.dbl("order") }
    fun onDay(tasks: Collection<Rec>, day: LocalDate) = open(tasks).filter { due(it) == day }

    /** Eisenhower quadrants: priority 1..4 (anything else counts as 4). */
    fun matrix(tasks: Collection<Rec>): Map<Int, List<Rec>> {
        val open = open(tasks)
        return (1..4).associateWith { q -> open.filter { (it.long("priority").toInt().takeIf { p -> p in 1..4 } ?: 4) == q } }
    }

    fun search(tasks: Collection<Rec>, labelNames: Map<String, String>, q: String): List<Rec> {
        val words = Text.fold(q).split(Regex("(?U)\\s+")).filter { it.isNotEmpty() }
        if (words.isEmpty()) return emptyList()
        return tasks.filter { !it.isTrashed }.filter { t ->
            val hay = Text.fold("${t.str("title")} ${t.str("description")} " + t.list("labels").mapNotNull { labelNames[it] }.joinToString(" "))
            words.all { it in hay }
        }.sortedWith(compareBy<Rec> { it.strOrNull("status") == "done" }.then(DATE_ORDER))
    }
}
