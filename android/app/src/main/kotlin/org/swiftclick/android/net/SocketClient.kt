package org.swiftclick.android.net

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.swiftclick.core.ObcClient
import java.net.Socket

/** One TCP connection seen by the hub. */
class SocketClient(val socket: Socket) : ObcClient {
    override val host: String? = socket.inetAddress?.hostAddress
    override val tunnelled = false
    private val output = socket.getOutputStream()

    override suspend fun write(data: ByteArray) = withContext(Dispatchers.IO) {
        synchronized(output) {
            output.write(data)
            output.flush()
        }
    }

    override fun close() {
        runCatching { socket.close() }
    }
}
