package org.swiftclick.android.ble

import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.withTimeout

/**
 * Keep-awake on the right Click V2, firmware 1.2.0 (swift_click/ble/oad.py): an OAD session keeps the
 * controller awake. No image block is ever sent. The replies arrive as notifications, which ClickLink
 * hands over through [replies].
 */
class Oad(private val gatt: Gatt) {
    val replies = Channel<Gatt.Notification>(32)

    private var subscribed = false

    suspend fun subscribe() {
        if (subscribed) return
        gatt.subscribe(CONTROL)
        gatt.subscribe(IDENTIFY)
        subscribed = true
    }

    private fun drain() { while (replies.tryReceive().isSuccess) Unit }

    private suspend fun exchange(uuid: String, payload: ByteArray, prefix: ByteArray?, timeoutMs: Long = 5000): ByteArray {
        drain()
        gatt.write(uuid, payload, withResponse = false)
        return withTimeout(timeoutMs) {
            while (true) {
                val reply = replies.receive()
                if (!reply.characteristic.equals(uuid, ignoreCase = true)) continue
                if (prefix == null || (reply.data.isNotEmpty() && reply.data[0] in prefix)) return@withTimeout reply.data
            }
            @Suppress("UNREACHABLE_CODE") ByteArray(0)
        }
    }

    /** Open a session; [beforeIdentify] records it first, since identifying may touch the secondary slot. */
    suspend fun open(firmware: String, beforeIdentify: () -> Unit) {
        if (firmware != "1.2.0") throw IllegalStateException("This experiment is limited to the observed right Click firmware 1.2.0")
        val block = exchange(CONTROL, byteArrayOf(1), byteArrayOf(1))
        val size = if (block.size >= 3) (block[1].toInt() and 0xFF) or ((block[2].toInt() and 0xFF) shl 8) else 0
        if (size !in 20..512) throw IllegalStateException("Invalid OAD block size; aborting before image identification")
        beforeIdentify()
        val status = exchange(IDENTIFY, HEADER, null)
        if (status.isEmpty() || status[0].toInt() != 0) throw IllegalStateException("Image identification rejected; StartOad will not be sent")
        // TI OAD acknowledges StartOad by asking for the first block: 12 <status> <block uint32>.
        val start = exchange(CONTROL, byteArrayOf(3), byteArrayOf(3, 0x12))
        if (start.size < 2 || start[1].toInt() != 0 || (start[0].toInt() == 0x12 && start.size < 6)) {
            throw IllegalStateException("StartOad rejected; aborting without retry")
        }
    }

    private suspend fun control(opcode: Int, timeoutMs: Long = 4000) = exchange(CONTROL, byteArrayOf(opcode.toByte()), byteArrayOf(opcode.toByte(), 0xFF.toByte()), timeoutMs)

    /** Get Image Status, read-only for the flash. */
    suspend fun imageStatus(): Int {
        val reply = control(8)
        if (reply.size != 2 || reply[0].toInt() != 8) throw IllegalStateException("Unknown OAD status (${reply.hex()})")
        return reply[1].toInt() and 0xFF
    }

    suspend fun cancel(): String {
        val reply = control(5)
        if (reply.contentEquals(byteArrayOf(5, 5))) return "No active OAD session on the controller"
        if (!reply.contentEquals(byteArrayOf(5, 0))) throw IllegalStateException("OAD cancellation not confirmed (${reply.hex()})")
        return "OAD cancellation confirmed"
    }

    private fun ByteArray.hex() = joinToString("") { "%02x".format(it) }

    companion object {
        const val CONTROL = "00000102-19ca-4651-86e5-fa29dcdd09d1"
        const val IDENTIFY = "00000100-19ca-4651-86e5-fa29dcdd09d1"
        private val HEADER = "3db8f396000000000001000000b003000000".chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        /** A session ends on the controller about 15 s after it opens; a new one every three minutes. */
        const val RENEW_MS = 180_000L
    }
}
