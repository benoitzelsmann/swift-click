package org.swiftclick.android.ble

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.util.Log
import androidx.core.content.ContextCompat
import androidx.core.content.IntentCompat
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.withTimeoutOrNull

class PairingError(message: String) : Exception(message)

/**
 * Bond with a device that asks for a passkey (the Di2). The passkey is offered to Android; when the
 * system shows its own pairing window instead, the rider types it there.
 */
@SuppressLint("MissingPermission")
suspend fun pair(context: Context, device: BluetoothDevice, passkey: String): String {
    if (device.bondState == BluetoothDevice.BOND_BONDED) return "already"
    val result = CompletableDeferred<Boolean>()
    val receiver = object : BroadcastReceiver() {
        override fun onReceive(c: Context, intent: Intent) {
            val target = IntentCompat.getParcelableExtra(intent, BluetoothDevice.EXTRA_DEVICE, BluetoothDevice::class.java)
            if (target?.address != device.address) return
            when (intent.action) {
                BluetoothDevice.ACTION_PAIRING_REQUEST -> {
                    val variant = intent.getIntExtra(BluetoothDevice.EXTRA_PAIRING_VARIANT, -1)
                    if (variant == BluetoothDevice.PAIRING_VARIANT_PIN || variant == PAIRING_VARIANT_PASSKEY) {
                        runCatching { target.setPin(passkey.toByteArray()) }.onFailure { Log.i("SwiftClick", "setPin: $it") }
                    }
                }
                BluetoothDevice.ACTION_BOND_STATE_CHANGED -> when (intent.getIntExtra(BluetoothDevice.EXTRA_BOND_STATE, -1)) {
                    BluetoothDevice.BOND_BONDED -> result.complete(true)
                    BluetoothDevice.BOND_NONE -> result.complete(false)
                }
            }
        }
    }
    val filter = IntentFilter().apply {
        addAction(BluetoothDevice.ACTION_PAIRING_REQUEST)
        addAction(BluetoothDevice.ACTION_BOND_STATE_CHANGED)
        priority = IntentFilter.SYSTEM_HIGH_PRIORITY - 1
    }
    ContextCompat.registerReceiver(context, receiver, filter, ContextCompat.RECEIVER_EXPORTED)
    try {
        if (device.bondState != BluetoothDevice.BOND_BONDING && !device.createBond()) {
            throw PairingError("Pairing with the Di2 could not start · pair it in Android's Bluetooth settings with its passkey")
        }
        val bonded = withTimeoutOrNull(60_000) { result.await() }
        if (bonded != true) {
            throw PairingError("Pairing with the Di2 failed · check its passkey (000000 unless you changed it in E-TUBE) and try again")
        }
        return "paired"
    } finally {
        context.unregisterReceiver(receiver)
    }
}

private const val PAIRING_VARIANT_PASSKEY = 1
