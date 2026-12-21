package org.swiftclick.core

import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import java.io.IOException

/** OpenBikeControl over TCP, as swift_click/obc/apps.py and swift_click/obc/server.py. */
object Obc {
    const val SERVICE_TYPE = "_openbikecontrol._tcp"
    const val DEFAULT_PORT = 8080
    const val SERVICE_UUID = "d273f680-d548-419d-b9d1-fa0472345229"
    const val BUTTON_STATE_UUID = "d273f681-d548-419d-b9d1-fa0472345229"
    const val HAPTIC_UUID = "d273f682-d548-419d-b9d1-fa0472345229"
    const val APP_INFO_UUID = "d273f683-d548-419d-b9d1-fa0472345229"
    const val MAX_TEXT = 32
    /** The service is open to the local network without authentication: bound its sockets. */
    const val MAX_CLIENTS = 8
    /** A client must name itself (0x04) this soon after connecting. */
    const val IDENTIFY_TIMEOUT_S = 10
    const val FRAME_TIMEOUT_S = 5
    const val HEARTBEAT_S = 30L
    val STATUS = byteArrayOf(0x02, 0xFF.toByte(), 0x01)
    const val KEEPALIVE: Byte = 0x00
    const val APP_INFORMATION: Byte = 0x04
    const val HAPTIC: Byte = 0x03
    /** Direct Connect apps may enable notifications without ever naming themselves. */
    const val UNNAMED = ""

    /** Only "mywhoosh" is confirmed; the others are to be checked against a live log. */
    val KNOWN_APPS = mapOf(
        "mywhoosh" to "MyWhoosh", "incyclist" to "Incyclist",
        "trainingpeaks" to "TrainingPeaks Virtual", "trainingpeaks-virtual" to "TrainingPeaks Virtual",
        "tpv" to "TrainingPeaks Virtual",
    )

    fun buttonState(button: Int, state: Int) = byteArrayOf(1, button.toByte(), state.toByte())

    fun tap(button: Int, state: Int = 1) =
        byteArrayOf(1, button.toByte(), state.toByte(), 1, button.toByte(), 0)

    fun displayName(appId: String): String {
        if (appId.isEmpty()) return "Direct Connect app"
        KNOWN_APPS[appId]?.let { return it }
        return appId.replace("_", "-").split("-").filter { it.isNotEmpty() }
            .joinToString(" ") { it.replaceFirstChar(Char::uppercaseChar) }.ifEmpty { appId }
    }

    private fun strictUtf8(bytes: ByteArray): String = try {
        Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(bytes)).toString()
    } catch (e: java.nio.charset.CharacterCodingException) {
        throw IllegalArgumentException("Invalid application information")
    }

    /** Validated application information; an empty button list means every button. */
    fun appInfo(appId: ByteArray, version: ByteArray, buttons: ByteArray): AppInfo {
        if (appId.size > MAX_TEXT || version.size > MAX_TEXT) throw IllegalArgumentException("Invalid application information")
        return AppInfo(strictUtf8(appId).lowercase(), strictUtf8(version), buttons.map { it.toInt() and 0xFF })
    }

    /** A complete 0x04 message, as written to the App Information characteristic. */
    fun parseAppInfo(data: ByteArray): AppInfo {
        fun at(i: Int) = if (i < data.size) data[i].toInt() and 0xFF else throw IllegalArgumentException("Truncated application information")
        if (at(0) != 0x04 || at(1) != 1) throw IllegalArgumentException("Invalid application information")
        var end = 3 + at(2)
        val appId = data.copyOfRange(3.coerceAtMost(data.size), end.coerceAtMost(data.size))
        val size = at(end)
        val version = data.copyOfRange((end + 1).coerceAtMost(data.size), (end + 1 + size).coerceAtMost(data.size))
        end += 1 + size
        val count = at(end)
        val buttons = data.copyOfRange((end + 1).coerceAtMost(data.size), (end + 1 + count).coerceAtMost(data.size))
        if (appId.size != at(2) || version.size != size || buttons.size != count) {
            throw IllegalArgumentException("Truncated application information")
        }
        return appInfo(appId, version, buttons)
    }

    /**
     * The rest of a message from an app, after its first byte. [exact] reads that many bytes
     * or throws. Unknown bytes keep the session: the protocol has no frame length.
     */
    suspend fun readMessage(first: Byte, exact: suspend (Int) -> ByteArray): ObcMessage = when (first) {
        KEEPALIVE -> ObcMessage.KeepAlive
        APP_INFORMATION -> {
            val (version, size) = exact(2).map { it.toInt() and 0xFF }
            if (version != 1 || size > MAX_TEXT) throw IllegalArgumentException("Invalid application information")
            val appId = exact(size)
            val versionSize = exact(1)[0].toInt() and 0xFF
            if (versionSize > MAX_TEXT) throw IllegalArgumentException("Application version too long")
            val appVersion = exact(versionSize)
            val buttons = exact(exact(1)[0].toInt() and 0xFF)
            ObcMessage.Information(appInfo(appId, appVersion, buttons))
        }
        HAPTIC -> {
            exact(3)
            ObcMessage.Haptic
        }
        else -> ObcMessage.Unknown(first)
    }
}

