package org.swiftclick.core

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.swiftclick.core.Etube.PCE_COMMAND

/** Vectors from tests/test_etube.py. */
class EtubeTest {
    private fun ByteArray.hexString() = joinToString("") { "%02x".format(it) }

    @Test fun aesPublishedVectors() {
        assertEquals("69c4e0d86a7b0430d8cdb78070b4c55a",
            Etube.aes128(ByteArray(16) { it.toByte() }, hex("00112233445566778899aabbccddeeff")).hexString())
        assertEquals("3ad77bb40d7a3660a89ecaf32466ef97",
            Etube.aes128(hex("2b7e151628aed2a6abf7158809cf4f3c"), hex("6bc1bee22e409f96e93d7e117393172a")).hexString())
        assertThrows(IllegalArgumentException::class.java) { Etube.aes128(ByteArray(15), ByteArray(16)) }
    }

    private val nonce = hex("0f1e2d3c4b5a69788796a5b4c3d2e1f0")

    @Test fun loginUsesThePasskeyThenTheAppKey() {
        val (first, second) = Etube.loginFrames(nonce, "000000")
        assertEquals(1, first[0].toInt())
        assertEquals(2, second[0].toInt())
        assertArrayEquals(Etube.aes128(Etube.PASSKEY_KEY_PREFIX + "000000".toByteArray(), nonce), first.copyOfRange(1, 17))
        assertArrayEquals(Etube.aes128(Etube.APP_KEY, nonce), second.copyOfRange(1, 17))
        val (otherFirst, otherSecond) = Etube.loginFrames(nonce, "123456")
        assertFalse(first.contentEquals(otherFirst))
        assertArrayEquals(second, otherSecond)
    }

    @Test fun invalidLoginInput() {
        for (passkey in listOf("00000", "0000000", "abcdef", "", null, "１２３４５６")) {
            val error = assertThrows(Etube.LoginError::class.java) { Etube.loginFrames(nonce, passkey) }
            assertTrue(error.wrongPasskey)
        }
        assertThrows(Etube.LoginError::class.java) { Etube.loginFrames(ByteArray(8), "000000") }
    }

    @Test fun loginReplies() {
        assertEquals(1 to true, Etube.loginReply(hex("100101")))
        assertEquals(1 to false, Etube.loginReply(hex("100102")))
        assertEquals(2 to true, Etube.loginReply(hex("100201")))
        for (other in listOf("", "1001", "330101", "100301")) assertNull(Etube.loginReply(hex(other)))
    }

    @Test fun loginAndSessionOpenerAllowed() {
        val (first, second) = Etube.loginFrames(ByteArray(16), "000000")
        assertArrayEquals(first, Etube.guardWrite(Etube.AUTH_CONTROL, first))
        assertArrayEquals(second, Etube.guardWrite(Etube.AUTH_CONTROL, second))
        assertArrayEquals(hex("ff00"), Etube.guardWrite(Etube.FEATURE, hex("ff00")))
        for (write in Etube.SESSION_OPENER + Etube.SESSION_CLOSER) Etube.guardWrite(write.characteristic, write.data)
    }

    @Test fun openerIsETubesWholeConnectSequence() {
        val commands = Etube.SESSION_OPENER.filter { it.characteristic == PCE_COMMAND }.map { it.data.hexString() }
        assertEquals(listOf("000c01", "000353", "0004", "00061f") + List(4) { "008801314159" } +
            listOf("000300", "0004", "0013265c00", "000600"), commands.subList(commands.indexOf("000c01"), commands.size))
        assertEquals(listOf(Etube.Write(PCE_COMMAND, hex("000600"))), Etube.SESSION_CLOSER)
        assertEquals(1.0, Etube.pauseAfter(hex("000353")), 0.0)
        assertEquals(.25, Etube.pauseAfter(hex("008801314159")), 0.0)
        assertEquals(.1, Etube.pauseAfter(hex("0004")), 0.0)
    }

