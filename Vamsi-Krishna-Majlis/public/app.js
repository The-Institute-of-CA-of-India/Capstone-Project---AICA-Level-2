import {recognisedEnglishText} from './source-display.js';
import {TranslationWebRTC} from './translation-webrtc.js';
import {LiveDiagnostics} from './live-diagnostics.js';
import {TurnBuffer} from './turn-buffer.js';
import {jsonEvents} from './event-stream.js';
import { MeetingTranscript, transcriptText, meetingDate, sections, sectionNames, localDraft, minutesText, rtfDocument, validateDraft } from './meeting.js';
import { AudioMonitor, captureConstraints, processingKeys } from './audio.js';
const $ = id => document.getElementById(id);
const diagnostics=new LiveDiagnostics();
const sourceMirrors=new Map(),sourceTextCache=new WeakMap();
let stopping=false,drainTimer,finishDrain,drainDecision;
let running = false, generation = 0, peer, channel, stream, timer, demoTimer, expiryTimer, watchdog, startedAt;
let dedicated=null,currentSourceCaption=null,translationAvailable=false;
let currentCaption = null, liveAvailable = false, wakeLock, negotiating;
let monitor, testStream, testRunning = false, testGeneration = 0, testLimit;
const transcript = new MeetingTranscript();
let clearSpeechState=()=>{};
let currentMetadata={}, captionRequests=new Set(), draftRequest, draftVersion=0, sessionExpiry, sessionPoll, drafting=false;
const exportURLs=new Set();
const testPage = location.pathname === '/microphone-test';
const supported = navigator.mediaDevices?.getSupportedConstraints?.() || {};
const processingNames = { echoCancellation: 'Echo cancellation', noiseSuppression: 'Noise suppression', autoGainControl: 'Automatic gain control' };
for (const key of processingKeys) {
  const label = document.createElement('label'), input = document.createElement('input'); input.type = 'checkbox'; input.id = key; input.checked = !!supported[key]; input.disabled = !supported[key];
  label.append(input, `${processingNames[key]}${supported[key] ? '' : ' · not exposed by browser'}`); $('processing-options').append(label);
}
function audioConstraints() { return captureConstraints($('microphone').value, Object.fromEntries(processingKeys.map(key => [key, $(key).checked])), supported); }
async function refreshDevices() {
  if (!navigator.mediaDevices?.enumerateDevices) return;
  const selected = $('microphone').value, devices = await navigator.mediaDevices.enumerateDevices();
  $('microphone').replaceChildren(new Option('System default', ''));
  for (const device of devices.filter(d => d.kind === 'audioinput')) if (device.deviceId) $('microphone').add(new Option(device.label || `Microphone ${$('microphone').length}`, device.deviceId));
  if ([...$('microphone').options].some(o => o.value === selected)) $('microphone').value = selected;
}
function showFrame(frame, source) {
  if(running)diagnostics.frame(frame);
  const labels = { 'no-signal': 'No detectable signal · silence or inaudible speech', noise: 'Noise-dominated or silence at measured floor', weak: 'Weak input · move microphone closer', uncertain: 'Uncertain audio · intelligibility unknown', clipping: 'Clipping · lower hardware gain', 'speech-like': 'Speech-like energy · not recognition confidence' };
  $('input-level').value = Math.max(-80, frame.db); $('audio-level').textContent = `${frame.db.toFixed(1)} dBFS`; $('audio-quality').dataset.state = frame.state;
  const label = frame.synthetic ? 'Synthetic signal · not human speech' : labels[frame.state];
  if ($('audio-quality').textContent !== label) $('audio-quality').textContent = label;
  $('audio-detail').textContent = `Peak ${frame.peak.toFixed(2)} · clipped samples ${(frame.clipRatio * 100).toFixed(1)}% · ${source.calibration ? 'Measuring noise: stay silent…' : source.noiseDb === null ? 'Noise floor not calibrated' : `Room floor ${source.noiseDb.toFixed(1)} dBFS · signal above floor ${frame.snr?.toFixed(1) ?? '…'} dB`}`;
}
function resetDiagnostics() { $('input-level').value = -80; $('audio-level').textContent = 'Off'; $('audio-quality').textContent = 'Quality not assessed'; $('audio-quality').dataset.state = ''; $('audio-detail').textContent = 'No audio capture or analysis is running.'; $('calibrate').disabled = true; $('applied-settings').textContent = 'Applied settings appear after capture starts.'; }
function showApplied(track) {
  const settings = track.getSettings?.() || {};
  $('applied-settings').textContent = processingKeys.map(key => `${processingNames[key]}: ${typeof settings[key] === 'boolean' ? settings[key] ? 'on' : 'off' : 'not reported'}`).join(' · ');
}
$('refresh-devices').addEventListener('click', () => void refreshDevices().catch(() => notify('Unable to list audio inputs.')));
navigator.mediaDevices?.addEventListener?.('devicechange', () => void refreshDevices().catch(() => {}));
$('calibrate').addEventListener('click', () => { monitor?.calibrate(); $('audio-quality').textContent = 'Measuring room noise · stay silent for two seconds'; });
const demo = ['Good morning. Let’s start with the quarterly results.', 'Revenue increased by 12 percent compared with last year.', 'The operating margin is 18.5 percent, an improvement of 150 basis points.', 'We’re discussing 2.4 million Kuwaiti dinars, not US dollars.', 'The EBITDA forecast remains unchanged for the next quarter.', 'Let’s review the cash flow before making a final decision.', 'We decided to postpone the capital expenditure vote.', 'Action: Sara will prepare the cash flow report by Thursday.', 'The supplier proposal remains unresolved.', 'We will discuss again after the revised forecast is available.'];
async function api(path, data, signal) {
  const response = await fetch(path, { method: data === undefined ? 'GET' : 'POST', headers: data === undefined ? {} : { 'Content-Type': 'application/json' }, body: data === undefined ? undefined : JSON.stringify(data), signal });
  const result = await response.json();
  if (!response.ok) { if (response.status === 401 && path !== '/api/login') void signOut(false); throw new Error(result.error || 'The request failed.'); }
  return result;
}
function notify(message = '') { $('message').textContent = message; $('message').hidden = !message; }
function caption(text, final = false, metadata = {}) {
  currentMetadata=metadata;
  if (!currentCaption?.isConnected) { currentCaption = document.createElement('p'); currentCaption.className = 'partial'; $('captions').append(currentCaption); }
  const nearBottom=$('caption-stage').scrollHeight-$('caption-stage').scrollTop-$('caption-stage').clientHeight<90;
  if(currentCaption!==$('captions').lastElementChild)$('captions').append(currentCaption);
  currentCaption.textContent = text.slice(0, 6000);
  currentCaption.setAttribute('aria-label',final?'Caption':'Tentative live caption — verify figures');
  $('empty-state').hidden = true; $('captions').hidden = false;
  while ($('captions').children.length > 8) $('captions').firstElementChild.remove();
  if (final) {
    currentCaption.classList.remove('partial');if(metadata.incomplete){currentCaption.classList.add('incomplete');currentCaption.setAttribute('aria-label','Incomplete caption — verify before use');}
    remember(text.slice(0,6000),metadata);
    currentCaption = null; currentMetadata={};
  }
  updateTranscriptControls();
  if(nearBottom)$('caption-stage').scrollTop = $('caption-stage').scrollHeight;
}
function clearCaptions() { currentCaption = null;currentSourceCaption=null;$('original-captions').replaceChildren();sourceMirrors.clear(); $('captions').replaceChildren(); $('captions').hidden = true; $('empty-state').hidden = false; }
function syncSourcePresentation(){
  const streaming=$('workflow').value==='streaming'&&$('mode').value==='live';
  const showOriginal=streaming&&$('show-original').checked;
  $('original-toggle').hidden=!streaming;$('original-speech').hidden=!showOriginal;
  const originals=[...$('original-captions').children],captions=$('captions');
  const nearBottom=$('caption-stage').scrollHeight-$('caption-stage').scrollTop-$('caption-stage').clientHeight<90;
  for(const [original,entry] of sourceMirrors)if(!originals.includes(original)||showOriginal||!streaming){entry.node.remove();sourceMirrors.delete(original);}
  if(streaming&&!showOriginal)for(const original of originals){
    const input=original.textContent,cached=sourceTextCache.get(original);
    const text=cached?.input===input?cached.text:recognisedEnglishText(input);
    if(cached?.input!==input)sourceTextCache.set(original,{input,text});
    let entry=sourceMirrors.get(original);
    if(!text){entry?.node.remove();sourceMirrors.delete(original);continue;}
    if(!entry){entry={node:document.createElement('p'),text:null};entry.node.setAttribute('aria-label','Original recognised text — not a translation');sourceMirrors.set(original,entry);}
    // Append only newly received English, never resurrect an old pruned source card.
    if(entry.text!==text){entry.node.textContent=text;entry.text=text;captions.append(entry.node);}
    const className=`recognised-source ${original.className}`;if(entry.node.className!==className)entry.node.className=className;
  }
  while(captions.children.length>8)captions.firstElementChild.remove();
  const hasSource=[...sourceMirrors.values()].some(entry=>entry.node.isConnected);
  captions.hidden=!captions.children.length;$('empty-state').hidden=!!captions.children.length;
  if(streaming&&((showOriginal&&originals.some(node=>node.textContent))||hasSource))diagnostics.sourceVisible();
  if(nearBottom&&hasSource)$('caption-stage').scrollTop=$('caption-stage').scrollHeight;
  scheduleCaptionFit();
}
$('show-original').checked=false;
$('show-original').addEventListener('change',()=>{syncSourcePresentation();renderLiveDiagnostics();});
window.addEventListener('pageshow',()=>{$('show-original').checked=false;syncSourcePresentation();});
function updateMode() {
  const streaming=$('workflow').value==='streaming';$('empty-caption-help').textContent=streaming?'Live English captions and recognised English appear here.':'Start a session and stay with the conversation.';$('streaming-help').hidden=!streaming;syncSourcePresentation();$('profile').disabled=running||streaming;$('sensitivity').disabled=running||streaming;
  const live = $('mode').value === 'live';$('app-view').classList.toggle('streaming-mode',live&&streaming);
  $('consent-wrap').hidden = !live; $('provider-note').hidden = !live;
  $('mode-label').textContent = live ? 'LIVE · ARABIC + ENGLISH → ENGLISH' : 'DEMONSTRATION';
  $('mode-help').textContent = live ? 'Uses your microphone and a paid speech service. Only start in an authorised meeting.' : 'Explore a sample Gulf business conversation. No audio is captured.';
  $('transport-note').textContent = live ? 'Up to 30 minutes per session.' : 'No microphone needed in demo mode.';scheduleCaptionFit();
}
function controls(active, status) {
  $('audio-settings').disabled = active; $('microphone-selection').disabled=active;
  $('start').disabled = active; $('stop').disabled = !active; $('mode').disabled = active; $('workflow').disabled=active; $('retention').disabled=active||transcript.entries.length>0; $('notes-consent').disabled=active; $('profile').disabled = active||$('workflow').value==='streaming'; $('consent').disabled = active; $('status').textContent = status;
}
async function stop(message = 'Stopped · text kept temporarily', contactServer = true) {
  stopping=false;drainDecision=null;clearTimeout(drainTimer);finishDrain?.();finishDrain=null;diagnostics.setConnection('Off');$('source-preview').textContent='';renderLiveDiagnostics();
  const wasLive = $('mode').value === 'live' && running;
  running = false; generation++;clearSpeechState();clearSpeechState=()=>{}; for(const request of captionRequests)request.abort();captionRequests.clear(); negotiating?.abort(); negotiating = null;
  clearInterval(timer); clearTimeout(demoTimer); clearTimeout(expiryTimer); clearTimeout(watchdog);
  stream?.getTracks().forEach(track => track.stop()); stream = null;
  if (!testRunning) { monitor?.stop(); monitor = null; resetDiagnostics(); }
  dedicated?.abort();dedicated=null;
  if(currentSourceCaption){remember(currentSourceCaption.textContent,{origin:'source',at:currentSourceCaption.dataset.at,incomplete:true});currentSourceCaption.className='incomplete';currentSourceCaption=null;}
  syncSourcePresentation();
  if (channel) { channel.onclose = null; channel.onerror = null; channel.close(); channel = null; }
  if (peer) { peer.onconnectionstatechange = null; peer.close(); peer = null; }
  // UI and media cleanup happen synchronously, even if network or wake-lock cleanup stalls.
  if(currentCaption){const text=currentCaption.textContent;if(text)remember(text,{...currentMetadata,incomplete:true});currentCaption.classList.remove('partial');currentCaption.classList.add('incomplete');currentCaption.setAttribute('aria-label','Interrupted incomplete caption — verify before use');currentCaption=null;currentMetadata={};}
  controls(false, message);updateTranscriptControls(); $('status-dot').className = 'dot';
  $('capture-label').textContent = '○ Microphone off'; $('capture-label').parentElement.classList.remove('capturing');
  const lock = wakeLock; wakeLock = null; if (lock) void lock.release().catch(() => {});
  if (wasLive && contactServer) {
    $('start').disabled = true;
    try { const result = await api('/api/stop', {}, AbortSignal.timeout(10000)); if (result.terminationMethod!=='browser_webrtc'&&result.providerTerminationConfirmed===false) notify('Microphone is off. Provider session termination was not confirmed; check account usage before restarting.'); }
    catch { notify('Microphone is off. The server could not confirm provider session cleanup.'); }
    finally { if (!running) $('start').disabled = false; }
  }
}
async function stopWithDrain(){
  if(stopping)return;
  if(!running||$('mode').value!=='live'||!stream||(!dedicated?.ready&&channel?.readyState!=='open'))return stop();
  if(dedicated){
    stopping=true;const token=generation;$('stop').disabled=true;
    $('capture-label').textContent='○ Microphone off';$('capture-label').parentElement.classList.remove('capturing');
    $('status').textContent='Finishing captions · microphone off';diagnostics.setConnection('Finishing');renderLiveDiagnostics();
    const result=await dedicated.finish({timeoutMs:4000});if(token===generation){await stop('Stopped · WebRTC closed');if(!result.complete)notify('Microphone off and WebRTC closed. The last captions may be incomplete; review before use.');}return;
  }
  stopping=true;const token=generation;drainDecision=monitor?.assessLive(performance.now()-1500);
  // Stop capture immediately; keep only already-sent text work alive for up to four seconds.
  stream?.getTracks().forEach(track=>track.stop());stream=null;monitor?.stop();monitor=null;resetDiagnostics();
  $('capture-label').textContent='○ Microphone off';$('capture-label').parentElement.classList.remove('capturing');
  $('status').textContent='Finishing captions · microphone off';$('stop').disabled=true;diagnostics.setConnection('Finishing');renderLiveDiagnostics();
  await new Promise(resolve=>{finishDrain=resolve;drainTimer=setTimeout(resolve,4000);});
  if(token===generation)await stop();
}
function showSource(text){if($('show-source').checked)$('source-preview').textContent=String(text).slice(-600);}
function renderLiveDiagnostics(){
  const d=diagnostics.snapshot(),seconds=n=>n===null?'Not measured':`${(n/1000).toFixed(2)} s`;
  $('diagnostic-connection').textContent=d.connection;
  $('diagnostic-audio').textContent=d.audioActiveAgoMs===null?'No measured activity':d.audioActiveAgoMs<1500?'Audio arriving':'No recent activity';
  $('streaming-timing-note').hidden=$('workflow').value!=='streaming';
  $('diagnostic-counts').textContent=`Speech starts ${d.speechStarts} · source fragments ${d.sourceFragments} · output fragments ${d.translationFragments} · completed captions ${d.completed} · errors ${d.errors} · reconnect attempts ${d.reconnects}`;
  $('diagnostic-latency').textContent=$('workflow').value==='streaming'?`From Start: capture ${seconds(d.captureMs)} · connection ${seconds(d.connectedMs)} · first source fragment ${seconds(d.firstSourceFragmentMs)} / visible ${seconds(d.firstSourceVisibleMs)} · first English fragment ${seconds(d.firstTranslationFragmentMs)} / visible ${seconds(d.firstVisibleMs)}. No turn-aligned latency median/p95 is available for this continuous stream.`:`First caption median ${seconds(d.firstCaptionMedianMs)} · p95 ${seconds(d.firstCaptionP95Ms)} · completion median ${seconds(d.completionMedianMs)} · p95 ${seconds(d.completionP95Ms)} · ${d.samples} samples (p95 requires 20). Capture ready ${seconds(d.captureMs)} · connected ${seconds(d.connectedMs)} · first speech ${seconds(d.firstSpeechMs)} · first received fragment ${seconds(d.firstFragmentMs)} after Start.`;
  $('diagnostic-withheld').textContent=Object.entries(d.rejected).map(([key,count])=>`${key.replaceAll('_',' ')}: ${count}`).join(' · ')||'No rejected or uncertain events measured';
}
$('show-source').addEventListener('change',()=>{if(!$('show-source').checked)$('source-preview').textContent='';});
function tick() { renderLiveDiagnostics();const seconds = Math.floor((Date.now() - startedAt) / 1000); $('timer').textContent = `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`; }
function beginDemo(token) {
  let line = 0, word = 0;
  function advance() {
    if (!running || token !== generation) return;
    const words = demo[line].split(' '); word++; caption(words.slice(0, word).join(' '), word === words.length,{origin:'demo'});
    if (word === words.length) { line = (line + 1) % demo.length; word = 0; demoTimer = setTimeout(advance, 1600); } else demoTimer = setTimeout(advance, 155);
  }
  advance();
}
async function beginLive(token) {
  if($('workflow').value==='streaming'&&!translationAvailable)throw new Error('Live translation requires API configuration.');
  if (!liveAvailable) throw new Error('Live translation requires API configuration. Try the demonstration or local microphone test.');
  if ($('retention').value==='notes'&&!$('notes-consent').checked) throw new Error('Confirm authorisation to retain participants’ speech in Meeting Notes before starting.');
  if (!$('consent').checked) throw new Error('Confirm you have meeting authorisation before starting the microphone.');
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection) throw new Error('Live mode requires HTTPS and a browser supporting microphone access and WebRTC.');
  const acquired = await navigator.mediaDevices.getUserMedia(audioConstraints());
  if (!running || token !== generation) { acquired.getTracks().forEach(track => track.stop()); return; }
  diagnostics.captured();stream = acquired; $('capture-label').textContent = '● Microphone active'; $('capture-label').parentElement.classList.add('capturing');
  diagnostics.setConnection('Connecting');$('status-dot').className = 'dot live'; $('status').textContent = 'Connecting';renderLiveDiagnostics();
  showApplied(stream.getAudioTracks()[0]); void refreshDevices().catch(() => {});
  const activeMonitor = new AudioMonitor(showFrame); monitor = activeMonitor; await activeMonitor.start(stream);
  if (!running || token !== generation) { activeMonitor.stop(); return; }
  $('calibrate').disabled = false;
  stream.getAudioTracks()[0].onended = () => { if (running) void stop('Microphone disconnected'); };
  if($('workflow').value==='streaming'){await beginDedicated(token);return;}
  peer = new RTCPeerConnection(); for (const track of stream.getTracks()) peer.addTrack(track, stream);
  channel = peer.createDataChannel('oai-events');
  const workflow=$('workflow').value, queue=new TurnBuffer();let processing=false;const eventIds=new Set(),committedIds=new Set();
  const queueTimer=setInterval(()=>{const expired=queue.expireOrphans();for(let i=0;i<expired;i++)diagnostics.reject('unreferenced');void drainTranscriptions();if(running&&token===generation&&speechAwaitingSince!==null&&performance.now()-speechAwaitingSince>8000){notify('Speech was detected but no English caption has arrived. Open Advanced Settings → Live diagnostics to check the stage.');speechAwaitingSince=null;}if(!audioWarningShown&&performance.now()-diagnostics.started>10000&&diagnostics.fragments===0&&diagnostics.activity!==null&&performance.now()-diagnostics.activity<1500){audioWarningShown=true;notify('Audio activity is visible locally, but no caption fragments have arrived. Check speech-start and source/output counts in Live diagnostics.');}},500);let speechAwaitingSince=null,audioWarningShown=false;
  async function drainTranscriptions(){
    if(processing)return;processing=true;
    try{while(running&&token===generation){
      const turn=queue.take();if(!turn)break;
      if(turn.failed){diagnostics.reject(turn.timedOut?'source_timeout':'source_failed');notify(turn.timedOut?'A source transcript timed out; later turns can continue.':'Speech recognition failed for a turn. Check microphone quality and diagnostics.');caption('[Unclear speech — transcription unavailable]',true);continue;}
      if(!turn.source?.trim())continue;
      if(!turn.decision?.allow){diagnostics.reject(turn.decision?.code||'missing_measurements');caption('[Unclear audio — translation withheld]',true);continue;}
      if(turn.decision.warning){diagnostics.reject('uncertain');notify('Audible source speech has uncertain local quality; verify captions and financial figures.');}
      let text=turn.source;showSource(turn.source);
      if(/\p{Script=Arabic}/u.test(turn.source)){
        const controller=new AbortController();captionRequests.add(controller);$('status').textContent='Translating';
        try{
          const response=await fetch('/api/translate/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source:turn.source,authorised:true}),signal:AbortSignal.any([controller.signal,AbortSignal.timeout(16000)])});
          if(response.status===401){void signOut(false);throw new Error('Please sign in again.');}
          if(!response.ok||!response.body)throw new Error('Arabic translation request failed.');
          let partial='',complete=false;
          for await(const event of jsonEvents(response.body)){
            if(!running||token!==generation)return;
            if(event.type==='delta'&&typeof event.delta==='string'){partial+=event.delta;diagnostics.fragment(turn.id);diagnostics.visible(turn.id);caption(partial,false,{source:turn.source,at:turn.at});speechAwaitingSince=null;}
            if(event.type==='done'&&typeof event.text==='string'){text=event.text;complete=true;}
            if(event.type==='error')throw new Error('Arabic translation is unavailable or timed out.');
          }
          if(!complete)throw new Error('Arabic translation ended without a complete result.');
        }catch(error){if(!running||token!==generation)return;diagnostics.error('provider_error');text='[Unclear — translation unavailable]';notify(error.message);}
        finally{captionRequests.delete(controller);}
      }
      if(running&&token===generation){diagnostics.visible(turn.id);caption(text,true,{source:turn.source,at:turn.at});diagnostics.complete(turn.id);speechAwaitingSince=null;$('status').textContent=stopping?'Finishing captions · microphone off':'Listening';renderLiveDiagnostics();}
    }}finally{processing=false;}
  }
  let text = '', responseId = null, responding = false, approvedResponse = false, turnStart = null, lastDecision = null,activeTurn=null;const pendingTurns=[];
  clearSpeechState=()=>{clearInterval(queueTimer);queue.clear();text='';responseId=null;pendingTurns.length=0;approvedResponse=false;};
  // Serialize turns: auto-response VAD can drop a turn if speech ends while a response is active.
  function flushTurn() {
    if (workflow!=='interpreter' || !pendingTurns.length || responding || !running || token !== generation || channel?.readyState !== 'open') return;
    activeTurn=pendingTurns.shift();responding=true;approvedResponse=true;$('status').textContent=stopping?'Finishing captions · microphone off':'Translating';
    channel.send(JSON.stringify({ type: 'response.create', response: { ...(activeTurn?.providerId?{conversation:'none',input:[{type:'item_reference',id:activeTurn.providerId}]}:{}), instructions: 'Translate only this speech turn into English subtitles. Do not repeat previous speech. Preserve all amounts, negations and spoken English. Never infer words from noise, silence, prior context or inaudible speech; output [unclear] for any uncertain passage.' } }));
  }
  channel.onmessage = event => {
    if (!running || token !== generation) return;
    let data; try { data = JSON.parse(event.data); } catch { return; }
    if(typeof data.event_id==='string'){if(eventIds.has(data.event_id)){diagnostics.reject('duplicate');return;}if(eventIds.size>=100000){notify('Session event limit reached.');void stop('Session complete');return;}eventIds.add(data.event_id);}
    if (data.type === 'input_audio_buffer.speech_started') { turnStart = performance.now() - 500; lastDecision = null;diagnostics.speechStart(data.item_id||'unreferenced');speechAwaitingSince=performance.now();if(!stopping)$('status').textContent='Speech detected'; }
    if (data.type === 'input_audio_buffer.speech_stopped') { lastDecision = monitor?.assessLive(turnStart ?? performance.now() - 1500); turnStart = null; }
    if (data.type === 'input_audio_buffer.committed') {
      if(typeof data.item_id==='string'){if(committedIds.has(data.item_id)){diagnostics.reject('duplicate');return;}committedIds.add(data.item_id);}
      const decision = lastDecision || monitor?.assessLive(turnStart ?? performance.now() - 1500) || (stopping?drainDecision:null); lastDecision = null; turnStart = null;
      if(workflow==='bilingual'){
        if(typeof data.item_id!=='string')return;
        try{queue.commit(data.item_id,{at:new Date().toISOString(),decision});diagnostics.ensure(data.item_id);}catch(error){diagnostics.reject('overflow');notify(error.message);void stop('Recognition backlog');return;}
        void drainTranscriptions();return;
      }
      if (!decision?.allow) {
        diagnostics.reject(decision?.code||'missing_measurements');renderLiveDiagnostics();
        // Delete unusable input from the provider conversation rather than letting context invent speech.
        if (data.item_id && channel?.readyState === 'open') channel.send(JSON.stringify({ type: 'conversation.item.delete', item_id: data.item_id }));
        notify(`Translation withheld: ${decision?.reason || 'audio quality could not be assessed'}. Silence and inaudible speech cannot always be separated. Move the microphone closer or measure room noise.`);
        return;
      }
      if(decision.warning){diagnostics.reject('uncertain');notify('Audible speech has uncertain local quality. Captions may be inaccurate; verify financial figures.');}
      if(pendingTurns.length>=50){diagnostics.reject('overflow');void stop('Recognition backlog');return;}
      const id=data.item_id||`local-${performance.now()}`;diagnostics.ensure(id);pendingTurns.push({id,providerId:data.item_id});flushTurn();
    }
    if(workflow==='bilingual'&&['conversation.item.input_audio_transcription.completed','conversation.item.input_audio_transcription.failed'].includes(data.type)){
      if(typeof data.item_id!=='string')return;
      try{if(queue.result(data.item_id,typeof data.transcript==='string'?data.transcript.slice(0,6000):'',data.type.endsWith('.failed'))){if(typeof data.transcript==='string'&&data.transcript)diagnostics.fragment(data.item_id,'source');showSource(data.transcript||'');void drainTranscriptions();}}catch(error){diagnostics.reject('overflow');notify(error.message);void stop('Recognition backlog');}return;
    }
    if(workflow==='bilingual'&&data.type==='conversation.item.input_audio_transcription.delta'){diagnostics.fragment(data.item_id,'source');showSource(data.delta||'');if(!stopping)$('status').textContent='Translating';return;}
    if(workflow==='bilingual'&&data.type!=='error')return;
    if (data.type === 'response.created') responding = true;
    if (data.type === 'error') { diagnostics.error();diagnostics.setConnection('Error');notify('The speech service reported an error. Check model access, billing and diagnostics; no provider message is retained.'); void stop('Speech service error'); return; }
    if (approvedResponse && (data.type === 'response.output_text.delta' || data.type === 'response.text.delta')) {
      if (responseId && data.response_id !== responseId) { if (text) caption(text, true); text = ''; }
      responseId = data.response_id;diagnostics.fragment(activeTurn?.id);diagnostics.visible(activeTurn?.id);speechAwaitingSince=null;text = (text + (data.delta || '')).slice(0, 6000);caption(text);renderLiveDiagnostics();
    }
    if (approvedResponse && (data.type === 'response.output_text.done' || data.type === 'response.text.done')) { caption(data.text || text, true); text = ''; responseId = null; }
    if (data.type === 'response.done') {
      if(activeTurn)diagnostics.complete(activeTurn.id);activeTurn=null;
      responding = false; approvedResponse = false; if (text) { caption(text, true); text = ''; responseId = null; }
      if (data.response?.status === 'failed') { notify('Translation failed. Stop and restart to try again.'); void stop('Translation failed'); } else {flushTurn();if(!responding&&!stopping)$('status').textContent='Listening';renderLiveDiagnostics();}
    }
  };
  channel.onopen = () => { if (running && token === generation) { clearTimeout(watchdog); diagnostics.setConnection('Listening');$('status').textContent = 'Listening';renderLiveDiagnostics();flushTurn(); } };
  channel.onclose = () => { if (running) void stop('Connection closed · microphone off'); };
  channel.onerror = () => { if (running){diagnostics.error('network');void stop('Error · microphone off');} };
  peer.onconnectionstatechange = () => { if (running && peer && ['failed', 'disconnected', 'closed'].includes(peer.connectionState)){diagnostics.error('network');void stop('Connection lost · microphone off');} };
  const localPeer = peer; const offer = await localPeer.createOffer(); await localPeer.setLocalDescription(offer);
  if (!running || token !== generation) return;
  negotiating = new AbortController();
  const result = await api('/api/call', { sdp: offer.sdp, profile: $('profile').value, authorised: true, enhancement: $('enhancement').value, sensitivity: $('sensitivity').value, workflow: $('workflow').value }, AbortSignal.any([negotiating.signal, AbortSignal.timeout(25000)]));
  if (!running || token !== generation) return;
  await localPeer.setRemoteDescription({ type: 'answer', sdp: result.sdp });
  watchdog = setTimeout(() => { if (running && localPeer.connectionState !== 'connected') { diagnostics.error('timeout');notify('Connection timed out. Check your network and restart.'); void stop('Connection timed out'); } }, 20000);
  expiryTimer = setTimeout(() => { notify('The 30-minute session limit was reached. Start again when you are ready.'); void stop('Session complete'); }, 30 * 60_000);
  try { const lock = await navigator.wakeLock?.request('screen'); if (running && token === generation) wakeLock = lock; else void lock?.release(); } catch {}
}
function sourceCaption(text,final=false,metadata={}){
  if(!currentSourceCaption){currentSourceCaption=document.createElement('p');currentSourceCaption.dataset.at=new Date().toISOString();$('original-captions').append(currentSourceCaption);}
  currentSourceCaption.textContent=text;currentSourceCaption.className=final?(metadata.boundary==='interrupted'?'incomplete':''):'partial';
  while($('original-captions').children.length>8)$('original-captions').firstElementChild.remove();
  $('original-captions').scrollTop=$('original-captions').scrollHeight;
  syncSourcePresentation();
  if(final){remember(text,{origin:'source',at:currentSourceCaption.dataset.at,incomplete:metadata.boundary==='interrupted'});currentSourceCaption=null;updateTranscriptControls();}
}
async function beginDedicated(token){
  let missingSince=null,warned=false,captionAt=null;
  const local=new TranslationWebRTC({
    createSecret:signal=>api('/api/translation/session',{authorised:true,enhancement:$('enhancement').value},signal),
    stopAnalysis:()=>{monitor?.stop();monitor=null;stream=null;resetDiagnostics();},
    onCaption:(text,final,meta)=>{if(!running||token!==generation)return;diagnostics.visible('translation');missingSince=null;captionAt??=new Date().toISOString();caption(text,final,{at:captionAt,incomplete:meta.boundary==='interrupted'});if(final)captionAt=null;if(final)diagnostics.complete('translation');renderLiveDiagnostics();},
    onSource:(text,final,meta)=>{if(!running||token!==generation)return;if(missingSince===null)missingSince=performance.now();sourceCaption(text,final,meta);showSource(text);renderLiveDiagnostics();},
    onState:state=>{if(!running||token!==generation)return;diagnostics.setConnection(state==='Translating'?'Listening':state);$('status').textContent=stopping?'Finishing captions · microphone off':state;if(state==='Listening')diagnostics.ensure('translation');renderLiveDiagnostics();},
    onError:code=>{if(!running||token!==generation)return;if(code==='drain_timeout')return;diagnostics.error(['network','timeout'].includes(code)?code:'provider_error');notify('Streaming translation connection failed. Microphone stopped. Check model access and office network, then restart explicitly or choose Bilingual.');void stop('Error · microphone off');},
    onEvent:event=>{if(!running||token!==generation)return;if(event.type==='session.output_transcript.delta')diagnostics.fragment('translation');if(event.type==='session.input_transcript.delta')diagnostics.fragment('source','source');},
    onClosed:()=>{if(running&&token===generation&&!stopping)void stop('Translation session closed');}
  });dedicated=local;negotiating=new AbortController();
  const warningTimer=setInterval(()=>{if(!running||token!==generation)return;const now=performance.now();if(!warned&&((missingSince!==null&&now-missingSince>8000)||(now-diagnostics.started>10000&&diagnostics.fragments===0&&diagnostics.activity!==null&&now-diagnostics.activity<1500))){warned=true;notify('No translated English has arrived. Recognised English appears in the caption area where identifiable. For mixed source text, enable Show original speech under Advanced Settings. If Arabic remains untranslated, Stop and try Bilingual.');}},500);
  let checkingSession=false;const heartbeat=setInterval(async()=>{if(checkingSession||!running||token!==generation||!local.ready)return;checkingSession=true;try{const session=await api('/api/session');if(!running||token!==generation)return;if(!session.authenticated){void signOut(false);return;}if(!session.translationActive){notify('The server session ended. Microphone stopped; restart explicitly when ready.');void stop('Session ended');}}catch{if(!running||token!==generation)return;notify('Cannot verify the server session. Microphone stopped.');void stop('Connection lost');}finally{checkingSession=false;}},5000);
  clearSpeechState=()=>{clearInterval(warningTimer);clearInterval(heartbeat);};
  await local.connect(stream,{signal:AbortSignal.any([negotiating.signal,AbortSignal.timeout(25000)])});
  if(!running||token!==generation){local.abort();return;}negotiating=null;
  expiryTimer=setTimeout(()=>{notify('The 30-minute session limit was reached.');void stop('Session complete');},30*60_000);
  try{const lock=await navigator.wakeLock?.request('screen');if(running&&token===generation)wakeLock=lock;else void lock?.release();}catch{}
}
$('start').addEventListener('click', async () => {
  if (running) return;
  diagnostics.reset();renderLiveDiagnostics();notify(); currentCaption=null; currentMetadata={}; $('timer').textContent = '00:00'; if($('retention').value==='notes'&&$('mode').value!=='demo'&&!$('notes-consent').checked){notify('Confirm authorisation for Meeting Notes before capture.');return;}
  if($('retention').value==='notes'&&!transcript.entries.length)transcript.startedAt=new Date().toISOString();
  running = true; const token = ++generation; controls(true, 'Starting…'); startedAt = Date.now(); timer = setInterval(tick, 1000);
  try { if ($('mode').value === 'demo') { $('status').textContent = 'Demonstration · sample captions'; $('status-dot').className = 'dot demo'; $('capture-label').textContent = '○ Microphone off · sample text'; beginDemo(token); } else await beginLive(token); }
  catch (error) { if (token !== generation) return; await stop('Unable to start'); notify(error.name === 'NotAllowedError' ? 'Microphone permission was denied. Allow microphone access in your browser settings, then try again.' : error.message); }
});
$('stop').addEventListener('click', () => void stopWithDrain()); $('mode').addEventListener('change', updateMode);$('workflow').addEventListener('change',updateMode);
$('font-size').addEventListener('input', event => { document.documentElement.style.setProperty('--caption-size', `${event.target.value}px`); $('font-value').textContent = `${event.target.value} px`; });
window.MajlisTheme.sync();
$('theme').addEventListener('click', () => window.MajlisTheme.toggle());
async function showApp() {
  const session = await api('/api/session');
  clearTimeout(sessionExpiry);
  if(session.authenticated&&session.expiresAt)sessionExpiry=setTimeout(()=>void signOut(false),Math.max(0,session.expiresAt-Date.now()));
  if (!session.authenticated) { wipeMeeting(); $('login-view').hidden = false; $('app-view').hidden = true; return; }
  $('meeting-notes').hidden=testPage;
  $('mic-navigation').hidden = !testPage;
  $('mic-test').hidden = !testPage; $('translation-panel').hidden = testPage;
  if (testPage) $('mic-test').append(document.querySelector('.audio-diagnostics'));
  else $('advanced-panel').insertBefore(document.querySelector('.audio-diagnostics'),$('advanced-close'));
  $('app-view').classList.toggle('microphone-page',testPage);
  syncTestControls();
  $('session-controls').open=testPage||controlMedia.matches;
  scheduleCaptionFit();
  translationAvailable=!!session.translationAvailable;liveAvailable = session.liveAvailable||translationAvailable;
  const streamingOption=$('workflow').querySelector('[value=streaming]');streamingOption.disabled=!translationAvailable;
  for(const value of ['bilingual','interpreter'])$('workflow').querySelector(`[value=${value}]`).disabled=!session.liveAvailable;
  if($('workflow').selectedOptions[0].disabled&&translationAvailable)$('workflow').value='streaming';
  const option = $('mode').querySelector('[value=live]'); option.disabled = !liveAvailable; option.textContent = liveAvailable ? 'Live microphone · Paid API' : 'Live translation requires API configuration';
  $('api-config-note').hidden = liveAvailable;
  const aiOption=$('notes-engine').querySelector('[value=ai]');aiOption.disabled=!liveAvailable;aiOption.textContent=liveAvailable?'AI structured draft · Paid API':'AI structured draft · API configuration required';
  $('login-view').hidden = true; $('app-view').hidden = false; updateMode();updateTranscriptControls();
}
$('login-form').addEventListener('submit', async event => {
  event.preventDefault(); $('login-error').textContent = ''; $('login-button').disabled = true;
  try { await api('/api/login', { password: $('password').value }); $('password').value = ''; await showApp(); } catch (error) { $('login-error').textContent = error.message; } finally { $('login-button').disabled = false; }
});
async function signOut(contactServer = true) {
  clearTimeout(sessionExpiry);stopTest();if(!contactServer&&running&&$('mode').value==='live')navigator.sendBeacon('/api/stop',new Blob(['{}'],{type:'application/json'})); await stop('Signed out', false);wipeMeeting();
  if (contactServer) { try { await api('/api/logout', {}); } catch { notify('Sign-out could not reach the server. Close this browser and retry when connected.'); return; } }
  $('app-view').hidden = true; $('login-view').hidden = false; $('password').value = ''; $('consent').checked = false;
}
$('logout').addEventListener('click', () => void signOut());
function leave() { stopTest(); if (running && $('mode').value === 'live') navigator.sendBeacon('/api/stop', new Blob(['{}'], { type: 'application/json' })); void stop('Paused · microphone off', false); }
window.addEventListener('pagehide', () => {leave();wipeMeeting();});
window.addEventListener('beforeunload',event=>{if(transcript.entries.length||$('minutes-editor').value||($('retention').value==='notes'&&(currentCaption?.textContent||currentSourceCaption?.textContent))){event.preventDefault();event.returnValue='Unsaved meeting text will be lost.';}});
window.addEventListener('offline', () => { if (running && $('mode').value === 'live') { notify('Network disconnected. Start again after reconnecting.'); void stop('Offline'); } });
document.addEventListener('visibilitychange', () => { if (document.hidden && (running || testRunning)) { leave(); notify('Session paused because the page was hidden. Start again to continue.'); } });
void showApp().catch(() => { $('login-error').textContent = 'Cannot reach the server. Refresh to reconnect.'; });

