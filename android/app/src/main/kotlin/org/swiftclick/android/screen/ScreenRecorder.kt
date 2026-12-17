package org.swiftclick.android.screen

import android.content.ContentValues
import android.content.Context
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.media.MediaMuxer
import android.media.projection.MediaProjection
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.HandlerThread
import android.provider.MediaStore
import android.util.Log
import android.view.WindowManager
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * Screen video while a session runs, once the rider allowed it (MediaProjection): one H.264 encoder
 * keeps the last seconds in memory for "Save last 30 seconds" and feeds a file during "Start / stop
 * recording". Videos go to Movies/Swift Click. Android 14 asks again at each session.
 */
class ScreenRecorder(private val context: Context) {
    private class Sample(val data: ByteArray, val ptsUs: Long, val flags: Int) {
        val key get() = flags and MediaCodec.BUFFER_FLAG_KEY_FRAME != 0
    }

    private val lock = Any()
    private var projection: MediaProjection? = null
    private var display: VirtualDisplay? = null
    private var encoder: MediaCodec? = null
    private var thread: HandlerThread? = null
    private var format: MediaFormat? = null
    private val recent = ArrayDeque<Sample>()
    private var file: Pair<MediaMuxer, Uri>? = null
    private var track = -1
    private var fileStartUs = -1L

    private val _ready = MutableStateFlow(false)
    /** The rider allowed screen capture for this session. */
    val ready = _ready.asStateFlow()
    private val _recording = MutableStateFlow(false)
    val recording = _recording.asStateFlow()

