package org.swiftclick.android.ble

import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.selects.select
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.withTimeoutOrNull
import org.swiftclick.android.ride.RideSession
import org.swiftclick.core.Etube
import org.swiftclick.core.Gesture
import org.swiftclick.core.PressRouter
import org.swiftclick.core.ScanThrottle

/**
 * Shimano Di2 (swift_click/ble/di2.py): button mode logs in to the E-TUBE service and opens the
 * same session as E-TUBE PROJECT; the derailleur does not shift while it lasts and shifts again
 * when Swift Click leaves. D-Fly reads the four channels assigned in E-TUBE without stopping
 * shifting. Nothing is ever stored on the Di2: every write goes through Etube.guardWrite.
 */
class Di2Link(private val session: RideSession, val router: PressRouter) {
    val status = MutableStateFlow(LinkStatus())
    private var job: Job? = null
    private val buttons = Etube.ButtonState()
    private val dfly = Etube.DflyDecoder()
    private val dflyHeld = mutableSetOf<String>()
    private var pairedThisRun = false
    private var oldPairing = false  // Android already had the pairing when this run asked for it.
    private var framesLogged = 0

    val running get() = job?.isActive == true
    private val settings get() = session.settings.value

    private class Reconnect : Exception()

    private fun event(text: String) = session.event("Di2 · $text")

    suspend fun scan(): List<Found> = session.scanner.scan(5000) { isDi2(it) }
        .map { Found(it.address, (it.name ?: "Di2").trim(), "di2") }

    fun start() {
        if (settings.di2Address.isEmpty()) throw IllegalStateException("Find the Di2 before connecting")
        if (running) return
        pairedThisRun = false
        oldPairing = false
        status.value = LinkStatus(running = true, state = "Connecting to the Di2…")
        job = session.scope.launch { run() }
    }

    suspend fun stop() {
        job?.cancelAndJoin()
        job = null
        releaseAll()
        // Why it gave up stays on the card: the passkey can only be changed once the session has stopped.
        status.update { it.copy(running = false, connected = false, state = if (it.problem == null) "Disconnected" else it.state) }
    }

    private suspend fun run() {
        var refusals = 0
        try {
            while (true) {
                var pause = 1000L
                session.scanner.awaitEnabled {
                    status.update { it.copy(state = "Turn Bluetooth on") }
                    event("Bluetooth is off")
                }
                try {
                    connectOnce()
                    refusals = 0
                    val seconds = (System.currentTimeMillis() - (status.value.connectedAt ?: System.currentTimeMillis())) / 1000
                    event("disconnected after $seconds s · reconnecting")
                } catch (e: Reconnect) {
                    pause = 200
                } catch (e: Etube.LoginError) {
                    status.update { it.copy(state = e.message ?: "") }
                    event(e.message ?: "")
                    refusals = if (e.refused) refusals + 1 else 0
                    if (refusals >= MAX_LOGIN_REFUSALS) {
                        status.update { it.copy(problem = "refused", state = LOGIN_REFUSED) }
                        event(LOGIN_REFUSED)
                        return
                    }
                    if (e.wrongPasskey) {
                        status.update { it.copy(problem = "passkey") }
                        return  // Retrying the same passkey would only be refused again.
                    }
                } catch (e: PairingError) {
                    status.update { it.copy(problem = "pairing", state = e.message ?: "") }
                    event(e.message ?: "")
                    return
                } catch (e: CancellationException) {
                    if (e is TimeoutCancellationException) event("The Di2 did not respond in time") else throw e
                } catch (e: Exception) {
                    event(e.message ?: e.javaClass.simpleName)
                } finally {
                    status.update { it.copy(connected = false) }
                    releaseAll()
                }
                if (status.value.problem == null) status.update { it.copy(state = "Searching for the Di2 · press a shifter to wake it") }
                delay(pause)
            }
        } finally {
            releaseAll()
            status.update { it.copy(running = false, connected = false) }
        }
    }

