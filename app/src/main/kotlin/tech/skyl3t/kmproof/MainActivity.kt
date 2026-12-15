package tech.skyl3t.kmproof

import android.app.Activity
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.webkit.WebView
import android.webkit.WebViewClient

/** Shows the page served by Python on 127.0.0.1 in a WebView. */
class MainActivity : Activity() {

    private lateinit var web: WebView
    private val handler = Handler(Looper.getMainLooper())
    private var loaded = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        web = WebView(this)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.webViewClient = WebViewClient()
        // A WebView ignores its own padding, so the insets go on a frame around it.
        val frame = android.widget.FrameLayout(this)
        frame.addView(web)
        setContentView(frame)
        // Android 15+ draws apps edge to edge: keep the page clear of the status bar, cutout and navigation bar.
        frame.setOnApplyWindowInsetsListener { v, insets ->
            if (Build.VERSION.SDK_INT >= 30) {
                val b = insets.getInsets(
                    android.view.WindowInsets.Type.systemBars() or android.view.WindowInsets.Type.displayCutout()
                )
                v.setPadding(b.left, b.top, b.right, b.bottom)
            } else {
                @Suppress("DEPRECATION")
                v.setPadding(insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                    insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
            }
            insets
        }
        web.loadData("<h2 style='font-family:sans-serif'>Starting Python...</h2>", "text/html", "utf-8")

        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(arrayOf("android.permission.POST_NOTIFICATIONS"), 1)
        }
        val svc = Intent(this, KmService::class.java)
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(svc) else startService(svc)
        poll()
    }

    private fun poll() {
        if (loaded) return
        val url = KmService.url
        val err = KmService.error
        when {
            url != null -> { loaded = true; web.loadUrl(url) }
            err != null -> {
                loaded = true
                web.loadData("<pre>Python failed to start:\n" + err.replace("<", "&lt;") + "</pre>", "text/html", "utf-8")
            }
            else -> handler.postDelayed({ poll() }, 200)
        }
    }
}
