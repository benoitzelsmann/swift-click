package org.swiftclick.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.material.icons.automirrored.outlined.HelpOutline
import androidx.compose.material.icons.outlined.Settings
import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.TouchApp
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.text.withStyle
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch
import org.swiftclick.android.ble.Di2Link
import org.swiftclick.android.ble.Found
import org.swiftclick.android.ble.LinkStatus
import org.swiftclick.android.ride.RideSession
import org.swiftclick.core.ClickProtocol
import org.swiftclick.core.Etube

private val PERMISSIONS = buildList {
    add(Manifest.permission.BLUETOOTH_SCAN)
    add(Manifest.permission.BLUETOOTH_CONNECT)
    if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
}.toTypedArray()

private fun granted(context: Context) = PERMISSIONS.filter { it != Manifest.permission.POST_NOTIFICATIONS }
    .all { ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED }

/** Run [action] once Bluetooth may be used, asking for the permissions first when needed. */
@Composable
fun rememberWithBluetooth(onRefused: () -> Unit): ((() -> Unit) -> Unit) {
    val context = LocalContext.current
    var pending by remember { mutableStateOf<(() -> Unit)?>(null) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (granted(context)) pending?.invoke() else onRefused()
        pending = null
    }
    return { action ->
        if (granted(context)) action() else {
            pending = action
            launcher.launch(PERMISSIONS)
        }
    }
}

private val MODEL_TITLES = mapOf("click_v2_right" to "Zwift Click V2 · Right", "click_v1" to "Zwift Click V1")

