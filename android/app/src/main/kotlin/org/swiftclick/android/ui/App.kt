package org.swiftclick.android.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import org.swiftclick.android.R
import org.swiftclick.android.ride.RideSession

private val PAGES = listOf(
    "Controller" to R.drawable.ic_page_controller,
    "Riding app" to R.drawable.ic_page_app,
    "Buttons" to R.drawable.ic_page_buttons,
    "Settings" to R.drawable.ic_page_settings,
    "Help" to R.drawable.ic_page_help,
)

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
        Scaffold(bottomBar = {
            NavigationBar {
                PAGES.forEachIndexed { index, (title, icon) ->
                    NavigationBarItem(
                        selected = page == index,
                        onClick = { page = index },
                        icon = { Icon(painterResource(icon), contentDescription = null) },
                        label = { Text(tr(title), maxLines = 1) },
                    )
                }
            }
        }) { padding ->
            Box(Modifier.padding(padding)) {
                when (page) {
                    0 -> ControllerPage()
                    1 -> RidingAppPage()
                    2 -> ButtonsPage()
                    3 -> SettingsPage(appearance)
                    else -> HelpPage()
                }
            }
        }
    }
}
