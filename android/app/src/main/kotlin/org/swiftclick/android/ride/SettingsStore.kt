package org.swiftclick.android.ride

import android.content.Context
import android.util.Log
import org.swiftclick.core.Settings
import java.io.File

/** controller.json in the app's private storage, replaced atomically. */
class SettingsStore(context: Context) {
    private val file = File(context.filesDir, "controller.json")

    /** The saved settings, defaults on a first launch; a damaged file is kept aside. */
    fun load(): Pair<Settings, String?> {
        if (!file.exists()) return Settings.defaults() to null
        return try {
            Settings.parse(file.readText()) to null
        } catch (e: Exception) {
            val kept = File(file.parentFile, "controller.invalid-${System.currentTimeMillis()}.json")
            file.renameTo(kept)
            Log.w("SwiftClick", "settings reset", e)
            Settings.defaults() to "Saved settings could not be read: defaults restored (${e.message})"
        }
    }

    fun save(settings: Settings) {
        val temporary = File(file.parentFile, "controller.json.tmp")
        temporary.outputStream().use {
            it.write(settings.toText().toByteArray())
            it.fd.sync()
        }
        if (!temporary.renameTo(file)) throw IllegalStateException("Settings could not be saved")
    }
}
