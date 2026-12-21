package app.todo.core

import app.todo.core.Scanner.Companion.re
import java.time.LocalDate
import java.time.LocalTime

class ParsedTask(
    val title: String = "",
    val dueDate: LocalDate? = null,
    val dueTime: LocalTime? = null,
    val priority: Int = 4,
    val labels: List<String> = emptyList(),
    val project: String? = null,
    val recurrence: Map<String, Any?>? = null,
    val recurrenceText: String = "",
)

/** Quick-add parser (TR + EN); port of apps/tasks/parsing. `yarın 10:00 müşteriyi ara #satış !1 @ahmet` */
object QuickAdd {
    private const val START = "(?<![^\\s(])"
    private const val END = "(?=$|[\\s,;.!?)])"
    private val QUOTED = re("$START#[\"“]([^\"”]+)[\"”]")
    private val PROJECT = re("$START#([^\\s#@!]+)$END")
    private val LABEL = re("$START@([^\\s#@!,;]+)")
    private val PRIORITY = re("$START(?:!|p)([1-4])$END")

    fun parse(text: String?, today: LocalDate): ParsedTask {
        val sc = Scanner(text ?: "")
        var project: String? = null
        val labels = ArrayList<String>()
        var priority = 4

        sc.find(QUOTED)?.let { m -> project = sc.group(m, 1).trim(); sc.take(m) }
        while (true) {
            val m = sc.find(PROJECT)
            if (m == null || !project.isNullOrEmpty()) break
            project = sc.group(m, 1).replace("_", " "); sc.take(m)
        }
        for (m in sc.matches(LABEL).toList()) {
            if (!sc.free(m)) continue
            val name = sc.group(m, 1).trimEnd('.', ',', ';', ':')
            if (name.isNotEmpty() && labels.none { Text.normalize(it) == Text.normalize(name) }) labels.add(name)
            sc.take(m)
        }
        sc.find(PRIORITY)?.let { m -> priority = m.groupValues[1].toInt(); sc.take(m) }

        val (rule, rtext) = QuickAddRecur.extract(sc)
        var due = QuickAddDates.extractDate(sc, today)
        val time = QuickAddDates.extractTime(sc)
        if (rule != null && due == null) due = firstOccurrence(rule, today)
        else if (time != null && due == null) due = today
        return ParsedTask(sc.remainder(), due, time, priority, labels, project, rule, rtext)
    }

    private fun firstOccurrence(rule: Map<String, Any?>, today: LocalDate): LocalDate {
        val structured = (rule["weekdays"] as? List<*>)?.isNotEmpty() == true || rule["nth_weekday"] != null ||
            rule["business_day"] != null || rule["monthday"] != null
        if (!structured) return today
        return try { Recurrence.nextDue(rule, today.minusDays(1), today) } catch (e: IllegalArgumentException) { today }
    }
}
