package app.gita.chat.screenshots

import androidx.compose.runtime.Composable
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import app.gita.chat.data.Feedback
import app.gita.chat.data.Languages
import app.gita.chat.ui.auth.AuthScreen
import app.gita.chat.ui.auth.AuthUiState
import app.gita.chat.ui.auth.LanguageScreen
import app.gita.chat.ui.chat.AssistantItem
import app.gita.chat.ui.chat.ChatScreen
import app.gita.chat.ui.chat.ChatUiState
import app.gita.chat.ui.chat.UserItem
import app.gita.chat.ui.common.UiError
import app.gita.chat.ui.conversations.ConversationsScreen
import app.gita.chat.ui.conversations.ConversationsUiState
import app.gita.chat.ui.settings.ProfileForm
import app.gita.chat.ui.settings.SettingsScreen
import app.gita.chat.ui.settings.SettingsUiState
import app.gita.chat.ui.theme.GitaTheme
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.ParameterizedRobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.util.TimeZone

/**
 * Every screen in English, Hindi, Tamil and Malayalam, rendered with the bundled Noto fonts
 * (Robolectric native graphics). The chat screen is also captured at the largest text size.
 * PNGs live in app/src/test/screenshots; `testDebugUnitTest` verifies against them and
 * `recordRoborazziDebug` re-records them.
 */
@RunWith(ParameterizedRobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w360dp-h780dp-xhdpi")
class ScreenshotTest(private val lang: String) {
    companion object {
        @JvmStatic
        @ParameterizedRobolectricTestRunner.Parameters(name = "{0}")
        fun languages() = listOf("en", "hi", "ta", "ml")

        const val LARGEST = 3
    }

    @get:Rule
    val compose = createComposeRule()

    @Before
    fun zone() {
        TimeZone.setDefault(TimeZone.getTimeZone("Asia/Kolkata"))
    }

    private fun shot(name: String, textSizeStep: Int = 0, content: @Composable () -> Unit) {
        compose.setContent { GitaTheme(language = lang, textSizeStep = textSizeStep, dark = false, content = content) }
        compose.onRoot().captureRoboImage("src/test/screenshots/${name}_$lang.png")
    }

    private val question get() = Fixtures.QUESTION.getValue(lang)

    private fun answered(feedback: Feedback? = null) = listOf(
        UserItem("u1", question),
        AssistantItem("a1", question, messageId = "m_2", blocks = Fixtures.answer(lang), plainText = "…", feedback = feedback),
    )

    // ---- onboarding ---------------------------------------------------------------------

    @Test
    fun languagePicker() = shot("01_language") { LanguageScreen(selected = lang, onSelect = {}, onContinue = {}) }

    @Test
    fun signup() = shot("02_signup") {
        AuthScreen(AuthUiState(signup = true, email = "meena@example.com"), languageName = Languages.of(lang).nativeName)
    }

    @Test
    fun loginError() = shot("03_login_error") {
        AuthScreen(
            AuthUiState(signup = false, email = "meena@example.com", password = "secret-pass", error = UiError.Code("invalid_credentials")),
            languageName = Languages.of(lang).nativeName,
        )
    }

    // ---- chat ---------------------------------------------------------------------------

    @Test
    fun chatEmpty() = shot("10_chat_empty") { ChatScreen(ChatUiState(), lang) }

    @Test
    fun chatEmptyLargestText() = shot("11_chat_empty_largest", LARGEST) { ChatScreen(ChatUiState(), lang) }

    @Test
    fun chatStatus() = shot("12_chat_status") {
        ChatScreen(
            ChatUiState(
                items = listOf(UserItem("u1", question), AssistantItem("a1", question, stage = "searching", streaming = true)),
                sending = true,
            ),
            lang,
        )
    }

    @Test
    @Config(qualifiers = "+h3400dp")
    fun chatAnswer() = shot("13_chat_answer") {
        ChatScreen(ChatUiState(conversationId = "c_1", items = answered(Feedback("up", null))), lang)
    }

    @Test
    @Config(qualifiers = "+h5600dp")
    fun chatAnswerLargestText() = shot("14_chat_answer_largest", LARGEST) {
        ChatScreen(ChatUiState(conversationId = "c_1", items = answered()), lang)
    }

    @Test
    @Config(qualifiers = "+h2000dp")
    fun chatStreaming() = shot("15_chat_streaming") {
        // Mid-stream: summary, heading and the first card have arrived; the rest is coming.
        val partial = Fixtures.answer(lang).take(3)
        ChatScreen(
            ChatUiState(
                conversationId = "c_1",
                items = listOf(UserItem("u1", question), AssistantItem("a1", question, messageId = "m_2", blocks = partial, streaming = true)),
                sending = true,
            ),
            lang,
        )
    }

    @Test
    fun chatErrorAnswer() = shot("20_chat_error_answer") {
        ChatScreen(
            ChatUiState(
                conversationId = "c_1",
                items = listOf(UserItem("u1", question), AssistantItem("a1", question, error = UiError.Code("pipeline_failed", "Sorry"))),
            ),
            lang,
        )
    }

    @Test
    fun chatErrorRateLimit() = shot("21_chat_error_rate_limit") {
        ChatScreen(ChatUiState(input = question, banner = UiError.RateLimited(30, "2030-01-02T00:00:00Z")), lang)
    }

    @Test
    fun chatErrorOffline() = shot("22_chat_error_offline") {
        ChatScreen(ChatUiState(input = question, banner = UiError.NoInternet), lang)
    }

    @Test
    fun chatErrorMic() = shot("23_chat_error_mic") {
        ChatScreen(ChatUiState(banner = UiError.MicDenied), lang)
    }

    @Test
    fun chatErrorTimeout() = shot("24_chat_error_timeout") {
        ChatScreen(
            ChatUiState(
                conversationId = "c_1",
                items = listOf(UserItem("u1", question), AssistantItem("a1", question, error = UiError.Timeout)),
                banner = UiError.Code("service_unavailable"),
            ),
            lang,
        )
    }

    @Test
    fun chatHeardSpeech() = shot("25_chat_heard_speech") {
        ChatScreen(ChatUiState(input = Fixtures.FOLLOW_UP.getValue(lang), inputFromSpeech = true), lang)
    }

    // ---- other screens ------------------------------------------------------------------

    @Test
    fun conversations() = shot("30_conversations") {
        ConversationsScreen(ConversationsUiState(loading = false, conversations = Fixtures.conversations(lang)))
    }

    @Test
    fun conversationsEmpty() = shot("31_conversations_empty") {
        ConversationsScreen(ConversationsUiState(loading = false))
    }

    @Test
    @Config(qualifiers = "+h2600dp")
    fun settings() = shot("40_settings") {
        SettingsScreen(
            SettingsUiState(
                loading = false, language = lang, textSizeStep = 1, email = "meena@example.com",
                form = ProfileForm(
                    name = "Meena", ageRange = "35_44", occupation = "Teacher", lifeStage = "parent",
                    answerLength = "short", aboutMe = "I teach primary school and look after my parents.",
                ),
                saved = true,
            ),
            versionName = "1.0.0",
        )
    }
}
