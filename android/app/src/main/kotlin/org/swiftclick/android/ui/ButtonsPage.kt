package org.swiftclick.android.ui

import androidx.compose.foundation.background
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.outlined.TouchApp
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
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
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.VolumeDown
import androidx.compose.material.icons.automirrored.outlined.VolumeOff
import androidx.compose.material.icons.automirrored.outlined.VolumeUp
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.TurnLeft
import androidx.compose.material.icons.outlined.TurnRight
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.Straight
import androidx.compose.material.icons.outlined.Remove
import androidx.compose.material.icons.outlined.Screenshot
import androidx.compose.material.icons.outlined.FiberManualRecord
import androidx.compose.material.icons.outlined.History
import androidx.compose.material.icons.outlined.FastRewind
import androidx.compose.material.icons.outlined.FastForward
import org.swiftclick.core.Binding
import org.swiftclick.core.ObcButtons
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
import org.swiftclick.android.ble.Di2Link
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

private val SCREEN_ICONS: Map<String, ImageVector> = mapOf(
    "junction_left" to Icons.Outlined.TurnLeft, "junction_straight" to Icons.Outlined.Straight,
    "junction_right" to Icons.Outlined.TurnRight, "junction_next" to Icons.Outlined.Refresh,
    "intensity_down" to Icons.Outlined.Remove,
    "intensity_up" to Icons.Outlined.Add, "capture_screenshot" to Icons.Outlined.Screenshot,
    "capture_record" to Icons.Outlined.FiberManualRecord, "capture_replay" to Icons.Outlined.History,
    "seek_back" to Icons.Outlined.FastRewind, "seek_forward" to Icons.Outlined.FastForward,
)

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

/** A button's zone on its photo, as fractions of the picture (site/index.html's spots for the Click V2). */
private data class Spot(val key: String, val x: Float, val y: Float, val w: Float, val h: Float = w, val round: Boolean = true)

private val CLICK_V2_SPOTS = listOf(
    Spot("y", .5f, .297f, .17f), Spot("z", .344f, .453f, .17f), Spot("a", .653f, .453f, .17f),
    Spot("b", .5f, .606f, .17f), Spot("plus", .5f, .811f, .15f),
)
private val CLICK_V1_SPOTS = listOf(
    Spot("plus", .505f, .335f, .36f, .29f, round = false), Spot("minus", .505f, .67f, .36f, .29f, round = false),
)
/** The order the desktop lists a lever's switches in: hood, then the two paddles. */
private val DI2_SWITCH_ORDER = listOf("hood", "outer", "inner")

