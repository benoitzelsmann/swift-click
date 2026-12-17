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
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.Language
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import kotlinx.coroutines.launch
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
private const val RELEASE_API = "https://api.github.com/repos/benoitzelsmann/swift-click/releases/latest"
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
                Step(index + 1, tr(step))
            }
        }
        Card {
            Text(tr("On Android"), style = MaterialTheme.typography.titleLarge, color = p.text)
            Muted(tr("Swift Click for Android relays the controller to the riding app over the network and controls the phone's media. When MyWhoosh runs on this phone, it also touches junctions, ERG intensity and saved positions, seeks the video playing and films the screen. Keyboard shortcuts and routines stay on the computer."))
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
            // Asks GitHub for the latest version number only; the download stays a tap on the release page.
            val scope = androidx.compose.runtime.rememberCoroutineScope()
            var update by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf<Update?>(null) }
            var checking by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf(false) }
            when (val found = update) {
                null -> Unit
                is Update.Failed -> ErrorText(tr("Could not reach GitHub. Try again later."))
                is Update.Current -> StateText(tr("Swift Click is up to date."), on = true, small = true)
                is Update.Newer -> {
                    StateText(tr("Swift Click {version} is available.").replace("{version}", found.version), on = true, small = true)
                    PrimaryButton(tr("Download"), { open(found.page) }, Modifier.fillMaxWidth(), icon = Icons.Outlined.Download)
                }
            }
            if (update !is Update.Newer) SecondaryButton(tr(if (checking) "Checking…" else "Check for updates"), {
                scope.launch {
                    checking = true
                    update = latest()
                    checking = false
                }
            }, Modifier.fillMaxWidth(), enabled = !checking, icon = Icons.Outlined.SystemUpdate, busy = checking)
            SecondaryButton("swiftclick.org", { open(SITE) }, Modifier.fillMaxWidth(), icon = Icons.Outlined.Language)
        }
    }
}

private sealed interface Update {
    data object Failed : Update
    data object Current : Update
    data class Newer(val version: String, val page: String) : Update
}

private fun parts(version: String) = version.trimStart('v').split('.', '-').map { it.toIntOrNull() ?: 0 }

private fun newer(candidate: String, current: String): Boolean {
    val a = parts(candidate)
    val b = parts(current)
    for (i in 0 until maxOf(a.size, b.size)) {
        val x = a.getOrElse(i) { 0 }
        val y = b.getOrElse(i) { 0 }
        if (x != y) return x > y
    }
    return false
}

private suspend fun latest(): Update = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
    try {
        val connection = java.net.URL(RELEASE_API).openConnection() as java.net.HttpURLConnection
        connection.connectTimeout = 8000
        connection.readTimeout = 8000
        connection.setRequestProperty("Accept", "application/vnd.github+json")
        connection.setRequestProperty("User-Agent", "SwiftClick-Android")
        val body = try { connection.inputStream.bufferedReader().readText() } finally { connection.disconnect() }
        val json = kotlinx.serialization.json.Json.parseToJsonElement(body) as kotlinx.serialization.json.JsonObject
        val tag = (json["tag_name"] as kotlinx.serialization.json.JsonPrimitive).content
        val page = (json["html_url"] as? kotlinx.serialization.json.JsonPrimitive)?.content ?: RELEASES
        if (newer(tag, BuildConfig.VERSION_NAME)) Update.Newer(tag.trimStart('v'), page) else Update.Current
    } catch (e: Exception) {
        Update.Failed
    }
}
