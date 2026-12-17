package org.swiftclick.android.ui

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch
import org.swiftclick.android.ble.Found
import org.swiftclick.android.ble.LinkStatus
import org.swiftclick.android.ride.RideService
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

@Composable
fun ControllerPage() {
    val session = LocalSession.current
    val context = LocalContext.current
    val settings by session.settings.collectAsStateWithLifecycle()
    val active by session.active.collectAsStateWithLifecycle()
    val click by session.click.status.collectAsStateWithLifecycle()
    val di2 by session.di2.status.collectAsStateWithLifecycle()
    val events by session.events.collectAsStateWithLifecycle()
    var message by remember { mutableStateOf<String?>(null) }
    val permissionMessage = tr("Swift Click needs the Nearby devices permission to find and connect controllers")
    val withBluetooth = rememberWithBluetooth { message = permissionMessage }
    val scope = rememberCoroutineScope()

    fun guarded(block: () -> Unit) = try {
        message = null
        block()
    } catch (e: Exception) {
        message = session.tr(e.message ?: e.javaClass.simpleName)
    }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Section(tr("Ride session")) {
            Hint(tr(if (active) "Swift Click relays your controller to the riding app, even with the screen off."
                    else "Start the session before riding: Swift Click connects the controller and waits for the riding app."))
            if (active) {
                OutlinedButton(onClick = { session.stopSession() }, Modifier.fillMaxWidth()) { Text(tr("Stop the session")) }
            } else {
                Button(onClick = {
                    withBluetooth {
                        guarded {
                            if (!session.scanner.enabled) throw IllegalStateException("Turn Bluetooth on")
                            session.startSession()
                            RideService.start(context)
                        }
                    }
                }, Modifier.fillMaxWidth()) { Text(tr("Start the session")) }
            }
            message?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium) }
        }

        Section(tr("Controllers")) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for ((value, label) in listOf("click" to "Zwift Click", "di2" to "Shimano Di2", "both" to "Click and Di2")) {
                    FilterChip(selected = settings.devices == value, enabled = !active,
                        onClick = { session.save { it.withDevices(value) } }, label = { Text(tr(label)) })
                }
            }
        }

        if (settings.usesClick) {
            Section("Zwift Click") {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for ((value, label) in listOf("auto" to "Auto-detect", "click_v2_right" to "Click V2 (right)", "click_v1" to "Click V1")) {
                        FilterChip(selected = settings.preferredModel == value, enabled = !active,
                            onClick = { session.save { it.withPreferredModel(value) } }, label = { Text(tr(label)) })
                    }
                }
                LinkState(click, active)
                Device(
                    saved = settings.address.takeIf { it.isNotEmpty() }?.let { "${modelName(settings.model)} · $it" },
                    active = active,
                    scan = {
                        val found = session.click.scan()
                        if (found.isEmpty() && session.click.leftPodSeen) throw IllegalStateException(ClickProtocol.LEFT_POD_MESSAGE)
                        found
                    },
                    select = { found -> session.save { it.withClick(found.address, found.model) } },
                    forget = { session.click.forget() },
                    describe = { "${modelName(it.model)} · ${it.address}" },
                    withBluetooth = withBluetooth,
                    hint = tr("Press a button on the controller to wake it, then tap Find."),
                )
            }
        }

        if (settings.usesDi2) {
            Section("Shimano Di2") {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for ((value, label) in listOf("buttons" to "Button mode", "dfly" to "D-Fly channels")) {
                        FilterChip(selected = settings.di2Input == value, enabled = !active,
                            onClick = { session.save { it.withDi2(input = value) } }, label = { Text(tr(label)) })
                    }
                }
                Hint(tr(if (settings.di2Input == "buttons")
                    "Button mode: every lever button reaches Swift Click; the derailleur does not shift while the session runs."
                    else "D-Fly: the four channels set in E-TUBE PROJECT; shifting keeps working."))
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
                    )
                }
                LinkState(di2, active)
                Device(
                    saved = settings.di2Address.takeIf { it.isNotEmpty() }?.let { "${settings.di2Name.ifEmpty { "Di2" }} · $it" },
                    active = active,
                    scan = { session.di2.scan() },
                    select = { found -> session.save { it.withDi2(address = found.address, name = found.name) } },
                    forget = { session.di2.forget() },
                    describe = { "${it.name} · ${it.address}" },
                    withBluetooth = withBluetooth,
                    hint = tr("Press a shifter to wake the Di2, then tap Find."),
                )
            }
        }

        if (events.isNotEmpty()) {
            Section(tr("Recent events")) {
                for (event in events.take(8)) {
                    val (time, text) = event.split(" · ", limit = 2).let { it[0] to it.getOrElse(1) { "" } }
                    Text("$time · ${session.tr(text)}", style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

@Composable
private fun modelName(model: String) = tr(if (model == "click_v1") "Click V1" else "Click V2 (right)")

@Composable
private fun LinkState(status: LinkStatus, active: Boolean) {
    if (!active && !status.running) return
    StatusLine(tr(status.state), on = status.connected, error = status.problem != null)
    val details = listOfNotNull(
        status.battery?.let { tr("Battery {percent}%").replace("{percent}", "$it") },
        status.firmware?.let { "${tr("Firmware")} $it" },
    )
    if (details.isNotEmpty()) Hint(details.joinToString(" · "))
}

@Composable
private fun Device(
    saved: String?,
    active: Boolean,
    scan: suspend () -> List<Found>,
    select: (Found) -> Unit,
    forget: () -> Unit,
    describe: @Composable (Found) -> String,
    withBluetooth: ((() -> Unit) -> Unit),
    hint: String,
) {
    val session = LocalSession.current
    val scope = rememberCoroutineScope()
    var scanning by remember { mutableStateOf(false) }
    var results by remember { mutableStateOf<List<Found>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }

    if (saved != null) Text(saved, style = MaterialTheme.typography.bodyMedium) else Hint(hint)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Button(enabled = !active && !scanning, onClick = {
            withBluetooth {
                scope.launch {
                    scanning = true
                    error = null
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
        }, colors = ButtonDefaults.buttonColors()) {
            if (scanning) CircularProgressIndicator(Modifier.padding(end = 8.dp).size(16.dp), strokeWidth = 2.dp,
                color = MaterialTheme.colorScheme.onPrimary)
            Text(tr(if (scanning) "Searching…" else "Find"))
        }
        if (saved != null) TextButton(enabled = !active, onClick = forget) { Text(tr("Forget")) }
    }
    error?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium) }
    results?.takeIf { it.isNotEmpty() }?.let { found ->
        HorizontalDivider()
        for (item in found) {
            Text(describe(item), Modifier.fillMaxWidth().clickable {
                select(item)
                results = null
            }.padding(vertical = 10.dp), color = MaterialTheme.colorScheme.primary)
        }
    }
}