    fun begin(granted: MediaProjection) {
        release()
        val bounds = context.getSystemService(WindowManager::class.java).currentWindowMetrics.bounds
        // At most 1920 pixels on the long side, even sizes for the encoder.
        val scale = minOf(1.0, LONG_SIDE.toDouble() / max(bounds.width(), bounds.height()))
        val width = (bounds.width() * scale / 2).roundToInt() * 2
        val height = (bounds.height() * scale / 2).roundToInt() * 2
        val codec = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)
        val wanted = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, width, height).apply {
            setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
            setInteger(MediaFormat.KEY_BIT_RATE, BIT_RATE)
            setInteger(MediaFormat.KEY_FRAME_RATE, 30)
            setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1)
            // A still screen keeps producing frames, so the last seconds are always there.
            setLong(MediaFormat.KEY_REPEAT_PREVIOUS_FRAME_AFTER, 100_000)
        }
        val worker = HandlerThread("SwiftClick:capture").apply { start() }
        codec.setCallback(object : MediaCodec.Callback() {
            override fun onInputBufferAvailable(codec: MediaCodec, index: Int) = Unit
            override fun onOutputFormatChanged(codec: MediaCodec, newFormat: MediaFormat) { synchronized(lock) { format = newFormat } }
            override fun onError(codec: MediaCodec, e: MediaCodec.CodecException) { Log.e(TAG, "screen encoder", e) }
            override fun onOutputBufferAvailable(codec: MediaCodec, index: Int, info: MediaCodec.BufferInfo) {
                try {
                    if (info.size > 0 && info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG == 0) {
                        val buffer = codec.getOutputBuffer(index) ?: return
                        buffer.position(info.offset); buffer.limit(info.offset + info.size)
                        val sample = Sample(ByteArray(info.size).also { buffer.get(it) }, info.presentationTimeUs, info.flags)
                        keep(sample)
                    }
                } finally {
                    runCatching { codec.releaseOutputBuffer(index, false) }
                }
            }
        }, Handler(worker.looper))
        codec.configure(wanted, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
        val surface = codec.createInputSurface()
        codec.start()
        granted.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() { release() }
        }, Handler(worker.looper))
        display = granted.createVirtualDisplay("Swift Click", width, height, context.resources.displayMetrics.densityDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, surface, null, null)
        projection = granted
        encoder = codec
        thread = worker
        _ready.value = true
    }

    private fun keep(sample: Sample) = synchronized(lock) {
        recent.addLast(sample)
        // Keep from the last key frame older than the window, so a saved clip starts cleanly.
        while (recent.size > 1 && sample.ptsUs - recent[1].ptsUs > REPLAY_US) recent.removeFirst()
        while (recent.size > 1 && !recent.first().key) recent.removeFirst()
        file?.let { (muxer, _) ->
            if (fileStartUs < 0) {
                if (!sample.key) return@let
                fileStartUs = sample.ptsUs
            }
            write(muxer, track, sample, fileStartUs)
        }
    }

    private fun write(muxer: MediaMuxer, track: Int, sample: Sample, startUs: Long) {
        val info = MediaCodec.BufferInfo().apply { set(0, sample.data.size, sample.ptsUs - startUs, sample.flags) }
        muxer.writeSampleData(track, java.nio.ByteBuffer.wrap(sample.data), info)
    }

    /** A new video in Movies/Swift Click, written while it is pending. */
    private fun newVideo(prefix: String): Pair<MediaMuxer, Uri> {
        val name = "$prefix ${SimpleDateFormat("yyyy-MM-dd HH.mm.ss", Locale.ROOT).format(Date())}.mp4"
        val values = ContentValues().apply {
            put(MediaStore.Video.Media.DISPLAY_NAME, name)
            put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
            put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/Swift Click")
            put(MediaStore.Video.Media.IS_PENDING, 1)
        }
        val uri = context.contentResolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values)
            ?: throw IllegalStateException("Could not create the video")
        val fd = context.contentResolver.openFileDescriptor(uri, "rw")!!
        return MediaMuxer(fd.fileDescriptor, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4).also { fd.close() } to uri
    }

    private fun finish(muxer: MediaMuxer, uri: Uri, wrote: Boolean) {
        runCatching { if (wrote) muxer.stop() }
        muxer.release()
        if (wrote) context.contentResolver.update(uri, ContentValues().apply { put(MediaStore.Video.Media.IS_PENDING, 0) }, null, null)
        else context.contentResolver.delete(uri, null, null)
    }

    private fun needReady(): MediaFormat {
        if (!_ready.value) throw IllegalStateException("Allow screen capture for this session first")
        return synchronized(lock) { format } ?: throw IllegalStateException("The screen video is starting, try again")
    }

    /** Save the last 30 seconds kept in memory. */
    fun saveReplay() {
        val videoFormat = needReady()
        val samples = synchronized(lock) { recent.toList() }.dropWhile { !it.key }
        if (samples.isEmpty()) throw IllegalStateException("Nothing to save yet")
        val (muxer, uri) = newVideo("Swift Click replay")
        val track = muxer.addTrack(videoFormat)
        muxer.start()
        for (sample in samples) write(muxer, track, sample, samples.first().ptsUs)
        finish(muxer, uri, true)
    }

    /** Start a recording, or stop the one running; returns whether one is now running. */
    fun toggleRecording(): Boolean {
        val videoFormat = needReady()
        synchronized(lock) {
            val running = file
            if (running != null) {
                file = null
                finish(running.first, running.second, fileStartUs >= 0)
                _recording.value = false
                return false
            }
            val (muxer, uri) = newVideo("Swift Click")
            track = muxer.addTrack(videoFormat)
            muxer.start()
            file = muxer to uri
            fileStartUs = -1
        }
        // Start on a key frame now rather than within the next second.
        encoder?.setParameters(Bundle().apply { putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0) })
        _recording.value = true
        return true
    }

    fun release() {
        synchronized(lock) {
            file?.let { (muxer, uri) -> finish(muxer, uri, fileStartUs >= 0) }
            file = null
            recent.clear()
            format = null
        }
        display?.release(); display = null
        encoder?.let { runCatching { it.stop() }; it.release() }; encoder = null
        projection?.let { p -> projection = null; runCatching { p.stop() } }
        thread?.quitSafely(); thread = null
        _ready.value = false
        _recording.value = false
    }

    companion object {
        private const val TAG = "SwiftClick"
        private const val LONG_SIDE = 1920
        private const val BIT_RATE = 6_000_000
        private const val REPLAY_US = 30_000_000L
    }
}