data class AppInfo(val id: String, val version: String, val buttons: List<Int>) {
    fun accepts(button: Int) = buttons.isEmpty() || button in buttons
    val name get() = Obc.displayName(id)
}

sealed interface ObcMessage {
    data object KeepAlive : ObcMessage
    data object Haptic : ObcMessage
    data class Information(val info: AppInfo) : ObcMessage
    data class Unknown(val byte: Byte) : ObcMessage
}

/** One connected app: an OpenBikeControl socket, or a Direct Connect link (tunnelled). */
interface ObcClient {
    /** The peer's address, so an app restarting on the same device replaces its old link. */
    val host: String?
    /** Direct Connect carries button states only, never status messages. */
    val tunnelled: Boolean

    /** Write and flush; throws IOException on failure. */
    suspend fun write(data: ByteArray)
    fun close()
}

/**
 * The apps connected to Swift Click and what is sent to them (Shifter in swift_click/obc/server.py).
 * Every app that names itself receives the buttons it announces.
 */
class ObcHub(
    private val maxClients: Int = Obc.MAX_CLIENTS,
    private val clock: () -> Double = { System.nanoTime() / 1e9 },
    private val log: (String) -> Unit = {},
) {
    private val clients = LinkedHashSet<ObcClient>()
    private val joined = mutableMapOf<ObcClient, Double>()
    private val info = mutableMapOf<ObcClient, AppInfo>()
    private val locks = mutableMapOf<Int, Mutex>()
    private val writeLock = Mutex()
    private val state = Any()
    @Volatile var generation = 0
        private set
    @Volatile var lastError = ""
    @Volatile var lastSent: Double? = null
    @Volatile var lastReceived: Double? = null

    val clientCount get() = synchronized(state) { clients.size }

    /** An app connected from this device itself, through its loopback address: no network carries it. */
    fun hasLocalClient() = synchronized(state) { clients.any { it.host == "127.0.0.1" || it.host == "::1" } }

    fun contains(client: ObcClient) = synchronized(state) { client in clients }

    fun isIdentified(client: ObcClient) = synchronized(state) { client in info }

    fun drop(client: ObcClient) {
        synchronized(state) {
            clients.remove(client)
            info.remove(client)
            joined.remove(client)
        }
        client.close()
    }

    /** Forget an app's announcement but keep its link (Direct Connect notifications turned off). */
    fun forget(client: ObcClient) = synchronized(state) { info.remove(client) }

    fun reset() {
        val all = synchronized(state) {
            generation++
            clients.toList()
        }
        all.forEach(::drop)
    }

    /** Connected apps that named themselves, oldest first. */
    fun appClients(): List<ObcClient> = synchronized(state) {
        clients.filter { it in info }.sortedBy { joined[it] ?: 0.0 }
    }

    fun targets(button: Int) = synchronized(state) { appClients().filter { info.getValue(it).accepts(button) } }

    /** Advertised button ids, for diagnostics and the action picker. */
    fun capabilities(): List<Int> = synchronized(state) {
        appClients().flatMap { info.getValue(it).buttons }.toSortedSet().toList()
    }

    fun connectedApps(): List<AppInfo> = synchronized(state) { appClients().map { info.getValue(it) } }

    /** Names of the apps that take this button (all apps without one), for status texts. */
    fun appName(button: Int? = null): String = synchronized(state) {
        (if (button == null) appClients() else targets(button)).map { info.getValue(it).name }.distinct().joinToString(", ")
    }

    /** null when no app is connected. */
    fun supports(button: Int): Boolean? = synchronized(state) {
        if (appClients().isEmpty()) null else targets(button).isNotEmpty()
    }

    private fun protected(client: ObcClient) = info[client]?.id in Obc.KNOWN_APPS

    /** Register a new connection, closing a spare one when the service is full. */
    fun admit(client: ObcClient): Boolean {
        val spare: ObcClient?
        synchronized(state) {
            spare = if (clients.size >= maxClients) {
                // Silent sockets go first, then apps Swift Click does not know; never a known app.
                clients.filter { !protected(it) }
                    .sortedWith(compareBy<ObcClient>({ it in info }, { joined[it] ?: 0.0 })).firstOrNull()
                    ?: run {
                        log("Connection refused: too many clients")
                        client.close()
                        return false
                    }
            } else null
        }
        if (spare != null) {
            log("Too many clients: closing the oldest one that is not a known app")
            drop(spare)
        }
        synchronized(state) {
            clients.add(client)
            joined[client] = maxOf(clock(), (joined.values.maxOrNull() ?: 0.0) + 1e-6)
        }
        return true
    }

    /** Record an app's announcement; the same app restarting on the same device replaces its old link. */
    fun identify(client: ObcClient, app: AppInfo) {
        // Another device naming itself the same app must not be able to disconnect it.
        val replaced = synchronized(state) {
            appClients().filter { it !== client && info.getValue(it).id == app.id && it.host == client.host }
        }
        replaced.forEach(::drop)
        synchronized(state) {
            // Presses queued for the old link must not reach the new one late.
            if (replaced.isNotEmpty()) generation++
            lastError = ""
            info[client] = app
        }
        log("Application ${app.id.ifEmpty { "unnamed" }} (${app.version}), buttons: ${app.buttons}")
    }

    suspend fun send(data: ByteArray, targets: List<ObcClient>? = null): List<ObcClient> = writeLock.withLock {
        val delivered = mutableListOf<ObcClient>()
        for (client in targets ?: synchronized(state) { clients.toList() }) {
            if (!contains(client)) continue
            try {
                withTimeout(2000) { client.write(data) }
                delivered += client
            } catch (e: Exception) {
                if (e !is IOException && e !is TimeoutCancellationException) throw e
                lastError = "Sending to the app failed"
                log("TCP send failed: ${e.javaClass.simpleName}")
                drop(client)
            }
        }
        delivered
    }

    private fun lock(button: Int) = synchronized(state) { locks.getOrPut(button) { Mutex() } }

    /** Press then release a button; with [durationMs] 0 both go in one write. */
    suspend fun shift(button: Int, state: Int = 1, durationMs: Long = 100): Boolean {
        require(button in 1..255 && state in 1..255 && durationMs in 0..2000) { "Invalid command or duration" }
        val queued = clock()
        val generation = this.generation
        return lock(button).withLock {
            // Rapid presses queue behind the same button; only a reconnection makes them stale.
            if (generation != this.generation || clock() - queued > 5) {
                lastError = "Command expired during reconnection"
                log("Command 0x%02x discarded after reconnection or delay".format(button))
                return@withLock false
            }
            val clients = targets(button)
            if (clients.isEmpty()) return@withLock false
            if (durationMs == 0L) {
                return@withLock send(Obc.tap(button, state), clients).isNotEmpty()
            }
            val pressed = press(button, state, clients)
            var released: List<ObcClient> = emptyList()
            try {
                delay(durationMs)
            } finally {
                released = release(button, pressed)
            }
            if (released.isNotEmpty()) {
                lastSent = clock()
                lastError = ""
            }
            released.isNotEmpty()
        }
    }

    /** Keep a button pressed until [stop] is set; its release is always sent. */
    suspend fun hold(button: Int, stop: Stop, limitS: Double = 30.0): Boolean {
        require(button in 1..255) { "Invalid command" }
        val clients = targets(button)
        if (clients.isEmpty()) return false
        val generation = this.generation
        return lock(button).withLock {
            val pressed = press(button, 1, clients)
            if (pressed.isEmpty()) return@withLock false
            val started = clock()
            var released: List<ObcClient> = emptyList()
            try {
                while (!stop.isSet && generation == this.generation && pressed.any(::contains) &&
                    clock() - started < limitS) {
                    delay(20)
                }
            } finally {
                released = release(button, pressed)
                log("Command 0x%02x released after %.2f s".format(button, clock() - started))
            }
            if (released.isNotEmpty()) lastSent = clock()
            released.isNotEmpty()
        }
    }

    /** A press cut halfway would never get its release: it is sent whole, then released at once. */
    private suspend fun press(button: Int, state: Int, targets: List<ObcClient>) =
        withContext(NonCancellable) { send(Obc.buttonState(button, state), targets) }

    /** A release goes out even when the press was cancelled (session stopped). */
    private suspend fun release(button: Int, targets: List<ObcClient>) =
        withContext(NonCancellable) { send(Obc.buttonState(button, 0), targets) }

    /** Status message every 30 s, on OpenBikeControl links only. */
    suspend fun heartbeat() = send(Obc.STATUS, synchronized(state) { clients.filter { !it.tunnelled } })
}
