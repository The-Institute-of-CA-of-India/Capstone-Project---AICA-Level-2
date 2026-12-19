# Majlis Meeting Assistant — use and architecture

Updated 2 November 2026. No hosting, paid trial, model download or purchase was performed. Existing Windows launchers, password-only setup and the local microphone test remain available. This version has no new third-party dependencies or build step.

## Start with a free synthetic meeting

1. Launch Majlis and sign in. Leave **Demonstration · Free** selected.
2. Choose **Meeting Notes · temporary full transcript** before pressing Start. The demo is scripted and never opens a microphone; its export is marked SCRIPTED DEMO.
3. Press Start, let a few complete sentences appear, then Stop. **Stop ends capture/processing but keeps current text.** Start resumes the same temporary meeting until you explicitly clear it.
4. **Copy Transcript** copies the whole captured session, including entries no longer visible in the eight-caption window. **Download Transcript** saves a UTF-8 `.txt` with date, time zone, timestamped chronological entries and source text where captured. Neither happens automatically.
5. **Clear Transcript** asks for confirmation, stops capture if running, cancels processing and removes captions, transcript and drafts. Cancel leaves them intact. Clearing cannot remove files already downloaded or text already copied to the OS clipboard.
6. After Stop, choose **Local extractive outline · Free** and Generate Summary or Generate Minutes & Actions. This quotes the transcript with references; it is **not AI-generated summarisation**. Its conservative extraction recognises explicit decision/action wording and marks unestablished owners/deadlines/status as **To be confirmed**. It lists at most 40 supported items per section; the full transcript remains exportable.
7. Review references, edit the minutes, and tick the review checkbox. Then export for **Word (.rtf)** or choose **Print / Save as PDF**. The latter opens the browser print dialog, where you select Save as PDF. It does not silently create a PDF. Native DOCX/direct binary PDF generation is not included. Actual Windows Word/iPhone print behaviour still requires device testing.

## Privacy modes and lifetime

**Live-only** is the default. It keeps recent captions (up to eight display blocks), but does not maintain a complete transcript or enable full-session exports/drafting. Stop preserves the visible text temporarily. It cannot reconstruct speech from before you enabled Meeting Notes.

**Meeting Notes** explicitly retains the complete captured caption/source transcript in browser memory. For real speech, both meeting/audio-processing authorisation and temporary-retention authorisation must be checked before Start. Once notes exist, change privacy mode only by clearing first; the app does not silently discard an authorised transcript. Metadata such as title and attendee names is optional and supplied by you, not inferred from voices.

Clear, sign-out, session expiry, navigating away, refresh or page closure remove temporary notes and drafts. The page warns about unsaved notes before leaving when the browser permits that warning. Switching to another tab/background stops microphone capture, but leaves text available when you return. Avoid backgrounding during a live meeting. There is no database, sessionStorage, analytics or automatic transcript/audio recording. The sole localStorage preference is `majlis.theme` (`dark` or `light`); no meeting text, audio, drafts or credentials are stored there. Raw audio is never recorded to a file. Ordinary browser/provider memory cannot be securely erased or protected from OS/browser screenshots.

The complete transcript has a limit of **2,000 entries / 160,000 combined caption-and-source characters**. At the limit capture stops with an explicit warning, preserving earlier entries for export; older notes are not silently truncated. Individual source/caption entries are limited to 6,000 characters, which should be considered when testing long uninterrupted speech. Incomplete output at Stop is labelled INCOMPLETE in the transcript. Pending recognition/translation can be discarded when Stop is pressed: this prioritises immediate cancellation over finishing a last utterance. Stop is not proof every audible word was captured.

An authenticated cookie lasts up to eight hours. The app schedules expiry clearing and checks server session state periodically. Another sign-in or server restart invalidates the old session. Keep the browser/device under your control; memory-only storage is not protection against someone using your unlocked session. Exports and clipboard content are your explicit retained copies and must be managed separately.

## Authorised real bilingual meetings

After you approve provider billing/retention and configure an API key:

