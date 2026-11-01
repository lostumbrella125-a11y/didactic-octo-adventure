package app.gita.chat.ui.markdown

import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import app.gita.chat.ui.chat.splitLabel
import app.gita.chat.ui.markdown.Markdown.Block
import app.gita.chat.ui.markdown.Markdown.Span
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MarkdownTest {
    @Test
    fun `paragraphs are split on blank lines and soft breaks join`() {
        val b = Markdown.parse("First line\ncontinues.\n\nSecond paragraph.\n")
        assertEquals(listOf(Block.Paragraph(listOf(Span("First line continues."))), Block.Paragraph(listOf(Span("Second paragraph.")))), b)
    }

    @Test
    fun `bold and italic`() {
        assertEquals(
            listOf(Span("a "), Span("bold", bold = true), Span(" and "), Span("it", italic = true), Span(" end")),
            Markdown.inline("a **bold** and *it* end"),
        )
        assertEquals(listOf(Span("x "), Span("y", bold = true, italic = true)), Markdown.inline("x ***y***").filter { it.text.isNotEmpty() })
    }

    @Test
    fun `lists and headings`() {
        val b = Markdown.parse("### Title\n- one\n- **two**\n\n1. a\n2. b\n* star bullet")
        assertEquals(Block.Heading(3, listOf(Span("Title"))), b[0])
        assertEquals(Block.Bullets(listOf(listOf(Span("one")), listOf(Span("two", bold = true)))), b[1])
        assertEquals(Block.Numbered(1, listOf(listOf(Span("a")), listOf(Span("b")))), b[2])
        assertEquals(Block.Bullets(listOf(listOf(Span("star bullet")))), b[3])
    }

    @Test
    fun `numbered list keeps its start and continuation lines`() {
        val b = Markdown.parse("3. third\n   more of third\n4. fourth")
        assertEquals(Block.Numbered(3, listOf(listOf(Span("third more of third")), listOf(Span("fourth")))), b[0])
    }

    @Test
    fun `inline verse quotes are marked`() {
        val spans = Markdown.inline("The Gita warns that “From anger proceedeth delusion” (2.63). Then")
        assertEquals(Span("“From anger proceedeth delusion” (2.63)", quote = true), spans[1])
        assertEquals(". Then", spans[2].text)
        assertTrue(Markdown.inline("range “x” (2.62-63)").any { it.quote })
    }

    @Test
    fun `asterisk followed by space is literal and escapes work`() {
        assertEquals("5 * 3 = 15", Markdown.plain(Markdown.inline("5 * 3 = 15")))
        assertEquals(listOf(Span("*not italic*")), Markdown.inline("\\*not italic\\*"))
    }

    @Test
    fun `unclosed markers while streaming style the rest instead of showing stars`() {
        assertEquals(listOf(Span("Relev", bold = true)), Markdown.inline("**Relev"))
        assertEquals(listOf(Span("hello "), Span("wor", italic = true)), Markdown.inline("hello *wor"))
    }

    @Test
    fun `html, links and tables stay plain text`() {
        val b = Markdown.parse("<b>x</b> [a](http://e) | t |")
        assertEquals("<b>x</b> [a](http://e) | t |", Markdown.plain((b[0] as Block.Paragraph).text))
    }

    @Test
    fun `annotated string carries styles`() {
        val s = Markdown.annotate(Markdown.inline("a **b** *c*"))
        assertEquals("a b c", s.text)
        assertTrue(s.spanStyles.any { it.item.fontWeight == FontWeight.Bold && s.text.substring(it.start, it.end) == "b" })
        assertTrue(s.spanStyles.any { it.item.fontStyle == FontStyle.Italic && s.text.substring(it.start, it.end) == "c" })
    }

    @Test
    fun `Indic text passes through untouched`() {
        val md = "**விளக்கம் (வேதவாக்கு அல்ல):**\n\nஉங்கள் முழு முயற்சியையும் செய்யுங்கள்.\n"
        val b = Markdown.parse(md)
        assertEquals(2, b.size)
        val (label, rest) = splitLabel(b)
        assertEquals("விளக்கம் (வேதவாக்கு அல்ல)", label)
        assertEquals(1, rest.size)
    }

    @Test
    fun `interpretation without a bold heading keeps its text and uses the app label`() {
        val (label, rest) = splitLabel(Markdown.parse("Just text with **some** bold."))
        assertNull(label)
        assertEquals(1, rest.size)
    }
}
