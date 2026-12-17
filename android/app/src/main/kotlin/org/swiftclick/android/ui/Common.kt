package org.swiftclick.android.ui

import androidx.compose.ui.unit.sp
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.foundation.text.BasicText
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.semantics.Role
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.selection.selectable
import android.content.Context
import android.graphics.BitmapFactory
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Check
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import org.swiftclick.android.LocalPalette
import org.swiftclick.android.Palette
import org.swiftclick.android.ride.RideSession

val LocalSession = compositionLocalOf<RideSession> { error("No session") }

/** Translate an English source string (the desktop's fr.json, then Android's own sentences). */
val LocalTr = compositionLocalOf<(String) -> String> { { it } }

@Composable
fun tr(text: String) = LocalTr.current(text)

val palette: Palette @Composable get() = LocalPalette.current

// --- Pictures: the desktop's own files, shipped as assets ---

private val pictures = HashMap<String, ImageBitmap?>()

fun picture(context: Context, name: String): ImageBitmap? = synchronized(pictures) {
    pictures.getOrPut(name) {
        runCatching { context.assets.open(name).use { BitmapFactory.decodeStream(it).asImageBitmap() } }.getOrNull()
    }
}

@Composable
fun Picture(name: String, modifier: Modifier = Modifier, scale: ContentScale = ContentScale.Fit) {
    val context = LocalContext.current
    val bitmap = remember(name) { picture(context, name) } ?: return
    Image(bitmap, contentDescription = null, modifier = modifier, contentScale = scale)
}

// --- Page layout ---

/** A page: its title as on the desktop, then cards 14 dp apart. */
@Composable
fun Page(title: String, content: @Composable ColumnScope.() -> Unit) {
    Column(
        Modifier.fillMaxSize().background(palette.canvas).verticalScroll(rememberScrollState())
            .padding(start = 18.dp, end = 18.dp, top = 22.dp, bottom = 24.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Text(title, style = MaterialTheme.typography.headlineMedium, color = palette.text,
            modifier = Modifier.padding(bottom = 4.dp))
        content()
    }
}

/** The question above a choice, in the desktop's semibold. */
@Composable
fun Question(text: String, modifier: Modifier = Modifier) {
    Text(text, modifier, style = MaterialTheme.typography.titleMedium, color = palette.text)
}

@Composable
fun Muted(text: String, modifier: Modifier = Modifier, small: Boolean = false) {
    Text(text, modifier, color = palette.muted,
        style = if (small) MaterialTheme.typography.bodySmall else MaterialTheme.typography.bodyMedium)
}

@Composable
fun ErrorText(text: String) {
    Text(text, color = palette.danger, style = MaterialTheme.typography.bodyMedium,
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(palette.subtle)
            .padding(horizontal = 12.dp, vertical = 8.dp))
}

/** card: surface, 1 dp border, 16 dp corners; live cards turn green like the desktop's. */
@Composable
fun Card(
    modifier: Modifier = Modifier,
    live: Boolean = false,
    selected: Boolean = false,
    padding: PaddingValues = PaddingValues(18.dp),
    spacing: Dp = 12.dp,
    content: @Composable ColumnScope.() -> Unit,
) {
    val p = palette
    val (fill, line) = when {
        selected -> p.selection to p.accent
        live -> p.live to p.liveLine
        else -> p.surface to p.border
    }
    Column(
        modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(fill)
            .border(1.dp, line, RoundedCornerShape(16.dp)).padding(padding),
        verticalArrangement = Arrangement.spacedBy(spacing),
    ) { content() }
}

/** A card's footer line, above a top border (cardFooter). */
@Composable
fun CardFooter(content: @Composable RowScope.() -> Unit) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Divider()
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp), content = content)
    }
}

@Composable
fun Divider() {
    Box(Modifier.fillMaxWidth().heightIn(1.dp, 1.dp).background(palette.border))
}

// --- Buttons, as the desktop draws them ---

private val ButtonShape = RoundedCornerShape(10.dp)

