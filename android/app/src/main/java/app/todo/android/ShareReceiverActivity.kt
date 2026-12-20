package app.todo.android

import android.content.Intent
import android.os.Bundle
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import kotlin.concurrent.thread

/** "Share -> Todo": POSTs the shared text to /api/v1/quick-add/ using the WebView session cookie. */
class ShareReceiverActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val text = listOfNotNull(
            intent.getStringExtra(Intent.EXTRA_SUBJECT),
            intent.getStringExtra(Intent.EXTRA_TEXT),
        ).joinToString(" ").trim()
        if (text.isEmpty()) { finish(); return }
        if (!ApiClient.hasSession(this)) {
            Toast.makeText(this, R.string.share_login_first, Toast.LENGTH_LONG).show()
            startActivity(Intent(this, MainActivity::class.java))
            finish(); return
        }
        val app = applicationContext
        thread {
            val r = ApiClient.quickAdd(app, text.take(500))
            val msg = when {
                r.ok -> R.string.share_added
                r.code == 401 || r.code == 403 -> R.string.share_login_first
                r.code == -1 -> R.string.settings_unreachable
                else -> R.string.share_failed
            }
            runOnUiThread { Toast.makeText(app, msg, Toast.LENGTH_LONG).show(); finish() }
            TodoWidget.requestRefresh(app)
        }
    }
}
