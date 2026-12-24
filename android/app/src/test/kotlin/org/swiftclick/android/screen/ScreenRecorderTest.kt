package org.swiftclick.android.screen

import android.content.ContentResolver
import android.content.Context
import android.content.res.Resources
import android.graphics.Rect
import android.media.MediaCodec
import android.media.MediaFormat
import android.media.projection.MediaProjection
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.util.DisplayMetrics
import android.view.Surface
import android.view.WindowManager
import android.view.WindowMetrics
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.mockito.ArgumentMatchers.any
import org.mockito.ArgumentMatchers.anyInt
import org.mockito.ArgumentMatchers.anyString
import org.mockito.Mockito.mock
import org.mockito.Mockito.mockStatic

/** What the rider is told when a screen recording ends. */
class ScreenRecorderTest {
    private val problems = mutableListOf<String>()
    private lateinit var projectionCallback: MediaProjection.Callback
    private lateinit var codecCallback: MediaCodec.Callback

    private val codec = mock(MediaCodec::class.java) { call ->
        when (call.method.name) {
            "setCallback" -> null.also { codecCallback = call.arguments[0] as MediaCodec.Callback }
            "createInputSurface" -> mock(Surface::class.java)
            else -> null
        }
    }
    private val codecs = mockStatic(MediaCodec::class.java).also {
        it.`when`<MediaCodec> { MediaCodec.createEncoderByType(any()) }.thenReturn(codec)
    }
    private val format = mock(MediaFormat::class.java)
    private val formats = mockStatic(MediaFormat::class.java).also {
        it.`when`<MediaFormat> { MediaFormat.createVideoFormat(any(), anyInt(), anyInt()) }.thenReturn(format)
    }
    /** As Android does, tells its callback when it stops, whoever stopped it. */
    private val projection = mock(MediaProjection::class.java) { call ->
        when (call.method.name) {
            "registerCallback" -> projectionCallback = call.arguments[0] as MediaProjection.Callback
            "stop" -> projectionCallback.onStop()
        }
        null
    }

    @After fun close() {
        codecs.close()
        formats.close()
    }

    private fun recorder(): ScreenRecorder {
        val bounds = mock(Rect::class.java) { call -> if (call.method.name == "width") 1920 else 1080 }
        val metrics = mock(WindowMetrics::class.java) { bounds }
        val windows = mock(WindowManager::class.java) { metrics }
        val resources = mock(Resources::class.java) { DisplayMetrics() }
        val files = mock(ContentResolver::class.java) { call ->
            when (call.method.name) {
                "insert" -> mock(Uri::class.java)
                "openFileDescriptor" -> mock(ParcelFileDescriptor::class.java)
                else -> 0
            }
        }
        val context = mock(Context::class.java) { call ->
            when (call.method.name) { "getSystemService" -> windows; "getResources" -> resources; "getContentResolver" -> files; else -> null }
        }
        return ScreenRecorder(context) { problems += it }.apply {
            begin(projection)
            codecCallback.onOutputFormatChanged(codec, format)
        }
    }

    @Test fun aRecordingCutByAndroidIsToldToTheRider() {
        val recorder = recorder()
        assertTrue(recorder.toggleRecording())
        projectionCallback.onStop()
        assertFalse(recorder.recording.value)
        assertFalse(recorder.ready.value)
        assertEquals(listOf("The screen video stopped: allow it again"), problems)
    }

    @Test fun nothingIsSaidWhenTheSessionEndsOrNothingWasRecorded() {
        recorder().run { toggleRecording(); release() }
        recorder()
        projectionCallback.onStop()
        assertEquals(emptyList<String>(), problems)
    }
}
