package app.gita.chat.ui

import app.gita.chat.data.ApiException
import app.gita.chat.data.ApiFailure
import app.gita.chat.data.AskRequest
import app.gita.chat.data.AuthResponse
import app.gita.chat.data.Conversation
import app.gita.chat.data.ConversationList
import app.gita.chat.data.FeedbackRequest
import app.gita.chat.data.FeedbackResponse
import app.gita.chat.data.GitaApi
import app.gita.chat.data.Health
import app.gita.chat.data.LanguagesResponse
import app.gita.chat.data.Languages
import app.gita.chat.data.LoginRequest
import app.gita.chat.data.Profile
import app.gita.chat.data.ProfileUpdate
import app.gita.chat.data.SignupRequest
import app.gita.chat.data.SseEvent
import app.gita.chat.data.User
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.serialization.json.JsonObject

/**
 * Scriptable GitaApi for ViewModel tests. `ask` emits whatever the test sends into [askEvents]
 * (or throws [askFailure] before the stream opens); a stream ends when the test closes it or
 * sends a terminal event.
 */
class FakeApi : GitaApi {
    var askFailure: ApiFailure? = null
    var askEvents = Channel<SseEvent>(Channel.UNLIMITED)
    val asked = mutableListOf<AskRequest>()
    val feedbackSent = mutableListOf<Pair<String, FeedbackRequest>>()
    var feedbackFailure: ApiFailure? = null
    var conversation: Conversation? = null
    var profile = Profile(language = "en", updatedAt = "2026-11-01T18:30:00Z")
    var authResponse: AuthResponse? = null
    var authFailure: ApiFailure? = null

    private fun fail(f: ApiFailure?) { if (f != null) throw ApiException(f) }

    override fun ask(request: AskRequest): Flow<SseEvent> = flow {
        asked += request
        fail(askFailure)
        val ch = askEvents
        for (e in ch) {
            emit(e)
            if (e is SseEvent.Done || e is SseEvent.Error) break
        }
    }

    override suspend fun feedback(messageId: String, request: FeedbackRequest): FeedbackResponse {
        fail(feedbackFailure)
        feedbackSent += messageId to request
        return FeedbackResponse(messageId, request.rating, request.comment)
    }

    override suspend fun conversation(id: String): Conversation =
        conversation ?: throw ApiException(ApiFailure.Http(404, "not_found", "Conversation not found."))

    override suspend fun health() = Health("ok", "1", JsonObject(emptyMap()))
    override suspend fun languages() = LanguagesResponse(Languages.ALL)
    override suspend fun signup(request: SignupRequest): AuthResponse { fail(authFailure); return authResponse!! }
    override suspend fun login(request: LoginRequest): AuthResponse { fail(authFailure); return authResponse!! }
    override suspend fun me(): User = authResponse!!.user
    override suspend fun deleteMe() = Unit
    override suspend fun profile(): Profile = profile
    override suspend fun updateProfile(update: ProfileUpdate): Profile {
        val f = update.fields
        profile = profile.copy(
            language = f["language"] ?: profile.language,
            name = if ("name" in f) f["name"] else profile.name,
            answerLength = if ("answer_length" in f) f["answer_length"] else profile.answerLength,
            aboutMe = if ("about_me" in f) f["about_me"] else profile.aboutMe,
        )
        return profile
    }
    override suspend fun deleteProfile(): Profile = Profile(profile.language, updatedAt = profile.updatedAt).also { profile = it }
    override suspend fun conversations(limit: Int, before: String?) = ConversationList(emptyList(), null)
    override suspend fun deleteConversation(id: String) = Unit
}
