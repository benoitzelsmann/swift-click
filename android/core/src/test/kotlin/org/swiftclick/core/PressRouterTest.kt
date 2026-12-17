package org.swiftclick.core

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Test

/** Gestures from tests/test_controller.py, test_gestures_11.py and test_timings.py. */
@OptIn(ExperimentalCoroutinesApi::class)
class PressRouterTest {
    private var now = 0.0
    private val events = mutableListOf<Pair<Gesture, String>>()
    private var map = ButtonMap.empty()

    private fun configure(enabled: Map<Gesture, Boolean>, timings: Timings = Timings()) {
        val y = mapOf(Gesture.SHORT to "shift_up", Gesture.DOUBLE to "media_next", Gesture.LONG to "mouse_click",
            Gesture.HOLD to "volume_up").mapValues { Binding(it.value) }
        map = map.copy(buttons = map.buttons + ("y" to y), enabled = map.enabled + ("y" to enabled), timings = timings)
    }

    private fun flags(double: Boolean = false, long: Boolean = true, hold: Boolean = true, short: Boolean = true) =
        mapOf(Gesture.SHORT to short, Gesture.DOUBLE to double, Gesture.LONG to long, Gesture.HOLD to hold)

    private fun TestScope.router() = PressRouter(backgroundScope, { _, kind, binding, stop ->
        if (!stop.isSet) events += kind to binding.action
        true
    }, { map }, { now })

    private fun TestScope.press(router: PressRouter, duration: Double = .1) {
        router.update(setOf("y"))
        router.update(setOf("y"))  // Duplicate notifications change nothing.
        now += duration
        router.update(emptySet())
        runCurrent()
    }

    private fun TestScope.wait(ms: Long) {
        advanceTimeBy(ms)
        runCurrent()
    }

    @Test fun shortAndExactLongThreshold() = runTest {
        configure(flags())
        val router = router()
        press(router, .649)
        press(router, .650)
        assertEquals(listOf(Gesture.SHORT to "shift_up", Gesture.LONG to "mouse_click"), events)
    }

    @Test fun holdThresholdNeverTriggersLongOrShort() = runTest {
        configure(flags())
        press(router(), 1.5)
        assertEquals(listOf(Gesture.HOLD to "volume_up"), events)
    }

    @Test fun longWithoutHoldIsDeliveredOnlyOnRelease() = runTest {
        configure(flags(hold = false))
        val router = router()
        router.update(setOf("y"))
        now = 8.0
        wait(8000)
        assertEquals(emptyList<Any>(), events)
        router.update(emptySet())
        runCurrent()
        assertEquals(listOf(Gesture.LONG to "mouse_click"), events)
    }

    @Test fun pressKeepsASnapshotOfItsMapping() = runTest {
        configure(flags())
        val router = router()
        router.update(setOf("y"))
        map = map.copy(buttons = map.buttons + ("y" to map.buttons.getValue("y") + (Gesture.SHORT to Binding("mouse_click"))))
        now = .1
        router.update(emptySet())
        runCurrent()
        assertEquals(listOf(Gesture.SHORT to "shift_up"), events)
    }

    @Test fun disconnectDiscardsAQueuedPress() = runTest {
        configure(flags(double = true))
        val router = router()
        press(router)
        router.reset()
        wait(320)
        assertEquals(emptyList<Any>(), events)
    }

    @Test fun twentyShortInputsArePreserved() = runTest {
        configure(flags())
        val router = router()
        repeat(20) { press(router, .01) }
        assertEquals(20, events.size)
    }

    @Test fun repeatStopsOnReleaseAndOnError() = runTest {
        configure(flags(), Timings(holdMs = 10))
        val router = router()
        router.update(setOf("y"))
        wait(200)
        assertEquals(List(2) { Gesture.HOLD to "volume_up" }, events)
        router.update(emptySet())
        wait(180)
        assertEquals(2, events.size)
        events.clear()
        var errors = 0
        router.emit = { _, _, _, _ -> errors++; false }
        router.update(setOf("y"))
        wait(180)
        assertEquals(1, errors)
    }

