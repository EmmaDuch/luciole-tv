package io.github.emmaduch.luciole.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

/* Les couleurs du thème « Luciole » de la TV et de la page web */
val Bg = Color(0xFF1E2221)
val Panel = Color(0xFF242927)
val Card = Color(0xFF292F2D)
val Card2 = Color(0xFF303734)
val Line = Color(0xFF3A423F)
val TextMain = Color(0xFFEEF2EF)
val Soft = Color(0xFFB4BDB8)
val Muted = Color(0xFF86918B)
val Accent = Color(0xFFB6F23A)
val OnAccent = Color(0xFF0F1A02)
val Danger = Color(0xFFFF6B72)

private val scheme = darkColorScheme(
    primary = Accent,
    onPrimary = OnAccent,
    secondary = Accent,
    onSecondary = OnAccent,
    background = Bg,
    onBackground = TextMain,
    surface = Panel,
    onSurface = TextMain,
    surfaceVariant = Card,
    onSurfaceVariant = Soft,
    outline = Line,
    error = Danger,
    secondaryContainer = Card2,
    onSecondaryContainer = TextMain,
)

@Composable
fun LucioleTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = scheme, content = content)
}