@Composable
fun ControllerPage() {
    val session = LocalSession.current
    val p = palette
    val settings by session.settings.collectAsStateWithLifecycle()
    val running by session.active.collectAsStateWithLifecycle()
    val stopping by session.stopping.collectAsStateWithLifecycle()
    // A controller still being let go must not be changed or forgotten.
    val active = running || stopping
    val click by session.click.status.collectAsStateWithLifecycle()
    val di2 by session.di2.status.collectAsStateWithLifecycle()
    val events by session.events.collectAsStateWithLifecycle()
    var refused by remember { mutableStateOf<String?>(null) }
    val refusedText = tr("Swift Click needs the Nearby devices permission to find controllers. " +
        "If Android no longer asks, allow it in App info › Permissions.")
    val askBluetooth = rememberWithBluetooth { refused = refusedText }
    val withBluetooth: (() -> Unit) -> Unit = { action -> askBluetooth { refused = null; action() } }

    Page(tr("Controller")) {
        Question(tr("Which controller do you use?"))
        Choices(listOf("click" to tr("Zwift Click"), "di2" to tr("Shimano Di2"), "both" to tr("Both")),
            settings.devices, enabled = !active) { value -> session.save { it.withDevices(value) } }
        refused?.let { ErrorText(it) }

        if (settings.usesClick) {
            val saved = settings.address.isNotEmpty()
            DeviceCard(
                picture = if (settings.model == "click_v1") "click-v1.png" else "click-right.png",
                title = if (saved) tr(MODEL_TITLES.getValue(settings.model)) else "Zwift Click",
                status = click, active = active, saved = saved,
                savedLine = settings.address,
                hint = tr("Press a button on the controller to wake it, then tap Find."),
                scan = {
                    val found = session.click.scan()
                    if (found.isEmpty() && session.click.leftPodSeen) throw IllegalStateException(ClickProtocol.LEFT_POD_MESSAGE)
                    found
                },
                select = { found -> session.save { it.withClick(found.address, found.model) } },
                forget = { session.click.forget() },
                describe = { "${tr(MODEL_TITLES.getValue(it.model))} · ${it.address}" },
                withBluetooth = withBluetooth,
                forgetLabel = tr("Forget this controller"),
                guide = CLICK_GUIDE,
            ) {
                SettingRow(tr("Model")) {
                    Choices(listOf("auto" to tr("Auto-detect"), "click_v2_right" to "Click V2", "click_v1" to tr("Click V1")),
                        settings.preferredModel, enabled = !active) { value -> session.save { it.withPreferredModel(value) } }
                }
            }
        }

        if (settings.usesDi2) {
            val saved = settings.di2Address.isNotEmpty()
            val channels = settings.di2Channels(wired = Di2Link.wiredUnit(di2.firmware, settings.di2Name))
            DeviceCard(
                picture = if (p.dark) "di2-levers-dark.png" else "di2-levers.png",
                title = "Shimano Di2",
                status = di2, active = active, saved = saved,
                savedLine = listOf(settings.di2Name, settings.di2Address).filter { it.isNotEmpty() }.joinToString(" · "),
                hint = tr("Press a shifter to wake the Di2, then tap Find."),
                scan = { session.di2.scan() },
                select = { found -> session.save { it.withDi2(address = found.address, name = found.name) } },
                forget = { session.di2.forget() },
                describe = { "${it.name} · ${it.address}" },
                withBluetooth = withBluetooth,
                wide = true,
                forgetLabel = tr("Forget this Di2"),
                guide = if (channels) DFLY_GUIDE else DI2_GUIDE,
                note = tr(if (channels) "D-Fly channels" else "Button mode"),
            ) {
                SettingRow(tr("How the Di2 sends its buttons")) {
                    Choices(listOf("buttons" to tr("Button mode"), "dfly" to tr("D-Fly channels")), settings.di2Input,
                        enabled = !active) { value -> session.save { it.withDi2(input = value) } }
                    Muted(tr(if (settings.di2Input == "buttons")
                        "Button mode: every lever button reaches Swift Click; the derailleur does not shift while the session runs."
                        else "D-Fly: the four channels set in E-TUBE PROJECT; shifting keeps working."), small = true)
                }
                if (settings.di2Input == "buttons") {
                    var passkey by remember(settings.di2Passkey) { mutableStateOf(settings.di2Passkey) }
                    OutlinedTextField(
                        value = passkey, enabled = !active, singleLine = true, isError = !Etube.validPasskey(passkey),
                        onValueChange = { text ->
                            passkey = text.filter(Char::isDigit).take(6)
                            if (Etube.validPasskey(passkey)) session.save { it.withDi2(passkey = passkey) }
                        },
                        label = { Text(tr("Passkey")) },
                        supportingText = { Text(tr("000000 unless you changed it in E-TUBE PROJECT")) },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                        shape = RoundedCornerShape(10.dp),
                        colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = p.border, focusedBorderColor = p.accent,
                            unfocusedContainerColor = p.surface, focusedContainerColor = p.surface),
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            }
        }

        if (events.isNotEmpty()) {
            Card(spacing = 6.dp) {
                Text(tr("Recent events"), style = MaterialTheme.typography.titleMedium, color = p.text)
                for (event in events.take(8)) {
                    val (time, text) = event.split(" · ", limit = 2).let { it[0] to it.getOrElse(1) { "" } }
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(time, style = MaterialTheme.typography.bodySmall, color = p.muted)
                        Text(session.tr(text), style = MaterialTheme.typography.bodySmall, color = p.text)
                    }
                }
            }
        }
    }
}

