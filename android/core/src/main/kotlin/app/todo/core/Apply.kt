package app.todo.core

class ApplyResult(var applied: Int = 0, var noop: Int = 0, var pending: Int = 0,
                  val rejected: MutableList<Map<String, Any?>> = ArrayList())

class BatchError(msg: String) : IllegalArgumentException(msg)

/** Port of apps/sync/apply.py: merges a received batch idempotently and independently of record order. */
class ApplyEngine(private val store: SyncStore) {
    private enum class St { APPLIED, NOOP, DEFER }
    private class Reject(msg: String) : Exception(msg)

    fun applyBatch(payload: Map<String, Any?>, remote: String): ApplyResult {
        if ((payload["v"] as? Number)?.toInt() != WIRE_VERSION) throw BatchError("unsupported protocol version")
        val incoming = payload["records"] as? List<*> ?: throw BatchError("records must be a list")
        val result = ApplyResult()
        store.transaction {
            val pending = store.pendingAll()
            store.pendingReplace(emptyList())
            var queue: List<Map<String, Any?>> = pending + incoming.filterIsInstance<Map<String, Any?>>()
            while (queue.isNotEmpty()) {
                val deferred = ArrayList<Map<String, Any?>>()
                var progress = false
                for (rec in queue) {
                    val st = try { applyOne(rec, remote) } catch (e: Reject) {
                        result.rejected.add(mapOf("model" to rec["model"], "uuid" to rec["uuid"], "reason" to (e.message ?: "")))
                        progress = true; continue
                    }
                    when (st) {
                        St.DEFER -> deferred.add(rec)
                        St.APPLIED -> { result.applied++; progress = true }
                        St.NOOP -> { result.noop++; progress = true }
                    }
                }
                if (!progress) break
                queue = deferred
            }
            val keep = LinkedHashMap<String, Map<String, Any?>>()
            for (rec in queue) storePending(keep, rec)
            store.pendingReplace(keep.values.toList())
            result.pending = queue.size
        }
        return result
    }

    private fun storePending(keep: MutableMap<String, Map<String, Any?>>, rec: Map<String, Any?>) {
        val key = "${rec["model"]}/${rec["uuid"]}"
        val old = keep[key]
        if (old == null || rec["deleted"] == true || old["deleted"] == true) { keep[key] = rec; return }
        val m = Merge.mergeFields(map(old["fields"]), strMap(old["updated_at"]), strMap(old["origins"]),
            map(rec["fields"]), strMap(rec["updated_at"]), strMap(rec["origins"]))
        keep[key] = rec + mapOf("fields" to m.vals, "updated_at" to m.times, "origins" to m.origins)
    }

    private fun applyOne(rec: Map<String, Any?>, remote: String): St {
        val spec = Schema.get(rec["model"] as? String) ?: throw Reject("unknown model")
        return try { applyRecord(spec, rec, remote) } catch (e: Reject) { throw e }
        catch (e: RuntimeException) { throw Reject("${e.javaClass.simpleName}: ${e.message}".take(200)) }
    }

    private fun canon(model: String, u: String) = store.alias(model, u) ?: u

    private fun uuidOf(v: Any?): String {
        val s = v as? String ?: throw Reject("bad uuid")
        if (!UUID_RE.matches(s)) throw Reject("bad uuid")
        return s.lowercase()
    }

    /** Returns (canonical uuid or null, missing). */
    private fun resolve(model: String, raw: Any?): Pair<String?, Boolean> {
        val u = canon(model, uuidOf(raw))
        val t = store.get(model, u)
        return when {
            t == null -> null to true
            t.isTombstone -> null to false
            else -> u to false
        }
    }

    @Suppress("UNCHECKED_CAST")
    private fun map(v: Any?): Map<String, Any?> = v as? Map<String, Any?> ?: emptyMap()
    private fun strMap(v: Any?): Map<String, String> = map(v).mapValues { it.value as? String ?: "" }

