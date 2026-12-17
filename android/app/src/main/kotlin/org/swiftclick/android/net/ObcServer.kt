package org.swiftclick.android.net

import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.runInterruptible
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import org.swiftclick.android.ride.RideSession
import org.swiftclick.core.DirectConnect
import org.swiftclick.core.Obc
import org.swiftclick.core.ObcHub
import org.swiftclick.core.ObcMessage
import org.swiftclick.core.RidingApp
import java.io.EOFException
import java.io.InputStream
import java.net.BindException
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketTimeoutException

/**
 * The network service the riding app connects to (swift_click/obc/server.py): OpenBikeControl for
 * MyWhoosh and Incyclist, Wahoo Direct Connect for TPV.
 */
class ObcServer(private val session: RideSession, private val hub: ObcHub) {
    data class State(val running: Boolean = false, val service: String = "", val port: Int? = null,
                     val address: String? = null, val name: String? = null, val error: String? = null)

    val state = MutableStateFlow(State())
    private val announcer = Announcer(session.context) { session.event(it) }
    private var job: Job? = null
    private var server: ServerSocket? = null

    val running get() = job?.isActive == true

    fun start(app: String) {
        if (running) return
        job = session.scope.launch { run(app) }
    }

    suspend fun stop() {
        server?.let { runCatching { it.close() } }
        job?.cancelAndJoin()
        job = null
    }

    private suspend fun run(app: String) {
        val direct = RidingApp.usesDirectConnect(app)
        val service = if (direct) DirectConnect.SERVICE_TYPE else Obc.SERVICE_TYPE
        val wanted = if (direct) DirectConnect.DEFAULT_PORT else Obc.DEFAULT_PORT
        try {
            val socket = withContext(Dispatchers.IO) { listen(wanted) }
            server = socket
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
            state.value = State(true, service, port, Announcer.wifiAddress()?.hostAddress, announcer.name)
            val heartbeat = session.scope.launch {
                while (true) {
                    delay(Obc.HEARTBEAT_S * 1000)
                    hub.heartbeat()
                }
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
            } finally {
                heartbeat.cancel()
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (server?.isClosed != true) {
                Log.w(TAG, "network service stopped", e)
                session.event("The connection could not start: ${e.message ?: e.javaClass.simpleName}")
                state.value = State(error = e.message ?: e.javaClass.simpleName)
                return
            }
        } finally {
            withContext(NonCancellable) {
                server?.let { runCatching { it.close() } }
                server = null
                announcer.unregister()
                hub.reset()
                if (state.value.error == null) state.value = State()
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

    private suspend fun serveObc(socket: Socket) {
        configure(socket)
        val client = SocketClient(socket)
        if (!hub.admit(client)) return
        Log.i(TAG, "Client connected: ${client.host}")
        val identifyBy = System.currentTimeMillis() + Obc.IDENTIFY_TIMEOUT_S * 1000L
        val input = socket.getInputStream()
        try {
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
        configure(socket)
        val link = DirectConnect.Link(SocketClient(socket))
        if (!hub.admit(link)) return
        Log.i(TAG, "Direct Connect client connected: ${link.host}")
        val decoder = DirectConnect.Decoder()
        val input = socket.getInputStream()
        val buffer = ByteArray(4096)
        try {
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
