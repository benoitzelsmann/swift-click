package org.swiftclick.core

/** Controller keys, gestures and actions, as in swift_click/core/settings.py (schema 7). */
object Keys {
    val RIGHT = listOf("a", "b", "y", "z", "plus")
    val CLICK_V1 = listOf("plus", "minus")
    val CLICK = RIGHT + "minus"
    val DI2_SIDES = listOf("left", "right")
    val DI2_SWITCHES = listOf("outer", "inner", "hood")
    val DI2_BUTTONS = DI2_SIDES.flatMap { side -> DI2_SWITCHES.map { "di2_${side}_$it" } }
    val DI2_CHANNELS = (1..4).map { "di2_ch$it" }
    val DI2 = DI2_BUTTONS + DI2_CHANNELS
    val ALL = CLICK + DI2
    val MODELS = mapOf("click_v2_right" to RIGHT, "click_v1" to CLICK_V1)
}

enum class Gesture(val id: String) {
    SHORT("short"), DOUBLE("double"), LONG("long"), HOLD("hold");

    companion object {
        fun of(id: String) = entries.first { it.id == id }
    }
}

/** An assignment: an action id, with the desktop's extra fields kept as they were saved. */
data class Binding(val action: String, val extra: Map<String, Any?> = emptyMap()) {
    val isNone get() = action == NONE

    companion object {
        const val NONE = "none"
        val None = Binding(NONE)
    }
}

data class Timings(
    val doubleMs: Int = 300,
    val longMs: Int = 650,
    val holdMs: Int = 1500,
    val volumeRepeatMs: Int = 150,
    val videoRepeatMs: Int = 400,
)

/** The assignments the gesture router reads: the active configuration. */
data class ButtonMap(
    val buttons: Map<String, Map<Gesture, Binding>>,
    val enabled: Map<String, Map<Gesture, Boolean>> = emptyMap(),
    val timings: Timings = Timings(),
) {
    fun binding(key: String, gesture: Gesture) = buttons[key]?.get(gesture) ?: Binding.None

    /** Saved settings are explicit; without a flag, Simple is on and other gestures follow their action. */
    fun enabledGestures(key: String): Map<Gesture, Boolean> = Gesture.entries.associateWith { kind ->
        enabled[key]?.get(kind) ?: (kind == Gesture.SHORT ||
            (kind != Gesture.DOUBLE && !binding(key, kind).isNone))
    }

    companion object {
        fun empty() = ButtonMap(
            buttons = Keys.ALL.associateWith { Gesture.entries.associateWith { Binding.None } },
            enabled = Keys.ALL.associateWith { Gesture.entries.associateWith { it == Gesture.SHORT } },
        )
    }
}

/** Riding app actions sent over OpenBikeControl, with their button id. */
object ObcButtons {
    const val SHIFT_UP = 0x01
    const val SHIFT_DOWN = 0x02
    const val STEER_LEFT = 0x18
    const val STEER_RIGHT = 0x19
    val ACTIONS = mapOf(
        "shift_up" to SHIFT_UP, "shift_down" to SHIFT_DOWN,
        "whoosh_left" to STEER_LEFT, "whoosh_right" to STEER_RIGHT,
        "obc_brake" to 0x1A, "obc_pause" to 0x33, "obc_resume" to 0x34,
        "obc_skip_interval" to 0x32, "obc_previous_interval" to 0x36,
        "obc_difficulty_up" to 0x30, "obc_difficulty_down" to 0x31,
        "obc_u_turn" to 0x37, "obc_camera" to 0x40, "obc_hud" to 0x44, "obc_map" to 0x45,
        "obc_power_up_1" to 0x50, "obc_power_up_2" to 0x51, "obc_power_up_3" to 0x52, "obc_cruise" to 0x3C,
    )
    /** Held for as long as the press lasts rather than tapped. */
    val HELD = setOf("whoosh_left", "whoosh_right")
}
