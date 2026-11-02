package app.gita.chat.ui.settings

import androidx.annotation.StringRes
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.gita.chat.R
import app.gita.chat.data.GitaApi
import app.gita.chat.data.Languages
import app.gita.chat.data.Profile
import app.gita.chat.data.ProfileUpdate
import app.gita.chat.data.SessionStore
import app.gita.chat.data.TEXT_SCALES
import app.gita.chat.ui.chat.IconAction
import app.gita.chat.ui.chat.TopBar
import app.gita.chat.ui.common.AppIcons
import app.gita.chat.ui.common.UiError
import app.gita.chat.ui.common.text
import app.gita.chat.ui.theme.LocalGitaColors
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** Editable copy of the optional profile fields (contract 4.3). */
data class ProfileForm(
    val name: String = "",
    val ageRange: String? = null,
    val occupation: String = "",
    val lifeStage: String? = null,
    val answerLength: String? = null,
    val aboutMe: String = "",
) {
    fun toProfile(language: String) = Profile(
        language = language,
        name = name.trim().takeIf { it.isNotEmpty() }?.take(60),
        ageRange = ageRange,
        occupation = occupation.trim().takeIf { it.isNotEmpty() }?.take(80),
        lifeStage = lifeStage,
        answerLength = answerLength,
        aboutMe = aboutMe.trim().takeIf { it.isNotEmpty() }?.take(ABOUT_MAX),
    )

    companion object {
        const val ABOUT_MAX = 500
        fun of(p: Profile) = ProfileForm(
            p.name.orEmpty(), p.ageRange, p.occupation.orEmpty(), p.lifeStage, p.answerLength, p.aboutMe.orEmpty(),
        )
    }
}

data class SettingsUiState(
    val loading: Boolean = true,
    val language: String = "en",
    val textSizeStep: Int = 0,
    val email: String? = null,
    val form: ProfileForm = ProfileForm(),
    val saving: Boolean = false,
    val saved: Boolean = false,
    val error: UiError? = null,
)

class SettingsViewModel(private val api: GitaApi, private val session: SessionStore) : ViewModel() {
    private val _state = MutableStateFlow(
        SettingsUiState(
            language = session.current().language ?: "en",
            textSizeStep = session.current().textSizeStep,
            email = session.current().email,
        ),
    )
    val state: StateFlow<SettingsUiState> = _state.asStateFlow()

