package app.gita.chat.ui

import app.gita.chat.TestFiles
import app.gita.chat.data.ApiFailure
import app.gita.chat.data.AuthResponse
import app.gita.chat.data.Conversation
import app.gita.chat.data.GitaJson
import app.gita.chat.data.MemorySessionStore
import app.gita.chat.data.Session
import app.gita.chat.data.SseError
import app.gita.chat.data.SseEvent
import app.gita.chat.data.SseParser
import app.gita.chat.data.TextBlock
import app.gita.chat.data.VerseBlock
import app.gita.chat.ui.auth.AuthViewModel
import app.gita.chat.ui.chat.AssistantItem
import app.gita.chat.ui.chat.ChatViewModel
import app.gita.chat.ui.chat.UserItem
import app.gita.chat.ui.common.UiError
import app.gita.chat.ui.settings.SettingsViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class ChatViewModelTest {
    private val dispatcher = StandardTestDispatcher()
    private lateinit var api: FakeApi
    private val stream = SseParser.parseAll(TestFiles.example("sse_stream.txt")).map { SseEvent.decode(it.event, it.data) }

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        api = FakeApi()
    }

    @After
    fun tearDown() = Dispatchers.resetMain()

    private fun ChatViewModel.answer() = state.value.items.last() as AssistantItem

    @Test
    fun `status then streaming then done`() = runTest(dispatcher) {
        val vm = ChatViewModel(api)
        vm.onInputChange("  How do I stop worrying?  ")
        vm.send()
        advanceUntilIdle()
        // Sent: question trimmed, input cleared, pending answer shown with no stage yet.
        assertEquals("How do I stop worrying?", api.asked.single().question)
        assertNull(api.asked.single().conversationId)
        assertEquals("", vm.state.value.input)
        assertTrue(vm.state.value.sending)
        assertTrue(vm.answer().streaming)
        assertEquals(UserItem::class, vm.state.value.items[0]::class)

        api.askEvents.send(stream[0]) // meta
        api.askEvents.send(stream[1]) // status understanding
        advanceUntilIdle()
        assertEquals("c_01", vm.state.value.conversationId)
        assertEquals("m_02", vm.answer().messageId)
        assertEquals("understanding", vm.answer().stage)
        api.askEvents.send(stream[2]) // searching
        advanceUntilIdle()
        assertEquals("searching", vm.answer().stage)

        stream.subList(3, 8).forEach { api.askEvents.send(it) } // more status, then 2 text deltas
        advanceUntilIdle()
        assertTrue(vm.answer().streaming)
        assertEquals(listOf("summary", "verses"), vm.answer().blocks.map { (it as TextBlock).section })
        api.askEvents.send(stream[8]) // verse
        api.askEvents.send(stream[9]) // interpretation text
        advanceUntilIdle()
        assertTrue(vm.answer().blocks[2] is VerseBlock)
        assertEquals("interpretation", (vm.answer().blocks[3] as TextBlock).section)

        api.askEvents.send(stream[10]) // done
        advanceUntilIdle()
        val done = (stream[10] as SseEvent.Done).data
        val a = vm.answer()
        assertFalse(a.streaming)
        assertEquals(done.answer.blocks, a.blocks)
        assertEquals(done.text, a.plainText)
        assertNull(a.error)
        assertFalse(vm.state.value.sending)
        assertEquals(4, vm.state.value.usage?.questionsToday)
    }

    @Test
    fun `follow up uses the conversation id from meta`() = runTest(dispatcher) {
        val vm = ChatViewModel(api)
        vm.onInputChange("first"); vm.send(); advanceUntilIdle()
        stream.forEach { api.askEvents.send(it) }
        advanceUntilIdle()
        api.askEvents = kotlinx.coroutines.channels.Channel(kotlinx.coroutines.channels.Channel.UNLIMITED)
        vm.onInputChange("explain that verse more"); vm.send(); advanceUntilIdle()
        assertEquals("c_01", api.asked.last().conversationId)
        assertEquals(4, vm.state.value.items.size)
    }

    @Test
    fun `sse error event shows the localized error on the answer with retry`() = runTest(dispatcher) {
        val vm = ChatViewModel(api)
        vm.onInputChange("q"); vm.send(); advanceUntilIdle()
        api.askEvents.send(stream[0])
        api.askEvents.send(stream[1])
        api.askEvents.send(SseEvent.Error(SseError("timeout", "The answer took too long.")))
        advanceUntilIdle()
        val a = vm.answer()
        assertFalse(a.streaming)
        assertEquals(UiError.Code("timeout", "The answer took too long."), a.error)
        assertFalse(vm.state.value.sending)
        // Retry sends the same question again in the same conversation.
        api.askEvents = kotlinx.coroutines.channels.Channel(kotlinx.coroutines.channels.Channel.UNLIMITED)
        vm.retry(a); advanceUntilIdle()
        assertEquals("q", api.asked.last().question)
        assertEquals("c_01", api.asked.last().conversationId)
    }

    @Test
    fun `rate limit before the stream puts the question back and shows the reset time`() = runTest(dispatcher) {
        api.askFailure = ApiFailure.Http(429, "rate_limited", "Daily question limit reached.", limit = 30, resetsAt = "2026-11-02T00:00:00Z", retryAfterSeconds = 100)
        val vm = ChatViewModel(api)
        vm.onInputChange("my question"); vm.send(); advanceUntilIdle()
        assertEquals(UiError.RateLimited(30, "2026-11-02T00:00:00Z"), vm.state.value.banner)
        assertEquals("my question", vm.state.value.input)
        assertTrue(vm.state.value.items.isEmpty())
        assertFalse(vm.state.value.sending)
    }

    @Test
    fun `error codes map to ui errors`() = runTest(dispatcher) {
        val cases = mapOf(
            ApiFailure.Network to UiError.NoInternet,
            ApiFailure.Timeout to UiError.Timeout,
            ApiFailure.Http(401, "unauthorized", "x") to UiError.Unauthorized,
            ApiFailure.Http(500, "server_error", "x") to UiError.Code("server_error", "x"),
            ApiFailure.Http(503, "service_unavailable", "y") to UiError.Code("service_unavailable", "y"),
            ApiFailure.Http(404, "not_found", null) to UiError.Code("not_found", null),
            ApiFailure.Protocol("bad") to UiError.Code("server_error"),
        )
        for ((failure, expected) in cases) {
            api.askFailure = failure
            val vm = ChatViewModel(api)
            vm.onInputChange("q"); vm.send(); advanceUntilIdle()
            assertEquals(failure.toString(), expected, vm.state.value.banner)
            vm.dismissBanner()
            assertNull(vm.state.value.banner)
        }
    }

    @Test
    fun `connection lost mid stream marks the answer, not the banner`() = runTest(dispatcher) {
        val vm = ChatViewModel(api)
        vm.onInputChange("q"); vm.send(); advanceUntilIdle()
        api.askEvents.send(stream[0])
        advanceUntilIdle()
        // Simulate the client failing after meta.
        api.askEvents.close(app.gita.chat.data.ApiException(ApiFailure.Network))
        advanceUntilIdle()
        assertEquals(UiError.NoInternet, vm.answer().error)
        assertNull(vm.state.value.banner)
        assertEquals(2, vm.state.value.items.size)
    }

    @Test
    fun `loading a stored conversation and sending feedback`() = runTest(dispatcher) {
        api.conversation = GitaJson.decodeFromString(Conversation.serializer(), TestFiles.example("Conversation.json"))
        val vm = ChatViewModel(api, "c_01")
        advanceUntilIdle()
        val items = vm.state.value.items
        assertEquals(2, items.size)
        val a = items[1] as AssistantItem
        assertEquals("up", a.feedback?.rating)
        assertEquals(api.conversation!!.messages[0].text, a.question)
        vm.rate(a, "down", "  Too long ")
        advanceUntilIdle()
        assertEquals("m_02" to app.gita.chat.data.FeedbackRequest("down", "Too long"), api.feedbackSent.single())
        assertEquals("down", vm.answer().feedback?.rating)
        assertTrue(vm.state.value.feedbackThanks)
    }

    @Test
    fun `failed feedback reverts the rating`() = runTest(dispatcher) {
        api.conversation = GitaJson.decodeFromString(Conversation.serializer(), TestFiles.example("Conversation.json"))
        api.feedbackFailure = ApiFailure.Network
        val vm = ChatViewModel(api, "c_01")
        advanceUntilIdle()
        vm.rate(vm.answer(), "down", null)
        advanceUntilIdle()
        assertEquals("up", vm.answer().feedback?.rating)
        assertEquals(UiError.NoInternet, vm.state.value.banner)
    }

    @Test
    fun `missing conversation shows not found`() = runTest(dispatcher) {
        val vm = ChatViewModel(api, "c_gone")
        advanceUntilIdle()
        assertEquals(UiError.Code("not_found", "Conversation not found."), vm.state.value.banner)
    }

    @Test
    fun `speech result fills the editable input without sending`() = runTest(dispatcher) {
        val vm = ChatViewModel(api)
        vm.setListening(true)
        vm.onSpeechPartial("मुझे गुस्सा")
        vm.onSpeechResult("मुझे गुस्सा बहुत आता है")
        assertEquals("मुझे गुस्सा बहुत आता है", vm.state.value.input)
        assertTrue(vm.state.value.inputFromSpeech)
        assertFalse(vm.state.value.listening)
        assertTrue(api.asked.isEmpty())
        vm.showError(UiError.MicDenied)
        assertEquals(UiError.MicDenied, vm.state.value.banner)
    }

    @Test
    fun `new chat clears the conversation`() = runTest(dispatcher) {
        val vm = ChatViewModel(api)
        vm.onInputChange("q"); vm.send(); advanceUntilIdle()
        stream.forEach { api.askEvents.send(it) }
        advanceUntilIdle()
        vm.newChat()
        assertNull(vm.state.value.conversationId)
        assertTrue(vm.state.value.items.isEmpty())
    }

    @Test
    fun `login stores token and takes the server language`() = runTest(dispatcher) {
        val session = MemorySessionStore(Session(language = "en"))
        api.authResponse = GitaJson.decodeFromString(AuthResponse.serializer(), TestFiles.example("AuthResponse.json"))
        val vm = AuthViewModel(api, session)
        vm.toggleMode() // to login
        vm.setEmail("meena@example.com"); vm.setPassword("secret-pass"); vm.submit()
        advanceUntilIdle()
        assertEquals(api.authResponse!!.token, session.current().token)
        assertEquals(api.authResponse!!.user.profile.language, session.current().language)
    }

    @Test
    fun `auth validates locally and maps server errors`() = runTest(dispatcher) {
        val session = MemorySessionStore(Session(language = "ta"))
        val vm = AuthViewModel(api, session)
        vm.setEmail("not-an-email"); vm.setPassword("short"); vm.submit()
        assertEquals(app.gita.chat.ui.auth.FieldError.InvalidEmail, vm.state.value.emailError)
        assertEquals(app.gita.chat.ui.auth.FieldError.ShortPassword, vm.state.value.passwordError)
        api.authFailure = ApiFailure.Http(409, "email_taken", "exists")
        vm.setEmail("a@example.com"); vm.setPassword("long-enough"); vm.submit()
        advanceUntilIdle()
        assertEquals(UiError.Code("email_taken", "exists"), vm.state.value.error)
        assertNull(session.current().token)
    }

    @Test
    fun `settings saves the profile, changes language and text size, logs out`() = runTest(dispatcher) {
        val session = MemorySessionStore(Session(token = "t", language = "en", email = "a@example.com"))
        val vm = SettingsViewModel(api, session)
        advanceUntilIdle()
        vm.edit { it.copy(name = "  Meena ", aboutMe = "x".repeat(600), answerLength = "short") }
        vm.save(); advanceUntilIdle()
        assertEquals("Meena", api.profile.name)
        assertEquals(500, api.profile.aboutMe!!.length)
        assertTrue(vm.state.value.saved)
        vm.setLanguage("ml"); advanceUntilIdle()
        assertEquals("ml", session.current().language)
        assertEquals("ml", api.profile.language)
        vm.setTextSize(3); advanceUntilIdle()
        assertEquals(3, session.current().textSizeStep)
        vm.logout(); advanceUntilIdle()
        assertNull(session.current().token)
    }
}
