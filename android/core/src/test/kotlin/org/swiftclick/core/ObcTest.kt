package org.swiftclick.core

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.async
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException

fun announcement(appId: String, vararg buttons: Int, version: String = "1.0"): ByteArray {
    val id = appId.toByteArray()
    val v = version.toByteArray()
    return byteArrayOf(4, 1, id.size.toByte()) + id + byteArrayOf(v.size.toByte()) + v +
        byteArrayOf(buttons.size.toByte()) + buttons.map { it.toByte() }.toByteArray()
}

class FakeClient(override val host: String? = "10.0.0.2", override val tunnelled: Boolean = false) : ObcClient {
    val written = mutableListOf<ByteArray>()
    var closed = false
    var failing = false
    override suspend fun write(data: ByteArray) {
        if (failing) throw IOException("broken")
        written += data
    }

    override fun close() {
        closed = true
    }

    fun hexes() = written.map { it.joinToString(" ") { b -> "%02x".format(b) } }
}

/** Vectors from tests/test_obc_apps.py and tests/test_mywhoosh_link.py. */
@OptIn(ExperimentalCoroutinesApi::class)
class ObcTest {
    @Test fun completeAnnouncement() {
        assertEquals(AppInfo("mywhoosh", "5.7.0", listOf(1, 2, 0x18)),
            Obc.parseAppInfo(announcement("MyWhoosh", 1, 2, 0x18, version = "5.7.0")))
    }

    @Test fun emptyButtonListMeansEveryButton() {
        val info = Obc.parseAppInfo(announcement("incyclist"))
        assertEquals(emptyList<Int>(), info.buttons)
        assertTrue(info.accepts(0x40))
    }

    @Test fun invalidAnnouncementsAreRefused() {
        val app = announcement("app")
        for (data in listOf(ByteArray(0), byteArrayOf(4), announcement("a".repeat(33)), announcement("app", 1, 2).let { it.copyOf(it.size - 1) },
            byteArrayOf(5) + app.copyOfRange(1, app.size), byteArrayOf(4, 2) + app.copyOfRange(2, app.size),
            byteArrayOf(4, 1, 2, 0xff.toByte(), 0xfe.toByte(), 0, 0))) {
            assertThrows(IllegalArgumentException::class.java) { Obc.parseAppInfo(data) }
        }
    }

    @Test fun displayNames() {
        assertEquals("MyWhoosh", Obc.displayName("mywhoosh"))
        assertEquals("Some Trainer App", Obc.displayName("some_trainer-app"))
        assertEquals("Direct Connect app", Obc.displayName(""))
    }

    @Test fun streamMessagesAreRead() = runTest {
        val bytes = announcement("mywhoosh", 1, 0x14, 0x15, 0x16, version = "5.7.0")
        var pos = 1
        val message = Obc.readMessage(bytes[0]) { n -> bytes.copyOfRange(pos, pos + n).also { pos += n } }
        assertEquals(ObcMessage.Information(AppInfo("mywhoosh", "5.7.0", listOf(1, 0x14, 0x15, 0x16))), message)
        assertEquals(ObcMessage.KeepAlive, Obc.readMessage(0) { ByteArray(it) })
        assertEquals(ObcMessage.Unknown(0x42), Obc.readMessage(0x42) { ByteArray(it) })
    }

    @Test fun eachAppReceivesOnlyTheButtonsItAccepts() = runTest {
        val hub = ObcHub()
        val whoosh = FakeClient("10.0.0.2")
        val tpv = FakeClient("10.0.0.3")
        hub.admit(whoosh); hub.identify(whoosh, AppInfo("mywhoosh", "5", listOf(1, 2, 0x18)))
        hub.admit(tpv); hub.identify(tpv, AppInfo("tpv", "1", listOf(1, 2)))
        assertTrue(hub.shift(0x18, durationMs = 0))
        assertEquals(listOf("01 18 01 01 18 00"), whoosh.hexes())
        assertEquals(emptyList<String>(), tpv.hexes())
        assertTrue(hub.shift(1, durationMs = 0))
        assertEquals(listOf("01 01 01 01 01 00"), tpv.hexes())
        assertEquals("MyWhoosh, TrainingPeaks Virtual", hub.appName())
        assertEquals(listOf(1, 2, 0x18), hub.capabilities())
    }

