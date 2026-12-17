package org.swiftclick.android.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import org.swiftclick.android.BuildConfig

private const val RELEASES = "https://github.com/benoitzelsmann/swift-click/releases"
private const val SITE = "https://swiftclick.org"

@Composable
fun HelpPage() {
    val context = LocalContext.current
    fun open(url: String) = context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Section(tr("Getting started")) {
            for (step in listOf(
                "1. Controller: choose the Click, the Di2 or both, then Find.",
                "2. Riding app: choose the app you ride with, on a computer, tablet or TV on the same Wi-Fi.",
                "3. Start the session, then pair Swift Click in the riding app.",
                "4. Buttons: assign each gesture; presses light their card.",
            )) Text(tr(step), style = MaterialTheme.typography.bodyMedium)
        }
        Section(tr("On Android")) {
            Hint(tr("Swift Click for Android relays the controller to the riding app over the network and controls the phone's media. Clicks, junctions, ERG intensity, keyboard shortcuts, routines and captures are actions for Swift Click on a computer."))
        }
        Section("Swift Click") {
            Hint(tr("Version {version}").replace("{version}", BuildConfig.VERSION_NAME))
            Hint(tr("Free and open source (GPL-3.0), with no account, subscription or telemetry."))
            TextButton(onClick = { open(RELEASES) }) { Text(tr("Check for updates")) }
            TextButton(onClick = { open(SITE) }) { Text("swiftclick.org") }
        }
    }
}
