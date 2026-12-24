package org.swiftclick.android.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.HelpOutline
import androidx.compose.material.icons.outlined.DirectionsBike
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.SportsEsports
import androidx.compose.material.icons.outlined.Stop
import androidx.compose.material.icons.outlined.TouchApp
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay
import org.swiftclick.android.ble.LinkStatus
import org.swiftclick.android.ride.RideService
import org.swiftclick.android.ride.RideSession
import org.swiftclick.core.AppInfo
import org.swiftclick.core.RidingApp

private val PAGES = listOf(
    "Controller" to Icons.Outlined.SportsEsports,
    "Riding app" to Icons.Outlined.DirectionsBike,
    "Buttons" to Icons.Outlined.TouchApp,
    "Settings" to Icons.Outlined.Settings,
    "Help" to Icons.AutoMirrored.Outlined.HelpOutline,
)

/** The riding apps' logos, the desktop's files. */
val APP_PICTURES = mapOf(RidingApp.MYWHOOSH to "mywhoosh.png", RidingApp.INCYCLIST to "incyclist.png", RidingApp.TPV to "tpv.png")

/** Language and theme chosen in the app: the whole interface follows them. */
class Appearance(session: RideSession) {
    var language by mutableStateOf(session.language)
    var theme by mutableStateOf(session.theme)
}

@Composable
fun SwiftClickApp(session: RideSession, appearance: Appearance) {
    val translate = remember(appearance.language) { { text: String -> session.tr(text) } }
    CompositionLocalProvider(LocalSession provides session, LocalTr provides translate) {
        var app by remember { mutableStateOf(session.ridingApp) }
        if (app == null) {
            FirstLaunch(appearance) { chosen ->
                session.ridingApp = chosen
                app = chosen
            }
            return@CompositionLocalProvider
        }
        var page by rememberSaveable { mutableIntStateOf(0) }
        BackHandler(enabled = page != 0) { page = 0 }
        // While typing, the keyboard takes the place of the dock and the page bar.
        val typing = WindowInsets.ime.getBottom(LocalDensity.current) > 0
        Column(Modifier.fillMaxSize().background(palette.canvas).imePadding()
            .windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Horizontal))) {
            Box(Modifier.weight(1f).statusBarsPadding()) {
                when (page) {
                    0 -> ControllerPage()
                    1 -> RidingAppPage()
                    2 -> ButtonsPage()
                    3 -> SettingsPage(appearance)
                    else -> HelpPage()
                }
            }
            // A phone on its side has little height: the pages and the session share one line there.
            val low = LocalConfiguration.current.run { screenHeightDp < 480 && screenWidthDp >= 560 }
            if (!typing) {
                if (low) {
                    Divider()
                    Row(Modifier.background(palette.surface).navigationBarsPadding(), verticalAlignment = Alignment.CenterVertically) {
                        NavBar(page, Modifier.weight(1.3f)) { page = it }
                        SessionDock(Modifier.weight(1f).padding(top = 8.dp), narrow = true)
                    }
                } else {
                    SessionDock(Modifier.fillMaxWidth().background(palette.canvas))
                    Divider()
                    NavBar(page, Modifier.fillMaxWidth()) { page = it }
                }
            }
        }
    }
}

@Composable
private fun NavBar(page: Int, modifier: Modifier, onSelect: (Int) -> Unit) {
    val p = palette
    Column(modifier.background(p.surface)) {
        Row(Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = 4.dp, vertical = 6.dp).selectableGroup()) {
            PAGES.forEachIndexed { index, (title, icon) ->
                val selected = page == index
                Column(
                    Modifier.weight(1f).clip(RoundedCornerShape(12.dp))
                        .selectable(selected, role = Role.Tab) { onSelect(index) }.padding(vertical = 4.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(3.dp),
                ) {
                    Box(
                        Modifier.clip(RoundedCornerShape(10.dp)).background(if (selected) p.selection else p.surface)
                            .padding(horizontal = 16.dp, vertical = 4.dp),
                    ) { Icon(icon, null, Modifier.size(22.dp), tint = if (selected) p.accent else p.muted) }
                    // Five names side by side: large text grows them a little only, and a long one shrinks to fit.
                    val density = LocalDensity.current
                    CompositionLocalProvider(LocalDensity provides Density(density.density, density.fontScale.coerceAtMost(1.3f))) {
                        val style = MaterialTheme.typography.labelSmall.copy(color = if (selected) p.text else p.muted,
                            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium)
                        BasicText(tr(title), Modifier.padding(horizontal = 2.dp), style = style, maxLines = 1, overflow = TextOverflow.Ellipsis,
                            autoSize = TextAutoSize.StepBased(minFontSize = 8.sp, maxFontSize = style.fontSize))
                    }
                }
            }
        }
    }
}

/** Connected apps, read once a second: the hub has no flow of its own. */
@Composable
fun rememberConnectedApps(): List<AppInfo> {
    val session = LocalSession.current
    var apps by remember { mutableStateOf<List<AppInfo>>(emptyList()) }
    WhileShown {
        while (true) {
            apps = session.hub.connectedApps()
            session.rememberApps(apps)
            delay(1000)
        }
    }
    return apps
}

