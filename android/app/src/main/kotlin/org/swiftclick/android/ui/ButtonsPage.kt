package org.swiftclick.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.VolumeDown
import androidx.compose.material.icons.automirrored.outlined.VolumeOff
import androidx.compose.material.icons.automirrored.outlined.VolumeUp
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.DesktopWindows
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.ExpandMore
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.SkipNext
import androidx.compose.material.icons.outlined.SkipPrevious
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay
import org.swiftclick.android.ride.RideSession
import org.swiftclick.core.Actions
import org.swiftclick.core.Gesture
import org.swiftclick.core.RidingApp
import org.swiftclick.core.Settings

private val GESTURE_NAMES = mapOf(Gesture.SHORT to "Simple", Gesture.DOUBLE to "Double", Gesture.LONG to "Long", Gesture.HOLD to "Continuous hold")
private val GESTURE_CAPTIONS = mapOf(Gesture.SHORT to "Simple", Gesture.DOUBLE to "Double", Gesture.LONG to "Long", Gesture.HOLD to "Hold")

/** desktop.py COLORS, and the Di2's own badges (di2_diagram.py). */
private val KEY_COLORS = mapOf(
    "y" to Color(0xFF00A8DF), "z" to Color(0xFFFF7048), "a" to Color(0xFF5F9A2E), "b" to Color(0xFFF64098),
    "plus" to Color(0xFF253246), "minus" to Color(0xFF253246),
)
private val DI2_BADGES = mapOf("di2_left_outer" to "L1", "di2_left_inner" to "L2", "di2_left_hood" to "LH",
    "di2_right_outer" to "R1", "di2_right_inner" to "R2", "di2_right_hood" to "RH",
    "di2_ch1" to "Ch1", "di2_ch2" to "Ch2", "di2_ch3" to "Ch3", "di2_ch4" to "Ch4")

private val MEDIA_ICONS: Map<String, ImageVector> = mapOf(
    "volume_up" to Icons.AutoMirrored.Outlined.VolumeUp, "volume_down" to Icons.AutoMirrored.Outlined.VolumeDown,
    "volume_mute" to Icons.AutoMirrored.Outlined.VolumeOff, "media_play_pause" to Icons.Outlined.PlayArrow,
    "media_previous" to Icons.Outlined.SkipPrevious, "media_next" to Icons.Outlined.SkipNext,
)

@Composable
fun KeyBadge(key: String, lit: Boolean = false) {
    val p = palette
    val di2 = key.startsWith("di2_")
    val fill = if (di2) (if (p.dark) Color(0xFF60708F) else Color(0xFF253246)) else KEY_COLORS.getValue(key)
    val ink = if (di2 || key == "plus" || key == "minus") Color.White else Color(0xFF101822)
    Box(
        Modifier.size(width = if (di2) 40.dp else 32.dp, height = 32.dp).clip(RoundedCornerShape(9.dp)).background(fill)
            .border(if (lit) 3.dp else 0.dp, if (lit) p.accent else Color.Transparent, RoundedCornerShape(9.dp)),
        contentAlignment = Alignment.Center,
    ) {
        Text(if (di2) tr(DI2_BADGES.getValue(key)) else tr(RideSession.keyLabel(key)), color = ink,
            fontWeight = FontWeight.Bold, style = MaterialTheme.typography.labelLarge)
    }
}

