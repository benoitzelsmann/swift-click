package org.swiftclick.core

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * One action on the screen at a time: Android drops a touch when another one starts. A new action replaces
 * the one under way, except ERG intensity presses in a row, which add up (WindowActions.run in
 * swift_click/system/window_actions.py). Not thread-safe: call it from one single-threaded scope.
 */
class ScreenTurns {
    private val turn = Mutex()
    private var running = mutableSetOf<Job>()
    private var adding = false

    /** Run [action] in its turn; false when a newer action replaced it. */
    suspend fun run(adds: Boolean, action: suspend () -> Unit): Boolean = coroutineScope {
        if (!(adds && adding)) running.toList().forEach { it.cancel() }
        adding = adds
        val work = async(start = CoroutineStart.LAZY) { turn.withLock { action() } }
        running += work
        try {
            work.await()
            true
        } catch (e: CancellationException) {
            currentCoroutineContext().ensureActive()
            // An action that ran out of time was not replaced: that is a failure to report.
            if (e is TimeoutCancellationException || !work.isCancelled) throw e
            false
        } finally {
            running -= work
        }
    }
}
