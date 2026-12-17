package org.swiftclick.android

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import org.swiftclick.android.ui.Appearance
import org.swiftclick.android.ui.SwiftClickApp as AppContent

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val session = (application as SwiftClickApp).session
        setContent {
            val appearance = remember { Appearance(session) }
            val dark = when (appearance.theme) { "dark" -> true; "light" -> false; else -> isSystemInDarkTheme() }
            // The status and navigation bar icons follow the app's theme, not only the phone's.
            LaunchedEffect(dark) {
                val style = SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT) { dark }
                enableEdgeToEdge(statusBarStyle = style, navigationBarStyle = style)
            }
            SwiftClickTheme(appearance.theme) { AppContent(session, appearance) }
        }
    }
}