    private fun releaseAll() {
        router.reset()
        buttons.reset()
        dfly.reset()
        dflyHeld.clear()
    }

    private suspend fun connectOnce() {
        status.update { it.copy(state = "Connecting to the Di2…") }
        val seen = session.scanner.scan(ScanThrottle.SEARCH_MS, address = settings.di2Address, first = true).firstOrNull()
            ?: throw IllegalStateException("Di2 not found · press a shifter to wake it")
        val gatt = Gatt.connect(session.context, seen.device, 15_000)
        framesLogged = 0
        try {
            val firmware = runCatching { gatt.read(Etube.FIRMWARE_CHAR).decodeToString().trimEnd('\u0000') }.getOrNull()?.ifEmpty { null }
            val battery = runCatching { gatt.read(Etube.BATTERY_CHAR)[0].toInt() and 0xFF }.getOrNull()?.takeIf { it <= 100 }
            status.update { it.copy(firmware = firmware, battery = battery ?: it.battery) }
            Log.i(TAG, "Di2 ${settings.di2Name.ifEmpty { "?" }} firmware ${firmware ?: "unknown"}, mode ${settings.di2Input}")
            var mode = settings.di2Input
            if (mode == "buttons" && wiredUnit(firmware, settings.di2Name)) {
                mode = "dfly"
                event("wired system: its presses come through D-Fly channels only")
            }
            status.update { it.copy(mode = mode) }
            try {
                if (mode == "buttons") openButtonMode(gatt) else gatt.subscribe(Etube.DFLY_SWITCH)
            } catch (e: GattError) {
                if (e.isAuthError && oldPairing) throw PairingError(OLD_PAIRING)
                if (e.isAuthError && !pairedThisRun) {
                    pairedThisRun = true
                    status.update { it.copy(state = "Pairing with the Di2…") }
                    val result = pair(session.context, seen.device, settings.di2Passkey)
                    event(if (result == "paired") "paired" else "already paired")
                    oldPairing = result != "paired"
                    throw Reconnect()
                }
                throw e
            }
            if (oldPairing) {
                // That pairing works after all: a refusal later on starts again from here.
                pairedThisRun = false
                oldPairing = false
            }
            status.update { it.copy(connected = true, connectedAt = System.currentTimeMillis(), state = "Di2 connected · waiting for button input") }
            event(if (mode == "buttons") "button mode on, firmware ${firmware ?: "unknown"} · shifting resumes when Swift Click disconnects"
                  else "D-Fly channels, firmware ${firmware ?: "unknown"}")
            try {
                session(gatt, mode)
            } finally {
                // Also on stop: E-TUBE PROJECT's last command, so the derailleur shifts again.
                if (mode == "buttons" && gatt.isConnected) withContext(NonCancellable) { closeButtonMode(gatt) }
            }
        } finally {
            gatt.close()
        }
    }

    private suspend fun write(gatt: Gatt, characteristic: String, data: ByteArray) =
        gatt.write(characteristic, Etube.guardWrite(characteristic, data), withResponse = true)

