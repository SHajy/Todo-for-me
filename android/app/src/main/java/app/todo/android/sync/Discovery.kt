package app.todo.android.sync

import app.todo.core.Json
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.SocketTimeoutException

class Discovered(val deviceId: String, val name: String, val url: String)

/** LAN discovery (docs/SYNC.md section 9): broadcast DISCOVER on UDP 47017 and collect replies for about a second. */
object Discovery {
    const val PORT = 47017
    private const val MAGIC = "todo-sync-discover/1"

    suspend fun scan(timeoutMs: Int = 1200): List<Discovered> = withContext(Dispatchers.IO) {
        val found = LinkedHashMap<String, Discovered>()
        try {
            DatagramSocket().use { s ->
                s.broadcast = true
                s.soTimeout = 250
                val msg = Json.write(mapOf("magic" to MAGIC)).toByteArray()
                s.send(DatagramPacket(msg, msg.size, InetAddress.getByName("255.255.255.255"), PORT))
                val end = System.currentTimeMillis() + timeoutMs
                val buf = ByteArray(2048)
                while (System.currentTimeMillis() < end) {
                    try {
                        val p = DatagramPacket(buf, buf.size)
                        s.receive(p)
                        val m = Json.obj(String(p.data, 0, p.length, Charsets.UTF_8))
                        if (m["magic"] == "$MAGIC-reply") {
                            val id = m["device_id"] as? String ?: continue
                            found[id] = Discovered(id, m["name"] as? String ?: "", m["url"] as? String ?: "")
                        }
                    } catch (e: SocketTimeoutException) { /* keep listening */ } catch (e: IllegalArgumentException) { /* junk packet */ }
                }
            }
        } catch (e: java.io.IOException) { /* no network: empty list */ }
        found.values.toList()
    }
}
