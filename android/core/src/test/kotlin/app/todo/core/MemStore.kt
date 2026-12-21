package app.todo.core

/** In-memory [SyncStore] for tests (and a reference for the Room implementation). */
class MemStore : SyncStore {
    val recs = LinkedHashMap<String, Rec>()
    val aliases = HashMap<String, String>()
    var pending: List<Map<String, Any?>> = emptyList()
    var counter = 0L

    private fun k(m: String, u: String) = "$m/$u"
    override fun get(model: String, uuid: String) = recs[k(model, uuid)]
    override fun put(rec: Rec) { recs[k(rec.model, rec.uuid)] = rec }
    override fun alias(model: String, alias: String) = aliases[k(model, alias)]
    override fun putAlias(model: String, alias: String, uuid: String) { aliases[k(model, alias)] = uuid }
    override fun findNatural(model: String, natural: List<String>, vals: Map<String, Any?>): Rec? {
        if (natural.isEmpty() || natural.any { it !in vals }) return null
        return recs.values.firstOrNull { r -> r.model == model && !r.isTombstone && natural.all { Json.same(r.fields[it], vals[it]) } }
    }
    override fun nextVersion() = ++counter
    override fun pendingAll() = pending
    override fun pendingReplace(records: List<Map<String, Any?>>) { pending = records }
    override fun changedSince(since: Long, limit: Int, excludeSource: String) =
        recs.values.filter { it.version > since && (excludeSource.isEmpty() || it.source != excludeSource) }
            .sortedBy { it.version }.take(limit)
    override fun maxVersion() = recs.values.maxOfOrNull { it.version } ?: 0L
    override fun <T> transaction(block: () -> T): T = block()

    fun live(model: String) = recs.values.filter { it.model == model && !it.isTombstone }
}
