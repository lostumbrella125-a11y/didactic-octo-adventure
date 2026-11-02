package app.gita.chat.data

/**
 * The 9 supported languages (contract section 2), in contract order. Built in so the language
 * picker works offline on first launch; identical to GET /v1/languages.
 */
object Languages {
    val ALL: List<Language> = listOf(
        Language("en", "English", "English", "latn", "en-IN"),
        Language("hi", "Hindi", "हिन्दी", "deva", "hi-IN"),
        Language("ta", "Tamil", "தமிழ்", "taml", "ta-IN"),
        Language("te", "Telugu", "తెలుగు", "telu", "te-IN"),
        Language("kn", "Kannada", "ಕನ್ನಡ", "knda", "kn-IN"),
        Language("ml", "Malayalam", "മലയാളം", "mlym", "ml-IN"),
        Language("mr", "Marathi", "मराठी", "deva", "mr-IN"),
        Language("bn", "Bengali", "বাংলা", "beng", "bn-IN"),
        Language("gu", "Gujarati", "ગુજરાતી", "gujr", "gu-IN"),
    )

    val CODES: List<String> = ALL.map { it.code }

    fun of(code: String?): Language = ALL.firstOrNull { it.code == code } ?: ALL.first()

    /** BCP-47 locale for speech recognition and text-to-speech, e.g. "ta-IN". */
    fun speechLocale(code: String?): String = of(code).locale

    /** Best default for the picker: the device language if supported, else English. */
    fun fromDevice(tag: String): String = tag.substringBefore('-').substringBefore('_').lowercase()
        .takeIf { it in CODES } ?: "en"
}
