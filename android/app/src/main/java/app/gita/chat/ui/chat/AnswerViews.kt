package app.gita.chat.ui.chat

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import app.gita.chat.R
import app.gita.chat.data.VerseCard
import app.gita.chat.ui.markdown.Markdown
import app.gita.chat.ui.theme.LocalGitaColors

/** Renders the contract 4.4 Markdown subset. */
@Composable
fun MarkdownView(blocks: List<Markdown.Block>, modifier: Modifier = Modifier) {
    val colors = LocalGitaColors.current
    val quote = SpanStyle(color = colors.scriptureText, fontStyle = FontStyle.Italic)
    val body = MaterialTheme.typography.bodyLarge
    Column(modifier, verticalArrangement = Arrangement.spacedBy(10.dp)) {
        for (b in blocks) when (b) {
            is Markdown.Block.Heading -> Text(
                Markdown.annotate(b.text, quote, boldAll = true),
                style = if (b.level <= 2) MaterialTheme.typography.titleMedium else MaterialTheme.typography.titleSmall,
            )
            is Markdown.Block.Paragraph -> Text(Markdown.annotate(b.text, quote), style = body)
            is Markdown.Block.Bullets -> Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                b.items.forEach { item ->
                    Row {
                        Text("•", style = body, modifier = Modifier.width(22.dp))
                        Text(Markdown.annotate(item, quote), style = body, modifier = Modifier.weight(1f))
                    }
                }
            }
            is Markdown.Block.Numbered -> Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                b.items.forEachIndexed { i, item ->
                    Row {
                        Text("${b.start + i}.", style = body, modifier = Modifier.width(30.dp))
                        Text(Markdown.annotate(item, quote), style = body, modifier = Modifier.weight(1f))
                    }
                }
            }
        }
    }
}

@Composable
fun MarkdownText(markdown: String, modifier: Modifier = Modifier) {
    val blocks = remember(markdown) { Markdown.parse(markdown) }
    MarkdownView(blocks, modifier)
}

/**
 * The interpretation part (section "interpretation"): visibly separate from scripture, with a
 * side bar, its own background and a label. If the text starts with a bold-only line (the
 * pipeline's localized "Interpretation (not scripture):" heading) that line becomes the label.
 */
@Composable
fun InterpretationBlock(markdown: String, modifier: Modifier = Modifier) {
    val colors = LocalGitaColors.current
    val parsed = remember(markdown) { splitLabel(Markdown.parse(markdown)) }
    val label = parsed.first ?: stringResource(R.string.interpretation_label)
    Surface(
        color = colors.interpretationBg,
        shape = RoundedCornerShape(topEnd = 12.dp, bottomEnd = 12.dp),
        modifier = modifier.fillMaxWidth().drawBehind {
            drawRect(colors.interpretationBar, size = Size(4.dp.toPx(), size.height))
        },
    ) {
        Column(Modifier.padding(start = 18.dp, end = 14.dp, top = 14.dp, bottom = 14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(label, style = MaterialTheme.typography.labelLarge, color = colors.interpretationLabel)
            MarkdownView(parsed.second)
        }
    }
}

internal fun splitLabel(blocks: List<Markdown.Block>): Pair<String?, List<Markdown.Block>> {
    val first = blocks.firstOrNull()
    val label = when (first) {
        is Markdown.Block.Heading -> Markdown.plain(first.text)
        is Markdown.Block.Paragraph -> if (first.text.isNotEmpty() && first.text.all { it.bold || it.text.isBlank() }) Markdown.plain(first.text) else null
        else -> null
    }?.trim()?.trimEnd(':', '：')?.trim()?.takeIf { it.isNotEmpty() && it.length <= 80 }
    return if (label != null) label to blocks.drop(1) else null to blocks
}

/** Speaker names are stored in English; shown with a localized name when known. */
@Composable
private fun speakerName(stored: String): String = when (stored) {
    "Krishna" -> stringResource(R.string.speaker_krishna)
    "Arjuna" -> stringResource(R.string.speaker_arjuna)
    "Sanjaya" -> stringResource(R.string.speaker_sanjaya)
    "Dhritarashtra" -> stringResource(R.string.speaker_dhritarashtra)
    else -> stored
}

/**
 * A verse card (contract section 6): Sanskrit in Devanagari, the transliteration in the user's
 * script (or IAST), the Besant English translation with its translator, and the generated
 * meaning line, labelled as explanation and styled unlike scripture.
 */
@Composable
fun VerseCardView(card: VerseCard, language: String, modifier: Modifier = Modifier) {
    val colors = LocalGitaColors.current
    val type = MaterialTheme.typography
    Surface(
        color = colors.scriptureBg,
        border = BorderStroke(1.dp, colors.scriptureBorder),
        shape = RoundedCornerShape(12.dp),
        modifier = modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Column {
                Text(stringResource(R.string.verse_title, card.id), style = type.labelLarge, color = colors.scriptureText)
                Text(
                    stringResource(R.string.verse_speaker, speakerName(card.speaker), speakerName(card.addressee)),
                    style = type.bodySmall, color = colors.muted,
                )
            }
            Text(
                card.sanskrit,
                style = type.bodyLarge.copy(fontSize = 20.sp, lineHeight = 1.75.em, fontWeight = FontWeight.Normal),
                color = colors.scriptureText,
            )
            val translit = card.userScript?.text ?: card.iast.takeIf { language != "hi" && language != "mr" }
            if (translit != null) {
                Text(
                    translit,
                    style = type.bodyLarge.copy(lineHeight = 1.7.em),
                    fontStyle = if (card.userScript == null) FontStyle.Italic else FontStyle.Normal,
                    color = colors.scriptureText,
                )
            }
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(stringResource(R.string.verse_translation_label), style = type.labelSmall, color = colors.muted)
                Text(card.translation, style = type.bodyLarge, color = colors.scriptureText)
                Text("— ${card.translator}", style = type.bodySmall, color = colors.muted, textAlign = TextAlign.End, modifier = Modifier.fillMaxWidth())
            }
            card.meaning?.let { meaning ->
                Surface(color = colors.explanationBg, shape = RoundedCornerShape(8.dp), modifier = Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(stringResource(R.string.verse_explanation_label), style = type.labelMedium, color = colors.explanationLabel)
                        Text(meaning, style = type.bodyMedium, color = MaterialTheme.colorScheme.onSurface)
                    }
                }
            }
        }
    }
}
