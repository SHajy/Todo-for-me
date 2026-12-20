package app.todo.core

import java.security.MessageDigest
import java.util.Base64
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/** HMAC signing and pairing crypto, byte-for-byte compatible with apps/sync/auth.py (docs/SYNC.md section 2). */
object Crypto {
    const val CODE_PREFIX = "todopair1."
    const val H_DEVICE = "X-Sync-Device"
    const val H_TS = "X-Sync-Timestamp"
    const val H_SIG = "X-Sync-Signature"
    const val MAX_SKEW = 300

    fun hex(b: ByteArray): String = b.joinToString("") { "%02x".format(it) }
    fun unhex(s: String): ByteArray = ByteArray(s.length / 2) { s.substring(2 * it, 2 * it + 2).toInt(16).toByte() }

    fun sha256Hex(data: ByteArray): String = hex(MessageDigest.getInstance("SHA-256").digest(data))

    fun hmacHex(key: ByteArray, msg: String): String {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(if (key.isEmpty()) ByteArray(1) else key, "HmacSHA256"))
        return hex(mac.doFinal(msg.toByteArray(Charsets.UTF_8)))
    }

    private fun proof(secret: String, vararg parts: String) = hmacHex(secret.toByteArray(Charsets.UTF_8), parts.joinToString("|"))

    /** HMAC(key_bytes, METHOD\npath_and_query\nts\nsha256hex(body)); `keyHex` is the 64-char shared key. */
    fun sign(keyHex: String, method: String, path: String, ts: String, body: ByteArray): String =
        hmacHex(unhex(keyHex), "${method.uppercase()}\n$path\n$ts\n${sha256Hex(body)}")

    /** Headers for a signed request. PUT blobs must pass an empty `signedBody` (content is sha256-checked). */
    fun signedHeaders(keyHex: String, myDevice: String, method: String, path: String, signedBody: ByteArray,
                      nowSeconds: Long = System.currentTimeMillis() / 1000): Map<String, String> {
        val ts = nowSeconds.toString()
        return mapOf(H_DEVICE to myDevice, H_TS to ts, H_SIG to sign(keyHex, method, path, ts, signedBody))
    }

    fun requestProof(secret: String, offerId: String, deviceB: String, nonceB: String) =
        proof(secret, "pair-req", offerId, deviceB, nonceB)

    fun responseProof(secret: String, offerId: String, deviceA: String, nonceA: String, nonceB: String) =
        proof(secret, "pair-res", offerId, deviceA, nonceA, nonceB)

    fun deriveKey(secret: String, offerId: String, nonceA: String, nonceB: String) =
        proof(secret, "key", offerId, nonceA, nonceB)

    fun constantTimeEquals(a: String, b: String) =
        MessageDigest.isEqual(a.toByteArray(Charsets.UTF_8), b.toByteArray(Charsets.UTF_8))

    class PairCode(val baseUrl: String, val offerId: String, val secret: String, val deviceId: String, val name: String)

    fun decodeCode(code: String): PairCode {
        val c = code.trim()
        require(c.startsWith(CODE_PREFIX)) { "not a pairing code" }
        val raw = String(Base64.getUrlDecoder().decode(c.removePrefix(CODE_PREFIX)), Charsets.UTF_8)
        val m = Json.obj(raw)
        require(listOf("u", "o", "s", "d").all { m[it] is String }) { "incomplete pairing code" }
        return PairCode(m["u"] as String, m["o"] as String, m["s"] as String, m["d"] as String, m["n"] as? String ?: "")
    }

    fun encodeCode(p: PairCode): String {
        val json = Json.write(linkedMapOf("u" to p.baseUrl, "o" to p.offerId, "s" to p.secret, "d" to p.deviceId, "n" to p.name))
        return CODE_PREFIX + Base64.getUrlEncoder().withoutPadding().encodeToString(json.toByteArray(Charsets.UTF_8))
    }

    /** Joining side of pairing: builds the request and verifies the host's reply. */
    class PairRequest(val body: Map<String, Any?>, val nonceB: String)

    fun pairRequest(code: PairCode, myDevice: String, myName: String, myBaseUrl: String, nonceB: String): PairRequest =
        PairRequest(linkedMapOf(
            "offer_id" to code.offerId, "device_id" to myDevice, "name" to myName, "base_url" to myBaseUrl,
            "nonce" to nonceB, "proof" to requestProof(code.secret, code.offerId, myDevice, nonceB)), nonceB)

    /** Returns the shared key (hex) or throws if the host could not prove knowledge of the secret. */
    fun finishPairing(code: PairCode, req: PairRequest, reply: Map<String, Any?>): String {
        val nonceA = reply["nonce"] as? String ?: error("bad pairing reply")
        val expected = responseProof(code.secret, code.offerId, code.deviceId, nonceA, req.nonceB)
        check(reply["device_id"] == code.deviceId && constantTimeEquals(expected, reply["proof"] as? String ?: "")) {
            "peer could not prove the pairing secret"
        }
        return deriveKey(code.secret, code.offerId, nonceA, req.nonceB)
    }
}
