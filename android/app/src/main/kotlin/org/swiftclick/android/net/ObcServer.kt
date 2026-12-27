package org.swiftclick.android.net

import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.runInterruptible
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.withTimeoutOrNull
import org.swiftclick.android.ride.RideSession
import org.swiftclick.core.AddressWatch
import org.swiftclick.core.DirectConnect
import org.swiftclick.core.LinkRecovery
import org.swiftclick.core.Obc
import org.swiftclick.core.ObcHub
import org.swiftclick.core.ObcMessage
import org.swiftclick.core.RidingApp
import java.io.EOFException
import java.io.IOException
import java.io.InputStream
import java.net.BindException
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketTimeoutException

/**
 * The network service the riding app connects to (swift_click/obc/server.py): OpenBikeControl for
 * MyWhoosh and Incyclist, Wahoo Direct Connect for TPV. It starts again by itself after a failure or on
 * another Wi-Fi.
 */
class ObcServer(private val session: RideSession, private val hub: ObcHub) {
    data class State(val running: Boolean = false, val service: String = "", val port: Int? = null,
                     val address: String? = null, val name: String? = null, val error: String? = null)

    val state = MutableStateFlow(State())
    private val announcer = Announcer(session.context) { session.event(it) }
    private var job: Job? = null
    @Volatile private var server: ServerSocket? = null

    val running get() = job?.isActive == true

    fun start(app: String) {
        if (running) return
        job = session.scope.launch { run(app) }
    }

    suspend fun stop() {
        job?.cancel()
        // A blocked accept() ignores cancellation: closing its socket ends it.
        server?.let { runCatching { it.close() } }
        job?.join()
        job = null
    }

    private suspend fun run(app: String) {
        var failures = 0
        try {
            while (true) {
                val watch = AddressWatch(address())
                try {
                    serve(app, watch) { failures = 0 }
                    session.event("Restoring the app link…")
                } catch (e: CancellationException) {
                    if (e !is TimeoutCancellationException) throw e
                    failed(e, ++failures)
                } catch (e: Exception) {
                    // Stopping the session closes the socket: that is not a failure to report.
                    currentCoroutineContext().ensureActive()
                    failed(e, ++failures)
                }
                // Not before a while, unless the phone gets an address meanwhile.
                if (failures > 0) withTimeoutOrNull(LinkRecovery.delayMs(failures)) { awaitMove(watch) }
            }
        } finally {
            state.value = State()
        }
    }

    private fun failed(e: Exception, failures: Int) {
        val reason = e.message ?: e.javaClass.simpleName
        Log.w(TAG, "network service stopped, failure $failures", e)
        // The same reason again would only fill Recent events.
        if (state.value.error != reason) session.event("The connection could not start: $reason")
        state.value = State(error = reason)
    }

    private suspend fun address() = withContext(Dispatchers.IO) { Announcer.wifiAddress()?.hostAddress }

    /** Return once the service must start again for the phone's new address. */
    private suspend fun awaitMove(watch: AddressWatch) {
        while (true) {
            delay(LinkRecovery.POLL_MS)
            val now = address()
            if (watch.moved(now, hub.clientCount > 0, hub.hasLocalClient())) return
            state.update { if (it.running && now != null) it.copy(address = now) else it }
        }
    }

    /** Announce the service and answer the apps until the phone moves to another network; throws when it cannot. */
    private suspend fun serve(app: String, watch: AddressWatch, started: () -> Unit) {
        val direct = RidingApp.usesDirectConnect(app)
        val service = if (direct) DirectConnect.SERVICE_TYPE else Obc.SERVICE_TYPE
        val wanted = if (direct) DirectConnect.DEFAULT_PORT else Obc.DEFAULT_PORT
        try {
            val socket = withContext(Dispatchers.IO) { listen(wanted).also { server = it } }
            val port = socket.localPort
            if (port != wanted) {
                session.event("Port $wanted is busy, so Swift Click uses port $port. If the app cannot find Swift Click, " +
                    "close the program using port $wanted and reconnect.")
            }
            val identity = DirectConnect.identity(session.node)
            val name = if (direct) identity.name else "Swift Click"
            val txt = if (direct) DirectConnect.txt(identity) else mapOf(
                // A binary version byte, rather than ASCII '1', as the apps expect.
                "version" to "\u0001", "id" to "swift-click-%012x".format(session.node), "name" to "Swift Click",
                "manufacturer" to "Custom", "model" to "Swift Click Android", "service-uuids" to Obc.SERVICE_UUID,
            )
            announcer.register(service, name, port, txt)
            state.value = State(true, service, port, watch.address, announcer.name)
            started()
            var moved = false
            val heartbeat = session.scope.launch {
                while (true) {
                    delay(Obc.HEARTBEAT_S * 1000)
                    hub.heartbeat()
                }
            }
            val move = session.scope.launch {
                awaitMove(watch)
                moved = true
                runCatching { socket.close() }
            }
            try {
                // Connections end with the service. A blocked socket read ignores cancellation:
                // closing every connection is what lets their readers finish.
                coroutineScope {
                    try {
                        while (isActive) {
                            val client = runInterruptible(Dispatchers.IO) { socket.accept() }
                            launch(Dispatchers.IO) { if (direct) serveDirect(client) else serveObc(client) }
                        }
                    } finally {
                        hub.reset()
                    }
                }
            } catch (e: IOException) {
                if (!moved) throw e
            } finally {
                heartbeat.cancel()
                move.cancel()
            }
        } finally {
            withContext(NonCancellable) {
                server?.let { runCatching { it.close() } }
                server = null
                announcer.unregister()
                hub.reset()
                if (state.value.running) state.value = State()
            }
        }
    }

