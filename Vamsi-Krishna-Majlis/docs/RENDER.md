# Render preparation — 4 November 2026

The branch is prepared for a manual Render deployment; no deployment or purchase has been performed. These instructions use your existing private repository and Render Free Web Service form. The form's current values and actual service URL are not visible to this development environment, so compare them with the settings below. Keep **Deploy unclicked** until you are ready to approve deployment.

## Exact Create Web Service settings

| Render field | Value |
| --- | --- |
| Repository | `the original private development repository` (private) |
| Branch | `majlis/streaming-interpretation-upgrade` |
| Runtime / Language | Node |
| Root Directory | **Leave blank** — `package.json`, `package-lock.json` and `server.js` are at the Git repository root |
| Build Command | `npm ci --ignore-scripts` |
| Start Command | `node server.js` |
| Health Check Path | `/healthz` |
| Instance type | Your selected Free plan; no upgrade/purchase is required for preparation |
| Auto-Deploy | Off / Disabled, so later Git pushes do not deploy without your decision |

The `app` folder in downloaded Windows ZIPs is a packaging wrapper, **not a Git repository subdirectory**. Do not enter `app`, `public` or `Arabic-live-translator` as Root Directory. There is no frontend compilation step, `dist` directory, database or persistent disk requirement. `.node-version` pins Node 24.19.0; an existing Render `NODE_VERSION` override takes precedence, so remove a conflicting value or set it as below. Windows launch/setup scripts remain unchanged.

## Environment values — enter in Render, never in GitHub source

| Name | Value / purpose |
| --- | --- |
| `NODE_ENV` | `production` |
| `HOST` | `0.0.0.0` — required for Render to reach Node |
| `NODE_VERSION` | `24.19.0` (explicitly matches `.node-version`) |
| `APP_ORIGIN` | Your **actual** default Render service HTTPS origin, e.g. `https://YOUR-ACTUAL-SERVICE.onrender.com`, without a trailing slash or path; this example is not a deployable value |
| `APP_PASSWORD_HASH` | Copy your existing full `scrypt:...` value into Render's private environment settings to retain your current password |
| `SESSION_SECRET` | Copy your existing signing-secret value (at least 32 characters) into Render's private environment settings |
| `OPENAI_API_KEY` | Your existing OpenAI project API key, in Render's server-side environment settings only; required for the complete Live modes |

**Do not set `PORT` manually**: Render supplies it and the application reads it. Do not override Render's built-in `RENDER` or `RENDER_EXTERNAL_URL`. Production startup requires explicit HTTPS `APP_ORIGIN`; where `RENDER_EXTERNAL_URL` is supplied it must exactly match. Use the actual assigned URL shown by Render, not a guessed name, Windows localhost, a placeholder or a URL from another service. If the Create form does not yet show an assigned URL, do not guess it or click Deploy to bypass validation; confirm the final service URL before configuring a production deployment. This preparation targets the default Render URL. A future custom domain needs an explicit origin-policy review; do not spoof the built-in URL to force it through.

You can copy the required existing values privately from your own Windows `.env` into Render. Copy **only the value**, not the `NAME=` prefix or surrounding quotes. Do not upload the whole `.env`, paste it into chat, commit it, or put secrets in Build/Start commands. Development did not read or modify that file or rotate any credential. `APP_PASSWORD_HASH` is a hash, not your plaintext login password. To create a fresh installation later, the existing `npm run password` helper is interactive and hides input; it is unnecessary when preserving your current settings.

Keep optional fallback overrides only if you already use them: `OPENAI_REALTIME_MODEL`, `OPENAI_TRANSCRIPTION_MODEL`, `OPENAI_TEXT_MODEL`. Their defaults remain `gpt-realtime`, `gpt-live-transcribe`, `gpt-4.1-mini`. **Do not replace `OPENAI_REALTIME_MODEL` with `gpt-realtime-translate`.** Dedicated Streaming uses its existing separate adapter and `gpt-realtime-whisper` source recognition. Missing API configuration still permits free demo/local diagnostics; missing origin/password hash/signing secret prevents production startup.

## What to change in an already filled form

Check the branch first (it must not be `main` or `majlis/first-release`). Remove a ZIP-derived `app` root directory if entered. Replace development/Windows commands with the build/start commands above. Replace `HOST=127.0.0.1` with `0.0.0.0` **in Render only**. Replace a localhost origin with the actual service HTTPS origin. Set production mode and Node 24; remove a manually fixed PORT. Add the health-check path, disable automatic deployment, and verify all three existing secret values are in environment settings rather than source. Your laptop `.env` and launch process do not change.

## HTTPS and reverse proxy behaviour

Render terminates HTTPS and forwards ordinary HTTP internally to Node. Node does not need a certificate or native HTTPS listener. Production mode always emits Secure, HttpOnly, SameSite=Strict session cookies and HSTS, even on the internal HTTP hop. The app compares mutation-request `Origin` to the configured public HTTPS origin. It **does not trust `Forwarded`, `X-Forwarded-Proto`, `X-Forwarded-Host` or arbitrary Host values** to select that origin, cookie security or login throttling identity. Do not add a blanket trust-proxy setting to get it working.

`GET /healthz` is unauthenticated, returns only `{"ok":true}`, has no secrets/cookies and makes no provider request. It reports process liveness, not OpenAI access or translation accuracy. API credentials remain on the server; the authenticated browser receives only short-lived credentials for the existing dedicated WebRTC SDP exchange. No audio/transcript database, server recording, persistent session store or analytics is added.

The Render address is internet reachable with a password-protected Majlis login, not a VPN/private-network address. No registration or public transcript sharing exists. Keep the Render/GitHub accounts and environment settings private. A service restart discards in-memory login sessions, so sign in again. Free services can sleep, cold-start or restart; allow wake-up time before a meeting and do not treat Free hosting as guaranteed always-on availability. Exact current Free-plan limits have not been independently checked here. Hosting being Free does not make OpenAI usage free.

## iPhone 13 Pro, after a separately approved deployment

1. Open the actual Render **HTTPS** address in Safari and bookmark it. You will not need the Windows laptop running; Node is hosted on Render and Safari contacts OpenAI directly for WebRTC.
2. Sign in with your existing Majlis password. Try Demo first, then local Microphone Test with your own authorised voice. Allow Safari microphone permission when requested.
3. For a paid trial you choose to authorise, select Live / Streaming translation / Live-only and press Start. English captions stay full-width; Original speech defaults OFF and is optional under Advanced Settings. Use headphones or keep playback muted as already configured.
4. Stop must immediately release capture. The bounded final-caption wait, explicit restart on failure and no-automatic-recording policy remain. Keep Safari visible and the phone unlocked: backgrounding/locking pauses capture. This captures the room microphone, not hidden audio from phone calls or other apps.
5. Mobile data must permit HTTPS and WebRTC to OpenAI. No laptop, Tailscale or administrator installation is needed for this arrangement, but actual carrier/office/Safari compatibility must be checked. Do not bypass managed device/network controls.

## Validation limits

Automated tests cover a spawned production process bound to `0.0.0.0` on an assigned test port, startup rejection for missing/mismatched settings, minimal health, login/Secure cookies behind a simulated HTTP proxy, forged forwarded-header rejection and secure ephemeral credential issuance. Existing unit and Chromium regressions also run with fake upstreams/synthetic audio. No deployment, Render TLS test, real iPhone/Safari test, mobile-network ICE test or paid OpenAI call was made. Your earlier reported Windows Arabic success does not establish those new hosting/device checks.
