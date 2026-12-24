package org.swiftclick.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Devices
import androidx.compose.material.icons.outlined.PhoneAndroid
import androidx.compose.material.icons.outlined.Wifi
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import org.swiftclick.core.RidingApp
import org.swiftclick.android.screen.TouchService

/** How each app finds Swift Click (swift_click/ui/app_link.py). */
val PAIRING_HINTS = mapOf(
    RidingApp.MYWHOOSH to "In MyWhoosh, click the OpenBikeControl handlebar, then accept with YES.",
    RidingApp.INCYCLIST to "In Incyclist, open the pairing screen and turn on Swift Click under Controller.",
    RidingApp.TPV to "In TPV, open the pairing screen and choose Swift Click.",
)

@Composable
fun RidingAppPage() {
    val session = LocalSession.current
    val p = palette
    var app by remember { mutableStateOf(session.ridingApp ?: RidingApp.MYWHOOSH) }
    val host by session.appHostFlow.collectAsStateWithLifecycle()
    val active by session.active.collectAsStateWithLifecycle()
    val service by session.server.state.collectAsStateWithLifecycle()
    val command by session.lastCommand.collectAsStateWithLifecycle()
    val context = androidx.compose.ui.platform.LocalContext.current
    var screenActions by remember { mutableStateOf(TouchService.enabled(context)) }
    androidx.lifecycle.compose.LifecycleResumeEffect(Unit) {
        screenActions = TouchService.enabled(context)
        onPauseOrDispose { }
    }
    val apps = rememberConnectedApps()
    val connected = active && apps.isNotEmpty()
    val name = RidingApp.NAMES.getValue(app)
    fun named(text: String) = text.replace("{app}", name)

    Page(tr("Riding app")) {
        Question(tr("Which app do you ride with?"))
        Choices(RidingApp.APPS.map { it to RidingApp.NAMES.getValue(it) }, app,
            leading = { Picture(APP_PICTURES.getValue(it), Modifier.size(22.dp)) }) { choice ->
            if (choice != app) {
                app = choice
                session.ridingApp = choice
                session.restartService()
            }
        }

        Question(named(tr("Where does {app} run?")))
        Choices(listOf("phone" to tr("On this phone"), "other" to tr("On another device")), host,
            leading = { Icon(if (it == "phone") Icons.Outlined.PhoneAndroid else Icons.Outlined.Devices, null,
                Modifier.size(20.dp), tint = if (it == host) p.accent else p.muted) }) { session.appHost = it }
        // Junctions and ERG are MyWhoosh's only.
        if (host != "phone" || app == RidingApp.MYWHOOSH) Muted(named(tr(
            if (host == "phone") "Taps, junctions and ERG then work on this phone's screen."
            else "Same Wi-Fi as this phone: no need for Swift Click on the computer.")), small = true)

        Card(live = connected) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                Tile(64.dp, live = connected) { Picture(APP_PICTURES.getValue(app), Modifier.size(48.dp)) }
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(RidingApp.FULL_NAMES.getValue(app), style = MaterialTheme.typography.titleLarge, color = p.text)
                    when {
                        !active -> StateText(tr("Not connected"), on = false)
                        service.error != null -> StateText(tr("The connection could not start: {error}")
                            .replace("{error}", tr(service.error!!)), on = false, problem = true)
                        service.port == null -> StateText(tr("Starting…"), on = false)
                        apps.isEmpty() -> StateText(tr("Waiting for the riding app"), on = false)
                        else -> {
                            val unnamed = tr("Unnamed app")
                            StateText(tr("Connected") + " · " + apps.joinToString(", ") { it.name.ifEmpty { unnamed } }, on = true)
                        }
                    }
                }
            }
            // Once the app is connected the steps are done: only the state stays.
            if (!connected) Divider()
            val steps = if (host == "phone") listOf(
                tr("Start the session (button below).") to active,
                named(tr("Open {app} on this phone.")) to connected,
                tr(PAIRING_HINTS.getValue(app)) to connected,
            ) + (if (app == RidingApp.MYWHOOSH) listOf(
                tr("For junctions, ERG and saved positions: turn on Screen actions in Settings.") to screenActions) else emptyList())
            else listOf(
                named(tr("Connect the device running {app} to the same Wi-Fi as this phone.")) to connected,
                tr("Start the session (button below).") to active,
                tr(PAIRING_HINTS.getValue(app)) to connected,
            )
            if (!connected) for ((index, step) in steps.withIndex()) Step(index + 1, step.first, done = step.second)
            if (active && service.port != null) {
                CardFooter {
                    Icon(Icons.Outlined.Wifi, null, Modifier.size(16.dp), tint = p.muted)
                    Muted(tr("This phone on the network: {address}").replace("{address}",
                        listOfNotNull(service.name, service.address?.let { "$it:${service.port}" }).joinToString(" · ")), small = true)
                }
            }
        }

        if (host == "phone") CaptureCard(active)

        if (command.text.isNotEmpty()) {
            if (command.error) ErrorText(tr(command.text)) else Muted(tr(command.text), small = true)
        }
    }
}

/** Screen video for the session: Android asks the rider each time; the encoder then runs until the session stops. */
@Composable
private fun CaptureCard(active: Boolean) {
    val session = LocalSession.current
    val context = androidx.compose.ui.platform.LocalContext.current
    val ready by session.recorder.ready.collectAsStateWithLifecycle()
    val recording by session.recorder.recording.collectAsStateWithLifecycle()
    val consent = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.StartActivityForResult()) { result ->
        val data = result.data
        if (result.resultCode == android.app.Activity.RESULT_OK && data != null) org.swiftclick.android.ride.RideService.capture(context, result.resultCode, data)
    }
    Card {
        Text(tr("Screen video"), style = MaterialTheme.typography.titleMedium, color = palette.text)
        Muted(tr("Films this phone's screen, without sound, into Movies/Swift Click."), small = true)
        when {
            recording -> StateText(tr("Recording…"), on = true)
            ready -> StateText(tr("Allowed for this session"), on = true)
            !active -> Muted(tr("Start the session first, then allow it."), small = true)
            else -> SecondaryButton(tr("Allow screen video"), {
                consent.launch(context.getSystemService(android.media.projection.MediaProjectionManager::class.java).createScreenCaptureIntent())
            })
        }
    }
}