@Composable
private fun BaseButton(
    text: String, onClick: () -> Unit, modifier: Modifier, enabled: Boolean,
    fill: Color, line: Color, ink: Color, icon: ImageVector?, busy: Boolean, weight: FontWeight,
) {
    val p = palette
    Row(
        modifier.heightIn(min = 44.dp).clip(ButtonShape)
            .background(if (enabled) fill else p.disabledSurface)
            .border(1.dp, if (enabled) line else p.border, ButtonShape)
            .clickable(enabled = enabled && !busy, onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Center,
    ) {
        val color = if (enabled) ink else p.disabled
        if (busy) CircularProgressIndicator(Modifier.size(16.dp), color = color, strokeWidth = 2.dp)
        else if (icon != null) Icon(icon, null, Modifier.size(18.dp), tint = color)
        if (busy || icon != null) Spacer(Modifier.width(8.dp))
        Text(text, color = color, fontWeight = weight, style = MaterialTheme.typography.labelLarge, maxLines = 1)
    }
}

/** QPushButton#primary */
@Composable
fun PrimaryButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true,
                  icon: ImageVector? = null, busy: Boolean = false) {
    val p = palette
    BaseButton(text, onClick, modifier, enabled, p.accent, p.accent, p.onAccent, icon, busy, FontWeight.SemiBold)
}

/** QPushButton: surface with a border. */
@Composable
fun SecondaryButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true,
                    icon: ImageVector? = null, busy: Boolean = false, danger: Boolean = false) {
    val p = palette
    BaseButton(text, onClick, modifier, enabled, p.surface, p.border, if (danger) p.danger else p.text, icon, busy, FontWeight.Medium)
}

/** QPushButton#link */
@Composable
fun LinkButton(text: String, onClick: () -> Unit, enabled: Boolean = true, danger: Boolean = false) {
    val p = palette
    Text(text, Modifier.clip(ButtonShape).clickable(enabled = enabled, onClick = onClick).padding(horizontal = 4.dp, vertical = 8.dp),
        color = when { !enabled -> p.disabled; danger -> p.danger; else -> p.accent },
        style = MaterialTheme.typography.labelLarge)
}

/** QPushButton#choice: subtle until chosen, then the selection blue with an accent border. */
@Composable
fun Choice(
    text: String, selected: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier,
    enabled: Boolean = true, leading: (@Composable () -> Unit)? = null,
) {
    val p = palette
    Row(
        modifier.heightIn(min = 42.dp).clip(ButtonShape)
            .background(when { selected -> p.selection; enabled -> p.subtle; else -> p.disabledSurface })
            .border(1.dp, if (selected) p.accent else Color.Transparent, ButtonShape)
            .clickable(enabled = enabled, onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 9.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        leading?.invoke()
        Text(text, color = if (enabled) p.text else p.disabled, style = MaterialTheme.typography.labelLarge,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium, maxLines = 1)
    }
}

/**
 * A segmented bar: the options share the width in equal parts, the chosen one raised in the surface
 * colour with an accent outline and text.
 */
@Composable
fun <T> Choices(options: List<Pair<T, String>>, selected: T?, enabled: Boolean = true,
                leading: (@Composable (T) -> Unit)? = null, onChoose: (T) -> Unit) {
    val p = palette
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(13.dp)).background(if (enabled) p.subtle else p.disabledSurface)
            .border(1.dp, p.border, RoundedCornerShape(13.dp)).padding(4.dp).selectableGroup(),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        for ((value, label) in options) {
            val chosen = selected == value
            val modifier = Modifier.weight(1f).heightIn(min = 44.dp).clip(RoundedCornerShape(10.dp))
                .background(if (chosen) p.surface else Color.Transparent)
                .border(if (chosen) 1.5.dp else 0.dp, if (chosen) p.accent else Color.Transparent, RoundedCornerShape(10.dp))
                .selectable(chosen, enabled = enabled, role = Role.Tab) { onChoose(value) }
            val text = @Composable {
                // One word stays on one line, smaller if it must: never cut inside a word.
                val style = MaterialTheme.typography.labelLarge.copy(textAlign = TextAlign.Center,
                    color = when { !enabled -> p.disabled; chosen -> p.accent; else -> p.text },
                    fontWeight = if (chosen) FontWeight.SemiBold else FontWeight.Medium)
                BasicText(label, style = style, maxLines = if (' ' in label) 2 else 1, overflow = TextOverflow.Ellipsis,
                    autoSize = TextAutoSize.StepBased(minFontSize = 11.sp, maxFontSize = style.fontSize))
            }
            // With a picture, it goes above the words so a name is never cut.
            if (leading != null) Column(modifier.padding(horizontal = 4.dp, vertical = 8.dp),
                horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(5.dp, Alignment.CenterVertically)) {
                leading(value)
                text()
            } else Box(modifier.padding(horizontal = 6.dp, vertical = 6.dp), contentAlignment = Alignment.Center) { text() }
        }
    }
}

