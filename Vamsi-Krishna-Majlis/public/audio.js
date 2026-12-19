// Local measurements only. No recording, PCM history, uploads or playback of microphone audio.
export const processingKeys = ['echoCancellation', 'noiseSuppression', 'autoGainControl'];
export function captureConstraints(deviceId, settings, supported) {
  const audio = { channelCount: { ideal: 1 } };
  if (deviceId) audio.deviceId = { exact: deviceId };
  for (const key of processingKeys) if (supported[key]) audio[key] = { ideal: !!settings[key] };
  return { audio, video: false };
}
export function analyseFrame(samples, spectrum, sampleRate, fftSize, noiseDb = null) {
  let square = 0, peak = 0, clipped = 0;
  for (const value of samples) { square += value * value; peak = Math.max(peak, Math.abs(value)); if (Math.abs(value) >= .98) clipped++; }
  const db = 20 * Math.log10(Math.max(1e-6, Math.sqrt(square / samples.length)));
  let total = 0, voice = 0;
  for (let i = 0; i < spectrum.length; i++) {
    const hz = i * sampleRate / fftSize;
    if (hz < 80 || hz > 8000) continue;
    const energy = 10 ** (spectrum[i] / 10); total += energy;
    if (hz >= 150 && hz <= 4000) voice += energy;
  }
  const voiceRatio = total > 1e-12 ? voice / total : 0;
  const snr = noiseDb === null ? null : db - noiseDb;
  const clipRatio = clipped / samples.length;
  const speechLike = db > -50 && voiceRatio > .55 && (snr === null || snr >= 8);
  let state = 'uncertain';
  if (clipRatio > .01) state = 'clipping';
  else if (db < -60) state = 'no-signal';
  else if (noiseDb !== null && snr < 6) state = 'noise';
  else if (speechLike) state = 'speech-like';
  else if (db < -45) state = 'weak';
  return { db, peak, clipRatio, voiceRatio, snr, speechLike, state };
}
export function assessTurn(frames) {
  if (frames.length < 3) return { allow: false, reason: 'Too little audio to assess' };
  const voiced = frames.filter(f => f.speechLike);
  if (frames.filter(f => f.clipRatio > .01).length / frames.length > .15) return { allow: false, reason: 'Audio is clipping' };
  if (voiced.length < 3 || voiced.length / frames.length < .12) return { allow: false, reason: 'Speech is too weak or masked by noise' };
  return { allow: true, reason: 'Signal passed local checks; intelligibility is not guaranteed' };
}
export class AudioMonitor {
  constructor(onFrame) { this.onFrame = onFrame; this.frames = []; this.noiseDb = null; this.calibration = null; this.context = null; }
  async start(stream, synthetic = false) {
    const Context = globalThis.AudioContext || globalThis.webkitAudioContext;
    if (!Context) throw new Error('Audio diagnostics require Web Audio support.');
    this.context = new Context(); await this.context.resume();
    this.analyser = this.context.createAnalyser(); this.analyser.fftSize = 2048; this.analyser.smoothingTimeConstant = 0;
    if (synthetic) {
      this.source = this.context.createOscillator(); this.source.frequency.value = 440;
      this.gain = this.context.createGain(); this.gain.gain.value = .12;
      this.source.connect(this.gain); this.gain.connect(this.analyser); this.source.start();
    } else { this.source = this.context.createMediaStreamSource(stream); this.source.connect(this.analyser); }
    // A silent sink keeps the analysis graph running, without microphone feedback.
    this.sink = this.context.createGain(); this.sink.gain.value = 0; this.analyser.connect(this.sink); this.sink.connect(this.context.destination);
    const samples = new Float32Array(this.analyser.fftSize), spectrum = new Float32Array(this.analyser.frequencyBinCount);
    this.timer = setInterval(() => {
      this.analyser.getFloatTimeDomainData(samples); this.analyser.getFloatFrequencyData(spectrum);
      const frame = { ...analyseFrame(samples, spectrum, this.context.sampleRate, this.analyser.fftSize, this.noiseDb), time: performance.now(), synthetic };
      this.frames.push(frame); if (this.frames.length > 1200) this.frames.shift();
      if (this.calibration) { this.calibration.values.push(10 ** (frame.db / 10)); if (frame.time >= this.calibration.until) { this.noiseDb = 10 * Math.log10(Math.max(1e-12, this.calibration.values.reduce((a,b) => a+b, 0) / this.calibration.values.length)); this.calibration = null; } }
      this.onFrame(frame, this);
    }, 50);
  }
  calibrate() { this.noiseDb = null; this.calibration = { until: performance.now() + 2000, values: [] }; }
  assess(start, end = performance.now()) { return assessTurn(this.frames.filter(f => f.time >= start && f.time <= end)); }
  assessLive(start,end=performance.now()){return assessLiveTurn(this.frames.filter(f=>f.time>=start&&f.time<=end));}
  stop() { clearInterval(this.timer); if (this.source?.stop) { try { this.source.stop(); } catch {} } this.source?.disconnect(); this.gain?.disconnect(); this.analyser?.disconnect(); this.sink?.disconnect(); if (this.context) void this.context.close().catch(() => {}); this.frames = []; this.context = null; this.noiseDb = null; this.calibration = null; }
}

// Local energy is not recognition confidence. Keep hard rejection for absent input,
// severe clipping or a measured noise floor; warn on uncertain but audible input.
export function assessLiveTurn(frames) {
  if(frames.length<3)return {allow:false,code:'missing_measurements',reason:'Too little local audio measured; retry after capture starts'};
  if(frames.filter(f=>f.clipRatio>.01).length/frames.length>.15)return {allow:false,code:'clipping',reason:'Audio is clipping'};
  if(!frames.some(f=>f.db>-60))return {allow:false,code:'no_signal',reason:'No measurable signal; silence or inaudible speech'};
  if(frames.every(f=>f.snr!==null&&f.snr<6))return {allow:false,code:'noise',reason:'Input is masked by the calibrated noise floor'};
  const strict=assessTurn(frames);
  return {...strict,allow:true,code:strict.allow?'passed':'uncertain',warning:!strict.allow,reason:strict.allow?strict.reason:'Audible input, uncertain energy pattern; recognition may be inaccurate'};
}
