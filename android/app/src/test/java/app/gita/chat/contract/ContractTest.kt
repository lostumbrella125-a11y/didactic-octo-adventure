package app.gita.chat.contract

import app.gita.chat.TestFiles
import app.gita.chat.data.ApiClient
import app.gita.chat.data.ApiException
import app.gita.chat.data.ApiFailure
import app.gita.chat.data.AskRequest
import app.gita.chat.data.FeedbackRequest
import app.gita.chat.data.Languages
import app.gita.chat.data.LoginRequest
import app.gita.chat.data.ProfileUpdate
import app.gita.chat.data.SignupRequest
import app.gita.chat.data.SseEvent
import app.gita.chat.data.TextBlock
import app.gita.chat.data.VerseBlock
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import org.junit.AfterClass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Assume.assumeTrue
import org.junit.BeforeClass
import org.junit.Test
import java.io.File
import java.util.UUID
import java.util.concurrent.TimeUnit

/**
 * Runs the real [ApiClient] against the contract API.
 *
 * Default: starts android/mock-server/mock_server.py (python3, random port, rate limit 4).
 * `./gradlew testDebugUnitTest --tests '*ContractTest*' -PcontractBaseUrl=http://localhost:8000`
 * runs the same flow against a real backend instead (no mock server is started). Against a
 * real backend the 429 test needs a low limit (e.g. RATE_LIMIT_PER_DAY=3) and is skipped,
 * with a message, when more than 3 questions would be needed to reach it.
 */
class ContractTest {
    companion object {
        private var process: Process? = null
        lateinit var baseUrl: String
        val usingMock get() = process != null
        const val MOCK_RATE_LIMIT = 4

        @BeforeClass
        @JvmStatic
        fun start() {
            val override = System.getProperty("contract.baseUrl").orEmpty()
            if (override.isNotBlank()) {
                baseUrl = override.trimEnd('/')
                return
            }
            val script = File(TestFiles.mockServer, "mock_server.py")
            val p = ProcessBuilder("python3", script.absolutePath, "--port", "0", "--delay", "0", "--rate-limit", "$MOCK_RATE_LIMIT")
                .redirectError(ProcessBuilder.Redirect.INHERIT)
                .start()
            process = p
            val first = p.inputStream.bufferedReader().readLine() ?: error("mock server did not start")
            val port = first.removePrefix("MOCK_SERVER_PORT=").trim().toInt()
            baseUrl = "http://127.0.0.1:$port"
        }

        @AfterClass
        @JvmStatic
        fun stop() {
            process?.let {
                it.destroy()
                if (!it.waitFor(5, TimeUnit.SECONDS)) it.destroyForcibly()
            }
        }
    }

    private var token: String? = null
    private var unauthorizedCalls = 0
    private val api = ApiClient(
        baseUrl = baseUrl,
        tokenProvider = { token },
        languageProvider = { "ta" },
        onUnauthorized = { unauthorizedCalls++ },
    )

    private fun email() = "android-contract-${UUID.randomUUID().toString().take(8)}@example.com"

    private inline fun expectHttp(status: Int, code: String, block: () -> Unit): ApiFailure.Http {
        try {
            block()
        } catch (e: ApiException) {
            val f = e.failure as? ApiFailure.Http ?: throw AssertionError("expected HTTP $status $code, got ${e.failure}")
            assertEquals("status", status, f.status)
            assertEquals("code", code, f.code)
            return f
        }
        fail("expected HTTP $status $code, call succeeded")
        throw IllegalStateException()
    }

    private suspend fun ask(question: String, conversationId: String? = null): List<SseEvent> {
        val events = api.ask(AskRequest(question, conversationId)).toList()
        // Contract section 5 ordering.
        assertTrue("first event is meta", events.first() is SseEvent.Meta)
        assertTrue("last event is done|error", events.last() is SseEvent.Done || events.last() is SseEvent.Error)
        assertEquals(1, events.count { it is SseEvent.Meta })
        assertEquals(1, events.count { it is SseEvent.Done || it is SseEvent.Error })
        val firstAnswer = events.indexOfFirst { it is SseEvent.Text || it is SseEvent.Verse }
        if (firstAnswer >= 0) assertTrue("status only before the answer", events.drop(firstAnswer).none { it is SseEvent.Status })
        return events
    }

    @Test
    fun `public endpoints`() = runBlocking {
        val health = api.health()
        assertEquals("ok", health.status)
        val langs = api.languages().languages
        assertEquals(Languages.ALL, langs)
    }

