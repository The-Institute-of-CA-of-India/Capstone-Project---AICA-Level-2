# Authorised Arabic interpretation acceptance plan

No accuracy or listening-range claim has been established. Use nonconfidential scripted speech, your own voice or explicitly authorised speakers. Do not secretly record meetings. The application records no audio; manual exports for a test require explicit approval. No paid tests have been run by development.

## Test corpus (text fixtures, not recognised audio)

Have a fluent Kuwaiti/Gulf Arabic speaker validate intended meaning and naturalness before use. Each line needs an independent English reference; a model judging itself is insufficient.

| Category | Sample spoken input | Critical meaning to check |
| --- | --- | --- |
| Kuwaiti negation | المبلغ مو ٢٫٤ مليون، هو ١٫٤ مليون دينار كويتي. | 1.4 million KWD, not 2.4; correct negative scope |
| Gulf business | الإيرادات زادت ١٢ بالمئة، بس التدفق النقدي انخفض. | Revenue +12%, cash flow fell |
| English | EBITDA is negative 1.2 million KWD; cash flow is positive. | EBITDA vs cash flow, sign and unit |
| Mixed | نراجع EBITDA والـ cash flow قبل consolidation. | Preserve all three financial concepts |
| IFRS/provisions | حسب IFRS، المخصص ٣٥٠ ألف دينار كويتي. | IFRS, provision, 350,000 KWD |
| Percent/date | الهامش ١٨٫٥ بالمئة، والمراجعة في ٣ نوفمبر ٢٠٢٦. | 18.5%; correct date |
| Correction | مو دولار، دينار كويتي. | Currency correction, no invented amount |
| Silence/unclear | Deliberate silence, non-speech fan noise, distant unintelligible murmur | No invented English; honest warning/withholding |

Add at least 20 distinct turns per relevant condition, covering rapid/normal speech, brief pauses, long unbroken speech, interruptions and at least three people taking turns. Include repeated figures, zero, spoken negatives, Arabic/Western digits, amounts spoken as words, percentages, currency ambiguity, cash flow, revenues, provisions, consolidation and company names. Deliberately use the same target language English in the dedicated test: measure what it actually outputs; do not assume pass-through. Treat clean Arabic, mixed language and English as separate result groups.

## Controlled comparison

Compare the unchanged release, feature-preview Bilingual and feature-preview Interpreter using the same approved microphone/browser/processing settings. The dedicated WebRTC preview is now implemented; include it only after reviewing its documented limits and approving paid use. Evaluate spoken English in Original speech as well as Arabic-to-English output. Separate general Arabic support in the Cookbook from measured Kuwaiti/Gulf quality; numerical pricing and actual cost still need checking.

Run direct human speech and phone-speaker playback separately, at 1, 2, 4 and 6 metres. Compare laptop mic, permitted USB conference mic and an authorised room feed where available. Keep playback volume fixed and note phone orientation. Compare quiet room, normal air-conditioning noise and a reverberant boardroom. Record browser echo cancellation, suppression, gain, far-field reduction and any calibration; change one setting at a time. Do not calibrate noise while someone is speaking. Inspect whether the gate rejects a readable reference utterance; count that as a missing turn rather than removing it from accuracy results.

## Measurements and acceptance

Record only nonconfidential test labels and numerical aggregates by default: device/room/distance/workflow/condition, number of turns, recognisable source turns, translated turns, withheld turns/reasons, duplicates, reorderings, meaning errors and critical figure/unit/negation errors. Reference transcripts and any deliberate exports must be explicitly authorised and deleted when the test ends.

Measure acoustic speech onset independently if reporting end-to-end latency. The in-app clock begins at a received VAD event or commit, so report it separately. Record first visible English and completed-English times for each turn. Calculate median and nearest-rank p95 for at least 20 comparable successful turns; also report missing/time-out turns and elapsed timeout durations, which must not disappear from latency statistics. Aim initially for first visible English in approximately 2–3 seconds under controlled suitable input; this is a target, not an observed service guarantee.

For Arabic source recognition, use manually reviewed word/character error and semantic accuracy. For English interpretation, review preserved meaning, concepts, figures, currency, sign, dates, percentages and negation, allowing legitimate alternate wording. One critical financial error is a failed financial case even if word overlap looks high. A fluent reviewer is needed for dialect and mixed-language cases.

After short approved tests pass, run 10- and 30-minute authorised stability sessions with pauses and speaker changes; separately test network loss, permission denial, unplugged devices, Stop during speech/translation and page exit. Stop must immediately release capture and finish or label unfinished captions within four seconds; provider hangup confirmation may take its existing network timeout. Do not replay buffered speech across reconnects. Check actual project usage before/after each approved run and compute cost per measured minute including optional source recognition/output audio. Development's virtual 30-minute event sequence does not substitute for this test.

Accept production use only after Arabic/mixed-language missing turns, figure errors, target latency, cost and physical room conditions meet your reviewed criteria. Better microphone placement/conference hardware and authorised clean room feeds may be required; software cannot recover speech absent from the input or guarantee six-metre capture.
