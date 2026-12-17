package org.swiftclick.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import org.swiftclick.core.RidingApp

/** Asked once: the language, then the riding app. */
@Composable
fun FirstLaunch(appearance: Appearance, done: (String) -> Unit) {
    val session = LocalSession.current
    var app by remember { mutableStateOf<String?>(null) }
    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(Modifier.systemBarsPadding().padding(24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Text("Swift Click", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.SemiBold)
            Text(tr("Language"), style = MaterialTheme.typography.titleMedium)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for ((code, label) in listOf("en" to "English", "fr" to "Français")) {
                    FilterChip(selected = appearance.language == code, onClick = {
                        session.language = code
                        appearance.language = code
                    }, label = { Text(label) })
                }
            }
            Text(tr("Which app do you ride with?"), style = MaterialTheme.typography.titleMedium)
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                for (choice in RidingApp.APPS) {
                    FilterChip(selected = app == choice, onClick = { app = choice },
                        label = { Text(RidingApp.FULL_NAMES.getValue(choice)) })
                }
            }
            Hint(tr("You can change it later on the Riding app page."))
            Button(enabled = app != null, onClick = { done(app!!) }, modifier = Modifier.fillMaxWidth()) { Text(tr("Continue")) }
        }
    }
}