1. Select Live microphone, your input device and room processing. Select **Bilingual transcription + translation** (the new default workflow).
2. Choose Live-only or Meeting Notes and provide the corresponding authorisation. Choose Kuwaiti/Gulf/general Arabic as a recognition hint; English remains recognised too.
3. Start, allow microphone permission and keep the page visible. Participants can alternate without restarting. English captions are produced after recognised speech turns; Arabic/mixed source text is translated, while recognised English is shown exactly as returned by recognition. This is not verbatim proof of what was spoken.
4. Stop to release tracks, close the peer connection, abort pending client translation requests and request provider hangup. The server aborts in-flight text fetches for that call. Network/provider processing already underway cannot be guaranteed to stop instantly or incur no charge; local capture stops immediately.
5. Review the captured transcript before generating a summary. Correct mistakes in the editable minutes before export; the source transcript itself is not a verified record. Financial decisions require checking against speakers or the authorised source.

If the chosen recognition model is unavailable in your account or behaves poorly, Stop and explicitly choose **Realtime interpreter · fallback**. This retains the earlier direct audio→English approach and its prompts. There is no hidden paid automatic retry on a different model. Both workflows retain diagnostics, hardware selection and noise controls. Actual Kuwaiti/Gulf accuracy, distant-speaker range, physical iPhone/Windows compatibility and real latency remain untested.

## Why this architecture

The dedicated `gpt-realtime-translate` service is not assumed to transcribe English input unchanged. Its exact language coverage, prices and suitability remain unverified because model/pricing pages are blocked in this cloud environment. It is not a model-name substitute for the existing endpoint; see DEDICATED-TRANSLATION.md.

The chosen incremental bilingual adapter reuses the existing authenticated WebRTC `/v1/realtime/calls` session and enables its **independent input transcription**. Default `OPENAI_TRANSCRIPTION_MODEL=gpt-live-transcribe` uses the official SDK-declared `languages: ["ar", "en"]` and terminology keywords, including Kuwaiti/Gulf and financial terms. No single `language: "ar"` setting suppresses English. Optional legacy gpt-4o transcription models use a bilingual prompt instead; the current SDK marks that family deprecated with an announced 26 February 2027 shutdown, so model access and current migration guidance must be checked before use.

The browser receives `conversation.item.input_audio_transcription.completed` events, orders them using the preceding committed speech-turn sequence and waits for earlier results when completions arrive out of order. Unknown/unreferenced completions are withheld. Queues are bounded. Recognised English passes through exactly, with **no text-translation API request**. Text containing Arabic is sent to an authenticated server endpoint, which translates it using `OPENAI_TEXT_MODEL=gpt-4.1-mini` by default. The key stays on the server. Explicit numeric mismatches are flagged as unclear, but this does not validate every number written in words, currency relation, company name or negation.

This is a conservative integration of a documented input-transcription feature rather than an unverified new WebRTC transcription-only endpoint. The base realtime session plus independent recognition can have **additional charges**; it is not claimed to be the cheapest possible transport. It introduces a second text-processing step for Arabic and waits for speech-turn completion, so no latency guarantee is made. A future pure-transcription transport or dedicated translation comparison is a separate measured optimisation. The source recognised by ASR can itself be wrong; the original audio-model interpretation and ASR transcript may diverge. No source transcript should be treated as acoustic ground truth.

All existing quality diagnostics remain heuristics. They can reject a noisy turn but cannot certify intelligibility, identify attendees or guarantee no hallucinations. The stored source/English pairing makes errors more reviewable; a bilingual reviewer is still needed.

## AI summary, minutes and action items

The separate **AI structured draft** option becomes available with an API key. It requires a separate checkbox authorising transmission of the captured transcript to OpenAI on this button click. No AI drafting upload occurs automatically on Stop or during the free demo/local outline. The server handles the request transiently without transcript history; it requests `store: false`, which is not a guarantee of provider Zero Data Retention. Provider monitoring/retention terms still apply.

The structured response contains topics, financial figures/explanations, conclusions, decisions, unresolved matters, further discussion and actions. Every item must cite an existing transcript reference and an exact supporting quote. The app rejects missing/unknown references, fabricated quotes and inconsistent numeric claims. Owner/deadline fields must occur in the supporting quote, otherwise they become **To be confirmed**. Action status is **To be confirmed**. Attendees appear only from your supplied field; there is no voice identification. Absence of a topic/decision is not agreement or a negative decision.

