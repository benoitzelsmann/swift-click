package org.swiftclick.android.net

import android.content.Context
import android.net.nsd.NsdManager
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
    private val context = mock(Context::class.java) { call -> if (call.method.name == "getSystemService") nsd else null }

    @Test fun stoppingBeforeAndroidConfirmsWithdrawsTheAnnouncement() = runTest {
        val announcer = Announcer(context) {}
        val start = launch { announcer.register("_test._tcp", "Swift Click", 1, emptyMap()) }
        runCurrent()
        assertEquals(1, announced.size)
        start.cancelAndJoin()
        announcer.unregister()
        assertEquals(emptyList<Any>(), announced)
    }

    @Test fun aRefusedWithdrawalDoesNotBreakTheStop() = runTest {
        val announcer = Announcer(context) {}
        val start = launch { announcer.register("_test._tcp", "Swift Click", 1, emptyMap()) }
        runCurrent()
        start.cancelAndJoin()
        refuses = true
        announcer.unregister()
    }
}