/** Start the session once Bluetooth may be used; null when it started, else the reason. */
@Composable
fun rememberStartSession(onError: (String?) -> Unit): () -> Unit {
    val session = LocalSession.current
    val context = LocalContext.current
    val refused = tr("Swift Click needs the Nearby devices permission to find controllers. " +
        "If Android no longer asks, allow it in App info › Permissions.")
    val withBluetooth = rememberWithBluetooth { onError(refused) }
    return {
        withBluetooth {
            try {
                if (!session.scanner.enabled) throw IllegalStateException("Turn Bluetooth on")
                session.startSession()
                RideService.start(context)
                onError(null)
            } catch (e: Exception) {
                onError(session.tr(e.message ?: e.javaClass.simpleName))
            }
        }
    }
}

/** The desktop rail's session box: what is connected, and the button that starts the ride. */
@Composable
private fun SessionDock(modifier: Modifier, narrow: Boolean = false) {
    val session = LocalSession.current
    val p = palette
    val settings by session.settings.collectAsStateWithLifecycle()
    val active by session.active.collectAsStateWithLifecycle()
    val stopping by session.stopping.collectAsStateWithLifecycle()
    val click by session.click.status.collectAsStateWithLifecycle()
    val di2 by session.di2.status.collectAsStateWithLifecycle()
    val apps = rememberConnectedApps()
    var error by remember { mutableStateOf<String?>(null) }
    val start = rememberStartSession { error = it }
    val app = session.ridingApp ?: RidingApp.MYWHOOSH
    // A reason not to start is out of date once a controller is found or changed.
    LaunchedEffect(settings.address, settings.di2Address, settings.devices) { error = null }

    // Each with whether it was found once: the session does not look for the others.
    val controllers = buildList {
        if (settings.usesClick) add(Triple(if (settings.model == "click_v1") "click-v1.png" else "click-right.png", "Click", click) to settings.address.isNotEmpty())
        if (settings.usesDi2) add(Triple(if (p.dark) "di2-lever-dark.png" else "di2-lever.png", "Di2", di2) to settings.di2Address.isNotEmpty())
    }
    // Only the controllers found once take part in the session.
    val saved = listOfNotNull(click.takeIf { settings.usesClick && settings.address.isNotEmpty() },
        di2.takeIf { settings.usesDi2 && settings.di2Address.isNotEmpty() })
    val controllerUp = saved.isNotEmpty() && saved.all { it.connected }
    // Says what is true now: nothing is "ready" until the controller and the riding app are connected.
    val state = when {
        stopping -> "Disconnecting…"
        // It gave up: the Controller page says why.
        active && saved.any { it.problem != null } -> "Di2 stopped · see the Controller page"
        active && controllerUp && apps.isNotEmpty() -> "Session running"
        active && !controllerUp -> "Connecting the controller…"
        active -> "Waiting for {app}…"
        saved.isEmpty() -> "No controller chosen yet"
        else -> "Not connected"
    }.let { tr(it).replace("{app}", RidingApp.NAMES.getValue(app)) }

    val running = active && controllerUp && apps.isNotEmpty()
    Column(modifier.padding(start = 12.dp, end = 12.dp, bottom = 8.dp)) {
        Column(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(if (running) p.live else p.surface)
                .border(1.dp, if (running) p.liveLine else p.border, RoundedCornerShape(16.dp))
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            val stateText = @Composable {
                Text(state, style = MaterialTheme.typography.labelMedium, maxLines = 2, overflow = TextOverflow.Ellipsis,
                    color = if (running) p.success else p.muted)
            }
            // With little room the state gets the whole width, above the pictures and the button.
            val tight = narrow || isTight()
            if (tight) stateText()
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (!tight) stateText()
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        for ((tile, found) in controllers) {
                            val (picture, name, status) = tile
                            DockTile(picture, name, linkWord(status, active && found), status.connected)
                        }
                        DockTile(APP_PICTURES.getValue(app), RidingApp.NAMES.getValue(app),
                            tr(when { apps.isNotEmpty() -> "Connected"; active -> "Waiting"; else -> "Offline" }), apps.isNotEmpty())
                    }
                }
                if (active) SecondaryButton(tr("Stop"), { session.stopSession() }, icon = Icons.Outlined.Stop)
                else PrimaryButton(tr("Start riding"), start, enabled = !stopping, icon = Icons.Outlined.PlayArrow)
            }
            error?.let { ErrorText(it) }
        }
    }
}

@Composable
private fun linkWord(status: LinkStatus, active: Boolean) = tr(when {
    status.connected -> "Connected"
    status.problem != null -> "Offline"
    active || status.running -> "Searching…"
    else -> "Offline"
})

@Composable
private fun DockTile(picture: String, name: String, state: String, live: Boolean) {
    val p = palette
    Box(Modifier.semantics(mergeDescendants = true) { contentDescription = "$name · $state" }) {
        Box(
            Modifier.size(38.dp).clip(RoundedCornerShape(10.dp)).background(if (live) p.surface else p.subtle)
                .border(1.dp, if (live) p.liveLine else p.subtle, RoundedCornerShape(10.dp)),
            contentAlignment = Alignment.Center,
        ) { Picture(picture, Modifier.size(28.dp)) }
        Box(
            Modifier.align(Alignment.BottomEnd).offset(3.dp, 3.dp).size(13.dp).clip(RoundedCornerShape(7.dp))
                .background(p.surface).padding(2.dp).clip(RoundedCornerShape(5.dp))
                .background(if (live) p.success else p.strongBorder),
        )
    }
}