    @Test fun theSameAppRestartingOnTheSameDeviceReplacesItsOldLink() {
        val hub = ObcHub()
        val old = FakeClient("10.0.0.2")
        val new = FakeClient("10.0.0.2")
        hub.admit(old); hub.identify(old, AppInfo("mywhoosh", "5", emptyList()))
        val generation = hub.generation
        hub.admit(new); hub.identify(new, AppInfo("mywhoosh", "5", emptyList()))
        assertTrue(old.closed)
        assertEquals(listOf<ObcClient>(new), hub.appClients())
        assertEquals(generation + 1, hub.generation)
    }

    @Test fun anotherDeviceNamingItselfTheSameAppCannotDisconnectIt() {
        val hub = ObcHub()
        val game = FakeClient("10.0.0.2")
        val other = FakeClient("10.0.0.9")
        hub.admit(game); hub.identify(game, AppInfo("mywhoosh", "5", emptyList()))
        hub.admit(other); hub.identify(other, AppInfo("mywhoosh", "5", emptyList()))
        assertFalse(game.closed)
        assertEquals(2, hub.appClients().size)
    }

    @Test fun aFullServiceClosesUnknownAppsButKeepsKnownOnes() {
        var t = 0.0
        val hub = ObcHub(maxClients = 2, clock = { t++ })
        val game = FakeClient("10.0.0.2")
        val unknown = FakeClient("10.0.0.3")
        hub.admit(game); hub.identify(game, AppInfo("mywhoosh", "5", emptyList()))
        hub.admit(unknown); hub.identify(unknown, AppInfo("someapp", "1", emptyList()))
        val third = FakeClient("10.0.0.4")
        assertTrue(hub.admit(third))
        assertTrue(unknown.closed)
        assertFalse(game.closed)
        // Only known apps left: a newcomer is refused.
        hub.identify(third, AppInfo("incyclist", "1", emptyList()))
        val fourth = FakeClient("10.0.0.5")
        assertFalse(hub.admit(fourth))
        assertTrue(fourth.closed)
    }

    @Test fun noAppMeansNoAnswer() {
        val hub = ObcHub()
        assertNull(hub.supports(1))
        assertEquals("", hub.appName())
    }

    @Test fun commandQueuedBeforeAReconnectionIsDiscarded() = runTest {
        val hub = ObcHub(clock = { testScheduler.currentTime / 1000.0 })
        val game = FakeClient()
        hub.admit(game); hub.identify(game, AppInfo("mywhoosh", "5", listOf(1)))
        val first = async { hub.shift(1) }
        runCurrent()
        val second = async { hub.shift(1) }  // Waits behind the first press.
        runCurrent()
        val replacement = FakeClient()
        hub.admit(replacement); hub.identify(replacement, AppInfo("mywhoosh", "5", listOf(1)))
        advanceTimeBy(200)
        runCurrent()
        first.await()  // Its release no longer reaches the replaced link.
        assertTrue(game.closed)
        assertFalse(second.await())
        assertTrue(replacement.written.isEmpty())
        assertEquals("Command expired during reconnection", hub.lastError)
    }

    @Test fun holdSendsPressThenReleaseWhenStopped() = runTest {
        val hub = ObcHub(clock = { testScheduler.currentTime / 1000.0 })
        val game = FakeClient()
        hub.admit(game); hub.identify(game, AppInfo("mywhoosh", "5", listOf(0x18)))
        val stop = Stop()
        val held = async { hub.hold(0x18, stop) }
        advanceTimeBy(500)
        runCurrent()
        assertEquals(listOf("01 18 01"), game.hexes())
        stop.set()
        advanceTimeBy(40)
        runCurrent()
        assertTrue(held.await())
        assertEquals(listOf("01 18 01", "01 18 00"), game.hexes())
    }

    @Test fun aFailedSendDropsTheClient() = runTest {
        val hub = ObcHub()
        val game = FakeClient()
        hub.admit(game); hub.identify(game, AppInfo("mywhoosh", "5", emptyList()))
        game.failing = true
        assertFalse(hub.shift(1, durationMs = 0))
        assertTrue(game.closed)
        assertEquals("Sending to the app failed", hub.lastError)
    }

    @Test fun heartbeatStaysOffTheTunnel() = runTest {
        val hub = ObcHub()
        val obc = FakeClient()
        val tunnel = FakeClient(tunnelled = true)
        hub.admit(obc); hub.admit(tunnel)
        hub.heartbeat()
        assertArrayEquals(Obc.STATUS, obc.written.single())
        assertTrue(tunnel.written.isEmpty())
    }
}
