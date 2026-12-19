# Boardroom acceptance experiment — not executed

**No distance or accuracy results are claimed.** Test actual microphone hardware, room and speakers at **1, 2, 4 and 6 metres**, measured from mouth to microphone, not laptop screen. Stop at a distance that is unsafe or impractical for the room; report untested cases rather than inventing data.

## Permission and materials

Use consenting speakers reading a non-confidential synthetic script, or explicitly authorised audio played at a repeatable natural speaking level. Include Kuwaiti/Gulf Arabic, Modern Standard Arabic and mixed Arabic-English financial terms. Do not record meetings by default. The app has no audio recorder; transcript export is available only by explicit action in Meeting Notes mode. If a separate reference recording is necessary, obtain explicit approval for that test, purpose, recipients, storage and deletion schedule; otherwise use live reviewers and manual aggregate scores. Record no participant names in test results. Do not add confidential transcripts/audio to Git.

Prepare 20–30 short utterances with a known reference, including negation, 12% versus 20%, 1.2 versus 2.4 million KWD, 150 basis points, EBITDA, sukuk, cash flow, names (fictional), and English inserted into Gulf sentences. Include natural questions, quiet speakers and fast speakers. Example synthetic material:

- الإيرادات زادت اثنعش بالمية مقارنة بالسنة اللي طافت.
- المبلغ مليونين وأربعمية ألف دينار كويتي، مو دولار.
- الهامش تحسن بمية وخمسين نقطة أساس.
- خلنا نراجع الـ cash flow قبل القرار النهائي.

Have bilingual reviewers agree on source wording and acceptable English meanings before testing. Keep the script/delivery order fixed or counterbalanced. A synthetic tone is not a substitute for these speech tests.

## Matrix and repeatability

For each input (internal laptop, approved USB conference mic, authorised room feed), each distance (1/2/4/6 m), test:

- HVAC off/quiet baseline and HVAC on at normal meeting setting.
- Furnished/low-reverb baseline and the actual harder/reverberant boardroom configuration. Do not infer acoustic RT60 from the app; use approved measurement equipment if needed, or label qualitative room condition.
- On-axis and representative off-axis/other side of table seating, constant placement/gain, same speaker orientation and normal voice level. Record hardware model, browser/OS, reported processing and room dimensions as non-sensitive metadata.
- At least three repetitions per cell, with at least three consenting speakers and a turn-taking segment that changes speakers every sentence. Counterbalance conditions to reduce learning/fatigue effects. Note any skipped cells.

Start with balanced VAD and default processing. On a representative difficult cell, compare each AEC/NS/AGC setting **one at a time**, then provider far-field on/off and quiet/balanced/noisy VAD. Recalibrate room floor after every gain/processing change. Carry the best-supported configuration into the full matrix; do not silently cherry-pick successful trials. If the capture gets worse, revert it. Measure silence, HVAC-only, paper rustling and keyboard noise as negative controls; no speech should be invented.

## What to measure

| Measure | Method |
| --- | --- |
| Capture | RMS/peak dBFS, clipping fraction, floor, signal above floor and detection state from local test. Note they are heuristics after driver processing, not calibrated SPL/SNR. |
| Source transcription accuracy | A separate explicitly approved Arabic transcription evaluation pass from the same synthetic/authorised material, scored against reference with substitutions/deletions/insertions: WER=(S+D+I)/N. Report Arabic normalisation rules and code-switch scoring; optionally CER. Bilingual mode exposes recognised source text for comparison; the interpreter fallback does not. Ground-truth WER still needs a separately authorised source script/recording and normalisation. Do not infer WER from English subtitles. |
| Translation adequacy | Two bilingual reviewers score meaning preservation 1–5, reconcile disagreements; include failures and withheld turns. |
| Financial fidelity | Exact correctness of amounts, currencies, percentages, units and negations; count omissions separately. A withheld turn is not a correct translation. |
| False translation | Number of invented English words/turns during known silence, HVAC, rustle and noise-only intervals. Target zero; investigate every event. |
| Gate errors | False acceptance of unintelligible/noise input, false rejection of intelligible speech and missed starts/ends; retain counts for all conditions. |
| Latency | Stopwatch or approved instrumentation: end of each spoken sentence → first English word and final English caption. Report median/p95 and missed-turn rate; do not exclude failures. Timestamp notes need no audio recording. |
| Continuity | At least 10 minutes of alternating participants without restarting; 30-minute limit is expected. Check rapid turn changes, overlap warnings/unclear handling, long monologue and stale/repeated captions. |
| Safety | Start requires authorisation/permission; Stop/page hide/disconnect turns mic off; diagnostics clear, while Stop preserves temporary notes; explicit Clear/sign-out/expiry/page closure clear notes; demo/synthetic mode never opens real mic; no files or upload endpoint added. |

Latency goals to evaluate, not promises: p50 end-of-speech to first English <2 s, p95 <5 s. A suggested acceptance target for scripted financial tokens/negations is 100% on the small test set, no invented output in negative controls, and zero missed participant changes in the turn-taking segment. Agree on acceptable adequacy/WER with the user before declaring fitness; errors in critical numbers prevent relying on it for decisions regardless of aggregate scores. A goal that fails is a failure to report, not a reason to adjust the recorded result.

## Result sheet (blank)

| Input/config | Distance | HVAC / room / angle | Trials / utterances | WER (separate pass) | Adequacy | Critical tokens correct/total | Withheld/missed | False output | First/final p50/p95 | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Not tested | 1 m | — | — | — | — | — | — | — | — | Pending |
| Not tested | 2 m | — | — | — | — | — | — | — | — | Pending |
| Not tested | 4 m | — | — | — | — | — | — | — | — | Pending |
| Not tested | 6 m | — | — | — | — | — | — | — | — | Pending |

If the internal microphone fails at 2/4/6 m, repeat with a microphone nearer the participants or an approved conference feed before adding more software suppression. Report the furthest **tested configuration that met the agreed criteria**, with room/noise/hardware details; never advertise a universal range.
