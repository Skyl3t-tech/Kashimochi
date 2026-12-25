package tech.skyl3t.songstudy

import android.content.Context
import android.net.Uri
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

    /** A file the app has just saved for the person (a backup, a deck), or null: only what's in its own exports folder,
     *  whatever the page asks for. */
    fun exported(ctx: Context, path: String): File? {
        val f = runCatching { File(path).canonicalFile }.getOrNull() ?: return null
        val own = File(ctx.getExternalFilesDir(null) ?: ctx.filesDir, "exports").canonicalFile
        return f.takeIf { it.parentFile == own && it.isFile }
    }

    /** Copies it to the place picked in Android's own window. The app's copy goes only once every byte is written;
     *  when it fails, the unfinished file is taken away and the app's copy stays. */
    fun saveTo(ctx: Context, f: File, to: Uri): Boolean {
        val size = f.length()
        val ok = runCatching {
            val os = ctx.contentResolver.openOutputStream(to, "w") ?: return@runCatching false
            os.use { o -> f.inputStream().use { it.copyTo(o, 1 shl 20) } == size }
        }.getOrDefault(false)
        if (ok) f.delete()
        else runCatching { android.provider.DocumentsContract.deleteDocument(ctx.contentResolver, to) }
        return ok
    }
}
