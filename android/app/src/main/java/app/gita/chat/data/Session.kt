package app.gita.chat.data

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn

/** What the app remembers locally. Text size is app-only (contract 4.3). */
data class Session(
    val token: String? = null,
    val language: String? = null,
    val textSizeStep: Int = 0,
    val email: String? = null,
)

/** Text size steps (index stored in [Session.textSizeStep]): scales every sp in the app. */
val TEXT_SCALES = listOf(1.0f, 1.2f, 1.4f, 1.6f)

interface SessionStore {
    /** null until loaded from disk. */
    val session: StateFlow<Session?>

    /** Synchronous view for the API client's token/language providers. */
    fun current(): Session = session.value ?: Session()

    suspend fun setToken(token: String?, email: String? = current().email)
    suspend fun setLanguage(code: String)
    suspend fun setTextSizeStep(step: Int)
}

private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "session")

class DataStoreSessionStore(context: Context, scope: CoroutineScope) : SessionStore {
    private val store = context.applicationContext.dataStore
    private object Keys {
        val TOKEN = stringPreferencesKey("token")
        val LANGUAGE = stringPreferencesKey("language")
        val TEXT_SIZE = intPreferencesKey("text_size_step")
        val EMAIL = stringPreferencesKey("email")
    }

    override val session: StateFlow<Session?> = store.data.map { p ->
        Session(
            token = p[Keys.TOKEN],
            language = p[Keys.LANGUAGE],
            textSizeStep = (p[Keys.TEXT_SIZE] ?: 0).coerceIn(0, TEXT_SCALES.lastIndex),
            email = p[Keys.EMAIL],
        )
    }.stateIn(scope, SharingStarted.Eagerly, null)

    override suspend fun setToken(token: String?, email: String?) {
        store.edit { p ->
            if (token == null) p.remove(Keys.TOKEN) else p[Keys.TOKEN] = token
            if (email == null) p.remove(Keys.EMAIL) else p[Keys.EMAIL] = email
        }
    }

    override suspend fun setLanguage(code: String) {
        store.edit { it[Keys.LANGUAGE] = code }
    }

    override suspend fun setTextSizeStep(step: Int) {
        store.edit { it[Keys.TEXT_SIZE] = step.coerceIn(0, TEXT_SCALES.lastIndex) }
    }
}

/** In-memory store for tests and previews. */
class MemorySessionStore(initial: Session = Session()) : SessionStore {
    private val state = MutableStateFlow<Session?>(initial)
    override val session: StateFlow<Session?> = state.asStateFlow()
    override suspend fun setToken(token: String?, email: String?) {
        state.value = current().copy(token = token, email = email)
    }

    override suspend fun setLanguage(code: String) {
        state.value = current().copy(language = code)
    }

    override suspend fun setTextSizeStep(step: Int) {
        state.value = current().copy(textSizeStep = step.coerceIn(0, TEXT_SCALES.lastIndex))
    }
}
