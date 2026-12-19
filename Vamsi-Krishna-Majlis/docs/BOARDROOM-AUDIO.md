# Boardroom audio: use, evaluation and limits

## What to do before the meeting

1. Launch Majlis normally and sign in. Click **Microphone test** in the header. This separate page uses no paid API and has no recording or export feature.
2. To check the meters without a microphone, click **Run synthetic signal**. It generates a silent-to-you 440 Hz test tone inside Web Audio. This proves the meter path operates; it does **not** test speech recognition, room acoustics or range. Stop it before testing the microphone.
3. Connect your conference microphone or an authorised USB room-audio feed. Choose it in **Microphone or authorised feed**. Before permission, browsers may hide device names; start an authorised test, allow permission, stop, refresh inputs and choose the named device. This does not secretly activate any input. Some iPhone/Safari/OS combinations choose routing themselves rather than exposing every device.
4. With permission from everyone audible, check the test authorisation box and click **Start authorised mic test**. The page explicitly says **Microphone active · local test only**. Microphone data is analysed in memory, not played back, uploaded, recorded or retained. Stop before changing device or processing settings. Tests end after five minutes, or when you hide the page, sign out or press Stop test.
5. With everyone silent, click **Measure room noise · 2 seconds**. Leave air conditioning in its real operating state. Then have one person at a time speak naturally at each planned seat. Watch level, clipping, noise floor and speech-like detection. If someone speaks during calibration, repeat it. Changing AGC, input, gain or room conditions invalidates the baseline; recalibrate after each change. Noise calibration is not a calibrated sound-pressure measurement.
6. Open **Advanced Settings** in the top toolbar to compare browser processing settings. On narrow screens, **Session settings** expands the microphone selection/dropdowns; local test diagnostics remain in the microphone-test panel. Record which ones the browser actually reports as on/off; “not reported” is not proof that a request was applied. Some hardware performs its own processing beyond browser control.
7. Stop the test, return to translation, select the same device/settings and start the authorised live mode. Measure room noise again in that live session before participants speak. Nothing is saved or carried across pages/sessions. Quiet-room VAD can detect lower energy; noisy-room VAD reduces triggers at the cost of missed quiet words. Compare rather than assuming maximum sensitivity is best.

## Implemented signal path

Browser-selected input → browser/driver AEC, suppression and AGC where exposed → original microphone track to the existing encrypted WebRTC session. A local Web Audio analyser reads that same capture stream for diagnostics, without routing the microphone to speakers. There is no arbitrary digital gain boost or second software denoiser. Provider far-field noise reduction remains the default; it can now be turned off to compare a room system's own DSP. The free scripted demonstration still never opens the microphone.

Meters update approximately every 50 ms with 2,048-sample windows. They display RMS in **dBFS**, peak amplitude, fraction of near-full-scale samples (clipping proxy), a two-second measured background energy floor and signal energy above that floor. The speech-like heuristic uses energy in roughly 150–4,000 Hz plus level and separation from the measured floor. It is **not** a neural speech detector, an intelligibility score, a calibrated acoustic SNR or an ASR confidence score. Tones, music and some noise can pass it. Very quiet speech can fail it. No audio-frame history is retained; a bounded in-memory history of numerical measurements supports turn assessment and is cleared on Stop.

The existing provider VAD commits speech turns at a 500 ms silence boundary with 300 ms prefix padding. Balanced threshold is 0.5; quiet-room is 0.35; noisy-room is 0.65. Turn requests are serialised so new participants can speak without restarting the session. There is no speaker identification or diarisation. Overlapping voices should be avoided. Changes to language, device and processing require Stop/Start, but ordinary participant changes do not.

Before requesting translation for a committed turn, the client assesses local measurements. It withholds requests for insufficient measurements, very weak/noise-masked energy or frequent clipping, deletes the unusable input item from the provider conversation when an item ID is available, and displays a reason. Unsolicited output without an approved request is ignored. Poor-quality warnings are status messages, not invented English subtitles. Provider instructions explicitly forbid guessing from noise, silence or earlier conversation and request `[unclear]` for unintelligible passages.

This is a conservative safeguard, **not a guarantee against model hallucinations**. The provider still receives live audio during the session, including silence/noise, and its retention policy applies. Gating suppresses response requests, not microphone transmission or all billing. The thresholds are provisional engineering settings, not validated Arabic intelligibility thresholds. There may be false rejections. A voice too weak for the microphone cannot reliably be distinguished from silence: the UI deliberately says **No detectable signal · silence or inaudible speech**. It does not assert a speaker is silent. Passing the gate does not certify the resulting translation.

Captions arrive after a speech turn ends. The meter adds no deliberate audio buffer to the outgoing WebRTC stream. The short local look-back is used only to decide whether to request a response. Lower VAD thresholds can reduce missed turns but increase noise triggers; longer room reverberation can delay stop detection. There is no measured latency guarantee. Long uninterrupted speech can still delay captions.

