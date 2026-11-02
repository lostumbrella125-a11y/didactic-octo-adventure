package app.gita.chat.data

import app.gita.chat.TestFiles
import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Every JSON file in docs/schemas/examples decodes into the app's models and encodes back to the
 * same JSON; unknown fields (anywhere) are ignored.
 */
class JsonContractTest {
    private val serializers: Map<String, KSerializer<*>> = mapOf(
        "Answer" to Answer.serializer(),
        "AskRequest" to AskRequest.serializer(),
        "AuthResponse" to AuthResponse.serializer(),
        "Conversation" to Conversation.serializer(),
        "ConversationList" to ConversationList.serializer(),
        "ConversationSummary" to ConversationSummary.serializer(),
        "Error" to ErrorResponse.serializer(),
        "FeedbackRequest" to FeedbackRequest.serializer(),
        "FeedbackResponse" to FeedbackResponse.serializer(),
        "Health" to Health.serializer(),
        "LanguagesResponse" to LanguagesResponse.serializer(),
        "LoginRequest" to LoginRequest.serializer(),
        "Message" to Message.serializer(),
        "Profile" to Profile.serializer(),
        "ProfileUpdate" to ProfileUpdate.serializer(),
        "SignupRequest" to SignupRequest.serializer(),
        "SseDone" to SseDone.serializer(),
        "SseError" to SseError.serializer(),
        "SseMeta" to SseMeta.serializer(),
        "SseStatus" to SseStatus.serializer(),
        "SseText" to SseText.serializer(),
        "SseVerse" to SseVerse.serializer(),
        "User" to User.serializer(),
        "VerseCard" to VerseCard.serializer(),
    )

    private fun examples() = TestFiles.examples.listFiles { f -> f.name.endsWith(".json") }!!.sortedBy { it.name }

    @Test
    fun `every example file has a model`() {
        val names = examples().map { it.nameWithoutExtension }.toSet()
        assertEquals(names, serializers.keys)
        assertEquals(24, names.size)
    }

    @Suppress("UNCHECKED_CAST")
    private fun <T> roundTrip(ser: KSerializer<T>, text: String): JsonElement {
        val obj = GitaJson.decodeFromString(ser, text)
        return GitaJson.encodeToJsonElement(ser, obj)
    }

    @Test
    fun `round trip of every example is lossless`() {
        for (f in examples()) {
            val original = GitaJson.parseToJsonElement(f.readText())
            @Suppress("UNCHECKED_CAST")
            val again = roundTrip(serializers.getValue(f.nameWithoutExtension) as KSerializer<Any>, f.readText())
            assertEquals("round trip of ${f.name}", original, again)
        }
    }

    /**
     * Adds an unknown key to every object in the tree, except inside the schema's free-form maps
     * (Error.details, Health.checks), which the app keeps as raw JSON on purpose.
     */
    private fun withUnknown(e: JsonElement): JsonElement = when (e) {
        is JsonObject -> JsonObject(
            e.mapValues { (k, v) -> if (k == "details" || k == "checks") v else withUnknown(v) } +
                ("x_future_field" to JsonPrimitive("ignored")),
        )
        is JsonArray -> JsonArray(e.map(::withUnknown))
        else -> e
    }

    @Test
    fun `unknown fields are ignored everywhere`() {
        for (f in examples()) {
            if (f.nameWithoutExtension == "ProfileUpdate") continue // a field map, checked below
            val original = GitaJson.parseToJsonElement(f.readText())
            val noisy = withUnknown(original).toString()
            @Suppress("UNCHECKED_CAST")
            val again = roundTrip(serializers.getValue(f.nameWithoutExtension) as KSerializer<Any>, noisy)
            assertEquals("unknown fields in ${f.name}", original, again)
        }
        val upd = GitaJson.decodeFromString(ProfileUpdate.serializer(), """{"answer_length":"short","x":1}""")
        assertEquals(mapOf("answer_length" to "short"), upd.fields)
    }

    @Test
    fun `profile update keeps absent and null apart`() {
        val json = GitaJson.encodeToString(ProfileUpdate.serializer(), ProfileUpdate(linkedMapOf("name" to null, "language" to "ml")))
        assertEquals("""{"name":null,"language":"ml"}""", json)
        val full = GitaJson.encodeToJsonElement(ProfileUpdate.serializer(), ProfileUpdate.of(Profile(language = "ta"))).jsonObject
        assertEquals(ProfileUpdate.KEYS.toSet(), full.keys)
    }

    @Test
    fun `unknown answer block types do not break parsing`() {
        val a = GitaJson.decodeFromString(
            Answer.serializer(),
            """{"blocks":[{"type":"chart","data":1},{"type":"text","section":"summary","markdown":"x"}],"cited":[],"language":"en"}""",
        )
        assertTrue(a.blocks[0] is UnknownBlock)
        assertEquals("x", (a.blocks[1] as TextBlock).markdown)
    }

    @Test
    fun `app config parses and picks the debug url only in debug`() {
        val c = app.gita.chat.AppConfig.parse("""{"api_base_url":"https://a.example","debug_api_base_url":"http://10.0.2.2:8000","x":1}""")
        assertEquals("http://10.0.2.2:8000", c.baseUrl(debug = true))
        assertEquals("https://a.example", c.baseUrl(debug = false))
        // gitaServerUrl build setting: wins in both build types when set, ignored when blank.
        assertEquals("https://my.domain", c.baseUrl(debug = true, override = "https://my.domain"))
        assertEquals("https://my.domain", c.baseUrl(debug = false, override = "https://my.domain"))
        assertEquals("http://10.0.2.2:8000", c.baseUrl(debug = true, override = ""))
        val shipped = app.gita.chat.AppConfig.parse(java.io.File("src/main/assets/config.json").readText())
        assertTrue(shipped.apiBaseUrl.startsWith("https://"))
    }
}