@Composable
fun ButtonsPage() {
    val session = LocalSession.current
    val p = palette
    val settings by session.settings.collectAsStateWithLifecycle()
    val app = session.ridingApp ?: RidingApp.MYWHOOSH
    var lit by remember { mutableStateOf(emptySet<String>()) }
    var picking by remember { mutableStateOf<Pair<String, Gesture>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var managing by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        while (true) {
            lit = session.lit()
            delay(80)
        }
    }

    Page(tr("Buttons")) {
        Configurations(settings, app) { error = it }
        error?.let { ErrorText(it) }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            SecondaryButton(tr(if (managing) "Done" else "Manage presses"), { managing = !managing },
                icon = if (managing) Icons.Outlined.Check else Icons.Outlined.Tune)
        }
        if (managing) Muted(tr("A double press waits a moment to tell it from a single one: leave Double off where you do not need it."), small = true)

        val keys = settings.activeKeys()
        if (keys.isEmpty()) Muted(tr("Choose a controller on the Controller page."))
        if (settings.usesClick) {
            Box(Modifier.fillMaxWidth().padding(vertical = 4.dp), contentAlignment = Alignment.Center) {
                Picture(if (settings.model == "click_v1") "click-v1.png" else "click-right.png", Modifier.height(130.dp))
            }
        }
        for (key in keys) {
            if (settings.usesClick && settings.usesDi2 && key == keys.firstOrNull { it.startsWith("di2_") }) {
                Box(Modifier.fillMaxWidth().padding(top = 8.dp, bottom = 4.dp), contentAlignment = Alignment.Center) {
                    Picture(if (p.dark) "di2-levers-dark.png" else "di2-levers.png", Modifier.height(120.dp))
                }
            } else if (!settings.usesClick && key == keys.first()) {
                Box(Modifier.fillMaxWidth().padding(vertical = 4.dp), contentAlignment = Alignment.Center) {
                    Picture(if (p.dark) "di2-levers-dark.png" else "di2-levers.png", Modifier.height(120.dp))
                }
            }
            KeyCard(key, settings, app, pressed = key in lit, managing = managing) { gesture -> picking = key to gesture }
        }
    }

    picking?.let { (key, gesture) ->
        ActionPicker(key, app, gesture, current = settings.binding(key, gesture).action, onDismiss = { picking = null }) { action ->
            session.save { it.assign(key, gesture, action) }
            picking = null
        }
    }
}

@Composable
private fun Configurations(settings: Settings, app: String, onError: (String) -> Unit) {
    val session = LocalSession.current
    val p = palette
    val profiles = settings.profiles(app)
    val current = profiles.firstOrNull { it.id == settings.activeProfileId }
    var menu by remember { mutableStateOf(false) }
    var naming by remember { mutableStateOf<String?>(null) }  // "new" or "rename"
    var name by remember { mutableStateOf("") }
    val defaultLabel = tr("Default")

    Card(padding = androidx.compose.foundation.layout.PaddingValues(horizontal = 14.dp, vertical = 12.dp), spacing = 8.dp) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Picture(APP_PICTURES.getValue(app), Modifier.size(26.dp))
            Column(Modifier.weight(1f)) {
                Muted(tr("Configuration"), small = true)
                Box {
                    Row(Modifier.clip(RoundedCornerShape(8.dp)).clickable { menu = true }.padding(vertical = 2.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Text(current?.let { if (it.isDefault) defaultLabel else it.name } ?: "—",
                            style = MaterialTheme.typography.titleMedium, color = p.text, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Icon(Icons.Outlined.ExpandMore, null, tint = p.muted)
                    }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        for (profile in profiles) {
                            DropdownMenuItem(text = { Text(if (profile.isDefault) defaultLabel else profile.name) }, onClick = {
                                menu = false
                                session.save { it.activateProfile(profile.id) }
                            })
                        }
                    }
                }
            }
            IconAction(Icons.Outlined.Add, tr("New")) { name = ""; naming = "new" }
            IconAction(Icons.Outlined.Edit, tr("Rename"), enabled = current != null) { name = current!!.name; naming = "rename" }
            IconAction(Icons.Outlined.Delete, tr("Delete"), enabled = current != null && profiles.size > 1, danger = true) {
                try {
                    session.save { it.deleteProfile(current!!.id) }
                } catch (e: Exception) {
                    onError(session.tr(e.message ?: ""))
                }
            }
        }
    }

    naming?.let { mode ->
        AlertDialog(
            onDismissRequest = { naming = null },
            containerColor = p.surface,
            title = { Text(tr(if (mode == "new") "New configuration" else "Rename")) },
            text = {
                OutlinedTextField(value = name, singleLine = true, onValueChange = { name = it.take(Settings.PROFILE_NAME_MAX) },
                    label = { Text(tr("Name")) }, shape = RoundedCornerShape(10.dp))
            },
            confirmButton = {
                TextButton(enabled = name.isNotBlank(), onClick = {
                    try {
                        session.save { if (mode == "new") it.createProfile(name, app).first else it.renameProfile(current!!.id, name) }
                    } catch (e: Exception) {
                        onError(session.tr(e.message ?: ""))
                    }
                    naming = null
                }) { Text(tr("Save")) }
            },
            dismissButton = { TextButton(onClick = { naming = null }) { Text(tr("Cancel")) } },
        )
    }
}

