package app.gita.chat.speech

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.Locale

/** Why read-aloud could not start; the UI explains it and offers to fix it. */
enum class TtsProblem { NoEngine, MissingVoice }

/**
 * "Read aloud" with Android TextToSpeech in the user's language (done.text / message.text).
 * The engine is created lazily on first use. Long answers are split into chunks the engine
 * accepts. [speakingKey] is the answer being read, or null.
 */
class Speaker(private val context: Context) {
    private var tts: TextToSpeech? = null
    private var ready = false
    private var pending: (() -> Unit)? = null
    private val _speaking = MutableStateFlow<String?>(null)
    val speakingKey: StateFlow<String?> = _speaking.asStateFlow()

    fun speak(key: String, text: String, localeTag: String, onProblem: (TtsProblem) -> Unit) {
        val run = run@{
            val engine = tts ?: return@run onProblem(TtsProblem.NoEngine)
            val result = engine.setLanguage(Locale.forLanguageTag(localeTag))
            if (result == TextToSpeech.LANG_MISSING_DATA || result == TextToSpeech.LANG_NOT_SUPPORTED) {
                onProblem(TtsProblem.MissingVoice)
                return@run
            }
            engine.stop()
            val chunks = chunk(text, TextToSpeech.getMaxSpeechInputLength() - 100)
            _speaking.value = key
            chunks.forEachIndexed { i, c ->
                engine.speak(c, if (i == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD, null,
                    if (i == chunks.lastIndex) "$key#last" else "$key#$i")
            }
        }
        if (ready) {
            run()
            return
        }
        pending = run
        if (tts == null) {
            tts = TextToSpeech(context.applicationContext) { status ->
                if (status == TextToSpeech.SUCCESS) {
                    ready = true
                    tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                        override fun onStart(utteranceId: String?) = Unit
                        override fun onDone(utteranceId: String?) {
                            if (utteranceId?.endsWith("#last") == true) _speaking.value = null
                        }

                        @Deprecated("Deprecated in Java")
                        override fun onError(utteranceId: String?) {
                            _speaking.value = null
                        }
                    })
                    pending?.invoke()
                } else {
                    tts?.shutdown()
                    tts = null
                    onProblem(TtsProblem.NoEngine)
                }
                pending = null
            }
        }
    }

    fun stop() {
        tts?.stop()
        _speaking.value = null
    }

    fun shutdown() {
        tts?.shutdown()
        tts = null
        ready = false
        _speaking.value = null
    }

    companion object {
        /** Splits at sentence ends (., ।, ?, !, newline) so each chunk is at most [max] chars. */
        fun chunk(text: String, max: Int): List<String> {
            val out = mutableListOf<String>()
            val sentences = Regex("""(?<=[.।॥?!\n])\s+""").split(text.trim())
            val cur = StringBuilder()
            for (s in sentences) {
                var piece = s
                while (piece.length > max) {
                    if (cur.isNotEmpty()) { out += cur.toString(); cur.setLength(0) }
                    out += piece.substring(0, max)
                    piece = piece.substring(max)
                }
                if (cur.length + piece.length + 1 > max && cur.isNotEmpty()) {
                    out += cur.toString(); cur.setLength(0)
                }
                if (cur.isNotEmpty()) cur.append(' ')
                cur.append(piece)
            }
            if (cur.isNotBlank()) out += cur.toString()
            return out
        }

        /** Opens the engine's "install voice data" screen, else the system TTS settings. */
        fun openInstallVoice(context: Context) {
            val intents = listOf(
                Intent(TextToSpeech.Engine.ACTION_INSTALL_TTS_DATA),
                Intent("com.android.settings.TTS_SETTINGS"),
                Intent(android.provider.Settings.ACTION_SETTINGS),
            )
            for (i in intents) {
                try {
                    context.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    return
                } catch (_: ActivityNotFoundException) {
                } catch (_: SecurityException) {
                }
            }
        }

        fun openTtsSettings(context: Context) {
            for (i in listOf(Intent("com.android.settings.TTS_SETTINGS"), Intent(android.provider.Settings.ACTION_SETTINGS))) {
                try {
                    context.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    return
                } catch (_: ActivityNotFoundException) {
                }
            }
        }
    }
}