    @Test
    fun `full flow - signup, login, profile, ask, follow-up, conversations, feedback, delete`() = runBlocking {
        val email = email()
        // signup
        val signup = api.signup(SignupRequest(email, "contract-pass-1", "ta"))
        assertEquals(email, signup.user.email)
        assertEquals("ta", signup.user.profile.language)
        assertTrue(signup.token.isNotBlank())
        expectHttp(409, "email_taken") { api.signup(SignupRequest(email.uppercase(), "contract-pass-1", "ta")) }
        expectHttp(401, "invalid_credentials") { api.login(LoginRequest(email, "wrong-password")) }
        assertEquals("invalid_credentials must not log the user out", 0, unauthorizedCalls)
        // login
        val login = api.login(LoginRequest(email, "contract-pass-1"))
        token = login.token
        assertEquals(signup.user.id, api.me().id)

        // profile update: present fields replace, null clears, "" becomes null
        val p = api.updateProfile(ProfileUpdate(linkedMapOf("name" to "  Meena ", "age_range" to "35_44", "answer_length" to "short", "about_me" to "")))
        assertEquals("Meena", p.name)
        assertEquals("35_44", p.ageRange)
        assertEquals("short", p.answerLength)
        assertNull(p.aboutMe)
        assertEquals("ta", p.language)
        val cleared = api.updateProfile(ProfileUpdate(mapOf("age_range" to null)))
        assertNull(cleared.ageRange)
        assertEquals("Meena", cleared.name)
        expectHttp(400, "invalid_request") { api.updateProfile(ProfileUpdate(mapOf("about_me" to "x".repeat(501)))) }
        assertEquals("Meena", api.profile().name)

        // ask (SSE)
        val events = ask("How do I stop worrying about results at work?")
        val meta = (events.first() as SseEvent.Meta).data
        assertEquals("ta", meta.language)
        assertTrue(events.any { it is SseEvent.Status })
        val done = events.last() as? SseEvent.Done ?: error("answer failed: ${events.last()}")
        val blocks = done.data.answer.blocks
        assertTrue(blocks.any { it is VerseBlock })
        assertTrue(blocks.any { it is TextBlock && it.section == "interpretation" })
        assertEquals(meta.messageId, done.data.messageId)
        // streamed deltas rebuild done.answer exactly
        var rebuilt = emptyList<app.gita.chat.data.AnswerBlock>()
        events.forEach {
            when (it) {
                is SseEvent.Text -> rebuilt = app.gita.chat.ui.chat.ChatViewModel.appendText(rebuilt, it.data.section, it.data.delta)
                is SseEvent.Verse -> rebuilt = rebuilt + VerseBlock(card = it.data.card)
                else -> Unit
            }
        }
        assertEquals(blocks, rebuilt)
        val card = blocks.filterIsInstance<VerseBlock>().first().card
        assertEquals("tamil", card.userScript?.script)
        assertEquals("ta", card.meaningLanguage)
        assertTrue(done.data.text.isNotBlank())

        // follow-up in the same conversation
        val follow = ask("Explain that verse more", meta.conversationId)
        assertEquals(meta.conversationId, (follow.first() as SseEvent.Meta).data.conversationId)
        assertTrue(follow.last() is SseEvent.Done)

        // conversation list / get
        val list = api.conversations(limit = 50)
        assertEquals(meta.conversationId, list.conversations.first().id)
        assertEquals(4, list.conversations.first().messageCount)
        val conv = api.conversation(meta.conversationId)
        assertEquals(listOf("user", "assistant", "user", "assistant"), conv.messages.map { it.role })
        assertEquals(blocks, conv.messages[1].answer?.blocks)
        assertNull(conv.messages[1].feedback)

        // feedback (and replacing it)
        val fb = api.feedback(meta.messageId, FeedbackRequest("down", "Too long"))
        assertEquals("down", fb.rating)
        assertEquals("Too long", fb.comment)
        api.feedback(meta.messageId, FeedbackRequest("up", null))
        assertEquals("up", api.conversation(meta.conversationId).messages[1].feedback?.rating)
        expectHttp(404, "not_found") { api.feedback(meta.userMessageId, FeedbackRequest("up", null)) }
        expectHttp(404, "not_found") { api.conversation("c_does_not_exist") }
        expectHttp(400, "invalid_request") { api.ask(AskRequest("   ", null)).toList() }

        // delete conversation, clear profile, delete account
        api.deleteConversation(meta.conversationId)
        expectHttp(404, "not_found") { api.conversation(meta.conversationId) }
        val wiped = api.deleteProfile()
        assertNull(wiped.name)
        assertEquals("ta", wiped.language)
        api.deleteMe()
        assertEquals(0, unauthorizedCalls)
        expectHttp(401, "unauthorized") { api.me() }
        assertEquals("401 unauthorized triggers the return-to-login callback", 1, unauthorizedCalls)
    }

    @Test
    fun `rate limit 429 with limit, resets_at and Retry-After`() = runBlocking {
        token = api.signup(SignupRequest(email(), "contract-pass-1", "en")).token
        val usage = api.me().usage
        val remaining = usage.dailyLimit - usage.questionsToday
        assumeTrue(
            "real backend allows $remaining more questions today; set RATE_LIMIT_PER_DAY<=3 on it to run the 429 test",
            usingMock || remaining <= 3,
        )
        repeat(remaining) { ask("Question ${it + 1}") }
        val f = expectHttp(429, "rate_limited") { api.ask(AskRequest("one too many", null)).toList() }
        assertEquals(usage.dailyLimit, f.limit)
        assertNotNull(f.resetsAt)
        assertTrue((f.retryAfterSeconds ?: 0) > 0)
        api.deleteMe()
    }

    @Test
    fun `sse error event is delivered as an event (mock error mode)`() = runBlocking {
        assumeTrue("needs the mock server's !error: hook", usingMock)
        token = api.signup(SignupRequest(email(), "contract-pass-1", "hi")).token
        val events = ask("!error:pipeline_failed")
        val err = events.last() as SseEvent.Error
        assertEquals("pipeline_failed", err.data.code)
        assertFalse(events.any { it is SseEvent.Done })
        api.deleteMe()
    }

    @Test
    fun `network failure maps to Network`() = runBlocking {
        val dead = ApiClient("http://127.0.0.1:1")
        try {
            dead.health()
            fail("expected failure")
        } catch (e: ApiException) {
            assertEquals(ApiFailure.Network, e.failure)
        }
    }
}
