package org.swiftclick.android.ui

import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.outlined.CheckCircle
import android.annotation.SuppressLint
import android.content.Intent
import android.content.res.Configuration
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import java.util.Locale
import android.net.Uri
import android.os.PowerManager
import android.provider.Settings as AndroidSettings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.BatteryChargingFull
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.Upload
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import org.swiftclick.core.Settings
import org.swiftclick.android.screen.MediaAccess
import org.swiftclick.android.screen.TouchService
import androidx.compose.material.icons.outlined.Delete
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
    val stopping by session.stopping.collectAsStateWithLifecycle()
    val open = rememberOpen()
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

    Page(tr("Settings")) {
        SettingsCard(tr("Appearance")) {
            SettingRow(tr("Theme")) {
                Choices(listOf("light" to tr("Light"), "dark" to tr("Dark"), "system" to tr("System")), appearance.theme) { mode ->
                    session.theme = mode
                    appearance.theme = mode
                }
            }
            SettingRow(tr("Language")) {
                Choices(listOf("en" to "English", "fr" to "Français"), appearance.language) { code ->
                    session.language = code
                    appearance.language = code
                }
            }
        }

        SettingsCard(tr("Timings")) {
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
            SecondaryButton(tr("Reset"), { change(Timings()) }, icon = Icons.Outlined.Refresh)
        }

        SettingsCard(tr("Keep the Click V2 awake")) {
            Muted(tr("The right Click V2 sleeps after a minute without a press. Swift Click restarts its Bluetooth link before that, without a firmware write."), small = true)
            Choices(listOf(0 to tr("Off"), 30 to "30 s", 45 to "45 s", 55 to "55 s"), settings.idleRecoveryS) { value ->
                session.save { Settings.validate(kotlinx.serialization.json.JsonObject(it.json +
                    ("idle_recovery_s" to kotlinx.serialization.json.JsonPrimitive(value)))) }
            }
            Divider()
            // The firmware-update session, as on the computer: only after the warning, and for 1.2.0 only.
            val click by session.click.status.collectAsStateWithLifecycle()
            var allowed by remember { mutableStateOf(session.click.keepAwakeAllowed) }
            var warning by remember { mutableStateOf(false) }
            Toggle(tr("Keep awake"), allowed, { on -> if (on) warning = true else { session.click.setKeepAwake(false); allowed = false } },
                hint = click.keepAwake.takeIf { it.isNotEmpty() }?.let { tr(it) }
                    ?: tr("Right Click V2, firmware 1.2.0. Keeps the link without restarting it every minute."))
            if (warning) androidx.compose.material3.AlertDialog(
                onDismissRequest = { warning = false },
                title = { Text(tr("Keep awake")) },
                text = { Text(listOf("Right Click V2, firmware 1.2.0.",
                    "This mode uses the firmware-update mechanism and can erase the secondary firmware slot.",
                    "It opens a new session every three minutes; if one cannot be opened, preventive reconnection takes over.",
                    "Long-term wear is unknown. Enable this mode?").joinToString("\n\n") { session.tr(it) },
                    Modifier.verticalScroll(rememberScrollState())) },
                confirmButton = { androidx.compose.material3.TextButton({
                    warning = false; session.click.setKeepAwake(true); allowed = true }) { Text(tr("Enable")) } },
                dismissButton = { androidx.compose.material3.TextButton({ warning = false }) { Text(tr("Cancel")) } },
            )
        }

        SettingsCard(tr("Battery")) {
            val power = context.getSystemService(PowerManager::class.java)
            // Read again each time the page comes back from Android's dialog.
            var exempt by remember { mutableStateOf(power.isIgnoringBatteryOptimizations(context.packageName)) }
            LifecycleResumeEffect(Unit) {
                exempt = power.isIgnoringBatteryOptimizations(context.packageName)
                onPauseOrDispose { }
            }
            if (exempt) Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.Top) {
                androidx.compose.material3.Icon(Icons.Outlined.CheckCircle, null, Modifier.size(20.dp), tint = palette.success)
                Text(tr("Battery optimisation is off for Swift Click: rides keep going with the screen off."),
                    Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, color = palette.text)
            }
            else {
                Muted(tr("Turn battery optimisation off for Swift Click so Android does not stop a ride with the screen off."))
                PrimaryButton(tr("Allow"), {
                    open(Intent(AndroidSettings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                        Uri.parse("package:${context.packageName}")))
                }, icon = Icons.Outlined.BatteryChargingFull)
            }
        }

        ScreenActionsCard()

        SettingsCard(tr("Backup")) {
            Muted(tr("The same file as Swift Click on Windows and Mac: restore a computer's backup here, or this phone's on a computer."), small = true)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                SecondaryButton(tr("Export"), { export.launch("swift-click-backup.json") }, icon = Icons.Outlined.Upload)
                SecondaryButton(tr("Restore"), { restore.launch(arrayOf("application/json", "text/plain", "*/*")) },
                    enabled = !active && !stopping, icon = Icons.Outlined.Download)
            }
            // Coming back from a search in Android's file picker, the keyboard still hides the dock for a
            // moment; the dock then comes back over the result, so it is scrolled into view after that.
            val reveal = remember { BringIntoViewRequester() }
            val typing = WindowInsets.ime.getBottom(LocalDensity.current) > 0
            LaunchedEffect(message, typing) {
                if (message == null || typing) return@LaunchedEffect
                withFrameNanos { }
                reveal.bringIntoView()
            }
            message?.let { (text, error) ->
                Box(Modifier.bringIntoViewRequester(reveal)) { if (error) ErrorText(text) else StateText(text, on = true) }
            }
        }
    }
}

