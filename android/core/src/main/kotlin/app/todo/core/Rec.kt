package app.todo.core

/**
 * One synced record exactly as stored locally: the full field snapshot, per-field clocks and origins,
 * the local sync counter value, and tombstone data (hard deletes keep the row with empty [fields]).
 */
class Rec(
    val model: String,
    val uuid: String,
    var fields: Map<String, Any?> = emptyMap(),
    var times: Map<String, String> = emptyMap(),
    var origins: Map<String, String> = emptyMap(),
    var version: Long = 0,
    var source: String = "",
    var tombstoneAt: String = "",
    var tombstoneOrigin: String = "",
) {
    val isTombstone get() = tombstoneAt.isNotEmpty()
    /** Soft-deleted (trash) but still a live record. */
    val isTrashed get() = !isTombstone && fields[Merge.DELETED] != null

    fun copy() = Rec(model, uuid, fields, times, origins, version, source, tombstoneAt, tombstoneOrigin)

    fun str(n: String): String = fields[n] as? String ?: ""
    fun strOrNull(n: String): String? = fields[n] as? String
    fun long(n: String): Long = (fields[n] as? Number)?.toLong() ?: 0L
    fun longOrNull(n: String): Long? = (fields[n] as? Number)?.toLong()
    fun dbl(n: String): Double = (fields[n] as? Number)?.toDouble() ?: 0.0
    fun bool(n: String): Boolean = fields[n] == true
    @Suppress("UNCHECKED_CAST")
    fun list(n: String): List<String> = (fields[n] as? List<Any?>)?.filterIsInstance<String>() ?: emptyList()
}

/** The persistence seam of the sync engine. Android implements it with Room; tests with memory. */
interface SyncStore {
    fun get(model: String, uuid: String): Rec?
    fun put(rec: Rec)
    fun alias(model: String, alias: String): String?
    fun putAlias(model: String, alias: String, uuid: String)
    /** Live (non-tombstone) record whose natural-key fields equal [vals]. */
    fun findNatural(model: String, natural: List<String>, vals: Map<String, Any?>): Rec?
    fun nextVersion(): Long
    fun pendingAll(): List<Map<String, Any?>>
    fun pendingReplace(records: List<Map<String, Any?>>)
    /** Records with version > since, ascending, skipping those whose source is [excludeSource]. */
    fun changedSince(since: Long, limit: Int, excludeSource: String): List<Rec>
    fun maxVersion(): Long
    fun <T> transaction(block: () -> T): T
}