    private suspend fun openButtonMode(gatt: Gatt) {
        // E-TUBE PROJECT's order: read the challenge, subscribe to the verdicts, then write.
        // Not paired yet, Android pairs during this first protected read: the rider needs time to type the passkey.
        val nonce = gatt.read(Etube.AUTH_NONCE, timeoutMs = if (gatt.paired) 5000 else PAIRING_TIMEOUT_MS)
        gatt.subscribe(Etube.AUTH_CONTROL)
        val (first, second) = Etube.loginFrames(nonce, settings.di2Passkey)
        status.update { it.copy(state = "Logging in to the Di2…") }
        for ((step, frame) in listOf(1 to first, 2 to second)) {
            var nak: GattError? = null
            try {
                write(gatt, Etube.AUTH_CONTROL, frame)
            } catch (e: GattError) {
                if (e.isAuthError) throw e
                // An RD-R8150 answers every login write with ATT error 0x80, E-TUBE PROJECT's too,
                // yet checks it and sends the verdict by indication: wait for it.
                Log.i(TAG, "Di2 login step $step write answered with ${e.message}; waiting for the verdict")
                nak = e
            }
            loginReply(gatt, step, nak)
        }
        val opener = session.scope.async { sendOpener(gatt) }
        try {
            opener.await()
        } catch (e: Throwable) {
            // A derailleur left halfway through the opener may keep refusing to shift. On a stop the
            // opener is finished first; a refused write ends it there. Then the closing command.
            withContext(NonCancellable) {
                withTimeoutOrNull(OPENER_TIMEOUT_MS) { opener.join() }
                opener.cancelAndJoin()
                if (gatt.isConnected) closeButtonMode(gatt)
            }
            throw e
        }
    }

    private suspend fun sendOpener(gatt: Gatt) {
        write(gatt, Etube.COMMAND_MODE.characteristic, Etube.COMMAND_MODE.data)
        for (characteristic in Etube.RESPONSES) gatt.subscribe(characteristic)
        for (command in Etube.SESSION_OPENER) {
            write(gatt, command.characteristic, command.data)
            delay((Etube.pauseAfter(command.data) * 1000).toLong())
        }
    }

    private suspend fun closeButtonMode(gatt: Gatt) {
        try {
            for (command in Etube.SESSION_CLOSER) withTimeout(CLOSE_TIMEOUT_MS) { write(gatt, command.characteristic, command.data) }
            Log.i(TAG, "Di2 button mode closed")
        } catch (e: Exception) {
            Log.i(TAG, "Di2 button mode not closed cleanly: $e")
        }
    }

    /** Wait for the 10 0s 0r verdict of login step [step]; [nak] is the error the write itself got. */
    private suspend fun loginReply(gatt: Gatt, step: Int, nak: GattError?) {
        val deadline = System.currentTimeMillis() + REPLY_TIMEOUT_MS
        while (true) {
            var remaining = deadline - System.currentTimeMillis()
            val dropped = gatt.disconnected.isCompleted
            // After a wrong passkey the Di2 sends 10 01 02 then closes the link: a verdict on its way still counts.
            if (dropped) remaining = minOf(remaining, DROP_GRACE_MS)
            val notification = withTimeoutOrNull(remaining.coerceIn(0, 250)) {
                gatt.notifications.receiveCatching().getOrNull()
            }
            if (notification == null) {
                if (nak != null && (dropped || System.currentTimeMillis() >= deadline)) {
                    throw Etube.LoginError("The Di2 refused login step $step", refused = true)
                }
                if (dropped) throw Etube.LoginError("The Di2 disconnected during the login · retrying")
                if (System.currentTimeMillis() >= deadline) {
                    throw Etube.LoginError("The Di2 did not answer the login · press a shifter and try again")
                }
                continue
            }
            if (notification.characteristic != Etube.AUTH_CONTROL) continue
            val reply = Etube.loginReply(notification.data) ?: continue
            if (reply.first != step) continue
            if (!reply.second) throw Etube.LoginError("Wrong Di2 passkey · change it on the Controller page", wrongPasskey = true)
            return
        }
    }

    private suspend fun session(gatt: Gatt, mode: String) = coroutineScope {
        val tasks = listOf(launch { receive(gatt, mode) }, launch { checkConnection(gatt) })
        try {
            select {
                gatt.disconnected.onAwait { }
                tasks.forEach { task -> task.onJoin { } }
            }
        } finally {
            releaseAll()
            tasks.forEach { it.cancel() }
        }
    }

    private suspend fun checkConnection(gatt: Gatt) {
        while (true) {
            delay(15_000)
            val value = withTimeout(5000) { gatt.read(Etube.BATTERY_CHAR) }
            if (value.isNotEmpty() && (value[0].toInt() and 0xFF) <= 100) status.update { it.copy(battery = value[0].toInt() and 0xFF) }
        }
    }

