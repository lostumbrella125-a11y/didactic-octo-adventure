package app.gita.chat.ui.chat

import androidx.compose.foundation.background
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import app.gita.chat.R
import app.gita.chat.data.Sections
import app.gita.chat.data.TextBlock
import app.gita.chat.data.VerseBlock
import app.gita.chat.ui.common.AppIcons
import app.gita.chat.ui.common.UiError
import app.gita.chat.ui.common.text
import app.gita.chat.ui.theme.LocalGitaColors

/** Callbacks of the chat screen (kept in one object so the screen stays previewable). */
data class ChatActions(
    val onInputChange: (String) -> Unit = {},
    val onSend: () -> Unit = {},
    val onMic: () -> Unit = {},
    val onOpenConversations: () -> Unit = {},
    val onOpenSettings: () -> Unit = {},
    val onNewChat: () -> Unit = {},
    val onReadAloud: (AssistantItem) -> Unit = {},
    val onRate: (AssistantItem, String, String?) -> Unit = { _, _, _ -> },
    val onRetry: (AssistantItem) -> Unit = {},
    val onDismissBanner: () -> Unit = {},
    val onOpenAppSettings: () -> Unit = {},
)

/** One LazyColumn row; answers are split per block so long answers scroll smoothly. */
private sealed interface ChatRow {
    val key: String
    val type: String
}

private data class UserRow(override val key: String, val text: String) : ChatRow {
    override val type get() = "user"
}

private data class StatusRow(override val key: String, val stage: String?) : ChatRow {
    override val type get() = "status"
}

private data class BlockRow(override val key: String, val block: app.gita.chat.data.AnswerBlock) : ChatRow {
    override val type get() = if (block is VerseBlock) "verse" else "text"
}

private data class ErrorRow(override val key: String, val item: AssistantItem) : ChatRow {
    override val type get() = "error"
}

private data class ActionsRow(override val key: String, val item: AssistantItem) : ChatRow {
    override val type get() = "actions"
}

private fun rowsOf(items: List<ChatItem>): List<ChatRow> = buildList {
    for (item in items) when (item) {
        is UserItem -> add(UserRow("${item.key}:u", item.text))
        is AssistantItem -> {
            if (item.streaming && item.blocks.isEmpty()) add(StatusRow("${item.key}:s", item.stage))
            item.blocks.forEachIndexed { i, b -> add(BlockRow("${item.key}:b$i", b)) }
            if (item.error != null) add(ErrorRow("${item.key}:e", item))
            else if (!item.streaming && item.blocks.isNotEmpty()) add(ActionsRow("${item.key}:a", item))
        }
    }
}

@Composable
fun statusText(stage: String?): String = when (stage) {
    "understanding" -> stringResource(R.string.status_understanding)
    "searching" -> stringResource(R.string.status_searching)
    "reading" -> stringResource(R.string.status_reading)
    "writing" -> stringResource(R.string.status_writing)
    "checking" -> stringResource(R.string.status_checking)
    else -> stringResource(R.string.status_connecting)
}

@Composable
fun ChatScreen(
    state: ChatUiState,
    language: String,
    speakingKey: String? = null,
    actions: ChatActions = ChatActions(),
) {
    val rows = remember(state.items) { rowsOf(state.items) }
    val listState = rememberLazyListState()
    LaunchedEffect(rows.size) {
        val lastVisible = listState.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: -1
        if (rows.isNotEmpty() && lastVisible >= rows.size - 3) listState.animateScrollToItem(rows.size - 1)
    }
    Column(
        Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)
            .statusBarsPadding().navigationBarsPadding().imePadding(),
    ) {
        TopBar(
            title = stringResource(R.string.app_name),
            leading = { IconAction(AppIcons.List, stringResource(R.string.conversations_title), actions.onOpenConversations) },
            trailing = {
                IconAction(AppIcons.Add, stringResource(R.string.new_chat), actions.onNewChat)
                IconAction(AppIcons.Settings, stringResource(R.string.settings_title), actions.onOpenSettings)
            },
        )
        Box(Modifier.weight(1f).fillMaxWidth()) {
            if (rows.isEmpty() && !state.loading) {
                EmptyChat(Modifier.fillMaxSize())
            } else {
                LazyColumn(
                    state = listState,
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp),
                    modifier = Modifier.fillMaxSize(),
                ) {
                    if (state.loading) item(key = "loading") {
                        Text(stringResource(R.string.loading), color = LocalGitaColors.current.muted)
                    }
                    items(rows.size, key = { rows[it].key }, contentType = { rows[it].type }) { i ->
                        when (val r = rows[i]) {
                            is UserRow -> UserBubble(r.text)
                            is StatusRow -> StatusLine(statusText(r.stage))
                            is BlockRow -> when (val b = r.block) {
                                is VerseBlock -> VerseCardView(b.card, language)
                                is TextBlock -> if (b.section == Sections.INTERPRETATION) InterpretationBlock(b.markdown) else MarkdownText(b.markdown)
                                else -> Unit
                            }
                            is ErrorRow -> AnswerError(r.item, actions.onRetry)
                            is ActionsRow -> AnswerActions(r.item, speakingKey == r.item.key, actions)
                        }
                    }
                }
            }
        }
        state.banner?.let { Banner(it, actions) }
        InputArea(state, actions)
        // Always visible; its size is capped so at the largest text size it can't crowd out the chat.
        val fontScale = androidx.compose.ui.platform.LocalDensity.current.fontScale
        val cap = if (fontScale > 1.25f) 1.25f / fontScale else 1f
        Text(
            stringResource(R.string.chat_footer),
            style = MaterialTheme.typography.bodySmall.let { it.copy(fontSize = it.fontSize * cap) },
            color = LocalGitaColors.current.muted,
            textAlign = TextAlign.Center,
            modifier = Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 6.dp),
        )
    }
}

