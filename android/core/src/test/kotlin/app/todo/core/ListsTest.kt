package app.todo.core

import org.junit.Assert.assertEquals
import org.junit.Test
import java.time.LocalDate

class ListsTest {
    private val today = LocalDate.of(2026, 3, 4)
    private fun t(id: String, due: String? = null, prio: Long = 4, status: String = "todo", project: String? = null, parent: String? = null,
                  myDay: String? = null, trashed: Boolean = false, time: String? = null) =
        Rec("tasks.task", id, mapOf("title" to id, "description" to "", "due_date" to due, "priority" to prio, "status" to status,
            "project" to project, "parent" to parent, "my_day_date" to myDay, "due_time" to time, "labels" to emptyList<String>(),
            "deleted_at" to if (trashed) "x" else null, "order" to 0.0))
    private val all = listOf(t("a", "2026-03-04", 1), t("b", "2026-03-03"), t("c", "2026-03-06", 2), t("d"), t("e", myDay = "2026-03-04"),
        t("f", "2026-03-04", status = "done"), t("g", project = "P"), t("h", "2026-03-04", trashed = true), t("i", "2026-03-04", 3, time = "08:00"),
        t("j", "2026-03-20"), t("k", "2026-03-05", parent = "a"))
    private fun ids(l: List<Rec>) = l.map { it.uuid }

    @Test fun today() = assertEquals(listOf("i", "a", "e"), ids(Lists.today(all, today)))
    @Test fun overdue() = assertEquals(listOf("b"), ids(Lists.overdue(all, today)))
    @Test fun inbox() = assertEquals(listOf("b", "a", "i", "c", "j", "d", "e").sorted(), ids(Lists.inbox(all)).sorted())
    @Test fun upcoming() = assertEquals(listOf("k", "c"), ids(Lists.upcoming(all, today)))
    @Test fun byProject() = assertEquals(listOf("g"), ids(Lists.byProject(all, "P")))
    @Test fun matrix() { val m = Lists.matrix(all); assertEquals(listOf("a"), ids(m.getValue(1))); assertEquals(listOf("c"), ids(m.getValue(2))); assertEquals(1, m.getValue(3).size) }
    @Test fun search() = assertEquals(listOf("g"), ids(Lists.search(all, emptyMap(), "G")))
}
