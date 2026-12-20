package app.todo.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** docs/SYNC.md section 8 test vectors (also regenerated from Django by tools/crosscheck_sync_vectors.py). */
class CryptoTest {
    private val offer = "11111111-1111-1111-1111-111111111111"
    private val devA = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    private val devB = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"

    @Test fun signGet() = assertEquals("384ec232e42fa8013c047d061afc107c5fc335beeb3153e8a48c0c0c31415b67",
        Crypto.sign("00".repeat(32), "GET", "/sync/v1/changes?since=0", "1700000000", ByteArray(0)))

    @Test fun signPost() = assertEquals("8f981b5e7b3ded695798d8100c49f480ce0015bd177a68c24133291ea69f16c3",
        Crypto.sign("0f".repeat(32), "POST", "/sync/v1/apply", "1700000000", "{\"v\":1,\"records\":[]}".toByteArray()))

    @Test fun pairingVectors() {
        assertEquals("7faf47b0cbc24be5098a579b5e66dc4db2a8882f77b4c06a608fa6ccc6684e6f",
            Crypto.requestProof("s3cret", offer, devB, "nonceB-1234567890"))
        assertEquals("b153606c458e61d449ca734a804bc7126f8d2e80e159021d618a8565e1daeaf6",
            Crypto.responseProof("s3cret", offer, devA, "nonceA-1234567890", "nonceB-1234567890"))
        assertEquals("62203f110cf39d2b121d882e6b6c8076f54ca199b0165a6c42f6095a28f2f044",
            Crypto.deriveKey("s3cret", offer, "nonceA-1234567890", "nonceB-1234567890"))
    }

    @Test fun pairingFlowAndTamper() {
        val code = Crypto.PairCode("http://192.168.1.5:8000", offer, "s3cret", devA, "PC")
        val parsed = Crypto.decodeCode(Crypto.encodeCode(code))
        assertEquals("http://192.168.1.5:8000", parsed.baseUrl); assertEquals(devA, parsed.deviceId); assertEquals("PC", parsed.name)
        val req = Crypto.pairRequest(parsed, devB, "Phone", "", "nonceB-1234567890")
        assertEquals("7faf47b0cbc24be5098a579b5e66dc4db2a8882f77b4c06a608fa6ccc6684e6f", req.body["proof"])
        val good = mapOf("device_id" to devA, "nonce" to "nonceA-1234567890",
            "proof" to "b153606c458e61d449ca734a804bc7126f8d2e80e159021d618a8565e1daeaf6")
        assertEquals("62203f110cf39d2b121d882e6b6c8076f54ca199b0165a6c42f6095a28f2f044", Crypto.finishPairing(parsed, req, good))
        try { Crypto.finishPairing(parsed, req, good + ("proof" to "00")); throw AssertionError() } catch (e: IllegalStateException) { }
    }

    @Test fun badCodes() {
        for (c in listOf("hello", "todopair1.!!!", "todopair1." + java.util.Base64.getUrlEncoder().withoutPadding().encodeToString("{\"u\":\"x\"}".toByteArray())))
            try { Crypto.decodeCode(c); throw AssertionError(c) } catch (e: IllegalArgumentException) { }
    }

    @Test fun signedHeadersShape() {
        val h = Crypto.signedHeaders("00".repeat(32), devB, "GET", "/sync/v1/changes?since=0", ByteArray(0), 1700000000)
        assertEquals("384ec232e42fa8013c047d061afc107c5fc335beeb3153e8a48c0c0c31415b67", h[Crypto.H_SIG]); assertEquals(devB, h[Crypto.H_DEVICE])
        assertTrue(h[Crypto.H_TS] == "1700000000")
    }

    @Test fun jsonRoundTrip() {
        val v = mapOf("a" to listOf(1L, 2.5, null, true, "é\n\"x\u0001"), "b" to mapOf("n" to 0.0))
        assertTrue(Json.same(v, Json.parse(Json.write(v))))
        assertEquals("{\"x\":0.0}", Json.write(mapOf("x" to 0.0)))
    }
}
