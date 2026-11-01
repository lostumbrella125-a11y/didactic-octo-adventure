package app.gita.chat.ui.markdown

import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle

/**
 * The Markdown subset of contract 4.4: paragraphs, **bold**, *italic*, bullet and numbered
 * lists, ### headings and inline quotes “…” (16.21). No HTML, images, tables or links (they are
 * shown as plain text). Works on partial text while an answer streams: an unclosed ** or *
 * applies to the rest of the run instead of showing the markers.
 */
object Markdown {
    sealed interface Block {
        data class Heading(val level: Int, val text: List<Span>) : Block
        data class Paragraph(val text: List<Span>) : Block
        data class Bullets(val items: List<List<Span>>) : Block
        data class Numbered(val start: Int, val items: List<List<Span>>) : Block
    }

    /** A run of text with its inline styles. [quote] marks a scripture quote “…” (2.47). */
    data class Span(val text: String, val bold: Boolean = false, val italic: Boolean = false, val quote: Boolean = false)

    private val HEADING = Regex("""^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$""")
    private val BULLET = Regex("""^\s*[-*+•]\s+(.*)$""")
    private val NUMBERED = Regex("""^\s*(\d{1,4})[.)]\s+(.*)$""")
    private val QUOTE = Regex("""“[^”\n]*”\s*\(\d{1,2}\.\d{1,2}(?:[-–]\d{1,2}(?:\.\d{1,2})?)?\)""")

    fun parse(markdown: String): List<Block> {
        val blocks = mutableListOf<Block>()
        val para = StringBuilder()
        var listKind: Char? = null // 'b' bullets, 'n' numbered
        var listStart = 1
        val items = mutableListOf<StringBuilder>()

        fun flushPara() {
            if (para.isNotBlank()) blocks += Block.Paragraph(inline(para.toString().trim()))
            para.setLength(0)
        }
        fun flushList() {
            if (items.isNotEmpty()) {
                val parsed = items.map { inline(it.toString().trim()) }
                blocks += if (listKind == 'n') Block.Numbered(listStart, parsed) else Block.Bullets(parsed)
            }
            items.clear()
            listKind = null
        }

        for (raw in markdown.replace("\r\n", "\n").split('\n')) {
            val line = raw.trimEnd()
            if (line.isBlank()) {
                flushPara()
                flushList()
                continue
            }
            val heading = HEADING.matchEntire(line)
            if (heading != null) {
                flushPara()
                flushList()
                blocks += Block.Heading(heading.groupValues[1].length, inline(heading.groupValues[2]))
                continue
            }
            val bullet = BULLET.matchEntire(line)
            val numbered = NUMBERED.matchEntire(line)
            when {
                bullet != null -> {
                    flushPara()
                    if (listKind != 'b') flushList()
                    listKind = 'b'
                    items += StringBuilder(bullet.groupValues[1])
                }
                numbered != null -> {
                    flushPara()
                    if (listKind != 'n') {
                        flushList()
                        listStart = numbered.groupValues[1].toInt()
                    }
                    listKind = 'n'
                    items += StringBuilder(numbered.groupValues[2])
                }
                listKind != null && raw.startsWith("  ") -> items.last().append(' ').append(line.trim())
                else -> {
                    flushList()
                    if (para.isNotEmpty()) para.append(' ')
                    para.append(line.trim())
                }
            }
        }
        flushPara()
        flushList()
        return blocks
    }

    /** Inline parsing: ** bold, * or _ italic (not when followed by a space), backslash escapes. */
    fun inline(text: String): List<Span> {
        val out = mutableListOf<Span>()
        val buf = StringBuilder()
        var bold = false
        var italic = false
        fun flush() {
            if (buf.isNotEmpty()) out += Span(buf.toString(), bold, italic)
            buf.setLength(0)
        }
        var i = 0
        while (i < text.length) {
            val c = text[i]
            val next = text.getOrNull(i + 1)
            when {
                c == '\\' && next != null && next in "*_\\#" -> {
                    buf.append(next); i += 2; continue
                }
                c == '*' && next == '*' -> {
                    val opening = !bold
                    if (opening && (text.getOrNull(i + 2)?.isWhitespace() != false)) {
                        buf.append("**")
                    } else {
                        flush(); bold = !bold
                    }
                    i += 2; continue
                }
                (c == '*' || (c == '_' && isWordBoundary(text, i))) -> {
                    val opening = !italic
                    if (opening && (next == null || next.isWhitespace())) {
                        buf.append(c)
                    } else {
                        flush(); italic = !italic
                    }
                    i += 1; continue
                }
                else -> buf.append(c)
            }
            i++
        }
        flush()
        return markQuotes(out)
    }

    private fun isWordBoundary(text: String, i: Int): Boolean {
        val before = text.getOrNull(i - 1)
        val after = text.getOrNull(i + 1)
        return before == null || !before.isLetterOrDigit() || after == null || !after.isLetterOrDigit()
    }

    /** Splits spans so that scripture quotes “…” (ID) are their own spans with quote = true. */
    private fun markQuotes(spans: List<Span>): List<Span> = spans.flatMap { span ->
        val matches = QUOTE.findAll(span.text).toList()
        if (matches.isEmpty()) return@flatMap listOf(span)
        val parts = mutableListOf<Span>()
        var pos = 0
        for (m in matches) {
            if (m.range.first > pos) parts += span.copy(text = span.text.substring(pos, m.range.first))
            parts += span.copy(text = m.value, quote = true)
            pos = m.range.last + 1
        }
        if (pos < span.text.length) parts += span.copy(text = span.text.substring(pos))
        parts
    }

    /** Joins spans into an AnnotatedString. [quoteStyle] is applied to scripture quotes. */
    fun annotate(spans: List<Span>, quoteStyle: SpanStyle = SpanStyle(), boldAll: Boolean = false): AnnotatedString =
        buildAnnotatedString {
            for (s in spans) {
                var style = SpanStyle()
                if (s.bold || boldAll) style = style.merge(SpanStyle(fontWeight = FontWeight.Bold))
                if (s.italic) style = style.merge(SpanStyle(fontStyle = FontStyle.Italic))
                if (s.quote) style = style.merge(quoteStyle)
                withStyle(style) { append(s.text) }
            }
        }

    /** Plain text of spans (no markers). */
    fun plain(spans: List<Span>): String = spans.joinToString("") { it.text }
}