@Composable
private fun IconAction(icon: ImageVector, label: String, enabled: Boolean = true, danger: Boolean = false, onClick: () -> Unit) {
    val p = palette
    Box(Modifier.size(38.dp).clip(RoundedCornerShape(10.dp)).background(p.subtle).clickable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center) {
        Icon(icon, label, Modifier.size(20.dp), tint = when { !enabled -> p.disabled; danger -> p.danger; else -> p.text })
    }
}

@Composable
private fun KeyCard(key: String, settings: Settings, app: String, pressed: Boolean, managing: Boolean, pick: (Gesture) -> Unit) {
    val session = LocalSession.current
    val p = palette
    val gestures = Gesture.entries.filter { managing || settings.enabled(key, it) }
    Card(selected = pressed, padding = androidx.compose.foundation.layout.PaddingValues(12.dp), spacing = 6.dp) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            KeyBadge(key)
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                if (key.startsWith("di2_")) Muted(tr(RideSession.keyLabel(key)), small = true)
                if (gestures.isEmpty()) Muted(tr("No press used"), small = true)
                for (gesture in gestures) {
                    val enabled = settings.enabled(key, gesture)
                    val action = settings.binding(key, gesture).action
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (managing) Switch(checked = enabled, onCheckedChange = { on -> session.save { it.enable(key, gesture, on) } },
                            colors = SwitchDefaults.colors(checkedTrackColor = p.accent, checkedThumbColor = p.onAccent,
                                uncheckedTrackColor = p.subtle, uncheckedBorderColor = p.strongBorder, uncheckedThumbColor = p.strongBorder))
                        Text(tr(GESTURE_CAPTIONS.getValue(gesture)), Modifier.width(56.dp), style = MaterialTheme.typography.bodySmall,
                            color = p.muted, maxLines = 1)
                        Assignment(
                            actionLabel(action, app), { pick(gesture) }, Modifier.weight(1f),
                            icon = { ActionIcon(action, app) },
                            dimmed = !enabled || action == "none", warning = action !in Actions.ANDROID,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun ActionIcon(action: String, app: String) {
    val p = palette
    when {
        action in Actions.RIDING -> Picture(APP_PICTURES.getValue(app), Modifier.size(18.dp))
        action in MEDIA_ICONS -> Icon(MEDIA_ICONS.getValue(action), null, Modifier.size(18.dp), tint = p.muted)
        action !in Actions.ANDROID -> Icon(Icons.Outlined.DesktopWindows, null, Modifier.size(18.dp), tint = p.danger)
    }
}

@Composable
private fun actionLabel(action: String, app: String): String {
    val label = tr(Actions.label(action, app))
    return if (action in Actions.ANDROID) label else "$label (${tr("computer only")})"
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ActionPicker(key: String, app: String, gesture: Gesture, current: String, onDismiss: () -> Unit, choose: (String) -> Unit) {
    val p = palette
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = p.surface) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(start = 16.dp, end = 16.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.padding(bottom = 8.dp)) {
                KeyBadge(key)
                Text(tr(GESTURE_NAMES.getValue(gesture)), style = MaterialTheme.typography.titleLarge, color = p.text)
            }
            PickerRow(tr("None"), current == "none", null) { choose("none") }
            val groups = listOf(
                RidingApp.NAMES.getValue(app) to Actions.RIDING.filter { RidingApp.supports(app, it) },
                tr("Media") to Actions.MEDIA,
            )
            for ((title, actions) in groups) {
                val allowed = actions.filter { Actions.allowed(gesture, it) }
                if (allowed.isEmpty()) continue
                Text(title, Modifier.padding(start = 4.dp, top = 14.dp, bottom = 4.dp),
                    style = MaterialTheme.typography.labelMedium, color = p.muted)
                for (action in allowed) PickerRow(tr(Actions.label(action, app)), current == action, { ActionIcon(action, app) }) { choose(action) }
            }
        }
    }
}

@Composable
private fun PickerRow(label: String, selected: Boolean, icon: (@Composable () -> Unit)?, onClick: () -> Unit) {
    val p = palette
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(if (selected) p.selection else Color.Transparent)
            .border(1.dp, if (selected) p.accent else Color.Transparent, RoundedCornerShape(10.dp))
            .clickable(onClick = onClick).padding(horizontal = 12.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Box(Modifier.size(20.dp), contentAlignment = Alignment.Center) { icon?.invoke() }
        Text(label, color = p.text, style = MaterialTheme.typography.bodyLarge,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal)
    }
}
