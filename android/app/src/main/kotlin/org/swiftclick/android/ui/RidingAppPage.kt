package org.swiftclick.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay
import org.swiftclick.core.AppInfo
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
    var app by remember { mutableStateOf(session.ridingApp ?: RidingApp.MYWHOOSH) }
    val active by session.active.collectAsStateWithLifecycle()
    val service by session.server.state.collectAsStateWithLifecycle()
    val command by session.lastCommand.collectAsStateWithLifecycle()
    var apps by remember { mutableStateOf<List<AppInfo>>(emptyList()) }
    LaunchedEffect(Unit) {
        while (true) {
            apps = session.hub.connectedApps()
            delay(1000)
        }
    }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Section(tr("Riding app")) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for (choice in RidingApp.APPS) {
                    FilterChip(selected = app == choice, onClick = {
                        if (choice != app) {
                            app = choice
                            session.ridingApp = choice
                            session.restartService()
                        }
                    }, label = { Text(RidingApp.FULL_NAMES.getValue(choice)) })
                }
            }
            Hint(tr("The riding app runs on a computer, a tablet or a TV on the same Wi-Fi as this phone."))
        }

        Section(tr("Connection")) {
            when {
                !active -> Hint(tr("Start the session on the Controller page: Swift Click then appears in the riding app."))
                service.error != null -> Text(tr("The connection could not start: {error}").replace("{error}", service.error!!),
                    color = MaterialTheme.colorScheme.error)
                service.port == null -> StatusLine(tr("Starting…"), on = false)
                apps.isEmpty() -> {
                    StatusLine(tr("Waiting for the riding app"), on = false)
                    Hint(tr(PAIRING_HINTS.getValue(app)))
                }
                else -> {
                    val unnamed = tr("Unnamed app")
                    StatusLine(apps.joinToString(", ") { it.name.ifEmpty { unnamed } }, on = true)
                }
            }
            if (active && service.port != null) {
                Hint(listOfNotNull(service.name, service.address?.let { "$it:${service.port}" }).joinToString(" · "))
            }
            if (command.text.isNotEmpty()) {
                Text(tr(command.text), style = MaterialTheme.typography.bodyMedium,
                    color = if (command.error) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}
