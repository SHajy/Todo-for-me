package app.todo.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.IOException
import java.io.InputStream
import java.time.Instant

/** Rules of docs/SYNC.md section 5 and the pull/push loop, with two simulated devices. */
class SyncEngineTest {
    private val A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    private val B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    private var tick = 0L

    @Before fun clock() { tick = 0; Clock.source = { Instant.parse("2026-03-01T10:00:00Z").plusMillis(++tick * 1000) } }

    /** Peer side of the wire protocol over another store (what Django does). */
    class Loopback(val store: SyncStore, val deviceId: String, val remote: String, var down: Boolean = false) : Transport {
        private val engine = ApplyEngine(store)
        override fun request(method: String, path: String, body: ByteArray?, headers: Map<String, String>): Reply {
            if (down) throw IOException("down")
            if (path.startsWith("/sync/v1/changes")) {
                val since = Regex("since=(\\d+)").find(path)!!.groupValues[1].toLong()
                val b = Wire.exportChanges(store, since, 500, remote)
                val out = linkedMapOf("v" to 1, "device_id" to deviceId, "cursor" to b.cursor, "has_more" to b.hasMore, "records" to b.records)
                return Reply(200, Json.write(out).toByteArray())
            }
            if (path == "/sync/v1/apply") {
                val r = engine.applyBatch(Json.obj(String(body!!)), remote)
                return Reply(200, Json.write(mapOf("applied" to r.applied, "noop" to r.noop, "pending" to r.pending)).toByteArray())
            }
            return Reply(404)
        }
        override fun upload(path: String, data: InputStream, length: Long) = Reply(404)
    }

    class Mem : PeerState {
        override fun save(peer: PeerInfo) {}
        override fun recordResult(peer: PeerInfo, ok: Boolean, error: String) {}
    }

    private inner class Dev(val id: String) {
        val store = MemStore(); val ops = LocalOps(store, id)
        val peer = PeerInfo(if (id == A) B else A, "peer", "http://x", "00".repeat(32), 0, 0)
        fun syncWith(other: Dev, down: Boolean = false) =
            SyncRunner(store, id, peer, Loopback(other.store, other.id, id, down), Mem()).run()
    }

    private fun both(a: Dev, b: Dev) { a.syncWith(b); b.syncWith(a); a.syncWith(b) }

    private fun task(d: Dev, title: String) = d.ops.create("tasks.task", mapOf("title" to title))

    @Test fun createPropagatesAndEchoIsSuppressed() {
        val a = Dev(A); val b = Dev(B)
        val t = task(a, "Kira öde")
        val r = a.syncWith(b)
        assertTrue(r.ok); assertEquals(1, r.pushed)
        assertEquals("Kira öde", b.store.get("tasks.task", t.uuid)!!.str("title"))
        val r2 = b.syncWith(a)
        assertEquals(0, r2.pushed) // came from A: not echoed back
        assertEquals(0, a.syncWith(b).pushed)
    }

    @Test fun differentFieldsBothSurvive() {
        val a = Dev(A); val b = Dev(B)
        val t = task(a, "x"); a.syncWith(b)
        a.ops.update("tasks.task", t.uuid, mapOf("title" to "from A"))
        b.ops.update("tasks.task", t.uuid, mapOf("priority" to 1))
        both(a, b); both(b, a)
        for (d in listOf(a, b)) { val r = d.store.get("tasks.task", t.uuid)!!; assertEquals("from A", r.str("title")); assertEquals(1L, r.long("priority")) }
    }

    @Test fun sameFieldLastWriterWinsAndTiesGoToHigherOrigin() {
        val m = Merge.mergeFields(mapOf("title" to "a"), mapOf("title" to "2026-03-01T10:00:00.000000Z"), mapOf("title" to A),
            mapOf("title" to "b"), mapOf("title" to "2026-03-01T10:00:00.000000Z"), mapOf("title" to B))
        assertEquals("b", m.vals["title"])
        val m2 = Merge.mergeFields(mapOf("title" to "b"), mapOf("title" to "2026-03-01T10:00:00.000000Z"), mapOf("title" to B),
            mapOf("title" to "a"), mapOf("title" to "2026-03-01T10:00:00.000000Z"), mapOf("title" to A))
        assertEquals("b", m2.vals["title"])
    }