    init {
        viewModelScope.launch {
            try {
                val p = api.profile()
                _state.update { it.copy(loading = false, form = ProfileForm.of(p), language = p.language) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                _state.update { it.copy(loading = false, error = UiError.from(e)) }
            }
        }
    }

    fun edit(f: (ProfileForm) -> ProfileForm) = _state.update { it.copy(form = f(it.form), saved = false) }

    fun save() {
        val s = _state.value
        _state.update { it.copy(saving = true, error = null, saved = false) }
        viewModelScope.launch {
            try {
                val p = api.updateProfile(ProfileUpdate.of(s.form.toProfile(s.language)))
                _state.update { it.copy(saving = false, saved = true, form = ProfileForm.of(p)) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                _state.update { it.copy(saving = false, error = UiError.from(e)) }
            }
        }
    }

    fun setLanguage(code: String) {
        if (code == _state.value.language) return
        viewModelScope.launch {
            try {
                val p = api.updateProfile(ProfileUpdate(mapOf("language" to code)))
                session.setLanguage(p.language)
                _state.update { it.copy(language = p.language, error = null) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                _state.update { it.copy(error = UiError.from(e)) }
            }
        }
    }

    fun setTextSize(step: Int) {
        _state.update { it.copy(textSizeStep = step) }
        viewModelScope.launch { session.setTextSizeStep(step) }
    }

    fun deleteProfile() {
        viewModelScope.launch {
            try {
                val p = api.deleteProfile()
                _state.update { it.copy(form = ProfileForm.of(p), error = null) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                _state.update { it.copy(error = UiError.from(e)) }
            }
        }
    }

    fun logout() {
        viewModelScope.launch { session.setToken(null, null) }
    }

    fun deleteAccount() {
        viewModelScope.launch {
            try {
                api.deleteMe()
                session.setToken(null, null)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                _state.update { it.copy(error = UiError.from(e)) }
            }
        }
    }
}

data class SettingsActions(
    val onBack: () -> Unit = {},
    val onLanguage: (String) -> Unit = {},
    val onTextSize: (Int) -> Unit = {},
    val onEdit: ((ProfileForm) -> ProfileForm) -> Unit = {},
    val onSave: () -> Unit = {},
    val onDeleteProfile: () -> Unit = {},
    val onLogout: () -> Unit = {},
    val onDeleteAccount: () -> Unit = {},
)

private val AGE = listOf("under_18", "18_24", "25_34", "35_44", "45_54", "55_64", "65_plus")
private val LIFE = listOf("student", "working", "homemaker", "parent", "retired", "other")
private val LENGTH = listOf("short", "medium", "detailed")

@StringRes
private fun ageLabel(v: String) = when (v) {
    "under_18" -> R.string.age_under_18
    "18_24" -> R.string.age_18_24
    "25_34" -> R.string.age_25_34
    "35_44" -> R.string.age_35_44
    "45_54" -> R.string.age_45_54
    "55_64" -> R.string.age_55_64
    else -> R.string.age_65_plus
}

@StringRes
private fun lifeLabel(v: String) = when (v) {
    "student" -> R.string.life_student
    "working" -> R.string.life_working
    "homemaker" -> R.string.life_homemaker
    "parent" -> R.string.life_parent
    "retired" -> R.string.life_retired
    else -> R.string.life_other
}

@StringRes
private fun lengthLabel(v: String) = when (v) {
    "short" -> R.string.length_short
    "detailed" -> R.string.length_detailed
    else -> R.string.length_medium
}

private enum class Picker { Language, Age, Life, Length }
private enum class Confirm { Profile, Account }

@Composable
fun SettingsScreen(state: SettingsUiState, versionName: String, actions: SettingsActions = SettingsActions()) {
    var picker by rememberSaveable { mutableStateOf<Picker?>(null) }
    var confirm by rememberSaveable { mutableStateOf<Confirm?>(null) }
    val colors = LocalGitaColors.current
    val type = MaterialTheme.typography
    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).statusBarsPadding().navigationBarsPadding().imePadding()) {
        TopBar(stringResource(R.string.settings_title), leading = { IconAction(AppIcons.Back, stringResource(R.string.back), actions.onBack) })
        Column(
            Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 20.dp, vertical = 16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            state.error?.let { Text(it.text(), color = MaterialTheme.colorScheme.error, style = type.bodyMedium) }

            Section(stringResource(R.string.settings_language))
            ValueRow(stringResource(R.string.settings_language), Languages.of(state.language).nativeName) { picker = Picker.Language }

            Section(stringResource(R.string.settings_text_size))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                TEXT_SCALES.forEachIndexed { i, scale ->
                    val sel = i == state.textSizeStep
                    Surface(
                        shape = RoundedCornerShape(10.dp),
                        color = if (sel) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surface,
                        border = BorderStroke(if (sel) 2.dp else 1.dp, if (sel) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline),
                        modifier = Modifier.weight(1f).heightIn(min = 56.dp)
                            .selectable(selected = sel, role = Role.RadioButton, onClick = { actions.onTextSize(i) }),
                    ) {
                        // Fixed size (not scaled by the setting itself) so the four steps stay comparable.
                        Text(
                            "A", fontSize = (18 * scale).sp / androidx.compose.ui.platform.LocalDensity.current.fontScale,
                            textAlign = TextAlign.Center, modifier = Modifier.padding(vertical = 10.dp),
                        )
                    }
                }
            }
            Text(stringResource(R.string.settings_text_size_sample), style = type.bodyLarge)

            Section(stringResource(R.string.settings_profile))
            Text(stringResource(R.string.settings_profile_hint), style = type.bodySmall, color = colors.muted)
            OutlinedTextField(
                value = state.form.name, onValueChange = { v -> actions.onEdit { it.copy(name = v.take(60)) } },
                label = { Text(stringResource(R.string.profile_name)) }, singleLine = true,
                textStyle = type.bodyLarge, modifier = Modifier.fillMaxWidth(),
            )
            ValueRow(stringResource(R.string.profile_age_range), state.form.ageRange?.let { stringResource(ageLabel(it)) }) { picker = Picker.Age }
            OutlinedTextField(
                value = state.form.occupation, onValueChange = { v -> actions.onEdit { it.copy(occupation = v.take(80)) } },
                label = { Text(stringResource(R.string.profile_occupation)) }, singleLine = true,
                textStyle = type.bodyLarge, modifier = Modifier.fillMaxWidth(),
            )
            ValueRow(stringResource(R.string.profile_life_stage), state.form.lifeStage?.let { stringResource(lifeLabel(it)) }) { picker = Picker.Life }
            ValueRow(stringResource(R.string.profile_answer_length), stringResource(lengthLabel(state.form.answerLength ?: "medium"))) { picker = Picker.Length }
            OutlinedTextField(
                value = state.form.aboutMe,
                onValueChange = { v -> actions.onEdit { it.copy(aboutMe = v.take(ProfileForm.ABOUT_MAX)) } },
                label = { Text(stringResource(R.string.profile_about_me)) },
                placeholder = { Text(stringResource(R.string.profile_about_me_hint)) },
                supportingText = {
                    Text(
                        stringResource(R.string.profile_about_me_counter, state.form.aboutMe.length),
                        textAlign = TextAlign.End, modifier = Modifier.fillMaxWidth(),
                    )
                },
                minLines = 3, textStyle = type.bodyLarge, modifier = Modifier.fillMaxWidth(),
            )
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Button(onClick = actions.onSave, enabled = !state.saving && !state.loading, modifier = Modifier.heightIn(min = 52.dp)) {
                    Text(stringResource(R.string.save), style = type.labelLarge)
                }
                if (state.saved) Text(stringResource(R.string.saved), color = colors.muted, style = type.bodyMedium)
            }

            Section(stringResource(R.string.settings_account))
            state.email?.let { Text(stringResource(R.string.signed_in_as, it), style = type.bodyMedium, color = colors.muted) }
            OutlinedButton(onClick = { confirm = Confirm.Profile }, modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp)) {
                Text(stringResource(R.string.delete_profile))
            }
            OutlinedButton(onClick = actions.onLogout, modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp)) {
                Text(stringResource(R.string.logout))
            }
            TextButton(onClick = { confirm = Confirm.Account }, modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp)) {
                Text(stringResource(R.string.delete_account), color = MaterialTheme.colorScheme.error)
            }

            Section(stringResource(R.string.about_title))
            Text(stringResource(R.string.about_body), style = type.bodyMedium)
            Text(stringResource(R.string.chat_footer), style = type.bodyMedium)
            Text(stringResource(R.string.about_fonts), style = type.bodySmall, color = colors.muted)
            Text(stringResource(R.string.version, versionName), style = type.bodySmall, color = colors.muted)
        }
    }

    when (picker) {
        Picker.Language -> ChoiceDialog(
            stringResource(R.string.settings_language), Languages.CODES, state.language,
            label = { Languages.of(it).nativeName }, allowNone = false,
            onPick = { actions.onLanguage(it!!); picker = null }, onDismiss = { picker = null },
        )
        Picker.Age -> ChoiceDialog(
            stringResource(R.string.profile_age_range), AGE, state.form.ageRange, label = { stringResource(ageLabel(it)) },
            onPick = { v -> actions.onEdit { it.copy(ageRange = v) }; picker = null }, onDismiss = { picker = null },
        )
        Picker.Life -> ChoiceDialog(
            stringResource(R.string.profile_life_stage), LIFE, state.form.lifeStage, label = { stringResource(lifeLabel(it)) },
            onPick = { v -> actions.onEdit { it.copy(lifeStage = v) }; picker = null }, onDismiss = { picker = null },
        )
        Picker.Length -> ChoiceDialog(
            stringResource(R.string.profile_answer_length), LENGTH, state.form.answerLength ?: "medium",
            label = { stringResource(lengthLabel(it)) }, allowNone = false,
            onPick = { v -> actions.onEdit { it.copy(answerLength = v) }; picker = null }, onDismiss = { picker = null },
        )
        null -> Unit
    }
    confirm?.let { c ->
        AlertDialog(
            onDismissRequest = { confirm = null },
            title = { Text(stringResource(if (c == Confirm.Profile) R.string.delete_profile else R.string.delete_account_title)) },
            text = { Text(stringResource(if (c == Confirm.Profile) R.string.delete_profile_body else R.string.delete_account_body)) },
            confirmButton = {
                TextButton(onClick = {
                    if (c == Confirm.Profile) actions.onDeleteProfile() else actions.onDeleteAccount()
                    confirm = null
                }) { Text(stringResource(R.string.delete), color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { confirm = null }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

@Composable
private fun Section(title: String) {
    Column(Modifier.padding(top = 10.dp)) {
        Text(title, style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.primary)
        HorizontalDivider(color = MaterialTheme.colorScheme.surfaceVariant, modifier = Modifier.padding(top = 6.dp))
    }
}

@Composable
private fun ValueRow(label: String, value: String?, onClick: () -> Unit) {
    Surface(
        shape = RoundedCornerShape(10.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        color = MaterialTheme.colorScheme.surface,
        modifier = Modifier.fillMaxWidth().clickable(onClick = onClick),
    ) {
        Column(Modifier.padding(horizontal = 16.dp, vertical = 10.dp)) {
            Text(label, style = MaterialTheme.typography.bodySmall, color = LocalGitaColors.current.muted)
            Text(value ?: stringResource(R.string.not_set), style = MaterialTheme.typography.bodyLarge)
        }
    }
}

@Composable
private fun ChoiceDialog(
    title: String,
    options: List<String>,
    selected: String?,
    label: @Composable (String) -> String,
    allowNone: Boolean = true,
    onPick: (String?) -> Unit,
    onDismiss: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                val all: List<String?> = (if (allowNone) listOf(null) else emptyList<String?>()) + options
                all.forEach { opt ->
                    Row(
                        Modifier.fillMaxWidth().heightIn(min = 52.dp)
                            .selectable(selected = opt == selected, role = Role.RadioButton, onClick = { onPick(opt) }),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        RadioButton(selected = opt == selected, onClick = null)
                        Text(
                            if (opt == null) stringResource(R.string.not_set) else label(opt),
                            style = MaterialTheme.typography.bodyLarge, modifier = Modifier.padding(start = 12.dp),
                        )
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.cancel)) } },
    )
}
