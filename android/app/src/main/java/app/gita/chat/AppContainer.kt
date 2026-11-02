package app.gita.chat

import android.content.Context
import app.gita.chat.data.ApiClient
import app.gita.chat.data.DataStoreSessionStore
import app.gita.chat.data.GitaApi
import app.gita.chat.data.SessionStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/**
 * Backend URL config: app/src/main/assets/config.json (contract section 10).
 * Debug builds use `debug_api_base_url` when it is set (e.g. http://10.0.2.2:8000 for the
 * emulator), release builds always use `api_base_url`.
 * The `gitaServerUrl` build setting (BuildConfig.SERVER_URL, see app/build.gradle.kts) overrides
 * both when it is set; unset, nothing changes.
 */
@Serializable
data class AppConfig(
    @kotlinx.serialization.SerialName("api_base_url") val apiBaseUrl: String,
    @kotlinx.serialization.SerialName("debug_api_base_url") val debugApiBaseUrl: String? = null,
) {
    fun baseUrl(debug: Boolean, override: String? = null): String = when {
        !override.isNullOrBlank() -> override
        debug && !debugApiBaseUrl.isNullOrBlank() -> debugApiBaseUrl
        else -> apiBaseUrl
    }

    companion object {
        private val json = Json { ignoreUnknownKeys = true }
        fun parse(text: String): AppConfig = json.decodeFromString(serializer(), text)
        fun load(context: Context): AppConfig =
            parse(context.assets.open("config.json").bufferedReader().use { it.readText() })
    }
}

/** Manual DI: one instance per process, created lazily by [GitaApp]. */
class AppContainer(
    val session: SessionStore,
    val api: GitaApi,
    val scope: CoroutineScope,
) {
    companion object {
        fun create(context: Context): AppContainer {
            val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
            val session = DataStoreSessionStore(context, scope)
            val config = AppConfig.load(context)
            val api = ApiClient(
                baseUrl = config.baseUrl(BuildConfig.DEBUG, BuildConfig.SERVER_URL),
                tokenProvider = { session.current().token },
                languageProvider = { session.current().language },
                onUnauthorized = { scope.launch { session.setToken(null) } },
            )
            return AppContainer(session, api, scope)
        }
    }
}
