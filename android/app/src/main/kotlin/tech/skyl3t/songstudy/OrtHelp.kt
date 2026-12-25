package tech.skyl3t.songstudy

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * onnxruntime-android for Python (plat/android_ml.py BridgeSession): arrays cross Chaquopy's bridge as one byte array
 * each way, never element by element (the proof's direct-buffer method).
 */
object OrtHelp {
    private fun direct(bytes: ByteArray): ByteBuffer =
        ByteBuffer.allocateDirect(bytes.size).order(ByteOrder.nativeOrder()).put(bytes).also { it.rewind() }

    /** float32 tensor from little-endian bytes (numpy tobytes()). */
    @JvmStatic
    fun floatTensor(env: OrtEnvironment, bytes: ByteArray, shape: LongArray): OnnxTensor =
        OnnxTensor.createTensor(env, direct(bytes).asFloatBuffer(), shape)

    /** int64 tensor from little-endian bytes. */
    @JvmStatic
    fun longTensor(env: OrtEnvironment, bytes: ByteArray, shape: LongArray): OnnxTensor =
        OnnxTensor.createTensor(env, direct(bytes).asLongBuffer(), shape)

    /** A float32 or int64 tensor's values as little-endian bytes. */
    @JvmStatic
    fun bytesOf(t: OnnxTensor): ByteArray {
        val src = t.byteBuffer.order(ByteOrder.nativeOrder())
        val out = ByteArray(src.remaining())
        src.get(out)
        return out
    }
}
