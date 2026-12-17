package org.swiftclick.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

fun hex(text: String) = Etube.hex(text)

/** Vectors from tests/test_controller.py. */
class ClickProtocolTest {
    @Test fun leftPodMasksAreNotRightButtons() {
        for (payload in listOf("23 08 fd ff ff ff 0f", "23 08 fb ff ff ff 0f", "23 08 f7 ff ff ff 0f",
            "23 08 fe ff ff ff 0f", "23 08 ff fd ff ff 0f", "23 08 ff ff ff ff 0f")) {
            assertEquals(emptySet<String>(), ClickProtocol.decodeButtons(hex(payload)))
        }
    }

    @Test fun truncatedPacketIsRejected() {
        assertThrows(IllegalArgumentException::class.java) { ClickProtocol.decodeButtons(hex("23 08 ff")) }
        assertNull(ClickProtocol.decodeButtons(hex("19 10 64")))
    }

    @Test fun rightControllerVarintMasks() {
        for ((bit, key) in listOf(4 to "a", 5 to "b", 6 to "y", 7 to "z", 12 to "plus")) {
            var value = 0xffffffffL xor (1L shl bit)
            val packet = mutableListOf<Byte>(0x23, 0x08)
            while (value > 127) {
                packet += ((value and 127) or 128).toByte()
                value = value shr 7
            }
            packet += value.toByte()
            assertEquals(setOf(key), ClickProtocol.decodeButtons(packet.toByteArray(), "click_v2_right"))
        }
    }

    @Test fun clickV1ExplicitStates() {
        for ((payload, expected) in listOf("37 08 01 10 01" to setOf(), "37 08 00 10 01" to setOf("plus"),
            "37 08 01 10 00" to setOf("minus"), "37 08 00 10 00" to setOf("plus", "minus"))) {
            assertEquals(expected, ClickProtocol.decodeButtons(hex(payload), "click_v1"))
        }
    }

    @Test fun clickV1OmittedFieldKeepsProtobufDefaultOn() {
        assertEquals(setOf("plus"), ClickProtocol.decodeButtons(hex("37 10 01"), "click_v1"))
        assertEquals(setOf("minus"), ClickProtocol.decodeButtons(hex("37 08 01"), "click_v1"))
    }

    @Test fun v1PacketsIgnoredForClickV2() {
        assertNull(ClickProtocol.decodeButtons(hex("37 08 01 10 01"), "click_v2_right"))
        assertNull(ClickProtocol.decodeButtons(hex("19 10 64"), "click_v1"))
        assertThrows(IllegalArgumentException::class.java) { ClickProtocol.decodeButtons(hex("37 08"), "click_v1") }
    }

    @Test fun manufacturerDataGivesTheModel() {
        assertEquals("click_v1", ClickProtocol.model(byteArrayOf(0x09, 1)))
        assertEquals("click_v2_right", ClickProtocol.model(byteArrayOf(0x0A, 1)))
        assertNull(ClickProtocol.model(byteArrayOf(0x0B, 1)))
        assertNull(ClickProtocol.model(byteArrayOf(0x07, 1)))
        assertEquals(true, ClickProtocol.isLeftPod(byteArrayOf(0x0B)))
    }

    @Test fun everyKeyStartsEmpty() {
        assertEquals(setOf("a", "b", "y", "z", "plus", "minus") + Keys.DI2, ButtonMap.empty().buttons.keys)
        assertEquals(10, Keys.DI2.size)
    }
}
