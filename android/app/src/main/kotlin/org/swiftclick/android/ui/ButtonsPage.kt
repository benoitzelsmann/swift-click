package org.swiftclick.android.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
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

@Composable
fun ButtonsPage() {
    val session = LocalSession.current
    val settings by session.settings.collectAsStateWithLifecycle()
    val app = session.ridingApp ?: RidingApp.MYWHOOSH
    var lit by remember { mutableStateOf(emptySet<String>()) }
    var picking by remember { mutableStateOf<Pair<String, Gesture>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) {
        while (true) {
            lit = session.lit()
            delay(80)
        }
    }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Configurations(settings, app) { error = it }
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        if (settings.activeKeys().isEmpty()) Hint(tr("Choose a controller on the Controller page."))
        for (key in settings.activeKeys()) {
            KeyCard(key, settings, app, pressed = key in lit) { gesture -> picking = key to gesture }
        }
        Hint(tr("A double press waits a moment to tell it from a single one: leave Double off where you do not need it."))
    }

    picking?.let { (key, gesture) ->
        ActionPicker(app, gesture, current = settings.binding(key, gesture).action, onDismiss = { picking = null }) { action ->
            session.save { it.assign(key, gesture, action) }
            picking = null
        }
    }
}

@Composable
private fun Configurations(settings: Settings, app: String, onError: (String) -> Unit) {
    val session = LocalSession.current
    val profiles = settings.profiles(app)
    val current = profiles.firstOrNull { it.id == settings.activeProfileId }
    var menu by remember { mutableStateOf(false) }
    var naming by remember { mutableStateOf<String?>(null) }  // "new" or "rename"
    var name by remember { mutableStateOf("") }
    val defaultLabel = tr("Default")

    Section(tr("Configuration")) {
        Box {
            OutlinedButton(onClick = { menu = true }, Modifier.fillMaxWidth()) {
                Text(current?.let { if (it.isDefault) defaultLabel else it.name } ?: "—", Modifier.weight(1f))
                Text("▾")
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
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            TextButton(onClick = { name = ""; naming = "new" }) { Text(tr("New")) }
            TextButton(enabled = current != null, onClick = { name = current!!.name; naming = "rename" }) { Text(tr("Rename")) }
            TextButton(enabled = current != null && profiles.size > 1, onClick = {
                try {
                    session.save { it.deleteProfile(current!!.id) }
                } catch (e: Exception) {
                    onError(session.tr(e.message ?: ""))
                }
            }) { Text(tr("Delete")) }
        }
    }

    naming?.let { mode ->
        AlertDialog(
            onDismissRequest = { naming = null },
            title = { Text(tr(if (mode == "new") "New configuration" else "Rename")) },
            text = {
                OutlinedTextField(value = name, singleLine = true, onValueChange = { name = it.take(Settings.PROFILE_NAME_MAX) },
                    label = { Text(tr("Name")) })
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
private fun KeyCard(key: String, settings: Settings, app: String, pressed: Boolean, pick: (Gesture) -> Unit) {
    val session = LocalSession.current
    Card(
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(if (pressed) 2.dp else 1.dp, if (pressed) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(horizontal = 16.dp, vertical = 10.dp)) {
            Text(tr(RideSession.keyLabel(key)), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
                color = if (pressed) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface)
            for (gesture in Gesture.entries) {
                val enabled = settings.enabled(key, gesture)
                val action = settings.binding(key, gesture).action
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                    Text(tr(GESTURE_NAMES.getValue(gesture)), Modifier.width(110.dp), style = MaterialTheme.typography.bodyMedium)
                    Text(
                        actionLabel(action, app),
                        Modifier.weight(1f).clickable { pick(gesture) }.padding(vertical = 10.dp),
                        color = when {
                            !enabled -> MaterialTheme.colorScheme.onSurfaceVariant
                            action !in Actions.ANDROID -> MaterialTheme.colorScheme.error
                            else -> MaterialTheme.colorScheme.primary
                        },
                        maxLines = 2, overflow = TextOverflow.Ellipsis,
                    )
                    Switch(checked = enabled, onCheckedChange = { on -> session.save { it.enable(key, gesture, on) } })
                }
            }
        }
    }
}

@Composable
private fun actionLabel(action: String, app: String): String {
    val label = tr(Actions.label(action, app))
    return if (action in Actions.ANDROID) label else "$label (${tr("computer only")})"
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ActionPicker(app: String, gesture: Gesture, current: String, onDismiss: () -> Unit, choose: (String) -> Unit) {
    ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
            val groups = listOf(
                RidingApp.NAMES.getValue(app) to Actions.RIDING.filter { RidingApp.supports(app, it) },
                tr("Media") to Actions.MEDIA,
            )
            Choice(tr("None"), current == "none") { choose("none") }
            for ((title, actions) in groups) {
                val allowed = actions.filter { Actions.allowed(gesture, it) }
                if (allowed.isEmpty()) continue
                HorizontalDivider()
                Text(title, Modifier.padding(start = 20.dp, top = 12.dp, bottom = 4.dp),
                    style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
                for (action in allowed) Choice(tr(Actions.label(action, app)), current == action) { choose(action) }
            }
        }
    }
}

@Composable
private fun Choice(label: String, selected: Boolean, onClick: () -> Unit) {
    Text(label, Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 20.dp, vertical = 12.dp),
        color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
        fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal)
}
