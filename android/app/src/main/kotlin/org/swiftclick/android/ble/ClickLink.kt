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
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.security.MessageDigest
import kotlinx.coroutines.selects.select
import kotlinx.coroutines.withTimeout
import org.swiftclick.android.ride.RideSession
import org.swiftclick.core.ClickProtocol
import org.swiftclick.core.PressRouter
import org.swiftclick.core.ScanThrottle

/**
 * The Zwift Click (right Click V2 or Click V1): find, connect, RideOn, decode the presses
 * (the run loop of swift_click/ble/controller.py), with the keep-awake OAD session when the rider allowed it.
 */
class ClickLink(private val session: RideSession, val router: PressRouter) {
    val status = MutableStateFlow(LinkStatus())
    private var job: Job? = null
    private var model = "click_v2_right"
    @Volatile private var lastButtonAt = 0L
    @Volatile private var refreshing = false
    private val gattLock = Mutex()
    private var oad: Oad? = null
    @Volatile private var monitorOad = false
    private var oadStartedAt = 0L
    private var lastOadCode: Int? = null
    private var firmware = ""

    // --- Keep-awake (controller.py: maintenance_allowed, oad marker) ---
    private val maintenanceFile get() = File(session.context.filesDir, "maintenance-v1.enabled")
    /** The rider allowed keep-awake, after the warning. */
    val keepAwakeAllowed get() = maintenanceFile.exists()

    private fun marker(): File {
        val digest = MessageDigest.getInstance("SHA-256").digest(session.settings.value.address.uppercase().toByteArray())
        return File(session.context.filesDir, "oad-" + digest.joinToString("") { "%02x".format(it) }.take(16) + ".pending")
    }
    private val oadPending get() = marker().exists()

    private fun keepAwake(text: String) = status.update { it.copy(keepAwake = text) }

    /** Turn keep-awake on or off; a live link applies it at once. */
    fun setKeepAwake(on: Boolean) {
        if (on) maintenanceFile.createNewFile() else maintenanceFile.delete()
        val link = oad ?: return
        session.scope.launch {
            gattLock.withLock {
                try {
                    if (on) { if (!monitorOad) prepareMaintenance(link) }
                    else if (oadPending) { monitorOad = false; finishOad(link) }
                    else { monitorOad = false; keepAwake("") }
                } catch (e: Exception) {
                    keepAwake("Keep awake not confirmed")
                    event("OAD exit not confirmed · ${e.message ?: e.javaClass.simpleName}")
                }
            }
        }
    }

    private suspend fun prepareMaintenance(link: Oad) {
        // Qualified on the right Click V2 1.2.0 only.
        val supported = model == "click_v2_right" && firmware == "1.2.0"
        monitorOad = false
        if (!supported || !(keepAwakeAllowed || oadPending)) return
        keepAwake("Checking keep-awake mode…")
        try {
            link.subscribe()
            // A marker records a possible start, never proof of a live session: start from a known idle state.
            if (oadPending) finishOad(link)
            if (keepAwakeAllowed) activateMaintenance(link)
        } catch (e: Exception) {
            // A reply that never came is not a lost link: keep the session, as on the computer.
            if (e is CancellationException && e !is TimeoutCancellationException) throw e
            keepAwake("Keep awake not confirmed")
            event("Keep awake not confirmed · ${e.message ?: e.javaClass.simpleName}")
        }
    }

    private suspend fun activateMaintenance(link: Oad) {
        link.open(firmware) { marker().createNewFile() }
        oadStartedAt = System.currentTimeMillis()
        lastOadCode = null
        monitorOad = true
        keepAwake("Keep awake active")
        event("Controller keep-awake enabled")
    }

    /** Only an explicit NOT_STARTED (08 05) leads to a new session; never re-identify on an unknown reply. */
    private suspend fun inspectMaintenance(link: Oad) {
        try {
            val code = link.imageStatus()
            if (lastOadCode != code) event("Keep-awake check · response 08 %02x".format(code))
            lastOadCode = code
            when (code) {
                5 -> {
                    keepAwake("Keep awake active")
                    if (System.currentTimeMillis() - oadStartedAt >= Oad.RENEW_MS) {
                        try {
                            activateMaintenance(link)
                        } catch (e: Exception) {
                            if (e is CancellationException && e !is TimeoutCancellationException) throw e
                            monitorOad = false
                            keepAwake(KEEP_AWAKE_ENDED)
                            event("Keep-awake renewal failed · preventive reconnection instead · ${e.message ?: e.javaClass.simpleName}")
                        }
                    }
                }
                0, 6 -> keepAwake(if (code == 6) "Keep awake active" else "Keep awake requested")
                else -> keepAwake("Keep awake not confirmed")
            }
        } catch (e: Exception) {
            if (e is CancellationException && e !is TimeoutCancellationException) throw e
            keepAwake("Keep awake not confirmed")
            event("OAD check unavailable · ${e.message ?: e.javaClass.simpleName}")
        }
    }

