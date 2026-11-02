# Gita Chat: Android app

Native Android app (Kotlin, Jetpack Compose) for the Gita chatbot. It talks to the backend
described in [`docs/CONTRACT.md`](../docs/CONTRACT.md) (REST + SSE, contract 1.1). Verse text is
always shown exactly as the server sends it: the app never generates or translates scripture.

- minSdk 26, targetSdk 35, one module (`:app`), package `app.gita.chat` (debug: `app.gita.chat.debug`).
- 9 languages (en, hi, ta, te, kn, ml, mr, bn, gu): UI strings in `app/src/main/res/values*/`,
  bundled Noto fonts for every script (`app/src/main/res/font/`, SIL OFL 1.1, license in
  `app/src/main/assets/licenses/NOTO_FONTS_OFL.txt`).
- Backend URL: defaults in `app/src/main/assets/config.json`, or one build setting
  (`gitaServerUrl`, see [Backend URL](#backend-url)) that overrides it without editing code.

## Layout

```
android/
  app/src/main/java/app/gita/chat/
    GitaApp.kt, AppContainer.kt      manual DI; AppConfig reads assets/config.json
    MainActivity.kt                  single activity, Compose
    data/  Models.kt                 kotlinx.serialization models for every contract schema
           ApiClient.kt              OkHttp client (GitaApi interface), errors -> ApiFailure
           SseParser.kt              incremental text/event-stream parser
           Session.kt                DataStore: token, language, text size, email
           Languages.kt              the 9 languages (contract section 2)
    ui/    AppNav.kt                 Navigation Compose graph, 401 -> login, mic + read-aloud wiring
           theme/                    colours, typography, Compose-level locale, text-size scaling, fonts
           markdown/Markdown.kt      Markdown subset of contract 4.4 (parser + AnnotatedString)
           chat/                     ChatViewModel (SSE state machine), ChatScreen, verse card, interpretation
           auth/, conversations/, settings/   other screens + their ViewModels
           common/                   UiError (error codes -> localized text), icons
    speech/ SpeechInput.kt           SpeechRecognizer in the user's locale (ta-IN, …)
            Speaker.kt               TextToSpeech read-aloud, missing-voice handling
  app/src/test/                      unit, contract and screenshot tests; screenshots/ = committed PNGs
  mock-server/                       stdlib Python mock of the whole API + its pytest
```

### How it works

- **Startup**: the only work before the first frame is reading DataStore (a few ms); fonts are
  loaded on first use. First launch shows the language picker (native names), then sign up / log
  in. The token is kept in DataStore; any `401 unauthorized` clears it and returns to login.
- **Language**: the UI language follows `profile.language`. It is applied at Compose level
  (`GitaTheme` overrides the locale of the resources), so switching language in Settings needs no
  activity restart. The AAB disables Play's language splits so every language ships to everyone.
- **Text size**: Settings offers 4 steps (1.0×, 1.2×, 1.4×, 1.6×) on top of the system font
  scale; all text scales. The chat footer is capped at 1.25× so it can't crowd out the chat.
- **Chat**: the big mic button starts `SpeechRecognizer` in the user's locale; what was heard
  goes into the editable text field (with a "check and correct" hint) and is only sent when the
  user taps Send. `POST /v1/ask` is read as SSE: `status` events show localized stage text,
  `text` deltas are appended per section, `verse` cards are inserted as they arrive, `done`
  replaces the streamed blocks with the authoritative `done.answer`. Each answer block is its own
  `LazyColumn` item with a stable key, so long answers scroll smoothly.
- **Verse card**: Devanagari, then `user_script` (or IAST for English; Hindi/Marathi show only
  Devanagari), the Besant translation with its translator, and the `meaning` line in a grey box
  labelled "Explanation (not scripture)" (localized), styled unlike scripture. The
  `interpretation` section gets its own tinted box with a side bar and label.
- **Read aloud**: Android TextToSpeech with `done.text` / `message.text` in the user's locale.
  If the voice is missing the app explains it and offers *Install voice*
  (`ACTION_INSTALL_TTS_DATA`) or the TTS settings; with no engine at all it points to Speech
  Services by Google.
- **Errors**: every contract code (REST 3.1 and SSE 5) has a localized message; plus no
  internet, timeout, rate limit (with the local reset time), mic permission denied (with *Open
  settings*), speech/voice unavailable. A request refused before the stream opens puts the
  question back into the input.

## Prerequisites

- JDK 17+ (built with JDK 21), Android SDK with `platforms;android-35` and `build-tools;35.0.0`.
  Point Gradle at the SDK with `ANDROID_HOME` or `android/local.properties`
  (`sdk.dir=/path/to/android-sdk`, not committed).
- Python 3.9+ for the mock server (stdlib only; its tests need `pytest` and `jsonschema`).
- The Gradle wrapper is committed: always use `./gradlew` from `android/`.

## Backend URL

`app/src/main/assets/config.json`:

```json
{
  "api_base_url": "https://gita.example.com",
  "debug_api_base_url": "http://10.0.2.2:8000"
}
```

Release builds use `api_base_url` (HTTPS only; cleartext is blocked). Debug builds use
`debug_api_base_url` when set, and allow plain `http://` (debug-only network security config).
Set `api_base_url` to the real server before building a release.

### Pointing a build at your server: `gitaServerUrl`

To build an APK that talks to your deployed domain without touching code or `config.json`, set
the single build setting `gitaServerUrl` in any one of these places (first one found wins):

```sh
./gradlew assembleDebug -PgitaServerUrl=https://your.domain   # command line
echo 'gitaServerUrl=https://your.domain' >> local.properties  # android/local.properties, gitignored
GITA_SERVER_URL=https://your.domain ./gradlew assembleDebug    # environment (CI)
```

When set, it replaces both `api_base_url` and `debug_api_base_url` (it is compiled into
`BuildConfig.SERVER_URL`) and the build logs `gitaServerUrl: the app will talk to …`. A value that
isn't an `http(s)://host[/path]` URL fails the build, and a release build refuses a plain
`http://` one. Unset, the app behaves exactly as before. Phone test checklist:
[`docs/PHONE_TEST.md`](../docs/PHONE_TEST.md).

## Run on an emulator or phone

1. Start a backend on your computer, either the real server
   (`PYTHONPATH=src:server uvicorn gita_server.app:app --port 8000`, see the server docs) or the
   mock:
   ```sh
   python3 android/mock-server/mock_server.py --host 0.0.0.0 --port 8000
   ```
2. Build and install the debug app:
   ```sh
   cd android
   ./gradlew installDebug          # or: ./gradlew assembleDebug, then
                                   # adb install -r app/build/outputs/apk/debug/app-debug.apk
   ```
3. Where the app finds the backend:
   - **Emulator**: nothing to change; `http://10.0.2.2:8000` is the host computer.
   - **Phone over USB**: run `adb reverse tcp:8000 tcp:8000` and set
     `"debug_api_base_url": "http://localhost:8000"`, then reinstall.
   - **Phone on the same Wi-Fi**: set `"debug_api_base_url": "http://<computer-LAN-IP>:8000"`
     (start the backend with `--host 0.0.0.0`), then reinstall.
4. Voice: the mic needs a speech recognizer (Google app / Speech Services) with the language
   installed; read-aloud needs a TTS voice for the language (Settings → System → Languages →
   Text-to-speech, or the app's *Install voice* button).

Mock server test hooks: `--rate-limit 3` (to see the 429 message), `--sse-error timeout`
(every answer fails), a question starting with `!error:pipeline_failed` (that answer fails),
`!http500` / `!http503`, `--delay 0.2` (slower streaming).

## Build

### Debug APK
```sh
cd android && ./gradlew assembleDebug
# -> android/app/build/outputs/apk/debug/app-debug.apk
```

### Signed release AAB (Google Play)

The upload key lives **outside the repo**. Create it once:

```sh
mkdir -p ~/.android-keys && chmod 700 ~/.android-keys
keytool -genkeypair -keystore ~/.android-keys/gita-upload.jks -storetype PKCS12 \
  -alias gita-upload -keyalg RSA -keysize 4096 -validity 10000 \
  -dname "CN=Gita Chat Upload, O=Gita Chat, C=IN"
```

Give Gradle the credentials in `android/keystore.properties` (gitignored):

```properties
storeFile=/absolute/path/to/.android-keys/gita-upload.jks
storePassword=…
keyAlias=gita-upload
keyPassword=…
```

or as environment variables (CI): `GITA_UPLOAD_STORE_FILE`, `GITA_UPLOAD_STORE_PASSWORD`,
`GITA_UPLOAD_KEY_ALIAS`, `GITA_UPLOAD_KEY_PASSWORD`. Then:

```sh
cd android && ./gradlew bundleRelease
# -> android/app/build/outputs/bundle/release/app-release.aab
jarsigner -verify app/build/outputs/bundle/release/app-release.aab   # "jar verified."
```

Without a key the build still succeeds, prints `WARNING: no upload key configured -> the
release build is UNSIGNED`, and produces an unsigned AAB (not uploadable). Back up the keystore
and its passwords: losing the upload key means asking Google for an upload-key reset.

Release builds are minified with R8 (`isMinifyEnabled`, `isShrinkResources`). Bump
`versionCode` / `versionName` in `app/build.gradle.kts` for every upload.

### Upload to Play internal testing

1. Play Console → *Create app* (name, default language, app, free) and accept the declarations.
2. *Test and release → Testing → Internal testing* → *Create new release*. Accept **Play App
   Signing** (Google keeps the app signing key; your keystore above is the upload key).
3. Upload `app-release.aab`, add release notes, *Save* → *Review release* → *Start rollout to
   Internal testing*.
4. *Testers* tab: create an email list with the testers, save, and share the opt-in link. Testers
   accept and install from the Play Store (internal releases are usually available in minutes).
5. Before the first rollout, fill *App content* (privacy policy URL, data safety: the app sends
   email, profile fields, questions and microphone-derived text to your server; ads: none;
   target audience) and the store listing basics, or the release stays blocked.

## Tests

All from `android/`:

| What | Command |
|---|---|
| Unit + contract + screenshot verification | `./gradlew testDebugUnitTest` |
| Re-record screenshots (after a UI change) | `./gradlew recordRoborazziDebug` |
| Lint (MissingTranslation is an error) | `./gradlew lintDebug` |
| Mock server tests | `python3 -m pytest mock-server/test_mock_server.py -q` (from `android/`, or with the full path) |

- **Unit**: `SseParserTest` (contract `sse_stream.txt`, CRLF, comments, multi-line data),
  `JsonContractTest` (every `docs/schemas/examples/*.json` round-trips exactly; unknown fields
  ignored everywhere), `MarkdownTest` (contract 4.4 subset, streaming partial markers),
  `ChatViewModelTest` (status → streaming → done, SSE errors, 429 with reset time, error codes →
  UI errors, feedback, auth, settings).
- **Contract** (`ContractTest`): starts `mock-server/mock_server.py` with `python3` on a random
  port and runs the real `ApiClient` through signup → login → profile update → ask (SSE) →
  follow-up → conversation list/get → feedback → 429 → delete. To run the same tests against a
  real backend (no mock is started):
  ```sh
  ./gradlew testDebugUnitTest --tests '*ContractTest*' -PcontractBaseUrl=http://localhost:8000
  ```
  This creates throw-away `android-contract-…@example.com` users (deleted at the end) and asks a
  few real questions. The 429 test needs `RATE_LIMIT_PER_DAY<=3` on that server; otherwise it is
  reported as skipped with that reason. The `!error:` SSE test runs only against the mock.
  Point it at a server running a real pipeline (`api` or `cli` backend): with `GITA_AGENT_BACKEND=fake`
  the canned answer's meaning lines are English, so the language assertion fails by design.
- **Screenshots** (`ScreenshotTest`, Roborazzi + Robolectric native graphics, bundled fonts):
  every screen in English, Hindi, Tamil and Malayalam, chat also at the largest text size. PNGs
  are in `app/src/test/screenshots/`; `testDebugUnitTest` fails if rendering changes.
- Robolectric's Android runtime jar is resolved by Gradle (`copyRobolectricJars`) and tests run
  Robolectric offline. That one ~190 MB artifact is fetched from Google's Maven Central mirror
  because Maven Central often answers it with HTTP 429.

## Regenerating fixtures

`mock-server/fixtures.json` (verse cards for 2.47 and 2.63 + mock prose in 9 languages) is
generated from `data/gita.sqlite` (read-only) with deterministic transliteration:
`python3 android/mock-server/gen_fixtures.py` (needs `indic_transliteration`).
