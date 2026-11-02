# Phone test checklist

A hands-on pass over the Android debug app on a real phone, talking to your deployed server.
Work top to bottom. For each item: do the steps, compare with **Expected**, and write what you
actually saw under **Saw**. Tick the box only if it matched.

Anything that doesn't match goes in a bug report (template at the end).

| | |
|---|---|
| Date | |
| Phone model | |
| Android version | (Settings → About phone) |
| App version | (Settings screen, bottom: "Version 1.0.0-debug") |
| Server URL | |
| Network | Wi-Fi / mobile data |

---

## 0. Build the debug APK for your server

On your computer, set the server URL once. It is a single build setting called `gitaServerUrl`;
no code or JSON to edit. Pick **one** way:

- in `android/local.properties` (not committed), add a line: `gitaServerUrl=https://your.domain`
- or pass it on the command line: `./gradlew assembleDebug -PgitaServerUrl=https://your.domain`
- or set the environment variable `GITA_SERVER_URL=https://your.domain`

Then build:

```bash
cd android && ./gradlew assembleDebug
```

The build prints `gitaServerUrl: the app will talk to https://your.domain`. If it doesn't, the
setting wasn't picked up and the app will use `app/src/main/assets/config.json` instead (the
emulator address, which won't work on a phone). The APK is
`android/app/build/outputs/apk/debug/app-debug.apk`.

Before you start, check the server is up: open `https://your.domain/health` in the phone's
browser. It should load.

---

## 1. Install the debug APK

- [ ] **Do:** Copy `app-debug.apk` to the phone (USB, Google Drive, email to yourself) and tap it.
  Allow "Install unknown apps" for the app you opened it from if Android asks.
  With USB debugging on, `adb install -r app-debug.apk` also works.
- **Expected:** It installs as **Gita Chat**. It is a separate app from any Play Store version
  (package `app.gita.chat.debug`), so both can be installed at once. Opening it shows
  "Choose your language" with language names in their own scripts.
- **Saw:**

  &nbsp;

## 2. Sign up and log in

- [ ] **Do:** Pick English → Continue. Tap "New here? Create an account". Enter a new email and
  a password of 8+ characters → Sign up.
- **Expected:** You land on the chat screen ("Ask about your life"). No error banner.
- **Do:** Try a 5-character password once.
- **Expected:** "The password must have at least 8 characters." No request is sent.
- **Do:** Settings → Log out. Log in with the same email and a wrong password, then the right one.
- **Expected:** Wrong password: "Wrong email or password." Right password: back on the chat
  screen; Settings shows "Signed in as <your email>".
- **Do:** Close the app fully (swipe it away from recent apps) and reopen.
- **Expected:** Still logged in; no login screen.
- **Saw:**

  &nbsp;

## 3. Microphone: English, Hindi, and one more language

The mic uses the phone's speech recognizer (Google app / Speech Services) in the app's language.
The app's language is changed in **Settings → Language**.

For each language: tap the big mic, speak a question, tap again to stop (or pause).

- [ ] **English.** Say: "How do I deal with stress at work?"
  - **Expected:** First time only, Android asks for microphone permission → Allow. While
    listening the button says "Listening… tap to stop". The words appear in the text box with
    "Check what was heard and correct it if needed, then send." **Nothing is sent until you tap
    Send.** Edit a word, then Send: an answer streams in.
  - **Saw:**

    &nbsp;
- [ ] **Hindi** (Settings → Language → हिन्दी). Say: "मुझे गुस्सा बहुत आता है, क्या करूँ?"
  - **Expected:** The whole app is now in Hindi without restarting. The text box fills with
    Devanagari (not Latin letters). After Send, the answer is in Hindi.
  - **Saw:**

    &nbsp;
- [ ] **Third language** (write which one: ______). Tamil, Telugu, Kannada, Malayalam, Marathi,
  Bengali and Gujarati are supported. Ask any short question.
  - **Expected:** Same as Hindi, in that language's script. If the phone has no recognizer for
    it, the app says "Speech recognition for this language is not installed on this phone…"
    (localized) instead of crashing. That is correct behavior; note it and move on, or add the
    language under the phone's voice input settings and try again.
  - **Saw:**

    &nbsp;
- [ ] **Permission denied** (optional). Android Settings → Apps → Gita Chat → Permissions →
  Microphone → Don't allow. Tap the mic.
  - **Expected:** Banner "Microphone permission is off…" with an **Open settings** button that
    opens the app's settings page.
  - **Saw:**

    &nbsp;

## 4. Read aloud

- [ ] **Do:** Under a finished answer, tap **Read aloud**. Try it in English and in Hindi.
- **Expected:** The phone speaks the answer in the app's language. The button turns into
  **Stop reading**; tapping it stops at once. Leaving the chat also stops it. If the phone has
  no voice for that language: a "Voice not installed" dialog with **Install voice**, not silence.
- **Saw:**

  &nbsp;

## 5. Startup time

Debug builds start slower than the Play (release) build, so treat this as an upper bound.