@Composable
fun ButtonsPage() {
    val session = LocalSession.current
    val settings by session.settings.collectAsStateWithLifecycle()
    val app = session.ridingApp ?: RidingApp.MYWHOOSH
    var lit by remember { mutableStateOf(emptySet<String>()) }
    var picking by remember { mutableStateOf<Pair<String, Gesture>?>(null) }
    var aiming by remember { mutableStateOf<Pair<String, Gesture>?>(null) }
    val activity = androidx.activity.compose.LocalActivity.current
    var error by remember { mutableStateOf<String?>(null) }
    var managing by remember { mutableStateOf(false) }
    // Which controller is shown when both are used, the Click's chosen button and the Di2's lever.
    var device by rememberSaveable { mutableStateOf("click") }
    var clickKey by rememberSaveable { mutableStateOf<String?>(null) }
    var side by rememberSaveable { mutableStateOf("right") }
    var part by rememberSaveable { mutableStateOf("hood") }  // the hood button, or the two paddles
    // Each choice, by a touch or a press, scrolls the chosen button's actions into view.
    var chosen by remember { mutableIntStateOf(0) }
    val reveal = remember { BringIntoViewRequester() }
    LaunchedEffect(chosen) { if (chosen > 0) reveal.bringIntoView() }
    WhileShown {
        while (true) {
            lit = session.lit()
            delay(80)
        }
    }
    // A press on the controller brings its button up, as a tap on the photo does.
    LaunchedEffect(lit) {
        val key = lit.firstOrNull() ?: return@LaunchedEffect
        if (key.startsWith("di2_")) {
            device = "di2"
            if (!key.startsWith("di2_ch")) {
                side = key.split("_")[1]
                part = if (key.endsWith("_hood")) "hood" else "levers"
            }
        } else {
            device = "click"
            clickKey = key
        }
        chosen++
    }

    val di2 by session.di2.status.collectAsStateWithLifecycle()
    val shown = when {
        settings.usesClick && settings.usesDi2 -> device
        settings.usesDi2 -> "di2"
        else -> "click"
    }

    Page(tr("Buttons")) {
        Configurations(settings, app) { error = it }
        error?.let { ErrorText(it) }
        if (settings.usesClick && settings.usesDi2) {
            Choices(listOf("click" to "Zwift Click", "di2" to "Shimano Di2"), shown,
                leading = { Picture(if (it == "click") (if (settings.model == "click_v1") "click-v1.png" else "click-right.png") else if (palette.dark) "di2-lever-dark.png" else "di2-lever.png", Modifier.size(24.dp)) }) { device = it }
        }

        val keys = settings.activeKeys(wired = Di2Link.wiredUnit(di2.firmware, settings.di2Name))
        if (keys.isEmpty()) {
            Muted(tr("Choose a controller on the Controller page."))
            return@Page
        }
        val onPick = { key: String, gesture: Gesture -> picking = key to gesture }
        if (shown == "click") {
            val spots = if (settings.model == "click_v1") CLICK_V1_SPOTS else CLICK_V2_SPOTS
            val selected = clickKey?.takeIf { k -> spots.any { it.key == k } } ?: spots.first().key
            ControllerMap(if (settings.model == "click_v1") "click-v1.png" else "click-right.png", spots, selected, lit) { clickKey = it; chosen++ }
            KeyCard(selected, settings, app, pressed = selected in lit, managing = managing, onManage = { managing = !managing }, pick = onPick,
                modifier = Modifier.bringIntoViewRequester(reveal))
        } else {
            val dfly = keys.none { it.startsWith("di2_") && !it.startsWith("di2_ch") }
            if (dfly) {
                Di2Map(side = null, part = null, lit = lit) { _, _ -> }
                for (key in keys.filter { it.startsWith("di2_ch") }) {
                    KeyCard(key, settings, app, pressed = key in lit, managing = managing, onManage = { managing = !managing }, pick = onPick)
                }
            } else {
                Di2Map(side, part, lit) { s, z -> side = s; part = z; chosen++ }
                Column(Modifier.bringIntoViewRequester(reveal), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    val switches = if (part == "hood") listOf("hood") else listOf("outer", "inner")
                    for (switch in switches) {
                        val key = "di2_${side}_$switch"
                        if (key in keys) KeyCard(key, settings, app, pressed = key in lit, managing = managing,
                            onManage = { managing = !managing }, pick = onPick)
                    }
                }
            }
        }
        if (managing) Muted(tr("A double press waits a moment to tell it from a single one: leave Double off where you do not need it."), small = true)
    }

    picking?.let { (key, gesture) ->
        val host by session.appHostFlow.collectAsStateWithLifecycle()
        ActionPicker(key, app, gesture, current = settings.binding(key, gesture), positions = settings.positions(),
            accepted = session.acceptedButtons(app), onPhone = host == "phone", onDismiss = { picking = null },
            choosePosition = { id -> session.save { it.assignPosition(key, gesture, id) }; picking = null },
            newPosition = { aiming = key to gesture; picking = null },
        ) { action ->
            session.save { it.assign(key, gesture, action) }
            picking = null
        }
    }
    aiming?.let { (key, gesture) ->
        NewPosition(onDismiss = { aiming = null }) { name ->
            aiming = null
            error = null
            // The rider lands on the app they used before Swift Click: usually the riding app.
            if (session.aimPosition(name) { id -> session.save { it.assignPosition(key, gesture, id) } }) activity?.moveTaskToBack(true)
            else error = session.tr(RideSession.SCREEN_ACTIONS_OFF)
        }
    }
}

private fun keyColor(key: String) = KEY_COLORS[key] ?: Color(0xFF253246)