These checks do **not** prove semantic entailment: a model can misread a quote while citing it accurately, overlook a negation or produce an incomplete summary. All generated notes are draft, not approved minutes. Click a summary entry to inspect its evidence; use the action table and reference IDs to review. Editing minutes invalidates the review checkbox until you acknowledge review again. Clear aborts the draft request and removes stale results. AI processing is limited to one notes request per session at a time; failures do not create invented fallback content.

## Costs — separate categories, no verified current quote

Current official pricing/model pages were retried on 2 November and returned proxy-policy CONNECT 403 denials. First-party SDK contracts were accessible, but they do not provide current model prices. **No numerical current price is asserted.** ChatGPT subscriptions do not cover these API calls, alerts may not be hard caps, and usage reporting can lag.

| Feature | Charges to budget for | Free alternative |
| --- | --- | --- |
| Interpreter fallback | Realtime audio input, retained/reused context and English text output under that model's current rates | Scripted demonstration only |
| Bilingual live transcription | Realtime carrier-session charges **plus** independent input-transcription charges for the selected model | No genuine offline recogniser is installed |
| Arabic/mixed English captions | Additional recognised-text input + English output tokens on the configured text model | Recognised English bypasses this text call, but its recognition is still billable |
| AI summary/minutes/actions | Entire submitted transcript/source text as input + structured draft output tokens; each click is a separate request | Local extractive outline; manual minutes editing |
| Clipboard/TXT/RTF/print, local microphone diagnostics | No provider request/charge | Already local |

Estimate each token category with `tokens / 1,000,000 × published rate`, plus any separately priced transcription duration/session categories. Example arithmetic only: if a text model cost $1 per million input tokens and $4 per million output tokens, a 10,000-input/2,000-output draft would cost $0.018. **Those are assumed rates, not an OpenAI quote or an estimate of actual Majlis usage.** Arabic tokenisation and duplicated source/caption text affect volume; long meetings cost more. Before a real trial, check current official rates and account model access, then use a short authorised non-confidential sample and inspect project usage separately for recognition, translation and drafting. The 30-minute call limit does not cap account-wide spend.

## Updates and validation boundaries

Stop the launcher, back up your private `.env`, copy the new ZIP's app contents over the old app folder and preserve `.env` and the sibling node folder. Do not rerun Setup if your login exists. The new transcription/text models have defaults; no extra key or manual password reset is needed. Configure-API-Key.cmd continues to update only the key. No dependency installation/build is added.

Synthetic/unit and mock-provider browser tests cover transcript completeness beyond the visible window, ordered recognition, English bypass/mixed Arabic translation, Stop preservation, explicit copy/download/clear, consent, draft grounding, review-gated export, cancellation and expiry clearing. They do not measure real speech/model performance or validate every possible summary. PDF/Word rendering and actual Windows/iPhone use still need device checks. No confidential meeting audio or paid call was used.

Primary contract evidence: OpenAI's public SDK `src/resources/realtime/realtime.ts` (AudioTranscription, RealtimeAudioConfigInput and input-audio-transcription events) and `src/resources/chat/completions/completions.ts` (structured outputs), read from https://github.com/openai/openai-node on 2 November. These establish supported schema fields, not account entitlement, language accuracy, pricing or successful live operation. The original direct interpreter is deliberately retained as a fallback.

## Theme and navigation

Use the theme button in the header to switch Dark/Light. Majlis saves only that appearance choice in the current browser for the same address, and applies it before the stylesheet/body render, including the login and Microphone Test pages. It remains selected after navigation, reload and sign-out. If browser policy blocks storage, the toggle still works for the current page but cannot persist; clearing site data also removes the preference.

On Microphone Test, **Back to Majlis** is prominently placed at the top. The Majlis logo also returns to the dashboard. Leaving the test releases active microphone tracks using the existing exit handler. When unsaved Meeting Notes exist, the browser warns before leaving where it supports that warning; Cancel keeps the page/notes, while leaving removes unsaved notes. The theme preference survives. No API integration, billing or retention policy for meeting content is changed by these UI fixes.

## Caption-first controls

The dashboard now uses the horizontal toolbar described in CAPTION-LAYOUT.md. Audio processing/diagnostics are in collapsed Advanced Settings; mobile Session settings can collapse. Start/Stop and status remain visible, transcript actions sit under the full-width captions, and Review Meeting Notes jumps to this workspace below. This is a presentation change only; the modes and data lifecycle described above are unchanged.
