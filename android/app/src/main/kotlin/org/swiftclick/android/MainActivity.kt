package org.swiftclick.android

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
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
            SwiftClickTheme(appearance.theme) { AppContent(session, appearance) }
        }
    }
}
