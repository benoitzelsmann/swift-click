package org.swiftclick.core

import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * Pixels of a screen picture, ARGB as Android's Bitmap.getPixels and Java's BufferedImage.getRGB give them,
 * row after row.
 */
class Pixels(val argb: IntArray, val width: Int, val height: Int) {
    init { require(argb.size >= width * height) }
    fun r(x: Int, y: Int) = argb[y * width + x] shr 16 and 0xFF
    fun g(x: Int, y: Int) = argb[y * width + x] shr 8 and 0xFF
    fun b(x: Int, y: Int) = argb[y * width + x] and 0xFF
    fun luma(x: Int, y: Int) = .114 * b(x, y) + .587 * g(x, y) + .299 * r(x, y)

    /** The part of the picture inside a rectangle. */
    fun crop(left: Int, top: Int, w: Int, h: Int): Pixels {
        val out = IntArray(w * h)
        for (y in 0 until h) System.arraycopy(argb, (top + y) * width + left, out, y * w, w)
        return Pixels(out, w, h)
    }
}

/** A downsampled yes / no grid and its four-connected components (junction_vision.py components). */
internal fun components(grid: Array<BooleanArray>): List<List<Pair<Int, Int>>> {
    val rows = grid.size
    val cols = if (rows > 0) grid[0].size else 0
    val seen = Array(rows) { BooleanArray(cols) }
    val found = mutableListOf<List<Pair<Int, Int>>>()
    for (y in 0 until rows) for (x in 0 until cols) {
        if (!grid[y][x] || seen[y][x]) continue
        val stack = ArrayDeque<Pair<Int, Int>>()
        val cells = mutableListOf<Pair<Int, Int>>()
        stack.addLast(x to y)
        seen[y][x] = true
        while (stack.isNotEmpty()) {
            val (cx, cy) = stack.removeLast()
            cells += cx to cy
            for ((nx, ny) in listOf(cx + 1 to cy, cx - 1 to cy, cx to cy + 1, cx to cy - 1)) {
                if (nx in 0 until cols && ny in 0 until rows && grid[ny][nx] && !seen[ny][nx]) {
                    seen[ny][nx] = true
                    stack.addLast(nx to ny)
                }
            }
        }
        found += cells
    }
    return found
}

/**
 * MyWhoosh junction tiles: two or three centred tiles near the bottom of the view, each with a thick
 * white arrow (swift_click/mywhoosh/junction_vision.py, same thresholds).
 */
object Junctions {
    /**
     * Fractions of the MyWhoosh view searched for the tiles (measured at 1920 × 1080 on a computer). The
     * tiles rise with whatever MyWhoosh opens below them, such as the elevation profile.
     */
    val BAND = floatArrayOf(.22f, .50f, .78f, .87f)

    /** An arrow on its tile; [chosen] when the tile shows the way the rider will take. */
    data class Arrow(val x: Double, val y: Double, val direction: String, val chosen: Boolean = false)

    /** The band's rectangle in a view of this size: left, top, width, height. */
    fun band(width: Int, height: Int): IntArray {
        val (x0, y0, x1, y1) = BAND.toList()
        return intArrayOf((width * x0).toInt(), (height * y0).toInt(), max(1, (width * (x1 - x0)).toInt()), max(1, (height * (y1 - y0)).toInt()))
    }

    private fun whiteMask(p: Pixels, step: Int) = Array((p.height + step - 1) / step) { gy ->
        BooleanArray((p.width + step - 1) / step) { gx ->
            val x = gx * step
            val y = gy * step
            val r = p.r(x, y); val g = p.g(x, y); val b = p.b(x, y)
            r >= 225 && g >= 225 && b >= 225 && max(r, max(g, b)) - min(r, min(g, b)) <= 30
        }
    }

    /** Straight, left or right, from where the arrow's stem sits in its lower half. */
    internal fun classify(cells: List<Pair<Int, Int>>): String? {
        val left = cells.minOf { it.first }
        val right = cells.maxOf { it.first }
        val top = cells.minOf { it.second }
        val bottom = cells.maxOf { it.second }
        val width = right - left + 1
        val middle = (top + bottom) / 2.0
        val lower = cells.filter { it.second > middle }.map { it.first }
        val upper = cells.filter { it.second < middle }.map { it.first }
        if (lower.isEmpty() || upper.isEmpty()) return null
        // Arrows have a wide head over a narrow stem; digits and letters do not.
        if (lower.max() - lower.min() + 1 > .85 * (upper.max() - upper.min() + 1)) return null
        val offset = (lower.average() - (left + right) / 2.0) / width
        if (abs(offset) < .12) return "straight"
        // A left-turn arrow (↰) points left from a stem on the right, and the reverse.
        return if (offset > 0) "left" else "right"
    }

