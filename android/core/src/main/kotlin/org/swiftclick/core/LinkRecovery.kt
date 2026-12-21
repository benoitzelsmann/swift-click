package org.swiftclick.core

/** When the riding app's network service is started again by itself (poll_link in swift_click/app.py). */
object LinkRecovery {
    /** How often the phone's address is looked at while the service runs or waits. */
    const val POLL_MS = 5000L

    /** Retry less and less often after failed starts in a row: 5 s, 10 s, 20 s… up to one minute. */
    fun delayMs(failures: Int): Long = minOf(60, 5 shl (failures - 1).coerceIn(0, 4)) * 1000L
}

/** Follows the phone's address on the local network, [address] being the one the service started with. */
class AddressWatch(address: String?) {
    var address = address
        private set
    private var lost = address == null

    /**
     * Whether the service must start again now that the address is [now]: its connections died with the old
     * address. Wi-Fi coming back with the same address, or arriving after the start, leaves a [connected] app
     * alone; so does any change when the app runs [onThisPhone] and does not use the Wi-Fi.
     */
    fun moved(now: String?, connected: Boolean, onThisPhone: Boolean): Boolean {
        if (now == null) {
            lost = true
            return false
        }
        val changed = address != null && now != address
        val back = lost
        address = now
        lost = false
        return if (changed) !onThisPhone else back && !connected
    }
}
