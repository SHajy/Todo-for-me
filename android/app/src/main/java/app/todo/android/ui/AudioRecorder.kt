package app.todo.android.ui

import android.content.Context
import android.media.MediaRecorder
import android.os.Build
import java.io.File

/** MediaRecorder wrapper: AAC in an MPEG-4 container (`.m4a`), written to the cache until it is attached. */
class AudioRecorder(private val ctx: Context) {
    private var rec: MediaRecorder? = null
    private var file: File? = null
    private var startedAt = 0L
    val isRecording get() = rec != null
    val elapsedSeconds get() = if (rec == null) 0L else (System.currentTimeMillis() - startedAt) / 1000

    fun start(): Boolean {
        val f = File(ctx.cacheDir, "rec-${System.currentTimeMillis()}.m4a")
        val r = if (Build.VERSION.SDK_INT >= 31) MediaRecorder(ctx) else @Suppress("DEPRECATION") MediaRecorder()
        return try {
            r.setAudioSource(MediaRecorder.AudioSource.MIC)
            r.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            r.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            r.setAudioEncodingBitRate(64_000); r.setAudioSamplingRate(16_000)
            r.setOutputFile(f.absolutePath)
            r.prepare(); r.start()
            rec = r; file = f; startedAt = System.currentTimeMillis(); true
        } catch (e: Exception) { r.release(); f.delete(); false }
    }

    /** Stops and returns the recorded file (or null when it was too short to be valid). */
    fun stop(): File? {
        val r = rec ?: return null
        rec = null
        return try { r.stop(); file } catch (e: RuntimeException) { file?.delete(); null } finally { r.release() }
    }

    fun cancel() { stop()?.delete() }
}
