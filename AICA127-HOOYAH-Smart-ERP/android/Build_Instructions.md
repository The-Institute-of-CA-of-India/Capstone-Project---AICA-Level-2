# Android build instructions

**Original Manus build report follows.** It describes the private debug APK, not a verified build of the public derivative. Extract Android_Educational_Source.zip, use an isolated backend only, and regenerate assets using the included neutral logo. The public derivative omits generated web assets; npm run android:sync recreates them. On Windows use `gradlew.bat assembleDebug` in the android folder after sync. No original APK is published.

# HOOYAH Smart ERP — Android test build

This project packages the supplied React/TypeScript ERP frontend as an Android app using Capacitor. The Android package ID is `com.hooyah.smarterp`, the displayed app name is **HOOYAH Smart ERP**, and the app version is **9.1**. The native project contains the original HOOYAH logo as its launcher/adaptive icon. The Android app loads the local production web bundle; it does not open Google AI Studio.

## Requirements

- Node.js 22 or newer and npm.
- Android Studio with Android SDK Platform 36 and Android Build Tools installed, or an equivalent Android SDK installation. Capacitor 8 targets Android API 36 and supports API 24+ devices.
- JDK 21 is used for the verified build here; the included Gradle wrapper downloads the matching Gradle distribution.

## Build a debug APK

From the project root:

```bash
npm install
npm run lint
npm run android:apk
```

`android:apk` runs the Vite production build, synchronizes the web assets and native plugins, then runs Gradle `assembleDebug`. The output is:

```text
android/app/build/outputs/apk/debug/app-debug.apk
```

### ARM64 Linux build note

The verified build host is Linux ARM64. Android Gradle Plugin 8.13.0 selected an x86-64 AAPT2 by default, which cannot execute on this host. To build on ARM64 Linux, download Google's ARM64 AAPT2 artifact, then pass its path using the experimental AGP override:

```bash
mkdir -p /tmp/hooyah-aapt2-arm64
curl -fL -o /tmp/hooyah-aapt2-arm64/aapt2.jar \
  https://dl.google.com/dl/android/maven2/com/android/tools/build/aapt2/9.5.0-alpha08-16409357/aapt2-9.5.0-alpha08-16409357-linux_arm64.jar
unzip -o /tmp/hooyah-aapt2-arm64/aapt2.jar -d /tmp/hooyah-aapt2-arm64
chmod +x /tmp/hooyah-aapt2-arm64/aapt2
npm run android:sync
cd android
./gradlew assembleDebug \
  -Pandroid.aapt2FromMavenOverride=/tmp/hooyah-aapt2-arm64/aapt2
```

This exact ARM64 path produced the test APK in this task. The AAPT2 artifact is published by Google; the override flag is experimental. On an x86-64 Android build host, use the normal `npm run android:apk` command. See [Android's AAPT2 documentation](https://developer.android.com/tools/aapt2) and the [Android ARM64 AAPT2 issue thread](https://issuetracker.google.com/issues/227219818).

To regenerate the launcher and splash assets after changing the supplied logo:

```bash
npx @capacitor/assets generate --android \
  --iconBackgroundColor '#ffffff' \
  --iconBackgroundColorDark '#ffffff' \
  --splashBackgroundColor '#ffffff' \
  --splashBackgroundColorDark '#ffffff'
```

## Install on an Android phone

Copy `app-debug.apk` to the phone and open it. Android may ask you to allow installation from that file manager/browser. Alternatively, with Android Platform Tools and USB debugging enabled:

```bash
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
```

This is a debug-signed testing APK, not a Play Store release. A release APK/AAB requires a release signing key and a separate signing/release process.

## Configure Supabase after installation

Open the ERP's Supabase settings screen and enter the authorized project HTTPS URL and a **publishable key beginning with `sb_publishable_`**. The app starts with no Supabase URL/key configured. Values are saved in the app's local WebView storage. The client rejects non-HTTPS project URLs and anything other than a publishable key. Do not enter a service-role key, database password, Gemini API key, or session token. The app does not require a Google AI Studio editor.

Invoice extraction calls the authenticated `scan-invoice` Supabase Edge Function. Any Gemini credential belongs only in that Edge Function's server-side secret store; it is not needed by or included in the APK. Supabase access remains governed by the existing project's RLS and server-side RPC permissions.

## Camera and gallery

On Android, the invoice scanner exposes separate **Take photo** and **Choose from gallery** actions using the Capacitor Camera plugin. The original browser file-input path remains available. Images are limited to JPG, PNG, or WebP and 5 MB, matching the existing scanner's accepted formats. The app does not save captured pictures back to the gallery.

## Development test scope and limitations

`npm run lint`, the Vite production build, Capacitor sync, Gradle `assembleDebug` with the ARM64 AAPT2 override, APK metadata inspection, ZIP integrity check, and APK debug-signature verification all passed. No Supabase credentials were supplied or used, no Supabase request was made, no live financial transaction was executed, and no database or authentication configuration was changed. The native camera/gallery flow requires verification on a physical Android device; this build environment has no connected Android phone or emulator.

The source preserves its existing human-review and posting gates. In particular, the invoice posting path is deliberately narrow and recognizes only its existing synthetic sample invoice; other scanned invoices remain extraction-only. This app build does not generalize that accounting workflow or change database routines. Configure an isolated educational Supabase project only after installation, and review the UI and database safeguards before authorizing any posting.

The supplied source's generic AI Studio README requested a local `GEMINI_API_KEY`, but the ERP scanner path in this frontend calls the authenticated Supabase Edge Function instead. Do not add that key to `.env`, the web bundle, Capacitor configuration, or the Android project.

## Source layout

- `src/`: supplied React/TypeScript ERP frontend plus Capacitor camera/gallery integration.
- `android/`: complete native Android Gradle project and generated Android launcher/splash resources.
- `assets/logo.png`: extracted original HOOYAH logo used by the Android asset generator.
- `capacitor.config.json`: app name, package ID and web bundle directory.
