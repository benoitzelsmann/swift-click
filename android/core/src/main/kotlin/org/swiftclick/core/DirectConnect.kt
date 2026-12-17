package org.swiftclick.core

import java.nio.ByteBuffer
import java.util.UUID

/**
 * Wahoo Direct Connect: OpenBikeControl's Bluetooth service carried over TCP, as
 * swift_click/obc/direct_connect.py. TrainingPeaks Virtual finds network controllers this way.
 */
object DirectConnect {
    const val SERVICE_TYPE = "_wahoo-fitness-tnp._tcp"
    const val DEFAULT_PORT = 36866
    const val VERSION = 1
    const val HEADER_SIZE = 6  // version, message, sequence, response code, payload length (big-endian)
    const val MAX_PAYLOAD = 512
    const val DISCOVER_SERVICES = 1
    const val DISCOVER_CHARACTERISTICS = 2
    const val READ = 3
    const val WRITE = 4
    const val ENABLE_NOTIFICATIONS = 5
    const val NOTIFICATION = 6
    /** Sent by some apps after discovery; answered with an empty success. */
    const val UNNAMED_REQUEST = 0x07
    const val SUCCESS = 0
    const val UNKNOWN_MESSAGE = 1
    const val UNEXPECTED_ERROR = 2
    const val SERVICE_NOT_FOUND = 3
    const val CHARACTERISTIC_NOT_FOUND = 4
    const val NOT_SUPPORTED = 5
    const val WRITE_FAILED = 6
    private const val PROP_READ = 0x01
    private const val PROP_WRITE = 0x02
    private const val PROP_NOTIFY = 0x04

    /** UUIDs travel as 16 bytes in their written order, not Bluetooth's reversed one. */
    fun uuidBytes(text: String): ByteArray = UUID.fromString(text).let {
        ByteBuffer.allocate(16).putLong(it.mostSignificantBits).putLong(it.leastSignificantBits).array()
    }

    val SERVICE = uuidBytes(Obc.SERVICE_UUID)
    val BUTTON_STATE = uuidBytes(Obc.BUTTON_STATE_UUID)
    val HAPTIC = uuidBytes(Obc.HAPTIC_UUID)
    val APP_INFO = uuidBytes(Obc.APP_INFO_UUID)
    private val CHARACTERISTICS = listOf(
        BUTTON_STATE to (PROP_READ or PROP_NOTIFY), HAPTIC to PROP_WRITE, APP_INFO to PROP_WRITE,
    )
    val EMPTY_BUTTON_STATE = byteArrayOf(0x01)

    fun frame(message: Int, sequence: Int, payload: ByteArray = ByteArray(0), code: Int = SUCCESS): ByteArray =
        ByteBuffer.allocate(HEADER_SIZE + payload.size).put(VERSION.toByte()).put(message.toByte())
            .put(sequence.toByte()).put(code.toByte()).putShort(payload.size.toShort()).put(payload).array()

    /** Install-stable address, serial and name, so two devices on one network stay apart. */
    data class Identity(val mac: String, val serial: String, val name: String)

    fun identity(node: Long): Identity {
        val mac = (40 downTo 0 step 8).joinToString("-") { "%02X".format((node shr it) and 0xFF) }
        return Identity(mac, "%012X".format(node and 0xFFFFFFFFFFFFL), "Swift Click %04X".format(node and 0xFFFF))
    }

    /** TXT properties of the announcement. */
    fun txt(identity: Identity) = mapOf(
        "ble-service-uuids" to Obc.SERVICE_UUID, "mac-address" to identity.mac, "serial-number" to identity.serial,
    )

    private fun ByteArray.sameAs(other: ByteArray) = contentEquals(other)
    private fun characteristic(target: ByteArray) = CHARACTERISTICS.firstOrNull { it.first.sameAs(target) }

    data class Request(val message: Int, val sequence: Int, val payload: ByteArray)

    /** Splits a TCP stream into requests: several may arrive in one read, one may span reads. */
    class Decoder {
        private var buffer = ByteArray(0)

        fun feed(data: ByteArray): List<Request> {
            buffer += data
            val requests = mutableListOf<Request>()
            while (buffer.size >= HEADER_SIZE) {
                val header = ByteBuffer.wrap(buffer, 0, HEADER_SIZE)
                val version = header.get().toInt() and 0xFF
                val message = header.get().toInt() and 0xFF
                val sequence = header.get().toInt() and 0xFF
                header.get()
                val length = header.short.toInt() and 0xFFFF
                if (version != VERSION || length > MAX_PAYLOAD) throw IllegalArgumentException("Invalid Direct Connect message")
                if (buffer.size < HEADER_SIZE + length) break
                requests += Request(message, sequence, buffer.copyOfRange(HEADER_SIZE, HEADER_SIZE + length))
                buffer = buffer.copyOfRange(HEADER_SIZE + length, buffer.size)
            }
            return requests
        }
    }

