package app.todo.android.sync

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import app.todo.android.TodoApp
import app.todo.android.data.PeerEntity
import app.todo.android.widget.TodayWidget
import app.todo.core.Crypto
import app.todo.core.Json
import app.todo.core.PeerInfo
import app.todo.core.PeerState
import app.todo.core.SyncResult
import app.todo.core.SyncRunner
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.security.SecureRandom

class SyncStatus(val running: Boolean = false, val message: String = "", val at: Long = 0)

/** Pairing and the pull-then-push loop over every paired peer. Unreachable peers are skipped silently. */
class SyncManager(private val app: TodoApp) {
    private val dao get() = app.db.dao()
    private val lock = Mutex()
    private val _status = MutableStateFlow(SyncStatus())
    val status: StateFlow<SyncStatus> = _status
    @Volatile private var lastTrigger = 0L

    private val blobs by lazy { BlobStore(app.meetings.dir, app.store) }

    private val sink = object : PeerState {
        override fun save(peer: PeerInfo) {
            val cur = dao.peers().firstOrNull { it.deviceId == peer.deviceId } ?: return
            dao.putPeer(cur.copy(lastPulled = peer.lastPulled, lastPushed = peer.lastPushed))
        }
        override fun recordResult(peer: PeerInfo, ok: Boolean, error: String) {
            val cur = dao.peers().firstOrNull { it.deviceId == peer.deviceId } ?: return
            dao.putPeer(cur.copy(lastError = error, lastSyncAt = if (ok) System.currentTimeMillis() else cur.lastSyncAt))
        }
    }

    suspend fun syncAll(): List<SyncResult> = withContext(Dispatchers.IO) {
        if (!lock.tryLock()) return@withContext emptyList()
        try {
            val peers = dao.peers().filter { it.baseUrl.isNotBlank() }
            if (peers.isEmpty()) return@withContext emptyList()
            _status.value = SyncStatus(running = true)
            val results = peers.map { p ->
                val info = PeerInfo(p.deviceId, p.name, p.baseUrl, p.sharedKey, p.lastPulled, p.lastPushed)
                SyncRunner(app.store, app.deviceId, info, OkTransport(p.baseUrl, p.sharedKey, app.deviceId), sink, blobs).run()
            }
            val ok = results.count { it.ok }
            _status.value = SyncStatus(false, if (ok == results.size) "ok" else results.firstOrNull { !it.ok }?.error ?: "", System.currentTimeMillis())
            if (results.any { it.ok && (it.pulled > 0) }) TodayWidget.refresh(app)
            results
        } finally { lock.unlock() }
    }

    /** Fire-and-forget (app open, network change, "sync now"). */
    fun syncSoon() { app.scope.launch { syncAll() } }

    /** Joins a peer with a `todopair1.` code. Throws with a readable message on failure. */
    suspend fun pair(rawCode: String): PeerEntity = withContext(Dispatchers.IO) {
        val code = try { Crypto.decodeCode(rawCode) } catch (e: Exception) { throw IllegalArgumentException("code") }
        val nonce = ByteArray(16).also { SecureRandom().nextBytes(it) }.let(Crypto::hex)
        val req = Crypto.pairRequest(code, app.deviceId, app.deviceName, "", nonce)
        val http = Request.Builder().url(code.baseUrl.trimEnd('/') + "/sync/v1/pair")
            .post(Json.write(req.body).toRequestBody("application/json".toMediaType())).build()
        val reply = OkTransport.client.newCall(http).execute().use { r ->
            check(r.isSuccessful) { "refused:${r.code}" }
            Json.obj(r.body!!.string())
        }
        val key = Crypto.finishPairing(code, req, reply)
        val peer = PeerEntity(code.deviceId, (reply["name"] as? String)?.takeIf { it.isNotBlank() } ?: code.name.ifBlank { code.baseUrl }, code.baseUrl, key)
        dao.putPeer(peer)
        syncSoon()
        peer
    }

    fun unpair(deviceId: String) { app.scope.launch(Dispatchers.IO) { dao.deletePeer(deviceId) } }

    /** Syncs shortly after the device gets (back) on a network, debounced. */
    fun watchNetwork() {
        val cm = app.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        cm.registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                val now = System.currentTimeMillis()
                if (now - lastTrigger < 30_000) return
                lastTrigger = now
                app.scope.launch { delay(1500); syncAll() }
            }
        })
    }
}
