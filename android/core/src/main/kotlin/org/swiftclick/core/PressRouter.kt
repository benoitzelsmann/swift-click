package org.swiftclick.core

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.cancelChildren
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.max

/**
 * Set when a press is over, cancelled or the session stopped. A gesture delivered on release
 * gets a Stop with [released] true: its press is already over, nothing is held.
 */
class Stop(val released: Boolean = false) {
    private val done = CompletableDeferred<Unit>()
    val isSet get() = done.isCompleted
    fun set() {
        done.complete(Unit)
    }

    suspend fun await() = done.await()
}

/**
 * Carry out one press's [action]: its result, or false with the reason given to [failed]. A press released
 * or replaced while its action runs is cancelled, which is no failure: the other presses go on.
 */
suspend fun carryOut(failed: (String) -> Unit, action: suspend () -> Boolean?): Boolean? = try {
    action()
} catch (e: TimeoutCancellationException) {
    failed("Android did not answer in time")
    false
} catch (e: CancellationException) {
    throw e  // On the JVM it is an IllegalStateException too.
} catch (e: Exception) {
    failed(e.message ?: e.javaClass.simpleName)
    false
}

/**
 * Exclusive configurable gestures, as PressRouter in swift_click/ble/controller.py.
 *
 * Feed it the complete set of pressed keys with [update]. Each press keeps a snapshot of its
 * assignments, flags and timings. Not thread-safe: call it from one single-threaded scope.
 * [emit] returns false on a failed action, which cancels every other pending press.
 */
class PressRouter(
    scope: CoroutineScope,
    var emit: suspend (key: String, kind: Gesture, binding: Binding, stop: Stop) -> Boolean?,
    private val config: () -> ButtonMap,
    private val clock: () -> Double,
) {
    private class Press(
        val start: Double,
        val mapping: Map<Gesture, Binding>,
        val timing: Timings,
        val enabled: Map<Gesture, Boolean>,
        val second: Boolean,
        val first: Press?,
    ) {
        val stop = Stop()
        var repeating = false
        var released = 0.0
        var task: Job? = null
        var timer: Job? = null
    }

    private val jobs = SupervisorJob(scope.coroutineContext[Job])
    private val scope = CoroutineScope(scope.coroutineContext + jobs)
    private val held = mutableMapOf<String, Press>()
    private val pending = mutableMapOf<String, Press>()
    private var blocked = mutableSetOf<String>()
    private val stops = mutableSetOf<Stop>()

    /** When each key was last pressed, so the interface can light its card even for a quick tap. */
    val pressedAt = mutableMapOf<String, Double>()

    private fun launch(block: suspend CoroutineScope.() -> Unit) = scope.launch(block = block)

    /**
     * [started] may give a press time for a key just pressed, when the device reports a press
     * late (a Di2 D-Fly long press, for instance).
     */
    fun update(pressed: Set<String>, started: Map<String, Double> = emptyMap()) {
        blocked.retainAll(pressed)
        for (key in held.keys.toList()) {
            if (key in pressed) continue
            val state = held.remove(key)!!
            state.stop.set()
            state.task?.cancel()
            val released = clock()
            if (state.repeating) continue
            val flags = state.enabled
            val t = state.timing
            val kind = when {
                flags.getValue(Gesture.HOLD) && released >= state.start + t.holdMs / 1000.0 -> Gesture.HOLD
                flags.getValue(Gesture.LONG) && released >= state.start + t.longMs / 1000.0 -> Gesture.LONG
                else -> Gesture.SHORT
            }
            if (released < state.start + t.longMs / 1000.0 && (flags.getValue(Gesture.DOUBLE) || state.first != null)) {
                if (state.second) {
                    send(key, Gesture.DOUBLE, state.first!!)
                } else {
                    state.released = released
                    pending[key] = state
                    state.timer = launch { finishSimple(key, state) }
                }
            } else if (flags.getValue(kind)) {
                send(key, kind, state)
            }
        }
        for (key in pressed - blocked) {
            if (key in held) continue
            pressedAt[key] = clock()
            val map = config()
            val mapping = map.buttons[key] ?: continue
            val first = pending.remove(key)
            val flags = map.enabledGestures(key)
            val second = first != null && clock() <= first.released + first.timing.doubleMs / 1000.0
            if (first != null) {
                first.timer?.cancel()
                if (!second) send(key, Gesture.SHORT, first)
            }
            val state = Press(
                start = started[key] ?: clock(),
                mapping = mapping.toMap(),
                timing = if (second) first!!.timing else map.timings,
                enabled = flags,
                second = second,
                first = if (second) first else null,
            )
            held[key] = state
            state.task = launch { repeat(key, state) }
        }
    }

    private fun send(key: String, kind: Gesture, state: Press) {
        if (state.enabled.getValue(kind)) {
            val binding = state.mapping[kind] ?: Binding.None
            launch { deliver(key, kind, binding, Stop(released = true)) }
        }
    }

    private suspend fun finishSimple(key: String, state: Press) {
        val waitS = max(0.0, state.released + state.timing.doubleMs / 1000.0 - clock())
        delay((waitS * 1000).toLong())
        if (pending[key] === state) {
            pending.remove(key)
            send(key, Gesture.SHORT, state)
        }
    }

    private suspend fun deliver(key: String, kind: Gesture, binding: Binding, stop: Stop): Boolean? {
        if (binding.isNone || stop.isSet) return true
        stops.add(stop)
        try {
            val result = emit(key, kind, binding, stop)
            if (result == false) reset(suppress = true)
            return result
        } finally {
            stops.remove(stop)
        }
    }

    private suspend fun repeat(key: String, state: Press) {
        val action = state.mapping[Gesture.HOLD] ?: Binding.None
        if (!state.enabled.getValue(Gesture.HOLD)) return
        delay(state.timing.holdMs.toLong())
        if (held[key] !== state) return
        state.repeating = true
        if (action.isNone) return
        val interval = if (action.action in setOf("volume_down", "volume_up")) state.timing.volumeRepeatMs
        else state.timing.videoRepeatMs
        while (held[key] === state && !state.stop.isSet) {
            if (deliver(key, Gesture.HOLD, action, state.stop) == false) return
            if (action.action in ObcButtons.HELD) return  // Held until this press is released.
            delay(interval.toLong())
        }
    }

    val heldKeys: Set<String> get() = held.keys.toSet()
    fun isPending(key: String) = key in pending
    /** A press or an action is under way: a preventive reconnection would cut it. */
    val busy get() = held.isNotEmpty() || stops.isNotEmpty()
    fun timings() = config().timings
    fun now() = clock()

    /** Keys held, or pressed a moment ago: a tap stays visible long enough to see. */
    fun lit(now: Double = clock(), linger: Double = .45): Set<String> =
        held.keys + pressedAt.filter { now - it.value < linger }.keys

    /** Cancel everything; with [suppress], keys still down are ignored until released. */
    fun reset(suppress: Boolean = false) {
        blocked = if (suppress) held.keys.toMutableSet() else mutableSetOf()
        stops.toList().forEach { it.set() }
        held.values.forEach { it.stop.set() }
        jobs.cancelChildren()
        held.clear()
        pending.clear()
    }
}
