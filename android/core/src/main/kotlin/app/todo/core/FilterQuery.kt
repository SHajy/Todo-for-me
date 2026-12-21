package app.todo.core

import java.time.LocalDate

class FilterSyntaxError(val msg: String, val pos: Int) : IllegalArgumentException(msg)

sealed class FNode
data class FTerm(val kind: String, val value: Any? = null, val pos: Int = 0) : FNode()
data class FNot(val node: FNode) : FNode()
data class FAnd(val left: FNode, val right: FNode) : FNode()
data class FOr(val left: FNode, val right: FNode) : FNode()

/** Filter query language (port of apps/filters/query.py): `bugün & p1 & @iş`, precedence `!` > `&` > `|`. */
object FilterQuery {
    const val MAX_LEN = 500
    const val MAX_DEPTH = 20
    private const val STOP = "&|()"
    private val WORDS = mapOf("bugun" to "today", "today" to "today", "yarin" to "tomorrow", "tomorrow" to "tomorrow",
        "gecikmis" to "overdue", "overdue" to "overdue", "tarihsiz" to "nodate", "no date" to "nodate", "nodate" to "nodate")
    private val ARA = Regex("^ara\\s*:")
    private val PRIO = Regex("^p([1-4])$")
    private val DAYS = Regex("^(\\d{1,4}) ?(?:gun|days?)$")

    fun parse(query: String): FNode {
        if (query.length > MAX_LEN) throw FilterSyntaxError("Query longer than $MAX_LEN characters", MAX_LEN)
        if (query.isBlank()) throw FilterSyntaxError("Empty query", 0)
        val p = P(query)
        val node = p.expr()
        if (p.peek() != null) throw FilterSyntaxError("Unexpected '${p.peek()}'", p.i)
        return node
    }

    private class P(val s: String) {
        var i = 0
        var depth = -1
        fun ws() { while (i < s.length && s[i].isWhitespace()) i++ }
        fun peek(): Char? { ws(); return s.getOrNull(i) }
        fun enter() { depth++; if (depth > MAX_DEPTH) throw FilterSyntaxError("Too deeply nested", i) }

        fun expr(): FNode {
            enter()
            var node = and()
            while (peek() == '|') { i++; node = FOr(node, and()) }
            depth--
            return node
        }

        fun and(): FNode {
            var node = not()
            while (peek() == '&') { i++; node = FAnd(node, not()) }
            return node
        }

        fun not(): FNode {
            if (peek() == '!') { i++; enter(); val n = FNot(not()); depth--; return n }
            return atom()
        }

        fun atom(): FNode {
            val c = peek()
            if (c == '(') {
                i++
                val node = expr()
                if (peek() != ')') throw FilterSyntaxError("Expected ')'", i)
                i++
                return node
            }
            if (c == null || c == ')' || c == '&' || c == '|')
                throw FilterSyntaxError(if (c == null) "Expected a term" else "Unexpected '$c'", i)
            return term()
        }

        fun quotedOrRun(stopWs: Boolean): String {
            if (i < s.length && s[i] in "\"“") {
                val end = maxOf(s.indexOf('"', i + 1), s.indexOf('”', i + 1))
                if (end < 0) throw FilterSyntaxError("Unterminated quote", i)
                val v = s.substring(i + 1, end); i = end + 1
                return v
            }
            var j = i
            while (j < s.length && s[j] !in STOP && !(stopWs && s[j].isWhitespace())) j++
            val v = s.substring(i, j); i = j
            return v.trim()
        }

        fun term(): FNode {
            val start = i
            when (s[start]) {
                '@' -> {
                    i++
                    val v = quotedOrRun(true)
                    if (v.isEmpty()) throw FilterSyntaxError("Label name expected", start)
                    return FTerm("label", v, start)
                }
                '#' -> {
                    var kind = "project"; i++
                    if (i < s.length && s[i] == '#') { kind = "project_tree"; i++ }
                    val v = quotedOrRun(true)
                    if (v.isEmpty()) throw FilterSyntaxError("Project name expected", start)
                    return FTerm(kind, v, start)
                }
            }
            ARA.find(Text.normalize(s.substring(start)))?.let { m ->
                i = start + m.range.last + 1
                ws()
                val v = quotedOrRun(false)
                if (v.isEmpty()) throw FilterSyntaxError("Search text expected", start)
                return FTerm("search", v, start)
            }
            var j = start
            while (j < s.length && s[j] !in STOP) j++
            val raw = s.substring(start, j).trim(); i = j
            val w = Text.normalize(raw).replace(Regex("(?U)\\s+"), " ")
            WORDS[w]?.let { return FTerm(it, null, start) }
            PRIO.find(w)?.let { return FTerm("priority", it.groupValues[1].toInt(), start) }
            DAYS.find(w)?.let { return FTerm("days", it.groupValues[1].toInt(), start) }
            throw FilterSyntaxError("Unknown term: '$raw'", start)
        }
    }
}

class LiteProject(val uuid: String, val name: String, val parent: String?)

/** Evaluates a parsed filter against task records (open tasks only; callers pass non-deleted tasks). */
class FilterEval(private val today: LocalDate, private val labelsByUuid: Map<String, String>,
                 private val projects: List<LiteProject>) {
    fun matches(node: FNode, t: Rec): Boolean = when (node) {
        is FOr -> matches(node.left, t) || matches(node.right, t)
        is FAnd -> matches(node.left, t) && matches(node.right, t)
        is FNot -> !matches(node.node, t)
        is FTerm -> term(node, t)
    }

    fun isOpen(t: Rec) = t.strOrNull("status") != "done" && t.fields[Merge.DELETED] == null

    private fun due(t: Rec): LocalDate? = t.strOrNull("due_date")?.let { LocalDate.parse(it) }

    private fun term(n: FTerm, t: Rec): Boolean = when (n.kind) {
        "today" -> due(t) == today
        "tomorrow" -> due(t) == today.plusDays(1)
        "overdue" -> due(t)?.let { it < today } == true
        "days" -> due(t)?.let { it >= today && it <= today.plusDays((n.value as Int).toLong()) } == true
        "nodate" -> due(t) == null
        "priority" -> t.long("priority").toInt() == n.value
        "label" -> {
            val want = Text.fold(n.value as String)
            val ids = labelsByUuid.filterValues { Text.fold(it) == want }.keys
            t.list("labels").any { it in ids }
        }
        "project", "project_tree" -> t.strOrNull("project")?.let { it in projectIds(n.value as String, n.kind == "project_tree") } == true
        "search" -> {
            val hay = Text.fold("${t.str("title")} ${t.str("description")} " + t.list("labels").mapNotNull { labelsByUuid[it] }.joinToString(" "))
            Text.fold(n.value as String).split(Regex("(?U)\\s+")).filter { it.isNotEmpty() }.all { it in hay }
        }
        else -> error(n.kind)
    }

    private fun projectIds(name: String, tree: Boolean): Set<String> {
        val want = Text.fold(name)
        val roots = projects.filter { Text.fold(it.name) == want }.map { it.uuid }
        if (!tree) return roots.toSet()
        val out = LinkedHashSet(roots)
        var grew = true
        while (grew) { grew = false; for (p in projects) if (p.parent in out && out.add(p.uuid)) grew = true }
        return out
    }
}