    @Test fun everythingElseRefused() {
        val refused = listOf(
            PCE_COMMAND to "0013412000011105040000", PCE_COMMAND to "00130bf80000", PCE_COMMAND to "0013",
            Etube.SESSION_SWITCH to "02", Etube.FEATURE to "0000", Etube.AUTH_CONTROL to "03" + "00".repeat(16),
            Etube.AUTH_CONTROL to "01" + "00".repeat(15), Etube.shimanoUuid(0x2AF8) to "313233343536",
            Etube.shimanoUuid(0x2AFE) to "0005",
        )
        for ((characteristic, data) in refused) {
            assertThrows(data, Etube.WriteRefused::class.java) { Etube.guardWrite(characteristic, hex(data)) }
        }
        for (characteristic in listOf(PCE_COMMAND, Etube.AUTH_CONTROL, Etube.FEATURE)) {
            assertThrows(Etube.WriteRefused::class.java) { Etube.guardWrite(characteristic, hex("00134120") + ByteArray(13)) }
        }
    }

    private fun frame(side: Int, vararg switches: Int) =
        hex("334118") + byteArrayOf(side.toByte()) + switches.map { it.toByte() }.toByteArray() + hex("01ff")

    @Test fun buttonFramesDecodeEachSwitchState() {
        assertEquals("right" to mapOf("outer" to false, "inner" to false, "hood" to false),
            Etube.decodeButtonFrame(frame(1, 0xE5, 0xE4, 0xE0, 0xE0)))
        assertEquals(true, Etube.decodeButtonFrame(frame(1, 0x05, 0xE4, 0xE0, 0xE0))!!.second["outer"])
        assertEquals("left" to mapOf("outer" to false, "inner" to true, "hood" to false),
            Etube.decodeButtonFrame(frame(0, 0xE2, 0x03, 0xE0, 0xE0)))
        assertEquals(false, Etube.decodeButtonFrame(frame(0, 0xE2, 0x23, 0xE0, 0xE0))!!.second["inner"])
        assertEquals(true, Etube.decodeButtonFrame(frame(1, 0x45, 0xE4, 0x00, 0x00))!!.second["hood"])
        assertEquals(setOf("outer", "inner", "hood"), Etube.decodeButtonFrame(frame(1, 0x45, 0xE4, 0x00, 0x00))!!.second.keys)
        assertFalse("hood" in Etube.decodeButtonFrame(frame(1, 0x45, 0xE4, 0x00, 0xFF))!!.second)
    }

    @Test fun framesFromADuraAceLever() {
        val presses = mapOf("3341180105e4e4f501ff" to ("right" to "outer"), "33411801e504e4f501ff" to ("right" to "inner"),
            "33411801e5e4e41501ff" to ("right" to "hood"), "3341180002e3e5f401ff" to ("left" to "outer"),
            "33411800e203e5f401ff" to ("left" to "inner"), "33411800e2e3e51401ff" to ("left" to "hood"))
        for ((raw, expected) in presses) {
            val (side, states) = Etube.decodeButtonFrame(hex(raw))!!
            assertEquals(raw, expected.first to listOf(expected.second), side to states.filterValues { it }.keys.toList())
        }
        assertEquals(true, Etube.decodeButtonFrame(hex("33411801e5e4e45501ff"))!!.second["hood"])
        assertEquals(false, Etube.decodeButtonFrame(hex("33411801e5e4e43501ff"))!!.second["hood"])
    }