    @Test fun doubleExcludesSimple() = runTest {
        configure(flags(double = true))
        val router = router()
        press(router)
        assertEquals(emptyList<Any>(), events)
        now += .3
        press(router, .649)
        wait(320)
        assertEquals(listOf(Gesture.DOUBLE to "media_next"), events)
    }

    @Test fun incompleteDoubleDeliversSimpleAfterTheWindow() = runTest {
        configure(flags(double = true))
        press(router())
        wait(1000)
        assertEquals(listOf(Gesture.SHORT to "shift_up"), events)
    }

    @Test fun lateSecondPressIsTwoSingles() = runTest {
        configure(flags(double = true))
        val router = router()
        press(router)
        now += .301
        press(router)
        wait(1000)
        assertEquals(List(2) { Gesture.SHORT to "shift_up" }, events)
    }

    @Test fun longSecondPressCancelsTheFirstSimple() = runTest {
        configure(flags(double = true))
        val router = router()
        press(router)
        now += .2
        press(router, .650)
        wait(320)
        assertEquals(listOf(Gesture.LONG to "mouse_click"), events)
    }

    @Test fun disabledLongAndHoldLeaveAProlongedSimple() = runTest {
        configure(flags(long = false, hold = false))
        press(router(), 8.0)
        assertEquals(listOf(Gesture.SHORT to "shift_up"), events)
    }

    @Test fun disabledLongFallsBackBeforeHold() = runTest {
        configure(flags(long = false))
        val router = router()
        press(router, 1.499)
        press(router, 1.5)
        assertEquals(listOf(Gesture.SHORT to "shift_up", Gesture.HOLD to "volume_up"), events)
    }

    @Test fun disabledSimpleDoesNotFallBackToLong() = runTest {
        configure(flags(short = false, long = true))
        map = map.copy(enabled = map.enabled + ("y" to flags(short = false, long = true)))
        // Long is on but the press is short of its threshold.
        press(router(), .649)
        assertEquals(emptyList<Any>(), events)
    }

    @Test fun flagsAreSnapshotted() = runTest {
        configure(flags())
        val router = router()
        router.update(setOf("y"))
        map = map.copy(enabled = map.enabled + ("y" to flags(long = false)),
            buttons = map.buttons + ("y" to map.buttons.getValue("y") + (Gesture.LONG to Binding("media_previous"))))
        now += .7
        router.update(emptySet())
        runCurrent()
        assertEquals(listOf(Gesture.LONG to "mouse_click"), events)
    }

    @Test fun doubleInProgressKeepsTheFirstPressBinding() = runTest {
        configure(flags(double = true))
        val router = router()
        press(router)
        map = map.copy(enabled = map.enabled + ("y" to flags(double = false)),
            buttons = map.buttons + ("y" to map.buttons.getValue("y") + (Gesture.DOUBLE to Binding("media_previous"))))
        now += .1
        press(router)
        assertEquals(listOf(Gesture.DOUBLE to "media_next"), events)
    }

    @Test fun customThresholdsAreUsedAndExclusive() = runTest {
        configure(flags(), Timings(longMs = 900, holdMs = 2000))
        val router = router()
        for (duration in listOf(.899, .9, 1.999, 2.0)) press(router, duration)
        assertEquals(listOf(Gesture.SHORT, Gesture.LONG, Gesture.LONG, Gesture.HOLD), events.map { it.first })
    }

    @Test fun inProgressPressKeepsItsTimingSnapshot() = runTest {
        configure(flags())
        val router = router()
        router.update(setOf("y"))
        map = map.copy(timings = Timings(longMs = 1200, holdMs = 3000))
        now = .8
        router.update(emptySet())
        runCurrent()
        press(router, .8)
        assertEquals(listOf(Gesture.LONG, Gesture.SHORT), events.map { it.first })
    }

    @Test fun customDoubleWindowIsUsed() = runTest {
        configure(flags(double = true), Timings(doubleMs = 500))
        val router = router()
        press(router, .1)
        now += .45
        press(router, .1)
        assertEquals(listOf(Gesture.DOUBLE), events.map { it.first })
    }

    @Test fun litKeepsATapVisible() = runTest {
        configure(flags())
        val router = router()
        press(router, .1)
        assertEquals(setOf("y"), router.lit(now = .3))
        assertEquals(emptySet<String>(), router.lit(now = 1.0))
    }
}
