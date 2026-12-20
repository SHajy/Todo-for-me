package app.todo.core

/** Mask-aware regex scanner over length-preserving normalised text (apps/tasks/parsing/scan.py). */
class Scanner(val text: String) {
    val n: String = Text.normalize(text)
    val used = BooleanArray(text.length)

    init { require(n.length == text.length) }

    private fun anyUsed(m: MatchResult) = (m.range.first..m.range.last).any { used[it] }

    fun matches(pattern: Regex): Sequence<MatchResult> = pattern.findAll(n)

    fun find(pattern: Regex): MatchResult? = matches(pattern).firstOrNull { !anyUsed(it) }

    fun free(m: MatchResult) = !anyUsed(m)

    /** Consumes a match and returns the original text it covered. */
    fun take(m: MatchResult): String {
        for (i in m.range) used[i] = true
        return text.substring(m.range.first, m.range.last + 1)
    }

    fun group(m: MatchResult, i: Int): String = text.substring(m.groups[i]!!.range.first, m.groups[i]!!.range.last + 1)

    fun remainder(): String {
        val sb = StringBuilder()
        for (i in text.indices) sb.append(if (used[i]) ' ' else text[i])
        val s = sb.toString().replace(WS, " ").trim()
        return s.trim { it in " ,;:-–—" }
    }

    companion object {
        private val WS = Regex("(?U)\\s+")
        /** Compiles a pattern with Unicode-aware \w \d \s like Python 3 `str` patterns. */
        fun re(p: String) = Regex("(?U)$p")
    }
}