/** A controller's card, as on the desktop: its photo, name and state, then how to find it. */
@Composable
private fun DeviceCard(
    picture: String,
    title: String,
    status: LinkStatus,
    active: Boolean,
    saved: Boolean,
    savedLine: String,
    hint: String,
    scan: suspend () -> List<Found>,
    select: (Found) -> Unit,
    forget: () -> Unit,
    describe: @Composable (Found) -> String,
    withBluetooth: ((() -> Unit) -> Unit),
    forgetLabel: String,
    guide: Guide,
    wide: Boolean = false,
    note: String? = null,
    options: @Composable ColumnScope.() -> Unit,
) {
    val session = LocalSession.current
    val p = palette
    val scope = rememberCoroutineScope()
    var scanning by remember { mutableStateOf(false) }
    var results by remember { mutableStateOf<List<Found>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var tray by remember { mutableStateOf(false) }
    var showGuide by remember { mutableStateOf(false) }
    val live = status.connected

    Card(live = live) {
        val texts = @Composable { place: Modifier ->
            Column(place, verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(title, style = MaterialTheme.typography.titleLarge, color = p.text)
                StateText(
                    tr(when {
                        status.connected || status.running || (saved && (active || status.problem != null)) -> status.state
                        saved -> "Not connected"
                        else -> "No controller chosen yet"
                    }),
                    on = status.connected, problem = status.problem != null,
                )
                val details = listOfNotNull(
                    status.battery?.let { tr("Battery {percent}%").replace("{percent}", "$it") },
                    status.firmware?.let { "${tr("Firmware")} $it" },
                )
                if (details.isNotEmpty()) Muted(details.joinToString(" · "), small = true)
                else if (saved) Muted(savedLine, small = true)
                note?.let { Muted(it, small = true) }
            }
        }
        val tight = isTight()
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            Tile(84.dp, live = live) { Picture(picture, Modifier.size(if (wide) 76.dp else 70.dp)) }
            if (tight) Spacer(Modifier.weight(1f)) else texts(Modifier.weight(1f))
            // Guide and Settings at the top right, as on the computer.
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                CardIcon(Icons.AutoMirrored.Outlined.HelpOutline, tr("Guide"), false) { showGuide = true }
                CardIcon(Icons.Outlined.Settings, tr("Settings"), tray) { tray = !tray }
            }
        }
        // With little room, the words get the whole width below the picture.
        if (tight) texts(Modifier.fillMaxWidth())

        if (tray) Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(p.subtle).padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            options()
            if (saved) SecondaryButton(forgetLabel, { forget(); tray = false }, enabled = !active, danger = true)
            if (active) Muted(tr("Stop the session to change these settings."), small = true)
        }
        if (showGuide) GuideDialog(guide) { showGuide = false }

        if (!active) {
            Muted(if (saved) tr("Controller saved: tap Start riding to connect it.") else hint, small = true)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                val find = {
                    withBluetooth {
                        scope.launch {
                            scanning = true
                            error = null
                            results = null
                            try {
                                val found = scan()
                                when (found.size) {
                                    0 -> error = session.tr("Nothing found · wake the controller and try again")
                                    // A single controller in range is the one to use: no extra tap to keep it.
                                    1 -> select(found.single())
                                    else -> results = found
                                }
                            } catch (e: Exception) {
                                error = session.tr(e.message ?: e.javaClass.simpleName)
                            } finally {
                                scanning = false
                            }
                        }
                    }
                }
                if (saved) SecondaryButton(tr(if (scanning) "Searching…" else "Find"), find, enabled = !scanning,
                    icon = Icons.Outlined.Search, busy = scanning)
                else PrimaryButton(tr(if (scanning) "Searching…" else "Find"), find, enabled = !scanning,
                    icon = Icons.Outlined.Search, busy = scanning)
            }
        }
        error?.let { ErrorText(it) }
        results?.let { found ->
            Muted(tr("Choose your controller"), small = true)
            for (item in found) {
                Text(describe(item), Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable {
                    select(item)
                    results = null
                }.padding(horizontal = 12.dp, vertical = 12.dp), color = p.accent, style = MaterialTheme.typography.bodyMedium)
            }
        }

        status.lastPressed.takeIf { it.isNotEmpty() && active }?.let { keys ->
            CardFooter {
                Icon(Icons.Outlined.TouchApp, null, Modifier.size(16.dp), tint = p.muted)
                Muted(tr("Last button received · ") + keys.joinToString(", ") { session.tr(RideSession.keyLabel(it)) }, small = true)
            }
        }
    }
}

/** A round icon button of a card's top right; [on] while its tray is open. */
@Composable
private fun CardIcon(icon: androidx.compose.ui.graphics.vector.ImageVector, label: String, on: Boolean, onClick: () -> Unit) {
    val p = palette
    IconAction(icon, label, size = 40.dp, shape = RoundedCornerShape(20.dp), fill = if (on) p.selection else p.subtle,
        ink = if (on) p.accent else p.muted, onClick = onClick)
}

