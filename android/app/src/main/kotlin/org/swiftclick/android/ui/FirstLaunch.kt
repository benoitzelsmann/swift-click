package org.swiftclick.android.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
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
import org.swiftclick.core.RidingApp

/** Asked once: the language, then the riding app. */
@Composable
fun FirstLaunch(appearance: Appearance, done: (String) -> Unit) {
    val session = LocalSession.current
    val p = palette
    var app by remember { mutableStateOf<String?>(null) }
    Column(
        Modifier.fillMaxSize().background(p.canvas).systemBarsPadding().verticalScroll(rememberScrollState()).padding(22.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Picture("app-mark.png", Modifier.size(48.dp))
            Text("Swift Click", style = MaterialTheme.typography.headlineMedium, color = p.text)
        }
        Card {
            Question(tr("Language"))
            Choices(listOf("en" to "English", "fr" to "Français"), appearance.language) { code ->
                session.language = code
                appearance.language = code
            }
        }
        Card {
            Question(tr("Which app do you ride with?"))
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                for (choice in RidingApp.APPS) {
                    Choice(RidingApp.FULL_NAMES.getValue(choice), app == choice, { app = choice }, Modifier.fillMaxWidth(),
                        leading = { Picture(APP_PICTURES.getValue(choice), Modifier.size(26.dp)) })
                }
            }
            Muted(tr("You can change it later on the Riding app page."), small = true)
        }
        PrimaryButton(tr("Continue"), { done(app!!) }, Modifier.fillMaxWidth(), enabled = app != null)
    }
}
