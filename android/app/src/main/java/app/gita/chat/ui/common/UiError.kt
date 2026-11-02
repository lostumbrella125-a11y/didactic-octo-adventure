package app.gita.chat.ui.common

import androidx.annotation.StringRes
import androidx.compose.runtime.Composable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.res.stringResource
import app.gita.chat.R
import app.gita.chat.data.ApiException
import app.gita.chat.data.ApiFailure
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

/** Everything the UI shows as an error, independent of where it came from. */
sealed interface UiError {
    data object NoInternet : UiError
    data object Timeout : UiError
    data class RateLimited(val limit: Int?, val resetsAt: String?) : UiError
    data object Unauthorized : UiError

    /** A contract error code (REST section 3.1 or SSE section 5); [fallback] = server message. */
    data class Code(val code: String, val fallback: String? = null) : UiError
    data object MicDenied : UiError
    data object SpeechUnavailable : UiError
    data object SpeechNoMatch : UiError
    data object SpeechLanguage : UiError

    companion object {
        fun from(t: Throwable): UiError = when (t) {
            is ApiException -> from(t.failure)
            else -> Code("unknown")
        }

        fun from(f: ApiFailure): UiError = when (f) {
            ApiFailure.Network -> NoInternet
            ApiFailure.Timeout -> Timeout
            is ApiFailure.Protocol -> Code("server_error")
            is ApiFailure.Http -> when (f.code) {
                "rate_limited" -> RateLimited(f.limit, f.resetsAt)
                "unauthorized" -> Unauthorized
                else -> Code(f.code, f.message)
            }
        }

        /** SSE `error` event codes and stored assistant-message errors. */
        fun fromSse(code: String, message: String?): UiError = Code(code, message)
    }
}

@StringRes
fun codeMessage(code: String): Int? = when (code) {
    "invalid_request" -> R.string.error_invalid_request
    "unauthorized" -> R.string.error_unauthorized
    "invalid_credentials" -> R.string.error_invalid_credentials
    "not_found" -> R.string.error_not_found
    "email_taken" -> R.string.error_email_taken
    "rate_limited" -> R.string.error_rate_limited_tomorrow
    "server_error" -> R.string.error_server
    "service_unavailable" -> R.string.error_service_unavailable
    "pipeline_failed" -> R.string.error_pipeline_failed
    "timeout" -> R.string.error_answer_timeout
    else -> null
}

/** Formats an RFC 3339 instant as a short local date/time in the UI locale. */
fun formatLocalTime(rfc3339: String, zone: ZoneId = ZoneId.systemDefault(), locale: java.util.Locale): String? =
    runCatching {
        val t = Instant.parse(rfc3339).atZone(zone)
        val today = LocalDate.now(zone)
        val fmt = if (t.toLocalDate() == today) {
            DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT)
        } else {
            DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM, FormatStyle.SHORT)
        }
        t.format(fmt.withLocale(locale))
    }.getOrNull()

@Composable
@ReadOnlyComposable
fun UiError.text(): String = when (this) {
    UiError.NoInternet -> stringResource(R.string.error_no_internet)
    UiError.Timeout -> stringResource(R.string.error_timeout)
    UiError.Unauthorized -> stringResource(R.string.error_unauthorized)
    UiError.MicDenied -> stringResource(R.string.error_mic_denied)
    UiError.SpeechUnavailable -> stringResource(R.string.error_speech_unavailable)
    UiError.SpeechNoMatch -> stringResource(R.string.error_speech_no_match)
    UiError.SpeechLanguage -> stringResource(R.string.error_speech_language)
    is UiError.RateLimited -> {
        val locale = LocalConfiguration.current.locales[0]
        val time = resetsAt?.let { formatLocalTime(it, locale = locale) }
        if (limit != null && time != null) stringResource(R.string.error_rate_limited, limit, time)
        else stringResource(R.string.error_rate_limited_tomorrow)
    }
    is UiError.Code -> codeMessage(code)?.let { stringResource(it) }
        ?: fallback?.takeIf { it.isNotBlank() }
        ?: stringResource(R.string.error_unknown)
}
