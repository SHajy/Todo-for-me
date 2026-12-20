package app.todo.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

/** Port of apps/filters/tests/test_query.py and test_run.py. */
class FilterQueryTest {
    private fun term(q: String) = FilterQuery.parse(q) as FTerm

    @Test fun terms() {
        val cases = listOf(
            Triple("bugün", "today", null), Triple("TODAY", "today", null), Triple("BUGUN", "today", null),
            Triple("yarın", "tomorrow", null), Triple("YARIN", "tomorrow", null), Triple("tomorrow", "tomorrow", null),
            Triple("gecikmiş", "overdue", null), Triple("gecikmis", "overdue", null), Triple("overdue", "overdue", null),
            Triple("tarihsiz", "nodate", null), Triple("no date", "nodate", null), Triple("No  Date", "nodate", null),
            Triple("7 gün", "days", 7), Triple("7 days", "days", 7), Triple("30 GÜN", "days", 30), Triple("1 day", "days", 1),
            Triple("p1", "priority", 1), Triple("P4", "priority", 4),
            Triple("@iş", "label", "iş"), Triple("#satış", "project", "satış"), Triple("##ev", "project_tree", "ev"),
            Triple("#\"Ana Proje\"", "project", "Ana Proje"), Triple("##\"Ana Proje\"", "project_tree", "Ana Proje"),
            Triple("ara:rapor", "search", "rapor"), Triple("ara: toplantı notu", "search", "toplantı notu"),
        )
        for ((q, kind, v) in cases) { val t = term(q); assertEquals(q, kind, t.kind); assertEquals(q, v, t.value) }
    }

    @Test fun precedenceAndOverOr() { val n = FilterQuery.parse("p1 | p2 & p3"); assertTrue(n is FOr && n.right is FAnd) }
    @Test fun notBindsTightest() { val n = FilterQuery.parse("!p1 & p2"); assertTrue(n is FAnd && n.left is FNot) }
    @Test fun parensOverride() { val n = FilterQuery.parse("(p1 | p2) & p3"); assertTrue(n is FAnd && n.left is FOr) }
    @Test fun doubleNegation() = assertTrue(FilterQuery.parse("!!p1") is FNot)
    @Test fun examples() {
        assertTrue(FilterQuery.parse("bugün & p1 & @iş") is FAnd)
        val n = FilterQuery.parse("gecikmiş | (7 gün & !@bir_gün)")
        assertTrue(n is FOr && (n.right as FAnd).right is FNot)
    }
    @Test fun whitespaceTolerant() = assertTrue(FilterQuery.parse("  p1   &   p2  ") is FAnd)
    @Test fun leftAssociative() { val n = FilterQuery.parse("p1 & p2 & p3") as FAnd; assertTrue(n.left is FAnd); assertEquals(3, (n.right as FTerm).value) }

    @Test fun syntaxErrorsHavePos() {
        val cases = listOf("" to 0, "   " to 0, "p1 &" to 4, "& p1" to 0, "(p1" to 3, "p1)" to 2, "bilinmeyen" to 0,
            "p1 & foo" to 5, "@" to 0, "p5" to 0, "ara:" to 0, "!" to 1, "p1 | | p2" to 5)
        for ((q, pos) in cases) {
            try { FilterQuery.parse(q); throw AssertionError("accepted '$q'") } catch (e: FilterSyntaxError) { assertEquals(q, pos, e.pos) }
        }
    }
    @Test fun maxLength() {
        try { FilterQuery.parse("p1 | ".repeat(100)); throw AssertionError() } catch (e: FilterSyntaxError) { assertEquals(500, e.pos) }
    }
    @Test fun depthLimit() {
        FilterQuery.parse("(".repeat(20) + "p1" + ")".repeat(20))
        try { FilterQuery.parse("(".repeat(21) + "p1" + ")".repeat(21)); throw AssertionError() } catch (e: FilterSyntaxError) { }
        try { FilterQuery.parse("!".repeat(30) + "p1"); throw AssertionError() } catch (e: FilterSyntaxError) { }
    }

    // ---- evaluator (test_run.py data set) ----
    private val today = LocalDate.of(2026, 3, 4)
    private val labels = mapOf("L-is" to "iş", "L-bir" to "bir_gün")
    private val projects = listOf(LiteProject("P-ana", "Ana Proje", null), LiteProject("P-alt", "Alt", "P-ana"))
    private fun task(title: String, due: Int? = null, prio: Int = 4, labels: List<String> = emptyList(), project: String? = null,
                     desc: String = "", status: String = "todo"): Rec {
        val f = mapOf("title" to title, "description" to desc, "priority" to prio.toLong(), "status" to status, "labels" to labels,
            "project" to project, "due_date" to due?.let { today.plusDays(it.toLong()).toString() })
        return Rec("tasks.task", title, f)
    }
    private val data = listOf(
        task("a", 0, 1, listOf("L-is")), task("b", 0, 2), task("c", -2), task("d", 3, labels = listOf("L-bir")), task("e", 3),
        task("f", 1, project = "P-ana"), task("g", project = "P-alt", desc = "Rapor taslağı"), task("h", 0, status = "done"),
    )
    private fun run(q: String): List<String> {
        val ast = FilterQuery.parse(q); val ev = FilterEval(today, labels, projects)
        return data.filter { ev.isOpen(it) && ev.matches(ast, it) }.map { it.uuid }.sorted()
    }

    @Test fun evalTodayP1Label() { assertEquals(listOf("a"), run("bugün & p1 & @iş")); assertEquals(listOf("a"), run("today & p1 & @IŞ")) }
    @Test fun evalOverdueOrWeek() = assertEquals(listOf("a", "b", "c", "e", "f"), run("gecikmiş | (7 gün & !@bir_gün)"))
    @Test fun evalDoneExcluded() = assertTrue("h" !in run("bugün"))
    @Test fun evalTomorrowNoDate() { assertEquals(listOf("f"), run("yarın")); assertEquals(listOf("g"), run("tarihsiz")); assertEquals(listOf("g"), run("no date")) }
    @Test fun evalPriority() = assertEquals(listOf("b"), run("p2"))
    @Test fun evalProjects() {
        assertEquals(listOf("f"), run("#\"Ana Proje\"")); assertEquals(listOf("f", "g"), run("##\"Ana Proje\""))
        assertEquals(listOf("g"), run("#alt")); assertEquals(emptyList<String>(), run("##ANA_PROJE"))
    }
    @Test fun evalSearch() { assertEquals(listOf("g"), run("ara:rapor")); assertEquals(listOf("g"), run("ara:RAPOR & tarihsiz")); assertEquals(listOf("g"), run("ara:\"taslagi\"")) }
    @Test fun evalUnknownEmpty() { assertTrue(run("@yok").isEmpty()); assertTrue(run("#yok").isEmpty()); assertTrue(run("##yok").isEmpty()) }
    @Test fun evalNegatedUnknownMatchesAll() = assertEquals(7, run("!@yok").size)
}