    /** The service's usual port, or a free one when another program holds it. */
    private fun listen(port: Int): ServerSocket = try {
        ServerSocket().apply { reuseAddress = true; bind(InetSocketAddress(port)) }
    } catch (e: BindException) {
        ServerSocket(0)
    }

    private fun configure(socket: Socket) {
        socket.tcpNoDelay = true
        socket.keepAlive = true
    }

    private fun InputStream.exact(size: Int): ByteArray {
        val data = ByteArray(size)
        var read = 0
        while (read < size) {
            val n = read(data, read, size - read)
            if (n < 0) throw EOFException("Connection closed")
            read += n
        }
        return data
    }

    /** The connection, or null when it broke at once: the other apps keep theirs. */
    private fun accepted(socket: Socket) = try {
        configure(socket)
        SocketClient(socket)
    } catch (e: IOException) {
        Log.i(TAG, "Connection interrupted: $e")
        runCatching { socket.close() }
        null
    }

    private suspend fun serveObc(socket: Socket) {
        val client = accepted(socket) ?: return
        if (!hub.admit(client)) return
        Log.i(TAG, "Client connected: ${client.host}")
        val identifyBy = System.currentTimeMillis() + Obc.IDENTIFY_TIMEOUT_S * 1000L
        try {
            val input = socket.getInputStream()
            hub.send(Obc.STATUS, listOf(client))
            while (true) {
                socket.soTimeout = if (hub.isIdentified(client)) 0 else {
                    val remaining = identifyBy - System.currentTimeMillis()
                    if (remaining <= 0) throw SocketTimeoutException("no application information")
                    remaining.toInt()
                }
                val first = runInterruptible { input.read() }
                if (first < 0) break
                hub.lastReceived = System.nanoTime() / 1e9
                socket.soTimeout = Obc.FRAME_TIMEOUT_S * 1000
                when (val message = Obc.readMessage(first.toByte()) { size -> runInterruptible { input.exact(size) } }) {
                    is ObcMessage.Information -> hub.identify(client, message.info)
                    is ObcMessage.Unknown -> Log.w(TAG, "Unknown OpenBikeControl message type 0x%02x ignored".format(message.byte))
                    else -> {}
                }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Log.i(TAG, "Connection interrupted: $e")
        } finally {
            hub.drop(client)
            Log.i(TAG, "Client disconnected")
        }
    }

    private suspend fun serveDirect(socket: Socket) {
        val link = DirectConnect.Link(accepted(socket) ?: return)
        if (!hub.admit(link)) return
        Log.i(TAG, "Direct Connect client connected: ${link.host}")
        val decoder = DirectConnect.Decoder()
        val buffer = ByteArray(4096)
        try {
            val input = socket.getInputStream()
            while (true) {
                val n = runInterruptible { input.read(buffer) }
                if (n < 0) break
                hub.lastReceived = System.nanoTime() / 1e9
                withTimeout(5000) { DirectConnect.serve(hub, link, decoder, buffer.copyOf(n)) { Log.i(TAG, it) } }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Log.i(TAG, "Direct Connect interrupted: $e")
        } finally {
            hub.drop(link)
            Log.i(TAG, "Direct Connect client disconnected")
        }
    }

    companion object {
        private const val TAG = "SwiftClick"
    }
}
