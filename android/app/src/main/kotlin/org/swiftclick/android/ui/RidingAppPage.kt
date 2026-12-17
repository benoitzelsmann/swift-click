package org.swiftclick.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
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
    val active by session.active.collectAsStateWithLifecycle()
    val service by session.server.state.collectAsStateWithLifecycle()
    val command by session.lastCommand.collectAsStateWithLifecycle()
    val apps = rememberConnectedApps()
    val connected = active && apps.isNotEmpty()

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
        Muted(tr("Also for the other OpenBikeControl apps."), small = true)

        Card(live = connected) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                Tile(64.dp, live = connected) { Picture(APP_PICTURES.getValue(app), Modifier.size(48.dp)) }
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(RidingApp.FULL_NAMES.getValue(app), style = MaterialTheme.typography.titleLarge, color = p.text)
                    when {
                        !active -> StateText(tr("Not connected"), on = false)
                        service.error != null -> StateText(tr("The connection could not start: {error}")
                            .replace("{error}", service.error!!), on = false, problem = true)
                        service.port == null -> StateText(tr("Starting…"), on = false)
                        apps.isEmpty() -> StateText(tr("Waiting for the riding app"), on = false)
                        else -> {
                            val unnamed = tr("Unnamed app")
                            StateText(tr("Connected") + " · " + apps.joinToString(", ") { it.name.ifEmpty { unnamed } }, on = true)
                        }
                    }
                }
            }
            when {
                !active -> Muted(tr("Start the session: Swift Click then appears in the riding app."))
                apps.isEmpty() && service.port != null -> Muted(tr(PAIRING_HINTS.getValue(app)))
            }
            if (active && service.port != null) {
                CardFooter {
                    Icon(Icons.Outlined.Wifi, null, Modifier.size(16.dp), tint = p.muted)
                    Muted(listOfNotNull(service.name, service.address?.let { "$it:${service.port}" }).joinToString(" · "), small = true)
                }
            }
        }

        if (command.text.isNotEmpty()) {
            if (command.error) ErrorText(tr(command.text)) else Muted(tr(command.text), small = true)
        }
        Muted(tr("The riding app can run on this phone, or on a computer, a tablet or a TV on the same Wi-Fi."), small = true)
    }
}
