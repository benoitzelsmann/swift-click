package org.swiftclick.android.screen

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.annotation.SuppressLint
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.provider.Settings
import android.util.Log
import android.util.TypedValue
import android.view.Display
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.asExecutor
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import org.swiftclick.android.MainActivity
import org.swiftclick.android.SwiftClickApp
import org.swiftclick.core.Pixels
import kotlin.coroutines.resume

/**
 * The accessibility service: touches the screen and reads one picture of it, only when a controller button
 * asks (screen actions with the riding app on this phone). It ignores the events it receives.
 */
class TouchService : AccessibilityService() {
    private var overlays = mutableListOf<View>()

    override fun onServiceConnected() {
        running = this
        Log.i(TAG, "screen actions ready")
    }

    override fun onDestroy() {
        removeOverlays()
        if (running === this) running = null
        super.onDestroy()
    }

    override fun onUnbind(intent: Intent?): Boolean {
        if (running === this) running = null
        return super.onUnbind(intent)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) = Unit
    override fun onInterrupt() = Unit

    /** The whole display in pixels, as it is turned now. */
    fun screenSize(): Pair<Int, Int> = getSystemService(WindowManager::class.java).currentWindowMetrics.bounds.let { it.width() to it.height() }

    /** A short touch at a point of the display. */
    suspend fun tap(x: Int, y: Int): Boolean = withContext(Dispatchers.Main) {
        val path = Path().apply { moveTo(x.toFloat(), y.toFloat()) }
        val gesture = GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(path, 0, 60)).build()
        suspendCancellableCoroutine { done ->
            val sent = dispatchGesture(gesture, object : GestureResultCallback() {
                override fun onCompleted(gestureDescription: GestureDescription?) { if (done.isActive) done.resume(true) }
                override fun onCancelled(gestureDescription: GestureDescription?) { if (done.isActive) done.resume(false) }
            }, null)
            if (!sent && done.isActive) done.resume(false)
        }
    }

    /** One picture of the display, or null when Android refuses it (a secure screen, too soon after the last one). */
    suspend fun picture(): Bitmap? {
        repeat(2) { attempt ->
            val result = withTimeout(3000) {
                suspendCancellableCoroutine<Any> { done ->
                    takeScreenshot(Display.DEFAULT_DISPLAY, Dispatchers.Default.asExecutor(), object : TakeScreenshotCallback {
                        override fun onSuccess(screenshot: ScreenshotResult) {
                            val buffer = screenshot.hardwareBuffer
                            val bitmap = Bitmap.wrapHardwareBuffer(buffer, screenshot.colorSpace)?.copy(Bitmap.Config.ARGB_8888, false)
                            buffer.close()
                            if (done.isActive) done.resume(bitmap ?: ERROR_TAKE_SCREENSHOT_INTERNAL_ERROR)
                        }
                        override fun onFailure(errorCode: Int) { if (done.isActive) done.resume(errorCode) }
                    })
                }
            }
            if (result is Bitmap) return result
            Log.i(TAG, "screen picture refused: $result")
            // Android allows about three pictures a second.
            if (result == ERROR_TAKE_SCREENSHOT_INTERVAL_TIME_SHORT && attempt == 0) delay(350) else return null
        }
        return null
    }

    suspend fun pixels(): Pixels? = picture()?.let { bitmap ->
        withContext(Dispatchers.Default) {
            val argb = IntArray(bitmap.width * bitmap.height)
            bitmap.getPixels(argb, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
            Pixels(argb, bitmap.width, bitmap.height).also { bitmap.recycle() }
        }
    }

    /** Android's own screenshot, saved in the gallery like the side and volume buttons do. */
    fun systemScreenshot() = performGlobalAction(GLOBAL_ACTION_TAKE_SCREENSHOT)

    // --- Choosing a point to save: a small bar over the riding app, then a crosshair ---

    private fun dp(value: Int) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value.toFloat(), resources.displayMetrics).toInt()

    private fun windowManager() = getSystemService(WindowManager::class.java)

    private fun removeOverlays() {
        for (view in overlays) runCatching { windowManager().removeView(view) }
        overlays.clear()
    }

    private fun add(view: View, params: WindowManager.LayoutParams) {
        windowManager().addView(view, params)
        overlays += view
    }

    /** Show the bar; the rider opens the screen they want, touches Aim, then the spot. */
    fun aim(tr: (String) -> String, done: (Int, Int, Int, Int) -> Unit) {
        removeOverlays()
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(12), dp(16), dp(12))
            background = GradientDrawable().apply { setColor(Color.parseColor("#F0253246")); cornerRadius = dp(18).toFloat() }
            addView(TextView(context).apply {
                text = tr("Open the riding app's screen, then touch Aim and the spot to save.")
                setTextColor(Color.WHITE)
                textSize = 14f
            })
            val buttons = LinearLayout(context).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END }
            buttons.addView(Button(context).apply { text = tr("Cancel"); setOnClickListener { removeOverlays(); comeBack() } })
            buttons.addView(Button(context).apply { text = tr("Aim"); setOnClickListener { removeOverlays(); crosshair(tr, done) } })
            addView(buttons)
        }
        add(bar, WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT,
        ).apply { gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL; y = dp(36) })
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun crosshair(tr: (String) -> String, done: (Int, Int, Int, Int) -> Unit) {
        val view = Crosshair(this, tr("Touch the spot to save"))
        view.setOnTouchListener { v, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN, MotionEvent.ACTION_MOVE -> { (v as Crosshair).at(event.rawX, event.rawY); true }
                MotionEvent.ACTION_UP -> {
                    val (w, h) = screenSize()
                    val x = event.rawX.toInt().coerceIn(0, w - 1)
                    val y = event.rawY.toInt().coerceIn(0, h - 1)
                    removeOverlays()
                    done(x, y, w, h)
                    comeBack()
                    true
                }
                else -> true
            }
        }
        add(view, WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        ).apply { layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS })
    }

    private fun comeBack() {
        startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
    }

    private class Crosshair(context: Context, private val hint: String) : View(context) {
        private var x = -1f
        private var y = -1f
        private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.parseColor("#2563EB"); strokeWidth = 4f; style = Paint.Style.STROKE }
        private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE; textSize = 44f; textAlign = Paint.Align.CENTER }

        fun at(rawX: Float, rawY: Float) {
            val origin = IntArray(2).also { getLocationOnScreen(it) }
            x = rawX - origin[0]; y = rawY - origin[1]
            invalidate()
        }

        override fun onDraw(canvas: Canvas) {
            canvas.drawColor(Color.parseColor("#33000000"))
            canvas.drawText(hint, width / 2f, height * .12f, text)
            if (x < 0) return
            canvas.drawLine(x, 0f, x, height.toFloat(), line)
            canvas.drawLine(0f, y, width.toFloat(), y, line)
            canvas.drawCircle(x, y, 36f, line)
        }
    }

    companion object {
        private const val TAG = "SwiftClick"

        @Volatile var running: TouchService? = null
            private set

        /** Whether the rider turned the service on in Android's accessibility settings. */
        fun enabled(context: Context): Boolean {
            val me = ComponentName(context, TouchService::class.java)
            val list = Settings.Secure.getString(context.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: return false
            // Android writes the name in full or shortened (…/.screen.TouchService).
            return list.split(':').any { ComponentName.unflattenFromString(it) == me }
        }

        fun sessionOf(context: Context) = (context.applicationContext as SwiftClickApp).session
    }
}
