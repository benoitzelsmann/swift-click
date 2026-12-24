package org.swiftclick.android.ble

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothProfile
import android.bluetooth.BluetoothStatusCodes
import android.content.Context
import android.os.Build
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.withTimeoutOrNull
import java.io.IOException
import java.util.UUID

/** A GATT operation the device answered with an error status (0x05 and 0x0F: not paired). */
class GattError(val status: Int, message: String) : IOException(message) {
    val isAuthError get() = status in AUTH_STATUSES

    companion object {
        /** Insufficient authentication, encryption or authorization, and Android's GATT_AUTH_FAIL. */
        val AUTH_STATUSES = setOf(0x05, 0x08, 0x0F, 0x89)
    }
}

class GattDisconnected(status: Int) : IOException("Bluetooth link closed (status $status)")

/**
 * One BLE link with suspending operations. Android runs one GATT operation at a time per link:
 * a mutex keeps them in order. Notifications and indications arrive on [notifications].
 */
@SuppressLint("MissingPermission")
class Gatt private constructor(val device: BluetoothDevice) {
    data class Notification(val characteristic: String, val data: ByteArray)

    private class Reply(val status: Int, val value: ByteArray = ByteArray(0))

    private lateinit var gatt: BluetoothGatt
    private val lock = Mutex()
    @Volatile private var pending: CompletableDeferred<Reply>? = null
    private val connected = CompletableDeferred<Unit>()
    private val discovered = CompletableDeferred<Int>()

    /** Completed with the status when the link closes. */
    val disconnected = CompletableDeferred<Int>()
    val notifications = Channel<Notification>(256)

    /** Set when [notifications] overflowed: the reader should reset button states. */
    @Volatile var overflowed = false

