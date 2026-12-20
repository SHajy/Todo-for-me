package app.todo.core

/** Field-level last-writer-wins (docs/SYNC.md section 5). Pure functions, order independent. */
object Merge {
    const val DELETED = "deleted_at"

    /** Clock pair comparison: (timestamp, origin) larger wins. */
    fun beats(ts: String, origin: String, curTs: String?, curOrigin: String): Boolean {
        if (curTs == null) return true
        val c = ts.compareTo(curTs)
        return if (c != 0) c > 0 else origin > curOrigin
    }

    class Merged(val vals: Map<String, Any?>, val times: Map<String, String>, val origins: Map<String, String>,
                 val changed: Set<String>)

    fun mergeFields(vals: Map<String, Any?>, times: Map<String, String>, origins: Map<String, String>,
                    incVals: Map<String, Any?>, incTimes: Map<String, String>, incOrigins: Map<String, String>): Merged {
        val v = LinkedHashMap(vals); val t = LinkedHashMap(times); val o = LinkedHashMap(origins)
        val changed = HashSet<String>()
        for ((name, value) in incVals) {
            val ts = incTimes[name] ?: continue
            val origin = incOrigins[name] ?: ""
            if (beats(ts, origin, t[name], o[name] ?: "")) {
                if (!v.containsKey(name) || !Json.same(v[name], value)) changed.add(name)
                v[name] = value; t[name] = ts; o[name] = origin
            }
        }
        return Merged(v, t, o, changed)
    }

    /** A soft delete only wins when newer than every other field edit; otherwise the record is revived. */
    fun reviveIfEdited(vals: MutableMap<String, Any?>, times: MutableMap<String, String>,
                       origins: MutableMap<String, String>, soft: Boolean): Boolean {
        if (!soft || vals[DELETED] == null || vals[DELETED] == "") return false
        val others = times.filterKeys { it != DELETED }.map { (n, t) -> t to (origins[n] ?: "") }
        if (others.isEmpty()) return false
        val newest = others.maxWithOrNull(compareBy<Pair<String, String>>({ it.first }, { it.second }))!!
        if (newest.first > (times[DELETED] ?: "")) {
            vals[DELETED] = null; times[DELETED] = newest.first; origins[DELETED] = newest.second
            return true
        }
        return false
    }

    fun newestTime(times: Map<String, String>, skip: String? = null): String =
        times.filterKeys { it != skip }.values.maxOrNull() ?: ""
}
