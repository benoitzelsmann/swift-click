package org.swiftclick.android.ble

/** What the interface shows of a controller link. Texts are English sources, translated when shown. */
data class LinkStatus(
    val running: Boolean = false,
    val connected: Boolean = false,
    val state: String = "Ready · tap Connect",
    val battery: Int? = null,
    val firmware: String? = null,
    val lastPressed: List<String> = emptyList(),
    val lastInput: Long? = null,
    val connectedAt: Long? = null,
    /** Di2 only: D-Fly or button mode, and why the link stopped by itself (passkey, refused, pairing). */
    val mode: String? = null,
    val problem: String? = null,
    /** Click V2 only: the keep-awake session's state ("Keep awake active"…), empty when off. */
    val keepAwake: String = "",
)

/** A controller found by a scan. */
data class Found(val address: String, val name: String, val model: String)
