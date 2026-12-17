package org.swiftclick.android.ui

import android.annotation.SuppressLint
import android.content.Intent
import android.net.Uri
import android.os.PowerManager
import android.provider.Settings as AndroidSettings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import org.swiftclick.core.Settings
import org.swiftclick.core.Timings
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter

private val MAC = Regex("([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")

@SuppressLint("BatteryLife")
@Composable
fun SettingsPage(appearance: Appearance) {
    val session = LocalSession.current
    val context = LocalContext.current
    val settings by session.settings.collectAsStateWithLifecycle()
    val active by session.active.collectAsStateWithLifecycle()
    var message by remember { mutableStateOf<Pair<String, Boolean>?>(null) }

    val export = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        message = try {
            context.contentResolver.openOutputStream(uri, "wt")!!.use {
                it.write(session.settings.value.toBackup(OffsetDateTime.now().format(DateTimeFormatter.ISO_OFFSET_DATE_TIME)).toByteArray())
            }
            session.tr("Backup saved") to false
        } catch (e: Exception) {
            (e.message ?: e.javaClass.simpleName) to true
        }
    }
    val restore = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        message = try {
            val text = context.contentResolver.openInputStream(uri)!!.use { input ->
                val limit = 16 * 1024 * 1024
                val bytes = java.io.ByteArrayOutputStream()
                val chunk = ByteArray(64 * 1024)
                while (true) {
                    val n = input.read(chunk)
                    if (n < 0) break
                    bytes.write(chunk, 0, n)
                    if (bytes.size() > limit) throw IllegalArgumentException("The backup is too large.")
                }
                bytes.toByteArray().decodeToString()
            }
            var restored = Settings.parse(text)
            // Windows saves a controller's MAC address, which Android uses too; a Mac saves its own
            // identifier for it: then the phone finds the controller again with Find.
            if (!MAC.matches(restored.address)) restored = restored.forgetClick()
            if (!MAC.matches(restored.di2Address)) restored = restored.forgetDi2()
            session.restore(restored)
            session.tr("Settings restored") to false
        } catch (e: Exception) {
            session.tr(e.message ?: e.javaClass.simpleName) to true
        }
    }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Section(tr("Appearance")) {
            Text(tr("Language"), style = MaterialTheme.typography.labelLarge)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for ((code, label) in listOf("en" to "English", "fr" to "Français")) {
                    FilterChip(selected = appearance.language == code, onClick = {
                        session.language = code
                        appearance.language = code
                    }, label = { Text(label) })
                }
            }
            Text(tr("Theme"), style = MaterialTheme.typography.labelLarge)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for ((mode, label) in listOf("system" to "System", "light" to "Light", "dark" to "Dark")) {
                    FilterChip(selected = appearance.theme == mode, onClick = {
                        session.theme = mode
                        appearance.theme = mode
                    }, label = { Text(tr(label)) })
                }
            }
        }

        Section(tr("Gesture timings")) {
            val timings = settings.timings
            fun change(updated: Timings) = try {
                session.save { it.withTimings(updated) }
            } catch (e: Exception) {
                message = session.tr(e.message ?: "") to true
            }
            Timing(tr("Double"), timings.doubleMs, Settings.TIMING_LIMITS.getValue("double_ms")) { change(timings.copy(doubleMs = it)) }
            Timing(tr("Long"), timings.longMs, Settings.TIMING_LIMITS.getValue("long_ms")) {
                change(timings.copy(longMs = it, holdMs = maxOf(timings.holdMs, it + 100)))
            }
            Timing(tr("Continuous hold"), timings.holdMs, Settings.TIMING_LIMITS.getValue("hold_ms")) {
                change(timings.copy(holdMs = maxOf(it, timings.longMs + 100)))
            }
            Timing(tr("Volume repeat"), timings.volumeRepeatMs, Settings.TIMING_LIMITS.getValue("volume_repeat_ms")) {
                change(timings.copy(volumeRepeatMs = it))
            }
            TextButton(onClick = { change(Timings()) }) { Text(tr("Restore defaults")) }
        }

        Section(tr("Keep the Click V2 awake")) {
            Hint(tr("The right Click V2 sleeps after a minute without a press. Swift Click restarts its Bluetooth link before that, without a firmware write."))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for ((value, label) in listOf(0 to "Off", 30 to "30 s", 45 to "45 s", 55 to "55 s")) {
                    FilterChip(selected = settings.idleRecoveryS == value, onClick = {
                        session.save { Settings.validate(kotlinx.serialization.json.JsonObject(it.json +
                            ("idle_recovery_s" to kotlinx.serialization.json.JsonPrimitive(value)))) }
                    }, label = { Text(tr(label)) })
                }
            }
        }

        Section(tr("Battery")) {
            val power = context.getSystemService(PowerManager::class.java)
            val exempt = power.isIgnoringBatteryOptimizations(context.packageName)
            Hint(tr(if (exempt) "Battery optimisation is off for Swift Click: rides keep going with the screen off."
                    else "Turn battery optimisation off for Swift Click so Android does not stop a ride with the screen off."))
            if (!exempt) OutlinedButton(onClick = {
                context.startActivity(Intent(AndroidSettings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                    Uri.parse("package:${context.packageName}")))
            }) { Text(tr("Allow")) }
        }

        Section(tr("Backup")) {
            Hint(tr("The same file as Swift Click on Windows and Mac: restore a computer's backup here, or this phone's on a computer."))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { export.launch("swift-click-backup.json") }) { Text(tr("Export")) }
                OutlinedButton(enabled = !active, onClick = { restore.launch(arrayOf("application/json", "text/plain", "*/*")) }) {
                    Text(tr("Restore"))
                }
            }
            message?.let { (text, error) ->
                Text(text, color = if (error) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun Timing(label: String, value: Int, range: IntRange, change: (Int) -> Unit) {
    var position by remember(value) { mutableFloatStateOf(value.toFloat()) }
    Text("$label · ${position.toInt()} ms", style = MaterialTheme.typography.bodyMedium)
    Slider(value = position, valueRange = range.first.toFloat()..range.last.toFloat(),
        onValueChange = { position = it }, onValueChangeFinished = { change((position / 10).toInt() * 10) })
}
