package app.gita.chat.data

import kotlinx.serialization.KSerializer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonContentPolymorphicSerializer
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** Models for docs/CONTRACT.md 1.0 (schemas in docs/schemas/contract.schema.json). Enum-like fields
 *  are kept as strings so a newer server value never breaks parsing. */

val GitaJson: Json = Json {
    ignoreUnknownKeys = true
    explicitNulls = true
    encodeDefaults = true
}

@Serializable
data class Language(
    val code: String,
    @SerialName("english_name") val englishName: String,
    @SerialName("native_name") val nativeName: String,
    val script: String,
    val locale: String,
)

@Serializable
data class LanguagesResponse(val languages: List<Language>)

@Serializable
data class Health(val status: String, val version: String, val checks: JsonObject)

@Serializable
data class SignupRequest(val email: String, val password: String, val language: String = "en")

@Serializable
data class LoginRequest(val email: String, val password: String)

@Serializable
data class Profile(
    val language: String,
    val name: String? = null,
    @SerialName("age_range") val ageRange: String? = null,
    val occupation: String? = null,
    @SerialName("life_stage") val lifeStage: String? = null,
    @SerialName("answer_length") val answerLength: String? = null,
    @SerialName("about_me") val aboutMe: String? = null,
    @SerialName("updated_at") val updatedAt: String = "",
)

/**
 * PUT /v1/profile body. A field that is present replaces the stored value and `null` clears it,
 * so absent and null must differ: only the keys in [fields] are sent.
 */
@Serializable(with = ProfileUpdateSerializer::class)
data class ProfileUpdate(val fields: Map<String, String?>) {
    companion object {
        val KEYS = listOf("language", "name", "age_range", "occupation", "life_stage", "answer_length", "about_me")

        /** Full replacement from a profile (language always kept). */
        fun of(p: Profile) = ProfileUpdate(
            linkedMapOf(
                "language" to p.language, "name" to p.name, "age_range" to p.ageRange,
                "occupation" to p.occupation, "life_stage" to p.lifeStage,
                "answer_length" to p.answerLength, "about_me" to p.aboutMe,
            ),
        )
    }
}

object ProfileUpdateSerializer : KSerializer<ProfileUpdate> {
    override val descriptor = JsonObject.serializer().descriptor
    override fun serialize(encoder: kotlinx.serialization.encoding.Encoder, value: ProfileUpdate) {
        val obj = buildJsonObject {
            value.fields.forEach { (k, v) -> put(k, if (v == null) JsonNull else JsonPrimitive(v)) }
        }
        JsonObject.serializer().serialize(encoder, obj)
    }

    override fun deserialize(decoder: kotlinx.serialization.encoding.Decoder): ProfileUpdate {
        val obj = JsonObject.serializer().deserialize(decoder)
        return ProfileUpdate(
            obj.filterKeys { it in ProfileUpdate.KEYS }
                .mapValues { (_, v) -> if (v is JsonNull) null else v.jsonPrimitive.content },
        )
    }
}

@Serializable
data class Usage(
    @SerialName("questions_today") val questionsToday: Int,
    @SerialName("daily_limit") val dailyLimit: Int,
    @SerialName("resets_at") val resetsAt: String,
)

@Serializable
data class User(
    val id: String,
    val email: String,
    @SerialName("created_at") val createdAt: String,
    val profile: Profile,
    val usage: Usage,
)

@Serializable
data class AuthResponse(val token: String, val user: User)

@Serializable
data class UserScript(val script: String, val text: String)

@Serializable
data class VerseCard(
    val id: String,
    val chapter: Int,
    val verse: Int,
    val speaker: String,
    val addressee: String,
    val sanskrit: String,
    val iast: String,
    @SerialName("user_script") val userScript: UserScript? = null,
    val translation: String,
    val translator: String,
    val meaning: String? = null,
    @SerialName("meaning_language") val meaningLanguage: String? = null,
)

object Sections {
    const val SUMMARY = "summary"
    const val VERSES = "verses"
    const val INTERPRETATION = "interpretation"
    const val OTHER = "other"
}

@Serializable(with = AnswerBlockSerializer::class)
sealed interface AnswerBlock

