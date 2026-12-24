package org.swiftclick.core

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** What happens to the other presses while an action runs, is cut or fails. */
@OptIn(ExperimentalCoroutinesApi::class)
class ActionsUnderWayTest {
    private val failures = mutableListOf<String>()

    /** A router sending to the hub as RideSession does. */
    private fun TestScope.router(hub: ObcHub): PressRouter {
        val map = Settings.defaults().forApp(RidingApp.MYWHOOSH).buttonMap()
        return PressRouter(backgroundScope, { _, kind, binding, stop ->
            carryOut({ failures += it }) {
                val button = ObcButtons.ACTIONS.getValue(binding.action)
                val sent = if (kind == Gesture.HOLD && !stop.released) hub.hold(button, stop) else hub.shift(button)
                if (!sent) throw IllegalStateException("No riding app connected")
                true
            }
        }, { map }, { testScheduler.currentTime / 1000.0 })
    }

    private fun TestScope.wait(ms: Long) {
        advanceTimeBy(ms)
        runCurrent()
    }

    @Test fun releasingAHeldSteeringButtonKeepsTheGearPressedMeanwhile() = runTest {
        val hub = ObcHub()
        val app = FakeClient()
        hub.admit(app)
        hub.identify(app, AppInfo("mywhoosh", "1", listOf(1, 2, 0x18, 0x19)))
        val router = router(hub)
        router.update(setOf("z"))
        wait(2000)
        router.update(setOf("z", "y"))
        wait(100)
        router.update(setOf("y"))
        wait(100)
        router.update(emptySet())
        wait(1000)
        assertEquals(listOf("01 18 01", "01 18 00", "01 01 01", "01 01 00"), app.hexes())
        assertEquals(emptyList<String>(), failures)
    }

    @Test fun aFailedActionStillCancelsTheOthers() = runTest {
        val router = router(ObcHub())
        router.update(setOf("y", "b"))
        router.update(setOf("b"))
        wait(100)
        router.update(emptySet())
        wait(1000)
        assertEquals(listOf("No riding app connected"), failures)
    }

    @Test fun aTimeoutIsAFailure() = runTest {
        assertEquals(false, carryOut({ failures += it }) { withTimeout(10) { delay(100) }; true })
        assertEquals(listOf("Android did not answer in time"), failures)
    }

    @Test fun aScreenActionThatTimesOutIsAFailure() = runTest {
        val turns = ScreenTurns()
        carryOut({ failures += it }) { if (turns.run(adds = false) { withTimeout(10) { delay(100) } }) true else null }
        assertEquals(listOf("Android did not answer in time"), failures)
    }

    @Test fun aPressCutWhileItIsSentIsReleased() = runTest {
        val slow = CompletableDeferred<Unit>()
        val app = object : ObcClient {
            override val host = "h"
            override val tunnelled = false
            val sent = mutableListOf<Int>()
            override suspend fun write(data: ByteArray) {
                sent += data[2].toInt()
                slow.await()
            }
            override fun close() {}
        }
        val hub = ObcHub()
        hub.admit(app)
        hub.identify(app, AppInfo("mywhoosh", "1", emptyList()))
        val press = launch { hub.shift(1) }
        runCurrent()
        press.cancel()
        slow.complete(Unit)
        runCurrent()
        assertEquals(listOf(1, 0), app.sent)
    }

    @Test fun ergPressesInARowAddUp() = runTest {
        val turns = ScreenTurns()
        val touches = mutableListOf<Long>()
        val presses = List(3) { async { turns.run(adds = true) { delay(100); touches += testScheduler.currentTime } } }
        wait(1000)
        assertEquals(listOf(100L, 200L, 300L), touches)
        assertTrue(presses.all { it.await() })
    }

    @Test fun aNewScreenActionReplacesTheOneUnderWay() = runTest {
        val turns = ScreenTurns()
        val done = mutableListOf<String>()
        val first = async { turns.run(adds = false) { delay(100); done += "left" } }
        val second = async { turns.run(adds = true) { delay(100); done += "erg" } }
        val third = async { turns.run(adds = false) { delay(100); done += "right" } }
        wait(1000)
        assertEquals(listOf("right"), done)
        assertFalse(first.await())
        assertFalse(second.await())
        assertTrue(third.await())
    }
}
