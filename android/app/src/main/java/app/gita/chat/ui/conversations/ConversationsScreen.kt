package app.gita.chat.ui.conversations

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.gita.chat.R
import app.gita.chat.data.ConversationSummary
import app.gita.chat.data.GitaApi
import app.gita.chat.ui.chat.IconAction
import app.gita.chat.ui.chat.TopBar
import app.gita.chat.ui.common.AppIcons
import app.gita.chat.ui.common.UiError
import app.gita.chat.ui.common.formatLocalTime
import app.gita.chat.ui.common.text
import app.gita.chat.ui.theme.LocalGitaColors
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class ConversationsUiState(
    val loading: Boolean = true,
    val conversations: List<ConversationSummary> = emptyList(),
    val error: UiError? = null,
)

class ConversationsViewModel(private val api: GitaApi) : ViewModel() {
    private val _state = MutableStateFlow(ConversationsUiState())
    val state: StateFlow<ConversationsUiState> = _state.asStateFlow()

    init {
        refresh()
    }

    fun refresh() {
        _state.update { it.copy(loading = true, error = null) }
        viewModelScope.launch {
            try {
                val list = api.conversations(limit = 50)
                _state.update { it.copy(loading = false, conversations = list.conversations) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                _state.update { it.copy(loading = false, error = UiError.from(e)) }
            }
        }
    }

    fun delete(id: String) {
        val before = _state.value.conversations
        _state.update { it.copy(conversations = before.filter { c -> c.id != id }) }
        viewModelScope.launch {
            try {
                api.deleteConversation(id)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                _state.update { it.copy(conversations = before, error = UiError.from(e)) }
            }
        }
    }
}

@Composable
fun ConversationsScreen(
    state: ConversationsUiState,
    onBack: () -> Unit = {},
    onOpen: (String) -> Unit = {},
    onDelete: (String) -> Unit = {},
    onNewChat: () -> Unit = {},
    onRetry: () -> Unit = {},
) {
    var confirmDelete by rememberSaveable { mutableStateOf<String?>(null) }
    val locale = LocalConfiguration.current.locales[0]
    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).statusBarsPadding().navigationBarsPadding()) {
        TopBar(
            title = stringResource(R.string.conversations_title),
            leading = { IconAction(AppIcons.Back, stringResource(R.string.back), onBack) },
            trailing = { IconAction(AppIcons.Add, stringResource(R.string.new_chat), onNewChat) },
        )
        state.error?.let {
            Column(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.errorContainer).padding(16.dp)) {
                Text(it.text(), color = MaterialTheme.colorScheme.onErrorContainer, style = MaterialTheme.typography.bodyMedium)
                TextButton(onClick = onRetry) { Text(stringResource(R.string.retry)) }
            }
        }
        if (!state.loading && state.conversations.isEmpty() && state.error == null) {
            Box(Modifier.fillMaxSize().padding(32.dp), contentAlignment = Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    Text(stringResource(R.string.conversations_empty), style = MaterialTheme.typography.bodyLarge, textAlign = TextAlign.Center)
                    TextButton(onClick = onNewChat) { Text(stringResource(R.string.new_chat)) }
                }
            }
        }
        if (state.loading && state.conversations.isEmpty()) {
            Text(stringResource(R.string.loading), color = LocalGitaColors.current.muted, modifier = Modifier.padding(24.dp))
        }
        LazyColumn(contentPadding = PaddingValues(vertical = 4.dp)) {
            items(state.conversations, key = { it.id }) { c ->
                Row(
                    Modifier.fillMaxWidth().clickable { onOpen(c.id) }.padding(start = 20.dp, top = 14.dp, bottom = 14.dp, end = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(c.title, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        c.lastMessagePreview?.let {
                            Text(it, style = MaterialTheme.typography.bodyMedium, color = LocalGitaColors.current.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        }
                        formatLocalTime(c.updatedAt, locale = locale)?.let {
                            Text(it, style = MaterialTheme.typography.bodySmall, color = LocalGitaColors.current.muted)
                        }
                    }
                    IconAction(AppIcons.Delete, stringResource(R.string.delete)) { confirmDelete = c.id }
                }
                HorizontalDivider(color = MaterialTheme.colorScheme.surfaceVariant, modifier = Modifier.padding(horizontal = 20.dp))
            }
        }
    }
    confirmDelete?.let { id ->
        AlertDialog(
            onDismissRequest = { confirmDelete = null },
            title = { Text(stringResource(R.string.delete_conversation_title)) },
            text = { Text(stringResource(R.string.delete_conversation_body)) },
            confirmButton = { TextButton(onClick = { onDelete(id); confirmDelete = null }) { Text(stringResource(R.string.delete)) } },
            dismissButton = { TextButton(onClick = { confirmDelete = null }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}