@Composable
private fun SettingsCard(title: String, content: @Composable ColumnScope.() -> Unit) {
    Card(spacing = 14.dp) {
        Text(title, style = MaterialTheme.typography.titleLarge, color = palette.text)
        content()
    }
}

@Composable
private fun Timing(label: String, value: Int, range: IntRange, change: (Int) -> Unit) {
    // A refused or limited change leaves the value as it was: the slider then goes back to it.
    var changes by remember { mutableIntStateOf(0) }
    var position by remember(value, changes) { mutableFloatStateOf(value.toFloat()) }
    val p = palette
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(label, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge, color = p.text)
            Pill("${position.toInt() / 10 * 10} ms")
        }
        Slider(value = position, valueRange = range.first.toFloat()..range.last.toFloat(),
            onValueChange = { position = it }, onValueChangeFinished = { change((position / 10).toInt() * 10); changes++ },
            modifier = Modifier.semantics { contentDescription = label },
            colors = SliderDefaults.colors(thumbColor = p.accent, activeTrackColor = p.accent, inactiveTrackColor = p.subtle,
                activeTickColor = p.accent, inactiveTickColor = p.subtle))
    }
}

/** Screen actions (accessibility service), video seek (notification access) and the saved positions. */
@Composable
private fun ScreenActionsCard() {
    val session = LocalSession.current
    val context = LocalContext.current
    val settings by session.settings.collectAsStateWithLifecycle()
    var touch by remember { mutableStateOf(TouchService.enabled(context)) }
    var media by remember { mutableStateOf(MediaAccess.granted(context)) }
    var disclosing by remember { mutableStateOf(false) }
    val open = rememberOpen()
    LifecycleResumeEffect(Unit) {
        touch = TouchService.enabled(context)
        media = MediaAccess.granted(context)
        onPauseOrDispose { }
    }
    SettingsCard(tr("Riding app on this phone")) {
        Muted(tr("When MyWhoosh runs on this phone, Swift Click can touch its junction arrows, ERG + and − and positions you save, and seek a video playing on the phone."), small = true)
        Granted(tr("Screen actions"), touch, tr("Turn on")) { disclosing = true }
        Granted(tr("Video seek"), media, tr("Allow")) {
            open(Intent(AndroidSettings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
        }
        if (!media) Muted(tr("Video seek needs what Android calls notification access. Swift Click uses it only to find the video being played; it does not read your notifications."), small = true)
        if (!touch || !media) Muted(tr("If Android says the setting is restricted: App info › ⋮ › Allow restricted settings, then try again."), small = true)
        val positions = settings.positions().filter { it.device == Settings.ANDROID_SCREEN }
        if (positions.isNotEmpty()) {
            Divider()
            Text(tr("Saved positions"), style = MaterialTheme.typography.labelMedium, color = palette.muted)
            for (point in positions) Row(verticalAlignment = Alignment.CenterVertically) {
                Text(point.name, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, color = palette.text)
                Text("${point.x}, ${point.y}", style = MaterialTheme.typography.labelMedium, color = palette.muted)
                androidx.compose.material3.IconButton({ session.save { it.deletePosition(point.id) } }) {
                    androidx.compose.material3.Icon(Icons.Outlined.Delete, tr("Delete"), tint = palette.danger)
                }
            }
        }
    }
    if (disclosing) androidx.compose.material3.AlertDialog(
        onDismissRequest = { disclosing = false },
        title = { Text(tr("Screen actions")) },
        text = {
            // In the language chosen in the app, which may not be the phone's.
            val chosen = Configuration(LocalConfiguration.current).apply { setLocale(Locale.forLanguageTag(session.language)) }
            Text(context.createConfigurationContext(chosen).getString(org.swiftclick.android.R.string.touch_service_description),
                Modifier.verticalScroll(rememberScrollState()))
        },
        confirmButton = {
            androidx.compose.material3.TextButton({
                disclosing = false
                open(Intent(AndroidSettings.ACTION_ACCESSIBILITY_SETTINGS))
            }) { Text(tr("Continue")) }
        },
        dismissButton = { androidx.compose.material3.TextButton({ disclosing = false }) { Text(tr("Cancel")) } },
    )
}

@Composable
private fun Granted(label: String, on: Boolean, action: String, grant: () -> Unit) {
    val state = @Composable { place: Modifier ->
        Column(place) {
            Text(label, style = MaterialTheme.typography.bodyLarge, color = palette.text)
            StateText(tr(if (on) "On" else "Off"), on = on, small = true)
        }
    }
    if (isTight()) Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        state(Modifier.fillMaxWidth())
        if (!on) SecondaryButton(action, grant)
    } else Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        state(Modifier.weight(1f))
        if (!on) SecondaryButton(action, grant)
    }
}
