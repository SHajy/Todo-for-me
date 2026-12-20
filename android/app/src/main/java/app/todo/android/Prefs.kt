package app.todo.android

import android.content.Context

/** Small wrapper around SharedPreferences. The server URL is user-configurable (Settings screen). */
object Prefs {
    private const val FILE = "todo"
    private const val KEY_SERVER = "server_url"
    private const val KEY_NOTIFY = "notifications"
    private const val KEY_SEEN = "notified_ids"
    private const val KEY_SUMMARY_DAY = "summary_day"

    private fun sp(c: Context) = c.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    fun serverUrl(c: Context): String =
        normalize(sp(c).getString(KEY_SERVER, null) ?: BuildConfig.DEFAULT_SERVER_URL)

    fun setServerUrl(c: Context, url: String) = sp(c).edit().putString(KEY_SERVER, normalize(url)).apply()

    fun notificationsEnabled(c: Context) = sp(c).getBoolean(KEY_NOTIFY, true)
    fun setNotificationsEnabled(c: Context, on: Boolean) = sp(c).edit().putBoolean(KEY_NOTIFY, on).apply()

    /** Ids already announced (so a reminder never fires twice). */
    fun seen(c: Context): MutableSet<String> = sp(c).getStringSet(KEY_SEEN, emptySet())!!.toMutableSet()
    fun setSeen(c: Context, ids: Set<String>) =
        sp(c).edit().putStringSet(KEY_SEEN, ids.toList().takeLast(200).toSet()).apply()

    fun summaryDay(c: Context): String = sp(c).getString(KEY_SUMMARY_DAY, "") ?: ""
    fun setSummaryDay(c: Context, day: String) = sp(c).edit().putString(KEY_SUMMARY_DAY, day).apply()

    /** "192.168.1.20:8765" -> "http://192.168.1.20:8765"; strips trailing slashes. */
    fun normalize(raw: String): String {
        var u = raw.trim()
        if (u.isEmpty()) u = BuildConfig.DEFAULT_SERVER_URL
        if (!u.startsWith("http://") && !u.startsWith("https://")) u = "http://$u"
        return u.trimEnd('/')
    }
}
