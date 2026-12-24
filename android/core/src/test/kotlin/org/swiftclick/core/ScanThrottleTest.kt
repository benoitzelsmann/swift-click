package org.swiftclick.core

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertTrue
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class ScanThrottleTest {
    /** The scans of ten minutes, start to end, of two links that never find their controller. */
    private fun scans(): List<LongRange> {
        val scans = mutableListOf<LongRange>()
        runTest {
            val throttle = ScanThrottle { testScheduler.currentTime }
            // ClickLink and Di2Link wait this long after a miss.
            for (pause in listOf(500L, 1000L)) backgroundScope.launch {
                while (true) {
                    throttle.turn()
                    val start = testScheduler.currentTime
                    scans += start..start + ScanThrottle.SEARCH_MS
                    delay(ScanThrottle.SEARCH_MS + pause)
                }
            }
            advanceTimeBy(600_000)
        }
        return scans.sortedBy { it.first }
    }

    @Test fun twoMissingControllersAreLookedForAllTheTime() {
        var end = 0L
        var gap = 0L
        for (scan in scans()) {
            gap = maxOf(gap, scan.first - end)
            end = maxOf(end, scan.last)
        }
        assertTrue("nothing scanned for $gap ms", gap <= 1000)
    }

    @Test fun androidNeverSeesTooManyScans() {
        val starts = scans().map { it.first }
        assertTrue(starts.all { from -> starts.count { it in from..from + 30_000 } <= 5 })
    }

    @Test fun scansInARowWaitTheirTurn() = runTest {
        val throttle = ScanThrottle { testScheduler.currentTime }
        repeat(4) { throttle.turn() }
        assertTrue(testScheduler.currentTime == 0L)
        throttle.turn()
        assertTrue(testScheduler.currentTime > 30_000)
    }
}