function syncTestControls(){
  const busy=testRunning||running;
  $('test-start').disabled=busy||!$('test-consent').checked;
  $('synthetic-start').disabled=busy;
  $('test-stop').disabled=!testRunning;
  $('test-start-help').textContent=busy?'Test in progress. Use Stop test before starting another test.':$('test-consent').checked?'Authorisation confirmed. Start authorised mic test is ready.':'Check the authorisation box to enable the microphone test. The synthetic test needs no microphone permission.';
}
function stopTest() {
  testGeneration++; testRunning = false; clearTimeout(testLimit); testStream?.getTracks().forEach(track => track.stop()); testStream = null;
  if (!running) { monitor?.stop(); monitor = null; resetDiagnostics(); }
  syncTestControls(); $('audio-settings').disabled = false; $('microphone-selection').disabled=false;
  $('test-status').textContent = 'Microphone off. Test stopped; measurements cleared.';
}
async function startTest(synthetic) {
  if (testRunning || running) return;
  if (!synthetic && !$('test-consent').checked) { notify('Confirm authorisation before testing the microphone.'); return; }
  testRunning = true; const token = ++testGeneration; notify();
  syncTestControls(); $('test-status').textContent=synthetic?'Starting synthetic signal · microphone off':'Waiting for browser microphone permission · microphone not yet active. Use Stop test to cancel.'; $('audio-settings').disabled = true; $('microphone-selection').disabled=true;
  try {
    if (!synthetic) {
      const acquired = await navigator.mediaDevices.getUserMedia(audioConstraints());
      if (!testRunning || token !== testGeneration) { acquired.getTracks().forEach(track => track.stop()); return; }
      testStream = acquired; showApplied(testStream.getAudioTracks()[0]);
      testStream.getAudioTracks()[0].onended = () => { stopTest(); notify('Test microphone disconnected.'); };
      $('test-status').textContent = '● Microphone active · local test only · no recording or uploads';
      void refreshDevices().catch(() => {});
    } else $('test-status').textContent = 'Synthetic signal running · microphone off · no playback or uploads';
    const activeMonitor = new AudioMonitor(showFrame); monitor = activeMonitor; await activeMonitor.start(testStream, synthetic);
    if (!testRunning || token !== testGeneration) { activeMonitor.stop(); return; }
    $('calibrate').disabled = synthetic;
    testLimit = setTimeout(() => { stopTest(); notify('The five-minute microphone test ended. Start a new test if needed.'); }, 5 * 60_000);
  } catch (error) { if (token !== testGeneration) return; stopTest(); notify(error.name === 'NotAllowedError' ? 'Microphone permission denied. Allow it in site settings to test.' : error.message); }
}
$('test-consent').addEventListener('change',syncTestControls);
window.addEventListener('pageshow',syncTestControls);
syncTestControls();
$('test-start').addEventListener('click', () => void startTest(false));
$('synthetic-start').addEventListener('click', () => void startTest(true));
$('test-stop').addEventListener('click', stopTest);
void refreshDevices().catch(() => {});

