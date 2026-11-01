package app.gita.chat.ui.chat

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import app.gita.chat.data.AnswerBlock
import app.gita.chat.data.AskRequest
import app.gita.chat.data.Conversation
import app.gita.chat.data.Feedback
import app.gita.chat.data.FeedbackRequest
import app.gita.chat.data.GitaApi
import app.gita.chat.data.SseEvent
import app.gita.chat.data.TextBlock
import app.gita.chat.data.Usage
import app.gita.chat.data.VerseBlock
import app.gita.chat.ui.common.UiError
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

sealed interface ChatItem {
    val key: String
}

data class UserItem(override val key: String, val text: String) : ChatItem

data class AssistantItem(
    override val key: String,
    /** The question this answers (for "Try again"). */
    val question: String,
    val messageId: String? = null,
    /** Latest SSE status stage while nothing of the answer has arrived yet. */
    val stage: String? = null,
    val blocks: List<AnswerBlock> = emptyList(),
    val streaming: Boolean = false,
    /** Plain text for read-aloud (done.text / message.text). */
    val plainText: String? = null,
    val error: UiError? = null,
    val feedback: Feedback? = null,
) : ChatItem

data class ChatUiState(
    val conversationId: String? = null,
    val items: List<ChatItem> = emptyList(),
    val input: String = "",
    /** The input holds recognized speech the user should check before sending. */
    val inputFromSpeech: Boolean = false,
    val listening: Boolean = false,
    val sending: Boolean = false,
    val loading: Boolean = false,
    val banner: UiError? = null,
    val usage: Usage? = null,
    val feedbackThanks: Boolean = false,
)

/**
 * Chat screen state: sends questions, folds the SSE stream (meta → status* → text/verse* →
 * done|error) into the last answer, loads stored conversations and sends feedback.
 */
class ChatViewModel(private val api: GitaApi, conversationId: String? = null) : ViewModel() {
    private val _state = MutableStateFlow(ChatUiState(conversationId = conversationId))
    val state: StateFlow<ChatUiState> = _state.asStateFlow()
    private var askJob: Job? = null
    private var seq = 0

    init {
        if (conversationId != null) load(conversationId)
    }

