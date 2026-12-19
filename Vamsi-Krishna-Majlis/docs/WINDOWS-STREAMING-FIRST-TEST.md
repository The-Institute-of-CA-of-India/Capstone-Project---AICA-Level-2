# Try Majlis Streaming Translation on Windows

This is a **feature preview**, not a verified boardroom release. You reported successful real Windows Arabic-to-English captions in the preceding preview. The new English-first display is regression-tested with simulated providers; no paid test was performed for you. Your existing paid key is used only when you explicitly choose Live and Start. Demo and Microphone Test remain free.

## Update without changing your settings

1. Export any Meeting Notes you want to keep. Click Stop, close Majlis tabs, and press **Ctrl+C** in its black server window.
2. Back up your existing Majlis folder somewhere private. It contains your private `.env`; do not upload or send it to anyone.
3. Extract the new **Dedicated Streaming Preview** ZIP. Copy the **contents of its `app` folder** into your existing `Majlis\app`, allowing application files to be replaced. **Keep your existing `.env` and the sibling `Majlis\node` folder.** Do not delete your application folder first. The ZIP contains no private `.env` and no Node runtime.
4. Do **not** rerun Setup, change your password, replace your API key or change `OPENAI_REALTIME_MODEL`. The new mode has a separate adapter. No package installation or administrator privileges are needed beyond your already-permitted portable Node setup.
5. Double-click **Launch-Majlis.cmd**. Open **http://localhost:3000** in Edge or Chrome and press **Ctrl+F5** once. Sign in with your existing password. Keep the server window open and the page in the foreground.

You can first check Demo and Microphone Test without API usage. If you want to return to your current release, stop Majlis and restore the backed-up application files, preserving the same `.env` and Node folder.

## First paid live check: about 45–60 seconds, one continuous session

Proceed only when you choose to authorise this API usage and are testing your own voice or have everyone's permission. Use nonconfidential example speech, a quiet room and a microphone nearby; test across the boardroom later. A phone speaker is a separate echo/reverberation test.

1. Select **Live microphone · Paid API**, **Live-only** privacy and **Streaming translation · Preview**. Choose your microphone. Original speech is hidden by default, giving English captions more space. The screen explains that source recognition continues and may add cost; hiding it does not change billing. Dialect and Voice detection controls are unavailable for this mode because the dedicated API does not accept those controls.
2. Tick the meeting-authorisation checkbox and click **Start**. Allow microphone access if asked. Wait for **Listening**. No speaker audio should play; translated audio is muted.
3. Say in English: **“Cash flow is positive. EBITDA is 2.4 million Kuwaiti dinars.”** Look in the main caption area for **Original · recognised text**. The model may omit English translations, so recognised English sentences are displayed there instead. For full or ambiguous mixed source, open **Advanced Settings → Show original speech**. Source recognition can still make errors.
4. Say a short Arabic sentence, for example **“الإيرادات زادت اثنا عشر بالمئة.”** Check for progressive English conveying “Revenue increased by twelve percent.” Then try natural Kuwaiti/Gulf speech you can independently verify. A green connection or successful English recognition does not prove Arabic accuracy.
5. Try one mixed sentence with **EBITDA**, **cash flow** and **KWD**. Verify the meaning and numbers; temporarily enable Show original speech if you need the full source. They are independently timed, not paired word for word. Do not assume the dedicated model supports Majlis's fallback terminology hints; it has no custom glossary/prompt control.
6. Click **Stop**. Majlis's capture label should immediately say **Microphone off**. It may show **Finishing captions** for up to four seconds, then close WebRTC. The browser's active-capture indication should end, although its site-permission icon may remain. Last chunks marked **incomplete** need review; the provider does not give Majlis a guaranteed final-transcript acknowledgement here.
7. Open **Advanced Settings → Live diagnostics** if needed. Review audio activity, source/output counts and error stages. These timings are local observations, not verified acoustic latency. Check your OpenAI project usage after the test before running longer sessions; usage reporting can be delayed. Muted output is not necessarily free.

Keep **Live-only** for this first check. It keeps recent screen captions only. If you deliberately want an exportable test transcript, choose **Meeting Notes before Start** and separately authorise temporary retention. The Show original speech preference is not stored; it starts OFF on a fresh/restored page. Copy/Download are explicit. Source entries are labelled **ORIGINAL SPEECH — UNTRANSLATED**, and text is lost on leaving/sign-out/Clear unless you export it yourself. Cancelling an internal-navigation warning preserves text but leaves the microphone paused; click Start to resume with a new session.

## If it does not work

- **“Credential” setup stage:** the existing project key may lack access to the dedicated translation model/client-secret endpoint or `gpt-realtime-whisper`. Check account/model access and billing in your OpenAI dashboard. No new key or credits were purchased for you. After three connection attempts within a minute, wait one minute before retrying.
- **“SDP exchange” setup stage:** an expired temporary credential or office network/CORS/WebRTC restriction may prevent the connection. Stop and retry once after waiting. Follow office IT policy; do not bypass managed restrictions.
- **Audio activity but no source or translated captions:** check microphone selection and input quality, then stop. Try the existing **Bilingual** fallback. The diagnostic meter cannot prove Arabic intelligibility.
- **English has no translated output:** recognised English sentences should appear in the main caption area. If the sentence is mixed, includes Arabic names, or only numbers, enable Show original speech to inspect its context. The local display filter is conservative and is not a language detector.
- **Arabic source appears but translated English does not:** stop, note the nonconfidential test condition/diagnostic counts, and compare **Bilingual** or **Interpreter**. Do not rely on it for a real meeting yet.
- **Error/network loss:** capture should stop. There is no automatic paid reconnect. Restart explicitly when ready. Do not repeatedly click Start; the mint limiter permits three attempts per minute.

Do not send your `.env`, API key, browser network export or confidential transcript as troubleshooting material. The detailed technical contract and limits are in DEDICATED-WEBRTC.md; the Arabic/room acceptance plan is in ARABIC-ACCURACY-PLAN.md.
