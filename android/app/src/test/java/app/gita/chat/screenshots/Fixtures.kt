package app.gita.chat.screenshots

import app.gita.chat.TestFiles
import app.gita.chat.data.AnswerBlock
import app.gita.chat.data.ConversationSummary
import app.gita.chat.data.GitaJson
import app.gita.chat.data.TextBlock
import app.gita.chat.data.UserScript
import app.gita.chat.data.VerseBlock
import app.gita.chat.data.VerseCard
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File

/**
 * Screenshot data from android/mock-server/fixtures.json (verse fields verbatim from the verse
 * DB; prose is mock text), assembled the same way mock_server.build_answer does.
 */
object Fixtures {
    private val root: JsonObject by lazy {
        GitaJson.parseToJsonElement(File(TestFiles.mockServer, "fixtures.json").readText()).jsonObject
    }

    private fun prose(lang: String) = root["prose"]!!.jsonObject[lang]!!.jsonObject
    private fun str(o: JsonObject, k: String) = o[k]!!.jsonPrimitive.content

    fun card(id: String, lang: String): VerseCard {
        val v = root["verses"]!!.jsonObject[id]!!.jsonObject
        val us = v["user_script"]!!.jsonObject[lang]?.jsonObject
        return VerseCard(
            id = str(v, "id"), chapter = v["chapter"]!!.jsonPrimitive.int, verse = v["verse"]!!.jsonPrimitive.int,
            speaker = str(v, "speaker"), addressee = str(v, "addressee"),
            sanskrit = str(v, "sanskrit"), iast = str(v, "iast"),
            userScript = us?.let { UserScript(str(it, "script"), str(it, "text")) },
            translation = str(v, "translation"), translator = str(v, "translator"),
            meaning = str(prose(lang)["meaning"]!!.jsonObject, id), meaningLanguage = lang,
        )
    }

    fun answer(lang: String, verses: List<String> = listOf("2.47", "2.63")): List<AnswerBlock> {
        val p = prose(lang)
        return listOf(
            TextBlock(section = "summary", markdown = str(p, "summary")),
            TextBlock(section = "verses", markdown = str(p, "verses")),
        ) + verses.map { VerseBlock(card = card(it, lang)) } +
            TextBlock(section = "interpretation", markdown = str(p, "interp_heading") + str(p, "interp"))
    }

    val QUESTION = mapOf(
        "en" to "How do I stop worrying about the results of my work?",
        "hi" to "मैं अपने काम के नतीजों की चिंता करना कैसे छोड़ूँ?",
        "ta" to "வேலையின் பலனைப் பற்றி கவலைப்படுவது எப்படி நிறுத்துவது?",
        "ml" to "എന്റെ ജോലിയുടെ ഫലത്തെക്കുറിച്ച് വിഷമിക്കുന്നത് എങ്ങനെ നിർത്താം?",
    )

    val FOLLOW_UP = mapOf(
        "en" to "And what about anger?",
        "hi" to "और गुस्से के बारे में?",
        "ta" to "கோபத்தைப் பற்றி என்ன?",
        "ml" to "ദേഷ്യത്തെക്കുറിച്ചോ?",
    )

    fun conversations(lang: String): List<ConversationSummary> {
        val p = prose(lang)
        val preview = str(p, "summary").trim()
        return listOf(
            ConversationSummary("c_1", QUESTION.getValue(lang), "2026-10-28T09:10:00Z", "2026-10-28T09:12:00Z", 4, preview),
            ConversationSummary("c_2", FOLLOW_UP.getValue(lang), "2026-10-20T15:00:00Z", "2026-10-20T15:01:00Z", 2, str(p["meaning"]!!.jsonObject, "2.63")),
            ConversationSummary("c_3", "2.47", "2026-10-02T06:30:00Z", "2026-10-02T06:31:00Z", 2, str(p["meaning"]!!.jsonObject, "2.47")),
        )
    }
}