    private fun applyTombstone(spec: ModelSpec, u: String, rec: Map<String, Any?>, remote: String): St {
        val ts = rec["deleted_ts"] as? String ?: ""
        val origin = rec["origin"] as? String ?: ""
        if (ts.isEmpty()) throw Reject("tombstone without deleted_ts")
        val meta = store.get(spec.label, u)
        if (meta != null && meta.isTombstone && (ts to origin).compareTo(meta.tombstoneAt to meta.tombstoneOrigin) <= 0) return St.NOOP
        if (meta != null && !meta.isTombstone && Merge.newestTime(meta.times) > ts) return St.NOOP
        store.put(Rec(spec.label, u, emptyMap(), emptyMap(), emptyMap(), store.nextVersion(), remote, ts, origin))
        return St.APPLIED
    }

    private fun applyRecord(spec: ModelSpec, rec: Map<String, Any?>, remote: String): St {
        var u = canon(spec.label, uuidOf(rec["uuid"]))
        if (rec["deleted"] == true) return applyTombstone(spec, u, rec, remote)
        val incT = strMap(rec["updated_at"]).filterKeys { it in spec.known }
        val incV = map(rec["fields"]).filterKeys { it in incT }
        val incO = incT.keys.associateWith { strMap(rec["origins"])[it] ?: "" }
        if (incV.isEmpty()) throw Reject("no fields")
        var meta = store.get(spec.label, u)
        var aliased = false
        var row = meta?.takeIf { !it.isTombstone }
        if (row == null) {
            val other = store.findNatural(spec.label, spec.natural, incV)
            if (other != null) {
                store.putAlias(spec.label, u, other.uuid)
                row = other; u = other.uuid; meta = other; aliased = true
            }
        }
        if (meta != null && meta.isTombstone && row == null && Merge.newestTime(incT) <= meta.tombstoneAt) return St.NOOP
        val baseV = row?.fields ?: emptyMap(); val baseT = row?.times ?: emptyMap(); val baseO = row?.origins ?: emptyMap()
        val m = Merge.mergeFields(baseV, baseT, baseO, incV, incT, incO)
        val vals = LinkedHashMap(m.vals); val times = LinkedHashMap(m.times); val origins = LinkedHashMap(m.origins)
        val changed = HashSet(m.changed)
        if (Merge.reviveIfEdited(vals, times, origins, spec.soft)) changed.add(Merge.DELETED)
        val clocksMoved = row == null || times != baseT || origins != baseO
        if (changed.isEmpty() && !clocksMoved) return St.NOOP
        for (n in changed) if (n in spec.fks) {
            val raw = vals[n]
            if (raw == null) continue
            val (id, missing) = resolve(spec.fks.getValue(n).target, raw)
            if (missing) return St.DEFER
            if (id == null && spec.fks.getValue(n).required) return St.NOOP
            vals[n] = id
        }
        for (n in changed) if (n in spec.m2ms) {
            val ids = ArrayList<String>()
            for (raw in vals[n] as? List<*> ?: emptyList<Any?>()) {
                val (id, missing) = resolve(spec.m2ms.getValue(n), raw)
                if (missing) return St.DEFER
                if (id != null && id !in ids) ids.add(id)
            }
            vals[n] = ids.sorted()
        }
        val full = spec.blank(Merge.newestTime(times).ifEmpty { Clock.nowTs() })
        for ((k, v) in vals) full[k] = v
        // an aliased record is always re-sent: the peer may not know our canonical uuid yet (see docs/ANDROID.md)
        val same = incT.keys == times.keys && incT.all { (k, t) -> times[k] == t && origins[k] == incO[k] }
        store.put(Rec(spec.label, u, full, times, origins, store.nextVersion(), if (same && !aliased) remote else ""))
        return St.APPLIED
    }

    companion object {
        const val WIRE_VERSION = 1
        val UUID_RE = Regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
    }
}

private operator fun Pair<String, String>.compareTo(o: Pair<String, String>): Int {
    val c = first.compareTo(o.first)
    return if (c != 0) c else second.compareTo(o.second)
}
