package com.nepalpolice.field

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.webkit.GeolocationPermissions
import android.webkit.PermissionRequest
import android.webkit.SslErrorHandler
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.FrameLayout
import androidx.core.content.ContextCompat

/**
 * Hybrid host for the Nepal Police field app.
 *
 *  - Loads the full web field app (/m) inside a WebView so every feature works.
 *  - Requests native OS permissions (location / camera / notifications) up front —
 *    this is the real Android permission prompt that a plain browser on a
 *    self-signed origin never shows.
 *  - Auto-grants the WebView's own geolocation/camera requests (we already hold OS perms).
 *  - Trusts the server's self-signed TLS cert so https://<lan-ip>:8000 loads.
 *  - A JS bridge (window.NPBridge) lets the web app hand the logged-in officer id to
 *    the native FusedLocation foreground service for reliable background patrol tracking.
 */
class MainActivity : Activity() {

    private lateinit var webView: WebView
    private var fileCallback: ValueCallback<Array<Uri>>? = null

    private val prefs by lazy { getSharedPreferences("NP_PREFS", Context.MODE_PRIVATE) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        requestCorePermissions()

        val root = FrameLayout(this)
        webView = WebView(this)
        root.addView(webView)
        setContentView(root)
        configureWebView()

        val url = prefs.getString("SERVER_URL", "") ?: ""
        if (url.isBlank()) promptForServer() else loadApp(url)
    }

    // ---- permissions ----------------------------------------------------------
    private fun requestCorePermissions() {
        val want = mutableListOf(
            Manifest.permission.ACCESS_FINE_LOCATION,
            Manifest.permission.ACCESS_COARSE_LOCATION,
            Manifest.permission.CAMERA,
            Manifest.permission.RECORD_AUDIO
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            want.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        val missing = want.filter {
            ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isNotEmpty()) requestPermissions(missing.toTypedArray(), REQ_PERMS)
    }

    override fun onRequestPermissionsResult(req: Int, perms: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(req, perms, results)
        // Once foreground location is granted, ask for background location (Android 10+).
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_BACKGROUND_LOCATION) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.ACCESS_BACKGROUND_LOCATION), REQ_BG_LOC)
        }
    }

    private fun hasLocation() =
        ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED

    // ---- server config --------------------------------------------------------
    private fun promptForServer() {
        val input = EditText(this).apply {
            hint = "https://192.168.1.5:8000"
            setText(prefs.getString("SERVER_URL", "https://") ?: "https://")
        }
        AlertDialog.Builder(this)
            .setTitle("Command Server URL")
            .setMessage("Enter the OSINT server address (https://<ip>:8000).")
            .setView(input)
            .setCancelable(false)
            .setPositiveButton("Connect") { _, _ ->
                val url = input.text.toString().trim().trimEnd('/')
                prefs.edit().putString("SERVER_URL", url).apply()
                loadApp(url)
            }
            .show()
    }

    private fun loadApp(serverUrl: String) {
        webView.loadUrl("$serverUrl/m")
    }

    // ---- webview --------------------------------------------------------------
    private fun configureWebView() {
        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            setGeolocationEnabled(true)
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = true
            allowContentAccess = true
            cacheMode = android.webkit.WebSettings.LOAD_DEFAULT
            mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
            userAgentString = "$userAgentString NPFieldApp/1.0"
        }
        webView.addJavascriptInterface(NPBridge(), "NPBridge")

        webView.webViewClient = object : WebViewClient() {
            // Self-signed cert on the demo server: accept it so the app loads at all.
            override fun onReceivedSslError(view: WebView?, handler: SslErrorHandler?, error: SslError?) {
                handler?.proceed()
            }
            // Keep navigation inside the WebView (don't kick out to Chrome).
            override fun shouldOverrideUrlLoading(view: WebView?, url: String?): Boolean {
                if (url != null && (url.startsWith("http://") || url.startsWith("https://"))) {
                    view?.loadUrl(url); return true
                }
                return false
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            // The web app's navigator.geolocation request — grant since we hold OS perms.
            override fun onGeolocationPermissionsShowPrompt(origin: String?, cb: GeolocationPermissions.Callback?) {
                cb?.invoke(origin, hasLocation(), false)
            }
            // getUserMedia (camera) inside the page.
            override fun onPermissionRequest(request: PermissionRequest?) {
                request?.grant(request.resources)
            }
            // <input type="file"> (photo upload / capture).
            override fun onShowFileChooser(
                view: WebView?, callback: ValueCallback<Array<Uri>>?,
                params: FileChooserParams?
            ): Boolean {
                fileCallback?.onReceiveValue(null)
                fileCallback = callback
                val intent = params?.createIntent() ?: Intent(Intent.ACTION_GET_CONTENT).apply {
                    type = "*/*"; addCategory(Intent.CATEGORY_OPENABLE)
                }
                return try {
                    startActivityForResult(intent, REQ_FILE); true
                } catch (e: Exception) {
                    fileCallback = null; false
                }
            }
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQ_FILE) {
            val result = if (resultCode == Activity.RESULT_OK && data != null)
                WebChromeClient.FileChooserParams.parseResult(resultCode, data) else null
            fileCallback?.onReceiveValue(result)
            fileCallback = null
        }
    }

    override fun onBackPressed() {
        if (webView.canGoBack()) webView.goBack() else super.onBackPressed()
    }

    // ---- JS <-> native bridge -------------------------------------------------
    inner class NPBridge {
        /** Web app calls this after sign-in so native GPS knows who/where to report. */
        @android.webkit.JavascriptInterface
        fun onLogin(officerId: String) {
            val server = prefs.getString("SERVER_URL", "") ?: ""
            prefs.edit().putString("OFFICER_ID", officerId).putString("SERVER_URL", server).apply()
            if (hasLocation()) {
                val i = Intent(this@MainActivity, LocationService::class.java)
                ContextCompat.startForegroundService(this@MainActivity, i)
            }
            // Start the headless radio engine so the hardware PTT key + background
            // audio work even when the app is closed / screen off.
            ContextCompat.startForegroundService(this@MainActivity, Intent(this@MainActivity, PttService::class.java))
            PttService.instance?.appForeground = true
        }

        /** Web app calls this on sign-out / stop patrol. */
        @android.webkit.JavascriptInterface
        fun stopTracking() {
            stopService(Intent(this@MainActivity, LocationService::class.java))
        }

        /** Open Android's Accessibility settings so the user can turn on the PTT key. */
        @android.webkit.JavascriptInterface
        fun openAccessibilitySettings() {
            try { startActivity(Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS)) } catch (_: Exception) {}
        }

        /** True once the user has enabled the hardware-PTT accessibility service. */
        @android.webkit.JavascriptInterface
        fun isPttKeyEnabled(): Boolean {
            return try {
                val flat = android.provider.Settings.Secure.getString(
                    contentResolver, android.provider.Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: ""
                flat.contains("$packageName/.PttKeyService") || flat.contains("$packageName/com.nepalpolice.field.PttKeyService")
            } catch (e: Exception) { false }
        }
    }

    override fun onResume() { super.onResume(); PttService.instance?.appForeground = true }
    override fun onPause() { super.onPause(); PttService.instance?.appForeground = false }

    companion object {
        private const val REQ_PERMS = 1001
        private const val REQ_BG_LOC = 1002
        private const val REQ_FILE = 1003
    }
}
