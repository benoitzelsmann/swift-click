package org.swiftclick.android.ride

import android.content.Context
import android.util.Log
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.supervisorScope
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.swiftclick.android.ble.ClickLink
import org.swiftclick.android.ble.Di2Link
import org.swiftclick.android.ble.Scanner
import org.swiftclick.android.net.ObcServer
import org.swiftclick.android.screen.MediaAccess
import org.swiftclick.android.screen.ScreenActions
import org.swiftclick.core.Actions
import org.swiftclick.core.Binding
import org.swiftclick.core.Gesture
import org.swiftclick.core.I18n
import org.swiftclick.core.ObcButtons
import org.swiftclick.core.ObcHub
import org.swiftclick.core.PressRouter
import org.swiftclick.core.RidingApp
import org.swiftclick.core.Settings
import org.swiftclick.core.Stop
import org.swiftclick.core.carryOut
import java.security.SecureRandom
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Everything a ride needs, for the life of the process (Controller in swift_click/ble/controller.py):
 * settings, the controllers, the network service and the actions. The interface watches its flows;
 * RideService keeps the process alive while a session runs.
 */
class RideSession(context: Context) {
    val context: Context = context.applicationContext

    /** One thread for the gesture routers and the links: no locks needed between them. */
    @OptIn(ExperimentalCoroutinesApi::class)
    private val dispatcher = Dispatchers.Default.limitedParallelism(1)
    val scope = CoroutineScope(SupervisorJob() + dispatcher +
        CoroutineExceptionHandler { _, e -> Log.e(TAG, "unexpected error", e); event(e.message ?: e.javaClass.simpleName) })

    private val prefs = this.context.getSharedPreferences("swift_click", Context.MODE_PRIVATE)
    private val store = SettingsStore(this.context)
    private val _settings: MutableStateFlow<Settings>
    val settings: StateFlow<Settings>
    val i18n = I18n(asset("fr.json"), asset("android-fr.json"))

    val scanner = Scanner(this.context)
    val hub = ObcHub(log = { Log.i(TAG, it) })
    private val media = MediaActions(this.context)
    private val screen = ScreenActions(this.context)
    val recorder = org.swiftclick.android.screen.ScreenRecorder(this.context, ::problem)
    private fun now() = System.nanoTime() / 1e9
    val clickRouter = PressRouter(scope, emit = { _, _, _, _ -> null }, config = { settings.value.buttonMap() }, clock = ::now)
    val di2Router = PressRouter(scope, emit = { _, _, _, _ -> null }, config = { settings.value.buttonMap() }, clock = ::now)
    val click = ClickLink(this, clickRouter)
    val di2 = Di2Link(this, di2Router)
    val server = ObcServer(this, hub)

    private val _events = MutableStateFlow<List<String>>(emptyList())
    val events = _events.asStateFlow()

    data class Command(val text: String = "", val error: Boolean = false)
    val lastCommand = MutableStateFlow(Command())

    /** The session is on: network service plus the controllers chosen. */
    val active = MutableStateFlow(false)
    /** The last session is still letting its controllers go: a new one waits for it. */
    val stopping = MutableStateFlow(false)
    /** Held while the network service stops or restarts: two of them at once would fight for its port. */
    private val serviceChange = Mutex()

    /** Settings to write; only the latest matter. */
    private val unsaved = Channel<Settings>(Channel.CONFLATED)

    /** A stable identity for the network announcement (the computer uses its MAC address). */
    val node: Long

    init {
        val (loaded, problem) = store.load()
        _settings = MutableStateFlow(loaded)
        settings = _settings.asStateFlow()
        i18n.enabled = language == "fr"
        node = prefs.getLong("node", 0L).takeIf { it != 0L } ?: (SecureRandom().nextLong() and 0xFFFFFFFFFFFFL or 0x020000000000L).also {
            prefs.edit().putLong("node", it).apply()
        }
        clickRouter.emit = ::emit
        di2Router.emit = ::emit
        problem?.let(::event)
        scope.launch(Dispatchers.IO) {
            for (settings in unsaved) try {
                store.save(settings)
            } catch (e: Exception) {
                Log.w(TAG, "settings not saved", e)
                problem("Settings could not be saved")
            }
        }
    }

    /** Something went wrong outside a press: shown as a failed action is. */
    private fun problem(text: String) {
        lastCommand.value = Command(text, true)
        event(text)
    }

