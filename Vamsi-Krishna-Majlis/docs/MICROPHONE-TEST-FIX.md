# Microphone Test investigation — 3 November 2026

## Finding and limits

Compared the toolbar release `e0585f1` with its pre-layout parent `8a5dded`, using separate local servers, the same simulated microphone, and actual Chromium pointer clicks. Both versions were exercised after dashboard navigation and page reload, in light and dark themes.

The confirmed defect is a CSS conflict that predates the horizontal layout: `.test-actions button` overrides the `.primary` background with the secondary-button background, while `.dark .primary` retains dark primary-button text. In dark mode the enabled button used `rgb(20,45,33)` text on `rgb(38,62,50)`, approximately **1.27:1 contrast**, making it look disabled. The original checkbox was enforced by a click-time authorisation guard but did not update the button's disabled state.

The complete reported failure (checked checkbox and a button that truly cannot be used) was **not reproduced** in this environment. In both original versions, after checking consent, the button had `disabled === false`, did not match `:disabled`, had no disabled ancestor, had opacity 1 and pointer events enabled, and was the actual pointer hit target. Native pointer activation started the simulated meter; Stop released its track. Thus the layout redesign is not established as the cause of a functional regression. A separate Windows permission, device or browser-state problem remains possible and unverified.

| Observed original state | Before layout | Toolbar release |
| --- | --- | --- |
| Checked consent; actual disabled state (both themes, navigation/reload) | false | false |
| Dark enabled foreground / background | `#142d21` / `#263e32` | `#142d21` / `#263e32` |
| Pointer starts simulated microphone; Stop releases track | Passed | Passed |
| Meter before starting | Off | Off |

“Off” before starting is expected; it is not a microphone-permission error. Starting a test intentionally disables both start buttons until Stop. A browser permission prompt may remain open during that interval.

## Changes

- Give the authorised test button its primary-action colours explicitly. Enabled contrast measures approximately **9.32:1 light / 8.76:1 dark**.
- Disable it initially and synchronise its actual disabled state with the authorisation checkbox, busy state, page initialisation and `pageshow`. The explicit click-time consent guard remains.
- Explain why the button is disabled, when it is ready, and when permission is pending. Stop can cancel the pending request; a subsequently acquired track is released by the existing cancellation handling.
- Preserve local-only analysis, explicit microphone permission, five-minute limit, Stop/page-exit cleanup, and free synthetic testing. No automatic microphone activation or persistent recording was added.

Server/API/model configuration, authentication, billing, privacy/retention and the horizontal layout are unchanged. The existing private `.env` was neither read nor modified.

## Validation

`npm run check`, `git diff --check`, 41 unit/HTTP tests and 31 Chromium scenario checks pass. The browser suite now includes:

- Real pointer clicks on consent, Start and Stop in both themes, after dashboard navigation and reload; actual disabled state, hit target and enabled contrast assertions.
- No microphone request from checking consent alone; nonzero Web Audio input level after Start; track release and meter reset after Stop.
- Simulated permission denial and cancellation while permission is pending, including release of a late-arriving stream; no translation-provider calls during diagnostics.
- A deliberately injected stale disabled state followed by a synthetic `pageshow` event to check state recovery. This is a defensive test, not evidence that this caused the reported Windows issue.
- Existing main Live/caption tests with mocked providers, local demo, theme/navigation/unsaved-note protection, and desktop/laptop/mobile horizontal-layout checks.

An initial rerun encountered a CDP evaluation-context timing error during navigation. The runner now uses pointer activation for navigation links and retries only known context-transition errors while polling page readiness; functional assertions remain enforced.

These are real Linux Chromium interactions with **simulated microphone audio and mocked provider responses**. No physical Windows microphone, paid live translation, office policy or Windows permission dialog was tested. No paid API calls were made. Listening range and Arabic accuracy cannot be inferred from a synthetic tone.

## Windows update and first real microphone check

1. Export any Meeting Notes you want to keep. Click Stop and close Majlis's browser tabs. In its black server window, press **Ctrl+C**.
2. Back up your existing Majlis folder somewhere private; it contains your private `.env` settings. Do not send that backup to anyone.
3. Extract the new application ZIP. Open its `app` folder and copy the contents into your existing `Majlis\app` folder, accepting replacement of application files. Keep your existing `.env` and sibling `Majlis\node` folder. The ZIP contains no `.env` and does not include Node. Do not delete your old app folder first.
4. Double-click **Launch-Majlis.cmd**. Open **http://localhost:3000** in Edge or Chrome, then press **Ctrl+F5** once to refresh the application. Sign in with your existing password. Do not rerun Setup; no key or password change is required.
5. Open **Microphone Test**. Choose your microphone. Tick the authorisation box only for your own voice or authorised audio. Start should become a clear primary button, and the help text should say it is ready.
6. Click **Start authorised mic test**, then choose **Allow** if the browser requests microphone access. Speak normally: the meter should leave **Off** and show changing dBFS readings. Click **Stop test**: the meter should return to Off and capture should stop. Repeat in the other theme.
7. If permission was denied, use the site-permissions icon beside the browser address to allow microphone access, then retry. Check Windows **Settings → Privacy & security → Microphone** if the browser cannot access any microphone. Follow office IT policy if the setting is managed. Do not reset your Majlis password or add an API key to fix a local microphone-permission problem.

**Run synthetic signal** remains a free local meter check without opening the microphone. Both local diagnostic options need no API key. Real Live translation still needs the existing paid API configuration and appropriate meeting authorisation; this update changes neither.