## Browser processing evaluation

| Control | Potential benefit | Potential harm / how to compare |
| --- | --- | --- |
| Echo cancellation (AEC) | Reduces the device's own loudspeaker echo | Cannot reliably cancel an unrelated speaker it has no reference for; double AEC with room DSP can damage speech. Compare off for a clean conference feed. |
| Noise suppression | May reduce steady HVAC/fan noise | May remove low-level consonants in distant Arabic speech; compare on/off at the same seat with HVAC on. |
| Automatic gain control (AGC) | Raises soft input toward a useful level | Raises HVAC/reverb too; can pump or clip, and changes the calibration baseline. Compare against hardware-controlled gain. |
| Provider far-field reduction | Supported online noise-reduction setting already used by Majlis | Not beamforming or a range extension. Compare off when input is already processed. |
| VAD profile | Controls when the service declares speech | Detecting energy does not establish intelligibility; quieter thresholds can admit HVAC. Use the quality gate and calibrated test. |

The browser's supported-constraint flags indicate whether it recognises a setting. Requests use `ideal` values; actual device/browser processing can differ, so track settings are shown after capture begins. No support or response is fabricated for a missing API. If Web Audio diagnostics cannot start, live startup fails and releases the microphone rather than silently bypassing the quality check. Chrome/Edge and Safari behaviour must be tested on the actual devices; mobile emulation is not hardware verification.

## Hardware and conference-feed compatibility

| Input | Expected route | What software cannot fix |
| --- | --- | --- |
| Laptop internal microphone | Browser audio input; OS arrays may do beamforming independently | Off-axis people, table vibration, fan noise, microphone self-noise and poor direct-to-reverberant ratio. No validated 2/4/6 m range. |
| USB conference microphone / speakerphone | Prefer a class-compliant USB audio device selectable without a vendor installer, subject to IT policy | Array geometry, physical coverage and hardware gain matter. A tabletop microphone nearer the speakers is usually better than boosting a laptop mic. Verify driver/OS compatibility; no purchase has been made. |
| Authorised room-system mix | USB audio output/interface visible as a microphone input; involve AV/IT | Must include desired participants and correct routing/levels. A mix-minus feed may omit local or remote participants. Avoid feedback loops and double processing. |
| Analogue line-level feed | Approved USB audio interface suited to line level | Do not plug line level into an unsuitable microphone jack; impedance/gain can clip. A hardware interface or AV adjustment is needed. |
| Network/Dante/proprietary room audio | Must first be exposed as an approved OS audio input | The browser does not discover arbitrary network feeds. Drivers/routing/permissions may require IT/admin installation. No covert system-audio capture is included. |
| iPhone microphone or accessory | Safari's permitted input route, HTTPS, compatible adaptor/accessory | OS routing, power, USB compatibility and background suspension. Must be tested on that phone. |

**Prioritise hardware/placement** when distant speech remains weak relative to HVAC, clipped in the room system, or dominated by reverberation. Move microphones toward participants, use appropriate conference arrays/distributed microphones, adjust gain before the analogue-to-digital converter and reduce room reflections/noise where possible. Software cannot recover words absent from the signal, separate every overlapping speaker or reconstruct clipped consonants. No listening distance is claimed.

## Free offline status

Paid OpenAI Realtime translation remains supported. The free **Demonstration** works without paid APIs and without internet once the app assets are served locally; it is scripted. The new microphone/synthetic test is also local and free of API usage. The UI now explicitly marks **Offline speech · Proposed, not installed**. An actual offline Arabic recogniser/English translator has never been installed in this repository, so this release does not mislabel the demo as offline recognition.

The proposed offline route remains a locally hosted Whisper-family Arabic→English model (with an optional source-transcription pass for evaluation), sharing these capture controls and quality diagnostics. A local VAD/denoiser such as Silero/RNNoise could be evaluated behind the same interface, but would require vetted model/binary downloads, licences, runtime resources, integration and accuracy/latency testing. No models were downloaded or paid services substituted here. CPU-only office laptops may not sustain low latency, and phone-only offline operation is a separate engineering effort. Do not install unapproved executables to work around office policy.

## Automated versus physical results

Automated tests exercise synthetic silence, weak signals, masking-floor comparisons, clipping, voice-band tones, out-of-band energy, constraint filtering, route serving, bounded provider settings, consent, meters, calibration, conservative response suppression, turn queueing and cleanup. Tones deliberately test the signal path, not speech accuracy. No physical laptop/USB/room microphone, authorised meeting recording, 1/2/4/6 m boardroom condition or paid provider call was used. Follow BOARDROOM-TEST-PLAN.md before claiming an effective range.