    fun load(conversationId: String) {
        _state.update { it.copy(loading = true, conversationId = conversationId, banner = null) }
        viewModelScope.launch {
            try {
                val conv = api.conversation(conversationId)
                _state.update { it.copy(loading = false, items = itemsOf(conv)) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                _state.update { it.copy(loading = false, banner = UiError.from(e)) }
            }
        }
    }

    fun onInputChange(text: String) = _state.update { it.copy(input = text, inputFromSpeech = it.inputFromSpeech && text.isNotEmpty()) }

    fun setListening(listening: Boolean) = _state.update { it.copy(listening = listening) }

    fun onSpeechPartial(text: String) = _state.update { it.copy(input = text, inputFromSpeech = true) }

    fun onSpeechResult(text: String) = _state.update { it.copy(input = text, inputFromSpeech = true, listening = false) }

    fun showError(error: UiError) = _state.update { it.copy(banner = error, listening = false) }

    fun dismissBanner() = _state.update { it.copy(banner = null) }

    fun consumeFeedbackThanks() = _state.update { it.copy(feedbackThanks = false) }

    fun newChat() {
        askJob?.cancel()
        _state.value = ChatUiState()
    }

    fun retry(item: AssistantItem) {
        _state.update { it.copy(input = item.question) }
        send()
    }

    fun send() {
        val s = _state.value
        val question = s.input.trim()
        if (question.isEmpty() || s.sending) return
        val userKey = "local-u${seq++}"
        val key = "local-a${seq++}"
        _state.update {
            it.copy(
                items = it.items + UserItem(userKey, question) + AssistantItem(key, question, streaming = true),
                input = "", inputFromSpeech = false, sending = true, banner = null,
            )
        }
        askJob = viewModelScope.launch {
            var started = false
            try {
                api.ask(AskRequest(question, _state.value.conversationId)).collect { ev ->
                    if (ev is SseEvent.Meta) started = true
                    onEvent(key, ev)
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                val err = UiError.from(e)
                if (!started) {
                    // Refused before the stream opened (offline, 429, 401, …): take the question
                    // back into the input so nothing is lost, and explain in the banner.
                    _state.update {
                        it.copy(
                            items = it.items.filter { i -> i.key != userKey && i.key != key },
                            input = question, banner = err,
                        )
                    }
                } else {
                    updateItem(key) { it.copy(streaming = false, error = err, stage = null) }
                }
            } finally {
                _state.update { it.copy(sending = false) }
            }
        }
    }

    internal fun onEvent(key: String, ev: SseEvent) {
        when (ev) {
            is SseEvent.Meta -> {
                _state.update { it.copy(conversationId = ev.data.conversationId) }
                updateItem(key) { it.copy(messageId = ev.data.messageId) }
            }
            is SseEvent.Status -> updateItem(key) { it.copy(stage = ev.data.stage) }
            is SseEvent.Text -> updateItem(key) { it.copy(blocks = appendText(it.blocks, ev.data.section, ev.data.delta)) }
            is SseEvent.Verse -> updateItem(key) { it.copy(blocks = it.blocks + VerseBlock(card = ev.data.card)) }
            is SseEvent.Done -> {
                // done.answer is authoritative (contract section 5).
                updateItem(key) {
                    it.copy(
                        messageId = ev.data.messageId, blocks = ev.data.answer.blocks,
                        plainText = ev.data.text, streaming = false, stage = null,
                    )
                }
                _state.update { it.copy(usage = ev.data.usage) }
            }
            is SseEvent.Error -> updateItem(key) {
                it.copy(streaming = false, stage = null, error = UiError.fromSse(ev.data.code, ev.data.message))
            }
            is SseEvent.Unknown -> Unit
        }
    }

    fun rate(item: AssistantItem, rating: String, comment: String?) {
        val id = item.messageId ?: return
        val previous = item.feedback
        val clean = comment?.trim()?.takeIf { it.isNotEmpty() }
        updateItem(item.key) { it.copy(feedback = Feedback(rating, clean)) }
        viewModelScope.launch {
            try {
                api.feedback(id, FeedbackRequest(rating, clean))
                _state.update { it.copy(feedbackThanks = true) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                updateItem(item.key) { it.copy(feedback = previous) }
                _state.update { it.copy(banner = UiError.from(e)) }
            }
        }
    }

    private fun updateItem(key: String, f: (AssistantItem) -> AssistantItem) = _state.update { s ->
        s.copy(items = s.items.map { if (it.key == key && it is AssistantItem) f(it) else it })
    }

    companion object {
        /** Consecutive deltas of one section form one text block (contract 4.4). */
        fun appendText(blocks: List<AnswerBlock>, section: String, delta: String): List<AnswerBlock> {
            val last = blocks.lastOrNull()
            return if (last is TextBlock && last.section == section) {
                blocks.dropLast(1) + last.copy(markdown = last.markdown + delta)
            } else {
                blocks + TextBlock(section = section, markdown = delta)
            }
        }

        fun itemsOf(conv: Conversation): List<ChatItem> {
            var lastQuestion = ""
            return conv.messages.map { m ->
                if (m.role == "user") {
                    lastQuestion = m.text
                    UserItem(m.id, m.text)
                } else {
                    AssistantItem(
                        key = m.id, question = lastQuestion, messageId = m.id,
                        blocks = m.answer?.blocks.orEmpty(),
                        plainText = if (m.answer != null) m.text else null,
                        error = m.error?.let { UiError.fromSse(it, m.text) },
                        feedback = m.feedback,
                    )
                }
            }
        }
    }
}