    /**
     * The (r, g, b) of the flat tile an arrow sits on, or null when the margin around it is uneven or white,
     * which is no tile.
     */
    private fun tileColour(p: Pixels, step: Int, x0: Int, y0: Int, x1: Int, y1: Int): DoubleArray? {
        val padX = max(2, (x1 - x0) / 3)
        val padY = max(2, (y1 - y0) / 3)
        val values = mutableListOf<Double>()
        val colour = DoubleArray(3)
        var gy = y0 - padY
        while (gy <= y1 + padY) {
            var gx = x0 - padX
            while (gx <= x1 + padX) {
                if (!(gx in x0 - 1..x1 + 1 && gy in y0 - 1..y1 + 1)) {
                    val x = gx * step
                    val y = gy * step
                    if (x !in 0 until p.width || y !in 0 until p.height) return null
                    values += p.luma(x, y)
                    colour[0] += p.r(x, y); colour[1] += p.g(x, y); colour[2] += p.b(x, y)
                }
                gx += 2
            }
            gy += 2
        }
        if (values.isEmpty()) return null
        val mean = values.average()
        val spread = sqrt(values.sumOf { (it - mean) * (it - mean) } / values.size)
        if (spread >= 28 || mean >= 200) return null
        return DoubleArray(3) { colour[it] / values.size }
    }

    /** The way the rider will take has a blue-violet tile (about #6A52D6), the others grey. */
    internal fun isChosen(colour: DoubleArray): Boolean {
        val (r, g, b) = colour.toList()
        return b >= 140 && b - max(r, g) >= 60
    }

    /** The arrows in a picture of the band, left to right, in the band's pixels. */
    fun findArrows(p: Pixels, viewHeight: Int): List<Arrow> {
        val step = if (viewHeight >= 900) 2 else 1
        val grid = whiteMask(p, step)
        val smallest = viewHeight * .025 / step
        val largest = viewHeight * .15 / step
        val arrows = mutableListOf<Arrow>()
        for (cells in components(grid)) {
            val minX = cells.minOf { it.first }; val maxX = cells.maxOf { it.first }
            val minY = cells.minOf { it.second }; val maxY = cells.maxOf { it.second }
            val w = maxX - minX + 1
            val h = maxY - minY + 1
            if (max(w, h) < smallest || max(w, h) > largest || min(w, h) < smallest * .35) continue
            val fill = cells.size.toDouble() / (w * h)
            if (fill < .1 || fill > .4) continue
            val colour = tileColour(p, step, minX, minY, maxX, maxY) ?: continue
            val direction = classify(cells) ?: continue
            arrows += Arrow((minX + maxX + 1) / 2.0 * step, (minY + maxY + 1) / 2.0 * step, direction, isChosen(colour))
        }
        return arrows.sortedWith(compareBy({ it.x }, { it.y }))
    }

    /** The junction tiles in a whole view, left to right, in the view's pixels. */
    fun read(view: Pixels): List<Arrow> {
        val (x, y, w, h) = band(view.width, view.height).toList()
        return findArrows(view.crop(x, y, w, h), view.height).map { it.copy(x = x + it.x, y = y + it.y) }
    }

    /**
     * The tile to touch for a choice (left, straight, right, or next: the way after the chosen one, round
     * again from the left), or the reason there is none.
     */
    fun pick(choice: String, tiles: List<Arrow>): Arrow {
        if (tiles.isEmpty()) throw IllegalStateException("No junction buttons on screen")
        if (choice == "next") {
            if (tiles.size < 2) throw IllegalStateException("No junction buttons on screen")
            val chosen = tiles.indexOfFirst { it.chosen }
            return if (chosen >= 0) tiles[(chosen + 1) % tiles.size] else tiles[0]
        }
        return tiles.firstOrNull { it.direction == choice } ?: throw IllegalStateException(mapOf(
            "left" to "No left turn at this junction", "straight" to "No straight option at this junction",
            "right" to "No right turn at this junction")[choice] ?: "No junction buttons on screen")
    }

    /** Where to touch for a choice in a whole view, or the reason there is none. */
    fun locate(view: Pixels, choice: String): Pair<Int, Int> {
        val tile = pick(choice, read(view))
        return tile.x.toInt() to tile.y.toInt()
    }
}

/**
 * MyWhoosh's ERG intensity bar: two solid purple buttons, − on the left and + on the right, around a dark
 * bar (swift_click/mywhoosh/intensity_vision.py, same thresholds).
 */
object Intensity {
    private const val R0 = 0x44
    private const val G0 = 0x38
    private const val B0 = 0x62
    private const val TOLERANCE = 22

    private fun purpleMask(p: Pixels, step: Int) = Array((p.height + step - 1) / step) { gy ->
        BooleanArray((p.width + step - 1) / step) { gx ->
            val x = gx * step
            val y = gy * step
            val r = p.r(x, y); val g = p.g(x, y); val b = p.b(x, y)
            abs(r - R0) <= TOLERANCE && abs(g - G0) <= TOLERANCE && abs(b - B0) <= TOLERANCE && b > r && r > g
        }
    }

