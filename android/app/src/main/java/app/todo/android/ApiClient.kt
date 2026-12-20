package app.todo.android

import android.content.Context
import android.webkit.CookieManager
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

/**
 * Minimal native client that reuses the WebView login session (cookies from CookieManager).
 * Django's SessionAuthentication needs the CSRF header on unsafe methods, so we echo the csrftoken cookie.
 */
object ApiClient {
    data class Response(val code: Int, val body: String) {
        val ok get() = code in 200..299
    }

    private fun cookies(base: String): String = CookieManager.getInstance().getCookie(base) ?: ""

    private fun cookie(all: String, name: String): String =
        all.split(";").map { it.trim() }.firstOrNull { it.startsWith("$name=") }?.substringAfter("=") ?: ""

    fun hasSession(c: Context): Boolean = cookie(cookies(Prefs.serverUrl(c)), "sessionid").isNotEmpty()

    private fun open(c: Context, path: String, method: String): HttpURLConnection {
        val base = Prefs.serverUrl(c)
        val all = cookies(base)
        return (URL(base + path).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 8000
            readTimeout = 12000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Cookie", all)
            if (method != "GET") {
                setRequestProperty("X-CSRFToken", cookie(all, "csrftoken"))
                setRequestProperty("Origin", base)
                setRequestProperty("Referer", "$base/")
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                doOutput = true
            }
        }
    }

    private fun run(conn: HttpURLConnection, body: String? = null): Response = try {
        if (body != null) conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
        val code = conn.responseCode
        val stream = if (code in 200..399) conn.inputStream else conn.errorStream
        Response(code, stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: "")
    } catch (e: Exception) {
        Response(-1, e.message ?: "")
    } finally {
        conn.disconnect()
    }

    fun get(c: Context, path: String): Response = run(open(c, path, "GET"))

    /** POST /api/v1/quick-add/ with a fresh client_id so retries never create duplicates. */
    fun quickAdd(c: Context, text: String, clientId: String = UUID.randomUUID().toString()): Response {
        val json = JSONObject().put("text", text).put("client_id", clientId).toString()
        return run(open(c, "/api/v1/quick-add/", "POST"), json)
    }

    /** Task titles from a list endpoint (accepts a bare array or {"results": [...]}). */
    fun titles(body: String): List<String> = try {
        val arr = if (body.trimStart().startsWith("[")) JSONArray(body) else JSONObject(body).getJSONArray("results")
        (0 until arr.length()).map { arr.getJSONObject(it).optString("title") }.filter { it.isNotBlank() }
    } catch (e: Exception) {
        emptyList()
    }

    fun tasks(body: String): List<Pair<String, String>> = try {
        val arr = if (body.trimStart().startsWith("[")) JSONArray(body) else JSONObject(body).getJSONArray("results")
        (0 until arr.length()).map { arr.getJSONObject(it) }
            .map { it.opt("id").toString() to it.optString("title") }
            .filter { it.second.isNotBlank() }
    } catch (e: Exception) {
        emptyList()
    }
}