    private fun asset(name: String) = context.assets.open(name).use { it.readBytes().decodeToString() }

    // --- Preferences of this phone (not in controller.json) ---
    var ridingApp: String?
        get() = prefs.getString("riding_app", null)?.takeIf { it in RidingApp.APPS }
        set(value) {
            prefs.edit().putString("riding_app", value).apply()
            value?.let { app -> save { it.forApp(app) } }
        }

    /** Where the riding app runs: "phone" (this device) or "other" (a computer, a tablet or a TV on the Wi-Fi). */
    var appHost: String
        get() = prefs.getString("app_host", "other")!!
        set(value) {
            prefs.edit().putString("app_host", value).apply()
            _appHostFlow.value = value
        }
    private val _appHostFlow = MutableStateFlow(prefs.getString("app_host", "other")!!)
    val appHostFlow = _appHostFlow.asStateFlow()

    var language: String
        get() = prefs.getString("language", null) ?: if (Locale.getDefault().language == "fr") "fr" else "en"
        set(value) {
            prefs.edit().putString("language", value).apply()
            i18n.enabled = value == "fr"
        }

    var theme: String
        get() = prefs.getString("theme", "light")!!
        set(value) = prefs.edit().putString("theme", value).apply()

    fun tr(text: String) = i18n.tr(text)

    /** Save a point of this phone's screen chosen over the riding app; then hands the new position's id. */
    fun aimPosition(name: String, saved: (String) -> Unit): Boolean {
        val touch = org.swiftclick.android.screen.TouchService.running
        if (touch == null) {
            problem(SCREEN_ACTIONS_OFF)
            return false
        }
        touch.aim(::tr) { x, y, w, h ->
            try {
                val (updated, id) = settings.value.addPosition(name, x, y, w, h, context.resources.displayMetrics.densityDpi, android.os.Build.MODEL)
                save { updated }
                saved(id)
                event("${tr("Position saved")} · $name ($x, $y)")
            } catch (e: Exception) {
                event(e.message ?: "")
            }
        }
        return true
    }

    /** Keep the buttons the connected apps take, so the action list stays right while they are closed (app_link.py). */
    fun rememberApps(apps: List<org.swiftclick.core.AppInfo>) {
        val app = ridingApp ?: return
        if (apps.isEmpty()) return
        val value = if (apps.any { it.buttons.isEmpty() }) "all" else apps.flatMap { it.buttons }.toSortedSet().joinToString(",")
        if (prefs.getString("buttons_$app", null) != value) prefs.edit().putString("buttons_$app", value).apply()
    }

    /** Buttons the riding app takes: from the apps connected, else the last ones seen; null means every button. */
    fun acceptedButtons(app: String): Set<Int>? {
        val connected = hub.connectedApps()
        if (connected.isNotEmpty()) {
            return if (connected.any { it.buttons.isEmpty() }) null else connected.flatMap { it.buttons }.toSet()
        }
        val saved = prefs.getString("buttons_$app", null) ?: return KNOWN_BUTTONS[app]
        if (saved == "all") return null
        return saved.split(",").mapNotNull { it.toIntOrNull() }.toSet().ifEmpty { null }
    }

    /** Keys held or just pressed, to light their cards. */
    suspend fun lit(): Set<String> = withContext(dispatcher) { clickRouter.lit() + di2Router.lit() }

    fun event(text: String) {
        Log.i(TAG, text)
        val stamp = SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(Date())
        _events.update { (listOf("$stamp · $text") + it).take(60) }
    }

    /** Apply a change to the settings and save it; the file is written off the interface's thread. */
    @Synchronized fun save(change: (Settings) -> Settings) {
        val updated = change(_settings.value)
        _settings.value = updated
        unsaved.trySend(updated)
    }

    /** Replace every setting (a restored backup). Controllers must be stopped. */
    fun restore(settings: Settings) {
        check(!stopping.value && !click.running && !di2.running) { "Disconnect the controller before restoring a backup." }
        save { settings }
        ridingApp?.let { app -> save { it.forApp(app) } }
        clickRouter.reset()
        di2Router.reset()
    }