@Composable
fun TopBar(title: String, leading: @Composable () -> Unit = {}, trailing: @Composable () -> Unit = {}) {
    Column {
        Row(Modifier.fillMaxWidth().height(60.dp).padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            leading()
            Text(
                title, style = MaterialTheme.typography.titleMedium, maxLines = 1,
                overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f).padding(horizontal = 8.dp),
            )
            trailing()
        }
        HorizontalDivider(color = MaterialTheme.colorScheme.surfaceVariant)
    }
}

@Composable
fun IconAction(icon: ImageVector, label: String, onClick: () -> Unit) {
    IconButton(onClick = onClick, modifier = Modifier.size(52.dp)) {
        Icon(icon, contentDescription = label, modifier = Modifier.size(26.dp))
    }
}

@Composable
private fun EmptyChat(modifier: Modifier) {
    Column(
        modifier.verticalScroll(androidx.compose.foundation.rememberScrollState()).padding(horizontal = 28.dp, vertical = 32.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Text(stringResource(R.string.chat_empty_title), style = MaterialTheme.typography.headlineSmall, textAlign = TextAlign.Center)
        Text(stringResource(R.string.chat_empty_body), style = MaterialTheme.typography.bodyLarge, textAlign = TextAlign.Center)
        Text(stringResource(R.string.chat_empty_hint), style = MaterialTheme.typography.bodyMedium, color = LocalGitaColors.current.muted, textAlign = TextAlign.Center)
    }
}

@Composable
private fun UserBubble(text: String) {
    Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.CenterEnd) {
        Surface(color = LocalGitaColors.current.userBubble, shape = RoundedCornerShape(16.dp, 16.dp, 4.dp, 16.dp), modifier = Modifier.widthIn(max = 320.dp)) {
            Text(text, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
        }
    }
}

@Composable
private fun StatusLine(text: String) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 4.dp)) {
        Box(Modifier.size(10.dp).background(MaterialTheme.colorScheme.primary, CircleShape))
        Spacer(Modifier.size(12.dp))
        Text(text, style = MaterialTheme.typography.bodyLarge, color = LocalGitaColors.current.muted)
    }
}

@Composable
private fun AnswerError(item: AssistantItem, onRetry: (AssistantItem) -> Unit) {
    Surface(color = MaterialTheme.colorScheme.errorContainer, shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(item.error!!.text(), style = MaterialTheme.typography.bodyLarge, color = MaterialTheme.colorScheme.onErrorContainer)
            OutlinedButton(onClick = { onRetry(item) }) { Text(stringResource(R.string.retry)) }
        }
    }
}

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun AnswerActions(item: AssistantItem, speaking: Boolean, actions: ChatActions) {
    var dialogRating by rememberSaveable(item.key) { mutableStateOf<String?>(null) }
    androidx.compose.foundation.layout.FlowRow(
        verticalArrangement = Arrangement.Center,
        horizontalArrangement = Arrangement.spacedBy(4.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        TextButton(onClick = { actions.onReadAloud(item) }) {
            Icon(if (speaking) AppIcons.Stop else AppIcons.VolumeUp, contentDescription = null, modifier = Modifier.size(22.dp))
            Spacer(Modifier.size(8.dp))
            Text(stringResource(if (speaking) R.string.answer_stop_reading else R.string.answer_read_aloud))
        }
        Spacer(Modifier.weight(1f))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Thumb(AppIcons.ThumbUp, stringResource(R.string.feedback_up), item.feedback?.rating == "up") { dialogRating = "up" }
            Thumb(AppIcons.ThumbDown, stringResource(R.string.feedback_down), item.feedback?.rating == "down") { dialogRating = "down" }
        }
    }
    dialogRating?.let { rating ->
        FeedbackDialog(
            initial = item.feedback?.comment.orEmpty(),
            onSend = { comment -> actions.onRate(item, rating, comment); dialogRating = null },
            onDismiss = { dialogRating = null },
        )
    }
}

