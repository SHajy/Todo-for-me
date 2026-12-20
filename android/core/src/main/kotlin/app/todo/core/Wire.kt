package app.todo.core

/** Export side of wire format v1 (what Android sends in `POST /sync/v1/apply`). */
object Wire {
    const val PUSH_LIMIT = 200

    fun recordOf(r: Rec): Map<String, Any?> {
        if (r.isTombstone) return linkedMapOf("model" to r.model, "uuid" to r.uuid, "deleted" to true,
            "version" to r.version, "deleted_ts" to r.tombstoneAt, "origin" to r.tombstoneOrigin)
        val newest = r.times.keys.maxWithOrNull(compareBy<String>({ r.times[it] }, { r.origins[it] ?: "" }))
        return linkedMapOf("model" to r.model, "uuid" to r.uuid, "deleted" to false, "version" to r.version,
            "origin" to (newest?.let { r.origins[it] } ?: ""),
            "fields" to r.fields.filterKeys { it in r.times }, "updated_at" to r.times, "origins" to r.origins)
    }

    class Batch(val records: List<Map<String, Any?>>, val cursor: Long, val hasMore: Boolean)

    fun exportChanges(store: SyncStore, since: Long, limit: Int, excludeSource: String): Batch {
        val rows = store.changedSince(since, limit + 1, excludeSource)
        val more = rows.size > limit
        val page = rows.take(limit)
        var cursor = page.lastOrNull()?.version ?: since
        if (!more && excludeSource.isNotEmpty()) cursor = maxOf(cursor, store.maxVersion())
        return Batch(page.map(::recordOf), cursor, more)
    }
}
