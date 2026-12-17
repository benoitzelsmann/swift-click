package org.swiftclick.android.ui

import androidx.compose.material.icons.outlined.AutoAwesome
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
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch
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
    val active by session.active.collectAsStateWithLifecycle()
    val click by session.click.status.collectAsStateWithLifecycle()
    val di2 by session.di2.status.collectAsStateWithLifecycle()
    val events by session.events.collectAsStateWithLifecycle()
    var refused by remember { mutableStateOf<String?>(null) }
    val refusedText = tr("Swift Click needs the Nearby devices permission to find and connect controllers")
    val withBluetooth = rememberWithBluetooth { refused = refusedText }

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
            ) {
                if (!active) Choices(
                    listOf("auto" to tr("Auto-detect"), "click_v2_right" to "Click V2", "click_v1" to tr("Click V1")),
                    settings.preferredModel,
                    leading = { model ->
                        if (model == "auto") androidx.compose.material3.Icon(Icons.Outlined.AutoAwesome, null,
                            Modifier.size(22.dp), tint = if (settings.preferredModel == "auto") p.accent else p.muted)
                        else Picture(if (model == "click_v1") "click-v1.png" else "click-right.png", Modifier.size(22.dp))
                    },
                ) { value -> session.save { it.withPreferredModel(value) } }
            }
        }

        if (settings.usesDi2) {
            val saved = settings.di2Address.isNotEmpty()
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
            ) {
                Choices(listOf("buttons" to tr("Button mode"), "dfly" to tr("D-Fly channels")), settings.di2Input,
                    enabled = !active) { value -> session.save { it.withDi2(input = value) } }
                Muted(tr(if (settings.di2Input == "buttons")
                    "Button mode: every lever button reaches Swift Click; the derailleur does not shift while the session runs."
                    else "D-Fly: the four channels set in E-TUBE PROJECT; shifting keeps working."), small = true)
                if (settings.di2Input == "buttons") {
                    var passkey by remember(settings.di2Passkey) { mutableStateOf(settings.di2Passkey) }
                    OutlinedTextField(
                        value = passkey, enabled = !active, singleLine = true,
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
    wide: Boolean = false,
    options: @Composable () -> Unit,
) {
    val session = LocalSession.current
    val p = palette
    val scope = rememberCoroutineScope()
    var scanning by remember { mutableStateOf(false) }
    var results by remember { mutableStateOf<List<Found>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    val live = status.connected

    Card(live = live) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            Tile(84.dp, live = live) { Picture(picture, Modifier.size(if (wide) 76.dp else 70.dp)) }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(title, style = MaterialTheme.typography.titleLarge, color = p.text)
                StateText(
                    tr(when {
                        status.connected || active || status.running -> status.state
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
            }
        }

        options()

        if (!active) {
            if (!saved) Muted(hint, small = true)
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
                if (saved) LinkButton(tr("Forget"), forget, danger = true)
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
