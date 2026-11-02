package app.gita.chat.ui.theme

import android.content.Context
import android.graphics.Typeface
import android.graphics.fonts.Font
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.font.AndroidFont
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontLoadingStrategy
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import app.gita.chat.R
import android.graphics.fonts.FontFamily as PlatformFontFamily
import android.graphics.fonts.FontStyle as PlatformFontStyle
import androidx.compose.ui.text.font.Font as ComposeFont

/**
 * Bundled Noto fonts for every supported script (res/font, OFL; see assets/licenses).
 *
 * On API 29+ each weight/style is one Typeface that chains all scripts with
 * Typeface.CustomFallbackBuilder, so any text (an English label next to a Tamil verse, a
 * Devanagari avagraha inside Tamil script, …) is shaped with the right Noto font, in real bold.
 * On API 26–28 the family of the UI language's script is used and the system's own fallback
 * fonts cover the rest.
 */
object AppFonts {
    private data class Script(val regular: Int, val bold: Int, val italic: Int? = null)

    private val LATIN = Script(R.font.noto_sans_regular, R.font.noto_sans_bold, R.font.noto_sans_italic)
    private val SCRIPTS = mapOf(
        "latn" to LATIN,
        "deva" to Script(R.font.noto_sans_devanagari_regular, R.font.noto_sans_devanagari_bold),
        "taml" to Script(R.font.noto_sans_tamil_regular, R.font.noto_sans_tamil_bold),
        "telu" to Script(R.font.noto_sans_telugu_regular, R.font.noto_sans_telugu_bold),
        "knda" to Script(R.font.noto_sans_kannada_regular, R.font.noto_sans_kannada_bold),
        "mlym" to Script(R.font.noto_sans_malayalam_regular, R.font.noto_sans_malayalam_bold),
        "beng" to Script(R.font.noto_sans_bengali_regular, R.font.noto_sans_bengali_bold),
        "gujr" to Script(R.font.noto_sans_gujarati_regular, R.font.noto_sans_gujarati_bold),
    )

    @Volatile private var cached: Pair<String, FontFamily>? = null

    /** The app font family; [primaryScript] (e.g. "taml") is the UI language's script. */
    fun family(primaryScript: String): FontFamily {
        cached?.let { (key, fam) -> if (key == primaryScript) return fam }
        val fam = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            FontFamily(
                ChainedFont(primaryScript, FontWeight.Normal, FontStyle.Normal),
                ChainedFont(primaryScript, FontWeight.Bold, FontStyle.Normal),
                ChainedFont(primaryScript, FontWeight.Normal, FontStyle.Italic),
                ChainedFont(primaryScript, FontWeight.Bold, FontStyle.Italic),
            )
        } else {
            val s = SCRIPTS[primaryScript] ?: LATIN
            FontFamily(
                listOfNotNull(
                    ComposeFont(s.regular, FontWeight.Normal),
                    ComposeFont(s.bold, FontWeight.Bold),
                    s.italic?.let { ComposeFont(it, FontWeight.Normal, FontStyle.Italic) },
                ),
            )
        }
        cached = primaryScript to fam
        return fam
    }

    /** One weight/style of the chained family; loaded synchronously from bundled resources. */
    @OptIn(ExperimentalTextApi::class)
    private class ChainedFont(
        val primaryScript: String,
        override val weight: FontWeight,
        override val style: FontStyle,
    ) : AndroidFont(FontLoadingStrategy.Blocking, Loader, FontVariation.Settings())

    @OptIn(ExperimentalTextApi::class)
    private object Loader : AndroidFont.TypefaceLoader {
        override fun loadBlocking(context: Context, font: AndroidFont): Typeface? {
            val f = font as ChainedFont
            return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) chained(context, f.primaryScript, f.weight, f.style) else null
        }

        override suspend fun awaitLoad(context: Context, font: AndroidFont): Typeface? = loadBlocking(context, font)
    }

    private val families = HashMap<String, List<PlatformFontFamily>>()

    @RequiresApi(Build.VERSION_CODES.Q)
    @Synchronized
    private fun chained(context: Context, primaryScript: String, weight: FontWeight, style: FontStyle): Typeface {
        val list = families.getOrPut(primaryScript) {
            val res = context.resources
            fun platform(s: Script): PlatformFontFamily {
                val b = PlatformFontFamily.Builder(Font.Builder(res, s.regular).setWeight(400).build())
                    .addFont(Font.Builder(res, s.bold).setWeight(700).build())
                s.italic?.let { b.addFont(Font.Builder(res, it).setWeight(400).setSlant(PlatformFontStyle.FONT_SLANT_ITALIC).build()) }
                return b.build()
            }
            // Latin first: digits, punctuation and Latin letters stay in Noto Sans in every
            // language. Then the UI script, then the others (scripts don't overlap, so order
            // only matters for shared marks like the danda).
            val order = listOf("latn", primaryScript) + SCRIPTS.keys.filter { it != "latn" && it != primaryScript }
            order.distinct().mapNotNull { SCRIPTS[it] }.map(::platform)
        }
        val builder = Typeface.CustomFallbackBuilder(list.first())
        list.drop(1).forEach { builder.addCustomFallback(it) }
        builder.setSystemFallback("sans-serif")
        val slant = if (style == FontStyle.Italic) PlatformFontStyle.FONT_SLANT_ITALIC else PlatformFontStyle.FONT_SLANT_UPRIGHT
        builder.setStyle(PlatformFontStyle(weight.weight, slant))
        return builder.build()
    }
}
