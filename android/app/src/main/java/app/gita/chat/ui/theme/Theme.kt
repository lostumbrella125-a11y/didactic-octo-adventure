package app.gita.chat.ui.theme

import android.content.Context
import android.content.ContextWrapper
import android.content.res.Configuration
import android.content.res.Resources
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import app.gita.chat.data.Languages
import app.gita.chat.data.TEXT_SCALES
import java.util.Locale

/** Colours beyond Material's: scripture vs explanation vs interpretation must look different. */
@Immutable
data class GitaColors(
    val scriptureBg: Color,
    val scriptureBorder: Color,
    val scriptureText: Color,
    val explanationBg: Color,
    val explanationLabel: Color,
    val interpretationBg: Color,
    val interpretationBar: Color,
    val interpretationLabel: Color,
    val muted: Color,
    val userBubble: Color,
)

private val LightGita = GitaColors(
    scriptureBg = Color(0xFFFFF7EA),
    scriptureBorder = Color(0xFFE9D3AE),
    scriptureText = Color(0xFF5A2E00),
    explanationBg = Color(0xFFF1F2F4),
    explanationLabel = Color(0xFF4F5560),
    interpretationBg = Color(0xFFF2F5FA),
    interpretationBar = Color(0xFF5A6E94),
    interpretationLabel = Color(0xFF3E5078),
    muted = Color(0xFF5F5B55),
    userBubble = Color(0xFFF0EBE3),
)

private val DarkGita = GitaColors(
    scriptureBg = Color(0xFF2A2117),
    scriptureBorder = Color(0xFF5C4628),
    scriptureText = Color(0xFFF6D9AE),
    explanationBg = Color(0xFF26282C),
    explanationLabel = Color(0xFFB8BDC6),
    interpretationBg = Color(0xFF1E2430),
    interpretationBar = Color(0xFF8EA3CC),
    interpretationLabel = Color(0xFFB6C6E6),
    muted = Color(0xFFB4AEA6),
    userBubble = Color(0xFF2E2A25),
)

val LocalGitaColors = staticCompositionLocalOf { LightGita }

private val LightScheme = lightColorScheme(
    primary = Color(0xFF7A4100),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFFFDDB8),
    onPrimaryContainer = Color(0xFF2A1700),
    secondary = Color(0xFF5A6E94),
    background = Color(0xFFFFFCF7),
    onBackground = Color(0xFF1F1B16),
    surface = Color(0xFFFFFCF7),
    onSurface = Color(0xFF1F1B16),
    surfaceVariant = Color(0xFFF0EBE3),
    onSurfaceVariant = Color(0xFF4E4639),
    outline = Color(0xFF8A8174),
    error = Color(0xFFB3261E),
    errorContainer = Color(0xFFFBE9E7),
    onErrorContainer = Color(0xFF5F1410),
)

private val DarkScheme = darkColorScheme(
    primary = Color(0xFFFFB86B),
    onPrimary = Color(0xFF482900),
    primaryContainer = Color(0xFF673D00),
    secondary = Color(0xFF8EA3CC),
    background = Color(0xFF17130F),
    onBackground = Color(0xFFEDE0D4),
    surface = Color(0xFF17130F),
    onSurface = Color(0xFFEDE0D4),
    surfaceVariant = Color(0xFF2E2A25),
    onSurfaceVariant = Color(0xFFD3C4B4),
    errorContainer = Color(0xFF5F1410),
    onErrorContainer = Color(0xFFFFDAD6),
)

/** Generous line height: Indic scripts have tall stacked conjuncts and vowel signs. */
private fun typography(family: FontFamily): Typography {
    val lh = LineHeightStyle(LineHeightStyle.Alignment.Center, LineHeightStyle.Trim.None)
    fun s(size: Int, line: Double, weight: FontWeight = FontWeight.Normal) =
        TextStyle(fontFamily = family, fontSize = size.sp, lineHeight = line.em, fontWeight = weight, lineHeightStyle = lh)
    return Typography(
        headlineSmall = s(24, 1.45, FontWeight.Bold),
        titleLarge = s(22, 1.45, FontWeight.Bold),
        titleMedium = s(19, 1.5, FontWeight.Bold),
        titleSmall = s(17, 1.5, FontWeight.Bold),
        bodyLarge = s(18, 1.6),
        bodyMedium = s(16, 1.6),
        bodySmall = s(14, 1.55),
        labelLarge = s(17, 1.4, FontWeight.Bold),
        labelMedium = s(15, 1.4, FontWeight.Bold),
        labelSmall = s(13, 1.4, FontWeight.Bold),
    )
}

/**
 * App theme. [language] sets the UI locale (strings, dates) at Compose level, so the app
 * follows the profile language without recreating the activity; [textSizeStep] scales all text
 * (TEXT_SCALES) on top of the system font scale.
 */
@Composable
fun GitaTheme(
    language: String,
    textSizeStep: Int = 0,
    dark: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    val baseContext = LocalContext.current
    val baseConfig = LocalConfiguration.current
    val locale = remember(language) { Locale.forLanguageTag(language) }
    val config = remember(baseConfig, locale) {
        Configuration(baseConfig).apply { setLocale(locale); setLayoutDirection(locale) }
    }
    val localized = remember(baseContext, config) { LocalizedContext(baseContext, config) }
    val density = LocalDensity.current
    val scale = TEXT_SCALES[textSizeStep.coerceIn(0, TEXT_SCALES.lastIndex)]
    val scaledDensity = remember(density, scale) { Density(density.density, density.fontScale * scale) }
    val family = remember(language) { AppFonts.family(Languages.of(language).script) }
    CompositionLocalProvider(
        LocalContext provides localized,
        LocalConfiguration provides config,
        LocalDensity provides scaledDensity,
        LocalGitaColors provides if (dark) DarkGita else LightGita,
        LocalAppLanguage provides language,
    ) {
        MaterialTheme(
            colorScheme = if (dark) DarkScheme else LightScheme,
            typography = typography(family),
            content = content,
        )
    }
}

val LocalAppLanguage = staticCompositionLocalOf { "en" }

/** Keeps the activity as base (startActivity etc. still work) but serves localized resources. */
private class LocalizedContext(base: Context, config: Configuration) : ContextWrapper(base) {
    private val res: Resources = base.createConfigurationContext(config).resources
    override fun getResources(): Resources = res
}
