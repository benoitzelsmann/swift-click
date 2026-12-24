package org.swiftclick.android.net

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.wifi.WifiManager
import android.util.Log
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.net.Inet4Address
import java.net.NetworkInterface
import javax.jmdns.JmDNS
import javax.jmdns.ServiceInfo

/**
 * Announces Swift Click on the local network (mDNS), one service at a time as on the computer.
 * Android's NsdManager first; jmDNS when Android refuses the service (the Wahoo type is longer than
 * mDNS strictly allows).
 */
class Announcer(private val context: Context, private val log: (String) -> Unit) {
    private val nsd = context.getSystemService(NsdManager::class.java)
    private var listener: NsdManager.RegistrationListener? = null
    private var jmdns: JmDNS? = null
    private var multicast: WifiManager.MulticastLock? = null

    /** The name the network sees ("Swift Click", or "Swift Click (2)" when taken). */
    var name: String? = null
        private set

    suspend fun register(type: String, name: String, port: Int, txt: Map<String, String>) {
        unregister()
        // With the screen off, Android may stop hearing the riding apps that look for Swift Click, in both cases below.
        multicast = context.applicationContext.getSystemService(WifiManager::class.java)
            .createMulticastLock("SwiftClick").apply { setReferenceCounted(false); acquire() }
        if (registerNsd(type, name, port, txt)) return
        registerJmdns(type, name, port, txt)
    }

    private suspend fun registerNsd(type: String, name: String, port: Int, txt: Map<String, String>): Boolean {
        val info = NsdServiceInfo().apply {
            serviceName = name
            serviceType = type
            this.port = port
            txt.forEach { (key, value) -> setAttribute(key, value) }
        }
        val result = CompletableDeferred<String?>()
        val registration = object : NsdManager.RegistrationListener {
            override fun onServiceRegistered(info: NsdServiceInfo) {
                result.complete(info.serviceName)
            }

            override fun onRegistrationFailed(info: NsdServiceInfo, errorCode: Int) {
                Log.i(TAG, "NsdManager refused $type: $errorCode")
                result.complete(null)
            }

            override fun onServiceUnregistered(info: NsdServiceInfo) {}
            override fun onUnregistrationFailed(info: NsdServiceInfo, errorCode: Int) {}
        }
        try {
            nsd.registerService(info, NsdManager.PROTOCOL_DNS_SD, registration)
        } catch (e: IllegalArgumentException) {
            Log.i(TAG, "NsdManager refused $type: ${e.message}")
            return false
        }
        // Known before Android confirms, so a stop in the meantime withdraws it too.
        listener = registration
        val registered = withTimeoutOrNull(5000) { result.await() }
        if (registered == null) {
            listener = null
            runCatching { nsd.unregisterService(registration) }
            return false
        }
        this.name = registered
        log("Advertising $registered ($type) on port $port")
        return true
    }

    private suspend fun registerJmdns(type: String, name: String, port: Int, txt: Map<String, String>) = withContext(Dispatchers.IO) {
        val address = wifiAddress() ?: throw IllegalStateException("Connect the phone to Wi-Fi")
        val server = JmDNS.create(address, "swift-click")
        val info = ServiceInfo.create("$type.local.", name, port, 0, 0, txt)
        server.registerService(info)
        jmdns = server
        this@Announcer.name = info.name
        log("Advertising ${info.name} ($type) on ${address.hostAddress}:$port")
    }

    suspend fun unregister() {
        listener?.let { runCatching { nsd.unregisterService(it) } }
        listener = null
        jmdns?.let { server -> withContext(Dispatchers.IO) { runCatching { server.unregisterAllServices(); server.close() } } }
        jmdns = null
        multicast?.let { runCatching { it.release() } }
        multicast = null
        name = null
    }

    companion object {
        private const val TAG = "SwiftClick"

        /** The phone's IPv4 address on the local network. */
        fun wifiAddress(): Inet4Address? = NetworkInterface.getNetworkInterfaces()?.toList().orEmpty()
            .filter { it.isUp && !it.isLoopback && !it.isVirtual && !it.name.startsWith("rmnet") && !it.name.startsWith("dummy") }
            .sortedBy { if (it.name.startsWith("wlan")) 0 else 1 }
            .flatMap { it.inetAddresses.toList() }
            .filterIsInstance<Inet4Address>()
            .firstOrNull { it.isSiteLocalAddress }
    }
}