@Serializable
@SerialName("text")
data class TextBlock(val type: String = "text", val section: String, val markdown: String) : AnswerBlock

@Serializable
@SerialName("verse")
data class VerseBlock(val type: String = "verse", val card: VerseCard) : AnswerBlock

/** A block type this app version doesn't know; kept so parsing never fails, not rendered. */
@Serializable
data class UnknownBlock(val type: String) : AnswerBlock

object AnswerBlockSerializer : JsonContentPolymorphicSerializer<AnswerBlock>(AnswerBlock::class) {
    override fun selectDeserializer(element: JsonElement) =
        when (element.jsonObject["type"]?.jsonPrimitive?.content) {
            "text" -> TextBlock.serializer()
            "verse" -> VerseBlock.serializer()
            else -> UnknownBlock.serializer()
        }
}

@Serializable
data class Answer(val blocks: List<AnswerBlock>, val cited: List<String>, val language: String)

@Serializable
data class Feedback(val rating: String, val comment: String? = null)

@Serializable
data class Message(
    val id: String,
    val role: String,
    @SerialName("created_at") val createdAt: String,
    val text: String,
    val language: String,
    val answer: Answer? = null,
    val feedback: Feedback? = null,
    val error: String? = null,
)

@Serializable
data class ConversationSummary(
    val id: String,
    val title: String,
    @SerialName("created_at") val createdAt: String,
    @SerialName("updated_at") val updatedAt: String,
    @SerialName("message_count") val messageCount: Int,
    @SerialName("last_message_preview") val lastMessagePreview: String? = null,
)

@Serializable
data class ConversationList(
    val conversations: List<ConversationSummary>,
    @SerialName("next_before") val nextBefore: String? = null,
)

@Serializable
data class Conversation(
    val id: String,
    val title: String,
    @SerialName("created_at") val createdAt: String,
    @SerialName("updated_at") val updatedAt: String,
    @SerialName("message_count") val messageCount: Int,
    @SerialName("last_message_preview") val lastMessagePreview: String? = null,
    val messages: List<Message>,
)

@Serializable
data class AskRequest(val question: String, @SerialName("conversation_id") val conversationId: String? = null)

@Serializable
data class FeedbackRequest(val rating: String, val comment: String? = null)

@Serializable
data class FeedbackResponse(
    @SerialName("message_id") val messageId: String,
    val rating: String,
    val comment: String? = null,
)

@Serializable
data class ErrorBody(val code: String, val message: String = "", val details: JsonObject? = null)

@Serializable
data class ErrorResponse(val error: ErrorBody)

// ---- SSE payloads (contract section 5) -------------------------------------------------------

@Serializable
data class SseMeta(
    @SerialName("conversation_id") val conversationId: String,
    @SerialName("user_message_id") val userMessageId: String,
    @SerialName("message_id") val messageId: String,
    val language: String,
)

@Serializable
data class SseStatus(val stage: String, val detail: String? = null)

@Serializable
data class SseText(val section: String, val delta: String)

@Serializable
data class SseVerse(val card: VerseCard)

@Serializable
data class SseDone(
    @SerialName("message_id") val messageId: String,
    val answer: Answer,
    val text: String,
    val usage: Usage,
)

@Serializable
data class SseError(val code: String, val message: String)

sealed interface SseEvent {
    data class Meta(val data: SseMeta) : SseEvent
    data class Status(val data: SseStatus) : SseEvent
    data class Text(val data: SseText) : SseEvent
    data class Verse(val data: SseVerse) : SseEvent
    data class Done(val data: SseDone) : SseEvent
    data class Error(val data: SseError) : SseEvent
    data class Unknown(val type: String) : SseEvent

    companion object {
        /** Decodes one SSE frame (event name + data JSON) into a typed event. */
        fun decode(event: String, data: String, json: Json = GitaJson): SseEvent = when (event) {
            "meta" -> Meta(json.decodeFromString(data))
            "status" -> Status(json.decodeFromString(data))
            "text" -> Text(json.decodeFromString(data))
            "verse" -> Verse(json.decodeFromString(data))
            "done" -> Done(json.decodeFromString(data))
            "error" -> Error(json.decodeFromString(data))
            else -> Unknown(event)
        }
    }
}
