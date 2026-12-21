package org.swiftclick.core

import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

object ScreenVideo {
    /** Longest side of a video, in pixels. */
    const val LONG_SIDE = 1920

    /**
     * The size of a video of a [width] × [height] screen: always wider than high, however the phone is held
     * when the rider allows it, since the riding app fills a landscape screen. Android fits a portrait screen
     * inside, so turning the phone never breaks an open recording. Even sizes, for the encoder.
     */
    fun size(width: Int, height: Int): Pair<Int, Int> {
        val long = max(width, height)
        val scale = min(1.0, LONG_SIDE.toDouble() / long)
        fun even(side: Int) = (side * scale / 2).roundToInt() * 2
        return even(long) to even(min(width, height))
    }
}
