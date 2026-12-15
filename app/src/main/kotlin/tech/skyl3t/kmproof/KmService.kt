package tech.skyl3t.kmproof

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.util.UUID

/** Foreground service that owns the Python interpreter and its local HTTP server. */
class KmService : Service() {

    companion object {
        @Volatile var url: String? = null
        @Volatile var error: String? = null
        @Volatile private var starting = false
        private const val CHANNEL = "kmproof"
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        goForeground()
        if (!starting) {
            starting = true
            if (!Python.isStarted()) Python.start(AndroidPlatform(this))
            Thread {
                try {
                    val token = UUID.randomUUID().toString().replace("-", "")
                    val port = Python.getInstance().getModule("kmserver")
                        .callAttr("start", token).toInt()
                    url = "http://127.0.0.1:$port/?t=$token"
                } catch (e: Throwable) {
                    error = e.toString()
                }
            }.start()
        }
        return START_STICKY
    }

    private fun goForeground() {
        val nm = getSystemService(NotificationManager::class.java)
        val builder = if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, "KM proof server", NotificationManager.IMPORTANCE_LOW)
            )
            Notification.Builder(this, CHANNEL)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        val n = builder
            .setContentTitle("KM proof")
            .setContentText("Python server running")
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(1, n)
        }
    }
}
