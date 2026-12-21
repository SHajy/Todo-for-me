package app.todo.android.sync

import app.todo.core.Crypto
import app.todo.core.Reply
import app.todo.core.Transport
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okio.BufferedSink
import okio.source
import java.io.IOException
import java.io.InputStream
import java.util.concurrent.TimeUnit

/** HMAC-signed HTTP to one peer (docs/SYNC.md section 2.2). Network trouble surfaces as [IOException]. */
class OkTransport(private val baseUrl: String, private val keyHex: String, private val myDevice: String) : Transport {
    private fun build(method: String, path: String, signedBody: ByteArray, headers: Map<String, String>, body: RequestBody?): Request {
        val b = Request.Builder().url(baseUrl.trimEnd('/') + path)
        (Crypto.signedHeaders(keyHex, myDevice, method, path, signedBody) + headers).forEach { (k, v) -> b.header(k, v) }
        return b.method(method, body).build()
    }

    private fun exec(req: Request): Reply = client.newCall(req).execute().use { r ->
        Reply(r.code, r.body?.bytes() ?: ByteArray(0), r.headers.toMultimap().mapValues { it.value.first() })
    }

    override fun request(method: String, path: String, body: ByteArray?, headers: Map<String, String>): Reply {
        val rb = when {
            body != null -> body.toRequestBody(JSON)
            method == "POST" || method == "PUT" -> ByteArray(0).toRequestBody(JSON)
            else -> null
        }
        return exec(build(method, path, body ?: ByteArray(0), headers, rb))
    }

    override fun upload(path: String, data: InputStream, length: Long): Reply {
        val rb = object : RequestBody() {
            override fun contentType() = "application/octet-stream".toMediaType()
            override fun contentLength() = length
            override fun writeTo(sink: BufferedSink) { data.source().use { sink.writeAll(it) } }
        }
        return exec(build("PUT", path, ByteArray(0), emptyMap(), rb))
    }

    companion object {
        private val JSON = "application/json".toMediaType()
        val client: OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(3, TimeUnit.SECONDS).readTimeout(30, TimeUnit.SECONDS).writeTimeout(60, TimeUnit.SECONDS).build()
    }
}
