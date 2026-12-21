package app.todo.core

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL

/** JDK HTTP transport (same signing as the OkHttp one in :app) used by tools/live_sync_check.py. */
class JdkTransport(private val base: String, private val key: String, private val me: String) : Transport {
    private fun call(method: String, path: String, signedBody: ByteArray, headers: Map<String, String>, write: ((java.io.OutputStream) -> Unit)?): Reply {
        val c = URL(base.trimEnd('/') + path).openConnection() as HttpURLConnection
        c.requestMethod = method; c.connectTimeout = 3000; c.readTimeout = 20000
        (Crypto.signedHeaders(key, me, method, path, signedBody) + headers).forEach { (k, v) -> c.setRequestProperty(k, v) }
        if (write != null) { c.doOutput = true; write(c.outputStream) }
        val code = c.responseCode
        val bytes = (if (code >= 400) c.errorStream else c.inputStream)?.use { it.readBytes() } ?: ByteArray(0)
        return Reply(code, bytes, c.headerFields.filterKeys { it != null }.mapValues { it.value.first() })
    }
    override fun request(method: String, path: String, body: ByteArray?, headers: Map<String, String>) =
        call(method, path, body ?: ByteArray(0), headers + ("Content-Type" to "application/json"), body?.let { b -> { o -> o.write(b) } })
    override fun upload(path: String, data: InputStream, length: Long) =
        call("PUT", path, ByteArray(0), mapOf("Content-Type" to "application/octet-stream"), { o -> data.copyTo(o) })
}

class FileBlobs(private val dir: java.io.File, private val store: MemStore) : BlobFiles {
    private fun f(sha: String) = java.io.File(dir, sha)
    private fun part(sha: String) = java.io.File(dir, "$sha.part")
    override fun missing() = store.live("sync.syncblob").filter { !f(it.str("sha256")).exists() }.map { it.str("sha256") to it.long("size") }
    override fun has(sha: String) = f(sha).exists()
    override fun partSize(sha: String) = part(sha).takeIf { it.exists() }?.length() ?: 0L
    override fun appendPart(sha: String, bytes: ByteArray, truncate: Boolean) { if (truncate) part(sha).delete(); part(sha).appendBytes(bytes) }
    override fun finish(sha: String): Boolean {
        if (Crypto.sha256Hex(part(sha).readBytes()) != sha) { part(sha).delete(); return false }
        part(sha).renameTo(f(sha)); return true
    }
    override fun discardPart(sha: String) { part(sha).delete() }
    override fun open(sha: String) = f(sha).takeIf { it.exists() }?.let { it.inputStream() to it.length() }
}

/** Usage: LiveSyncKt <pairing-code> <workdir>  -> pairs, syncs, creates a task + blob, syncs again. Prints JSON summary. */
fun main(args: Array<String>) {
    val code = Crypto.decodeCode(args[0]); val dir = java.io.File(args[1]).also { it.mkdirs() }
    val me = "cccccccc-cccc-cccc-cccc-cccccccccccc"
    val nonceB = "nonceB-" + System.nanoTime()
    val req = Crypto.pairRequest(code, me, "Kotlin JVM", "", nonceB)
    val c = URL(code.baseUrl.trimEnd('/') + "/sync/v1/pair").openConnection() as HttpURLConnection
    c.requestMethod = "POST"; c.doOutput = true; c.setRequestProperty("Content-Type", "application/json")
    c.outputStream.write(Json.write(req.body).toByteArray())
    check(c.responseCode == 200) { "pairing refused: HTTP ${c.responseCode}" }
    val key = Crypto.finishPairing(code, req, Json.obj(c.inputStream.readBytes().toString(Charsets.UTF_8)))
    val store = MemStore(); val ops = LocalOps(store, me)
    val peer = PeerInfo(code.deviceId, "pc", code.baseUrl, key, 0, 0)
    val tr = JdkTransport(code.baseUrl, key, me)
    val state = object : PeerState { override fun save(peer: PeerInfo) {}; override fun recordResult(peer: PeerInfo, ok: Boolean, error: String) {} }
    val blobs = FileBlobs(dir, store)
    val r1 = SyncRunner(store, me, peer, tr, state, blobs).run()
    val pulled = store.live("tasks.task").map { it.str("title") }
    val lab = ops.create("labels.label", mapOf("name" to "kotlin-label"))
    val t = ops.create("tasks.task", mapOf("title" to "from kotlin", "due_date" to "2026-04-01", "labels" to listOf(lab.uuid),
        "recurrence" to mapOf("freq" to "monthly", "interval" to 1)))
    ops.create("tasks.checklistitem", mapOf("text" to "madde", "task" to t.uuid))
    val bytes = ByteArray(300_000) { (it % 251).toByte() }; val sha = Crypto.sha256Hex(bytes)
    java.io.File(dir, sha).writeBytes(bytes)
    ops.create("sync.syncblob", mapOf("sha256" to sha, "size" to bytes.size.toLong(), "name" to "k.bin", "content_type" to "application/octet-stream"))
    val r2 = SyncRunner(store, me, peer, tr, state, blobs).run()
    println(Json.write(mapOf("pull_ok" to r1.ok, "pull_err" to r1.error, "pulled_titles" to pulled, "push_ok" to r2.ok,
        "push_err" to r2.error, "pushed" to r2.pushed, "blobs_up" to r2.blobsUp, "task_uuid" to t.uuid, "sha" to sha,
        "downloaded_blobs" to r1.blobsDown, "pending" to store.pending.size)))
}
