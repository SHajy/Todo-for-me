package app.todo.android.sync

import app.todo.android.data.RoomStore
import app.todo.core.BlobFiles
import app.todo.core.Crypto
import java.io.File
import java.io.InputStream
import java.security.MessageDigest

/** On-device blob bytes (`blobs/<sha>`, partial downloads in `<sha>.part` so they resume). */
class BlobStore(private val dir: File, private val store: RoomStore) : BlobFiles {
    init { dir.mkdirs() }
    private fun file(sha: String) = File(dir, sha)
    private fun part(sha: String) = File(dir, "$sha.part")
    private fun valid(sha: String) = sha.length == 64 && sha.all { it in '0'..'9' || it in 'a'..'f' }

    override fun missing(): List<Pair<String, Long>> =
        store.liveOf("sync.syncblob").filter { valid(it.str("sha256")) && !file(it.str("sha256")).exists() }
            .map { it.str("sha256") to it.long("size") }

    override fun has(sha: String) = valid(sha) && file(sha).exists()
    override fun partSize(sha: String) = part(sha).takeIf { it.exists() }?.length() ?: 0L

    override fun appendPart(sha: String, bytes: ByteArray, truncate: Boolean) {
        require(valid(sha))
        if (truncate) part(sha).delete()
        part(sha).appendBytes(bytes)
    }

    override fun finish(sha: String): Boolean {
        val md = MessageDigest.getInstance("SHA-256")
        part(sha).inputStream().use { ins -> val buf = ByteArray(65536); while (true) { val n = ins.read(buf); if (n < 0) break; md.update(buf, 0, n) } }
        if (Crypto.hex(md.digest()) != sha) { part(sha).delete(); return false }
        return part(sha).renameTo(file(sha))
    }

    override fun discardPart(sha: String) { part(sha).delete() }

    override fun open(sha: String): Pair<InputStream, Long>? =
        if (has(sha)) file(sha).let { it.inputStream() to it.length() } else null
}
