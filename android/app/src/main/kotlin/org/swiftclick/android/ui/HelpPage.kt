package org.swiftclick.android.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Language
import androidx.compose.material.icons.outlined.SystemUpdate
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import org.swiftclick.android.BuildConfig

private const val RELEASES = "https://github.com/benoitzelsmann/swift-click/releases"
private const val SITE = "https://swiftclick.org"

@Composable
fun HelpPage() {
    val context = LocalContext.current
    val p = palette
    fun open(url: String) = context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
    Page(tr("Help")) {
        Card {
            Text(tr("Getting started"), style = MaterialTheme.typography.titleLarge, color = p.text)
            for ((index, step) in listOf(
                "Controller: choose the Click, the Di2 or both, then Find.",
                "Riding app: choose the app you ride with, on this phone or on a computer, tablet or TV on the same Wi-Fi.",
                "Start the session, then pair Swift Click in the riding app.",
                "Buttons: assign each gesture; presses light their card.",
            ).withIndex()) {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.size(26.dp).clip(CircleShape).background(p.selection), contentAlignment = Alignment.Center) {
                        Text("${index + 1}", color = p.accent, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.labelMedium)
                    }
                    Text(tr(step), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, color = p.text)
                }
            }
        }
        Card {
            Text(tr("On Android"), style = MaterialTheme.typography.titleLarge, color = p.text)
            Muted(tr("Swift Click for Android relays the controller to the riding app over the network and controls the phone's media. Clicks, junctions, ERG intensity, keyboard shortcuts, routines and captures are actions for Swift Click on a computer."))
        }
        Card {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                Picture("app-mark.png", Modifier.size(52.dp))
                androidx.compose.foundation.layout.Column {
                    Text("Swift Click", style = MaterialTheme.typography.titleLarge, color = p.text)
                    Muted(tr("Version {version}").replace("{version}", BuildConfig.VERSION_NAME), small = true)
                }
            }
            Muted(tr("Free and open source (GPL-3.0), with no account, subscription or telemetry."), small = true)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                SecondaryButton(tr("Check for updates"), { open(RELEASES) }, icon = Icons.Outlined.SystemUpdate)
                SecondaryButton("swiftclick.org", { open(SITE) }, icon = Icons.Outlined.Language)
            }
        }
    }
}
