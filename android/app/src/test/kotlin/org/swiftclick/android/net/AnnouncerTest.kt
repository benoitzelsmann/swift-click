package org.swiftclick.android.net

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.wifi.WifiManager
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Test
import org.mockito.Mockito.mock

@OptIn(ExperimentalCoroutinesApi::class)
class AnnouncerTest {
    private val announced = mutableListOf<Any>()
    private var refuses = false

    private val nsd = mock(NsdManager::class.java) { call ->
        when (call.method.name) {
            "registerService" -> announced += call.arguments[2]
            "unregisterService" -> {
                if (refuses) throw IllegalArgumentException("listener not registered")
                announced -= call.arguments[0]
            }
        }
        null
    }
    private var locks = 0
    private val lock = mock(WifiManager.MulticastLock::class.java) { call ->
        when (call.method.name) { "acquire" -> locks++; "release" -> locks-- }
        null
    }
    private val wifi = mock(WifiManager::class.java) { call -> if (call.method.name == "createMulticastLock") lock else null }
    private val context = mock(Context::class.java) { call ->
        when (call.method.name) {
            "getSystemService" -> if (call.arguments[0] == NsdManager::class.java) nsd else wifi
            "getApplicationContext" -> call.mock
            else -> null
        }
    }

    @Test fun stoppingBeforeAndroidConfirmsWithdrawsTheAnnouncement() = runTest {
        val announcer = Announcer(context) {}
        val start = launch { announcer.register("_test._tcp", "Swift Click", 1, emptyMap()) }
        runCurrent()
        assertEquals(1, announced.size)
        start.cancelAndJoin()
        announcer.unregister()
        assertEquals(emptyList<Any>(), announced)
    }

    @Test fun thePhoneHearsTheRidingAppsForAsLongAsItIsAnnounced() = runTest {
        val announcer = Announcer(context) {}
        val start = launch { announcer.register("_test._tcp", "Swift Click", 1, emptyMap()) }
        runCurrent()
        assertEquals("while Android confirms", 1, locks)
        (announced.single() as NsdManager.RegistrationListener).onServiceRegistered(mock(NsdServiceInfo::class.java) { "Swift Click" })
        start.join()
        assertEquals("Swift Click", announcer.name)
        assertEquals("once announced", 1, locks)
        announcer.unregister()
        assertEquals("after a stop", 0, locks)

        val cut = launch { announcer.register("_test._tcp", "Swift Click", 1, emptyMap()) }
        runCurrent()
        cut.cancelAndJoin()
        announcer.unregister()
        assertEquals("after a stop before Android confirms", 0, locks)
    }

    @Test fun aRefusedWithdrawalDoesNotBreakTheStop() = runTest {
        val announcer = Announcer(context) {}
        val start = launch { announcer.register("_test._tcp", "Swift Click", 1, emptyMap()) }
        runCurrent()
        start.cancelAndJoin()
        refuses = true
        announcer.unregister()
        assertEquals(0, locks)
    }
}
