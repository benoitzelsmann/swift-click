package org.swiftclick.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.awt.Image
import java.awt.image.BufferedImage
import javax.imageio.ImageIO
import kotlin.math.abs
import kotlin.math.roundToInt

/** The desktop's vectors (tests/test_junctions.py, tests/test_intensity.py) on the same real MyWhoosh pictures. */
class MyWhooshVisionTest {
    private fun image(name: String): BufferedImage = ImageIO.read(javaClass.getResource("/$name")!!)
    private fun pixels(image: BufferedImage) =
        Pixels(image.getRGB(0, 0, image.width, image.height, null, 0, image.width), image.width, image.height)

    private fun mirrored(image: BufferedImage): BufferedImage {
        val out = BufferedImage(image.width, image.height, BufferedImage.TYPE_INT_ARGB)
        for (y in 0 until image.height) for (x in 0 until image.width) out.setRGB(image.width - 1 - x, y, image.getRGB(x, y))
        return out
    }

    private fun scaled(image: BufferedImage, scale: Double): BufferedImage {
        val w = (image.width * scale).roundToInt()
        val h = (image.height * scale).roundToInt()
        val out = BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB)
        out.createGraphics().apply { drawImage(image.getScaledInstance(w, h, Image.SCALE_SMOOTH), 0, 0, null); dispose() }
        return out
    }

    private fun filled(w: Int, h: Int, argb: Int) = BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB).also { image ->
        val g = image.createGraphics()
        g.color = java.awt.Color(argb, true)
        g.fillRect(0, 0, w, h)
        g.dispose()
    }

    private val junctionView = 1077

    @Test fun readsTwoJunctionButtonsAndTheirDirections() {
        val found = Junctions.findArrows(pixels(image("junction-two.png")), junctionView)
        assertEquals(listOf("left", "straight"), found.map { it.direction })
        assertTrue(found[0].x < found[1].x)
    }

    @Test fun mirroredJunctionReadsStraightThenRight() {
        val found = Junctions.findArrows(pixels(mirrored(image("junction-two.png"))), junctionView)
        assertEquals(listOf("straight", "right"), found.map { it.direction })
    }

    @Test fun largerArrowsAreRead() {
        val band = image("junction-two.png")
        for (scale in listOf(1.5, 2.0, 2.5)) {
            val big = scaled(band, scale)
            val left = (520 * scale).roundToInt() - band.width / 2
            val top = (139 * scale).roundToInt() - band.height / 2
            val cut = big.getSubimage(left, top, band.width, band.height)
            val copy = BufferedImage(band.width, band.height, BufferedImage.TYPE_INT_ARGB).also { it.createGraphics().drawImage(cut, 0, 0, null) }
            assertEquals("$scale", listOf("left", "straight"), Junctions.findArrows(pixels(copy), junctionView).map { it.direction })
        }
    }

    @Test fun tilesRaisedByTheElevationProfileAreRead() {
        // Band cut from a rider's 1920 × 1080 capture: elevation profile open, right turn chosen.
        val found = Junctions.findArrows(pixels(image("junction-raised.png")), 1080)
        assertEquals(listOf("left", "right"), found.map { it.direction })
    }

    @Test fun readsWhichTileIsChosen() {
        assertEquals(listOf("left" to true, "straight" to false),
            Junctions.findArrows(pixels(image("junction-two.png")), junctionView).map { it.direction to it.chosen })
        assertEquals(listOf("left" to false, "right" to true),
            Junctions.findArrows(pixels(image("junction-raised.png")), 1080).map { it.direction to it.chosen })
    }

    @Test fun nextGoesRoundFromTheChosenTile() {
        fun tiles(vararg chosen: Boolean) = listOf("left", "straight", "right").take(chosen.size)
            .mapIndexed { i, d -> Junctions.Arrow(100.0 * (i + 1), 50.0, d, chosen[i]) }
        assertEquals("straight", Junctions.pick("next", tiles(true, false, false)).direction)
        assertEquals("left", Junctions.pick("next", tiles(false, false, true)).direction)
        assertEquals("left", Junctions.pick("next", tiles(false, false)).direction)
        assertEquals("No junction buttons on screen", runCatching { Junctions.pick("next", tiles(true)) }.exceptionOrNull()?.message)
        assertEquals("No straight option at this junction",
            runCatching { Junctions.pick("straight", tiles(true, false).filter { it.direction == "left" }) }.exceptionOrNull()?.message)
    }

    @Test fun bandCoversRaisedAndUsualTiles() {
        val (_, top, _, height) = Junctions.band(1920, 1080).toList()
        assertTrue(top <= 669 - 40)
        assertTrue(top + height >= 830 + 40)
    }

    @Test fun anEmptyRoadHasNoJunctionButtons() {
        val band = image("junction-two.png")
        assertEquals(emptyList<Junctions.Arrow>(), Junctions.findArrows(pixels(filled(band.width, band.height, 0xFF5A6470.toInt())), junctionView))
    }

    private fun viewWithBar(x: Int, y: Int, scale: Double = 1.0): BufferedImage {
        var bar = image("intensity-bar.png")
        if (scale != 1.0) bar = scaled(bar, scale)
        val view = filled(1920, 1080, 0xFF5A6470.toInt())
        view.createGraphics().apply {
            drawImage(image("junction-two.png"), 200, 300, null)
            drawImage(bar, x, y, null)
            dispose()
        }
        return view
    }

    @Test fun plusJoinedToTheBarOverABrightSkyIsFound() {
        // Cut from a rider's 1920 × 1080 capture: the see-through bar takes the buttons' purple over the
        // sky, joins the + into one wide shape, and the sky touches its edge.
        val found = Intensity.findButtons(pixels(image("intensity-bright-sky.png")), 1080)
        assertTrue(abs(found.getValue("down").first - 43) <= 4)
        assertTrue(abs(found.getValue("up").first - 403) <= 4)
        assertTrue(abs(found.getValue("up").second - 149) <= 4)
    }

    @Test fun readsMinusOnTheLeftAndPlusOnTheRight() {
        val found = Intensity.findButtons(pixels(image("intensity-bar.png")), 1080)
        assertEquals(setOf("down", "up"), found.keys)
        assertTrue(found.getValue("down").first < 60)
        assertTrue(found.getValue("up").first > 380)
        assertTrue(abs(found.getValue("down").second - found.getValue("up").second) <= 2)
    }

    @Test fun findsTheBarWhereverItSits() {
        for ((x, y) in listOf(1450 to 880, 60 to 120, 740 to 1000)) {
            val found = Intensity.findButtons(pixels(viewWithBar(x, y)), 1080)
            assertTrue(abs(found.getValue("down").first - (x + 37)) <= 4)
            assertTrue(abs(found.getValue("up").first - (x + 399)) <= 4)
            assertTrue(abs(found.getValue("up").second - (y + 33)) <= 4)
        }
    }

    @Test fun findsTheBarAtAnyScale() {
        for (scale in listOf(1.25, 1.5, 2.0, 2.5, 3.0)) {
            val found = Intensity.findButtons(pixels(viewWithBar(100, 700, scale)), 1080)
            assertEquals("$scale", setOf("down", "up"), found.keys)
            assertTrue(abs(found.getValue("down").first - (100 + 37 * scale)) <= 4 * scale)
            assertTrue(abs(found.getValue("up").first - (100 + 399 * scale)) <= 4 * scale)
        }
    }

    @Test fun findsTheBarInASmallWindow() {
        // The thin strokes of the signs lose their full white there.
        for (height in listOf(720, 768)) for ((x, y) in listOf(1400 to 500, 1407 to 505, 1413 to 561, 1450 to 560)) {
            val scale = height / 1080.0
            val found = Intensity.findButtons(pixels(scaled(viewWithBar(x, y), scale)), height)
            assertEquals("$height $x $y", setOf("down", "up"), found.keys)
            assertTrue(abs(found.getValue("down").first - (x + 37) * scale) <= 4)
            assertTrue(abs(found.getValue("up").first - (x + 399) * scale) <= 4)
        }
    }

    @Test fun noBarNoButtons() {
        assertEquals(emptyMap<String, Any>(), Intensity.findButtons(pixels(image("junction-two.png")), 1080))
        assertEquals(emptyMap<String, Any>(), Intensity.findButtons(pixels(filled(1920, 1080, 0xFF443862.toInt())), 1080))
        assertEquals(emptyMap<String, Any>(), Intensity.findButtons(pixels(mirrored(image("intensity-bar.png"))), 1080))
    }

    @Test fun locatingAJunctionInAWholeView() {
        val view = filled(1917, 1077, 0xFF5A6470.toInt())
        val (x, y, _, _) = Junctions.band(view.width, view.height).toList()
        view.createGraphics().apply { drawImage(image("junction-two.png"), x, y, null); dispose() }
        val (tx, ty) = Junctions.locate(pixels(view), "straight")
        assertTrue(tx > x && ty > y)
        val error = runCatching { Junctions.locate(pixels(view), "right") }.exceptionOrNull()
        assertEquals("No right turn at this junction", error?.message)
    }
}