- [ ] **Cold start:** swipe the app away from recent apps (or Android Settings → Apps → Gita Chat
  → Force stop). Tap the icon and time until the chat screen is usable. Do it 3 times.
  - **Expected:** About 2 seconds or less on a mid-range phone, no white screen that hangs, no
    flash of the login screen when you're already logged in.
  - **Saw** (3 times, in seconds): ____ / ____ / ____
- [ ] **Warm start:** press Home, wait 10 s, reopen from recent apps.
  - **Expected:** Instant; the conversation is still there.
  - **Saw:**

    &nbsp;

With USB debugging you can get an exact number:
`adb shell am start -W -n app.gita.chat.debug/app.gita.chat.MainActivity` (after a force stop;
read `TotalTime` in ms).

## 6. Scrolling a long answer

- [ ] **Do:** Settings → About you → Answer length → **Detailed** → Save. Ask a broad question,
  e.g. "What does the Gita say about duty, fear of failure and letting go of results?" Ask two
  or three follow-ups in the same chat so the conversation is long.
- **Expected:** While the answer streams in you can scroll up without being yanked back down
  every second. Scrolling up and down through the whole chat is smooth (no stutter or jumps)
  and verse cards don't change size or flicker when they scroll back into view.
- **Saw:**

  &nbsp;

## 7. Indic script rendering

- [ ] **Do:** Look closely at verse cards in English, Hindi and your third language (screenshots
  help: Power + Volume down).
- **Expected:**
  - Every verse card shows the Sanskrit in Devanagari. In English it is followed by the Latin
    transliteration (with marks like ā, ṛ, ś); in Tamil/Telugu/etc. by the same verse in that
    script; in Hindi and Marathi only the Devanagari.
  - **No empty boxes (□ "tofu")** or question marks anywhere.
  - Vowel signs sit on their letters (e.g. कि, की, कु in Hindi; கொ in Tamil) and joined letters
    (क्ष, त्र, श्र) look joined, not broken apart with a visible ् .
  - The "Explanation (not scripture)" box is grey and clearly different from the verse itself.
  - Also check the language list on first launch and the menus.
- **Saw:**

  &nbsp;

## 8. Offline message

- [ ] **Do:** Turn on Airplane mode. Type a question and tap Send.
- **Expected:** Banner "No internet connection. Check your connection and try again." (in the
  app's language). Your question is put back into the text box, not lost. The app doesn't
  freeze or crash.
- **Do:** Turn Airplane mode off and tap Send again.
- **Expected:** The answer arrives normally.
- **Optional:** Turn Airplane mode on *while* an answer is streaming.
  **Expected:** The answer stops with an error and a **Try again** button; no endless spinner.
- **Saw:**

  &nbsp;

## 9. Thumbs up / down

- [ ] **Do:** Under an answer, tap 👍 (Helpful). In the "Your feedback" dialog add a short
  comment and tap Send.
- **Expected:** A short "Thank you for your feedback." message; the 👍 button stays highlighted.
- **Do:** On the same answer tap 👎, leave the comment empty, Send.
- **Expected:** 👎 is now the highlighted one, 👍 is not. Cancel in the dialog changes nothing.
- **Do:** Leave the chat, reopen it from Conversations.
- **Expected:** The rating you left is still shown.
- **Saw:**

  &nbsp;

## 10. Text-size setting

- [ ] **Do:** Settings → Text size. Try all 4 steps and watch the sample line ("This is how text
  will look."). Pick the largest, go back to the chat, open a long answer.
- **Expected:** All text in the app grows, including verse cards and buttons. Nothing is cut off
  or overlapping; long words wrap; the mic and Send buttons stay reachable; the grey disclaimer
  at the bottom doesn't take over the screen. Try it in Hindi or your third language as well,
  since those scripts are taller. Set it back to the smallest step afterwards: everything
  returns to normal.
- **Saw:**

  &nbsp;

---

## Summary

| # | Item | OK? | Bug report? |
|---|---|---|---|
| 1 | Install | | |
| 2 | Sign up / log in | | |
| 3 | Mic: English / Hindi / ______ | | |
| 4 | Read aloud | | |
| 5 | Startup time | | |
| 6 | Long answer scrolling | | |
| 7 | Indic script rendering | | |
| 8 | Offline message | | |
| 9 | Thumbs up / down | | |
| 10 | Text size | | |

---

## Bug report template

Copy this block once per problem. One problem per report.

```markdown
### Bug: <one line: what went wrong>

**Checklist item:** <number and name, e.g. 7. Indic script rendering>

**Device**
- Phone model:
- Android version:
- App version (Settings, bottom):
- App language:
- Text size step (1-4):
- Network: Wi-Fi / mobile data / offline
- Server URL:

**Steps to reproduce**
1.
2.
3.

**Expected**


**What happened instead**


**How often:** every time / sometimes (__ out of __ tries) / once

**Screenshot or screen recording:** <attach; Power + Volume down for a screenshot>

**Question you asked (if any), exactly as typed or heard:**


**Time it happened (with time zone):** <helps find it in the server logs>
```