    fun startSession() {
        val app = ridingApp ?: throw IllegalStateException("Choose your riding app first")
        // Started now, the links still closing would be stopped with the last session.
        if (stopping.value) throw IllegalStateException("Still disconnecting the controller; try again in a moment")
        if (active.value) return
        val current = settings.value
        val withClick = current.usesClick && current.address.isNotEmpty()
        val withDi2 = current.usesDi2 && current.di2Address.isNotEmpty()
        if (!withClick && !withDi2) {
            throw IllegalStateException(if (current.usesClick) "Find and select the right controller before connecting"
                else "Find the Di2 before connecting")
        }
        lastCommand.value = Command()
        active.value = true
        server.start(app)
        if (withClick) click.start()
        if (withDi2) di2.start()
    }

    /** End the session; [stopping] stays on until the controllers are left as they should be. */
    fun stopSession() {
        if (!stopping.compareAndSet(expect = false, update = true)) return
        active.value = false
        scope.launch {
            try {
                // Each on its own: the Di2 must not wait for a Click V2 out of range to shift again.
                supervisorScope {
                    launch { di2.stop() }
                    launch { click.stop() }
                    launch(Dispatchers.IO) { recorder.release() }
                }
                serviceChange.withLock { server.stop() }
            } finally {
                stopping.value = false
            }
        }
    }

    /** Restart the network service, the riding app having changed. */
    fun restartService() {
        scope.launch {
            serviceChange.withLock {
                if (!active.value) return@withLock
                server.stop()
                ridingApp?.let { server.start(it) }
            }
        }
    }

    /** Carry out one gesture's action; false on a failure, which cancels the other pending presses. */
    private suspend fun emit(key: String, kind: Gesture, binding: Binding, stop: Stop): Boolean? {
        val action = binding.action
        val label = Actions.label(action, ridingApp)
        return carryOut(::problem) {
            if (stop.isSet) return@carryOut null
            val button = ObcButtons.ACTIONS[action]
            if (action in Actions.MEDIA) {
                if (!stop.isSet) withContext(Dispatchers.Main) { media.run(action) }
                lastCommand.value = Command(tr("Action completed"))
            } else if (button != null) {
                if (hub.supports(button) == false) throw IllegalStateException("Not available in ${hub.appName()}")
                val held = kind == Gesture.HOLD && !stop.released
                val sent = if (held) hub.hold(button, stop)
                    else hub.shift(button, durationMs = if (action in ObcButtons.HELD) settings.value.pressMs.coerceAtMost(2000).toLong() else 100L)
                if (!sent) throw IllegalStateException(hub.lastError.ifEmpty { "No riding app connected" })
                val app = hub.appName(button)
                lastCommand.value = Command(if (app.isNotEmpty()) "Sent to $app" else "Sent to the app")
            } else if (action in Actions.VIDEO) {
                withContext(Dispatchers.Main) { MediaAccess.seek(context, action == "seek_forward") }
                lastCommand.value = Command("Action completed")
            } else if (action == "capture_record") {
                // To its end, even if the press is cancelled: the rider must know whether it records.
                val on = withContext(NonCancellable + Dispatchers.IO) { recorder.toggleRecording() }
                lastCommand.value = Command(if (on) "Recording started" else "Recording saved in Movies/Swift Click")
            } else if (action == "capture_replay") {
                withContext(NonCancellable + Dispatchers.IO) { recorder.saveReplay() }
                lastCommand.value = Command("Last 30 seconds saved in Movies/Swift Click")
            } else if (action in Actions.SCREEN) {
                if (!screen.run(action, binding, settings.value)) return@carryOut null  // A newer press replaced it.
                lastCommand.value = Command("Action completed")
            } else if (action != Binding.NONE) {
                throw IllegalStateException("$label is not available on Android yet")
            }
            event("${keyLabel(key)} · $label")
            true
        }
    }

    companion object {
        const val TAG = "SwiftClick"
        const val SCREEN_ACTIONS_OFF = "Turn on screen actions in Settings first"

        /** What an app announced before Swift Click ever saw it: MyWhoosh takes gears and steering only. */
        private val KNOWN_BUTTONS = mapOf(RidingApp.MYWHOOSH to setOf(0x01, 0x02, 0x18, 0x19))

        fun keyLabel(key: String): String = when {
            key == "plus" -> "+"
            key == "minus" -> "−"
            key.startsWith("di2_ch") -> "Channel " + key.last()
            key.startsWith("di2_") -> key.split("_").let { (_, side, switch) ->
                (if (side == "left") "Left " else "Right ") + mapOf("outer" to "outer paddle", "inner" to "inner paddle", "hood" to "hood button")[switch]
            }
            else -> key.uppercase()
        }
    }
}
