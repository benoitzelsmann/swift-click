package org.swiftclick.android.screen

import android.content.Context
import android.content.pm.ApplicationInfo
import android.graphics.Bitmap
import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import org.swiftclick.android.ride.RideSession
import org.swiftclick.core.Binding
import org.swiftclick.core.Intensity
import org.swiftclick.core.Junctions
import org.swiftclick.core.Pixels
import org.swiftclick.core.ScreenTurns
import org.swiftclick.core.Settings
import java.io.File
import kotlin.math.roundToInt

/** Actions on this phone's screen, through TouchService (the desktop's mouse, junction and intensity actions). */
class ScreenActions(private val context: Context) {
    private companion object {
        /** A junction tile touched turns blue-violet within this time, or it is touched once more. */
        const val JUNCTION_SETTLE_MS = 900L
        const val JUNCTION_LOOK_MS = 350L
        const val JUNCTION_TOUCHES = 2
    }

    private fun service() = TouchService.running ?: throw IllegalStateException(RideSession.SCREEN_ACTIONS_OFF)

    private val turns = ScreenTurns()

    /** Carry out one action; false when a newer one replaced it. Quick ERG presses add up instead. */
    suspend fun run(action: String, binding: Binding, settings: Settings): Boolean =
        turns.run(adds = action.startsWith("intensity_")) { carryOut(action, binding, settings) }

    private suspend fun carryOut(action: String, binding: Binding, settings: Settings) {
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
            "junction_left", "junction_straight", "junction_right", "junction_next" -> chooseJunction(touch, action)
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

    /**
     * Touch a junction tile, then look until it shows the blue-violet of the chosen way: touched once more
     * if MyWhoosh missed it, an error if it still did not take it. A tile already chosen needs no touch.
     */
    private suspend fun chooseJunction(touch: TouchService, action: String) {
        val view = look(touch)
        var tile = found(view, action) { Junctions.pick(action.removePrefix("junction_"), Junctions.read(view)) }
        val direction = tile.direction
        repeat(JUNCTION_TOUCHES) {
            if (tile.chosen) return
            tap(touch, tile.x.toInt(), tile.y.toInt())
            val deadline = System.currentTimeMillis() + JUNCTION_SETTLE_MS
            while (true) {
                delay(JUNCTION_LOOK_MS)
                // Android allows about three pictures a second: a refused one is no answer yet.
                val tiles = touch.pixels()?.let { withContext(Dispatchers.Default) { Junctions.read(it) } }
                if (tiles != null) {
                    val same = tiles.firstOrNull { it.direction == direction }
                    // The junction is passed, or the riding app covered it: nothing left to check.
                    if (tiles.size < 2 || same == null) return
                    tile = same
                    if (tile.chosen) return
                }
                if (System.currentTimeMillis() >= deadline) break
            }
        }
        if (!tile.chosen) throw IllegalStateException("MyWhoosh did not take the junction choice")
    }

    private suspend fun look(touch: TouchService): Pixels = touch.pixels() ?: throw IllegalStateException("Android refused to show the screen")

    private suspend fun tap(touch: TouchService, x: Int, y: Int) {
        if (!touch.tap(x, y)) throw IllegalStateException("The touch was cancelled")
    }

    /** The point, or the reason. A debug build also keeps the missed picture, to measure the riding app's look
     *  again; a released one never keeps what is on screen (docs/PRIVACY.md). */
    private suspend fun <T> found(view: Pixels, action: String, locate: () -> T): T = try {
        // Off the thread that times the presses.
        withContext(Dispatchers.Default) { locate() }
    } catch (e: CancellationException) {
        throw e
    } catch (e: IllegalStateException) {
        if (context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0) keep(view, action)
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