/** A guide: its title and numbered steps, <b>…</b> drawn in bold. */
class Guide(val title: String, val steps: List<String>, val note: String? = null)

private val CLICK_GUIDE = Guide("Zwift Click guide", listOf(
    "<b>Wake the controller:</b> press a button on the <b>right Zwift Click V2</b> or on a <b>Zwift Click V1</b>. The left Click V2 is not supported. Close Zwift and any other app that may already be connected to it.",
    "Tap <b>Find</b>. A single controller in range is kept at once.",
    "Tap <b>Start riding</b>, then press a button: the card shows the last button received, even if no action is assigned yet.",
    "Assign actions on the <b>Buttons</b> page, and connect your riding app on the <b>Riding app</b> page.",
))

private val DI2_GUIDE = Guide("Shimano Di2 guide", listOf(
    "<b>Close E-TUBE PROJECT</b> on your phone: the Di2 accepts one app at a time.",
    "<b>Press a shifter</b> to wake the Di2, then tap <b>Find</b>.",
    "Tap <b>Start riding</b>. In <b>Button mode</b>, if Android asks, pair with the Di2 passkey: <b>000000</b> unless you changed it in E-TUBE.",
    "<b>Press each paddle:</b> the card shows what Swift Click receives. In Button mode the derailleur stops shifting during the session and shifts normally again as soon as it stops. Nothing is changed on the Di2.",
), note = "D-Fly channels keep real shifting and read only the switches you set to D-Fly Ch1 to Ch4 in E-TUBE. A wired 11-speed system always uses this mode.")

private val DFLY_GUIDE = Guide("Set up the D-Fly channels", listOf(
    "<b>Open E-TUBE PROJECT Cyclist</b> on your phone and connect to the bike.",
    "<b>Go to Customize, then Switch function</b>, and pick a switch that does not shift: the hood buttons are the usual choice.",
    "<b>Set it to D-FLY Ch.1</b> (then the next switch to Ch.2, and so on up to Ch.4), and tap <b>Apply</b>.",
    "<b>Close E-TUBE PROJECT</b>, then tap <b>Find</b> and <b>Start riding</b>.",
    "<b>Press each switch:</b> the card shows Ch1 to Ch4. Assign them on the Buttons page.",
), note = "D-Fly channels keep real shifting: the paddles still shift, and only the switches you set to a channel reach Swift Click. Up to four channels, each with a simple, double and long press.")

private fun bold(text: String) = androidx.compose.ui.text.buildAnnotatedString {
    var rest = text
    while (true) {
        val open = rest.indexOf("<b>")
        val close = rest.indexOf("</b>", open + 3)
        if (open < 0 || close < 0) { append(rest); break }
        append(rest.substring(0, open))
        withStyle(androidx.compose.ui.text.SpanStyle(fontWeight = androidx.compose.ui.text.font.FontWeight.SemiBold)) {
            append(rest.substring(open + 3, close))
        }
        rest = rest.substring(close + 4)
    }
}

@Composable
private fun GuideDialog(guide: Guide, close: () -> Unit) {
    val session = LocalSession.current
    val p = palette
    androidx.compose.material3.AlertDialog(
        onDismissRequest = close,
        title = { Text(tr(guide.title)) },
        text = {
            Column(Modifier.verticalScroll(androidx.compose.foundation.rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                for ((index, step) in guide.steps.withIndex()) Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("${index + 1}", color = p.accent, fontWeight = androidx.compose.ui.text.font.FontWeight.Bold,
                        style = MaterialTheme.typography.bodyMedium)
                    Text(bold(session.tr(step)), style = MaterialTheme.typography.bodyMedium, color = p.text)
                }
                guide.note?.let { Muted(session.tr(it), small = true) }
            }
        },
        confirmButton = { androidx.compose.material3.TextButton(close) { Text(tr("Close")) } },
    )
}
