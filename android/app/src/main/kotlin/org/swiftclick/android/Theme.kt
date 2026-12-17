package org.swiftclick.android

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** The desktop's semantic colours, token for token (swift_click/ui/theme.py). */
@Immutable
data class Palette(
    val dark: Boolean,
    val text: Color, val muted: Color, val canvas: Color, val surface: Color, val subtle: Color,
    val hover: Color, val pressed: Color, val border: Color, val strongBorder: Color,
    val accent: Color, val accentHover: Color, val onAccent: Color, val selection: Color,
    val disabled: Color, val disabledSurface: Color, val success: Color, val danger: Color,
    val nav: Color, val live: Color, val liveLine: Color,
)

private fun c(hex: Long) = Color(0xFF000000 or hex)

val LightPalette = Palette(false,
    text = c(0x15171a), muted = c(0x5a6170), canvas = c(0xf6f7f9), surface = c(0xffffff), subtle = c(0xf0f2f5),
    hover = c(0xe8ebf0), pressed = c(0xdfe3ea), border = c(0xe2e5ea), strongBorder = c(0xb4bac5),
    accent = c(0x2563eb), accentHover = c(0x1d4fd8), onAccent = c(0xffffff), selection = c(0xe7effd),
    disabled = c(0x8a909b), disabledSurface = c(0xeef0f3), success = c(0x1f7a45), danger = c(0xc0262d),
    nav = c(0xeff1f4), live = c(0xeaf6ef), liveLine = c(0xa7d7b9),
)

val DarkPalette = Palette(true,
    text = c(0xeef0f3), muted = c(0xa3aab6), canvas = c(0x111317), surface = c(0x1a1d22), subtle = c(0x22262c),
    hover = c(0x2a2f36), pressed = c(0x323840), border = c(0x2c3138), strongBorder = c(0x5d6470),
    accent = c(0x6ea8fe), accentHover = c(0x8bb9ff), onAccent = c(0x0b1220), selection = c(0x1d3354),
    disabled = c(0x7d838e), disabledSurface = c(0x1f2227), success = c(0x6fd39a), danger = c(0xff8a8a),
    nav = c(0x1e2126), live = c(0x16301f), liveLine = c(0x2f6a45),
)

val LocalPalette = staticCompositionLocalOf { LightPalette }

private fun scheme(p: Palette) = (if (p.dark) darkColorScheme() else lightColorScheme()).copy(
    primary = p.accent, onPrimary = p.onAccent, primaryContainer = p.selection, onPrimaryContainer = p.text,
    secondary = p.accent, onSecondary = p.onAccent, secondaryContainer = p.selection, onSecondaryContainer = p.text,
    background = p.canvas, onBackground = p.text, surface = p.surface, onSurface = p.text,
    surfaceVariant = p.subtle, onSurfaceVariant = p.muted, surfaceContainer = p.surface,
    surfaceContainerLow = p.surface, surfaceContainerHigh = p.surface, surfaceContainerHighest = p.subtle,
    surfaceContainerLowest = p.surface, outline = p.border, outlineVariant = p.border, error = p.danger,
)

// Sizes of the desktop (14 px body, 26 px page titles), a notch larger for a phone held at arm's length.
private val Type = Typography().let { t ->
    t.copy(
        headlineMedium = TextStyle(fontSize = 28.sp, fontWeight = FontWeight.Bold, lineHeight = 34.sp),
        titleLarge = TextStyle(fontSize = 19.sp, fontWeight = FontWeight.Bold, lineHeight = 24.sp),
        titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold, lineHeight = 22.sp),
        bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 22.sp),
        bodyMedium = TextStyle(fontSize = 15.sp, lineHeight = 21.sp),
        bodySmall = TextStyle(fontSize = 13.sp, lineHeight = 18.sp),
        labelLarge = TextStyle(fontSize = 15.sp, fontWeight = FontWeight.Medium, lineHeight = 20.sp),
        labelMedium = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.SemiBold, lineHeight = 18.sp),
        labelSmall = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.Medium, lineHeight = 16.sp),
    )
}

@Composable
fun SwiftClickTheme(mode: String = "system", content: @Composable () -> Unit) {
    val dark = when (mode) { "dark" -> true; "light" -> false; else -> isSystemInDarkTheme() }
    val palette = if (dark) DarkPalette else LightPalette
    CompositionLocalProvider(LocalPalette provides palette) {
        MaterialTheme(colorScheme = scheme(palette), typography = Type, content = content)
    }
}
