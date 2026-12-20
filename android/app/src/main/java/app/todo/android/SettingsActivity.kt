package app.todo.android

import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.SwitchCompat
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/** Server address (e.g. the PC's LAN IP: http://192.168.1.20:8765) and notification toggle. */
class SettingsActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_settings)
        supportActionBar?.setDisplayHomeAsUpEnabled(true)

        val url = findViewById<EditText>(R.id.server_url)
        val status = findViewById<TextView>(R.id.status)
        val notify = findViewById<SwitchCompat>(R.id.notify_switch)
        url.setText(Prefs.serverUrl(this))
        notify.isChecked = Prefs.notificationsEnabled(this)

        findViewById<Button>(R.id.test).setOnClickListener {
            val target = Prefs.normalize(url.text.toString())
            status.setText(R.string.settings_testing)
            thread {
                val msg = try {
                    val c = URL("$target/cevrimdisi/").openConnection() as HttpURLConnection
                    c.connectTimeout = 5000; c.readTimeout = 5000
                    val code = c.responseCode
                    c.disconnect()
                    if (code == 200) getString(R.string.settings_ok) else getString(R.string.settings_http_error, code)
                } catch (e: Exception) {
                    getString(R.string.settings_unreachable)
                }
                runOnUiThread { status.text = msg }
            }
        }
        findViewById<Button>(R.id.save).setOnClickListener {
            Prefs.setServerUrl(this, url.text.toString())
            Prefs.setNotificationsEnabled(this, notify.isChecked)
            ReminderWorker.schedule(this)
            Toast.makeText(this, R.string.settings_saved, Toast.LENGTH_SHORT).show()
            finish()
        }
    }

    override fun onSupportNavigateUp(): Boolean { finish(); return true }
}