/** The controller's photo; each button is a zone to touch, ringed in its colour once chosen (the site's map). */
@Composable
private fun ControllerMap(picture: String, spots: List<Spot>, selected: String, lit: Set<String>, choose: (String) -> Unit) {
    val p = palette
    Card(padding = androidx.compose.foundation.layout.PaddingValues(vertical = 16.dp, horizontal = 12.dp), spacing = 10.dp) {
        BoxWithConstraints(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
            val side = minOf(maxWidth, 230.dp)
            Box(Modifier.size(side)) {
                Picture(picture, Modifier.fillMaxSize())
                for (spot in spots) {
                    val chosen = spot.key == selected
                    val pressed = spot.key in lit
                    val shape = if (spot.round) CircleShape else RoundedCornerShape(side * 0.07f)
                    val glow by animateFloatAsState(if (pressed) 1f else 0f, label = "press")
                    val label = tr("Button {key}").replace("{key}", tr(RideSession.keyLabel(spot.key)))
                    Box(
                        Modifier.offset(side * (spot.x - spot.w / 2), side * (spot.y - spot.h / 2))
                            .size(side * spot.w, side * spot.h)
                            .clip(shape)
                            .background(keyColor(spot.key).copy(alpha = 0.45f * glow))
                            .border(if (chosen) 3.dp else 1.5.dp, if (chosen) Color.White else Color.White.copy(alpha = 0.35f), shape)
                            .padding(if (chosen) 3.dp else 0.dp)
                            .border(if (chosen) 3.dp else 0.dp, if (chosen) keyColor(spot.key) else Color.Transparent, shape)
                            .semantics { contentDescription = label; role = Role.Button; this.selected = chosen }
                            .clickable { choose(spot.key) },
                    )
                }
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Outlined.TouchApp, null, Modifier.size(16.dp), tint = p.muted)
            Spacer(Modifier.width(6.dp))
            Muted(tr("Tap a button on the photo, or press it on the controller."), small = true)
        }
    }
}

/** A touch zone on the Di2 picture, in di2_diagram.py's 1081 × 610 grid, a little larger than the switches. */
private data class Di2Zone(val side: String, val part: String, val l: Float, val t: Float, val r: Float, val b: Float)

private val DI2_ZONES = listOf(
    Di2Zone("left", "hood", 275f, 0f, 429f, 104f), Di2Zone("right", "hood", 656f, 0f, 809f, 104f),
    Di2Zone("left", "levers", 211f, 278f, 326f, 532f), Di2Zone("right", "levers", 757f, 280f, 870f, 532f),
)
private const val DI2_W = 1081f
private const val DI2_H = 610f