    @Test fun deleteVersusEdit() {
        val vals = mutableMapOf<String, Any?>("deleted_at" to "2026-03-01T10:00:05.000000Z", "title" to "x")
        val times = mutableMapOf("deleted_at" to "2026-03-01T10:00:05.000000Z", "title" to "2026-03-01T10:00:09.000000Z")
        val org = mutableMapOf("deleted_at" to A, "title" to B)
        assertTrue(Merge.reviveIfEdited(vals, times, org, true))
        assertNull(vals["deleted_at"]); assertEquals("2026-03-01T10:00:09.000000Z", times["deleted_at"]); assertEquals(B, org["deleted_at"])
        val vals2 = mutableMapOf<String, Any?>("deleted_at" to "2026-03-01T10:00:05.000000Z")
        val times2 = mutableMapOf("deleted_at" to "2026-03-01T10:00:05.000000Z", "title" to "2026-03-01T10:00:02.000000Z")
        assertTrue(!Merge.reviveIfEdited(vals2, times2, mutableMapOf("title" to A), true)); assertTrue(vals2["deleted_at"] != null)
    }

    @Test fun softDeleteTravelsAndRestoreWins() {
        val a = Dev(A); val b = Dev(B)
        val t = task(a, "x"); both(a, b)
        a.ops.softDelete("tasks.task", t.uuid); both(a, b)
        assertTrue(b.store.get("tasks.task", t.uuid)!!.isTrashed)
        b.ops.restore("tasks.task", t.uuid); both(b, a)
        assertTrue(!a.store.get("tasks.task", t.uuid)!!.isTrashed)
    }

    @Test fun hardDeleteTombstoneAndResurrectionRules() {
        val a = Dev(A); val b = Dev(B)
        val l = a.ops.create("labels.label", mapOf("name" to "iş")); both(a, b)
        a.ops.hardDelete("labels.label", l.uuid); both(a, b)
        assertTrue(b.store.get("labels.label", l.uuid)!!.isTombstone)
        // an old copy of the record must not resurrect it
        val old = Wire.recordOf(Rec("labels.label", l.uuid, mapOf("name" to "iş", "color" to "#000", "is_favorite" to false, "created_at" to "2026-01-01T00:00:00.000000Z"),
            mapOf("name" to "2026-01-01T00:00:00.000000Z"), mapOf("name" to B), 1))
        val res = ApplyEngine(a.store).applyBatch(mapOf("v" to 1, "records" to listOf(old)), B)
        assertEquals(1, res.noop); assertTrue(a.store.get("labels.label", l.uuid)!!.isTombstone)
    }

    @Test fun naturalKeyAliasMergesLabels() {
        val a = Dev(A); val b = Dev(B)
        val la = a.ops.create("labels.label", mapOf("name" to "iş")); val lb = b.ops.create("labels.label", mapOf("name" to "iş"))
        val ta = a.ops.create("tasks.task", mapOf("title" to "t", "labels" to listOf(la.uuid)))
        val tb = b.ops.create("tasks.task", mapOf("title" to "u", "labels" to listOf(lb.uuid)))
        both(a, b); both(b, a)
        for (d in listOf(a, b))
        for (d in listOf(a, b)) {
            assertEquals(1, d.store.live("labels.label").size)
            val only = d.store.live("labels.label").single().uuid
            assertEquals(listOf(only), d.store.get("tasks.task", ta.uuid)!!.list("labels"))
            assertEquals(listOf(only), d.store.get("tasks.task", tb.uuid)!!.list("labels"))
        }
    }

