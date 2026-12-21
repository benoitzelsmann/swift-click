package org.swiftclick.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LinkRecoveryTest {
    @Test fun retriesLessAndLessOften() {
        assertEquals(listOf(5000L, 10_000L, 20_000L, 40_000L, 60_000L, 60_000L, 60_000L),
            listOf(1, 2, 3, 4, 5, 6, 40).map(LinkRecovery::delayMs))
    }

    @Test fun aNewAddressStartsTheServiceAgain() {
        val watch = AddressWatch("192.168.1.5")
        assertFalse(watch.moved("192.168.1.5", connected = true, onThisPhone = false))
        assertTrue(watch.moved("192.168.8.2", connected = true, onThisPhone = false))
        assertEquals("192.168.8.2", watch.address)
        assertFalse(watch.moved("192.168.8.2", connected = false, onThisPhone = false))
    }

    @Test fun wifiComingBackLeavesAConnectedAppAlone() {
        for (connected in listOf(true, false)) {
            val watch = AddressWatch("192.168.1.5")
            assertFalse(watch.moved(null, connected, onThisPhone = false))
            assertEquals(!connected, watch.moved("192.168.1.5", connected, onThisPhone = false))
        }
        assertTrue(AddressWatch(null).moved("192.168.1.5", connected = false, onThisPhone = false))
        assertFalse(AddressWatch(null).moved("192.168.1.5", connected = true, onThisPhone = false))
    }

    @Test fun anAppConnectedInsideThePhoneIsNeverCut() {
        assertFalse(AddressWatch("192.168.1.5").moved("192.168.8.2", connected = true, onThisPhone = true))
    }
}

class ScreenVideoTest {
    @Test fun aVideoIsAlwaysLandscape() {
        assertEquals(1920 to 886, ScreenVideo.size(1080, 2340))
        assertEquals(1920 to 886, ScreenVideo.size(2340, 1080))
        assertEquals(1280 to 720, ScreenVideo.size(720, 1280))
        assertEquals(1920 to 1200, ScreenVideo.size(1600, 2560))
    }

    @Test fun sidesAreEven() {
        for (short in 700..1500) ScreenVideo.size(short, 2401).let { (w, h) -> assertTrue("$w x $h", w % 2 == 0 && h % 2 == 0) }
    }
}