    /** "minus", "plus" or null from the white sign inside a button. */
    private fun glyph(p: Pixels, x0: Int, y0: Int, x1: Int, y1: Int): String? {
        var minX = Int.MAX_VALUE; var maxX = -1; var minY = Int.MAX_VALUE; var maxY = -1; var count = 0
        // Skip the button's edge: a bright scene behind the see-through bar can touch it.
        val mx = (x1 - x0) / 8
        val my = (y1 - y0) / 8
        for (y in max(0, y0 + my) until min(p.height, y1 - my)) for (x in max(0, x0 + mx) until min(p.width, x1 - mx)) {
            // Softer than white: in a small window the thin strokes blend with the button.
            if (p.b(x, y) >= 160 && p.g(x, y) >= 160 && p.r(x, y) >= 160) {
                count++
                minX = min(minX, x); maxX = max(maxX, x); minY = min(minY, y); maxY = max(maxY, y)
            }
        }
        if (count < 3) return null
        val w = maxX - minX + 1
        val h = maxY - minY + 1
        // The sign sits in the middle of the button and is much smaller than it.
        if (w > .8 * (x1 - x0) || h > .8 * (y1 - y0)) return null
        if (h <= .45 * w) return "minus"
        if (h.toDouble() / w in .6..1.6) return "plus"
        return null
    }

    /** The bar between both buttons is dark (sampled below its white label). */
    private fun darkBetween(p: Pixels, y: Int, x0: Int, x1: Int): Boolean {
        if (x1 - x0 < 4) return false
        val stride = max(1, (x1 - x0) / 40)
        var total = 0
        var dark = 0
        var x = x0
        while (x < x1) {
            total++
            if (p.luma(x, y) < 80) dark++
            x += stride
        }
        return dark >= .6 * total
    }

    /** {"down": (x, y), "up": (x, y)} in the picture's pixels, or empty when the bar is not there. */
    fun findButtons(p: Pixels, viewHeight: Int): Map<String, Pair<Int, Int>> {
        val step = max(1, viewHeight / 360)
        val grid = purpleMask(p, step)
        val smallest = viewHeight * .02 / step
        val largest = viewHeight * .16 / step
        data class Square(val x0: Int, val y0: Int, val x1: Int, val y1: Int, val sign: String?)
        val squares = mutableListOf<Square>()
        for (cells in components(grid)) {
            val minX = cells.minOf { it.first }; val maxX = cells.maxOf { it.first }
            val minY = cells.minOf { it.second }; val maxY = cells.maxOf { it.second }
            val w = maxX - minX + 1
            val h = maxY - minY + 1
            if (w < smallest || w > largest || h < smallest || h > largest || w.toDouble() / h !in .6..4.0) continue
            if (cells.size.toDouble() / (w * h) < .6) continue
            val x0 = minX * step; val y0 = minY * step; val x1 = (maxX + 1) * step; val y1 = (maxY + 1) * step
            if (w.toDouble() / h <= 1.6) {
                squares += Square(x0, y0, x1, y1, glyph(p, x0, y0, x1, y1))
                continue
            }
            // The bar is see-through: over some scenes its end takes the buttons' purple and joins a
            // button into one wide shape. Try the square at each end of it.
            val side = y1 - y0
            squares += Square(x0, y0, x0 + side, y1, glyph(p, x0, y0, x0 + side, y1))
            squares += Square(x1 - side, y0, x1, y1, glyph(p, x1 - side, y0, x1, y1))
        }
        var best: Pair<Int, Map<String, Pair<Int, Int>>>? = null
        for (l in squares) {
            if (l.sign != "minus") continue
            val size = l.x1 - l.x0
            for (r in squares) {
                if (r.sign != "plus") continue
                if (abs((l.y0 + l.y1) - (r.y0 + r.y1)) / 2.0 > .3 * size || abs((r.x1 - r.x0) - size) > .4 * size) continue
                if (r.x0 - l.x1 !in 3 * size..16 * size) continue
                if (!darkBetween(p, l.y0 + (l.y1 - l.y0) * 17 / 20, l.x1 + size / 4, r.x0 - size / 4)) continue
                val pair = mapOf("down" to ((l.x0 + l.x1) / 2 to (l.y0 + l.y1) / 2), "up" to ((r.x0 + r.x1) / 2 to (r.y0 + r.y1) / 2))
                // Prefer the widest valid pair: the real bar spans its whole label.
                if (best == null || r.x0 - l.x1 > best.first) best = (r.x0 - l.x1) to pair
            }
        }
        return best?.second ?: emptyMap()
    }

    fun locate(view: Pixels, direction: String): Pair<Int, Int> {
        val buttons = findButtons(view, view.height)
        if (buttons.isEmpty()) throw IllegalStateException("No intensity control on screen")
        return buttons.getValue(direction)
    }
}
