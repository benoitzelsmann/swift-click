package org.swiftclick.android.ble

import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.selects.select
import kotlinx.coroutines.withTimeout
import org.swiftclick.android.ride.RideSession
import org.swiftclick.core.ClickProtocol
import org.swiftclick.core.PressRouter

/**
 * The Zwift Click (right Click V2 or Click V1): find, connect, RideOn, decode the presses
 * (the run loop of swift_click/ble/controller.py, without the keep-awake firmware session).
 */
class ClickLink(private val session: RideSession, val router: PressRouter) {
    val status = MutableStateFlow(LinkStatus())
    private var job: Job? = null
    private var model = "click_v2_right"
    @Volatile private var lastButtonAt = 0L
    @Volatile private var refreshing = false

    /** A locked left pod was seen by the last scan: the interface explains why it is not offered. */
    @Volatile var leftPodSeen = false
        private set

    val running get() = job?.isActive == true

    private fun event(text: String) = session.event(text)

    /** Supported controllers matching the preferred model. */
    suspend fun scan(): List<Found> {
        val preferred = session.settings.value.preferredModel
        var left = false
        val found = session.scanner.scan(5000) { seen ->
            val data = seen.manufacturer[ClickProtocol.ZWIFT_COMPANY]
            if (ClickProtocol.isLeftPod(data)) left = true
            ClickProtocol.model(data)?.let { preferred == "auto" || preferred == it } == true
        }
        leftPodSeen = left
        return found.map { Found(it.address, it.name ?: "Zwift", ClickProtocol.model(it.manufacturer[ClickProtocol.ZWIFT_COMPANY])!!) }
    }

    fun start() {
        if (session.settings.value.address.isEmpty()) throw IllegalStateException("Find and select the right controller before connecting")
        if (running) return
        job = session.scope.launch { run() }
    }

    suspend fun stop() {
        job?.cancelAndJoin()
        job = null
        router.reset()
        status.update { it.copy(running = false, connected = false, state = "Disconnected") }
    }

    private suspend fun run() {
        status.update { it.copy(running = true) }
        try {
            while (true) {
                try {
                    connectOnce()
                    if (!refreshing) {
                        val seconds = (System.currentTimeMillis() - (status.value.connectedAt ?: 0)) / 1000
                        event("Bluetooth disconnected after $seconds s · reconnecting")
                    }
                } catch (e: CancellationException) {
                    if (e is TimeoutCancellationException) event("Bluetooth did not respond in time") else throw e
                } catch (e: Exception) {
                    event(e.message ?: e.javaClass.simpleName)
                } finally {
                    router.reset()
                    status.update { it.copy(connected = false) }
                }
                status.update { it.copy(state = "Searching for the controller · press a button if it is asleep") }
                delay(500)
            }
        } finally {
            router.reset()
            status.update { it.copy(running = false, connected = false) }
        }
    }

    private suspend fun connectOnce() {
        status.update { it.copy(state = "Connecting Bluetooth…") }
        val settings = session.settings.value
        val seen = session.scanner.scan(8000, address = settings.address, first = true).firstOrNull()
            ?: throw IllegalStateException("Controller not found · press a button to wake it")
        val data = seen.manufacturer[ClickProtocol.ZWIFT_COMPANY]
        if (ClickProtocol.isLeftPod(data)) throw IllegalStateException(ClickProtocol.LEFT_POD_MESSAGE)
        val found = ClickProtocol.model(data) ?: throw IllegalStateException("Unsupported controller: use a right Click V2 or a Click V1")
        val preferred = settings.preferredModel
        if (preferred != "auto" && preferred != found) {
            throw IllegalStateException("This controller does not match the chosen model: forget it or choose Auto-detect")
        }
        if (found != settings.model) session.save { it.withClick(it.address, found) }
        model = found
        refreshing = false
        val gatt = Gatt.connect(session.context, seen.device, 10_000)
        try {
            val firmware = runCatching { gatt.read(FIRMWARE).decodeToString() }.getOrNull()
            for (suffix in listOf(2, 4)) gatt.subscribe("${ClickProtocol.SERVICE_PREFIX}$suffix${ClickProtocol.UUID_SUFFIX}")
            gatt.write(ClickProtocol.WRITE_CHAR, ClickProtocol.RIDE_ON, withResponse = false)
            lastButtonAt = System.currentTimeMillis()
            status.update {
                it.copy(connected = true, firmware = firmware, lastPressed = emptyList(), connectedAt = System.currentTimeMillis(),
                    state = "Bluetooth connected · waiting for button input")
            }
            event(if (model == "click_v1") "Click V1 connected, firmware $firmware" else "Right controller connected, firmware $firmware")
            session(gatt)
        } finally {
            gatt.close()
        }
    }