/** QPushButton#assignment: the action a gesture runs. */
@Composable
fun Assignment(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, icon: (@Composable () -> Unit)? = null,
               dimmed: Boolean = false, warning: Boolean = false) {
    val p = palette
    Row(
        modifier.heightIn(min = 38.dp).clip(RoundedCornerShape(9.dp)).background(p.subtle).clickable(onClick = onClick)
            .padding(horizontal = 10.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(7.dp),
    ) {
        icon?.invoke()
        Text(text, color = when { warning -> p.danger; dimmed -> p.muted; else -> p.text },
            style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium,
            maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** QLabel#pill */
@Composable
fun Pill(text: String) {
    Text(text, Modifier.clip(RoundedCornerShape(11.dp)).background(palette.subtle).padding(horizontal = 10.dp, vertical = 4.dp),
        style = MaterialTheme.typography.labelSmall, color = palette.text)
}

/** The rounded square behind a controller's or app's picture (photoTile / iconBadge). */
@Composable
fun Tile(size: Dp, live: Boolean = false, accent: Boolean = false, content: @Composable () -> Unit) {
    val p = palette
    Box(
        Modifier.size(size).clip(RoundedCornerShape(size / 6)).background(when { accent -> p.selection; live -> p.surface; else -> p.subtle }),
        contentAlignment = Alignment.Center,
    ) { content() }
}

/** A coloured status word: green once connected, red on a problem. */
@Composable
fun StateText(text: String, on: Boolean, problem: Boolean = false, small: Boolean = false) {
    val p = palette
    Text(text, color = when { problem -> p.danger; on -> p.success; else -> p.muted },
        style = if (small) MaterialTheme.typography.bodySmall else MaterialTheme.typography.bodyMedium,
        fontWeight = if (on) FontWeight.SemiBold else FontWeight.Normal, maxLines = 2, overflow = TextOverflow.Ellipsis)
}

@Composable
fun Toggle(label: String, checked: Boolean, onChange: (Boolean) -> Unit, enabled: Boolean = true, hint: String? = null) {
    Row(Modifier.fillMaxWidth().clickable(enabled = enabled) { onChange(!checked) }, verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(label, style = MaterialTheme.typography.bodyLarge, color = palette.text)
            hint?.let { Muted(it, small = true) }
        }
        androidx.compose.material3.Switch(checked = checked, onCheckedChange = onChange, enabled = enabled,
            colors = androidx.compose.material3.SwitchDefaults.colors(
                checkedTrackColor = palette.accent, checkedThumbColor = palette.onAccent,
                uncheckedTrackColor = palette.subtle, uncheckedBorderColor = palette.strongBorder,
                uncheckedThumbColor = palette.strongBorder))
    }
}

/** A label on the left and its control on the right, as the desktop's settings rows. */
@Composable
fun SettingRow(label: String, content: @Composable () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(label, style = MaterialTheme.typography.titleMedium, color = palette.text)
        content()
    }
}

@Composable
fun Surfaced(content: @Composable () -> Unit) = Surface(color = palette.canvas, content = content)

/** A numbered step; once done its number turns into a green check. */
@Composable
fun Step(number: Int, text: String, done: Boolean = false) {
    val p = palette
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.Top) {
        Box(Modifier.size(26.dp).clip(RoundedCornerShape(13.dp)).background(if (done) p.live else p.selection),
            contentAlignment = Alignment.Center) {
            if (done) androidx.compose.material3.Icon(Icons.Outlined.Check, null,
                Modifier.size(16.dp), tint = p.success)
            else Text("$number", color = p.accent, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.labelMedium)
        }
        Text(text, Modifier.weight(1f).padding(top = 3.dp), style = MaterialTheme.typography.bodyMedium,
            color = if (done) p.muted else p.text)
    }
}
