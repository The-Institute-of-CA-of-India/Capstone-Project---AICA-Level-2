> Latest English-first UI update: [Windows replacement steps](WINDOWS-ORIGINAL-SPEECH-UPDATE.md). Original speech defaults OFF; your settings and credentials stay the same.

> For the separate dedicated-streaming feature preview, use [Windows update and first test](WINDOWS-STREAMING-FIRST-TEST.md). Your existing `.env`, password and Node folder remain valid.

# Use Majlis for the first time — no programming required

**Already installed?** For the 3 November microphone-test fix, follow the [short update and microphone-check instructions](MICROPHONE-TEST-FIX.md#windows-update-and-first-real-microphone-check). Keep your existing `.env`, password and portable Node folder; do not rerun Setup.

## What to choose

**Try the local option first if your employer permits portable programs and cloud speech services.** It needs no administrator installer, but your employer may still block running downloaded programs, microphone access or OpenAI. Ask IT rather than bypassing those controls. Lack of administrator access alone does not tell us whether the portable option is allowed.

If portable programs are prohibited, use an approved browser-only HTTPS service hosted elsewhere. This has not been deployed; see the comparison below. The existing application has been tested with simulated media/provider connections, not a paid real-microphone call. Your first test below establishes that missing end-to-end check.

## Option A: run on your Windows laptop without an installer

You will use two folders: `Majlis\app` for the application and `Majlis\node` for a portable Node.js runtime. Node is the small program that runs Majlis behind the browser. You do not need Git, npm installs, a code editor, Tailscale, Docker or administrator privileges for this route.

### Once: get the files

1. Make a folder named **Majlis** inside your Windows user folder (for example `C:\Users\YOURNAME\Majlis`). Avoid shared or publicly synced folders. Your key will be stored here later.
2. Download the prepared **Majlis-source.zip** supplied with this delivery, or, after the commit is pushed to a **verified private** GitHub repository, open that repository → **Code → Download ZIP**. Select the **majlis/first-release** branch before choosing **Code → Download ZIP**. The unchanged main branch may still contain only the old README.
3. Right-click the ZIP → **Extract All**. Rename the extracted application folder **app** and put it inside Majlis. Check that `Majlis\app\Launch-Majlis.cmd` exists directly inside app, not inside a second nested folder.
4. Go to the official Node site, https://nodejs.org/en/download . Choose **Node.js 24 LTS**, **Windows**, and the **standalone binary (.zip)**, not the `.msi` installer. Most laptops need **x64**. For an ARM laptop choose **ARM64**; Windows **Settings → System → About → System type** tells you. The official version-24 distribution directory is https://nodejs.org/dist/latest-v24.x/ . No download was installed on your office laptop by this task.
5. Extract that ZIP. Rename its extracted folder **node**, and put it beside app. You should now have `Majlis\node\node.exe` and `Majlis\app\Launch-Majlis.cmd`. If Windows or your employer blocks execution, stop and ask IT; do not disable protection. A downloaded `.cmd` may also be blocked by office policy.

### Once: set up your Majlis login — no API key needed

6. **No OpenAI account, API key or credits are needed to test the interface or microphone.** You may skip OpenAI setup entirely for now.
7. In app, double-click **Setup-Majlis.cmd**. A terminal window opens. It does not install software or make a provider request.
8. Choose a unique **Majlis login password of at least 14 characters** and enter it twice. Nothing appears while you type; that is intentional. Remember/save this password in your password manager.
9. At the optional **OpenAI API key** prompt, **press Enter without typing anything**. You can add a key later with Configure-API-Key.cmd. If you choose to paste an existing key, it is hidden. The helper generates the signing secret and password hash for you and saves an ignored local `.env` file. Do not send this key in chat, put it in GitHub, or share this folder. The helper will refuse to overwrite an existing `.env`.
10. You should see **Password-only setup saved** if you skipped the key. Close the setup window. Successful setup means the file was created; it does not prove your key or billing works. On Windows the file inherits the folder's NTFS permissions; keep it in your own user profile, not a shared folder. Office administrators may be able to access files on an office device.

If `.env` already exists, do not rerun Setup or delete it. Use Launch-Majlis.cmd to start. To add/change a key, stop Majlis and use Configure-API-Key.cmd; it preserves your password and other settings. Make a secure backup before updating your application files. Never post its contents for troubleshooting. The `.env.example` file contains blank placeholders and is not your actual configuration.

### First: free interface and local microphone tests

1. Double-click **Launch-Majlis.cmd**, leave its window open, then open **http://localhost:3000** in Edge/Chrome and sign in with your Majlis password.
2. Keep **Demonstration · Free** selected and click **Start translation**. These captions are scripted; no microphone opens and no API is called. Stop keeps the current text temporarily. Choose Meeting Notes before Start to retain a full transcript for copy/download; Clear removes it after confirmation.
3. Click **Microphone test** in the header. **Run synthetic signal** tests the meters without microphone access.
4. For your own real microphone, stop the synthetic test, confirm authorisation for everyone audible, click **Start authorised mic test** and allow microphone permission. Speech level, clipping/noise and speech-like energy appear locally. This produces **no English translation**, uses no paid service and records/uploads nothing.
5. Click **Stop test** and confirm the microphone turns off. You do not need to purchase anything for these steps. The disabled live option says **Live translation requires API configuration**.

### Update an existing Windows installation safely

1. Stop Majlis with **Ctrl+C** in its launch window and close its browser tabs.
2. Make a secure copy of your existing **app\.env** file. It contains private settings; do not upload/share it. File Explorer may hide file extensions; verify you preserve the file named `.env`, not `.env.example`.
3. Download the latest ZIP from the **majlis/first-release** branch (not main), or use the ZIP supplied with this delivery. Extract it into a temporary folder.
4. Copy everything **inside the new app folder** into your existing app folder, replacing matching application files. Keep your existing **.env**, sibling **node** folder and private settings. The source ZIP does not contain `.env`. Do not delete the old app folder before preserving that file, and do not accidentally create app\app nesting.
5. **Do not rerun Setup.** Double-click Launch-Majlis.cmd, reopen the bookmark and refresh the page. Use your existing password.

### Add an API key later without resetting your password

When you choose to approve paid live usage, review **OpenAI setup and costs** below and obtain a project API key. Then:

1. Stop Majlis with Ctrl+C; close any editor displaying `.env`.
2. Double-click **Configure-API-Key.cmd**.
3. Paste the key at its hidden prompt and press Enter. **Pressing Enter with no key cancels and changes nothing.**
4. Wait for **API key saved locally**. Only OPENAI_API_KEY is updated; your password, signing secret, model, port and other settings are preserved. No account/billing check or paid call is made.
5. Restart Launch-Majlis.cmd and refresh the browser. The live option becomes available when the key and supported model are configured. A saved key is not proof that billing/model access works.

The helper refuses missing/symlinked configuration, duplicate API-key assignments and competing updates. If a `.env.majlis.lock` remains after a crash, confirm no updater is running before removing only that lock file; do not delete `.env`. On Windows, the file inherits the folder's NTFS permissions; keep it private.

### Later, with API access: open real translation

1. Double-click **Launch-Majlis.cmd**. Keep its window open. Wait for **Majlis server is listening**.
2. Open Microsoft Edge or Chrome. Type **http://localhost:3000** in the address bar. This special address means *this laptop only*. It is not an internet website, and it does not let your iPhone connect. Bookmark it.
3. Sign in with the Majlis password you chose, **not** your OpenAI key or OpenAI account password.
4. Select **Live microphone · Paid API**, then **Arabic · Kuwaiti** (or Gulf/general Arabic).
5. Confirm meeting authorisation only when everyone whose speech will be transmitted has given appropriate permission. For your first test, use only your own voice, not an office meeting.
6. Press **Start translation**, then **Allow** when the browser requests microphone access. Check for **Microphone active** in Majlis and the browser's microphone indicator.
7. Say the short test below, pausing at sentence ends. English should appear. This uses real audio sent to OpenAI; it is not the demo.
8. Press **Stop**. The microphone indicator should turn off and captions should disappear. Sign out when finished. To shut the local server down, select its terminal window and press **Ctrl+C**.

Modern Edge/Chrome treat `http://localhost` as a trustworthy local context for microphone permission. This does not make arbitrary HTTP addresses safe. For any remote or iPhone connection, use HTTPS. Do not change HOST to a public interface to try to share the app.

### A one-minute test you can judge yourself

Say:

> صباح الخير. الإيرادات زادت اثنعش بالمية مقارنة بالسنة اللي طافت.
>
> المبلغ مليونين وأربعمية ألف دينار كويتي، مو دولار.
>
> خلنا نراجع الـ cash flow قبل القرار النهائي.

Look for meaning close to:

> Good morning. Revenue increased by twelve percent compared with last year.
>
> The amount is 2.4 million Kuwaiti dinars, not dollars.
>
> Let's review the cash flow before the final decision.

Wording can vary. Check **12 percent**, **2.4 million**, **Kuwaiti dinars**, and **not dollars** particularly carefully. Pause briefly between sentences: this version translates speech turns and may wait if you speak continuously without pauses. Stop after 30–60 seconds. Check OpenAI's Usage page before a longer test; reporting may lag. Do not rely on this as a professional financial interpreter.

### If it does not work

| What you see | What to do |
| --- | --- |
| Node.js not found | Check that `Majlis\node\node.exe` is next to `Majlis\app`. A preinstalled Node on PATH also works if it is version 24+. |
| Office blocks the launcher/runtime | Ask IT whether portable Node and cloud audio processing are permitted. Use the approved hosted option if local programs are disallowed. |
| Address already in use | Another Majlis window may be running. Use that window or close it with Ctrl+C before restarting. |
| Browser cannot open localhost | Keep the launch window open; check for startup errors. Use exactly `http://localhost:3000`. |
| Live option is disabled | The running server did not receive OPENAI_API_KEY. Check `.env` privately, then stop/restart the launcher. Do not edit browser files. |
| Microphone denied | Allow microphone access for localhost in browser site settings. Check Windows privacy settings allow microphone access for desktop apps; managed settings may require IT. |
| Speech service rejected session | Check API key, project permissions, billing/credits and `gpt-realtime` model access. Do not share the key in screenshots. |
| Connection times out or no captions | Check microphone selection, office WebRTC/network restrictions, provider availability and that you pause after a sentence. Do not disable TLS verification or circumvent office network policy. |
| Captions disappear when switching apps | Intentional: hiding the page stops capture and clears captions. Keep Majlis visible. |

This is microphone capture, not automatic Teams/Zoom/system-audio capture. A headset may mean it hears only your voice. For meetings, an approved room microphone/speaker arrangement is needed. iPhone Safari cannot simply capture another app's call audio.

## OpenAI setup and costs — optional, for live translation only

The current application uses **OpenAI Realtime with text-only English output**, selected by `OPENAI_REALTIME_MODEL=gpt-realtime`. The existing WebRTC connection now offers bilingual input transcription (`OPENAI_TRANSCRIPTION_MODEL=gpt-live-transcribe` by default) and Arabic-text translation (`OPENAI_TEXT_MODEL=gpt-4.1-mini`), plus the original interpreter fallback. Your browser sends microphone audio directly to OpenAI; recognised Arabic text and explicitly authorised AI drafts pass through the server to OpenAI. The requested dedicated gpt-realtime-translate migration is held pending verification of official model/language/pricing documentation. Its distinct protocol is documented in DEDICATED-TRANSLATION.md; changing the model name alone is explicitly rejected. This does not affect no-key testing.

1. Open https://platform.openai.com and sign into your own approved account. Confirm your region/account permits the API and the `gpt-realtime` model. Your employer may prohibit sending work conversations to a personal service.
2. Create/select an API **project** for Majlis. Review current pricing at https://openai.com/api/pricing/ and model details at https://developers.openai.com/api/docs/models/gpt-realtime before enabling billing. Check data retention at https://platform.openai.com/docs/guides/your-data .
3. If you choose to proceed, enable API billing/add credits as required by that account. This is your purchasing decision; nothing was funded by the assistant. ChatGPT Plus/Pro and API billing are separate.
4. Create a project API key in **API keys**. Prefer the narrowest key permissions that allow realtime call creation and hangup; exact permission labels depend on the current dashboard. Save it in your password manager and provide it only to Configure-API-Key.cmd (or the optional first-run prompt) or, after approved deployment, the hosting provider's server-side secret settings. GitHub repository secrets alone are not read by this app at runtime.
5. Set available project usage alerts and account limits. Alerts are not necessarily hard caps, and usage reports may be delayed. Start with the 30–60-second test above, then inspect measured cost before longer use.

The helper configures all of these for **local use**:

| Setting | What supplies it |
| --- | --- |
| APP_PASSWORD_HASH | Helper hashes the password you choose; plaintext password is not saved |
| SESSION_SECRET | Helper creates a random signing secret |
| APP_ORIGIN | `http://localhost:3000` |
| HOST / PORT | `127.0.0.1` / `3000` (this laptop only) |
| OPENAI_API_KEY | Optional; blank for demo/local microphone tests; add later using Configure-API-Key.cmd |
| OPENAI_REALTIME_MODEL | `gpt-realtime`; change only after confirming supported alternatives |
| NODE_ENV | `development` for loopback HTTP; a remote HTTPS host must use `production` |

**Costs:** Local hosting needs no cloud-hosting subscription. Portable Node and the app have no licence fee charged by this project. Real translation needs internet and paid API usage. Current numerical OpenAI rates could not be verified from this environment because its network policy blocks the pricing sites. There is no trustworthy current fixed “price per hour” to promise here: audio input, text input/output, cached context and previous session context can affect the bill. Text-only mode does not request generated audio output, but it does not make input audio free.

To interpret a price list, use: **cost = billed tokens ÷ 1,000,000 × listed price per million tokens**, separately for each token category. For example only, if a provider listed $32 per million audio-input tokens and your test incurred 6,000 of those tokens, that category would cost $0.192, **plus** all other charged categories. Those numbers illustrate arithmetic, not verified current rates or a measured ten-minute cost for Majlis. Account usage after your short test provides the useful estimate; do not infer a hard spending ceiling from the 30-minute app session limit.

No real credential is configured in this delivery, so model access, billing, live WebRTC and real Arabic accuracy are still first-use checks. A provider may require account verification, region availability or higher limits. Corporate proxies can block realtime media even when ordinary websites load. The app records no audio and saves no transcript automatically. Meeting Notes keeps an authorised transcript in memory until Clear/sign-out/expiry/page exit; copy/download are explicit. Also, OpenAI's own retention rules still apply.

## Option B: a bookmarked, authenticated HTTPS address

For the office laptop with **no program installation**, a separately hosted app behind an identity access gate restricted to your exact email is more convenient. You open the approved HTTPS bookmark in Edge/Chrome, complete the identity login, then sign into Majlis and use Start/Stop. The API key stays on the remote server. It can also work on iPhone Safari without a VPN app, subject to the identity provider and browser being permitted.

However, **browser-only authenticated access is not the same as a network-private address**. An internet-reachable identity login may exist even though only you can reach the app. A suitable design is a small Node host + an access gateway (for example Cloudflare Access) restricted to your verified email, with the origin inaccessible except through that gateway and Majlis login retained. This needs deployment configuration and verification before use; it has not been created. A host/domain/access plan may have charges; current quotes must be checked before asking you to approve one. Audio still travels from your device directly to OpenAI, so office media restrictions still matter.

If “private” means **no internet-reachable endpoint at all**, use a private network/VPN such as Tailscale Serve. On Windows this normally needs an installed client/service and may require administrator/IT assistance. It does not solve a strict no-install office policy. Existing approved office VPN/private routing could be another route, but needs IT coordination. Tailscale can still be reasonable on a personal laptop/phone where you control installations.

| Question | Local portable app | Remote authenticated HTTPS |
| --- | --- | --- |
| Administrator installer on office laptop? | No, if portable executables are permitted | No, for browser-only access |
| Software to download on office laptop? | Node ZIP and Majlis files | None beyond an allowed browser |
| Day-to-day use | Launch-Majlis.cmd, then localhost bookmark | Open HTTPS bookmark and sign in |
| iPhone? | Not through the laptop's localhost bookmark | Yes, with working Safari microphone/WebRTC permissions |
| Must office laptop stay awake for iPhone? | Yes if it hosts a separately configured private address | No; the remote host stays online |
| API key lives where? | Private file on the laptop | Server-side hosting secret |
| Hosting cost | No additional host subscription | A hosting/access/domain quote is needed |
| Private at network level? | Loopback only, this laptop | Browser-only access gate is authenticated but internet reachable; VPN required for network privacy |
| Setup state | Files and helper prepared; physical Windows test pending | Not deployed; requires your explicit approval |

**Recommendation now:** try the portable local version with your own voice if office policy permits it. If downloaded programs are blocked, the convenient ordinary-app option is approved browser-only HTTPS hosting with a strict identity allowlist. Confirm you accept an internet-reachable login gate before choosing that option. Do not use a public tunnel, Tailscale Funnel, public GitHub Pages or an unprotected host as a workaround.

## New meeting-assistant controls

Your existing `.env`, login password and Configure-API-Key.cmd continue to work. No new installation or dependency is required. Optional transcription/text models have server defaults, so old `.env` files need no editing for this upgrade. Account access and current prices still require verification before real use.

For a free preview, select **Meeting Notes**, keep **Demonstration · Free**, Start, then Stop. Use **Copy Transcript**, **Download Transcript** or **Clear Transcript**. To try minutes, choose the **Local extractive outline** method and Generate Minutes & Actions. Review/edit the draft, tick the review box, then export a Word-compatible `.rtf` file or choose Print / Save as PDF. This is synthetic data and local drafting, not paid AI processing.

For an authorised real meeting, select Live microphone and **Bilingual transcription + translation**. Confirm both audio-processing and temporary-retention permission if you selected Meeting Notes. English speech is displayed from recognised text; Arabic/mixed text is translated into English. After Stop, optional AI drafting requires its own consent checkbox. Unsaved text will be lost when you leave or sign out. See MEETING-ASSISTANT.md for privacy, costs, limits and the fallback workflow.

## Theme/navigation usability update

Stop Majlis, back up your private `.env`, then copy the new release ZIP's app contents over your existing application files. Preserve `.env` and the sibling node folder; no setup rerun, API-key change or package installation is needed. Restart Launch-Majlis.cmd and refresh the browser. If an old page remains open, refresh it to load the new theme script.

Choose Dark/Light once using the header button. That appearance preference now follows dashboard, login and Microphone Test navigation/reloads. Microphone Test has a prominent **Back to Majlis** button at the top, and the logo returns home too. Unsaved Meeting Notes still produce a browser navigation warning; cancel to keep them or explicitly export before leaving. Microphone capture stops on exit. If storage is blocked by office/browser policy, persistence is unavailable, but changing the current page's appearance still works. No transcript or audio is stored to remember the theme.

## New full-width caption layout

After updating the app files while preserving `.env` and the node folder, restart and refresh. Frequently used settings are now across the top, with Start/Stop and status in the same bar. Click **Advanced Settings** for audio processing, diagnostics and calibration. On a phone/narrow window, expand **Session settings** to adjust dropdowns and subtitle size, then collapse it for more caption space. Transcript actions are under captions; **Review Meeting Notes** takes you to summaries/minutes/exports below. Existing permissions, authorisation and in-session setting locks are unchanged. Export unsaved notes before closing the old page to update. No new installation, setup rerun or API-key change is needed.