    /** Receive presses while checking the link; return when it drops or needs a fresh start. */
    private suspend fun session(gatt: Gatt) = coroutineScope {
        val tasks = mutableListOf(
            launch { receive(gatt) },
            launch { checkConnection(gatt) },
        )
        // The 0x18 reboot was observed on the Click V2 only; a Click V1 is left to sleep.
        if (model == "click_v2_right") tasks += launch { recoverBeforeSleep(gatt) }
        try {
            select {
                gatt.disconnected.onAwait { }
                tasks.forEach { task -> task.onJoin { } }
            }
        } finally {
            router.reset()
            tasks.forEach { it.cancel() }
        }
    }

    private suspend fun receive(gatt: Gatt) {
        for (notification in gatt.notifications) {
            if (gatt.overflowed) {
                gatt.overflowed = false
                router.reset()
                event("Too many notifications: button states reset")
            }
            val packet = notification.data
            try {
                val pressed = ClickProtocol.decodeButtons(packet, model)
                if (pressed != null) {
                    lastButtonAt = System.currentTimeMillis()
                    status.update {
                        it.copy(lastInput = System.currentTimeMillis(), state = "Button input",
                            lastPressed = if (pressed.isNotEmpty()) pressed.sorted() else it.lastPressed)
                    }
                    router.update(pressed)
                } else if (packet.size >= 3 && packet[0] == 0x19.toByte() && packet[1] == 0x10.toByte()) {
                    status.update { it.copy(battery = packet[2].toInt() and 0xFF) }
                }
            } catch (e: IllegalArgumentException) {
                event("Notification ignored: ${e.message}")
            }
        }
    }

    /** A health check detects a lost link even without a disconnect callback. */
    private suspend fun checkConnection(gatt: Gatt) {
        while (true) {
            delay(15_000)
            val value = gatt.read(ClickProtocol.BATTERY_CHAR)
            if (value.isNotEmpty() && (value[0].toInt() and 0xFF) <= 100) status.update { it.copy(battery = value[0].toInt() and 0xFF) }
        }
    }

    private fun recoveryDue(now: Long): Boolean {
        val delayS = session.settings.value.idleRecoveryS
        return delayS != 0 && !router.busy && now - lastButtonAt >= delayS * 1000L
    }

    /**
     * Documented volatile pod reboot (0x18), not a factory reset or a firmware write: it keeps the
     * Click V2 from falling into deep sleep. The link is then opened again.
     */
    private suspend fun recoverBeforeSleep(gatt: Gatt) {
        while (true) {
            delay(1000)
            if (recoveryDue(System.currentTimeMillis())) {
                refreshing = true
                status.update { it.copy(connected = false, state = "Preventive reconnection…") }
                event("Idle: preventive Bluetooth reconnection")
                withTimeout(5000) { gatt.write(ClickProtocol.WRITE_CHAR, byteArrayOf(0x18), withResponse = false) }
                delay(300)
                return
            }
        }
    }

    fun forget() {
        session.save { it.forgetClick() }
        event("Controller forgotten")
        Log.i(TAG, "controller forgotten")
    }

    companion object {
        private const val TAG = "SwiftClick"
        private const val FIRMWARE = "00002a26-0000-1000-8000-00805f9b34fb"
    }
}
