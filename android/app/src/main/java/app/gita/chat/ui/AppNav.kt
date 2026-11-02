package app.gita.chat.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.core.content.ContextCompat
import androidx.core.net.toUri
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import app.gita.chat.AppContainer
import app.gita.chat.BuildConfig
import app.gita.chat.R
import app.gita.chat.data.Languages
import app.gita.chat.speech.Speaker
import app.gita.chat.speech.SpeechInput
import app.gita.chat.speech.TtsProblem
import app.gita.chat.ui.auth.AuthScreen
import app.gita.chat.ui.auth.AuthViewModel
import app.gita.chat.ui.auth.LanguageScreen
import app.gita.chat.ui.chat.ChatActions
import app.gita.chat.ui.chat.ChatScreen
import app.gita.chat.ui.chat.ChatViewModel
import app.gita.chat.ui.common.UiError
import app.gita.chat.ui.conversations.ConversationsScreen
import app.gita.chat.ui.conversations.ConversationsViewModel
import app.gita.chat.ui.settings.SettingsActions
import app.gita.chat.ui.settings.SettingsScreen
import app.gita.chat.ui.settings.SettingsViewModel
import app.gita.chat.ui.theme.GitaTheme
import kotlinx.coroutines.launch
import java.util.Locale

private object Routes {
    const val LANGUAGE = "language"
    const val AUTH = "auth"
    const val CHAT = "chat?c={c}"
    const val CONVERSATIONS = "conversations"
    const val SETTINGS = "settings"
    fun chat(id: String?) = if (id == null) "chat" else "chat?c=$id"
}

@Composable
fun GitaAppRoot(container: AppContainer) {
    val loaded by container.session.session.collectAsStateWithLifecycle()
    val session = loaded ?: run {
        // DataStore is read in a few ms; draw only the background until then.
        Box(Modifier.fillMaxSize())
        return
    }
    val language = session.language ?: Languages.fromDevice(Locale.getDefault().toLanguageTag())
    GitaTheme(language = language, textSizeStep = session.textSizeStep) {
        Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
            val nav = rememberNavController()
            val start = remember {
                when {
                    session.language == null -> Routes.LANGUAGE
                    session.token == null -> Routes.AUTH
                    else -> Routes.chat(null)
                }
            }
            // 401 anywhere (token cleared by ApiClient), log out or account deleted -> login.
            LaunchedEffect(session.token) {
                val route = nav.currentDestination?.route
                if (session.token == null && route != null && route != Routes.AUTH && route != Routes.LANGUAGE) {
                    nav.navigate(Routes.AUTH) { popUpTo(0) { inclusive = true } }
                }
            }
            AppNavHost(nav, start, container, language)
        }
    }
}

@Composable
private fun AppNavHost(nav: NavHostController, start: String, container: AppContainer, language: String) {
    val scope = rememberCoroutineScope()
    NavHost(nav, startDestination = start) {
        composable(Routes.LANGUAGE) {
            LanguageScreen(
                selected = language,
                onSelect = { code -> scope.launch { container.session.setLanguage(code) } },
                onContinue = {
                    scope.launch {
                        container.session.setLanguage(language)
                        if (container.session.current().token == null) {
                            nav.navigate(Routes.AUTH) { popUpTo(Routes.LANGUAGE) { inclusive = true } }
                        } else {
                            nav.popBackStack()
                        }
                    }
                },
            )
        }
        composable(Routes.AUTH) {
            val vm: AuthViewModel = viewModel(factory = viewModelFactory { initializer { AuthViewModel(container.api, container.session) } })
            val state by vm.state.collectAsStateWithLifecycle()
            val token = container.session.session.collectAsStateWithLifecycle().value?.token
            LaunchedEffect(token) {
                if (token != null) nav.navigate(Routes.chat(null)) { popUpTo(0) { inclusive = true } }
            }
            AuthScreen(
                state = state,
                languageName = Languages.of(language).nativeName,
                onEmail = vm::setEmail, onPassword = vm::setPassword, onSubmit = vm::submit,
                onToggleMode = vm::toggleMode,
                onChangeLanguage = { nav.navigate(Routes.LANGUAGE) },
            )
        }
        composable(Routes.CHAT, arguments = listOf(navArgument("c") { type = NavType.StringType; nullable = true; defaultValue = null })) { entry ->
            val conversationId = entry.arguments?.getString("c")
            val vm: ChatViewModel = viewModel(factory = viewModelFactory { initializer { ChatViewModel(container.api, conversationId) } })
            ChatRoute(vm, language,
                onOpenConversations = { nav.navigate(Routes.CONVERSATIONS) },
                onOpenSettings = { nav.navigate(Routes.SETTINGS) },
                onNewChat = {
                    if (conversationId == null) vm.newChat()
                    else nav.navigate(Routes.chat(null)) { popUpTo(0) { inclusive = true } }
                },
            )
        }
        composable(Routes.CONVERSATIONS) {
            val vm: ConversationsViewModel = viewModel(factory = viewModelFactory { initializer { ConversationsViewModel(container.api) } })
            val state by vm.state.collectAsStateWithLifecycle()
            ConversationsScreen(
                state = state,
                onBack = { nav.popBackStack() },
                onOpen = { id -> nav.navigate(Routes.chat(id)) { popUpTo(0) { inclusive = true } } },
                onDelete = vm::delete,
                onNewChat = { nav.navigate(Routes.chat(null)) { popUpTo(0) { inclusive = true } } },
                onRetry = vm::refresh,
            )
        }
        composable(Routes.SETTINGS) {
            val vm: SettingsViewModel = viewModel(factory = viewModelFactory { initializer { SettingsViewModel(container.api, container.session) } })
            val state by vm.state.collectAsStateWithLifecycle()
            SettingsScreen(
                state = state,
                versionName = BuildConfig.VERSION_NAME,
                actions = SettingsActions(
                    onBack = { nav.popBackStack() },
                    onLanguage = vm::setLanguage,
                    onTextSize = vm::setTextSize,
                    onEdit = vm::edit,
                    onSave = vm::save,
                    onDeleteProfile = vm::deleteProfile,
                    onLogout = vm::logout,
                    onDeleteAccount = vm::deleteAccount,
                ),
            )
        }
    }
}

