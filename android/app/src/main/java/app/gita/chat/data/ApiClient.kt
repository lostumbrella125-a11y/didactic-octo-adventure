package app.gita.chat.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.job
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.Call
import okhttp3.Callback
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.IOException
import java.io.InterruptedIOException
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/** Everything that can go wrong talking to the backend, as the UI needs to tell it apart. */
sealed interface ApiFailure {
    /** Non-2xx response with the contract error body (section 3.1). */
    data class Http(
        val status: Int,
        val code: String,
        val message: String?,
        val limit: Int? = null,
        val resetsAt: String? = null,
        val retryAfterSeconds: Long? = null,
    ) : ApiFailure

    data object Network : ApiFailure
    data object Timeout : ApiFailure

    /** The server answered something that doesn't follow the contract. */
    data class Protocol(val detail: String) : ApiFailure
}

class ApiException(val failure: ApiFailure) : Exception(failure.toString())

/** The contract API (docs/CONTRACT.md section 4/5). */
interface GitaApi {
    suspend fun health(): Health
    suspend fun languages(): LanguagesResponse
    suspend fun signup(request: SignupRequest): AuthResponse
    suspend fun login(request: LoginRequest): AuthResponse
    suspend fun me(): User
    suspend fun deleteMe()
    suspend fun profile(): Profile
    suspend fun updateProfile(update: ProfileUpdate): Profile
    suspend fun deleteProfile(): Profile
    suspend fun conversations(limit: Int = 50, before: String? = null): ConversationList
    suspend fun conversation(id: String): Conversation
    suspend fun deleteConversation(id: String)
    suspend fun feedback(messageId: String, request: FeedbackRequest): FeedbackResponse

    /**
     * POST /v1/ask. Emits the SSE events in order; ends after `done` or `error`. Pre-stream
     * failures (401/400/404/429/5xx, network, timeout) are thrown as [ApiException]; a stream
     * that ends without done/error throws [ApiFailure.Network].
     */
    fun ask(request: AskRequest): Flow<SseEvent>
}

/**
 * OkHttp implementation. Pure JVM (no android.* imports) so the contract tests run it as is.
 * [tokenProvider] / [languageProvider] are read per request; [onUnauthorized] is called for a 401
 * `unauthorized` (not for `invalid_credentials`), so the app can return to login.
 */
