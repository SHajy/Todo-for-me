package app.todo.android.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.shape.RoundedCornerShape

/** Design tokens mirror static/src/tokens.css: indigo accent, calm neutrals, light and dark. */
@Immutable
class Extra(val p1: Color, val p2: Color, val p3: Color, val p4: Color, val ok: Color, val warn: Color, val warnSoft: Color, val okSoft: Color) {
    fun priority(p: Int) = when (p) { 1 -> p1; 2 -> p2; 3 -> p3; else -> p4 }
}

val LocalExtra = staticCompositionLocalOf { lightExtra }

private val lightExtra = Extra(Color(0xFFD4213D), Color(0xFFC2570C), Color(0xFF2563EB), Color(0xFF7B8499),
    Color(0xFF157A3B), Color(0xFFA8480A), Color(0xFFFFF1DE), Color(0xFFE4F6EA))
private val darkExtra = Extra(Color(0xFFFF7B8F), Color(0xFFFB923C), Color(0xFF6EA0FF), Color(0xFF8791AA),
    Color(0xFF4ADE80), Color(0xFFFBBF4D), Color(0xFF2B1F0A), Color(0xFF0F2A1A))

private val light = lightColorScheme(
    primary = Color(0xFF4F46E5), onPrimary = Color.White, primaryContainer = Color(0xFFECEEFF), onPrimaryContainer = Color(0xFF4338CA),
    background = Color(0xFFF5F6FA), onBackground = Color(0xFF0F1424), surface = Color(0xFFFFFFFF), onSurface = Color(0xFF0F1424),
    surfaceVariant = Color(0xFFF0F2F8), onSurfaceVariant = Color(0xFF525C75), outline = Color(0xFFC9D0E0), outlineVariant = Color(0xFFE2E6F0),
    error = Color(0xFFC81E3A), errorContainer = Color(0xFFFDECEF), onErrorContainer = Color(0xFFC81E3A),
    surfaceContainer = Color(0xFFFFFFFF), surfaceContainerHigh = Color(0xFFF0F2F8), surfaceContainerLow = Color(0xFFF5F6FA),
    secondaryContainer = Color(0xFFECEEFF), onSecondaryContainer = Color(0xFF4338CA),
)
private val dark = darkColorScheme(
    primary = Color(0xFF8B95F8), onPrimary = Color(0xFF0A0C13), primaryContainer = Color(0xFF1B1F3F), onPrimaryContainer = Color(0xFFAAB3FB),
    background = Color(0xFF0A0C13), onBackground = Color(0xFFE9ECF5), surface = Color(0xFF11141E), onSurface = Color(0xFFE9ECF5),
    surfaceVariant = Color(0xFF181C29), onSurfaceVariant = Color(0xFF9CA5BF), outline = Color(0xFF394160), outlineVariant = Color(0xFF242A3C),
    error = Color(0xFFFF8196), errorContainer = Color(0xFF2C121B), onErrorContainer = Color(0xFFFF8196),
    surfaceContainer = Color(0xFF11141E), surfaceContainerHigh = Color(0xFF181C29), surfaceContainerLow = Color(0xFF0A0C13),
    secondaryContainer = Color(0xFF1B1F3F), onSecondaryContainer = Color(0xFFAAB3FB),
)

private val font = FontFamily.SansSerif
private val typography = Typography(
    titleLarge = TextStyle(fontFamily = font, fontWeight = FontWeight.SemiBold, fontSize = 22.sp, letterSpacing = (-0.3).sp),
    titleMedium = TextStyle(fontFamily = font, fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
    bodyLarge = TextStyle(fontFamily = font, fontSize = 16.sp, lineHeight = 22.sp),
    bodyMedium = TextStyle(fontFamily = font, fontSize = 14.sp, lineHeight = 20.sp),
    bodySmall = TextStyle(fontFamily = font, fontSize = 12.sp, lineHeight = 16.sp),
    labelLarge = TextStyle(fontFamily = font, fontWeight = FontWeight.Medium, fontSize = 14.sp),
    labelMedium = TextStyle(fontFamily = font, fontWeight = FontWeight.Medium, fontSize = 12.sp),
)
private val shapes = Shapes(small = RoundedCornerShape(8.dp), medium = RoundedCornerShape(12.dp), large = RoundedCornerShape(16.dp))

/** [mode]: "system" | "light" | "dark". */
@Composable
fun TodoTheme(mode: String, content: @Composable () -> Unit) {
    val isDark = when (mode) { "dark" -> true; "light" -> false; else -> isSystemInDarkTheme() }
    CompositionLocalProvider(LocalExtra provides if (isDark) darkExtra else lightExtra) {
        MaterialTheme(colorScheme = if (isDark) dark else light, typography = typography, shapes = shapes, content = content)
    }
}

val extra: Extra @Composable get() = LocalExtra.current
