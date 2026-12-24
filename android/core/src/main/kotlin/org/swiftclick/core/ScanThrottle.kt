package org.swiftclick.core

import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * Android refuses a sixth scan started within 30 s by the same app, silently: every scan waits its
 * turn here, the Click's and the Di2's alike. [clock] gives milliseconds.
 */
class ScanThrottle(private val clock: () -> Long) {
    private val starts = ArrayDeque<Long>()
    private val lock = Mutex()

    suspend fun turn() = lock.withLock {
        while (true) {
            val now = clock()
            while (starts.isNotEmpty() && now - starts.first() > 31_000) starts.removeFirst()
            if (starts.size < 4) {
                starts.addLast(now)
                return@withLock
            }
            delay(31_000 - (now - starts.first()) + 50)
        }
    }

    companion object {
        /**
         * How long a link looks for its controller before it starts again. With 8 s, two missing controllers
         * used up their scans in 17 s, then nothing looked for them during the next 14.
         */
        const val SEARCH_MS = 16_000L
    }
}
