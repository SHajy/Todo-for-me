package app.todo.core

import java.util.UUID

/** Local writes: bump the sync counter and stamp per-field clocks (port of apps/sync/tracking.py `touch`). */
class LocalOps(private val store: SyncStore, private val deviceId: String) {

    fun create(model: String, values: Map<String, Any?>, uuid: String = UUID.randomUUID().toString()): Rec {
        val spec = Schema.get(model) ?: error("unknown model $model")
        val full = spec.blank(Clock.nowTs())
        for ((k, v) in values) { require(k in spec.known) { "unknown field $k" }; full[k] = norm(spec, k, v) }
        return write(spec, uuid, null, full)
    }

    /** Changes only the given fields; returns the record (unchanged when nothing differs) or null when missing. */
    fun update(model: String, uuid: String, changes: Map<String, Any?>): Rec? = store.transaction {
        val spec = Schema.get(model) ?: error("unknown model $model")
        val cur = store.get(model, uuid)
        if (cur == null || cur.isTombstone) return@transaction null
        val full = LinkedHashMap(cur.fields)
        for ((k, v) in changes) { require(k in spec.known) { "unknown field $k" }; full[k] = norm(spec, k, v) }
        write(spec, uuid, cur, full)
    }

    fun softDelete(model: String, uuid: String): Rec? = update(model, uuid, mapOf(Merge.DELETED to Clock.nowTs()))
    fun restore(model: String, uuid: String): Rec? = update(model, uuid, mapOf(Merge.DELETED to null))

    /** Permanent delete: keeps a tombstone row so the deletion propagates. */
    fun hardDelete(model: String, uuid: String) = store.transaction {
        val cur = store.get(model, uuid)
        if (cur == null || cur.isTombstone) return@transaction
        store.put(Rec(model, uuid, emptyMap(), emptyMap(), emptyMap(), store.nextVersion(), "", Clock.nowTs(), deviceId))
    }

    private fun norm(spec: ModelSpec, k: String, v: Any?): Any? = when {
        k in spec.m2ms -> (v as? Iterable<*>)?.filterIsInstance<String>()?.distinct()?.sorted() ?: emptyList<String>()
        v is Int -> v.toLong()
        v is Float -> v.toDouble()
        else -> v
    }

    private fun write(spec: ModelSpec, uuid: String, cur: Rec?, full: Map<String, Any?>): Rec = store.transaction {
        val times = LinkedHashMap(cur?.times ?: emptyMap()); val origins = LinkedHashMap(cur?.origins ?: emptyMap())
        val old = cur?.fields ?: emptyMap()
        val diff = full.filter { (n, v) -> n !in times || !Json.same(old[n], v) }.keys
        if (diff.isEmpty() && cur != null) return@transaction cur
        val now = Clock.nowTs()
        val deleted = full[Merge.DELETED] as? String
        val stamp = if (deleted != null && (Merge.DELETED in diff || times.isEmpty())) minOf(deleted, now) else now
        for (n in diff) {
            val d = full[n] as? String
            times[n] = if (n == Merge.DELETED && d != null) minOf(d, now) else stamp
            origins[n] = deviceId
        }
        val rec = Rec(spec.label, uuid, full, times, origins, store.nextVersion(), "")
        store.put(rec)
        rec
    }
}