    @Test fun leversOnHigherNumbers() {
        // The presses captured above, from levers the derailleur numbers 2 or more.
        for (number in listOf(2, 3, 7)) {
            assertEquals("right" to mapOf("outer" to true, "inner" to false, "hood" to false),
                Etube.decodeButtonFrame(frame(number, 0x05, 0xE4, 0xE4, 0xF5)))
            assertEquals("left" to mapOf("outer" to false, "inner" to false, "hood" to true),
                Etube.decodeButtonFrame(frame(number, 0xE2, 0xE3, 0xE5, 0x14)))
            // Functions that tell nothing: no guess between left and right.
            assertNull(Etube.decodeButtonFrame(frame(number, 0x01, 0xE1, 0xE0, 0xE0)))
        }
        // 0 and 1 stay left and right whatever the functions.
        assertEquals("left", Etube.decodeButtonFrame(frame(0, 0x05, 0xE4, 0xE4, 0xF5))!!.first)
        assertEquals("right", Etube.decodeButtonFrame(frame(1, 0x02, 0xE3, 0xE5, 0xF4))!!.first)
        val state = Etube.ButtonState()
        assertEquals(setOf("di2_right_outer"), state.feed(frame(2, 0x05, 0xE4, 0xE4, 0xF5)))
        assertEquals(setOf("di2_right_outer", "di2_left_inner"), state.feed(frame(3, 0xE2, 0x03, 0xE5, 0xF4)))
        assertEquals(setOf("di2_left_inner"), state.feed(frame(2, 0x25, 0xE4, 0xE4, 0xF5)))
    }

    @Test fun otherFramesIgnored() {
        for (other in listOf(ByteArray(0), hex("3341"), hex("33412201031100"), hex("250005"),
            frame(2, 0xE0, 0xE0, 0xE0, 0xE0).let { it.copyOf(it.size - 2) }, frame(2, 0, 0, 0, 0))) {
            assertNull(Etube.decodeButtonFrame(other))
        }
    }

    @Test fun stateFollowsBothLevers() {
        val state = Etube.ButtonState()
        assertEquals(setOf("di2_right_outer"), state.feed(frame(1, 0x05, 0xE4, 0xE0, 0xE0)))
        assertEquals(setOf("di2_right_outer", "di2_left_inner"), state.feed(frame(0, 0xE2, 0x03, 0xE0, 0xE0)))
        assertEquals(setOf("di2_left_inner"), state.feed(frame(1, 0x25, 0xE4, 0xE0, 0xE0)))
        assertNull(state.feed(hex("250005")))
        assertEquals(emptySet<String>(), state.feed(frame(0, 0xE2, 0x23, 0xE0, 0xE0)))
        assertTrue(Keys.DI2_BUTTONS.containsAll(state.seen))
        assertTrue("di2_left_hood" in state.seen)
        state.feed(frame(1, 0x05, 0xE4, 0xE0, 0xE0))
        state.reset()
        assertTrue(state.pressed.isEmpty())
    }

    @Test fun dflyFirstFrameIsABaseline() {
        val decoder = Etube.DflyDecoder()
        assertEquals(emptyList<Any>(), decoder.feed(hex("2511f0f0f0")))
        assertEquals(listOf("di2_ch1" to "short"), decoder.feed(hex("2612f0f0f0")))
        assertEquals(listOf("di2_ch3" to "short"), Etube.DflyDecoder().feed(hex("20f0f011f0")))
    }

    @Test fun dflyEventsAndRepeats() {
        val decoder = Etube.DflyDecoder()
        decoder.feed(hex("21f0f0f0f0"))
        assertEquals(listOf("di2_ch2" to "long"), decoder.feed(hex("22f021f0f0")))
        assertEquals(emptyList<Any>(), decoder.feed(hex("22f022f0f0")))
        assertEquals(listOf("di2_ch2" to "long"), decoder.feed(hex("23f022f0f0")))
        assertEquals(listOf("di2_ch2" to "release"), decoder.feed(hex("24f000f0f0")))
        assertEquals(listOf("di2_ch4" to "double"), decoder.feed(hex("25f000f041")))
        assertEquals(emptyList<Any>(), decoder.feed(hex("26f000f041")))
    }

    @Test fun dflyOtherTypesAndShortFramesIgnored() {
        val decoder = Etube.DflyDecoder()
        assertEquals(emptyList<Any>(), decoder.feed(hex("1103")))
        assertEquals(emptyList<Any>(), decoder.feed(hex("2011f0f0")))
        assertEquals(emptyList<Any>(), decoder.feed(hex("1011f0f0f0")))
    }

    @Test fun passkeyCheck() {
        assertTrue(Etube.validPasskey("123456"))
        assertNotEquals(true, Etube.validPasskey("12345a"))
    }
}
