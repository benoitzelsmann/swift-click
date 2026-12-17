package org.swiftclick.core

/**
 * Zwift Click V2 (right pod) and Click V1 button notifications, as in swift_click/ble/controller.py.
 *
 * V2 right: 0x23 then protobuf field 1, an active-low button map. V1: 0x37 then
 * ClickKeyPadStatus, field 1 plus and field 2 minus, 0 (ON) pressed; an omitted field
 * keeps the protobuf default ON. The left Click V2 pod (0x0B) is never supported.
 */
object ClickProtocol {
    const val SERVICE_PREFIX = "0000000"
    const val UUID_SUFFIX = "-19ca-4651-86e5-fa29dcdd09d1"
    const val WRITE_CHAR = "00000003$UUID_SUFFIX"
    const val BATTERY_CHAR = "00002a19-0000-1000-8000-00805f9b34fb"
    val RIDE_ON = "RideOn".toByteArray(Charsets.US_ASCII)
    const val ZWIFT_COMPANY = 2378
    const val CLICK_V1 = 0x09
    const val CLICK_V2_RIGHT = 0x0A
    const val CLICK_V2_LEFT = 0x0B
    val SUPPORTED_KINDS = mapOf(CLICK_V2_RIGHT to "click_v2_right", CLICK_V1 to "click_v1")
    const val LEFT_POD_MESSAGE = "Click V2 left side found: it needs Zwift's daily unlock. " +
        "Press a button on the right side instead."

    /** Right Click V2 active-low masks. */
    val MASKS = mapOf("a" to 16L, "b" to 32L, "y" to 64L, "z" to 128L, "plus" to 4096L)

    /** Model for a Zwift manufacturer-data payload, or null (left pod, Play, Ride…). */
    fun model(manufacturerData: ByteArray?): String? =
        manufacturerData?.firstOrNull()?.let { SUPPORTED_KINDS[it.toInt() and 0xFF] }

    fun isLeftPod(manufacturerData: ByteArray?) =
        manufacturerData?.firstOrNull()?.let { (it.toInt() and 0xFF) == CLICK_V2_LEFT } == true

    /** Value and next position of the varint at pos. */
    fun varint(data: ByteArray, start: Int): Pair<Long, Int> {
        var value = 0L
        var pos = start
        var shift = 0
        while (shift < 70) {
            if (pos >= data.size) throw IllegalArgumentException("Truncated varint")
            val byte = data[pos].toInt() and 0xFF
            pos++
            value = value or ((byte and 127).toLong() shl shift)
            if (byte < 128) return value to pos
            shift += 7
        }
        throw IllegalArgumentException("Varint too long")
    }

    private fun skip(packet: ByteArray, wire: Int, start: Int): Int = when (wire) {
        2 -> varint(packet, start).let { (size, pos) -> pos + size.toInt() }
        1 -> start + 8
        5 -> start + 4
        else -> throw IllegalArgumentException("Unknown protobuf field")
    }

    fun decodeClickV1(packet: ByteArray): Set<String> {
        val states = mutableMapOf(1 to 0L, 2 to 0L)
        var pos = 1
        while (pos < packet.size) {
            val (tag, next) = varint(packet, pos)
            pos = next
            val field = (tag shr 3).toInt()
            val wire = (tag and 7).toInt()
            if (wire == 0) {
                val (value, after) = varint(packet, pos)
                pos = after
                if (field in states) states[field] = value
            } else {
                pos = skip(packet, wire, pos)
            }
            if (pos > packet.size) throw IllegalArgumentException("Truncated field")
        }
        return buildSet {
            if (states[1] == 0L) add("plus")
            if (states[2] == 0L) add("minus")
        }
    }

    /** Pressed keys, or null for a notification that is not a button state of this model. */
    fun decodeButtons(packet: ByteArray, model: String = "click_v2_right"): Set<String>? {
        if (model == "click_v1") {
            return if (packet.isNotEmpty() && packet[0] == 0x37.toByte()) decodeClickV1(packet) else null
        }
        if (packet.isEmpty() || packet[0] != 0x23.toByte()) return null
        var pos = 1
        while (pos < packet.size) {
            val (tag, next) = varint(packet, pos)
            pos = next
            val field = (tag shr 3).toInt()
            val wire = (tag and 7).toInt()
            if (wire == 0) {
                val (value, after) = varint(packet, pos)
                pos = after
                if (field == 1) return Keys.RIGHT.filter { value and MASKS.getValue(it) == 0L }.toSet()
            } else {
                pos = skip(packet, wire, pos)
            }
            if (pos > packet.size) throw IllegalArgumentException("Truncated field")
        }
        return null
    }
}
