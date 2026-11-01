package app.gita.chat.data

/**
 * Incremental parser for the text/event-stream format (WHATWG SSE), fed line by line.
 * Handles `event:`, multi-line `data:`, `id:`, comment lines (`: ping`), CRLF line endings and
 * the optional single space after the colon. A frame is dispatched on a blank line; frames
 * without data are dropped (as the spec says). `retry:` is ignored (the app never reconnects).
 */
class SseParser {
    data class Frame(val event: String, val data: String, val id: String?)

    private var event: String? = null
    private val data = StringBuilder()
    private var hasData = false
    private var lastId: String? = null

    /** Feed one line without its terminator. Returns a frame when [line] completes one. */
    fun feedLine(rawLine: String): Frame? {
        val line = rawLine.removeSuffix("\r")
        if (line.isEmpty()) return dispatch()
        if (line.startsWith(":")) return null // comment / keep-alive ping
        val colon = line.indexOf(':')
        val field = if (colon < 0) line else line.substring(0, colon)
        var value = if (colon < 0) "" else line.substring(colon + 1)
        if (value.startsWith(" ")) value = value.substring(1)
        when (field) {
            "event" -> event = value
            "data" -> {
                if (hasData) data.append('\n')
                data.append(value)
                hasData = true
            }
            "id" -> if (!value.contains('\u0000')) lastId = value
            else -> Unit // retry and unknown fields are ignored
        }
        return null
    }

    /** Call at end of stream: returns a frame that was not terminated by a blank line, if any. */
    fun finish(): Frame? = dispatch()

    private fun dispatch(): Frame? {
        val frame = if (hasData) Frame(event?.takeIf { it.isNotEmpty() } ?: "message", data.toString(), lastId) else null
        event = null
        data.setLength(0)
        hasData = false
        return frame
    }

    companion object {
        /** Parses a whole stream body (tests and fixtures). */
        fun parseAll(text: String): List<Frame> {
            val p = SseParser()
            val out = mutableListOf<Frame>()
            text.split("\n").forEach { l -> p.feedLine(l)?.let(out::add) }
            p.finish()?.let(out::add)
            return out
        }
    }
}