@Composable
private fun Thumb(icon: ImageVector, label: String, selected: Boolean, onClick: () -> Unit) {
    FilledIconButton(
        onClick = onClick,
        modifier = Modifier.size(48.dp).semantics { contentDescription = label },
        colors = if (selected) IconButtonDefaults.filledIconButtonColors()
        else IconButtonDefaults.filledIconButtonColors(
            containerColor = MaterialTheme.colorScheme.surfaceVariant,
            contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
        ),
    ) { Icon(icon, contentDescription = null, modifier = Modifier.size(22.dp)) }
}

@Composable
private fun FeedbackDialog(initial: String, onSend: (String?) -> Unit, onDismiss: () -> Unit) {
    var comment by rememberSaveable { mutableStateOf(initial) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.feedback_title)) },
        text = {
            OutlinedTextField(
                value = comment, onValueChange = { if (it.length <= 1000) comment = it },
                placeholder = { Text(stringResource(R.string.feedback_comment_hint)) },
                minLines = 3, modifier = Modifier.fillMaxWidth(),
            )
        },
        confirmButton = { TextButton(onClick = { onSend(comment) }) { Text(stringResource(R.string.send)) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.cancel)) } },
    )
}

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun Banner(error: UiError, actions: ChatActions) {
    Surface(color = MaterialTheme.colorScheme.errorContainer, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(horizontal = 16.dp, vertical = 10.dp)) {
            Text(error.text(), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onErrorContainer)
            // FlowRow: long labels (e.g. Malayalam) move whole buttons to the next line.
            androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                if (error == UiError.MicDenied) {
                    TextButton(onClick = actions.onOpenAppSettings) { Text(stringResource(R.string.open_settings), maxLines = 1) }
                }
                TextButton(onClick = actions.onDismissBanner) { Text(stringResource(R.string.close), maxLines = 1) }
            }
        }
    }
}

@Composable
private fun InputArea(state: ChatUiState, actions: ChatActions) {
    Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        if (state.inputFromSpeech && state.input.isNotEmpty() && !state.listening) {
            Text(
                stringResource(R.string.chat_heard_hint), style = MaterialTheme.typography.bodySmall,
                color = LocalGitaColors.current.muted, modifier = Modifier.fillMaxWidth().padding(bottom = 4.dp),
            )
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(
                value = state.input,
                onValueChange = actions.onInputChange,
                placeholder = {
                    Text(stringResource(R.string.chat_input_hint), maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
                },
                textStyle = MaterialTheme.typography.bodyLarge,
                maxLines = 4,
                modifier = Modifier.weight(1f),
                shape = RoundedCornerShape(14.dp),
            )
            Spacer(Modifier.size(8.dp))
            FilledIconButton(
                onClick = actions.onSend,
                enabled = state.input.isNotBlank() && !state.sending,
                modifier = Modifier.size(52.dp),
            ) { Icon(AppIcons.Send, contentDescription = stringResource(R.string.send), modifier = Modifier.size(24.dp)) }
        }
        Spacer(Modifier.height(8.dp))
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.Center, modifier = Modifier.fillMaxWidth()) {
            FilledIconButton(
                onClick = actions.onMic,
                enabled = !state.sending,
                modifier = Modifier.size(72.dp),
                colors = if (state.listening) IconButtonDefaults.filledIconButtonColors(containerColor = MaterialTheme.colorScheme.error)
                else IconButtonDefaults.filledIconButtonColors(),
            ) {
                Icon(
                    if (state.listening) AppIcons.Stop else AppIcons.Mic,
                    contentDescription = stringResource(if (state.listening) R.string.chat_listening else R.string.chat_mic_label),
                    modifier = Modifier.size(36.dp),
                )
            }
            Text(
                stringResource(if (state.listening) R.string.chat_listening else R.string.chat_mic_label),
                style = MaterialTheme.typography.labelMedium,
                color = LocalGitaColors.current.muted,
                maxLines = 2,
                modifier = Modifier.padding(start = 14.dp).widthIn(max = 200.dp),
            )
        }
    }
}
