package app.gita.chat.ui.auth

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.gita.chat.R
import app.gita.chat.data.GitaApi
import app.gita.chat.data.Languages
import app.gita.chat.data.LoginRequest
import app.gita.chat.data.SessionStore
import app.gita.chat.data.SignupRequest
import app.gita.chat.ui.common.UiError
import app.gita.chat.ui.common.text
import app.gita.chat.ui.theme.LocalGitaColors
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

enum class FieldError { InvalidEmail, ShortPassword }

data class AuthUiState(
    val signup: Boolean = true,
    val email: String = "",
    val password: String = "",
    val busy: Boolean = false,
    val emailError: FieldError? = null,
    val passwordError: FieldError? = null,
    val error: UiError? = null,
)

class AuthViewModel(private val api: GitaApi, private val session: SessionStore) : ViewModel() {
    private val _state = MutableStateFlow(AuthUiState())
    val state: StateFlow<AuthUiState> = _state.asStateFlow()

    fun setEmail(v: String) = _state.update { it.copy(email = v, emailError = null, error = null) }
    fun setPassword(v: String) = _state.update { it.copy(password = v, passwordError = null, error = null) }
    fun toggleMode() = _state.update { it.copy(signup = !it.signup, error = null, emailError = null, passwordError = null) }

    fun submit() {
        val s = _state.value
        if (s.busy) return
        val email = s.email.trim()
        val emailErr = if (!EMAIL.matches(email) || email.length > 254) FieldError.InvalidEmail else null
        val pwErr = if (s.signup && s.password.length !in 8..128) FieldError.ShortPassword else null
        if (emailErr != null || pwErr != null || s.password.isEmpty()) {
            _state.update { it.copy(emailError = emailErr, passwordError = pwErr ?: if (s.password.isEmpty()) FieldError.ShortPassword else null) }
            return
        }
        _state.update { it.copy(busy = true, error = null) }
        viewModelScope.launch {
            try {
                val auth = if (s.signup) {
                    api.signup(SignupRequest(email, s.password, session.current().language ?: "en"))
                } else {
                    api.login(LoginRequest(email, s.password))
                }
                // The profile language on the server wins (it may differ after a login).
                session.setLanguage(Languages.of(auth.user.profile.language).code)
                session.setToken(auth.token, auth.user.email)
                _state.update { it.copy(busy = false, password = "") }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                _state.update { it.copy(busy = false, error = UiError.from(e)) }
            }
        }
    }

    companion object {
        private val EMAIL = Regex("""^[^@\s]+@[^@\s]+\.[^@\s]+$""")
    }
}

@Composable
fun AuthScreen(
    state: AuthUiState,
    languageName: String,
    onEmail: (String) -> Unit = {},
    onPassword: (String) -> Unit = {},
    onSubmit: () -> Unit = {},
    onToggleMode: () -> Unit = {},
    onChangeLanguage: () -> Unit = {},
) {
    Column(
        Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).statusBarsPadding().navigationBarsPadding()
            .imePadding().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text(stringResource(R.string.app_name), style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.primary)
        Text(
            stringResource(if (state.signup) R.string.auth_signup_title else R.string.auth_login),
            style = MaterialTheme.typography.headlineSmall,
        )
        OutlinedTextField(
            value = state.email, onValueChange = onEmail, singleLine = true,
            label = { Text(stringResource(R.string.auth_email)) },
            isError = state.emailError != null,
            supportingText = state.emailError?.let { { Text(stringResource(R.string.auth_invalid_email)) } },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email, imeAction = ImeAction.Next),
            textStyle = MaterialTheme.typography.bodyLarge,
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = state.password, onValueChange = onPassword, singleLine = true,
            label = { Text(stringResource(R.string.auth_password)) },
            isError = state.passwordError != null,
            supportingText = {
                when {
                    state.passwordError != null -> Text(stringResource(R.string.auth_password_short))
                    state.signup -> Text(stringResource(R.string.auth_password_hint))
                }
            },
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
            textStyle = MaterialTheme.typography.bodyLarge,
            modifier = Modifier.fillMaxWidth(),
        )
        state.error?.let {
            Text(it.text(), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
        }
        Button(
            onClick = onSubmit, enabled = !state.busy,
            modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp),
        ) {
            Text(
                stringResource(if (state.signup) R.string.auth_signup else R.string.auth_login),
                style = MaterialTheme.typography.labelLarge,
            )
        }
        TextButton(onClick = onToggleMode, modifier = Modifier.fillMaxWidth()) {
            Text(stringResource(if (state.signup) R.string.auth_switch_to_login else R.string.auth_switch_to_signup))
        }
        TextButton(onClick = onChangeLanguage, modifier = Modifier.fillMaxWidth()) {
            Text("${stringResource(R.string.auth_change_language)} · $languageName", color = LocalGitaColors.current.muted)
        }
    }
}