    private val callback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_CONNECTED && status == BluetoothGatt.GATT_SUCCESS) {
                connected.complete(Unit)
            } else if (newState == BluetoothProfile.STATE_DISCONNECTED || status != BluetoothGatt.GATT_SUCCESS) {
                val closed = GattDisconnected(status)
                connected.completeExceptionally(closed)
                discovered.completeExceptionally(closed)
                pending?.completeExceptionally(closed)
                disconnected.complete(status)
            }
        }

        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
            discovered.complete(status)
        }

        override fun onCharacteristicRead(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray, status: Int) {
            pending?.complete(Reply(status, value))
        }

        @Deprecated("Android 12")
        override fun onCharacteristicRead(g: BluetoothGatt, c: BluetoothGattCharacteristic, status: Int) {
            @Suppress("DEPRECATION")
            pending?.complete(Reply(status, c.value ?: ByteArray(0)))
        }

        override fun onCharacteristicWrite(g: BluetoothGatt, c: BluetoothGattCharacteristic, status: Int) {
            pending?.complete(Reply(status))
        }

        override fun onDescriptorWrite(g: BluetoothGatt, d: BluetoothGattDescriptor, status: Int) {
            pending?.complete(Reply(status))
        }

        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray) {
            received(c.uuid, value)
        }

        @Deprecated("Android 12")
        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic) {
            @Suppress("DEPRECATION")
            received(c.uuid, c.value?.copyOf() ?: ByteArray(0))
        }
    }

    private fun received(uuid: UUID, value: ByteArray) {
        if (notifications.trySend(Notification(uuid.toString(), value)).isFailure) overflowed = true
    }

    companion object {
        private const val SETTLE_MS = 1000L
        private val CCCD = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")

        /** Connect and discover services; closes the link on failure. */
        suspend fun connect(context: Context, device: BluetoothDevice, timeoutMs: Long): Gatt {
            val link = Gatt(device)
            link.gatt = device.connectGatt(context, false, link.callback, BluetoothDevice.TRANSPORT_LE)
                ?: throw IOException("Bluetooth is off")
            try {
                withTimeout(timeoutMs) {
                    link.connected.await()
                    if (!link.gatt.discoverServices()) throw IOException("Service discovery refused")
                    val status = link.discovered.await()
                    if (status != BluetoothGatt.GATT_SUCCESS) throw GattError(status, "Service discovery failed ($status)")
                }
            } catch (e: Throwable) {
                link.close()
                throw e
            }
            return link
        }
    }

    val paired get() = device.bondState == BluetoothDevice.BOND_BONDED
    val isConnected get() = connected.isCompleted && !disconnected.isCompleted

    fun has(uuid: String) = find(uuid) != null

    private fun find(uuid: String): BluetoothGattCharacteristic? {
        val target = UUID.fromString(uuid)
        return gatt.services.firstNotNullOfOrNull { it.getCharacteristic(target) }
    }

    private fun characteristic(uuid: String) = find(uuid) ?: throw IOException("Characteristic $uuid not found")

    private suspend fun operation(timeoutMs: Long = 5000, start: () -> Boolean): Reply = lock.withLock {
        if (disconnected.isCompleted) throw GattDisconnected(disconnected.getCompleted())
        val reply = CompletableDeferred<Reply>()
        pending = reply
        try {
            if (!start()) throw IOException("Bluetooth operation refused")
            try {
                withTimeout(timeoutMs) { reply.await() }
            } catch (e: CancellationException) {
                // Android still carries it out, refusing any other until then: the next one (the Di2's
                // closing command on a stop) must wait for its answer, not take it for its own.
                withContext(NonCancellable) { withTimeoutOrNull(SETTLE_MS) { reply.join() } }
                throw e
            }
        } finally {
            pending = null
        }
    }

    suspend fun read(uuid: String, timeoutMs: Long = 5000): ByteArray {
        val c = characteristic(uuid)
        val reply = operation(timeoutMs) { gatt.readCharacteristic(c) }
        if (reply.status != BluetoothGatt.GATT_SUCCESS) throw GattError(reply.status, "Read failed (status ${reply.status})")
        return reply.value
    }

    suspend fun write(uuid: String, data: ByteArray, withResponse: Boolean, timeoutMs: Long = 5000) {
        val c = characteristic(uuid)
        val type = if (withResponse) BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT else BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE
        val reply = operation(timeoutMs) {
            if (Build.VERSION.SDK_INT >= 33) {
                gatt.writeCharacteristic(c, data, type) == BluetoothStatusCodes.SUCCESS
            } else {
                @Suppress("DEPRECATION")
                c.writeType = type
                @Suppress("DEPRECATION")
                c.value = data
                @Suppress("DEPRECATION")
                gatt.writeCharacteristic(c)
            }
        }
        if (reply.status != BluetoothGatt.GATT_SUCCESS) throw GattError(reply.status, "Write refused (ATT error 0x%02x)".format(reply.status))
    }

    /** Subscribe: indications when the characteristic only indicates, notifications otherwise. */
    suspend fun subscribe(uuid: String) {
        val c = characteristic(uuid)
        if (!gatt.setCharacteristicNotification(c, true)) throw IOException("Notifications refused")
        val descriptor = c.getDescriptor(CCCD) ?: return
        val indicate = c.properties and BluetoothGattCharacteristic.PROPERTY_NOTIFY == 0 &&
            c.properties and BluetoothGattCharacteristic.PROPERTY_INDICATE != 0
        val value = if (indicate) BluetoothGattDescriptor.ENABLE_INDICATION_VALUE else BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
        val reply = operation {
            if (Build.VERSION.SDK_INT >= 33) {
                gatt.writeDescriptor(descriptor, value) == BluetoothStatusCodes.SUCCESS
            } else {
                @Suppress("DEPRECATION")
                descriptor.value = value
                @Suppress("DEPRECATION")
                gatt.writeDescriptor(descriptor)
            }
        }
        if (reply.status != BluetoothGatt.GATT_SUCCESS) throw GattError(reply.status, "Subscription refused (status ${reply.status})")
    }

    fun close() {
        runCatching { gatt.disconnect() }
        runCatching { gatt.close() }
        disconnected.complete(-1)
        notifications.close()
    }
}