    @Test fun missingReferenceStaysPendingThenResolves() {
        val a = Dev(A)
        val child = Wire.recordOf(a.ops.create("tasks.checklistitem", mapOf("text" to "madde", "task" to "cccccccc-cccc-cccc-cccc-cccccccccccc")))
        val tk = Wire.recordOf(Rec("tasks.task", "cccccccc-cccc-cccc-cccc-cccccccccccc",
            Schema.get("tasks.task")!!.blank("2026-03-01T10:00:00.000000Z"), mapOf("title" to "2026-03-01T10:00:00.000000Z"), mapOf("title" to A), 1))
        val b = MemStore(); val eng = ApplyEngine(b)
        assertEquals(1, eng.applyBatch(mapOf("v" to 1, "records" to listOf(child)), A).pending)
        assertEquals(1, b.pending.size)
        val r = eng.applyBatch(mapOf("v" to 1, "records" to listOf(tk)), A)
        assertEquals(2, r.applied); assertEquals(0, b.pending.size); assertEquals(1, b.live("tasks.checklistitem").size)
        val again = eng.applyBatch(mapOf("v" to 1, "records" to listOf(tk, child)), A)
        assertEquals(0, again.applied) // idempotent
    }

    @Test fun badBatchesAndUnknownModels() {
        val eng = ApplyEngine(MemStore())
        try { eng.applyBatch(mapOf("v" to 2, "records" to emptyList<Any>()), A); throw AssertionError() } catch (e: BatchError) { }
        try { eng.applyBatch(mapOf("v" to 1, "records" to "x"), A); throw AssertionError() } catch (e: BatchError) { }
        val r = eng.applyBatch(mapOf("v" to 1, "records" to listOf(mapOf("model" to "nope.x", "uuid" to "cccccccc-cccc-cccc-cccc-cccccccccccc"))), A)
        assertEquals(1, r.rejected.size)
    }

    @Test fun unreachablePeerIsSilentWithError() {
        val a = Dev(A); val b = Dev(B); task(a, "x")
        val r = a.syncWith(b, down = true)
        assertTrue(!r.ok); assertTrue(r.error.startsWith("unreachable"))
        assertTrue(a.syncWith(b).ok)
    }

    @Test fun cursorResetRestartsFromZero() {
        val a = Dev(A); val b = Dev(B); task(b, "x"); task(b, "y")
        a.peer.lastPulled = 99 // peer DB was reset: it now reports a lower cursor
        var first = true
        val real = Loopback(b.store, B, A)
        val tr = object : Transport by real {
            override fun request(method: String, path: String, body: ByteArray?, headers: Map<String, String>): Reply {
                if (first && path.startsWith("/sync/v1/changes")) {
                    first = false
                    return Reply(200, Json.write(mapOf("v" to 1, "device_id" to B, "cursor" to 0, "has_more" to false, "records" to emptyList<Any>())).toByteArray())
                }
                return real.request(method, path, body, headers)
            }
        }
        val r = SyncRunner(a.store, A, a.peer, tr, Mem()).run()
        assertTrue(r.ok); assertEquals(2, a.store.live("tasks.task").size)
    }

    @Test fun recurringCompletionOnBothDevicesConvergesToOneAdvance() {
        val a = Dev(A); val b = Dev(B)
        val t = a.ops.create("tasks.task", mapOf("title" to "r", "due_date" to "2026-03-01"))
        both(a, b)
        a.ops.update("tasks.task", t.uuid, mapOf("due_date" to "2026-03-08"))
        b.ops.update("tasks.task", t.uuid, mapOf("due_date" to "2026-03-08"))
        both(a, b); both(b, a)
        assertEquals(1, a.store.live("tasks.task").size)
        assertEquals("2026-03-08", a.store.get("tasks.task", t.uuid)!!.str("due_date"))
        assertEquals(a.store.get("tasks.task", t.uuid)!!.fields["due_date"], b.store.get("tasks.task", t.uuid)!!.fields["due_date"])
    }
}
