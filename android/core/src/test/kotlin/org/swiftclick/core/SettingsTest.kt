package org.swiftclick.core

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class SettingsTest {
    private fun desktop() = javaClass.getResource("/desktop-backup.json")!!.readText()

    @Test fun defaultsRoundTrip() {
        val settings = Settings.defaults()
        val again = Settings.parse(settings.toText())
        assertEquals(settings.json, again.json)
        assertEquals(Timings(), again.timings)
        assertEquals(listOf("a", "b", "y", "z", "plus"), again.activeKeys())
    }

    /** A backup exported by Swift Click 4.3 on a computer (written by the Python code). */
    @Test fun aDesktopBackupIsReadAndKeptWhole() {
        val settings = Settings.parse(desktop())
        assertEquals("shift_up", settings.binding("y", Gesture.SHORT).action)
        assertEquals("capture_screenshot", settings.binding("plus", Gesture.DOUBLE).action)
        assertEquals(1, settings.profiles(RidingApp.MYWHOOSH).size)
        assertTrue(settings.profiles().single().isDefault)
        // Keys only the computer uses come back unchanged in an Android backup.
        val back = Settings.parse(settings.toBackup("2026-12-17T11:00:00Z"))
        assertEquals(settings.json["windows"], back.json["windows"])
        assertEquals(settings.json, back.json)
    }

    @Test fun oldOrBrokenFilesAreRefused() {
        val five = Settings.defaults().json.toMutableMap().apply { put("schema", JsonPrimitive(5)) }
        assertThrows(SettingsError::class.java) { Settings.validate(kotlinx.serialization.json.JsonObject(five)) }
        assertThrows(SettingsError::class.java) { Settings.parse("not json") }
        assertThrows(SettingsError::class.java) { Settings.parse("""{"format":"swift-click-backup","version":2}""") }
        val badHold = Settings.defaults().assign("y", Gesture.HOLD, "volume_up").toText().replace("\"volume_up\"", "\"shift_up\"")
        assertThrows(SettingsError::class.java) { Settings.parse(badHold) }
    }

    /** A file from a newer Swift Click on the computer keeps its new actions, live or in a stored configuration. */
    @Test fun actionsOfANewerVersionAreKept() {
        val (settings, first) = Settings.defaults().assign("y", Gesture.LONG, "obc_pause").createProfile("One", RidingApp.MYWHOOSH)
        val (two, _) = settings.createProfile("Two", RidingApp.MYWHOOSH)
        val newer = Settings.parse(two.toText().replace("\"obc_pause\"", "\"future_action\""))
        assertEquals("future_action", newer.binding("y", Gesture.LONG).action)
        val chosen = Settings.parse(newer.activateProfile(first).toText())
        assertEquals("future_action", chosen.binding("y", Gesture.LONG).action)
        assertFalse("future_action" in Actions.ANDROID)
        assertThrows(SettingsError::class.java) { chosen.assign("y", Gesture.LONG, "future_action") }
    }

    /** A stored configuration that could not be used is left out instead of breaking the file once chosen. */
    @Test fun aBrokenStoredConfigurationIsLeftOut() {
        val (settings, id) = Settings.defaults().createProfile("One", RidingApp.MYWHOOSH)
        val broken = settings.json + ("profiles" to kotlinx.serialization.json.JsonObject(mapOf(id to
            kotlinx.serialization.json.JsonObject(settings.json.getValue("profiles").jsonObject.getValue(id).jsonObject - "buttons"))))
        val read = Settings.validate(kotlinx.serialization.json.JsonObject(broken))
        assertTrue(read.profiles().isEmpty())
        assertEquals("", read.activeProfileId)
    }

    @Test fun assigningTurnsTheGestureOn() {
        val settings = Settings.defaults().assign("y", Gesture.LONG, "obc_pause")
        assertTrue(settings.enabled("y", Gesture.LONG))
        assertEquals(Binding("obc_pause"), settings.buttonMap().binding("y", Gesture.LONG))
        assertThrows(SettingsError::class.java) { settings.assign("y", Gesture.HOLD, "shift_up") }
    }

    @Test fun timingsAreChecked() {
        val settings = Settings.defaults().withTimings(Timings(longMs = 900, holdMs = 2000))
        assertEquals(900, Settings.parse(settings.toText()).timings.longMs)
        assertThrows(SettingsError::class.java) { settings.withTimings(Timings(longMs = 900, holdMs = 950)) }
        assertThrows(SettingsError::class.java) { settings.withTimings(Timings(doubleMs = 50)) }
    }

    @Test fun controllersAndDi2() {
        val settings = Settings.defaults().withDevices("both").withClick("AA:BB:CC:DD:EE:FF", "click_v1")
            .withDi2(address = "11:22:33:44:55:66", name = "RD-R8150", input = "dfly")
        assertEquals(listOf("plus", "minus") + Keys.DI2_CHANNELS, settings.activeKeys())
        assertThrows(SettingsError::class.java) { settings.withDi2(passkey = "12345") }
        assertEquals("", settings.forgetDi2().di2Address)
        assertEquals("", settings.forgetClick().address)
    }

    @Test fun aWiredDi2ShowsItsChannelsInButtonModeToo() {
        val settings = Settings.defaults().withDevices("di2")
        assertEquals(Keys.DI2_BUTTONS, settings.activeKeys())
        assertEquals(Keys.DI2_CHANNELS, settings.activeKeys(wired = true))
        assertEquals(Keys.DI2_CHANNELS, settings.withDi2(input = "dfly").activeKeys(wired = false))
    }

    @Test fun eachAppGetsAReadyToRideConfiguration() {
        var settings = Settings.defaults().forApp(RidingApp.TPV)
        assertEquals("obc_camera", settings.binding("z", Gesture.SHORT).action)
        assertEquals("shift_up", settings.binding("y", Gesture.SHORT).action)
        val tpv = settings.activeProfileId
        settings = settings.assign("y", Gesture.SHORT, "obc_pause").forApp(RidingApp.MYWHOOSH)
        assertEquals("whoosh_left", settings.binding("z", Gesture.HOLD).action)
        // Coming back to TPV brings back its configuration, with the change made before leaving.
        settings = settings.forApp(RidingApp.TPV)
        assertEquals(tpv, settings.activeProfileId)
        assertEquals("obc_pause", settings.binding("y", Gesture.SHORT).action)
    }

    @Test fun profilesAreCreatedRenamedAndDeleted() {
        var settings = Settings.defaults().forApp(RidingApp.INCYCLIST)
        val first = settings.activeProfileId
        assertThrows(SettingsError::class.java) { settings.deleteProfile(first) }
        val (withSecond, second) = settings.createProfile("Workouts", RidingApp.INCYCLIST)
        settings = withSecond
        assertEquals(second, settings.activeProfileId)
        settings = settings.renameProfile(first, "Rides")
        assertFalse(settings.profiles().first { it.id == first }.isDefault)
        settings = settings.deleteProfile(second)
        assertEquals(first, settings.activeProfileId)
        assertEquals(listOf("Rides"), settings.profiles().map { it.name })
    }

    @Test fun anotherAppsOwnActionsAreClearedInANewConfiguration() {
        val settings = Settings.parse(desktop()).assign("a", Gesture.SHORT, "junction_right")
        val (tpv, _) = settings.createProfile("TPV", RidingApp.TPV)
        assertEquals("none", tpv.binding("a", Gesture.SHORT).action)
        assertEquals(JsonPrimitive("junction_right"), settings.json["buttons"]!!.jsonObject["a"]!!.jsonObject["short"])
    }

    @Test fun clickV1DefaultsShiftOnPlusAndMinus() {
        val settings = Settings.defaults().withClick("", "click_v1").forApp(RidingApp.MYWHOOSH)
        assertEquals("shift_up", settings.binding("plus", Gesture.SHORT).action)
        assertEquals("shift_down", settings.binding("minus", Gesture.SHORT).action)
    }

    /** The first configuration is made for a V2, before any controller is met (profiles.py for_model). */
    @Test fun aClickV1FoundAfterTheFirstStartShiftsUpWithPlus() {
        val fresh = Settings.defaults().forApp(RidingApp.TPV).forApp(RidingApp.MYWHOOSH)
        assertEquals("media_play_pause", fresh.binding("plus", Gesture.SHORT).action)
        val found = fresh.withClick("AA:BB:CC:DD:EE:FF", "click_v1")
        assertEquals("shift_up", found.binding("plus", Gesture.SHORT).action)
        assertEquals("shift_up", found.forApp(RidingApp.TPV).binding("plus", Gesture.SHORT).action)
        assertEquals(found.json, Settings.parse(found.toText()).json)
        assertEquals("media_play_pause", fresh.withClick("AA:BB:CC:DD:EE:FF", "click_v2_right").binding("plus", Gesture.SHORT).action)
        // Changed by the rider: kept.
        val music = fresh.assign("minus", Gesture.SHORT, "media_next").withClick("AA:BB:CC:DD:EE:FF", "click_v1")
        assertEquals("media_play_pause", music.binding("plus", Gesture.SHORT).action)
        val mute = fresh.assign("plus", Gesture.LONG, "volume_mute").withClick("AA:BB:CC:DD:EE:FF", "click_v1")
        assertEquals("media_play_pause", mute.binding("plus", Gesture.SHORT).action)
    }

    /** Saved by an earlier version, on this phone or in a backup from a computer. */
    @Test fun aClickV1SavedWithoutAGearUpIsRepairedWhenRead() {
        fun saved(settings: Settings, devices: String = "click") = Settings.parse(settings.withDevices(devices).toText()
            .replace("\"click_v2_right\"", "\"click_v1\"")).binding("plus", Gesture.SHORT).action
        val phone = Settings.defaults().forApp(RidingApp.MYWHOOSH).withClick("AA:BB:CC:DD:EE:FF", "click_v2_right")
        val computer = Settings.parse(desktop()).withClick("AA:BB:CC:DD:EE:FF", "click_v2_right")
        assertEquals("capture_replay", computer.binding("plus", Gesture.LONG).action)
        assertEquals("shift_up", saved(phone))
        assertEquals("shift_up", saved(computer))
        // The Di2 shifts too: + may be left to the music on purpose.
        assertEquals("media_play_pause", saved(phone, "both"))
    }

    /** app.py choose_preferred_model. */
    @Test fun choosingAModelShowsItAndDropsTheOtherController() {
        val v1 = Settings.defaults().withPreferredModel("click_v1")
        assertEquals("click_v1", v1.model)
        assertEquals(listOf("plus", "minus").sorted(), v1.modelKeys().sorted())
        val saved = Settings.defaults().withClick("AA:BB:CC:DD:EE:FF", "click_v2_right")
        assertEquals("", saved.withPreferredModel("click_v1").address)
        assertEquals("AA:BB:CC:DD:EE:FF", saved.withPreferredModel("click_v2_right").address)
        assertEquals("AA:BB:CC:DD:EE:FF", saved.withPreferredModel("auto").address)
    }

    /** What only the computer carries out comes back unchanged, and is not offered here. */
    @Test fun computerActionsAreKeptButNotCarriedOut() {
        val point = """{"action": "mouse_position", "position_id": "p1"}"""
        val json = Settings.defaults().forApp(RidingApp.MYWHOOSH).assign("b", Gesture.LONG, "junction_left").toText()
        val saved = Json.parseToJsonElement(json).jsonObject
        val buttons = saved["buttons"]!!.jsonObject
        val touched = JsonObject(buttons + ("a" to JsonObject(buttons["a"]!!.jsonObject + ("long" to Json.parseToJsonElement(point)))))
        val settings = Settings.parse(JsonObject(saved + ("buttons" to touched)).toString())
        assertEquals("mouse_position", settings.binding("a", Gesture.LONG).action)
        assertEquals(JsonPrimitive("p1"), settings.binding("a", Gesture.LONG).extra["position_id"])
        assertEquals(settings.json, Settings.parse(settings.toText()).json)
        for (action in listOf("junction_left", "intensity_up", "mouse_position", "seek_forward")) assertFalse(action, action in Actions.ANDROID)
        assertTrue("capture_screenshot" in Actions.ANDROID)
        assertThrows(SettingsError::class.java) { settings.assign("a", Gesture.SHORT, "mouse_position") }
    }
}
