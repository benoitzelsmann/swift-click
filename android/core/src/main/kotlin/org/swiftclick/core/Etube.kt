package org.swiftclick.core

import javax.crypto.Cipher
import javax.crypto.spec.SecretKeySpec

/**
 * Shimano Di2 Bluetooth LE protocol: E-TUBE login, button mode and D-Fly channels, as
 * swift_click/ble/etube.py (see its notes for the sources and bike tests).
 *
 * Nothing here ever writes a setting: every write goes through [guardWrite], which accepts only
 * the login and E-TUBE's own session opener.
 */
object Etube {
    const val SHIMANO_COMPANY = 0x044A
    private const val UUID_BASE = "-5348-494d-414e-4f5f424c4500"
    fun shimanoUuid(short: Int) = "0000%04x$UUID_BASE".format(short)

    val DFLY_SERVICE = shimanoUuid(0x18EF)
    val DFLY_SWITCH = shimanoUuid(0x2AC2)
    val ETUBE_SERVICE = shimanoUuid(0x18FF)
    val AUTH_CONTROL = shimanoUuid(0x2AF3)
    val AUTH_NONCE = shimanoUuid(0x2AF4)
    val SESSION_SWITCH = shimanoUuid(0x2AF5)
    val PCE_RESPONSE = shimanoUuid(0x2AF9)
    val PCE_COMMAND = shimanoUuid(0x2AFA)
    val BOOT_RESPONSE = shimanoUuid(0x2AFB)
    val SETTINGS_READ = shimanoUuid(0x2AFE)
    val FREE_RESPONSE = shimanoUuid(0x2AFD)
    val FEATURE = shimanoUuid(0x2AFF)
    val RESPONSES = listOf(PCE_RESPONSE, BOOT_RESPONSE, FREE_RESPONSE)
    const val FIRMWARE_CHAR = "00002a26-0000-1000-8000-00805f9b34fb"
    const val BATTERY_CHAR = "00002a19-0000-1000-8000-00805f9b34fb"
    const val DEFAULT_PASSKEY = "000000"

    fun hex(text: String): ByteArray = text.replace(" ", "").chunked(2).map { it.toInt(16).toByte() }.toByteArray()

    /** Login keys of the E-TUBE service: the first is completed by the six passkey digits. */
    val PASSKEY_KEY_PREFIX = hex("00011147a53fa2795248")
    val APP_KEY = hex("0002d39ca426c694e30bc922e87bb58d")

    data class Write(val characteristic: String, val data: ByteArray) {
        override fun equals(other: Any?) = other is Write && characteristic == other.characteristic && data.contentEquals(other.data)
        override fun hashCode() = characteristic.hashCode() * 31 + data.contentHashCode()
    }

    private fun pce(text: String) = Write(PCE_COMMAND, hex(text))
    private fun settings(text: String) = Write(SETTINGS_READ, hex(text))

    /** FEATURE ff 00 enters command mode; the response characteristics are subscribed right after it. */
    val COMMAND_MODE = Write(FEATURE, hex("ff00"))

    /**
     * Everything E-TUBE PROJECT sends by itself on connecting (RD-R8150 HCI logs, 2026-12-16).
     * Do not trim it: cut after 00 0c 01, the derailleur kept refusing to shift afterwards.
     */
    val SESSION_OPENER: List<Write> = listOf(
        pce("0005"), pce("0013011c00"), Write(SESSION_SWITCH, hex("01")), Write(SESSION_SWITCH, hex("00")),
        pce("0013012c00"), pce("000300"), pce("0004"), pce("000d00"), pce("000600"),
        settings("00011c00"), settings("00011400"), pce("000525"), settings("0002140d"), settings("00021413"),
        settings("0002240d"), settings("00012c00"), settings("0032b400"),
        // Switch reports on: without it the Di2 sends no 33 41 18 frame at all.
        pce("000c01"), pce("000353"), pce("0004"), pce("00061f"),
    ) + List(4) { pce("008801314159") } + listOf(pce("000300"), pce("0004"), pce("0013265c00"), pce("000600"))

    /** E-TUBE PROJECT's last command before it leaves. */
    val SESSION_CLOSER = listOf(pce("000600"))
    private val ALLOWED_WRITES = (listOf(COMMAND_MODE) + SESSION_OPENER + SESSION_CLOSER).toSet()
    /** A lever's switch assignment is written with this prefix: never sent, whatever happens. */
    val SWITCH_SETTING_PREFIX = hex("00134120")

    /** Switch bytes in a button frame; the third byte (satellite switches) is not used. */
    val SWITCHES = listOf("outer", "inner", null, "hood")
    val BUTTON_FRAME = hex("334118")
    /** The functions of a lever's two paddles (low five bits of their switch bytes). */
    private val PADDLE_FUNCTIONS = mapOf(setOf(2, 3) to "left", setOf(4, 5) to "right")
    private const val SWITCH_IDLE = 0xE0
    private const val SWITCH_RELEASED = 0x20
    private const val SWITCH_ABSENT = 0xFF
    val DFLY_EVENTS = mapOf(0x1 to "short", 0x2 to "long", 0x4 to "double", 0x0 to "release")

    class WriteRefused(message: String) : IllegalArgumentException(message)
    class LoginError(message: String, val wrongPasskey: Boolean = false, val refused: Boolean = false) :
        RuntimeException(message)

    fun aes128(key: ByteArray, block: ByteArray): ByteArray {
        require(key.size == 16 && block.size == 16) { "AES-128 needs a 16-byte key and block" }
        return Cipher.getInstance("AES/ECB/NoPadding").run {
            init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"))
            doFinal(block)
        }
    }

