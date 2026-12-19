package tech.skyl3t.songstudy

import android.content.Context
import java.io.File

/** Files the APK carries for Python (main_android.py): the built-in dictionaries, unpacked once per version. */
object AppFiles {
    /** Copies an APK asset to dest (through dest.part, so a cut-off copy never has the real name). -> bytes, or -1 when
     *  the APK has no such asset. */
    @JvmStatic
    fun copyAsset(ctx: Context, name: String, dest: String): Long {
        val out = File(dest)
        out.parentFile?.mkdirs()
        val tmp = File("$dest.part")
        val n = try {
            ctx.assets.open(name).use { ins -> tmp.outputStream().use { os -> ins.copyTo(os, 1 shl 20) } }
        } catch (e: java.io.FileNotFoundException) {
            return -1
        }
        if (!tmp.renameTo(out)) throw RuntimeException("couldn't rename $tmp")
        return n
    }
}
