package org.swiftclick.core

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.util.UUID

class SettingsError(message: String) : IllegalArgumentException(message)

/**
 * controller.json, schema 8, shared with Swift Click for Windows and Mac (swift_click/core/settings.py
 * and profiles.py). Keys Android does not use (positions, windows, routines, capture…) are kept as
 * they were, so a backup goes from the computer to the phone and back without loss.
 * Immutable: every change returns a new Settings.
 */
class Settings private constructor(val json: JsonObject) {
    companion object {
        const val SCHEMA = 8
        /** The "device" of a position saved on a phone: the computer never matches it to one of its displays. */
        const val ANDROID_SCREEN = "android"
        val TIMING_LIMITS = mapOf("double_ms" to (100..600), "long_ms" to (200..2000), "hold_ms" to (500..5000),
            "volume_repeat_ms" to (80..500), "video_repeat_ms" to (150..2000))
        val DEVICES = listOf("click", "di2", "both")
        val DI2_INPUTS = listOf("buttons", "dfly")
        const val PROFILE_NAME_MAX = 40
        private val pretty = Json { prettyPrint = true; prettyPrintIndent = "  " }

        private fun gestures(value: (Gesture) -> JsonElement) = JsonObject(Gesture.entries.associate { it.id to value(it) })

        fun defaults(): Settings = Settings(buildJsonObject {
            put("schema", JsonPrimitive(SCHEMA)); put("address", JsonPrimitive(""))
            put("model", JsonPrimitive("click_v2_right")); put("preferred_model", JsonPrimitive("auto"))
            put("idle_recovery_s", JsonPrimitive(45)); put("devices", JsonPrimitive("click"))
            put("di2", JsonObject(mapOf("address" to JsonPrimitive(""), "name" to JsonPrimitive(""),
                "input" to JsonPrimitive("buttons"), "passkey" to JsonPrimitive("000000"))))
            put("buttons", JsonObject(Keys.ALL.associateWith { gestures { JsonPrimitive("none") } }))
            put("enabled", JsonObject(Keys.ALL.associateWith { gestures { JsonPrimitive(it == Gesture.SHORT) } }))
            for (empty in listOf("positions", "windows", "window_roles", "routines", "profiles")) put(empty, JsonObject(emptyMap()))
            put("timings", JsonObject(Timings().toJson()))
            put("navigation", JsonObject(mapOf("press_ms" to JsonPrimitive(500), "route_via" to JsonPrimitive("network"),
                "intensity_clicks" to JsonPrimitive(1))))
            put("capture", JsonObject(mapOf("folder" to JsonPrimitive(""), "source" to JsonPrimitive("mywhoosh"),
                "folder_confirmed" to JsonPrimitive(false))))
            put("profile", JsonPrimitive(""))
        })

        /** controller.json or a Swift Click backup file ("format": "swift-click-backup"). */
        fun parse(text: String): Settings {
            val root = try {
                Json.parseToJsonElement(text.removePrefix("﻿")).jsonObject
            } catch (e: Exception) {
                throw SettingsError("This file is not a valid Swift Click backup.")
            }
            val config = if (root["format"]?.str() == "swift-click-backup") {
                if (root["version"]?.int() != 1) throw SettingsError("Unsupported backup version.")
                root["configuration"] as? JsonObject ?: throw SettingsError("This file is not a valid Swift Click backup.")
            } else root
            val settings = validate(config)
            return if (settings.address.isEmpty()) settings else settings.forModel(settings.model)
        }

        private fun JsonElement.str() = (this as? JsonPrimitive)?.takeIf { it.isString }?.content
        private fun JsonElement.int() = (this as? JsonPrimitive)?.takeIf { !it.isString }?.intOrNull
        private fun JsonElement.bool() = (this as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull

        private fun Timings.toJson() = mapOf("double_ms" to doubleMs, "long_ms" to longMs, "hold_ms" to holdMs,
            "volume_repeat_ms" to volumeRepeatMs, "video_repeat_ms" to videoRepeatMs).mapValues { JsonPrimitive(it.value) }

        fun bindingOf(element: JsonElement?): Binding = when (element) {
            is JsonPrimitive -> Binding(element.contentOrNull ?: "none")
            is JsonObject -> Binding(element["action"]?.str() ?: "none", element.filterKeys { it != "action" })
            else -> Binding.None
        }

        fun toJson(binding: Binding): JsonElement =
            if (binding.extra.isEmpty()) JsonPrimitive(binding.action)
            else JsonObject(mapOf("action" to JsonPrimitive(binding.action)) + binding.extra.mapValues { it.value as? JsonElement ?: JsonNull })

        /** Checks what Android relies on; schemas 7 and 8 are read (Swift Click 4.3 and later). */
        fun validate(config: JsonObject): Settings {
            val fields = config.toMutableMap()
            fields["address"]?.str() ?: throw SettingsError("Bluetooth address missing")
            val schema = fields["schema"]?.int() ?: 1
            if (schema !in 7..SCHEMA) {
                throw SettingsError("Open this backup in Swift Click 4.3 on a computer and export it again.")
            }
            val timings = fields["timings"] as? JsonObject ?: throw SettingsError("Invalid gesture timing settings")
            if (timings.keys != TIMING_LIMITS.keys) throw SettingsError("Invalid gesture timing settings")
            for ((key, range) in TIMING_LIMITS) {
                if (timings[key]?.int()?.let { it in range } != true) throw SettingsError("Gesture timing outside the allowed range")
            }
            if (timings["hold_ms"]!!.int()!! < timings["long_ms"]!!.int()!! + 100) {
                throw SettingsError("Continuous hold must start at least 100 ms after Long")
            }
            if (fields["devices"]?.str() !in DEVICES) throw SettingsError("Choose which controllers to use")
            val di2 = fields["di2"] as? JsonObject ?: throw SettingsError("Invalid Di2 settings")
            if (di2["address"]?.str() == null || (di2["name"]?.str()?.length ?: 99) > 60) throw SettingsError("Invalid Di2 settings")
            if (di2["input"]?.str() !in DI2_INPUTS) throw SettingsError("Choose how the Di2 sends its buttons")
            if (!Etube.validPasskey(di2["passkey"]?.str())) throw SettingsError("The Di2 passkey has six digits")
            if (fields["model"]?.str() !in Keys.MODELS) throw SettingsError("Unknown controller model")
            val preferred = fields["preferred_model"]?.str() ?: "auto"
            if (preferred != "auto" && preferred !in Keys.MODELS) throw SettingsError("Unknown preferred controller model")
            fields["preferred_model"] = JsonPrimitive(preferred)
            val idle = fields["idle_recovery_s"]?.int() ?: 45
            if (idle != 0 && idle !in 30..55) throw SettingsError("Invalid Bluetooth reconnection interval")
            fields["idle_recovery_s"] = JsonPrimitive(idle)
            fields += cleanedAssignments(fields)
            checkAssignments(fields["buttons"]!!.jsonObject, fields["enabled"]!!.jsonObject)
            // A stored configuration becomes the live one when it is chosen: one that could not be read
            // back then would make the whole file unreadable, so it is checked here.
            val profiles = (fields["profiles"] as? JsonObject ?: JsonObject(emptyMap())).mapNotNull { (id, profile) ->
                if (runCatching { UUID.fromString(id) }.isFailure || profile !is JsonObject ||
                    profile["app"]?.str() !in RidingApp.APPS ||
                    (profile["name"]?.str()?.trim()?.length ?: 0) !in 1..PROFILE_NAME_MAX) return@mapNotNull null
                runCatching {
                    val assignments = cleanedAssignments(profile)
                    checkAssignments(assignments.getValue("buttons"), assignments.getValue("enabled"))
                    id to JsonObject(profile + assignments)
                }.getOrNull()
            }.toMap()
            fields["profiles"] = JsonObject(profiles)
            if (fields["profile"]?.str() !in profiles) fields["profile"] = JsonPrimitive("")
            fields["schema"] = JsonPrimitive(SCHEMA)
            return Settings(JsonObject(fields))
        }

        /** Every button of "buttons" and "enabled", without the Di2 satellite keys of older versions. */
        private fun cleanedAssignments(from: Map<String, JsonElement>) = listOf("buttons", "enabled").associateWith { section ->
            val keys = from[section] as? JsonObject ?: throw SettingsError("All buttons must be configured")
            val cleaned = keys.filterKeys { it != "di2_left_sat" && it != "di2_right_sat" }
            if (cleaned.keys != Keys.ALL.toSet()) throw SettingsError("All buttons must be configured")
            JsonObject(cleaned)
        }

        private fun checkAssignments(buttons: JsonObject, enabled: JsonObject) {
            for ((key, gestures) in buttons) {
                val map = gestures as? JsonObject ?: throw SettingsError("Invalid button assignments")
                for (gesture in Gesture.entries) {
                    val binding = bindingOf(map[gesture.id] ?: throw SettingsError("Invalid button assignments"))
                    if (!Actions.readable(gesture, binding.action)) throw SettingsError("Action not allowed for this gesture: $key")
                }
            }
            for ((_, flags) in enabled) {
                val map = flags as? JsonObject ?: throw SettingsError("Invalid gesture settings")
                if (Gesture.entries.any { map[it.id]?.bool() == null }) throw SettingsError("Invalid gesture settings")
            }
        }

        /** Ready-to-ride assignments (swift_click/core/profiles.py), without what Android cannot do. */
        val SHARED_DEFAULTS = mapOf(
            "y" to mapOf("short" to "shift_up"), "b" to mapOf("short" to "shift_down"),
            "z" to mapOf("long" to "media_previous"), "a" to mapOf("long" to "media_next"),
            "plus" to mapOf("short" to "media_play_pause"), "minus" to mapOf("short" to "shift_down"),
            "di2_right_outer" to mapOf("short" to "shift_down"), "di2_right_inner" to mapOf("short" to "shift_up"),
        )
        val APP_DEFAULTS = mapOf(
            RidingApp.MYWHOOSH to mapOf(
                "z" to mapOf("hold" to "whoosh_left"), "a" to mapOf("hold" to "whoosh_right"),
                "di2_left_hood" to mapOf("short" to "whoosh_left"), "di2_right_hood" to mapOf("short" to "whoosh_right"),
                "di2_ch1" to mapOf("short" to "whoosh_left"), "di2_ch2" to mapOf("short" to "whoosh_right"),
            ),
            RidingApp.INCYCLIST to mapOf(
                "y" to mapOf("long" to "obc_difficulty_up"), "z" to mapOf("short" to "obc_previous_interval"),
                "b" to mapOf("long" to "obc_difficulty_down"), "a" to mapOf("short" to "obc_skip_interval"),
                "di2_left_outer" to mapOf("short" to "obc_difficulty_down"), "di2_left_inner" to mapOf("short" to "obc_difficulty_up"),
                "di2_left_hood" to mapOf("short" to "obc_previous_interval"), "di2_right_hood" to mapOf("short" to "obc_skip_interval"),
                "di2_ch1" to mapOf("short" to "obc_difficulty_down"), "di2_ch2" to mapOf("short" to "obc_difficulty_up"),
            ),
            RidingApp.TPV to mapOf(
                "y" to mapOf("double" to "obc_skip_interval", "long" to "obc_difficulty_up"),
                "z" to mapOf("short" to "obc_camera", "hold" to "obc_brake"),
                "b" to mapOf("long" to "obc_difficulty_down"), "a" to mapOf("short" to "obc_hud"),
                "di2_left_outer" to mapOf("short" to "obc_difficulty_down"), "di2_left_inner" to mapOf("short" to "obc_difficulty_up"),
                "di2_left_hood" to mapOf("short" to "whoosh_left"), "di2_right_hood" to mapOf("short" to "whoosh_right"),
                "di2_ch1" to mapOf("short" to "obc_camera"), "di2_ch2" to mapOf("short" to "obc_hud"),
            ),
        )
    }

    private fun obj(key: String) = json[key]?.jsonObject ?: JsonObject(emptyMap())
    private fun text(key: String) = json[key]?.jsonPrimitive?.contentOrNull ?: ""
    private fun with(vararg changes: Pair<String, JsonElement>) = Settings(JsonObject(json + changes))

    fun toText(): String = pretty.encodeToString(JsonObject.serializer(), json)

    /** A backup file, as Swift Click for Windows and Mac writes it. */
    fun toBackup(createdAt: String): String = pretty.encodeToString(JsonObject.serializer(), JsonObject(mapOf(
        "format" to JsonPrimitive("swift-click-backup"), "version" to JsonPrimitive(1),
        "created_at" to JsonPrimitive(createdAt), "configuration" to json)))

    // --- Controllers ---
    val address get() = text("address")
    val model get() = text("model")
    val preferredModel get() = text("preferred_model")
    val devices get() = text("devices")
    val usesClick get() = devices in listOf("click", "both")
    val usesDi2 get() = devices in listOf("di2", "both")
    val idleRecoveryS get() = json["idle_recovery_s"]?.jsonPrimitive?.intOrNull ?: 45
    val di2Address get() = obj("di2")["address"]?.jsonPrimitive?.content ?: ""
    val di2Name get() = obj("di2")["name"]?.jsonPrimitive?.content ?: ""
    val di2Input get() = obj("di2")["input"]?.jsonPrimitive?.content ?: "buttons"
    val di2Passkey get() = obj("di2")["passkey"]?.jsonPrimitive?.content ?: "000000"

    /** How long a direction (Move left / right) is pressed on a single press. */
    val pressMs get() = obj("navigation")["press_ms"]?.jsonPrimitive?.intOrNull ?: 500

    /** Whether the Di2 sends D-Fly channels: a [wired] unit does whatever the setting says. */
    fun di2Channels(wired: Boolean) = wired || di2Input == "dfly"
    fun di2Keys(wired: Boolean = false) = if (di2Channels(wired)) Keys.DI2_CHANNELS else Keys.DI2_BUTTONS
    fun modelKeys() = Keys.MODELS[model] ?: Keys.RIGHT

    /** Every key whose presses Swift Click currently listens to. */
    fun activeKeys(wired: Boolean = false) =
        (if (usesClick) modelKeys() else emptyList()) + (if (usesDi2) di2Keys(wired) else emptyList())

    fun withDevices(devices: String): Settings {
        require(devices in DEVICES)
        return with("devices" to JsonPrimitive(devices))
    }

    fun withClick(address: String, model: String): Settings {
        require(model in Keys.MODELS)
        return with("address" to JsonPrimitive(address)).forModel(model)
    }

    /** profiles.py for_model: an untouched + shifts up on a Click V1, which has no other button for it. */
    private fun forModel(model: String): Settings {
        val result = with("model" to JsonPrimitive(model))
        if (model != "click_v1" || (this.model == model && usesDi2)) return result
        fun plus(place: Map<String, JsonElement>) = listOf("buttons", "enabled").associateWith { place.getValue(it).jsonObject.getValue("plus") }
        val phone = defaults().let { it.with(*it.defaultsFor(RidingApp.MYWHOOSH).toList().toTypedArray()) }
        // The computer's + also takes screenshots and saves the last 30 seconds.
        val computer = phone.assign("plus", Gesture.DOUBLE, "capture_screenshot").assign("plus", Gesture.LONG, "capture_replay")
        val untouched = listOf(plus(phone.json), plus(computer.json))
        val shifting = plus(phone.with("model" to JsonPrimitive(model)).defaultsFor(RidingApp.MYWHOOSH))
        fun repaired(place: JsonObject): JsonObject {
            val down = bindingOf(place.getValue("buttons").jsonObject.getValue("minus").jsonObject[Gesture.SHORT.id])
            if (down.action != "shift_down" || plus(place) !in untouched) return place
            return JsonObject(place + shifting.mapValues { (part, value) -> JsonObject(place.getValue(part).jsonObject + ("plus" to value)) })
        }
        return Settings(repaired(result.json)).with("profiles" to JsonObject(result.obj("profiles").mapValues { repaired(it.value.jsonObject) }))
    }

    /** app.py choose_preferred_model: a fixed model is also the one shown; a saved controller of the other model is dropped. */
    fun withPreferredModel(preferred: String): Settings {
        require(preferred == "auto" || preferred in Keys.MODELS)
        if (preferred == "auto") return with("preferred_model" to JsonPrimitive(preferred))
        val keep = address.isNotEmpty() && model == preferred
        return with("preferred_model" to JsonPrimitive(preferred), "model" to JsonPrimitive(preferred),
            "address" to JsonPrimitive(if (keep) address else ""))
    }

    fun forgetClick() = with("address" to JsonPrimitive(""))

    fun withDi2(address: String = di2Address, name: String = di2Name, input: String = di2Input, passkey: String = di2Passkey): Settings {
        require(input in DI2_INPUTS) { "Choose how the Di2 sends its buttons" }
        if (!Etube.validPasskey(passkey)) throw SettingsError("The Di2 passkey has six digits")
        return with("di2" to JsonObject(mapOf("address" to JsonPrimitive(address), "name" to JsonPrimitive(name.take(60)),
            "input" to JsonPrimitive(input), "passkey" to JsonPrimitive(passkey))))
    }

    fun forgetDi2() = withDi2(address = "", name = "")

    // --- Assignments ---
    val timings: Timings get() = obj("timings").let { t ->
        fun v(key: String) = t[key]!!.jsonPrimitive.intOrNull!!
        Timings(v("double_ms"), v("long_ms"), v("hold_ms"), v("volume_repeat_ms"), v("video_repeat_ms"))
    }

    fun withTimings(timings: Timings): Settings {
        val values = mapOf("double_ms" to timings.doubleMs, "long_ms" to timings.longMs, "hold_ms" to timings.holdMs,
            "volume_repeat_ms" to timings.volumeRepeatMs, "video_repeat_ms" to timings.videoRepeatMs)
        for ((key, value) in values) if (value !in TIMING_LIMITS.getValue(key)) throw SettingsError("Gesture timing outside the allowed range")
        if (timings.holdMs < timings.longMs + 100) throw SettingsError("Continuous hold must start at least 100 ms after Long")
        return with("timings" to JsonObject(values.mapValues { JsonPrimitive(it.value) }))
    }

    fun binding(key: String, gesture: Gesture) = bindingOf(obj("buttons")[key]?.jsonObject?.get(gesture.id))
    fun enabled(key: String, gesture: Gesture) = obj("enabled")[key]?.jsonObject?.get(gesture.id)?.jsonPrimitive?.booleanOrNull ?: false

    fun buttonMap() = ButtonMap(
        buttons = Keys.ALL.associateWith { key -> Gesture.entries.associateWith { binding(key, it) } },
        enabled = Keys.ALL.associateWith { key -> Gesture.entries.associateWith { enabled(key, it) } },
        timings = timings,
    )

    private fun setIn(section: String, key: String, gesture: Gesture, value: JsonElement): Settings {
        val keys = obj(section)
        val gestures = keys[key]?.jsonObject ?: throw SettingsError("Unknown button")
        return with(section to JsonObject(keys + (key to JsonObject(gestures + (gesture.id to value)))))
    }

    /** Assign an action; assigning one turns its gesture on, as on the computer. */
    fun assign(key: String, gesture: Gesture, action: String): Settings {
        if (!Actions.allowed(gesture, action)) throw SettingsError("Action not allowed for this gesture")
        if (action == "mouse_position") throw SettingsError("Choose a saved position")
        val assigned = setIn("buttons", key, gesture, JsonPrimitive(action))
        return if (action != Binding.NONE) assigned.setIn("enabled", key, gesture, JsonPrimitive(true)) else assigned
    }

    fun enable(key: String, gesture: Gesture, on: Boolean) = setIn("enabled", key, gesture, JsonPrimitive(on))

    // --- Saved positions to touch, in the desktop's format (settings.py validate_position) ---
    data class Position(val id: String, val name: String, val x: Int, val y: Int, val width: Int, val height: Int, val device: String)

    fun positions(): List<Position> = obj("positions").mapNotNull { (id, element) ->
        val point = element as? JsonObject ?: return@mapNotNull null
        val screen = point["screen"] as? JsonObject ?: return@mapNotNull null
        Position(id, point["name"]?.jsonPrimitive?.contentOrNull ?: return@mapNotNull null,
            point["x"]?.jsonPrimitive?.intOrNull ?: return@mapNotNull null, point["y"]?.jsonPrimitive?.intOrNull ?: return@mapNotNull null,
            screen["width"]?.jsonPrimitive?.intOrNull ?: return@mapNotNull null, screen["height"]?.jsonPrimitive?.intOrNull ?: return@mapNotNull null,
            screen["device"]?.jsonPrimitive?.contentOrNull ?: "")
    }

    /** Save a point of this phone's screen; returns the settings and the new position's id. */
    fun addPosition(name: String, x: Int, y: Int, width: Int, height: Int, dpi: Int, identity: String): Pair<Settings, String> {
        val clean = name.trim()
        if (clean.isEmpty() || clean.length > 60) throw SettingsError("Position name required (60 characters maximum)")
        if (x !in 0 until width || y !in 0 until height || dpi <= 0) throw SettingsError("Position outside the display")
        val id = UUID.randomUUID().toString()
        val point = buildJsonObject {
            put("name", JsonPrimitive(clean)); put("x", JsonPrimitive(x)); put("y", JsonPrimitive(y))
            put("screen", buildJsonObject {
                put("device", JsonPrimitive(ANDROID_SCREEN)); put("identity", JsonPrimitive(identity.ifEmpty { "Android" }))
                put("width", JsonPrimitive(width)); put("height", JsonPrimitive(height))
                put("dpi_x", JsonPrimitive(dpi)); put("dpi_y", JsonPrimitive(dpi))
            })
        }
        return with("positions" to JsonObject(obj("positions") + (id to point))) to id
    }

    /** Forget a position; the gestures that touched it are set to None, in every configuration. */
    fun deletePosition(id: String): Settings {
        fun clear(buttons: JsonObject) = JsonObject(buttons.mapValues { (_, gestures) ->
            JsonObject(gestures.jsonObject.mapValues { (_, b) -> if (bindingOf(b).extra["position_id"]?.let { (it as? JsonPrimitive)?.contentOrNull } == id) JsonPrimitive(Binding.NONE) else b })
        })
        val profiles = JsonObject(obj("profiles").mapValues { (_, profile) ->
            val o = profile.jsonObject
            (o["buttons"] as? JsonObject)?.let { JsonObject(o + ("buttons" to clear(it))) } ?: o
        })
        return with("positions" to JsonObject(obj("positions") - id), "buttons" to clear(obj("buttons")), "profiles" to profiles)
    }

    /** Touch a saved position on a gesture. */
    fun assignPosition(key: String, gesture: Gesture, positionId: String): Settings {
        if (gesture == Gesture.HOLD) throw SettingsError("Action not allowed for this gesture")
        if (positionId !in obj("positions")) throw SettingsError("Choose a saved position")
        val binding = JsonObject(mapOf("action" to JsonPrimitive("mouse_position"), "position_id" to JsonPrimitive(positionId)))
        return setIn("buttons", key, gesture, binding).setIn("enabled", key, gesture, JsonPrimitive(true))
    }

    /** ERG + and − touch the button this many times per press (navigation.intensity_clicks). */
    val intensityClicks get() = (obj("navigation")["intensity_clicks"] as? JsonPrimitive)?.intOrNull?.coerceIn(1, 10) ?: 1

    // --- Configurations, each tied to a riding app (swift_click/core/profiles.py) ---
    data class Profile(val id: String, val name: String, val app: String, val used: Int, val isDefault: Boolean)

    val activeProfileId get() = text("profile")

    fun profiles(app: String? = null): List<Profile> = obj("profiles").mapNotNull { (id, element) ->
        val p = element.jsonObject
        Profile(id, p["name"]?.jsonPrimitive?.content ?: "", p["app"]?.jsonPrimitive?.content ?: "",
            p["used"]?.jsonPrimitive?.intOrNull ?: 0, p["default"]?.jsonPrimitive?.booleanOrNull == true)
    }.filter { app == null || it.app == app }

    private fun assignments() = mapOf("buttons" to json.getValue("buttons"), "enabled" to json.getValue("enabled"))

    private fun storeActive(): Settings {
        val profiles = obj("profiles")
        val active = profiles[activeProfileId]?.jsonObject ?: return this
        return with("profiles" to JsonObject(profiles + (activeProfileId to JsonObject(active + assignments()))))
    }

    private fun nextUse() = 1 + (profiles().maxOfOrNull { it.used } ?: 0)

    private fun unassigned() = Keys.ALL.all { key -> Gesture.entries.all { binding(key, it).isNone } }

    /** The assignments a new rider starts with for app. */
    fun defaultsFor(app: String): Map<String, JsonElement> {
        var start = defaults()
        for (layer in listOf(SHARED_DEFAULTS, APP_DEFAULTS[app].orEmpty())) {
            for ((key, gestures) in layer) for ((gesture, action) in gestures) start = start.assign(key, Gesture.of(gesture), action)
        }
        if (model == "click_v1") {
            start = Gesture.entries.fold(start) { s, g -> s.setIn("buttons", "plus", g, JsonPrimitive("none")).enable("plus", g, g == Gesture.SHORT) }
                .assign("plus", Gesture.SHORT, "shift_up")
        }
        return start.assignments()
    }

    /** Current assignments usable with app: actions only another app understands are cleared. */
    private fun adapted(app: String): Map<String, JsonElement> {
        val buttons = obj("buttons").mapValues { (_, gestures) ->
            JsonObject(gestures.jsonObject.mapValues { (_, b) -> if (RidingApp.supports(app, bindingOf(b).action)) b else JsonPrimitive("none") })
        }
        return mapOf("buttons" to JsonObject(buttons), "enabled" to json.getValue("enabled"))
    }

    /** A new configuration made active, from [start] or the current assignments usable with app. */
    fun createProfile(name: String, app: String, start: Map<String, JsonElement>? = null, default: Boolean = false): Pair<Settings, String> {
        require(app in RidingApp.APPS)
        if (name.trim().length !in 1..PROFILE_NAME_MAX) throw SettingsError("Configuration name required (40 characters maximum)")
        val base = storeActive()
        val id = UUID.randomUUID().toString()
        val begin = start ?: if (base.unassigned()) base.defaultsFor(app) else base.adapted(app)
        val profile = mutableMapOf<String, JsonElement>("name" to JsonPrimitive(name.trim()), "app" to JsonPrimitive(app),
            "used" to JsonPrimitive(base.nextUse()))
        profile += begin
        if (default) profile["default"] = JsonPrimitive(true)
        return Settings(JsonObject(base.json + begin + mapOf("profiles" to JsonObject(base.obj("profiles") + (id to JsonObject(profile))),
            "profile" to JsonPrimitive(id)))) to id
    }

    fun activateProfile(id: String): Settings {
        val base = storeActive()
        val target = base.obj("profiles")[id]?.jsonObject ?: throw SettingsError("This configuration no longer exists.")
        val used = target + ("used" to JsonPrimitive(base.nextUse()))
        return Settings(JsonObject(base.json + mapOf("buttons" to target.getValue("buttons"), "enabled" to target.getValue("enabled"),
            "profiles" to JsonObject(base.obj("profiles") + (id to JsonObject(used))), "profile" to JsonPrimitive(id))))
    }

    /** The configuration to ride app with: the last one used with it, or its ready-to-ride default. */
    fun forApp(app: String): Settings {
        val latest = profiles(app).maxByOrNull { it.used } ?: return createProfile(RidingApp.NAMES.getValue(app), app, defaultsFor(app), default = true).first
        return if (latest.id == activeProfileId) this else activateProfile(latest.id)
    }

    /** A renamed configuration is the rider's own: a built-in one stops showing as "Default". */
    fun renameProfile(id: String, name: String): Settings {
        if (name.trim().length !in 1..PROFILE_NAME_MAX) throw SettingsError("Configuration name required (40 characters maximum)")
        val profiles = obj("profiles")
        val profile = profiles[id]?.jsonObject ?: throw SettingsError("This configuration no longer exists.")
        return with("profiles" to JsonObject(profiles + (id to JsonObject(profile - "default" + ("name" to JsonPrimitive(name.trim()))))))
    }

    /** Each app keeps at least one; deleting the active one switches to the last one used with its app. */
    fun deleteProfile(id: String): Settings {
        val profile = profiles().firstOrNull { it.id == id } ?: throw SettingsError("This configuration no longer exists.")
        val same = profiles(profile.app).filter { it.id != id }
        if (same.isEmpty()) throw SettingsError("Keep at least one configuration.")
        val switched = if (id == activeProfileId) activateProfile(same.maxBy { it.used }.id) else this
        return switched.with("profiles" to JsonObject(switched.obj("profiles") - id))
    }
}
