# English-first Majlis update — 3 November 2026

Original speech is now hidden by default. The whole panel is removed from layout, and the English captions use the recovered height across the full width. Use **Advanced Settings → Show original speech** when you need it; this switch does not restart the microphone or request another API session. It starts OFF on a new/restored page and is not saved in browser storage.

Recognised English sentences appear in the main caption area with an **Original · recognised text** label when the panel is hidden. Full mixed Arabic-English source remains available with the toggle; the local display does not lift English financial words out of an Arabic sentence or guess missing context. See DEDICATED-WEBRTC.md for the conservative sentence filter's limits. Recognition, Arabic translation, microphone/Stop controls, API models, credentials and retention policy are unchanged. The diagnostic source-preview checkbox remains a separate optional view.

## Replace your Windows application files

1. Export wanted Meeting Notes. Click Stop, close Majlis browser tabs and press **Ctrl+C** in its server window.
2. Back up your existing Majlis folder privately. It contains your private `.env`; do not send it to anyone.
3. Extract the new English-first ZIP. Copy the **contents of its `app` folder** into your existing `Majlis\app`, replacing application files. **Preserve `.env` and the sibling `Majlis\node` folder.** Do not delete the existing app folder first.
4. Double-click **Launch-Majlis.cmd**, open **http://localhost:3000** in Edge/Chrome, and press **Ctrl+F5** once. Sign in with your existing password. Do not rerun Setup, change your key or install anything.
5. Select your usual Live / Streaming workflow. Original speech should be absent. Open Advanced Settings to try the toggle, then leave it OFF for the meeting view. Existing Live API usage remains paid when you explicitly Start; Demo and Microphone Test remain free.

For an optional authorised microphone check, use your own nonconfidential English sentence, then Arabic. Recognised English and translated English should remain separate readable paragraphs in the main caption area. Stop should turn capture off immediately; the existing bounded final-caption wait remains unchanged. Development made no paid API calls. Real Windows Arabic success was reported for the preceding preview; this new UI change was tested in Linux Chromium with simulated media and provider responses, not a fresh physical Windows/iPhone trial.