function metadata(){return {title:$('meeting-title').value.trim(),attendees:$('attendees').value.trim(),zone:$('meeting-zone').value,startedAt:transcript.startedAt};}
function remember(text,extra={}){
  if($('retention').value!=='notes')return;
  try{transcript.add(text,{...extra,origin:extra.origin||($('mode').value==='demo'?'demo':'live')});}
  catch(error){notify(error.message);if(running)void stop('Notes memory limit');}
}
function updateTranscriptControls(){
  const has=transcript.entries.length>0,notes=$('retention').value==='notes';
  $('copy-transcript').disabled=!has||!notes;$('download-transcript').disabled=!has||!notes;
  $('clear-transcript').disabled=!has&&!$('captions').children.length&&!$('minutes-editor').value;
  $('retention-help').textContent=notes?'The complete captured transcript stays in memory after Stop. Export explicitly or Clear to remove it. Scripted demo needs no participant permission; real capture does.':'Live-only keeps recent captions only. Choose Meeting Notes before Start to capture the complete transcript.';
  $('transcript-count').textContent=notes?`${transcript.entries.length} captured entries · temporary memory`:'Live-only · recent captions, no full transcript';
  $('retention').disabled=running||has;$('notes-consent-wrap').hidden=!notes;
  $('generate-summary').disabled=!has||running||drafting;$('generate-minutes').disabled=!has||running||drafting;
  const exportable=!!$('minutes-editor').value.trim()&&$('reviewed-minutes').checked;
  $('export-word').disabled=!exportable;$('export-pdf').disabled=!exportable;
}
function resetDraft(){draftVersion++;draftRequest?.abort();draftRequest=null;drafting=false;$('summary-output').replaceChildren();$('action-table').hidden=true;$('action-table').querySelector('tbody').replaceChildren();$('minutes-editor').value='';$('reviewed-minutes').checked=false;$('draft-status').textContent='';}
function wipeMeeting(){diagnostics.reset();$('source-preview').textContent='';renderLiveDiagnostics();transcript.clear();clearCaptions();resetDraft();$('meeting-title').value='';$('attendees').value='';$('ai-consent').checked=false;$('notes-consent').checked=false;for(const url of exportURLs)URL.revokeObjectURL(url);exportURLs.clear();updateTranscriptControls();}
function download(contents,type,name){const url=URL.createObjectURL(new Blob([contents],{type}));exportURLs.add(url);const link=document.createElement('a');link.href=url;link.download=name;document.body.append(link);link.click();link.remove();setTimeout(()=>{URL.revokeObjectURL(url);exportURLs.delete(url);},1000);}
$('retention').addEventListener('change',updateTranscriptControls);
$('copy-transcript').addEventListener('click',async()=>{try{await navigator.clipboard.writeText(transcriptText(transcript.entries,metadata()));notify('Complete captured transcript copied to clipboard.');}catch{notify('Clipboard access failed. Use Download Transcript or allow clipboard access in your browser.');}});
$('download-transcript').addEventListener('click',()=>{download(transcriptText(transcript.entries,metadata()),'text/plain;charset=utf-8',`Majlis-Transcript-${meetingDate(transcript.startedAt||new Date().toISOString(),metadata().zone)}.txt`);notify('Transcript download requested. Check your browser downloads.');});
$('clear-transcript').addEventListener('click',()=>$('clear-dialog').showModal());
$('cancel-clear').addEventListener('click',()=>$('clear-dialog').close());
$('confirm-clear').addEventListener('click',async()=>{$('clear-dialog').close();const stopping=stop('Stopped · meeting cleared');wipeMeeting();void api('/api/notes/cancel',{}).catch(()=>{});await stopping;notify('Transcript, captions and drafts cleared from this page.');});
$('notes-engine').addEventListener('change',()=>{$('ai-consent-wrap').hidden=$('notes-engine').value!=='ai';});
function renderDraft(draft){
  $('summary-output').replaceChildren();
  for(const key of sections){const heading=document.createElement('h3');heading.textContent=sectionNames[key];$('summary-output').append(heading);
    if(!draft[key].length){const p=document.createElement('p');p.textContent='To be confirmed — not established in the transcript.';$('summary-output').append(p);}
    for(const fact of draft[key]){const details=document.createElement('details'),summary=document.createElement('summary'),quote=document.createElement('blockquote');summary.textContent=`${fact.text} [${fact.reference}]`;quote.textContent=fact.quote;details.append(summary,quote);$('summary-output').append(details);}
  }
  const body=$('action-table').querySelector('tbody');body.replaceChildren();$('action-table').hidden=!draft.actions.length;
  for(const action of draft.actions){const row=document.createElement('tr');for(const value of [action.text,action.owner,action.deadline,action.status,`${action.reference}: ${action.quote}`]){const cell=document.createElement('td');cell.textContent=value;row.append(cell);}body.append(row);}
}
async function draftMeeting(minutes){
  if(running||!transcript.entries.length||drafting)return;
  const external=$('notes-engine').value==='ai';
  if(external&&!$('ai-consent').checked){notify('Authorise sending this transcript to OpenAI before requesting an AI draft.');return;}
  resetDraft();const version=draftVersion,revision=transcript.revision,entries=transcript.entries.map(e=>({...e}));drafting=true;updateTranscriptControls();
  try{
    let draft,rejected=0;
    if(external){draftRequest=new AbortController();$('draft-status').textContent='Sending the current transcript to OpenAI for an authorised draft…';const result=await api('/api/notes',{mode:'notes',authorised:true,entries},AbortSignal.any([draftRequest.signal,AbortSignal.timeout(50000)]));const checked=validateDraft(result.draft,entries);draft=checked.draft;rejected=(result.rejected||0)+checked.rejected;}
    else draft=localDraft(entries);
    if(version!==draftVersion||revision!==transcript.revision)return;
    renderDraft(draft);
    if(minutes){$('minutes-editor').value=minutesText(draft,metadata(),transcript.startedAt);$('reviewed-minutes').checked=false;}
    $('draft-status').textContent=`${external?'AI draft':'Local extractive outline — not AI-generated'} · review every statement and reference. ${rejected?`${rejected} unsupported items were withheld.`:''}`;
  }catch(error){if(version===draftVersion){$('draft-status').textContent='No draft generated.';notify(error.message);}}
  finally{if(version===draftVersion){drafting=false;draftRequest=null;updateTranscriptControls();}}
}
$('generate-summary').addEventListener('click',()=>void draftMeeting(false));$('generate-minutes').addEventListener('click',()=>void draftMeeting(true));
$('minutes-editor').addEventListener('input',()=>{$('reviewed-minutes').checked=false;updateTranscriptControls();});$('reviewed-minutes').addEventListener('change',updateTranscriptControls);
$('export-word').addEventListener('click',()=>{if(!$('reviewed-minutes').checked)return;download(rtfDocument($('minutes-editor').value),'application/rtf',`Majlis-Minutes-${meetingDate(transcript.startedAt||new Date().toISOString(),metadata().zone)}.rtf`);});
$('export-pdf').addEventListener('click',()=>{if(!$('reviewed-minutes').checked)return;const tab=window.open('','_blank');if(!tab){notify('Allow pop-ups to open print / Save as PDF.');return;}tab.opener=null;const doc=tab.document;doc.title='Majlis — reviewed draft minutes';const style=doc.createElement('link');style.rel='stylesheet';style.href=location.origin+'/print.css';const pre=doc.createElement('pre');pre.textContent=$('minutes-editor').value;doc.head.append(style);doc.body.append(pre);style.onload=()=>{tab.focus();tab.print();};});
sessionPoll=setInterval(()=>{if(!$('app-view').hidden)void api('/api/session').then(s=>{if(!s.authenticated)void signOut(false);}).catch(()=>{});},60000);