    /** One Direct Connect app, seen by the hub like an OpenBikeControl connection. */
    class Link(private val transport: ObcClient) : ObcClient {
        override val host get() = transport.host
        override val tunnelled = true
        var notifying = false
        var info: AppInfo? = null

        /** Only button states travel inside Direct Connect, as notifications. */
        override suspend fun write(data: ByteArray) {
            if (data.firstOrNull() == 0x01.toByte()) transport.write(frame(NOTIFICATION, 0, BUTTON_STATE + data))
        }

        override fun close() = transport.close()
        suspend fun reply(data: ByteArray) = transport.write(data)
    }

    data class Answer(val code: Int, val body: ByteArray = ByteArray(0), val becameTarget: Boolean = false)

    /** Response code and payload for one request, and whether the app has just become a target. */
    fun answer(hub: ObcHub, link: Link, message: Int, payload: ByteArray, log: (String) -> Unit = {}): Answer {
        if (message == DISCOVER_SERVICES) return Answer(SUCCESS, SERVICE)
        if (message == UNNAMED_REQUEST) return Answer(SUCCESS)
        if (message !in listOf(DISCOVER_CHARACTERISTICS, READ, WRITE, ENABLE_NOTIFICATIONS)) return Answer(UNKNOWN_MESSAGE)
        if (payload.size < 16) return Answer(UNEXPECTED_ERROR)
        val target = payload.copyOfRange(0, 16)
        val value = payload.copyOfRange(16, payload.size)
        if (message == DISCOVER_CHARACTERISTICS) {
            if (!target.sameAs(SERVICE)) return Answer(SERVICE_NOT_FOUND)
            return Answer(SUCCESS, SERVICE + CHARACTERISTICS.fold(ByteArray(0)) { acc, (c, p) -> acc + c + byteArrayOf(p.toByte()) })
        }
        characteristic(target) ?: return Answer(CHARACTERISTIC_NOT_FOUND)
        if (message == READ) {
            if (!target.sameAs(BUTTON_STATE)) return Answer(NOT_SUPPORTED)
            return Answer(SUCCESS, target + EMPTY_BUTTON_STATE)
        }
        if (message == WRITE) {
            if (target.sameAs(APP_INFO)) {
                link.info = try {
                    Obc.parseAppInfo(value)
                } catch (e: IllegalArgumentException) {
                    log("Direct Connect application information refused: ${e.message}")
                    return Answer(WRITE_FAILED)
                }
                return Answer(SUCCESS, target, link.notifying)
            }
            if (target.sameAs(HAPTIC)) return Answer(SUCCESS, target)  // Haptic feedback, not implemented.
            return Answer(NOT_SUPPORTED)
        }
        // A request without its on/off byte means on. Notifications asked on another characteristic
        // are accepted too: refusing them can stop an app before it subscribes to the buttons.
        val enable = value.isEmpty() || value[0] != 0.toByte()
        val became = enable && !link.notifying
        link.notifying = enable
        if (!enable) hub.forget(link)
        return Answer(SUCCESS, target, became)
    }

    /** Once notifications are on, the app is a target; an app that never names itself takes every button. */
    suspend fun announce(hub: ObcHub, link: Link) {
        hub.identify(link, link.info ?: AppInfo(Obc.UNNAMED, "", emptyList()))
        // An app may wait for a first notification before showing the controller as connected.
        link.write(EMPTY_BUTTON_STATE)
    }

    /** Handle one batch of bytes read from the app: answers every complete request in it. */
    suspend fun serve(hub: ObcHub, link: Link, decoder: Decoder, data: ByteArray, log: (String) -> Unit = {}) {
        for (request in decoder.feed(data)) {
            val answer = answer(hub, link, request.message, request.payload, log)
            if (answer.code != SUCCESS) {
                log("Direct Connect request 0x%02x answered with code %d".format(request.message, answer.code))
            }
            link.reply(frame(request.message, request.sequence, if (answer.code == SUCCESS) answer.body else ByteArray(0), answer.code))
            if (answer.becameTarget) announce(hub, link)
        }
    }
}
