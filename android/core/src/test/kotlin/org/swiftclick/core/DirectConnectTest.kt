package org.swiftclick.core

import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.ByteBuffer
import org.swiftclick.core.DirectConnect as dc

/** Vectors from tests/test_obc_apps.py (DirectConnectTests). */
class DirectConnectTest {
    private val hub = ObcHub()
    private val transport = FakeClient(tunnelled = false)
    private val link = dc.Link(transport).also { hub.admit(it) }
    private val decoder = dc.Decoder()
    private var sequence = 0

    data class Response(val message: Int, val sequence: Int, val code: Int, val body: List<Byte>)

    private fun parse(data: ByteArray): Response {
        val buffer = ByteBuffer.wrap(data)
        assertEquals(1, buffer.get().toInt())
        val message = buffer.get().toInt() and 0xFF
        val seq = buffer.get().toInt() and 0xFF
        val code = buffer.get().toInt()
        val length = buffer.short.toInt()
        assertEquals(data.size, 6 + length)
        return Response(message, seq, code, data.copyOfRange(6, data.size).toList())
    }

    private suspend fun request(message: Int, payload: ByteArray = ByteArray(0)): Response {
        sequence++
        val before = transport.written.size
        dc.serve(hub, link, decoder, dc.frame(message, sequence, payload))
        return parse(transport.written[before])
    }

    private fun last() = parse(transport.written.last())
    private fun r(message: Int, seq: Int, code: Int, body: ByteArray = ByteArray(0)) = Response(message, seq, code, body.toList())

    private suspend fun enable() {
        assertEquals(r(dc.ENABLE_NOTIFICATIONS, sequence + 1, 0, dc.BUTTON_STATE), request(dc.ENABLE_NOTIFICATIONS, dc.BUTTON_STATE + byteArrayOf(1)))
        // The first notification names no button: it only tells the app the controller is there.
        assertEquals(r(dc.NOTIFICATION, 0, 0, dc.BUTTON_STATE + byteArrayOf(1)), last())
    }

    @Test fun discoveryListsTheOpenBikeControlService() = runTest {
        assertEquals(r(1, 1, 0, dc.SERVICE), request(dc.DISCOVER_SERVICES))
        val chars = request(dc.DISCOVER_CHARACTERISTICS, dc.SERVICE)
        assertEquals(16 + 3 * 17, chars.body.size)
        val body = chars.body.toByteArray()
        val properties = (16 until body.size step 17).associate { body.copyOfRange(it, it + 16).toList() to body[it + 16].toInt() }
        assertEquals(mapOf(dc.BUTTON_STATE.toList() to 5, dc.HAPTIC.toList() to 2, dc.APP_INFO.toList() to 2), properties)
        assertEquals(r(2, 3, dc.SERVICE_NOT_FOUND), request(dc.DISCOVER_CHARACTERISTICS, ByteArray(16)))
        assertEquals(r(3, 4, 0, dc.BUTTON_STATE + byteArrayOf(1)), request(dc.READ, dc.BUTTON_STATE))
    }

    @Test fun appInfoThenNotificationsMakeTheAppATarget() = runTest {
        assertEquals(r(4, 1, 0, dc.APP_INFO), request(dc.WRITE, dc.APP_INFO + announcement("trainingpeaks", 1, 2, 0x18, version = "0.4.41")))
        assertNull(hub.supports(1))  // Not a target until notifications are on.
        enable()
        assertEquals("0.4.41", hub.connectedApps()[0].version)
        assertTrue(hub.shift(0x18, durationMs = 0))
        assertEquals(r(dc.NOTIFICATION, 0, 0, dc.BUTTON_STATE + hex("01 18 01 01 18 00")), last())
        assertEquals(false, hub.supports(0x33))
    }

    @Test fun appInfoAfterNotificationsUpdatesTheButtons() = runTest {
        enable()
        assertEquals("Direct Connect app", hub.connectedApps()[0].name)
        assertEquals(true, hub.supports(0x40))  // Unnamed: every button.
        request(dc.WRITE, dc.APP_INFO + announcement("tpv", 1, 2))
        assertEquals(r(dc.NOTIFICATION, 0, 0, dc.BUTTON_STATE + byteArrayOf(1)), last())
        assertEquals(false, hub.supports(0x40))
        assertEquals(1, hub.appClients().size)
    }

    @Test fun notificationsWithoutAValueByteMeanOn() = runTest {
        assertEquals(r(dc.ENABLE_NOTIFICATIONS, 1, 0, dc.BUTTON_STATE), request(dc.ENABLE_NOTIFICATIONS, dc.BUTTON_STATE))
        assertEquals(1, hub.appClients().size)
    }

    @Test fun notificationsOnAnotherCharacteristicAreAccepted() = runTest {
        assertEquals(r(dc.ENABLE_NOTIFICATIONS, 1, 0, dc.HAPTIC), request(dc.ENABLE_NOTIFICATIONS, dc.HAPTIC + byteArrayOf(1)))
        assertTrue(hub.shift(0x01, durationMs = 0))
    }

    @Test fun notificationsOffForgetTheApp() = runTest {
        enable()
        request(dc.ENABLE_NOTIFICATIONS, dc.BUTTON_STATE + byteArrayOf(0))
        assertNull(hub.supports(1))
        assertTrue(hub.contains(link))
    }

    @Test fun splitAndGroupedRequests() = runTest {
        val data = dc.frame(dc.DISCOVER_SERVICES, 7) + dc.frame(0x07, 8)
        dc.serve(hub, link, decoder, data.copyOfRange(0, 3))
        assertTrue(transport.written.isEmpty())
        dc.serve(hub, link, decoder, data.copyOfRange(3, data.size))
        assertEquals(listOf(r(1, 7, 0, dc.SERVICE), r(7, 8, 0)), transport.written.map(::parse))
    }

    @Test fun errorsKeepTheSession() = runTest {
        assertEquals(r(0x42, 1, dc.UNKNOWN_MESSAGE), request(0x42))
        assertEquals(r(3, 2, dc.CHARACTERISTIC_NOT_FOUND), request(dc.READ, ByteArray(16)))
        assertEquals(r(4, 3, dc.WRITE_FAILED), request(dc.WRITE, dc.APP_INFO + byteArrayOf(4, 1)))
        assertEquals(r(4, 4, 0, dc.HAPTIC), request(dc.WRITE, dc.HAPTIC + byteArrayOf(1, 0, 0)))
        assertEquals(r(3, 5, dc.NOT_SUPPORTED), request(dc.READ, dc.APP_INFO))
    }

    @Test fun statusMessagesNeverEnterTheTunnel() = runTest {
        link.write(Obc.STATUS)
        assertTrue(transport.written.isEmpty())
        assertTrue(link.tunnelled)
    }

    @Test fun identityIsStableAndNamed() {
        val identity = dc.identity(0x0123456789ABL)
        assertEquals("01-23-45-67-89-AB", identity.mac)
        assertEquals("0123456789AB", identity.serial)
        assertEquals("Swift Click 89AB", identity.name)
        assertEquals(Obc.SERVICE_UUID, dc.txt(identity)["ble-service-uuids"])
    }

    @Test fun uuidsTravelInWrittenOrder() {
        assertArrayEquals(hex("d273f680d548419db9d1fa0472345229"), dc.SERVICE)
        assertFalse(dc.SERVICE.contentEquals(dc.BUTTON_STATE))
    }
}