// Pause capture before internal same-tab navigation, including a cancelled unsaved-notes warning.
// Captured notes remain reviewable; pagehide also covers other exits.
for(const link of document.querySelectorAll('a[href="/"], a[href="/microphone-test"]')){
  link.addEventListener('click',event=>{
    if(event.defaultPrevented||event.button>0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||link.target==='_blank')return;
    if(testPage||testRunning)stopTest();if(running)void stop('Paused for navigation · microphone off');
  });
}

// Layout-only adaptation: available viewport space goes to the scrollable caption stage.
let captionFitFrame=0;
function scheduleCaptionFit(){
  cancelAnimationFrame(captionFitFrame);captionFitFrame=requestAnimationFrame(()=>{
    const stage=$('caption-stage');if(testPage||!stage.getClientRects().length)return;
    const panel=$('translation-panel'),bottomChrome=panel.offsetHeight-stage.offsetHeight;
    const available=(window.visualViewport?.height||window.innerHeight)-stage.getBoundingClientRect().top-bottomChrome-16;
    stage.style.height=`${Math.max($('app-view').classList.contains('streaming-mode')?96:240,Math.floor(available))}px`;
  });
}
const controlMedia=window.matchMedia('(min-width: 900px)');
controlMedia.addEventListener('change',()=>{$('session-controls').open=testPage||controlMedia.matches;scheduleCaptionFit();});
window.addEventListener('resize',scheduleCaptionFit);window.visualViewport?.addEventListener('resize',scheduleCaptionFit);
if(window.ResizeObserver)new ResizeObserver(scheduleCaptionFit).observe($('control-bar'));
$('session-controls').addEventListener('toggle',scheduleCaptionFit);
function setAdvanced(open){$('advanced-panel').hidden=!open;$('advanced-toggle').setAttribute('aria-expanded',String(open));scheduleCaptionFit();}
$('advanced-toggle').addEventListener('click',()=>setAdvanced($('advanced-panel').hidden));
$('advanced-close').addEventListener('click',()=>{setAdvanced(false);$('advanced-toggle').focus();});
$('advanced-panel').addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();setAdvanced(false);$('advanced-toggle').focus();}});