/** The Di2 levers with four zones: each hood's button, and each lever's two paddles. */
@Composable
private fun Di2Map(side: String?, part: String?, lit: Set<String>, choose: (String, String) -> Unit) {
    val p = palette
    Card(padding = androidx.compose.foundation.layout.PaddingValues(vertical = 14.dp, horizontal = 12.dp), spacing = 10.dp) {
        BoxWithConstraints(Modifier.align(Alignment.CenterHorizontally).widthIn(max = 460.dp).fillMaxWidth().aspectRatio(DI2_W / DI2_H)) {
            val w = maxWidth
            val h = maxHeight
            Picture(if (p.dark) "di2-levers-dark.png" else "di2-levers.png", Modifier.fillMaxSize())
            if (side != null && part != null) for (zone in DI2_ZONES) {
                val chosen = zone.side == side && zone.part == part
                val pressed = lit.any { key ->
                    key.startsWith("di2_${zone.side}_") && (key.endsWith("_hood") == (zone.part == "hood"))
                }
                val glow by animateFloatAsState(if (pressed) 1f else 0f, label = "press")
                val shape = RoundedCornerShape(w * 0.025f)
                val label = tr(when {
                    zone.part == "hood" && zone.side == "left" -> "Left hood button"
                    zone.part == "hood" -> "Right hood button"
                    zone.side == "left" -> "Left paddles"
                    else -> "Right paddles"
                })
                Box(
                    Modifier.offset(w * (zone.l / DI2_W), h * (zone.t / DI2_H))
                        .size(w * ((zone.r - zone.l) / DI2_W), h * ((zone.b - zone.t) / DI2_H))
                        .clip(shape)
                        .background(p.accent.copy(alpha = 0.10f + 0.30f * glow))
                        .border(if (chosen) 3.dp else 1.5.dp, if (chosen) p.accent else p.accent.copy(alpha = 0.35f), shape)
                        .semantics { contentDescription = label; role = Role.Button; selected = chosen }
                        .clickable { choose(zone.side, zone.part) },
                )
            }
        }
        if (side != null) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Outlined.TouchApp, null, Modifier.size(16.dp), tint = p.muted)
            Spacer(Modifier.width(6.dp))
            Muted(tr("Tap a hood button or a lever's paddles."), small = true)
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
    var deleting by remember { mutableStateOf(false) }
    val defaultLabel = tr("Default")

    Card(padding = androidx.compose.foundation.layout.PaddingValues(horizontal = 14.dp, vertical = 12.dp), spacing = 8.dp) {
        val tight = isTight()
        val actions = @Composable {
            IconAction(Icons.Outlined.Add, tr("New")) { name = ""; naming = "new" }
            IconAction(Icons.Outlined.Edit, tr("Rename"), enabled = current != null) { name = current!!.name; naming = "rename" }
            IconAction(Icons.Outlined.Delete, tr("Delete"), enabled = current != null && profiles.size > 1, danger = true) { deleting = true }
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Picture(APP_PICTURES.getValue(app), Modifier.size(26.dp))
            Column(Modifier.weight(1f)) {
                Muted(tr("Configuration"), small = true)
                Box {
                    Row(Modifier.clip(RoundedCornerShape(8.dp)).clickable { menu = true }.padding(vertical = 2.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Text(current?.let { if (it.isDefault) defaultLabel else it.name } ?: "—",
                            Modifier.weight(1f, fill = false), style = MaterialTheme.typography.titleMedium, color = p.text,
                            maxLines = 2, overflow = TextOverflow.Ellipsis)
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
            if (!tight) actions()
        }
        // With little room, the name keeps the whole width.
        if (tight) Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) { actions() }
    }

    if (deleting && current != null) AlertDialog(
        onDismissRequest = { deleting = false },
        containerColor = p.surface,
        title = { Text(tr("Delete configuration")) },
        text = { Text(tr("Delete “{name}” and its button assignments?").replace("{name}", if (current.isDefault) defaultLabel else current.name)) },
        confirmButton = {
            TextButton(onClick = {
                deleting = false
                try {
                    session.save { it.deleteProfile(current.id) }
                } catch (e: Exception) {
                    onError(session.tr(e.message ?: ""))
                }
            }) { Text(tr("Delete"), color = p.danger) }
        },
        dismissButton = { TextButton(onClick = { deleting = false }) { Text(tr("Cancel")) } },
    )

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
private fun KeyCard(
    key: String, settings: Settings, app: String, pressed: Boolean, managing: Boolean,
    onManage: () -> Unit, pick: (String, Gesture) -> Unit, modifier: Modifier = Modifier,
) {
    val session = LocalSession.current
    val p = palette
    val gestures = Gesture.entries.filter { managing || settings.enabled(key, it) }
    val di2 = key.startsWith("di2_")
    Column(
        modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(if (pressed) p.selection else p.surface)
            .border(if (pressed) 2.dp else 1.dp, if (pressed) keyColor(key).takeUnless { di2 } ?: p.accent else p.border, RoundedCornerShape(16.dp))
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            KeyBadge(key)
            Text(if (di2) tr(RideSession.keyLabel(key)) else tr("Button {key}").replace("{key}", tr(RideSession.keyLabel(key))),
                Modifier.weight(1f), style = MaterialTheme.typography.titleMedium, color = p.text, maxLines = 2)
            IconAction(if (managing) Icons.Outlined.Check else Icons.Outlined.Tune,
                tr(if (managing) "Done" else "Manage presses"), accent = managing, onClick = onManage)
        }
        if (gestures.isEmpty()) Muted(tr("No press used"), small = true)
        for (gesture in gestures) {
            val enabled = settings.enabled(key, gesture)
            val binding = settings.binding(key, gesture)
            val action = binding.action
            val position = if (action == "mouse_position") settings.positions().firstOrNull {
                it.id == (binding.extra["position_id"] as? kotlinx.serialization.json.JsonPrimitive)?.content } else null
            val caption = tr(GESTURE_CAPTIONS.getValue(gesture))
            val name = @Composable {
                if (managing) Switch(checked = enabled, onCheckedChange = { on -> session.save { it.enable(key, gesture, on) } },
                    modifier = Modifier.semantics { contentDescription = caption },
                    colors = SwitchDefaults.colors(checkedTrackColor = p.accent, checkedThumbColor = p.onAccent,
                        uncheckedTrackColor = p.subtle, uncheckedBorderColor = p.strongBorder, uncheckedThumbColor = p.strongBorder))
                Text(caption, Modifier.widthIn(min = 62.dp), style = MaterialTheme.typography.labelMedium,
                    color = p.muted, maxLines = 1)
            }
            val assignment = @Composable { place: Modifier ->
                Assignment(
                    position?.let { tr("Touch “{name}”").replace("{name}", it.name) } ?: actionLabel(action, app), { pick(key, gesture) }, place,
                    icon = { ActionIcon(action, app) },
                    dimmed = !enabled || action == "none", warning = action !in Actions.ANDROID,
                )
            }
            // With little room, the action goes below the name of the press.
            if (isTight()) Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) { name() }
                assignment(Modifier.fillMaxWidth())
            } else Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                name()
                assignment(Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun ActionIcon(action: String, app: String) {
    val p = palette
    when {
        action in Actions.RIDING -> Picture(APP_PICTURES.getValue(app), Modifier.size(18.dp))
        action == "mouse_position" -> Icon(Icons.Outlined.TouchApp, null, Modifier.size(18.dp), tint = p.muted)
        action in SCREEN_ICONS -> Icon(SCREEN_ICONS.getValue(action), null, Modifier.size(18.dp), tint = p.muted)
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
private fun ActionPicker(
    key: String, app: String, gesture: Gesture, current: Binding, positions: List<Settings.Position>, accepted: Set<Int>?,
    onPhone: Boolean, onDismiss: () -> Unit, choosePosition: (String) -> Unit, newPosition: () -> Unit, choose: (String) -> Unit,
) {
    val p = palette
    val chosen = current.action
    val chosenPosition = (current.extra["position_id"] as? kotlinx.serialization.json.JsonPrimitive)?.content
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = p.surface) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(start = 16.dp, end = 16.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.padding(bottom = 8.dp)) {
                KeyBadge(key)
                Text(tr(GESTURE_NAMES.getValue(gesture)), style = MaterialTheme.typography.titleLarge, color = p.text)
            }
            PickerRow(tr("None"), chosen == "none", null) { choose("none") }
            @Composable
            fun group(title: String, actions: List<String>, extra: @Composable () -> Unit = {}) {
                val allowed = actions.filter { Actions.allowed(gesture, it) }
                if (allowed.isEmpty()) return
                Text(title, Modifier.padding(start = 4.dp, top = 14.dp, bottom = 4.dp),
                    style = MaterialTheme.typography.labelMedium, color = p.muted)
                for (action in allowed) PickerRow(tr(Actions.label(action, app)), chosen == action, { ActionIcon(action, app) }) { choose(action) }
                extra()
            }
            // Only what the riding app takes (the buttons it announced), as on the computer.
            group(RidingApp.NAMES.getValue(app), Actions.RIDING.filter { RidingApp.supports(app, it) && offered(it, accepted) })
            if (onPhone) {
                group(tr("On this phone's screen"), Actions.SCREEN.filter { it !in setOf("mouse_position", "capture_screenshot") && RidingApp.supports(app, it) }) {
                    if (gesture != Gesture.HOLD) {
                        for (point in positions.filter { it.device == Settings.ANDROID_SCREEN }) {
                            PickerRow(tr("Touch “{name}”").replace("{name}", point.name), chosen == "mouse_position" && chosenPosition == point.id,
                                { Icon(Icons.Outlined.TouchApp, null, Modifier.size(18.dp), tint = p.muted) }) { choosePosition(point.id) }
                        }
                        PickerRow(tr("Save a position to touch…"), false,
                            { Icon(Icons.Outlined.Add, null, Modifier.size(18.dp), tint = p.accent) }) { newPosition() }
                    }
                }
            }
            if (onPhone) group(tr("Captures"), listOf("capture_screenshot") + Actions.CAPTURE)
            group(tr("Media"), Actions.MEDIA)
            group(tr("Video on this phone"), Actions.VIDEO)
        }
    }
}

/** Gears and steering always; the other riding app actions only when the app takes them (app_link.offered). */
private fun offered(action: String, accepted: Set<Int>?): Boolean {
    if (action in setOf("shift_up", "shift_down", "whoosh_left", "whoosh_right")) return true
    val button = ObcButtons.ACTIONS[action] ?: return true
    return accepted == null || button in accepted
}

@Composable
private fun NewPosition(onDismiss: () -> Unit, save: (String) -> Unit) {
    var name by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(tr("Save a position to touch")) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Muted(tr("Name it, then open the riding app: a bar lets you aim at the spot. The button will touch it during rides."), small = true)
                OutlinedTextField(name, { name = it.take(60) }, singleLine = true, label = { Text(tr("Name")) })
            }
        },
        confirmButton = { TextButton(onClick = { save(name.trim()) }, enabled = name.isNotBlank()) { Text(tr("Continue")) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text(tr("Cancel")) } },
    )
}

@Composable
private fun PickerRow(label: String, selected: Boolean, icon: (@Composable () -> Unit)?, onClick: () -> Unit) {
    val p = palette
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(if (selected) p.selection else Color.Transparent)
            .border(1.dp, if (selected) p.accent else Color.Transparent, RoundedCornerShape(10.dp))
            .selectable(selected, role = Role.RadioButton, onClick = onClick).padding(horizontal = 12.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Box(Modifier.size(20.dp), contentAlignment = Alignment.Center) { icon?.invoke() }
        Text(label, color = p.text, style = MaterialTheme.typography.bodyLarge,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal)
    }
}
