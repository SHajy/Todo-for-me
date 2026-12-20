package app.todo.core

import java.io.IOException
import java.io.InputStream

class SyncException(msg: String) : Exception(msg)

class Reply(val status: Int, val body: ByteArray = ByteArray(0), val headers: Map<String, String> = emptyMap()) {
    fun json(): Map<String, Any?> = if (body.isEmpty()) emptyMap() else Json.obj(String(body, Charsets.UTF_8))
    fun header(n: String): String? = headers.entries.firstOrNull { it.key.equals(n, true) }?.value
}

/** Signed HTTP to one peer. Implementations throw [IOException] when unreachable. */
interface Transport {
    fun request(method: String, path: String, body: ByteArray? = null, headers: Map<String, String> = emptyMap()): Reply
    /** PUT of raw bytes (blob upload; signature covers an empty body). */
    fun upload(path: String, data: InputStream, length: Long): Reply
}

/** Bytes of content-addressed blobs on this device. */
interface BlobFiles {
    /** (sha256, size) of live blob records whose bytes are not here yet. */
    fun missing(): List<Pair<String, Long>>
    fun has(sha: String): Boolean
    fun partSize(sha: String): Long
    fun appendPart(sha: String, bytes: ByteArray, truncate: Boolean)
    /** Verifies sha256 of the part file and moves it into place; false (and discards) on mismatch. */
    fun finish(sha: String): Boolean
    fun discardPart(sha: String)
    fun open(sha: String): Pair<InputStream, Long>?
}

class PeerInfo(val deviceId: String, val name: String, val baseUrl: String, val sharedKey: String,
               var lastPulled: Long, var lastPushed: Long)

interface PeerState {
    fun save(peer: PeerInfo)
    fun recordResult(peer: PeerInfo, ok: Boolean, error: String)
}

class SyncResult(val ok: Boolean, val pulled: Int, val pushed: Int, val blobsDown: Int, val blobsUp: Int, val error: String)

/** Pull, push, then blobs (docs/SYNC.md section 6). Unreachable peers never throw: see [SyncResult.error]. */
class SyncRunner(private val store: SyncStore, private val myDevice: String, private val peer: PeerInfo,
                 private val tr: Transport, private val state: PeerState, private val blobs: BlobFiles? = null) {
    private val engine = ApplyEngine(store)

    fun run(): SyncResult {
        var pulled = 0; var pushed = 0; var down = 0; var up = 0
        val result = try {
            pulled = pull(); pushed = push()
            if (blobs != null) { down = downloadBlobs(blobs); up = uploadBlobs(blobs) }
            SyncResult(true, pulled, pushed, down, up, "")
        } catch (e: SyncException) { SyncResult(false, pulled, pushed, down, up, e.message ?: "")
        } catch (e: IOException) { SyncResult(false, pulled, pushed, down, up, "unreachable: ${e.javaClass.simpleName}") }
        state.recordResult(peer, result.ok, result.error)
        return result
    }

    private fun pull(): Int {
        var cursor = peer.lastPulled; var applied = 0; var resets = 0
        while (true) {
            val r = tr.request("GET", "/sync/v1/changes?since=$cursor&limit=500")
            if (r.status != 200) throw SyncException("pull failed: HTTP ${r.status}")
            val data = try { r.json() } catch (e: IllegalArgumentException) { throw SyncException("bad response") }
            if (data["device_id"] != peer.deviceId) throw SyncException("peer identity changed")
            val newCursor = (data["cursor"] as? Number)?.toLong() ?: 0L
            if (newCursor < cursor && resets == 0) { cursor = 0; resets = 1; continue }
            try {
                store.transaction {
                    applied += engine.applyBatch(data, peer.deviceId).applied
                    peer.lastPulled = newCursor
                    state.save(peer)
                }
            } catch (e: BatchError) { throw SyncException(e.message ?: "bad batch") }
            cursor = newCursor
            if (data["has_more"] != true) return applied
        }
    }

    private fun push(): Int {
        var since = peer.lastPushed; var sent = 0
        while (true) {
            val batch = Wire.exportChanges(store, since, Wire.PUSH_LIMIT, peer.deviceId)
            if (batch.records.isNotEmpty()) {
                val body = Json.write(linkedMapOf("v" to 1, "device_id" to myDevice, "records" to batch.records))
                val r = tr.request("POST", "/sync/v1/apply", body.toByteArray(Charsets.UTF_8))
                if (r.status != 200) throw SyncException("push failed: HTTP ${r.status}")
                sent += batch.records.size
            }
            since = batch.cursor
            peer.lastPushed = since
            state.save(peer)
            if (!batch.hasMore) return sent
        }
    }

    private fun downloadBlobs(files: BlobFiles): Int {
        var n = 0
        for ((sha, _) in files.missing()) if (download(files, sha)) n++
        return n
    }

    private fun download(files: BlobFiles, sha: String): Boolean {
        var have = files.partSize(sha); var restarted = false
        while (true) {
            val r = tr.request("GET", "/sync/v1/blob/$sha", null, mapOf("Range" to "bytes=$have-${have + CHUNK - 1}"))
            when (r.status) {
                404 -> return false
                416 -> {
                    if (have == 0L || restarted) throw SyncException("blob range rejected")
                    files.discardPart(sha); have = 0; restarted = true; continue
                }
                200 -> { files.appendPart(sha, r.body, true); have = r.body.size.toLong(); return finish(files, sha) }
                206 -> {
                    files.appendPart(sha, r.body, false)
                    have += r.body.size
                    val total = r.header("Content-Range")?.substringAfter('/')?.trim()?.toLongOrNull()
                        ?: throw SyncException("blob without Content-Range")
                    if (have >= total) return finish(files, sha)
                    if (r.body.isEmpty()) throw SyncException("blob stalled")
                }
                else -> throw SyncException("blob download failed: HTTP ${r.status}")
            }
        }
    }

    private fun finish(files: BlobFiles, sha: String): Boolean {
        if (!files.finish(sha)) throw SyncException("blob hash mismatch")
        return true
    }

    private fun uploadBlobs(files: BlobFiles): Int {
        val r = tr.request("GET", "/sync/v1/blobs/missing")
        if (r.status != 200) return 0
        var n = 0
        for (sha in r.json()["missing"] as? List<*> ?: emptyList<Any?>()) {
            val s = sha as? String ?: continue
            val (stream, len) = files.open(s) ?: continue
            val u = stream.use { tr.upload("/sync/v1/blob/$s", it, len) }
            if (u.status !in listOf(200, 201)) throw SyncException("blob upload failed: HTTP ${u.status}")
            n++
        }
        return n
    }

    companion object { const val CHUNK = 1L shl 20 }
}
