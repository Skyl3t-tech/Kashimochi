package tech.skyl3t.songstudy

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONObject
import java.security.SecureRandom

/**
 * The foreground service that owns Python and the app's local server (spec §3, proven in the proof app). It keeps
 * working with the screen off: a partial wake lock is held only while a job runs. Its notification shows the job,
 * its progress and a Stop button. START_STICKY: if Android ends the app, the service comes back and the job runner
 * picks up the work that was cut off (Python's infra/jobs.py resume).
 */
class MainService : Service() {

    companion object {
        @Volatile var url: String? = null
        @Volatile var error: String? = null
        @Volatile private var starting = false
        const val CHANNEL_WORK = "work"
        const val CHANNEL_DONE = "done"
        const val ACTION_STOP = "stop"
        private const val ID_WORK = 1
        private const val ID_DONE = 2

        fun start(ctx: Context) {
            val i = Intent(ctx, MainService::class.java)
            ctx.startForegroundService(i)
        }
    }

    private var wake: PowerManager.WakeLock? = null
    @Volatile private var lastTitle = ""
    @Volatile private var hadJob = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        channels()
        goForeground(work(getString(R.string.server_running), null, -1))
        if (intent?.action == ACTION_STOP) {
            Thread { runCatching { py().getModule("main_android").callAttr("stop_pressed") } }.start()
            return START_STICKY
        }
        if (!starting) {
            starting = true
            if (!Python.isStarted()) Python.start(AndroidPlatform(this))
            Thread { startPython() }.start()
        }
        return START_STICKY
    }

    private fun py() = Python.getInstance()

    private fun startPython() {
        try {
            val bytes = ByteArray(24).also { SecureRandom().nextBytes(it) }
            val token = bytes.joinToString("") { "%02x".format(it) }
            val ext = getExternalFilesDir(null) ?: filesDir
            val folders = JSONObject()
                .put("data", filesDir.resolve("data").path)  // library.db, settings, log (private)
                .put("media", ext.resolve("media").path)      // audio, vocals, karaoke, takes
                .put("models", ext.resolve("models").path)    // speech and voice models (deletable)
                .put("cache", cacheDir.path)
                .put("exports", ext.resolve("exports").path)
                .put("native", applicationInfo.nativeLibraryDir)
            val port = py().getModule("main_android")
                .callAttr("start", token, folders.toString(), Hooks(this)).toInt()
            url = "http://127.0.0.1:$port/?t=$token"
        } catch (e: Throwable) {
            error = e.toString()
            starting = false
        }
    }

    // ------------------------------------------------------------------------------------------ called from Python
    /** plat/android.py AndroidHooks: the job runner's start, progress and idle. */
    class Hooks(private val s: MainService) {
        fun jobStarted(title: String) = s.onJob(title, 0.0, -1)
        fun jobProgress(title: String, fraction: Double, etaS: Int) = s.onJob(title, fraction, etaS)
        fun jobsIdle() = s.onIdle()
        fun quitApp() = s.quitApp()
        /** A web page in the browser (the window's "open the song page", GitHub, the release page): http(s) only. */
        fun openLink(u: String) {
            if (!(u.startsWith("https://") || u.startsWith("http://") || u.startsWith("mailto:"))) return
            runCatching {
                s.startActivity(Intent(Intent.ACTION_VIEW, android.net.Uri.parse(u)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
        }
    }

    /** "Close the app now" (a restore or songs from a computer wait for the next start): the service stops and the
     *  process ends; the next open starts Python afresh, which puts the new library in place first. */
    fun quitApp() {
        keepAwake(false)
        url = null
        starting = false
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
        android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({
            android.os.Process.killProcess(android.os.Process.myPid())
        }, 300)
    }

    @Synchronized
    fun onJob(title: String, fraction: Double, etaS: Int) {
        hadJob = true
        lastTitle = title
        keepAwake(true)
        nm().notify(ID_WORK, work(title, fraction, etaS))
    }

    @Synchronized
    fun onIdle() {
        keepAwake(false)
        nm().notify(ID_WORK, work(getString(R.string.server_running), null, -1))
        if (hadJob) {
            hadJob = false
            nm().notify(ID_DONE, Notification.Builder(this, CHANNEL_DONE)
                .setContentTitle(getString(R.string.all_done))
                .setContentText(lastTitle)
                .setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setContentIntent(open())
                .setAutoCancel(true)
                .build())
        }
    }

    // ------------------------------------------------------------------------------------------ notification, wake lock
    private fun nm() = getSystemService(NotificationManager::class.java)

    private fun channels() {
        nm().createNotificationChannel(
            NotificationChannel(CHANNEL_WORK, getString(R.string.channel_work), NotificationManager.IMPORTANCE_LOW))
        nm().createNotificationChannel(
            NotificationChannel(CHANNEL_DONE, getString(R.string.channel_done), NotificationManager.IMPORTANCE_DEFAULT))
    }

    private fun open(): PendingIntent = PendingIntent.getActivity(this, 0,
        Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun work(title: String, fraction: Double?, etaS: Int): Notification {
        val b = Notification.Builder(this, CHANNEL_WORK)
        b.setContentTitle(title)
            .setSmallIcon(android.R.drawable.ic_popup_sync)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(open())
        if (fraction != null) {
            b.setProgress(1000, (fraction * 1000).toInt().coerceIn(0, 1000), fraction <= 0.0)
            if (etaS > 0) b.setContentText(getString(R.string.time_left, etaS / 60, etaS % 60))
            val stop = PendingIntent.getService(this, 1,
                Intent(this, MainService::class.java).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE)
            val icon = android.graphics.drawable.Icon.createWithResource(this, android.R.drawable.ic_media_pause)
            b.addAction(Notification.Action.Builder(icon, getString(R.string.stop), stop).build())
        }
        return b.build()
    }

    private fun goForeground(n: Notification) {
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(ID_WORK, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(ID_WORK, n)
        }
    }

    private fun keepAwake(on: Boolean) {
        try {
            if (on) {
                if (wake == null) {
                    wake = getSystemService(PowerManager::class.java)
                        .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "songstudy:job").apply { setReferenceCounted(false) }
                }
                if (wake?.isHeld != true) wake?.acquire(3 * 60 * 60 * 1000L)
            } else {
                wake?.let { if (it.isHeld) it.release() }
            }
        } catch (_: Throwable) {
        }
    }
}
