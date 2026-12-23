package org.swiftclick.core

/** The riding apps and the actions Swift Click for Android can carry out. */
object RidingApp {
    const val MYWHOOSH = "mywhoosh"
    const val INCYCLIST = "incyclist"
    const val TPV = "tpv"
    val APPS = listOf(MYWHOOSH, INCYCLIST, TPV)
    val NAMES = mapOf(MYWHOOSH to "MyWhoosh", INCYCLIST to "Incyclist", TPV to "TPV")
    val FULL_NAMES = mapOf(MYWHOOSH to "MyWhoosh", INCYCLIST to "Incyclist", TPV to "TrainingPeaks Virtual")
    /** TPV finds network controllers through Wahoo Direct Connect; the others through OpenBikeControl. */
    fun usesDirectConnect(app: String) = app == TPV

    private val ONLY = mapOf(MYWHOOSH to setOf("junction_left", "junction_straight", "junction_right", "junction_next", "intensity_down", "intensity_up", "free_ride"))
    private val IGNORED = mapOf(INCYCLIST to setOf("whoosh_left", "whoosh_right"))

    /** Whether an action means something to the app: another app's own actions do not. */
    fun supports(app: String, action: String): Boolean {
        if (action in IGNORED[app].orEmpty()) return false
        return ONLY.none { (other, actions) -> other != app && action in actions }
    }
}

object Actions {
    /** English names, as the desktop app (swift_click/core/settings.py). */
    val LABELS = linkedMapOf(
        "none" to "None", "shift_up" to "Gear up", "shift_down" to "Gear down",
        "whoosh_left" to "Move left", "whoosh_right" to "Move right",
        "obc_brake" to "Brake", "obc_pause" to "Pause", "obc_resume" to "Resume",
        "obc_skip_interval" to "Next interval", "obc_previous_interval" to "Previous interval",
        "obc_difficulty_up" to "Difficulty +", "obc_difficulty_down" to "Difficulty −",
        "obc_u_turn" to "U-turn", "obc_camera" to "Camera view", "obc_hud" to "Show / hide HUD",
        "obc_map" to "Show / hide map", "obc_power_up_1" to "Power-up 1", "obc_power_up_2" to "Power-up 2",
        "obc_power_up_3" to "Power-up 3", "obc_cruise" to "Cruise control",
        "volume_down" to "Volume down", "volume_up" to "Volume up", "volume_mute" to "Mute / unmute",
        "media_play_pause" to "Play / pause", "media_previous" to "Previous track", "media_next" to "Next track",
        // Desktop actions: kept when a backup is restored, not carried out on Android yet.
        "seek_back" to "Seek backward", "seek_forward" to "Seek forward", "mouse_click" to "Left click",
        "mouse_position" to "Click saved position", "junction_left" to "Junction left",
        "junction_straight" to "Junction straight", "junction_right" to "Junction right",
        "junction_next" to "Junction next direction",
        "intensity_down" to "ERG intensity −", "intensity_up" to "ERG intensity +", "free_ride" to "Free ride",
        "menu_up" to "Menu up", "menu_down" to "Menu down", "menu_left" to "Menu left", "menu_right" to "Menu right",
        "menu_select" to "Menu select", "menu_back" to "Menu back", "profile_next" to "Next configuration",
        "profile_navigation" to "Switch to Navigation", "profile_go" to "Go to configuration",
        "switch_windows" to "Switch windows", "routine" to "Run routine", "key_shortcut" to "Keyboard shortcut",
        "capture_screenshot" to "Screenshot", "capture_record" to "Start / stop recording",
        "capture_replay" to "Save last 30 seconds",
    )
    val RIDING = listOf("shift_up", "shift_down", "whoosh_left", "whoosh_right") + ObcButtons.ACTIONS.keys.filter { it.startsWith("obc_") }
    val MEDIA = listOf("volume_up", "volume_down", "volume_mute", "media_play_pause", "media_previous", "media_next")
    /** On the phone's own screen, when the riding app runs on it (an accessibility service touches and reads it). */
    val SCREEN = listOf("junction_left", "junction_straight", "junction_right", "junction_next", "intensity_down", "intensity_up",
        "mouse_position", "capture_screenshot")
    /** Screen video while a session runs, once the rider allowed it. */
    val CAPTURE = listOf("capture_record", "capture_replay")
    /** Video in the app playing on the phone. */
    val VIDEO = listOf("seek_back", "seek_forward")
    /** What Android can do: the riding app over the network, the phone's media and its screen. */
    val ANDROID = (listOf("none") + RIDING + MEDIA + VIDEO + SCREEN + CAPTURE).toSet()
    /** Allowed on Continuous hold. */
    val REPEATABLE = setOf("volume_down", "volume_up", "seek_back", "seek_forward", "whoosh_left", "whoosh_right", "obc_brake", "none")
    val ALL = LABELS.keys

    fun label(action: String, app: String? = null): String =
        if (app == RidingApp.INCYCLIST && action == "obc_difficulty_up") "Intensity +"
        else if (app == RidingApp.INCYCLIST && action == "obc_difficulty_down") "Intensity −"
        else LABELS[action] ?: "Newer action"

    fun allowed(gesture: Gesture, action: String) = action in ALL && (gesture != Gesture.HOLD || action in REPEATABLE)

    /** In a saved file, an action this version does not know (a newer Swift Click on the computer) is kept, not carried out. */
    fun readable(gesture: Gesture, action: String) = action !in ALL || allowed(gesture, action)
}
