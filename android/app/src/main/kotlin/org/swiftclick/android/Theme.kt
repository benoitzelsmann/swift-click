package org.swiftclick.android

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// The desktop app's blue palette (swift_click/ui/theme.py).
private val Light = lightColorScheme(
    primary = Color(0xFF2563EB), onPrimary = Color.White,
    background = Color(0xFFF6F7F9), onBackground = Color(0xFF15171A),
    surface = Color.White, onSurface = Color(0xFF15171A),
    surfaceVariant = Color(0xFFF0F2F5), onSurfaceVariant = Color(0xFF5A6170),
    outline = Color(0xFFE2E5EA), error = Color(0xFFC0262D),
)
private val Dark = darkColorScheme(
    primary = Color(0xFF6EA8FE), onPrimary = Color(0xFF0B1220),
    background = Color(0xFF111317), onBackground = Color(0xFFEEF0F3),
    surface = Color(0xFF1A1D22), onSurface = Color(0xFFEEF0F3),
    surfaceVariant = Color(0xFF22262C), onSurfaceVariant = Color(0xFFA3AAB6),
    outline = Color(0xFF2C3138), error = Color(0xFFFF8A8A),
)

@Composable
fun SwiftClickTheme(mode: String = "system", content: @Composable () -> Unit) {
    val dark = when (mode) { "dark" -> true; "light" -> false; else -> isSystemInDarkTheme() }
    MaterialTheme(colorScheme = if (dark) Dark else Light, content = content)
}
