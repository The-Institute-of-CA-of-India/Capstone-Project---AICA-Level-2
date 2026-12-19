import { test } from 'node:test';
import assert from 'node:assert/strict';
import { analyseFrame, assessTurn, captureConstraints } from '../public/audio.js';
function wave(amplitude, hz = 440) { return Float32Array.from({length: 2048}, (_, i) => amplitude * Math.sin(2 * Math.PI * hz * i / 48000)); }
function spectrum(hz = 440) { const s = new Float32Array(1024).fill(-120); s[Math.round(hz * 2048 / 48000)] = -20; return s; }
test('no signal remains ambiguous instead of claiming acoustic silence or speech', () => {
  const f = analyseFrame(wave(0), spectrum(), 48000, 2048); assert.equal(f.state, 'no-signal'); assert.equal(f.speechLike, false); assert.equal(assessTurn(Array(20).fill(f)).allow, false);
});
test('weak distant input, calibrated masking noise and clipping are withheld', () => {
  for (const f of [analyseFrame(wave(.001), spectrum(), 48000, 2048), analyseFrame(wave(.05), spectrum(), 48000, 2048, -28), analyseFrame(new Float32Array(2048).fill(1), spectrum(), 48000, 2048)]) assert.equal(assessTurn(Array(20).fill(f)).allow, false);
});
test('adequate voice-band energy passes heuristic; a tone is not proof of speech', () => {
  const f = analyseFrame(wave(.12), spectrum(), 48000, 2048, -60); assert.equal(f.speechLike, true); assert.equal(assessTurn(Array(20).fill(f)).allow, true); assert.match(assessTurn(Array(20).fill(f)).reason, /not guaranteed/);
});
test('out-of-band noise and insufficient measurements do not trigger translation', () => {
  const f = analyseFrame(wave(.12, 7000), spectrum(7000), 48000, 2048); assert.equal(f.speechLike, false); assert.equal(assessTurn([f]).allow, false);
});
test('constraints select exact device, request mono and omit unsupported processing', () => {
  const c = captureConstraints('usb1', {echoCancellation:false,noiseSuppression:true,autoGainControl:true}, {echoCancellation:true,noiseSuppression:false,autoGainControl:true});
  assert.deepEqual(c.audio.deviceId, {exact:'usb1'}); assert.deepEqual(c.audio.echoCancellation, {ideal:false}); assert.ok(!('noiseSuppression' in c.audio)); assert.equal(c.video,false);
});
