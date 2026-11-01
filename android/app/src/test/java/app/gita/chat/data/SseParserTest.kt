package app.gita.chat.data

import app.gita.chat.TestFiles
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SseParserTest {
    @Test
    fun `contract sse_stream example parses into the typed events in order`() {
        val frames = SseParser.parseAll(TestFiles.example("sse_stream.txt"))
        assertEquals(
            listOf("meta", "status", "status", "status", "status", "status", "text", "text", "verse", "text", "done"),
            frames.map { it.event },
        )
        assertEquals((1..11).map { it.toString() }, frames.map { it.id })
        val events = frames.map { SseEvent.decode(it.event, it.data) }
        val meta = events[0] as SseEvent.Meta
        assertEquals("c_01", meta.data.conversationId)
        assertEquals("m_02", meta.data.messageId)
        assertEquals("ta", meta.data.language)
        assertEquals("understanding", (events[1] as SseEvent.Status).data.stage)
        assertEquals("2.47", (events[3] as SseEvent.Status).data.detail)
        val verse = events[8] as SseEvent.Verse
        assertEquals("2.47", verse.data.card.id)
        assertEquals("tamil", verse.data.card.userScript?.script)
        val done = events.last() as SseEvent.Done
        assertEquals(4, done.data.answer.blocks.size)
        assertEquals(listOf("2.47"), done.data.answer.cited)
        assertEquals(30, done.data.usage.dailyLimit)
    }

    @Test
    fun `concatenated deltas equal the done text blocks`() {
        val events = SseParser.parseAll(TestFiles.example("sse_stream.txt")).map { SseEvent.decode(it.event, it.data) }
        var blocks = emptyList<AnswerBlock>()
        for (e in events) when (e) {
            is SseEvent.Text -> blocks = app.gita.chat.ui.chat.ChatViewModel.appendText(blocks, e.data.section, e.data.delta)
            is SseEvent.Verse -> blocks = blocks + VerseBlock(card = e.data.card)
            else -> Unit
        }
        assertEquals((events.last() as SseEvent.Done).data.answer.blocks, blocks)
    }

    @Test
    fun `comments, CRLF, multi-line data, no space after colon`() {
        val p = SseParser()
        assertNull(p.feedLine(": ping"))
        assertNull(p.feedLine("id: 7\r"))
        assertNull(p.feedLine("event:text\r"))
        assertNull(p.feedLine("data:{\"section\":\"summary\",\r"))
        assertNull(p.feedLine("data: \"delta\":\"a\"}\r"))
        val f = p.feedLine("\r")!!
        assertEquals("text", f.event)
        assertEquals("7", f.id)
        assertEquals("{\"section\":\"summary\",\n\"delta\":\"a\"}", f.data)
    }

    @Test
    fun `frame without data is dropped and default event is message`() {
        val p = SseParser()
        p.feedLine("event: status")
        assertNull(p.feedLine(""))
        p.feedLine("data: x")
        assertEquals("message", p.feedLine("")!!.event)
    }

    @Test
    fun `last frame without trailing blank line is returned by finish`() {
        val frames = SseParser.parseAll("event: done\ndata: {}")
        assertEquals(1, frames.size)
        assertEquals("done", frames[0].event)
    }

    @Test
    fun `retry and unknown fields are ignored, unknown events decode as Unknown`() {
        val frames = SseParser.parseAll("retry: 1000\nfoo: bar\nevent: future\ndata: {\"x\":1}\n\n")
        assertEquals(1, frames.size)
        assertTrue(SseEvent.decode(frames[0].event, frames[0].data) is SseEvent.Unknown)
    }

    @Test
    fun `unicode payload survives`() {
        val frames = SseParser.parseAll("event: text\ndata: {\"section\":\"summary\",\"delta\":\"കര്മണ്യേ ।\"}\n\n")
        val t = SseEvent.decode(frames[0].event, frames[0].data) as SseEvent.Text
        assertEquals("കര്മണ്യേ ।", t.data.delta)
    }
}
