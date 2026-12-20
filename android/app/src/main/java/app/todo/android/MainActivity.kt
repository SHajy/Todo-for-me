package app.todo.android

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.Menu
import android.view.MenuItem
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout

/** WebView shell around the Django app: sessions persist, pull-to-refresh, back navigation, offline page. */
class MainActivity : AppCompatActivity() {
    private lateinit var web: WebView
    private lateinit var refresh: SwipeRefreshLayout
    private var failedUrl: String? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        web = findViewById(R.id.web)
        refresh = findViewById(R.id.refresh)
        setupWebView()
        refresh.setColorSchemeResources(R.color.indigo)
        refresh.setOnRefreshListener { reloadOrRetry() }
        refresh.setOnChildScrollUpCallback { _, _ -> web.scrollY > 0 }

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (web.canGoBack()) web.goBack() else finish()
            }
        })

        NotificationHelper.ensureChannel(this)
        ReminderWorker.schedule(this)
        requestNotificationPermission()
        if (savedInstanceState != null) web.restoreState(savedInstanceState) else load(startPath(intent))
    }

    private fun startPath(i: Intent?): String = i?.data?.path?.takeIf { it.startsWith("/") } ?: "/bugun/"

    private fun load(path: String) {
        failedUrl = null
        web.loadUrl(Prefs.serverUrl(this) + path)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        load(startPath(intent))
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun setupWebView() {
        CookieManager.getInstance().apply {
            setAcceptCookie(true)
            setAcceptThirdPartyCookie(web, false)
        }
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            databaseEnabled = true
            cacheMode = WebSettings.LOAD_DEFAULT
            mediaPlaybackRequiresUserGesture = true
            userAgentString = "$userAgentString TodoAndroid/${BuildConfig.VERSION_NAME}"
        }
        web.addJavascriptInterface(Bridge(), "Android")
        web.webChromeClient = WebChromeClient()
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val uri = request.url
                val server = Uri.parse(Prefs.serverUrl(this@MainActivity))
                if (uri.scheme == "file" || (uri.host == server.host && uri.port == server.port)) return false
                startActivity(Intent(Intent.ACTION_VIEW, uri))
                return true
            }

            override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) {
                if (url?.startsWith("file:") != true) failedUrl = null
            }

            override fun onPageFinished(view: WebView, url: String?) {
                refresh.isRefreshing = false
                CookieManager.getInstance().flush() // persist the login session
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) {
                    failedUrl = request.url.toString()
                    refresh.isRefreshing = false
                    view.loadUrl("file:///android_asset/offline.html")
                }
            }
        }
    }

    private fun reloadOrRetry() {
        val target = failedUrl
        if (target != null) { failedUrl = null; web.loadUrl(target) } else if (web.url?.startsWith("file:") == true) {
            load("/bugun/")
        } else web.reload()
    }

    /** Called from assets/offline.html */
    inner class Bridge {
        @JavascriptInterface fun retry() = runOnUiThread { reloadOrRetry() }
        @JavascriptInterface fun openSettings() = runOnUiThread { startActivity(Intent(this@MainActivity, SettingsActivity::class.java)) }
        @JavascriptInterface fun serverUrl(): String = Prefs.serverUrl(this@MainActivity)
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menuInflater.inflate(R.menu.main, menu)
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean = when (item.itemId) {
        R.id.action_settings -> { startActivity(Intent(this, SettingsActivity::class.java)); true }
        R.id.action_reload -> { reloadOrRetry(); true }
        else -> super.onOptionsItemSelected(item)
    }

    private fun requestNotificationPermission() {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
    }

    override fun onResume() {
        super.onResume()
        // Server URL may have changed in Settings.
        val current = web.url
        if (current != null && !current.startsWith("file:") && !current.startsWith(Prefs.serverUrl(this))) load("/bugun/")
    }

    override fun onPause() {
        CookieManager.getInstance().flush()
        super.onPause()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        web.saveState(outState)
    }
}
