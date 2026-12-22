package tech.skyl3t.songstudy

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import org.json.JSONObject

/**
 * The window: the app's own page from the local server, in a WebView (spec §7). Only the app's page is shown here;
 * any other address opens in the browser. The page gets a small fixed bridge (window.AndroidShell): open a link,
 * share text, keep the screen on, and the link shared to the app. Insets go on a frame around the WebView (proof).
 */
class MainActivity : Activity() {

    private lateinit var web: WebView
    private val handler = Handler(Looper.getMainLooper())
    private var loaded = false
    @Volatile private var shared: String? = null
    private var origin = ""
    private var fileCb: ValueCallback<Array<Uri>>? = null
    private val PICK = 7

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == PICK) {
            fileCb?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data))
            fileCb = null
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        web = WebView(this)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.mediaPlaybackRequiresUserGesture = false
        web.settings.allowFileAccess = false
        web.settings.allowContentAccess = false
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val u = request.url
                if (origin.isNotEmpty() && u.toString().startsWith(origin)) return false
                openLink(u.toString())
                return true
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            // <input type=file> (restore a backup, import a deck or a Yomitan dictionary): the system's picker; the page
            // sends the picked file's bytes to /upload, so Python never sees a path (spec §5)
            override fun onShowFileChooser(view: WebView, cb: ValueCallback<Array<Uri>>,
                                           params: FileChooserParams): Boolean {
                fileCb?.onReceiveValue(null)
                fileCb = cb
                return try {
                    startActivityForResult(params.createIntent(), PICK)
                    true
                } catch (e: Exception) {
                    fileCb = null
                    false
                }
            }
        }
        web.addJavascriptInterface(Shell(), "AndroidShell")
        val frame = FrameLayout(this)
        frame.addView(web)
        setContentView(frame)
        frame.setOnApplyWindowInsetsListener { v, insets ->
            if (Build.VERSION.SDK_INT >= 30) {
                val b = insets.getInsets(
                    android.view.WindowInsets.Type.systemBars() or android.view.WindowInsets.Type.displayCutout() or
                        android.view.WindowInsets.Type.ime())
                v.setPadding(b.left, b.top, b.right, b.bottom)
                // used up here: the WebView inside doesn't get them again as the page's safe-area insets (counted twice,
                // they left an empty band at the top and cut the bottom bar's labels, V 22 Dec)
                return@setOnApplyWindowInsetsListener android.view.WindowInsets.CONSUMED
            } else {
                @Suppress("DEPRECATION")
                v.setPadding(insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                    insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
            }
            insets
        }
        web.loadData("<p style='font:18px sans-serif;padding:24px'>" + getString(R.string.starting) + "</p>",
            "text/html", "utf-8")
        if (Build.VERSION.SDK_INT >= 33) requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT) { back() }
        }
        // (not again when the window is made anew, on a Fold's other screen, or opened from the recent apps)
        if (savedInstanceState == null && (intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) == 0) takeShare(intent)
        MainService.start(this)
        poll()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        takeShare(intent)
        if (loaded) web.evaluateJavascript("window.__shared && window.__shared()", null)
    }

    /** A link shared from YouTube or a browser (Share › this app): kept until the page asks for it. */
    private fun takeShare(i: Intent?) {
        if (i?.action == Intent.ACTION_SEND && i.type?.startsWith("text/") == true) {
            shared = i.getStringExtra(Intent.EXTRA_TEXT)
        } else if (i?.action == Intent.ACTION_VIEW && i.data?.scheme == "kashimochi") {
            shared = i.data.toString()
        }
    }

    private fun poll() {
        if (loaded) return
        val url = MainService.url
        val err = MainService.error
        when {
            url != null -> {
                loaded = true
                origin = url.substringBefore("/?")
                web.loadUrl(url)
            }
            err != null -> {
                loaded = true
                web.loadData("<pre style='white-space:pre-wrap'>" + getString(R.string.failed) + "\n" +
                    err.replace("<", "&lt;") + "</pre>", "text/html", "utf-8")
            }
            else -> handler.postDelayed({ poll() }, 200)
        }
    }

    /** Back: the page closes its top sheet or goes back a page (window.__back returns true); else the app goes to the
     *  background and keeps working. Android 13+ (and every app targeting 16) uses the back callback; older ones
     *  onBackPressed. */
    private fun back() {
        if (!loaded) {
            moveTaskToBack(true)
            return
        }
        web.evaluateJavascript("(window.__back && window.__back()) ? 'yes' : 'no'") { r ->
            if (!r.contains("yes")) moveTaskToBack(true)
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() = back()

    private fun openLink(u: String) {
        if (!(u.startsWith("https://") || u.startsWith("http://"))) return
        runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(u))) }
    }

    /** window.AndroidShell: about eight fixed calls, only for the app's own page (spec §5). */
    inner class Shell {
        @JavascriptInterface
        fun openLink(u: String) = this@MainActivity.openLink(u)

        @JavascriptInterface
        fun share(text: String) {
            val i = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)
            runCatching { startActivity(Intent.createChooser(i, null)) }
        }

        @JavascriptInterface
        fun keepScreenOn(on: Boolean) = handler.post {
            if (on) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }

        @JavascriptInterface
        fun takeShared(): String {
            val s = shared ?: ""
            shared = null
            return s
        }

        @JavascriptInterface
        fun info(): String = JSONObject()
            .put("version", packageManager.getPackageInfo(packageName, 0).versionName)
            .put("model", Build.MODEL).put("android", Build.VERSION.RELEASE).toString()
    }
}