    private suspend fun receive(gatt: Gatt, mode: String) {
        for (notification in gatt.notifications) {
            if (gatt.overflowed) {
                gatt.overflowed = false
                releaseAll()
                event("too many notifications: button states reset")
            }
            val data = notification.data
            if (framesLogged < FRAME_LOG_LIMIT) {
                framesLogged++
                Log.i(TAG, "Di2 frame ${notification.characteristic.substring(4, 8)}: ${data.joinToString(" ") { "%02x".format(it) }}")
            }
            if (mode == "buttons") {
                if (notification.characteristic == Etube.PCE_RESPONSE) buttons.feed(data)?.let { deliver(it) }
            } else if (notification.characteristic == Etube.DFLY_SWITCH) {
                for ((key, kind) in dfly.feed(data)) dflyEvent(key, kind)
            }
        }
    }

    private fun deliver(pressed: Set<String>, started: Map<String, Double> = emptyMap()) {
        status.update {
            it.copy(lastInput = System.currentTimeMillis(), state = "Button input",
                lastPressed = if (pressed.isNotEmpty()) pressed.sorted() else it.lastPressed)
        }
        router.update(pressed, started)
    }

    private fun tap(key: String) {
        deliver(dflyHeld + key)
        deliver(dflyHeld.toSet())
    }

    /** Turn D-Fly events, already classified by the Di2, into presses for the router. */
    private fun dflyEvent(key: String, kind: String) {
        when (kind) {
            "short" -> tap(key)
            "double" -> {
                // Some systems report the first press, then the double; others only the double.
                if (settings.buttonMap().enabledGestures(key)[Gesture.DOUBLE] == true && !router.isPending(key)) tap(key)
                tap(key)
            }
            "long" -> if (key !in dflyHeld) {
                dflyHeld += key
                // The Di2 reports a long press once it has lasted; date it back.
                deliver(dflyHeld.toSet(), mapOf(key to router.now() - router.timings().longMs / 1000.0))
            }
            "release" -> if (dflyHeld.remove(key)) deliver(dflyHeld.toSet())
        }
    }

    fun forget() {
        session.save { it.forgetDi2() }
        event("forgotten")
    }

    companion object {
        private const val TAG = "SwiftClick"
        private val NAME_PREFIXES = listOf("RDR", "EWWU")
        private val EXCLUDED_PREFIXES = listOf("FCR")
        private const val PAIRING_TIMEOUT_MS = 60_000L
        private const val REPLY_TIMEOUT_MS = 3000L
        private const val CLOSE_TIMEOUT_MS = 3000L  // The operation under way may take one of them to end.
        private const val OPENER_TIMEOUT_MS = 12_000L  // Its pauses add up to about 6 s.
        private const val DROP_GRACE_MS = 200L
        private const val FRAME_LOG_LIMIT = 400
        private const val MAX_LOGIN_REFUSALS = 3
        const val LOGIN_REFUSED = "The Di2 refused the login · press the button on the rear derailleur, " +
            "check the passkey set in E-TUBE PROJECT, then stop and start the session"

        /** Only the rider can remove it: asking again changes nothing. */
        const val OLD_PAIRING = "Android kept an old pairing · remove the Di2 in Android's Bluetooth settings, " +
            "then stop and start the session"

        fun isDi2(seen: Seen): Boolean {
            val name = (seen.name ?: "").trim().uppercase()
            if (EXCLUDED_PREFIXES.any { name.startsWith(it) }) return false
            if (NAME_PREFIXES.any { name.startsWith(it) }) return true
            return Etube.DFLY_SERVICE in seen.services
        }

        fun wiredUnit(firmware: String?, name: String?) =
            (firmware ?: "").startsWith("4.7.") || (name ?: "").uppercase().startsWith("EWWU")
    }
}
