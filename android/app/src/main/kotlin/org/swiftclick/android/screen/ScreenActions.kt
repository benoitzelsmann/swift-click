package org.swiftclick.android.screen

import android.content.Context
import android.graphics.Bitmap
import android.util.Log
import kotlinx.coroutines.delay
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import org.swiftclick.core.Binding
import org.swiftclick.core.Intensity
import org.swiftclick.core.Junctions
import org.swiftclick.core.Pixels
import org.swiftclick.core.Settings
import java.io.File
import kotlin.math.roundToInt

/** Actions on this phone's screen, through TouchService (the desktop's mouse, junction and intensity actions). */
class ScreenActions(private val context: Context) {
    private fun service() = TouchService.running ?: throw IllegalStateException("Turn on screen actions in Settings first")

    suspend fun run(action: String, binding: Binding, settings: Settings) {
        val touch = service()
        when (action) {
            "capture_screenshot" -> if (!touch.systemScreenshot()) throw IllegalStateException("Screenshot failed")
            "mouse_position" -> {
                val id = (binding.extra["position_id"] as? JsonPrimitive)?.contentOrNull
                val point = settings.positions().firstOrNull { it.id == id } ?: throw IllegalStateException("Choose a saved position")
                val (w, h) = touch.screenSize()
                if (point.device != Settings.ANDROID_SCREEN) throw IllegalStateException("This position was saved on a computer")
                // The same point on a screen turned the other way is somewhere else in the riding app.
                if ((w > h) != (point.width > point.height)) throw IllegalStateException("Turn the phone as when the position was saved")
                tap(touch, (point.x * w.toDouble() / point.width).roundToInt(), (point.y * h.toDouble() / point.height).roundToInt())
            }
            "junction_left", "junction_straight", "junction_right" -> {
                val view = look(touch)
                val (x, y) = found(view, action) { Junctions.locate(view, action.removePrefix("junction_")) }
                tap(touch, x, y)
            }
            "intensity_down", "intensity_up" -> {
                val view = look(touch)
                val (x, y) = found(view, action) { Intensity.locate(view, action.removePrefix("intensity_")) }
                // MyWhoosh moves ERG by 1 % a touch; the computer's setting repeats it.
                repeat(settings.intensityClicks) { i ->
                    if (i > 0) delay(120)
                    tap(touch, x, y)
                }
            }
        }
    }

    private suspend fun look(touch: TouchService): Pixels = touch.pixels() ?: throw IllegalStateException("Android refused to show the screen")

    private suspend fun tap(touch: TouchService, x: Int, y: Int) {
        if (!touch.tap(x, y)) throw IllegalStateException("The touch was cancelled")
    }

    /** The point, or the reason; a missed picture is kept so the riding app's look can be measured again. */
    private fun found(view: Pixels, action: String, locate: () -> Pair<Int, Int>): Pair<Int, Int> = try {
        locate()
    } catch (e: IllegalStateException) {
        keep(view, action)
        throw e
    }

    private fun keep(view: Pixels, action: String) = runCatching {
        val dir = File(context.getExternalFilesDir(null), "missed").apply { mkdirs() }
        // Keep the last few only.
        dir.listFiles()?.sortedBy { it.lastModified() }?.dropLast(4)?.forEach { it.delete() }
        val file = File(dir, "$action-${System.currentTimeMillis()}.png")
        val bitmap = Bitmap.createBitmap(view.argb, view.width, view.height, Bitmap.Config.ARGB_8888)
        file.outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        bitmap.recycle()
        Log.i("SwiftClick", "nothing found for $action, picture kept in ${file.path}")
    }
}
