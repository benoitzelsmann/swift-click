package org.swiftclick.android.ble

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.util.SparseArray
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeoutOrNull
import java.io.IOException

/** One advertisement. */
class Seen(val device: BluetoothDevice, val name: String?, val manufacturer: Map<Int, ByteArray>, val services: Set<String>) {
    val address: String get() = device.address
}

/**
 * BLE scans. Android refuses a sixth scan started within 30 s by the same app, silently: every
 * scan goes through [throttle], shared by the Click and the Di2.
 */
@SuppressLint("MissingPermission")
class Scanner(private val context: Context) {
    private val starts = ArrayDeque<Long>()
    private val lock = Mutex()

    private val adapter get() = context.getSystemService(BluetoothManager::class.java)?.adapter

    val enabled get() = adapter?.isEnabled == true

    /** Return once Bluetooth is on, telling [off] first when it is not. */
    suspend fun awaitEnabled(off: () -> Unit) {
        if (enabled) return
        off()
        while (!enabled) delay(2000)
    }

    private suspend fun throttle() = lock.withLock {
        while (true) {
            val now = System.currentTimeMillis()
            while (starts.isNotEmpty() && now - starts.first() > 31_000) starts.removeFirst()
            if (starts.size < 4) {
                starts.addLast(now)
                return@withLock
            }
            delay(31_000 - (now - starts.first()) + 50)
        }
    }

    private fun SparseArray<ByteArray>?.toMap(): Map<Int, ByteArray> =
        if (this == null) emptyMap() else (0 until size()).associate { keyAt(it) to valueAt(it) }

    /**
     * Scan for [durationMs]. With [first], stop at the first advertisement it accepts. [address]
     * filters in the radio, which also keeps scanning while the screen is off.
     */
    suspend fun scan(durationMs: Long, address: String? = null, first: Boolean = false, accept: (Seen) -> Boolean = { true }): List<Seen> {
        val scanner = adapter?.takeIf { it.isEnabled }?.bluetoothLeScanner ?: throw IOException("Turn Bluetooth on")
        throttle()
        val found = LinkedHashMap<String, Seen>()
        val events = Channel<Seen>(Channel.UNLIMITED)
        var failure: Int? = null
        val callback = object : ScanCallback() {
            override fun onScanResult(callbackType: Int, result: ScanResult) {
                val record = result.scanRecord
                events.trySend(Seen(result.device, record?.deviceName ?: result.device.name,
                    record?.manufacturerSpecificData.toMap(),
                    record?.serviceUuids?.map { it.uuid.toString().lowercase() }?.toSet() ?: emptySet()))
            }

            override fun onScanFailed(errorCode: Int) {
                failure = errorCode
                events.close()
            }
        }
        val filters = address?.let { listOf(ScanFilter.Builder().setDeviceAddress(it.uppercase()).build()) } ?: emptyList()
        val settings = ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build()
        scanner.startScan(filters, settings, callback)
        try {
            withTimeoutOrNull(durationMs) {
                for (seen in events) {
                    if (!accept(seen)) continue
                    // A later advertisement may carry the name or data an earlier one lacked.
                    val before = found[seen.address]
                    found[seen.address] = if (before == null) seen else Seen(seen.device, seen.name ?: before.name,
                        before.manufacturer + seen.manufacturer, before.services + seen.services)
                    if (first) break
                }
            }
        } finally {
            runCatching { scanner.stopScan(callback) }
        }
        failure?.let { throw IOException("Bluetooth scan failed (error $it)") }
        return found.values.toList()
    }
}