    fun validPasskey(passkey: String?) = passkey != null && passkey.length == 6 && passkey.all { it in '0'..'9' }

    /** The two writes to AUTH_CONTROL for this session's nonce. */
    fun loginFrames(nonce: ByteArray, passkey: String?): Pair<ByteArray, ByteArray> {
        if (nonce.size != 16) throw LoginError("The Di2 sent an unexpected login challenge")
        if (!validPasskey(passkey)) throw LoginError("The Di2 passkey has six digits", wrongPasskey = true)
        val first = byteArrayOf(1) + aes128(PASSKEY_KEY_PREFIX + passkey!!.toByteArray(Charsets.US_ASCII), nonce)
        val second = byteArrayOf(2) + aes128(APP_KEY, nonce)
        return first to second
    }

    /** (step, accepted) for a 10 0s 0r indication, or null for anything else. */
    fun loginReply(frame: ByteArray): Pair<Int, Boolean>? {
        if (frame.size < 3 || frame[0] != 0x10.toByte() || frame[1].toInt() !in 1..2) return null
        return frame[1].toInt() to (frame[2] == 1.toByte())
    }

    /** Seconds E-TUBE PROJECT leaves after an opener command before the next one. */
    fun pauseAfter(data: ByteArray): Double = when {
        data.size >= 2 && data[0] == 0.toByte() && data[1] == 0x03.toByte() -> 1.0
        data.size >= 2 && data[0] == 0.toByte() && data[1] == 0x88.toByte() -> .25
        else -> .1
    }

    private fun ByteArray.startsWith(prefix: ByteArray) =
        size >= prefix.size && prefix.indices.all { this[it] == prefix[it] }

    /** Throws [WriteRefused] unless this exact write is part of the login or E-TUBE's opener. */
    fun guardWrite(characteristic: String, data: ByteArray): ByteArray {
        if (data.startsWith(SWITCH_SETTING_PREFIX)) throw WriteRefused("Switch settings are never written to the Di2")
        if (characteristic == AUTH_CONTROL && data.size == 17 && data[0].toInt() in 1..2) return data
        if (Write(characteristic, data) !in ALLOWED_WRITES) {
            throw WriteRefused("Write refused on ${characteristic.substring(4, 8)}: ${data.joinToString(" ") { "%02x".format(it) }}")
        }
        return data
    }

    /**
     * (side, switch → pressed) for a 33 41 18 frame on PCE_RESPONSE, else null. The top three bits
     * of a switch byte are its state: E0 idle, 20 released, FF absent, anything else pressed.
     */
    fun decodeButtonFrame(frame: ByteArray): Pair<String, Map<String, Boolean>>? {
        if (frame.size < 4 + SWITCHES.size || !frame.startsWith(BUTTON_FRAME)) return null
        val side = leverSide(frame) ?: return null
        val states = linkedMapOf<String, Boolean>()
        SWITCHES.forEachIndexed { index, switch ->
            val value = frame[4 + index].toInt() and 0xFF
            if (switch == null || value == SWITCH_ABSENT) return@forEachIndexed
            val state = value and 0xE0
            states[switch] = state != SWITCH_IDLE && state != SWITCH_RELEASED
        }
        return side to states
    }

    /**
     * The lever of a button frame, else null. The derailleur can number a lever 2 or more: its paddles
     * then tell the side, as long as they keep Shimano's usual functions.
     */
    private fun leverSide(frame: ByteArray): String? =
        Keys.DI2_SIDES.getOrNull(frame[3].toInt() and 0xFF)
            ?: PADDLE_FUNCTIONS[setOf(frame[4].toInt() and 0x1F, frame[5].toInt() and 0x1F)]

    /** Pressed Di2 keys across both levers, updated one button frame at a time. */
    class ButtonState {
        val pressed = mutableSetOf<String>()
        val seen = mutableSetOf<String>()

        fun feed(frame: ByteArray): Set<String>? {
            val (side, states) = decodeButtonFrame(frame) ?: return null
            for ((switch, down) in states) {
                val key = "di2_${side}_$switch"
                seen += key
                if (down) pressed += key else pressed -= key
            }
            return pressed.toSet()
        }

        fun reset() = pressed.clear()
    }

    /**
     * Channel events from 0x2AC2 indications. Byte 0: type (2 = switch) and sequence. Bytes 1-4:
     * channels 1-4, event in the high nibble. An unchanged channel byte is not a new event, and a
     * repeated sequence number is a repeated frame.
     */
    class DflyDecoder {
        private var previous: ByteArray? = null
        private var sequence: Int? = null

        fun reset() {
            previous = null
            sequence = null
        }

        fun feed(frame: ByteArray): List<Pair<String, String>> {
            if (frame.size < 5 || (frame[0].toInt() and 0xFF) shr 4 != 2) return emptyList()
            val sequence = frame[0].toInt() and 0x0F
            if (sequence == this.sequence) return emptyList()
            val channels = frame.copyOfRange(1, 5)
            // The first frame of a link is a baseline unless it is the very first event (sequence 0).
            val before = previous ?: if (sequence == 0) ByteArray(4) { 0xF0.toByte() } else channels
            previous = channels
            this.sequence = sequence
            return channels.indices.mapNotNull { i ->
                val event = DFLY_EVENTS[(channels[i].toInt() and 0xFF) shr 4]
                if (channels[i] != before[i] && event != null) Keys.DI2_CHANNELS[i] to event else null
            }
        }
    }
}
