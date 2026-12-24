package org.swiftclick.android.ble

import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattService
import android.bluetooth.BluetoothProfile
import android.content.Context
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.mockito.Mockito.mock
import org.swiftclick.android.ride.RideSession
import org.swiftclick.core.Etube
import org.swiftclick.core.I18n
import org.swiftclick.core.PressRouter
import org.swiftclick.core.Settings
import java.io.File
import java.util.UUID

/** Pairing with the Di2, whose E-TUBE service only answers a paired phone. */
@OptIn(ExperimentalCoroutinesApi::class)
class Di2PairingTest {
    private var bond = BluetoothDevice.BOND_NONE
    private var connections = 0
    private var nonceReads = 0
    private val logins = mutableListOf<Long>()
    private lateinit var callback: BluetoothGattCallback

    /** A Di2 whose protected read is answered by [nonce]; it never answers the login. */
    private fun TestScope.di2(nonce: suspend (answer: (Int) -> Unit) -> Unit): Di2Link {
        val scope: CoroutineScope = backgroundScope
        val chars = listOf(Etube.AUTH_NONCE, Etube.AUTH_CONTROL).associateWith { uuid ->
            mock(BluetoothGattCharacteristic::class.java) { call ->
                when (call.method.name) { "getUuid" -> UUID.fromString(uuid); "getValue" -> ByteArray(16); "getProperties" -> 0; else -> null }
            }
        }
        val service = mock(BluetoothGattService::class.java) { call -> chars[(call.arguments.firstOrNull() as? UUID).toString()] }
        val gatt = mock(BluetoothGatt::class.java) { call ->
            val gatt = call.mock as BluetoothGatt
            when (call.method.name) {
                "getServices" -> listOf(service)
                "discoverServices" -> true.also { callback.onServicesDiscovered(gatt, 0) }
                "setCharacteristicNotification" -> true
                "readCharacteristic" -> true.also {
                    nonceReads++
                    scope.launch {
                        @Suppress("DEPRECATION")
                        nonce { status -> callback.onCharacteristicRead(gatt, chars.getValue(Etube.AUTH_NONCE), status) }
                    }
                }
                "writeCharacteristic" -> true.also { logins += testScheduler.currentTime }
                else -> null
            }
        }
        val device = mock(BluetoothDevice::class.java) { call ->
            when (call.method.name) {
                "getBondState" -> bond
                "getAddress" -> ADDRESS
                "connectGatt" -> gatt.also {
                    connections++
                    callback = call.arguments[2] as BluetoothGattCallback
                    callback.onConnectionStateChange(it, 0, BluetoothProfile.STATE_CONNECTED)
                }
                else -> null
            }
        }
        val scanner = mock(Scanner::class.java) { call ->
            if (call.method.name == "scan") listOf(Seen(device, "RDR8150", emptyMap(), emptySet())) else Unit
        }
        val settings = MutableStateFlow(Settings.defaults().withDi2(address = ADDRESS, name = "RDR8150"))
        val session = mock(RideSession::class.java) { call ->
            when (call.method.name) {
                "getScope" -> scope
                "getSettings" -> settings
                "getScanner" -> scanner
                "getContext" -> mock(Context::class.java)
                else -> null
            }
        }
        val router = PressRouter(scope, { _, _, _, _ -> null }, { settings.value.buttonMap() }, { testScheduler.currentTime / 1000.0 })
        return Di2Link(session, router)
    }

    @Test fun theRiderHasTimeToTypeThePasskey() = runTest {
        // Android pairs by itself on the first refused read, and answers once the passkey is typed.
        val di2 = di2 { answer ->
            delay(30_000)
            bond = BluetoothDevice.BOND_BONDED
            answer(0)
        }
        di2.start()
        advanceTimeBy(31_000)
        assertEquals("one link, kept while the passkey is typed", 1, connections)
        assertEquals("then the login starts", 1, logins.size)
    }

    @Test fun aStopDoesNotWaitForThePasskey() = runTest {
        val di2 = di2 { delay(600_000) }
        di2.start()
        advanceTimeBy(10_000)
        val asked = testScheduler.currentTime
        di2.stop()
        assertTrue(testScheduler.currentTime - asked <= 1000)
        assertFalse(di2.status.value.running)
    }

    @Test fun aPairedDi2ThatStaysSilentIsTriedAgainSoon() = runTest {
        bond = BluetoothDevice.BOND_BONDED
        val di2 = di2 { delay(600_000) }
        di2.start()
        advanceTimeBy(8_000)
        assertEquals(2, connections)
    }

    @Test fun aDi2ThatForgotThePhoneStopsWithAdvice() = runTest {
        bond = BluetoothDevice.BOND_BONDED
        val di2 = di2 { answer -> answer(0x05) }
        di2.start()
        advanceTimeBy(60_000)
        assertEquals(2, nonceReads)
        assertEquals("pairing", di2.status.value.problem)
        assertEquals("Android kept an old pairing · remove the Di2 in Android's Bluetooth settings, then stop and start the session",
            di2.status.value.state)
        val french = I18n(File("../../swift_click/resources/locales/fr.json").readText(), File("src/main/assets/android-fr.json").readText())
        french.enabled = true
        assertEquals("Android a gardé un ancien appairage · supprimez le Di2 dans les réglages Bluetooth d’Android, " +
            "puis arrêtez et redémarrez la séance", french.tr(di2.status.value.state))
        assertFalse(di2.status.value.running)
    }

    private companion object {
        const val ADDRESS = "00:11:22:33:44:55"
    }
}
