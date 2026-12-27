package org.swiftclick.android.screen

import android.content.ContentValues
import android.content.Context
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.graphics.Point
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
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
import android.view.Display
import android.view.Surface
import android.view.WindowManager
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.swiftclick.core.ScreenVideo
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Screen video while a session runs, once the rider allowed it (MediaProjection): one H.264 encoder
 * keeps the last seconds in memory for "Save last 30 seconds" and feeds a file during "Start / stop
 * recording". A screenshot borrows the same copy of the screen for a moment. Videos go to Movies/Swift Click,
 * screenshots to Pictures/Swift Click. Android 14 asks again at each session. [problem] is told
 * why a recording ended by itself.
 */
class ScreenRecorder(private val context: Context, private val problem: (String) -> Unit) {
    private class Sample(val data: ByteArray, val ptsUs: Long, val flags: Int) {
        val key get() = flags and MediaCodec.BUFFER_FLAG_KEY_FRAME != 0
    }

    private val lock = Any()
    /** Two screenshots at once would take the copy of the screen from each other. */
    private val oneAtATime = Any()
    private var projection: MediaProjection? = null
    private var display: VirtualDisplay? = null
    private var encoder: MediaCodec? = null
    /** Where the video is drawn, and its size: given back to the display after a screenshot. */
    private var film: Film? = null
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
        projection = granted
        try {
            open(granted)
        } catch (e: Exception) {
            release()
            throw e
        }
    }

    private fun open(granted: MediaProjection) {
        val bounds = context.getSystemService(WindowManager::class.java).currentWindowMetrics.bounds
        val (width, height) = ScreenVideo.size(bounds.width(), bounds.height())
        val codec = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)
        encoder = codec
        val wanted = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, width, height).apply {
            setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
            setInteger(MediaFormat.KEY_BIT_RATE, BIT_RATE)
            setInteger(MediaFormat.KEY_FRAME_RATE, 30)
            setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1)
            // A still screen keeps producing frames, so the last seconds are always there.
            setLong(MediaFormat.KEY_REPEAT_PREVIOUS_FRAME_AFTER, 100_000)
        }
        val worker = HandlerThread("SwiftClick:capture").apply { start() }
        thread = worker
        codec.setCallback(object : MediaCodec.Callback() {
            override fun onInputBufferAvailable(codec: MediaCodec, index: Int) = Unit
            override fun onOutputFormatChanged(codec: MediaCodec, newFormat: MediaFormat) { synchronized(lock) { format = newFormat } }
            override fun onError(codec: MediaCodec, e: MediaCodec.CodecException) {
                Log.e(TAG, "screen encoder", e)
                if (encoder !== codec) return
                release()
                problem("The screen video stopped: allow it again")
            }
            override fun onOutputBufferAvailable(codec: MediaCodec, index: Int, info: MediaCodec.BufferInfo) {
                try {
                    if (info.size > 0 && info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG == 0) {
                        val buffer = codec.getOutputBuffer(index) ?: return
                        buffer.position(info.offset); buffer.limit(info.offset + info.size)
                        val sample = Sample(ByteArray(info.size).also { buffer.get(it) }, info.presentationTimeUs, info.flags)
                        keep(sample)
                    }
                } catch (e: IllegalStateException) {
                    Log.i(TAG, "frame dropped, the encoder is stopping: $e")
                } finally {
                    runCatching { codec.releaseOutputBuffer(index, false) }
                }
            }
        }, Handler(worker.looper))
        codec.configure(wanted, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
        val surface = codec.createInputSurface()
        codec.start()
        granted.registerCallback(object : MediaProjection.Callback() {
            // Android ended it: the screen was locked, or the rider stopped it from the status bar.
            override fun onStop() {
                if (projection !== granted) return
                val cut = _recording.value
                release()
                if (cut) problem("The screen video stopped: allow it again")
            }
        }, Handler(worker.looper))
        display = granted.createVirtualDisplay("Swift Click", width, height, context.resources.displayMetrics.densityDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, surface, null, null)
        film = Film(surface, width, height)
        _ready.value = true
    }

    private fun keep(sample: Sample) = synchronized(lock) {
        recent.addLast(sample)
        // Keep from the last key frame older than the window, so a saved clip starts cleanly.
        while (recent.size > 1 && sample.ptsUs - recent[1].ptsUs > REPLAY_US) recent.removeFirst()
        while (recent.size > 1 && !recent.first().key) recent.removeFirst()
        file?.let { (muxer, uri) ->
            if (fileStartUs < 0) {
                if (!sample.key) return@let
                fileStartUs = sample.ptsUs
            }
            try {
                write(muxer, track, sample, fileStartUs)
            } catch (e: Exception) {
                // Most often a full storage: the ride goes on without the recording.
                Log.w(TAG, "recording stopped", e)
                file = null
                _recording.value = false
                val saved = finish(muxer, uri, true)
                problem(if (saved) "The recording stopped by itself: check the free storage" else NOT_SAVED)
            }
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
        return try {
            context.contentResolver.openFileDescriptor(uri, "rw")!!.use { fd ->
                MediaMuxer(fd.fileDescriptor, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4) to uri
            }
        } catch (e: Exception) {
            context.contentResolver.delete(uri, null, null)
            throw e
        }
    }

    /** Close a video and show it in the gallery, or delete it when it is empty or cannot be played; whether it was saved. */
    private fun finish(muxer: MediaMuxer, uri: Uri, wrote: Boolean): Boolean {
        val playable = wrote && runCatching { muxer.stop() }.onFailure { Log.w(TAG, "video not closed", it) }.isSuccess
        runCatching { muxer.release() }
        runCatching {
            if (playable) context.contentResolver.update(uri, ContentValues().apply { put(MediaStore.Video.Media.IS_PENDING, 0) }, null, null)
            else context.contentResolver.delete(uri, null, null)
        }
        return playable
    }

    private fun needReady(): MediaFormat {
        if (!_ready.value) throw IllegalStateException(NOT_ALLOWED)
        return synchronized(lock) { format } ?: throw IllegalStateException("The screen video is starting, try again")
    }

    /** Save the last 30 seconds kept in memory. */
    fun saveReplay() {
        val videoFormat = needReady()
        val samples = synchronized(lock) { recent.toList() }.dropWhile { !it.key }
        if (samples.isEmpty()) throw IllegalStateException("Nothing to save yet")
        val (muxer, uri) = newVideo("Swift Click replay")
        try {
            val track = muxer.addTrack(videoFormat)
            muxer.start()
            for (sample in samples) write(muxer, track, sample, samples.first().ptsUs)
        } catch (e: Exception) {
            Log.w(TAG, "replay not saved", e)
            finish(muxer, uri, false)
            throw IllegalStateException(NOT_SAVED)
        }
        if (!finish(muxer, uri, true)) throw IllegalStateException(NOT_SAVED)
    }

    /** Start a recording, or stop the one running; returns whether one is now running. */
    fun toggleRecording(): Boolean {
        val videoFormat = needReady()
        synchronized(lock) {
            val running = file
            if (running != null) {
                file = null
                _recording.value = false
                val wrote = fileStartUs >= 0
                if (!finish(running.first, running.second, wrote)) throw IllegalStateException(if (wrote) NOT_SAVED else "Nothing to save yet")
                return false
            }
            val (muxer, uri) = newVideo("Swift Click")
            try {
                track = muxer.addTrack(videoFormat)
                muxer.start()
            } catch (e: Exception) {
                finish(muxer, uri, false)
                throw e
            }
            file = muxer to uri
            fileStartUs = -1
            _recording.value = true
        }
        // Start on a key frame now rather than within the next second.
        runCatching { encoder?.setParameters(Bundle().apply { putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0) }) }
        return true
    }

    /**
     * Save a picture of the whole screen in Pictures/Swift Click. Android gives one copy of the screen per
     * permission: it goes to the picture, then back to the video, which holds its last image meanwhile.
     */
    fun screenshot() {
        val picture = synchronized(oneAtATime) { picture() }
        try {
            savePicture(picture)
        } catch (e: Exception) {
            Log.w(TAG, "screenshot not saved", e)
            throw IllegalStateException("The screenshot could not be saved: check the free storage")
        } finally {
            picture.recycle()
        }
    }

    private fun picture(): Bitmap {
        val (shown, video, worker) = synchronized(lock) { Triple(display, film, thread) }
        if (!_ready.value || shown == null || video == null || worker == null) throw IllegalStateException(NOT_ALLOWED)
        // The screen as it is turned now, in its own pixels: the video is smaller.
        val size = Point()
        @Suppress("DEPRECATION")
        context.getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY).getRealSize(size)
        val dpi = context.resources.displayMetrics.densityDpi
        val reader = ImageReader.newInstance(size.x, size.y, PixelFormat.RGBA_8888, 2)
        try {
            val arrived = CountDownLatch(1)
            reader.setOnImageAvailableListener({ arrived.countDown() }, Handler(worker.looper))
            try {
                // Without a surface while the size changes: neither the video nor the picture gets a half-sized image.
                shown.surface = null
                shown.resize(size.x, size.y, dpi)
                shown.surface = reader.surface
                arrived.await(PICTURE_WAIT_MS, TimeUnit.MILLISECONDS)
            } finally {
                // Refused when the session ended meanwhile: nothing left to film.
                runCatching {
                    shown.surface = null
                    shown.resize(video.width, video.height, dpi)
                    shown.surface = video.surface
                }.onFailure { Log.w(TAG, "video not resumed", it) }
            }
            return reader.acquireLatestImage()?.use(::bitmap) ?: throw IllegalStateException("Screenshot failed")
        } finally {
            reader.close()
        }
    }

    private fun bitmap(image: Image): Bitmap {
        val plane = image.planes[0]
        // A line of the picture can be padded at its end.
        val padded = Bitmap.createBitmap(plane.rowStride / plane.pixelStride, image.height, Bitmap.Config.ARGB_8888)
        padded.copyPixelsFromBuffer(plane.buffer)
        if (padded.width == image.width) return padded
        return Bitmap.createBitmap(padded, 0, 0, image.width, image.height).also { padded.recycle() }
    }

    private fun savePicture(picture: Bitmap) {
        val name = "Swift Click Screenshot ${SimpleDateFormat("yyyy-MM-dd HH.mm.ss", Locale.ROOT).format(Date())}.png"
        val files = context.contentResolver
        val uri = files.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, ContentValues().apply {
            put(MediaStore.Images.Media.DISPLAY_NAME, name)
            put(MediaStore.Images.Media.MIME_TYPE, "image/png")
            put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/Swift Click")
            put(MediaStore.Images.Media.IS_PENDING, 1)
        }) ?: throw IllegalStateException("no place for the screenshot")
        try {
            files.openOutputStream(uri)!!.use { check(picture.compress(Bitmap.CompressFormat.PNG, 100, it)) }
            files.update(uri, ContentValues().apply { put(MediaStore.Images.Media.IS_PENDING, 0) }, null, null)
        } catch (e: Exception) {
            runCatching { files.delete(uri, null, null) }
            throw e
        }
    }

    /** Finish the open recording and let the screen go. Called from any thread, also twice at once. */
    fun release() {
        val held = synchronized(lock) {
            file?.let { (muxer, uri) -> finish(muxer, uri, fileStartUs >= 0) }
            file = null
            recent.clear()
            format = null
            _ready.value = false
            _recording.value = false
            Held(projection, display, encoder, thread).also { projection = null; display = null; encoder = null; thread = null; film = null }
        }
        // Outside the lock: the encoder waits for its callback, which takes it.
        held.display?.release()
        held.encoder?.let { runCatching { it.stop() }; it.release() }
        held.projection?.let { runCatching { it.stop() } }
        held.thread?.quitSafely()
    }

    private class Film(val surface: Surface, val width: Int, val height: Int)

    private class Held(val projection: MediaProjection?, val display: VirtualDisplay?, val encoder: MediaCodec?, val thread: HandlerThread?)

    companion object {
        private const val TAG = "SwiftClick"
        private const val NOT_ALLOWED = "Allow screen video for this session first"
        private const val PICTURE_WAIT_MS = 2000L
        private const val NOT_SAVED = "The video could not be saved: check the free storage"
        private const val BIT_RATE = 6_000_000
        private const val REPLAY_US = 30_000_000L
    }
}