class ApiClient(
    baseUrl: String,
    client: OkHttpClient = defaultClient(),
    private val tokenProvider: () -> String? = { null },
    private val languageProvider: () -> String? = { null },
    private val onUnauthorized: () -> Unit = {},
    private val json: Json = GitaJson,
) : GitaApi {
    private val base: HttpUrl = baseUrl.trimEnd('/').toHttpUrl()
    private val http = client
    private val sse = client.newBuilder()
        // The server pings every 15 s while working; 60 s without a byte means the link is dead.
        .readTimeout(60, TimeUnit.SECONDS)
        .callTimeout(0, TimeUnit.SECONDS)
        .build()

    override suspend fun health(): Health = get("health", Health.serializer())
    override suspend fun languages(): LanguagesResponse = get("v1/languages", LanguagesResponse.serializer())
    override suspend fun signup(request: SignupRequest): AuthResponse =
        send("POST", "v1/auth/signup", body(request, SignupRequest.serializer()), AuthResponse.serializer())

    override suspend fun login(request: LoginRequest): AuthResponse =
        send("POST", "v1/auth/login", body(request, LoginRequest.serializer()), AuthResponse.serializer())

    override suspend fun me(): User = get("v1/me", User.serializer())
    override suspend fun deleteMe() = sendNoContent("DELETE", "v1/me")
    override suspend fun profile(): Profile = get("v1/profile", Profile.serializer())
    override suspend fun updateProfile(update: ProfileUpdate): Profile =
        send("PUT", "v1/profile", body(update, ProfileUpdate.serializer()), Profile.serializer())

    override suspend fun deleteProfile(): Profile = send("DELETE", "v1/profile", null, Profile.serializer())

    override suspend fun conversations(limit: Int, before: String?): ConversationList {
        val url = url("v1/conversations").newBuilder().addQueryParameter("limit", limit.toString())
            .apply { if (before != null) addQueryParameter("before", before) }.build()
        return execute(request(url, "GET", null), ConversationList.serializer())
    }

    override suspend fun conversation(id: String): Conversation =
        execute(request(url("v1/conversations").newBuilder().addPathSegment(id).build(), "GET", null), Conversation.serializer())

    override suspend fun deleteConversation(id: String) {
        executeNoContent(request(url("v1/conversations").newBuilder().addPathSegment(id).build(), "DELETE", null))
    }

    override suspend fun feedback(messageId: String, request: FeedbackRequest): FeedbackResponse {
        val url = url("v1/messages").newBuilder().addPathSegment(messageId).addPathSegment("feedback").build()
        return execute(request(url, "POST", body(request, FeedbackRequest.serializer())), FeedbackResponse.serializer())
    }

    override fun ask(request: AskRequest): Flow<SseEvent> = flow {
        val req = request(url("v1/ask"), "POST", body(request, AskRequest.serializer()))
            .newBuilder().header("Accept", "text/event-stream").build()
        val call = sse.newCall(req)
        val job = currentCoroutineContext().job
        val handle = job.invokeOnCompletion { call.cancel() }
        try {
            val response = try {
                call.execute()
            } catch (e: IOException) {
                currentCoroutineContext().ensureActive()
                throw ApiException(mapIo(e))
            }
            response.use { resp ->
                if (!resp.isSuccessful) throw ApiException(errorOf(resp))
                val type = resp.header("Content-Type").orEmpty()
                if (!type.startsWith("text/event-stream")) {
                    throw ApiException(ApiFailure.Protocol("expected text/event-stream, got '$type'"))
                }
                val source = resp.body!!.source()
                val parser = SseParser()
                var terminal = false
                try {
                    while (!terminal) {
                        val line = source.readUtf8Line() ?: break
                        val frame = parser.feedLine(line) ?: continue
                        val event = decode(frame) ?: continue
                        emit(event)
                        if (event is SseEvent.Done || event is SseEvent.Error) terminal = true
                    }
                    if (!terminal) parser.finish()?.let { decode(it) }?.let {
                        emit(it)
                        terminal = it is SseEvent.Done || it is SseEvent.Error
                    }
                } catch (e: IOException) {
                    currentCoroutineContext().ensureActive()
                    throw ApiException(mapIo(e))
                }
                if (!terminal) throw ApiException(ApiFailure.Network)
            }
        } finally {
            handle.dispose()
        }
    }.flowOn(Dispatchers.IO)

    private fun decode(frame: SseParser.Frame): SseEvent? = try {
        SseEvent.decode(frame.event, frame.data, json).takeUnless { it is SseEvent.Unknown }
    } catch (e: Exception) {
        throw ApiException(ApiFailure.Protocol("bad ${frame.event} event: ${e.message}"))
    }

    // ---- plumbing ---------------------------------------------------------------------------

    private fun url(path: String): HttpUrl = base.newBuilder().addPathSegments(path).build()

    private fun <T> body(value: T, serializer: KSerializer<T>): RequestBody =
        json.encodeToString(serializer, value).toRequestBody(JSON)

    private fun request(url: HttpUrl, method: String, body: RequestBody?): Request =
        Request.Builder().url(url).method(method, body).apply {
            header("Accept", "application/json")
            tokenProvider()?.let { header("Authorization", "Bearer $it") }
            languageProvider()?.let { header("Accept-Language", it) }
        }.build()

    private suspend fun <T> get(path: String, serializer: KSerializer<T>): T =
        execute(request(url(path), "GET", null), serializer)

    private suspend fun <T> send(method: String, path: String, body: RequestBody?, serializer: KSerializer<T>): T =
        execute(request(url(path), method, body), serializer)

    private suspend fun sendNoContent(method: String, path: String) = executeNoContent(request(url(path), method, null))

    private suspend fun <T> execute(request: Request, serializer: KSerializer<T>): T {
        val text = call(request)
        return try {
            json.decodeFromString(serializer, text)
        } catch (e: Exception) {
            throw ApiException(ApiFailure.Protocol("bad response body: ${e.message}"))
        }
    }

    private suspend fun executeNoContent(request: Request) {
        call(request)
    }

    /** Runs the call, returns the body text of a 2xx response, throws [ApiException] otherwise. */
    private suspend fun call(request: Request): String = suspendCancellableCoroutine { cont ->
        val call = http.newCall(request)
        cont.invokeOnCancellation { call.cancel() }
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                if (cont.isActive) cont.resumeWithException(ApiException(mapIo(e)))
            }

            override fun onResponse(call: Call, response: Response) {
                val result = runCatching {
                    response.use { r ->
                        if (!r.isSuccessful) throw ApiException(errorOf(r))
                        r.body?.string().orEmpty()
                    }
                }
                result.fold(
                    onSuccess = { if (cont.isActive) cont.resume(it) },
                    onFailure = { e ->
                        val ex = when (e) {
                            is ApiException -> e
                            is IOException -> ApiException(mapIo(e))
                            else -> ApiException(ApiFailure.Protocol(e.toString()))
                        }
                        if (cont.isActive) cont.resumeWithException(ex)
                    },
                )
            }
        })
    }

    private fun errorOf(response: Response): ApiFailure.Http {
        val text = try {
            response.body?.string().orEmpty()
        } catch (_: IOException) {
            ""
        }
        val err = runCatching { json.decodeFromString(ErrorResponse.serializer(), text).error }.getOrNull()
        val code = err?.code ?: defaultCode(response.code)
        if (response.code == 401 && code == "unauthorized") onUnauthorized()
        val details = err?.details
        return ApiFailure.Http(
            status = response.code,
            code = code,
            message = err?.message,
            limit = details?.get("limit")?.jsonPrimitive?.intOrNull,
            resetsAt = details?.get("resets_at")?.jsonPrimitive?.contentOrNull,
            retryAfterSeconds = response.header("Retry-After")?.toLongOrNull(),
        )
    }

    companion object {
        private val JSON = "application/json; charset=utf-8".toMediaType()

        fun defaultClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .callTimeout(45, TimeUnit.SECONDS)
            .build()

        fun defaultCode(status: Int): String = when (status) {
            400, 413, 422 -> "invalid_request"
            401 -> "unauthorized"
            404 -> "not_found"
            409 -> "email_taken"
            429 -> "rate_limited"
            503 -> "service_unavailable"
            else -> "server_error"
        }

        fun mapIo(e: IOException): ApiFailure = when {
            e is SocketTimeoutException -> ApiFailure.Timeout
            e is InterruptedIOException && e.message?.contains("timeout", ignoreCase = true) == true -> ApiFailure.Timeout
            e is UnknownHostException || e is ConnectException -> ApiFailure.Network
            else -> ApiFailure.Network
        }
    }
}