/** Binds the chat screen to its ViewModel, the microphone (SpeechRecognizer) and read-aloud (TTS). */
@Composable
private fun ChatRoute(
    vm: ChatViewModel,
    language: String,
    onOpenConversations: () -> Unit,
    onOpenSettings: () -> Unit,
    onNewChat: () -> Unit,
) {
    val context = LocalContext.current
    val state by vm.state.collectAsStateWithLifecycle()
    val speech = remember { SpeechInput(context) }
    val speaker = remember { Speaker(context) }
    val speakingKey by speaker.speakingKey.collectAsStateWithLifecycle()
    var ttsProblem by remember { mutableStateOf<TtsProblem?>(null) }
    DisposableEffect(Unit) {
        onDispose {
            speech.stop()
            speaker.shutdown()
        }
    }
    val locale = Languages.speechLocale(language)
    val startListening = {
        vm.setListening(true)
        speech.start(
            locale,
            onPartial = vm::onSpeechPartial,
            onFinal = vm::onSpeechResult,
            onError = { vm.showError(it) },
        )
    }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) startListening() else vm.showError(UiError.MicDenied)
    }
    val feedbackThanks = stringResource(R.string.feedback_sent)
    LaunchedEffect(state.feedbackThanks) {
        if (state.feedbackThanks) {
            android.widget.Toast.makeText(context, feedbackThanks, android.widget.Toast.LENGTH_SHORT).show()
            vm.consumeFeedbackThanks()
        }
    }
    ChatScreen(
        state = state,
        language = language,
        speakingKey = speakingKey,
        actions = ChatActions(
            onInputChange = vm::onInputChange,
            onSend = { speech.stop(); vm.setListening(false); vm.send() },
            onMic = {
                when {
                    state.listening -> { speech.stop(); vm.setListening(false) }
                    !speech.isAvailable() -> vm.showError(UiError.SpeechUnavailable)
                    ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED -> startListening()
                    else -> permission.launch(Manifest.permission.RECORD_AUDIO)
                }
            },
            onOpenConversations = onOpenConversations,
            onOpenSettings = onOpenSettings,
            onNewChat = { speaker.stop(); onNewChat() },
            onReadAloud = { item ->
                if (speakingKey == item.key) speaker.stop()
                else item.plainText?.let { speaker.speak(item.key, it, locale) { p -> ttsProblem = p } }
            },
            onRate = vm::rate,
            onRetry = vm::retry,
            onDismissBanner = vm::dismissBanner,
            onOpenAppSettings = {
                context.startActivity(
                    Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null))
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                )
            },
        ),
    )
    ttsProblem?.let { problem -> TtsProblemDialog(problem, Languages.of(language).nativeName) { ttsProblem = null } }
}

@Composable
private fun TtsProblemDialog(problem: TtsProblem, languageName: String, onDismiss: () -> Unit) {
    val context = LocalContext.current
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.tts_missing_title)) },
        text = {
            Text(
                if (problem == TtsProblem.MissingVoice) stringResource(R.string.tts_missing_body, languageName)
                else stringResource(R.string.tts_no_engine_body),
            )
        },
        confirmButton = {
            TextButton(onClick = {
                if (problem == TtsProblem.MissingVoice) Speaker.openInstallVoice(context) else openPlayStore(context)
                onDismiss()
            }) { Text(stringResource(R.string.tts_install)) }
        },
        dismissButton = {
            TextButton(onClick = { Speaker.openTtsSettings(context); onDismiss() }) { Text(stringResource(R.string.open_settings)) }
        },
    )
}

private fun openPlayStore(context: android.content.Context) {
    val pkg = "com.google.android.tts"
    try {
        context.startActivity(Intent(Intent.ACTION_VIEW, "market://details?id=$pkg".toUri()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (_: android.content.ActivityNotFoundException) {
        context.startActivity(
            Intent(Intent.ACTION_VIEW, "https://play.google.com/store/apps/details?id=$pkg".toUri()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        )
    }
}
