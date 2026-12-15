package tech.skyl3t.kmproof

import ai.onnxruntime.OnnxTensor
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.os.PowerManager
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer

/** Small helpers called from Python (Chaquopy) so big buffers never cross the bridge element by element. */
object Help {
    private var wake: PowerManager.WakeLock? = null

    /** Direct, native-order FloatBuffer filled from little-endian float32 bytes (numpy tobytes()). */
    @JvmStatic
    fun directFloats(bytes: ByteArray): FloatBuffer {
        val bb = ByteBuffer.allocateDirect(bytes.size).order(ByteOrder.nativeOrder())
        bb.put(bytes)
        bb.rewind()
        return bb.asFloatBuffer()
    }

    /** [sum of all, sum of the slice [from, to), max |x|, element count] of a float tensor. */
    @JvmStatic
    fun stats(t: OnnxTensor, from: Long, to: Long): DoubleArray {
        val fb = t.floatBuffer
        val n = fb.remaining()
        var all = 0.0
        var part = 0.0
        var amax = 0.0
        for (i in 0 until n) {
            val v = fb.get(i).toDouble()
            all += v
            if (i >= from && i < to) part += v
            val a = Math.abs(v)
            if (a > amax) amax = a
        }
        return doubleArrayOf(all, part, amax, n.toDouble())
    }

    /** Copies an APK asset to a file; returns bytes written. */
    @JvmStatic
    fun copyAsset(ctx: Context, name: String, dest: String): Long {
        val out = File(dest)
        out.parentFile?.mkdirs()
        val tmp = File("$dest.part")
        var n = 0L
        ctx.assets.open(name).use { ins ->
            tmp.outputStream().use { os -> n = ins.copyTo(os, 1 shl 20) }
        }
        if (!tmp.renameTo(out)) throw RuntimeException("rename failed: $tmp")
        return n
    }

    /** Battery temperature in degrees C, or NaN if not readable. */
    @JvmStatic
    fun batteryTemp(ctx: Context): Double {
        return try {
            val f = IntentFilter(Intent.ACTION_BATTERY_CHANGED)
            val i = if (Build.VERSION.SDK_INT >= 33) {
                ctx.registerReceiver(null, f, Context.RECEIVER_NOT_EXPORTED)
            } else {
                ctx.registerReceiver(null, f)
            }
            val t = i?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, Int.MIN_VALUE) ?: Int.MIN_VALUE
            if (t == Int.MIN_VALUE) Double.NaN else t / 10.0
        } catch (e: Throwable) {
            Double.NaN
        }
    }

    /** Partial wake lock while a job runs, so the CPU keeps going with the screen off. */
    @JvmStatic
    @Synchronized
    fun keepAwake(ctx: Context, on: Boolean): String {
        return try {
            if (on) {
                if (wake == null) {
                    val pm = ctx.getSystemService(PowerManager::class.java)
                    wake = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "kmproof:job").apply {
                        setReferenceCounted(false)
                    }
                }
                wake!!.acquire(3 * 60 * 60 * 1000L)
                "wake lock held"
            } else {
                wake?.let { if (it.isHeld) it.release() }
                "wake lock released"
            }
        } catch (e: Throwable) {
            "wake lock error: $e"
        }
    }
}
