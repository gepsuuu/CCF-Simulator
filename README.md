# CCAO-F Exam Simulator — Android version

Your existing CCAO-F Practice Exam Simulator, packaged as a lightweight Android app.
The same `index.html` and the unchanged `questions.js` (Q001–Q180) run inside an
Android WebView. No internet, account, server, ads or permissions.

| Item | Value |
|---|---|
| App name | CCAO-F Exam Simulator |
| Package | com.ccaof.examsimulator |
| Android | 7.0 (API 24) and newer, portrait |
| Permissions | None (not even INTERNET) |
| Dependency | androidx.webkit (WebViewAssetLoader) only |

---

## Why the original version did not open on Android

1. **The file was a ZIP renamed to `.txt`.** `CCAO-F Practice Exam Simulator (zip).txt`
   is a ZIP archive. Android treats it as a text file, so it shows unreadable text or
   refuses to open it.
2. **Chrome for Android cannot load the app from a local folder.** Even after unzipping,
   file managers hand the HTML file to Chrome as a single `content://` link. The page
   then cannot load its separate `questions.js`, which gives a blank or "No question data
   loaded" home screen. Saved progress (localStorage) is also unreliable for pages opened that way.
3. **Mouse drag-and-drop does not work with fingers.** Tap-to-place already existed, but
   dragging did not work on a touchscreen.

The fixes: an APK that serves the files from a secure local origin, plus a single
self-contained HTML file for browsers.

---

## Build the APK (Option A: Android Studio, about 10 minutes the first time)

1. Install **Android Studio** (free) from developer.android.com/studio.
2. Unzip this project. Then, in Android Studio, choose **File > Open** and select the
   `CCAO-F-Exam-Simulator-Android` folder.
3. Wait for **Gradle sync** to finish. The first time, it downloads Gradle and the Android SDK,
   so you need internet for this step only.
4. Choose **Build > Build App Bundle(s) / APK(s) > Build APK(s)**.
5. When the build finishes, click **locate** in the notification. The file is:
   `app/build/outputs/apk/debug/CCAO-F-Exam-Simulator-debug.apk`
   Rename it to `CCAO-F-Exam-Simulator.apk` if you like.

Command line alternative (JDK 17 installed): `./gradlew assembleDebug` (macOS/Linux) or
`gradlew.bat assembleDebug` (Windows).

## Build the APK (Option B: no Android Studio, on GitHub)

1. Create a **private** GitHub repository and upload the contents of this folder
   (including the hidden `.github` folder).
2. Open the **Actions** tab, select **Build APK**, then click **Run workflow**.
3. After about 5 minutes, open the finished run and download the **CCAO-F-Exam-Simulator**
   artifact. It contains `CCAO-F-Exam-Simulator.apk`.

## Install on your phone

1. Copy the APK to your phone (USB, Google Drive or email it to yourself).
2. Tap the APK in **Files** or **Downloads**.
3. If Android asks, allow **Install unknown apps** for that app (Files/Chrome/Drive), then tap **Install**.
4. Open **CCAO-F Exam Simulator** from the app drawer. You can turn airplane mode on;
   the app never uses the network.

Google Play Protect may warn that the app is from an unknown developer. This is normal for a
self-built debug APK; choose **Install anyway**. To update later, build again with the same
computer and install over the top. Your progress is kept. (A debug APK built on a different
computer has a different signature, so you would have to uninstall first, which deletes progress.)

---

## Browser fallback (no install)

`browser-version/CCAO-F-Exam-Simulator.html` is one self-contained file with the same app
and all 180 questions embedded. It works offline in Chrome on Android or on a computer.

- **On Android:** save it to Downloads, open **Files**, tap the file and choose **Chrome**.
- If the Home screen shows "Browser storage is unavailable", Chrome opened it in a way that
  blocks saving. The exam still works, but progress lasts only while the tab is open. The
  APK does not have this limitation.

---

## What was changed in the web app (everything else is untouched)

`questions.js` is **byte-for-byte identical** to your original. Question IDs, answer keys,
explanations, and the scoring and timer logic are unchanged.

`index.html` received only these additions:

| Change | Why |
|---|---|
| Touch CSS: 44–48 px tap targets, larger radio/checkbox, 16 px inputs, compact one-row header with timer, 2-column action buttons on phones | Easy tapping, no zoom on input focus, more room for the question |
| Fixed narrow-screen review layout ("Your answer · Correct" tag squeezed option text to one word per line) | Readable answers and explanations at 320–412 px |
| Touch drag-and-drop: press and hold an item (~0.2 s), then drag; auto-scrolls near screen edges | Real dragging with a finger. Tap-to-select/tap-to-place still works, and quick swipes still scroll |
| Native HTML5 dragging only for mouse/trackpad | Avoids conflicts with touch dragging |
| `window.ccaofBack()` | Android Back: closes a dialog → Review→Results→Home; in an exam it opens the existing Save/Pause & Exit dialog; on Home it closes the app |
| `window.ccaofResume()` + visibility/pagehide save | Timer recalculated from saved timestamps when the app returns; progress saved when the app goes to the background |
| Optional native backup of saved data (`CCAOFNative`) | Each save is also written to app-private storage, so progress survives the app being killed or the phone restarting before the WebView flushes localStorage. Not used in a normal browser |
| Paused exams stay paused on reopen | Previously, opening the page after **Pause & Exit** jumped back into the exam and restarted the timer. Now it shows Home with the Resume card, as the README describes |
| Keyboard "Done/Go" in the timer/threshold fields closes the keyboard; focused field scrolls into view | Prevents accidentally starting an exam, and stops the keyboard hiding the field |

## Android wrapper (app/src/main/java/com/ccaof/examsimulator)

- `MainActivity.java`: full-screen WebView. Loads
  `https://appassets.androidplatform.net/assets/www/index.html` through **WebViewAssetLoader**.
  JavaScript and DOM storage are enabled. File/content access is off, and every non-bundled
  request is refused. It handles Back, the keyboard (`adjustResize` plus window insets),
  edge-to-edge on Android 15, and renderer crashes.
- `NativeStore.java`: the small storage backup described above. Data stays on the device;
  `allowBackup` is off, so nothing goes to the cloud.

## Troubleshooting

| Problem | Fix |
|---|---|
| Gradle sync says the Java version is unsupported | Android Studio: **Settings > Build, Execution, Deployment > Build Tools > Gradle > Gradle JDK**, then choose a JDK 17 or 21. |
| Android Studio offers to upgrade the Android Gradle Plugin | Optional. The project builds as-is with AGP 8.7.3 / Gradle 8.10.2. |
| Blank white screen in the app | Connect the phone, open `chrome://inspect` in desktop Chrome (debug builds allow inspection), and check the console. |