    private suspend fun finishOad(link: Oad) {
        val result = link.cancel()
        marker().delete()
        keepAwake("")
        event(result)
    }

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
        if (oadPending) {
            // The radio may have dropped just before: reconnect only to cancel the session, never to open another.
            try {
                withTimeout(12_000) {
                    val seen = session.scanner.scan(4000, address = session.settings.value.address, first = true).firstOrNull()
                        ?: throw IllegalStateException("controller out of range")
                    val gatt = Gatt.connect(session.context, seen.device, 4000)
                    try {
                        val link = Oad(gatt)
                        link.subscribe()
                        val pump = session.scope.launch { for (n in gatt.notifications) link.replies.trySend(n) }
                        try { finishOad(link) } finally { pump.cancel() }
                    } finally {
                        gatt.close()
                    }
                }
            } catch (e: Exception) {
                event("OAD exit not confirmed · ${e.message ?: e.javaClass.simpleName}")
            }
        }
        router.reset()
        status.update { it.copy(running = false, connected = false, state = "Disconnected") }
    }

    private suspend fun run() {
        status.update { it.copy(running = true) }
        try {
            while (true) {
                session.scanner.awaitEnabled {
                    status.update { it.copy(state = "Turn Bluetooth on") }
                    event("Bluetooth is off")
                }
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
        val seen = session.scanner.scan(ScanThrottle.SEARCH_MS, address = settings.address, first = true) {
            // The model is in the manufacturer data, which not every advertisement carries.
            ClickProtocol.ZWIFT_COMPANY in it.manufacturer
        }.firstOrNull()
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
            this.firmware = firmware?.trimEnd('\u0000') ?: ""
            for (suffix in listOf(2, 4)) gatt.subscribe("${ClickProtocol.SERVICE_PREFIX}$suffix${ClickProtocol.UUID_SUFFIX}")
            gatt.write(ClickProtocol.WRITE_CHAR, ClickProtocol.RIDE_ON, withResponse = false)
            lastButtonAt = System.currentTimeMillis()
            status.update {
                it.copy(connected = true, firmware = firmware, lastPressed = emptyList(), connectedAt = System.currentTimeMillis(),
                    state = "Bluetooth connected · waiting for button input")
            }
            event(if (model == "click_v1") "Click V1 connected, firmware $firmware" else "Right controller connected, firmware $firmware")
            val link = Oad(gatt)
            oad = link
            try {
                session(gatt, link)
            } catch (e: CancellationException) {
                if (oadPending && !gatt.disconnected.isCompleted) withContext(NonCancellable) {
                    // receive() has stopped: hand the OAD replies over while the session is cancelled.
                    val pump = session.scope.launch {
                        for (n in gatt.notifications) if (n.characteristic.equals(Oad.CONTROL, true) || n.characteristic.equals(Oad.IDENTIFY, true)) link.replies.trySend(n)
                    }
                    try { withTimeout(5000) { finishOad(link) } }
                    catch (x: Exception) { event("OAD exit not confirmed · ${x.message ?: x.javaClass.simpleName}") }
                    finally { pump.cancel() }
                }
                throw e
            }
        } finally {
            oad = null
            monitorOad = false
            keepAwake("")
            gatt.close()
        }
    }

    /** Receive presses while checking the link; return when it drops or needs a fresh start. */
    private suspend fun session(gatt: Gatt, link: Oad) = coroutineScope {
        val tasks = mutableListOf(
            launch { receive(gatt) },
            launch { checkConnection(gatt) },
        )
        // The 0x18 reboot was observed on the Click V2 only; a Click V1 is left to sleep.
        if (model == "click_v2_right") tasks += launch { recoverBeforeSleep(gatt) }
        // Keep-awake once receive() runs, since it hands the OAD replies over; its end does not end the session.
        val keepAwakeSetup = launch { gattLock.withLock { prepareMaintenance(link) } }
        try {
            select {
                gatt.disconnected.onAwait { }
                tasks.forEach { task -> task.onJoin { } }
            }
        } finally {
            router.reset()
            keepAwakeSetup.cancel()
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
            if (notification.characteristic.equals(Oad.CONTROL, true) || notification.characteristic.equals(Oad.IDENTIFY, true)) {
                oad?.replies?.trySend(notification)
                continue
            }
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
            val value = gattLock.withLock {
                gatt.read(ClickProtocol.BATTERY_CHAR).also { oad?.let { if (monitorOad) inspectMaintenance(it) } }
            }
            if (value.isNotEmpty() && (value[0].toInt() and 0xFF) <= 100) status.update { it.copy(battery = value[0].toInt() and 0xFF) }
        }
    }

    private fun recoveryDue(now: Long): Boolean {
        val delayS = session.settings.value.idleRecoveryS
        // An active keep-awake session replaces the preventive reboot.
        return delayS != 0 && !monitorOad && !router.busy && now - lastButtonAt >= delayS * 1000L
    }

    /**
     * Documented volatile pod reboot (0x18), not a factory reset or a firmware write: it keeps the
     * Click V2 from falling into deep sleep. The link is then opened again.
     */
    private suspend fun recoverBeforeSleep(gatt: Gatt) {
        while (true) {
            delay(1000)
            if (recoveryDue(System.currentTimeMillis())) gattLock.withLock {
                // A press may have come in while the lock was held.
                if (!recoveryDue(System.currentTimeMillis())) return@withLock
                refreshing = true
                status.update { it.copy(connected = false, state = "Preventive reconnection…") }
                event("Idle: preventive Bluetooth reconnection")
                withTimeout(5000) { gatt.write(ClickProtocol.WRITE_CHAR, byteArrayOf(0x18), withResponse = false) }
            }
            if (refreshing) {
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
        const val KEEP_AWAKE_ENDED = "Keep awake ended · preventive reconnection"
    }
}
