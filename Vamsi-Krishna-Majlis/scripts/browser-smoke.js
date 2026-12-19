// Real Chromium DOM/interaction checks via its built-in DevTools protocol. No npm dependencies.
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rm, mkdir, writeFile, readFile, readdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { scryptSync } from 'node:crypto';
import assert from 'node:assert/strict';
import { createApp } from '../server.js';
const delay = ms => new Promise(r => setTimeout(r, ms));
const profile = await mkdtemp(join(tmpdir(), 'majlis-browser-'));
const salt = 'a'.repeat(32), password = 'browser-test-password';
// Set the origin to match the OS-assigned loopback port.
const config = { origin: '', production: false, passwordHash: `scrypt:${salt}:${scryptSync(password, salt, 64).toString('hex')}`, secret: 'test-only-secret'.repeat(4), apiKey: '', model: 'gpt-realtime' };
let providerCalls = 0, clockOffset=0;
const app = createApp(config, { now:()=>Date.now()+clockOffset, fetchImpl: async (url,options) => {
  providerCalls++;
  if(url.endsWith('/translations/client_secrets'))return new Response(JSON.stringify({value:'browser-ephemeral-fake',expires_at:Math.floor((Date.now()+clockOffset)/1000)+60}));
  if(url.includes('/chat/completions')){
    const request=JSON.parse(options.body),input=JSON.parse(request.messages[1].content);
    if(request.stream&&input.transcript.includes('توقيت')){const encoder=new TextEncoder();return new Response(new ReadableStream({start(c){const emit=event=>c.enqueue(encoder.encode('data: '+JSON.stringify(event)+'\n\n'));emit({choices:[{delta:{content:'Revenue '}}]});setTimeout(()=>emit({choices:[{delta:{content:'is 2.4 million KWD.'}}]}),400);setTimeout(()=>{emit({choices:[{delta:{},finish_reason:'stop'}]});c.enqueue(encoder.encode('data: [DONE]\n\n'));c.close();},700);}}),{headers:{'Content-Type':'text/event-stream'}});}
    if(request.stream){const text='The amount is 2.4 million KWD, not dollars.';return new Response(['The amount is ','2.4 million KWD, ','not dollars.'].map(content=>'data: '+JSON.stringify({choices:[{delta:{content}}]})+'\n\n').join('')+'data: '+JSON.stringify({choices:[{delta:{},finish_reason:'stop'}]})+'\n\ndata: [DONE]\n\n',{headers:{'Content-Type':'text/event-stream'}});}
    const content=request.response_format?JSON.stringify({topics:[{text:input.entries[0].text,quote:input.entries[0].text,reference:input.entries[0].id}],figures:[],conclusions:[],decisions:[],unresolved:[],followUps:[],actions:[]}):'The amount is 2.4 million KWD, not dollars.';
    return new Response(JSON.stringify({choices:[{finish_reason:'stop',message:{content}}]}));
  }
  return url.endsWith('/hangup')?new Response(null,{status:200}):new Response('v=0\r\nfake-answer',{headers:{location:'/v1/realtime/calls/rtc_browser'}});
} });
app.listen(0, '127.0.0.1'); await once(app, 'listening'); config.origin = `http://127.0.0.1:${app.address().port}`;
let browser, socket;
let browserTranslationStatus=200;const browserTranslationRequests=[];
let beforeUnloadChoice=true,beforeUnloadPrompts=0;const cleanupReports=[];
try {
  browser = spawn(process.env.CHROMIUM_PATH || '/usr/bin/chromium', ['--headless', '--no-sandbox', '--disable-dev-shm-usage', '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
  let stderr = ''; const endpoint = await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error('Chromium startup timed out: ' + stderr.slice(-1000))), 15000);
    browser.stderr.on('data', chunk => { stderr += chunk; const match = stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/); if (match) { clearTimeout(timeout); resolve(match[1]); } });
    browser.on('error', reject);
  });
  socket = new WebSocket(endpoint); await once(socket, 'open'); let id = 0; const pending = new Map(); let session;
  socket.addEventListener('message', ({ data }) => { const event = JSON.parse(data); if (event.id && pending.has(event.id)) { const task = pending.get(event.id); pending.delete(event.id); event.error ? task.reject(new Error(JSON.stringify(event.error))) : task.resolve(event.result); } });
  const call = (method, params = {}, scoped = true) => new Promise((resolve, reject) => { const n = ++id; pending.set(n, { resolve, reject }); socket.send(JSON.stringify({ id: n, method, params, ...(scoped && session ? { sessionId: session } : {}) })); });
  const { targetId } = await call('Target.createTarget', { url: 'about:blank' }, false); ({ sessionId: session } = await call('Target.attachToTarget', { targetId, flatten: true }, false));
  await call('Page.enable'); await call('Runtime.enable');
  // Fail-closed interception of every provider browser URL: no API request leaves this test.
  await call('Fetch.enable',{patterns:[{urlPattern:'https://api.openai.com/*',requestStage:'Request'}]});
  socket.addEventListener('message',({data})=>{const event=JSON.parse(data);if(event.method!=='Fetch.requestPaused')return;const {requestId,request}=event.params;
    const expected=request.url==='https://api.openai.com/v1/realtime/translations/calls';
    if(request.method==='POST')browserTranslationRequests.push({url:request.url,headers:request.headers,body:request.postData});
    const status=expected?(request.method==='OPTIONS'?200:browserTranslationStatus):502;
    const headers=[{name:'Access-Control-Allow-Origin',value:config.origin},{name:'Access-Control-Allow-Headers',value:'authorization, content-type'},{name:'Access-Control-Allow-Methods',value:'POST, OPTIONS'},{name:'Content-Type',value:'application/sdp'}];
    void call('Fetch.fulfillRequest',{requestId,responseCode:status,responseHeaders:headers,body:Buffer.from(request.method==='OPTIONS'?'':status===200?'v=0\r\nfake-translation-answer':'private-provider-error').toString('base64')});
  });

  await call('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:join(profile,'downloads'),eventsEnabled:true},false);
  socket.addEventListener('message',({data})=>{const e=JSON.parse(data);if(e.method==='Page.javascriptDialogOpening'&&e.params.type==='beforeunload'){beforeUnloadPrompts++;void call('Page.handleJavaScriptDialog',{accept:beforeUnloadChoice});}if(e.method==='Runtime.bindingCalled'&&e.params.name==='reportMicCleanup')cleanupReports.push(JSON.parse(e.params.payload));});
  const errors = [];
  socket.addEventListener('message', ({ data }) => { const e = JSON.parse(data); if (e.method === 'Runtime.exceptionThrown') errors.push(e.params.exceptionDetails.text); });
  await call('Runtime.addBinding',{name:'reportMicCleanup'});
  await call('Page.addScriptToEvaluateOnNewDocument', { source: `
    new MutationObserver((_,observer)=>{if(document.querySelector('link[href="/styles.css"]')){window.themeAtStylesheet=document.documentElement.classList.contains('dark')?'dark':'light';observer.disconnect();}}).observe(document,{childList:true,subtree:true});
    window.documentToken=Math.random().toString(36);
    Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copiedTranscript=text;}}});
    window.micCalls=0;window.stoppedTracks=0;window.denyMic=false;window.audioPlayCalls=0;window.receivedAudio=[];const NativeAudio=window.Audio;window.Audio=function(...args){const audio=new NativeAudio(...args);audio.play=()=>{window.audioPlayCalls++;return Promise.resolve();};window.receivedAudio.push(audio);return audio;};
    Object.defineProperty(navigator.mediaDevices,'enumerateDevices',{value:async()=>[{kind:'audioinput',deviceId:'boardroom-usb',label:'Authorised USB conference feed'}]});
    Object.defineProperty(navigator.mediaDevices,'getUserMedia',{value:async(options)=>{ window.lastConstraints=options;window.micCalls++;if(window.denyMic)throw new DOMException('Denied','NotAllowedError');if(window.holdMic)await new Promise(r=>window.releaseMic=r);const ctx=new AudioContext();await ctx.resume();const osc=ctx.createOscillator(),gain=ctx.createGain(),dest=ctx.createMediaStreamDestination();osc.frequency.value=440;gain.gain.value=.12;osc.connect(gain);gain.connect(dest);osc.start();window.fakeGain=gain;const track=dest.stream.getAudioTracks()[0],originalStop=track.stop.bind(track);track.stop=()=>{window.stoppedTracks++;window.reportMicCleanup(JSON.stringify({path:location.pathname,stoppedTracks:window.stoppedTracks}));originalStop();osc.stop();void ctx.close();};track.getSettings=()=>({echoCancellation:true,noiseSuppression:false,autoGainControl:true});return dest.stream;}});
    window.RTCPeerConnection=class { constructor(){this.connectionState='new';window.fakePeer=this;window.sentEvents=[];}addTrack(){}createDataChannel(){return window.fakeChannel={close(){},send(message){(window.sentEvents??=[]).push(JSON.parse(message));},readyState:'open'};}async createOffer(){return {type:'offer',sdp:'v=0\\r\\nfake-offer'};}async setLocalDescription(){}async setRemoteDescription(){this.connectionState='connected';this.ontrack?.({streams:[new MediaStream()],track:{stop(){}}});window.fakeChannel.onopen?.();}close(){this.connectionState='closed';}};
  ` });
  await call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await call('Page.navigate', { url: config.origin });
  const evaluate = async expression => { const r = await call('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true, userGesture: true }); if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails)); return r.result.value; };
  // A navigation can destroy a CDP evaluation context between readiness polls.
  async function until(expression) { for (let i = 0; i < 100; i++) { try { if (await evaluate(expression)) return; } catch(error) { if(!/Inspected target navigated or closed|Execution context was destroyed|Cannot find context with specified id/.test(error.message))throw error; } await delay(50); } throw new Error('Timeout: ' + expression + ' Errors: ' + JSON.stringify(errors) + ' UI: ' + await evaluate('document.getElementById("message")?.textContent')); }
  const click = async id => await evaluate(`document.getElementById(${JSON.stringify(id)}).tagName === "A"`) ? pointerClick(id) : evaluate(`document.getElementById(${JSON.stringify(id)}).click()`);
  await until('document.readyState === "complete" && document.getElementById("password")');
  await evaluate(`document.getElementById('password').value=${JSON.stringify(password)};document.getElementById('login-form').requestSubmit()`);
  await until('!document.getElementById("app-view").hidden');
  assert.equal(await evaluate('document.querySelector("#mode option[value=live]").disabled'), true);
  assert.match(await evaluate('document.getElementById("api-config-note").textContent'), /Live translation requires API configuration/);
  assert.equal(providerCalls, 0); console.log('PASS password login and clear no-key live status');
  await evaluate('document.getElementById("retention").value="notes";document.getElementById("retention").dispatchEvent(new Event("change"))');
  await click('start'); await until('document.getElementById("captions").textContent.includes("quarterly")'); assert.equal(await evaluate('window.micCalls'), 0); console.log('PASS demo streams captions without microphone');
  await click('stop');const stoppedText=await evaluate('document.getElementById("captions").textContent');assert.ok(stoppedText.includes('quarterly'));await delay(300);assert.equal(await evaluate('document.getElementById("captions").textContent'),stoppedText);
  await click('copy-transcript');await until('!!window.copiedTranscript');assert.match(await evaluate('window.copiedTranscript'),/quarterly/);
  await click('download-transcript');await delay(300);let files=await readdir(join(profile,'downloads'));assert.ok(files.some(f=>/^Majlis-Transcript-.*\.txt$/.test(f)));console.log('PASS Stop keeps notes; explicit clipboard and UTF-8 download work');
  await click('clear-transcript');assert.equal(await evaluate('document.getElementById("clear-dialog").open'),true);await click('cancel-clear');assert.equal(await evaluate('document.getElementById("captions").textContent'),stoppedText);
  await click('clear-transcript');await click('confirm-clear');await until('document.getElementById("captions").textContent===""');console.log('PASS Clear requires confirmation and removes notes/captions');
  await click('theme'); assert.equal(await evaluate('document.documentElement.classList.contains("dark")'), true);
  await evaluate("document.getElementById('font-size').value='48';document.getElementById('font-size').dispatchEvent(new Event('input'))"); assert.equal(await evaluate("document.documentElement.style.getPropertyValue('--caption-size')"), '48px'); console.log('PASS theme and font controls');
  assert.equal(providerCalls, 0); console.log('PASS no-key demo and local exports make zero provider calls');
  // Simulate the configured server after a restart; never use a real credential.
  config.apiKey='fake-only';
  await call('Page.navigate', { url: config.origin });
  await until('document.readyState === "complete" && !document.getElementById("app-view").hidden');
  await evaluate("document.getElementById('mode').value='live';document.getElementById('mode').dispatchEvent(new Event('change'));document.getElementById('workflow').value='interpreter'");
  await click('start'); await until('!document.getElementById("start").disabled'); assert.equal(await evaluate('window.micCalls'), 0); assert.match(await evaluate('document.getElementById("message").textContent'), /authorisation/); console.log('PASS authorisation required before microphone');
  await evaluate("document.getElementById('consent').checked=true;window.denyMic=true"); await click('start'); await until('!document.getElementById("start").disabled'); assert.match(await evaluate('document.getElementById("message").textContent'), /denied/); console.log('PASS permission denial recovers');
  await evaluate('window.denyMic=false'); await click('start'); await until('window.fakePeer?.connectionState==="connected"');
  await delay(400);
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'input_audio_buffer.committed',item_id:'clear1'})})`);
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'response.output_text.delta',response_id:'r1',delta:'<img src=x onerror=alert(1)> EBITDA is 2.4 million KWD.'})})`);
  assert.equal(await evaluate('document.querySelectorAll("#captions img").length'), 0); assert.match(await evaluate('document.getElementById("captions").textContent'), /EBITDA/);
  assert.match(await evaluate('document.getElementById("capture-label").textContent'), /active/); console.log('PASS mocked realtime connection, caption deltas, safe text and capture indicator');
  assert.equal(await evaluate('document.getElementById("mode").disabled && document.getElementById("workflow").disabled && document.getElementById("profile").disabled && document.getElementById("microphone").matches(":disabled") && document.getElementById("noiseSuppression").matches(":disabled")'),true);
  assert.equal(await evaluate('document.getElementById("font-size").matches(":disabled")'),false);console.log('PASS horizontal controls retain active-session safety locks and adjustable subtitle size');
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'input_audio_buffer.committed'})});window.fakeChannel.onmessage({data:JSON.stringify({type:'input_audio_buffer.committed'})})`);
  assert.equal(await evaluate('window.sentEvents.length'), 1);
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'response.done',response:{status:'completed'}})})`);
  assert.equal(await evaluate('window.sentEvents.length'), 2); console.log('PASS overlapping speech turns queue instead of dropping response');
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'response.done',response:{status:'completed'}})});window.fakeChannel.onmessage({data:JSON.stringify({type:'response.done',response:{status:'completed'}})});window.fakeGain.gain.value=0`);
  await delay(1700);
  const responsesBefore = await evaluate("window.sentEvents.filter(e=>e.type==='response.create').length");
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'input_audio_buffer.committed',item_id:'silent1'})});window.fakeChannel.onmessage({data:JSON.stringify({type:'response.output_text.delta',delta:'Invented silence translation'})})`);
  assert.equal(await evaluate("window.sentEvents.filter(e=>e.type==='response.create').length"), responsesBefore);
  assert.equal(await evaluate("window.sentEvents.at(-1).type"), 'conversation.item.delete');
  assert.ok(!(await evaluate('document.getElementById("captions").textContent')).includes('Invented silence')); console.log('PASS inaudible input suppresses requests and unsolicited captions');
  await click('stop'); await until('!document.getElementById("start").disabled'); assert.ok(await evaluate('window.stoppedTracks>0')); console.log('PASS Stop releases microphone tracks');
  await evaluate('window.holdMic=true'); await click('start'); await until('!!window.releaseMic'); const before = await evaluate('window.stoppedTracks'); await click('stop'); await evaluate('window.releaseMic()'); await until(`window.stoppedTracks>${before}`); console.log('PASS pending microphone permission cancelled safely');
  await evaluate("window.holdMic=false;document.getElementById('workflow').value='bilingual';document.getElementById('retention').value='notes';document.getElementById('retention').dispatchEvent(new Event('change'));document.getElementById('notes-consent').checked=true");
  await click('start');await until('window.fakePeer?.connectionState==="connected"');await delay(400);
  const beforeCaptions=providerCalls;
  await evaluate(`for(let i=1;i<=2;i++)window.fakeChannel.onmessage({data:JSON.stringify({type:'input_audio_buffer.committed',item_id:'eng'+i})});window.fakeChannel.onmessage({data:JSON.stringify({type:'conversation.item.input_audio_transcription.completed',item_id:'eng2',transcript:'English financial caption 2'})});`);
  assert.equal(await evaluate('document.getElementById("transcript-count").textContent.startsWith("0 " )'),true);
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'conversation.item.input_audio_transcription.completed',item_id:'eng1',transcript:'English financial caption 1'})});for(let i=3;i<=12;i++){window.fakeChannel.onmessage({data:JSON.stringify({type:'input_audio_buffer.committed',item_id:'eng'+i})});window.fakeChannel.onmessage({data:JSON.stringify({type:'conversation.item.input_audio_transcription.completed',item_id:'eng'+i,transcript:'English financial caption '+i})});}`);
  await until('document.getElementById("transcript-count").textContent.startsWith("12 ")');assert.equal(providerCalls,beforeCaptions);assert.equal(await evaluate('document.getElementById("captions").children.length'),8);
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'input_audio_buffer.committed',item_id:'ar1'})});window.fakeChannel.onmessage({data:JSON.stringify({type:'conversation.item.input_audio_transcription.completed',item_id:'ar1',transcript:'المبلغ 2.4 مليون KWD، مو دولار.'})});`);
  await until('document.getElementById("transcript-count").textContent.startsWith("13 ")');assert.match(await evaluate('document.getElementById("captions").textContent'),/not dollars/);console.log('PASS bilingual English pass-through and Arabic translation preserve ordered captions');
  await click('stop');await until('!document.getElementById("start").disabled');await click('copy-transcript');await until('window.copiedTranscript?.includes("T0013")');const full=await evaluate('window.copiedTranscript');assert.match(full,/English financial caption 1\n/);assert.match(full,/English financial caption 12/);assert.match(full,/المبلغ/);assert.ok(full.indexOf('English financial caption 1\n')<full.indexOf('English financial caption 2\n'));await click('download-transcript');await delay(350);files=await readdir(join(profile,'downloads'));const exports=await Promise.all(files.filter(f=>f.endsWith('.txt')).map(f=>readFile(join(profile,'downloads',f),'utf8')));assert.ok(exports.some(text=>text.includes('T0013')&&text.includes('المبلغ')&&text.includes('English financial caption 1\n')));console.log('PASS complete chronological UTF-8 transcript retains all 13 entries beyond visible eight');
  const localDraftCalls=providerCalls;await click('generate-summary');await until('document.getElementById("draft-status").textContent.includes("Local extractive")');assert.match(await evaluate('document.getElementById("summary-output").textContent'),/financial caption/);
  await click('generate-minutes');await until('document.getElementById("minutes-editor").value.includes("DRAFT MINUTES")');assert.equal(await evaluate('document.getElementById("export-word").disabled'),true);
  await evaluate('document.getElementById("reviewed-minutes").checked=true;document.getElementById("reviewed-minutes").dispatchEvent(new Event("change"))');await click('export-word');await delay(300);files=await readdir(join(profile,'downloads'));assert.ok(files.some(f=>f.endsWith('.rtf')));assert.equal(providerCalls,localDraftCalls);console.log('PASS local summary/minutes with reference evidence and review-gated Word export without provider calls');
  await evaluate('document.getElementById("notes-engine").value="ai";document.getElementById("notes-engine").dispatchEvent(new Event("change"))');const beforeAI=providerCalls;await click('generate-summary');assert.equal(providerCalls,beforeAI);
  await evaluate('document.getElementById("ai-consent").checked=true');await click('generate-summary');await until('document.getElementById("draft-status").textContent.startsWith("AI draft")');console.log('PASS AI drafting requires separate explicit transcript-processing consent');
  await click('clear-transcript');await click('confirm-clear');await until('document.getElementById("captions").textContent===""');assert.equal(await evaluate('document.getElementById("minutes-editor").value'),'');assert.equal(await evaluate('document.getElementById("summary-output").textContent'),'');
  // Progressive Arabic fallback plus bounded Stop: real DOM, synthetic audio, scripted upstream timing.
  await evaluate("document.getElementById('show-source').checked=true;document.getElementById('notes-consent').checked=true;document.getElementById('workflow').value='bilingual'");await click('start');await until('window.fakePeer?.connectionState==="connected"');await delay(400);
  const timedStart=Date.now();await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'conversation.item.input_audio_transcription.completed',item_id:'timed-ar',transcript:'توقيت الإيرادات 2.4 مليون KWD'})});window.fakeChannel.onmessage({data:JSON.stringify({type:'input_audio_buffer.committed',item_id:'timed-ar'})})`);
  await until('document.querySelector("#captions p.partial")?.textContent==="Revenue "');const timedFirst=Date.now()-timedStart;assert.equal(await evaluate('document.getElementById("source-preview").textContent.includes("توقيت")'),true);
  const beforeDrain=await evaluate('window.stoppedTracks');await click('stop');assert.ok(await evaluate(`window.stoppedTracks>${beforeDrain}`));assert.match(await evaluate('document.getElementById("capture-label").textContent'),/off/);assert.match(await evaluate('document.getElementById("status").textContent'),/Finishing/);
  await until('document.getElementById("captions").textContent.includes("Revenue is 2.4 million KWD.") && !document.querySelector("#captions p.partial")');await mkdir('artifacts',{recursive:true});await writeFile('artifacts/simulated-stream-timing.json',JSON.stringify({environment:'Linux Chromium; synthetic audio and mock provider',samples:1,fromCommitToFirstCaptionMs:timedFirst,fromCommitToCompleteCaptionMs:Date.now()-timedStart,providerFinalDelayMs:700,realOpenAI:false},null,2));await until('!document.getElementById("start").disabled');assert.equal(await evaluate('document.getElementById("source-preview").textContent'),'');assert.match(await evaluate('document.getElementById("diagnostic-counts").textContent'),/completed captions 1/);console.log('PASS Arabic text streams before completion; Stop releases capture immediately and drains final caption within a deadline');
  await click('clear-transcript');await click('confirm-clear');await until('document.getElementById("captions").textContent===""');
  await evaluate("document.getElementById('workflow').value='interpreter';document.getElementById('notes-consent').checked=true");await click('start');await until('window.fakePeer?.connectionState==="connected"');await delay(400);
  await evaluate(`for(const id of ['queue-a','queue-b','queue-c'])window.fakeChannel.onmessage({data:JSON.stringify({type:'input_audio_buffer.committed',item_id:id,event_id:id})})`);
  assert.deepEqual(await evaluate('window.sentEvents[0].response.input'),[{type:'item_reference',id:'queue-a'}]);
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'response.done',response:{status:'completed'}})})`);assert.deepEqual(await evaluate('window.sentEvents[1].response.input'),[{type:'item_reference',id:'queue-b'}]);
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'response.done',response:{status:'completed'}})})`);assert.deepEqual(await evaluate('window.sentEvents[2].response.input'),[{type:'item_reference',id:'queue-c'}]);
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'input_audio_buffer.committed',item_id:'queue-c',event_id:'different-id'})})`);assert.equal(await evaluate('window.sentEvents.length'),3);await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'response.output_text.delta',response_id:'queue-c-response',delta:'Unfinished financial caption'})})`);await click('stop');await until('!document.getElementById("start").disabled');assert.equal(await evaluate('document.querySelector("#captions p.incomplete")?.textContent'),'Unfinished financial caption');console.log('PASS interpreter queues each referenced speech turn without coalescing or duplicates and marks timed-out partial captions incomplete');
  // Dedicated translation uses the actual browser fetch/CORS/CSP path, intercepted above.
  await click('clear-transcript');await click('confirm-clear');await until('document.getElementById("captions").textContent===""');
  clockOffset+=61000;
  await evaluate("document.getElementById('workflow').value='streaming';document.getElementById('workflow').dispatchEvent(new Event('change'));document.getElementById('notes-consent').checked=true");
  const beforeStreaming=browserTranslationRequests.length;await click('start');await until(`!!window.fakePeer && document.getElementById("status").textContent==="Listening"`);assert.equal(browserTranslationRequests.length,beforeStreaming+1);
  assert.equal(await evaluate('window.receivedAudio.at(-1).muted && window.receivedAudio.at(-1).volume===0 && !window.receivedAudio.at(-1).autoplay'),true);assert.equal(await evaluate('window.audioPlayCalls'),0);
  const sent=browserTranslationRequests.at(-1);assert.equal(sent.headers.Authorization||sent.headers.authorization,'Bearer browser-ephemeral-fake');assert.match(sent.headers['Content-Type']||sent.headers['content-type'],/application\/sdp/);assert.match(sent.body,/v=0/);
  assert.equal(await evaluate('document.getElementById("profile").disabled && document.getElementById("sensitivity").disabled'),true);
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'session.input_transcript.delta',event_id:'english-only',delta:'Cash flow is positive. EBITDA is 2.4 million KWD.'})})`);
  assert.match(await evaluate('document.getElementById("original-captions").textContent'),/Cash flow is positive/);assert.equal(await evaluate('document.getElementById("show-original").checked'),false);assert.equal(await evaluate('document.getElementById("original-speech").hidden'),true);assert.equal(await evaluate('document.getElementById("original-speech").getClientRects().length'),0);assert.match(await evaluate('document.querySelector("#captions .recognised-source")?.textContent || ""'),/Cash flow is positive/);assert.ok(await evaluate('!!document.querySelector("#captions .recognised-source")'));assert.equal(await evaluate('window.sentEvents.length'),0);
  const visibilityCalls=providerCalls,visibilitySdp=browserTranslationRequests.length,micCallsBeforeToggle=await evaluate('window.micCalls');const captionAreas=[];
  for(const [width,height] of [[1366,768],[390,844]]){
    await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<600});
    for(const theme of ['light','dark']){
      if(await evaluate('document.documentElement.classList.contains("dark")')!==(theme==='dark'))await click('theme');await delay(80);
      const expanded=await evaluate('document.getElementById("caption-stage").getBoundingClientRect().height');
      assert.equal(await evaluate('document.getElementById("original-speech").getClientRects().length'),0);assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth'));
      await click('advanced-toggle');await until('!document.getElementById("advanced-panel").hidden');
      // An actual checkbox change, while the session remains connected.
      await click('show-original');assert.equal(await evaluate('document.getElementById("original-speech").hidden'),false);assert.equal(await evaluate('document.querySelector("#captions .recognised-source")'),null);
      await click('advanced-close');await delay(80);const withOriginal=await evaluate('document.getElementById("caption-stage").getBoundingClientRect().height');
      assert.ok(expanded>withOriginal+40,JSON.stringify({width,height,expanded,withOriginal}));
      assert.equal(await evaluate('getComputedStyle(document.getElementById("original-speech")).backgroundColor'),theme==='dark'?'rgb(38, 62, 50)':'rgb(233, 238, 229)');
      await click('advanced-toggle');await click('show-original');await click('advanced-close');await delay(80);
      assert.equal(await evaluate('document.getElementById("original-speech").getClientRects().length'),0);assert.match(await evaluate('document.querySelector("#captions .recognised-source")?.textContent || ""'),/Cash flow is positive/);assert.equal(await evaluate('document.getElementById("status").textContent'),'Listening');
      captionAreas.push({width,height,theme,hiddenCaptionHeight:expanded,shownCaptionHeight:withOriginal});
      const dedicatedShot=await call('Page.captureScreenshot',{format:'png'});await writeFile(`artifacts/english-first-${width}-${theme}.png`,Buffer.from(dedicatedShot.data,'base64'));
    }
  }
  await evaluate('document.getElementById("show-original").checked=true;window.dispatchEvent(new PageTransitionEvent("pageshow",{persisted:true}))');assert.equal(await evaluate('document.getElementById("show-original").checked'),false);assert.equal(await evaluate('document.getElementById("original-speech").getClientRects().length'),0);
  assert.equal(providerCalls,visibilityCalls);assert.equal(browserTranslationRequests.length,visibilitySdp);assert.equal(await evaluate('window.micCalls'),micCallsBeforeToggle);await writeFile('artifacts/english-first-layout.json',JSON.stringify(captionAreas,null,2));console.log('PASS Original speech defaults off with zero layout space; live toggles enlarge captions in both themes/sizes without restarting capture or calling the API');
  await call('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
  const beforeDedicatedStop=await evaluate('window.stoppedTracks');await click('stop');assert.ok(await evaluate(`window.stoppedTracks>${beforeDedicatedStop}`));assert.match(await evaluate('document.getElementById("capture-label").textContent'),/off/);await until('!document.getElementById("start").disabled');assert.equal(await evaluate('window.fakePeer.connectionState'),'closed');await click('copy-transcript');await until('window.copiedTranscript?.includes("ORIGINAL SPEECH")');assert.match(await evaluate('window.copiedTranscript'),/Cash flow is positive/);assert.match(await evaluate('document.querySelector("#captions .recognised-source")?.textContent || ""'),/Cash flow is positive/);assert.equal((await evaluate('window.copiedTranscript')).match(/ORIGINAL SPEECH/g).length,1);console.log('PASS dedicated recognised English remains readable with Original speech hidden and exports only one authorised source entry');
  await click('clear-transcript');await click('confirm-clear');await until('document.getElementById("captions").textContent===""');
  await evaluate("document.getElementById('notes-consent').checked=true");await click('start');await until('document.getElementById("status").textContent==="Listening"');
  await evaluate(`for(const event of [{type:'session.input_transcript.delta',event_id:'mix-source',delta:'الإيرادات 12 percent and EBITDA 2.4 million KWD.'},{type:'session.output_transcript.delta',event_id:'mix-one',elapsed_ms:200,delta:'Revenue increased '},{type:'session.output_transcript.delta',event_id:'mix-one',elapsed_ms:200,delta:'Revenue increased '},{type:'session.output_transcript.delta',event_id:'mix-two',elapsed_ms:200,delta:'12 percent.'}])window.fakeChannel.onmessage({data:JSON.stringify(event)})`);
  assert.equal(await evaluate('document.querySelector("#captions p.partial").textContent'),'Revenue increased 12 percent.');assert.match(await evaluate('document.getElementById("original-captions").textContent'),/EBITDA 2.4/);assert.equal(await evaluate('document.getElementById("original-speech").getClientRects().length'),0);assert.equal(await evaluate('document.querySelector("#captions .recognised-source")'),null);assert.ok(!(await evaluate('document.querySelector("#captions .recognised-source")?.textContent || ""')).includes('الإيرادات'));
  const englishAfterArabic={type:'session.input_transcript.delta',event_id:'english-after-arabic',delta:'\nCash flow is positive.'};await evaluate(`window.fakeChannel.onmessage({data:${JSON.stringify(JSON.stringify(englishAfterArabic))}})`);assert.match(await evaluate('document.querySelector("#captions .recognised-source").textContent'),/Cash flow is positive/);assert.equal(await evaluate('document.getElementById("captions").lastElementChild.classList.contains("recognised-source")'),true);
  await click('stop');await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'session.output_transcript.delta',event_id:'late-translation',delta:' Not dollars.'})})`);await until('!document.getElementById("start").disabled');assert.equal(await evaluate('[...document.querySelectorAll("#captions p:not(.recognised-source)")].map(p=>p.textContent).join("")'),'Revenue increased 12 percent. Not dollars.');assert.equal(await evaluate('document.getElementById("captions").lastElementChild.classList.contains("recognised-source")'),false);assert.match(await evaluate('document.querySelector("#captions .recognised-source").textContent'),/Cash flow is positive/);console.log('PASS English after Arabic and concurrent translation use separate labelled paragraphs without replacing either stream');assert.equal(await evaluate('window.sentEvents.length'),0);console.log('PASS dedicated mixed Arabic-English streams preserve equal-time deltas, suppress duplicate IDs and receive late text during passive Stop drain');
  // Check the receiver is muted and never played, independently of text-event handling.
  await click('clear-transcript');await click('confirm-clear');await until('document.getElementById("captions").textContent===""');clockOffset+=61000;browserTranslationStatus=401;
  await evaluate("document.getElementById('notes-consent').checked=true");const failedTrackCount=await evaluate('window.stoppedTracks');await click('start');await until('!document.getElementById("start").disabled');assert.ok(await evaluate(`window.stoppedTracks>${failedTrackCount}`));assert.match(await evaluate('document.getElementById("message").textContent'),/setup failed/);assert.ok(!(await evaluate('document.getElementById("message").textContent')).includes('private-provider'));browserTranslationStatus=200;console.log('PASS dedicated SDP rejection redacts provider details and releases the microphone');
  await click('start');await until('document.getElementById("status").textContent==="Listening"');await evaluate("window.fakePeer.connectionState='disconnected';window.fakePeer.onconnectionstatechange()");await until('!document.getElementById("start").disabled');assert.equal(await evaluate('window.fakePeer.connectionState'),'closed');assert.match(await evaluate('document.getElementById("message").textContent'),/failed/);assert.deepEqual(await evaluate('Object.keys(localStorage)'),['majlis.theme']);assert.equal(await evaluate('sessionStorage.length'),0);console.log('PASS dedicated connection loss closes capture without automatic reconnect or credential storage');
  clockOffset+=61000;await evaluate("document.getElementById('retention').value='live';document.getElementById('retention').dispatchEvent(new Event('change'))");await click('start');await until('document.getElementById("status").textContent==="Listening"');await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'session.input_transcript.delta',event_id:'private-live-source',delta:'Temporary live-only English'})})`);await evaluate("fetch('/api/stop',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})");await until('!document.getElementById("start").disabled');assert.equal(await evaluate('window.fakePeer.connectionState'),'closed');assert.match(await evaluate('document.getElementById("message").textContent'),/server session ended/);assert.equal(await evaluate('document.getElementById("copy-transcript").disabled'),true);console.log('PASS dedicated heartbeat closes the browser peer when the server reservation ends');
  await click('clear-transcript');await click('confirm-clear');await until('document.getElementById("captions").textContent===""');clockOffset+=61000;await evaluate("document.getElementById('retention').value='notes';document.getElementById('retention').dispatchEvent(new Event('change'));document.getElementById('notes-consent').checked=true");await click('start');await until('document.getElementById("status").textContent==="Listening"');
  await evaluate(`window.fakeChannel.onmessage({data:JSON.stringify({type:'session.input_transcript.delta',event_id:'unsaved-source',delta:'Temporary English source words'})})`);
  const streamingReport=cleanupReports.length,beforeStreamingPrompt=beforeUnloadPrompts;beforeUnloadChoice=false;await click('microphone-test-link');await until(`document.readyState==="complete" && location.pathname==="/"`);assert.ok(beforeUnloadPrompts>beforeStreamingPrompt);assert.match(await evaluate('document.getElementById("original-captions").textContent'),/Temporary English/);
  beforeUnloadChoice=true;await click('microphone-test-link');await until('location.pathname==="/microphone-test" && document.readyState==="complete" && !document.getElementById("app-view").hidden');await delay(100);assert.ok(cleanupReports.slice(streamingReport).some(r=>r.path==='/'&&r.stoppedTracks>0));await click('back-to-majlis');await until('location.pathname==="/" && document.readyState==="complete" && !document.getElementById("app-view").hidden');assert.equal(await evaluate('document.getElementById("original-captions").textContent'),'');assert.equal(await evaluate('document.querySelector("#captions .recognised-source")?.textContent || ""'),'');assert.equal(await evaluate('document.getElementById("show-original").checked'),false);assert.equal(await evaluate('window.audioPlayCalls'),0);console.log('PASS dedicated unsaved source captions warn on exit and accepted navigation stops capture and clears text');
  await evaluate("document.getElementById('workflow').value='bilingual';document.getElementById('workflow').dispatchEvent(new Event('change'))");
  await evaluate("document.getElementById('retention').value='notes';document.getElementById('retention').dispatchEvent(new Event('change'));document.getElementById('mode').value='demo';document.getElementById('mode').dispatchEvent(new Event('change'))"); await click('theme');
  await mkdir('artifacts', { recursive: true });
  const desktop = await call('Page.captureScreenshot', { format: 'png' }); await writeFile('artifacts/desktop.png', Buffer.from(desktop.data, 'base64'));
  await call('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true }); await delay(100);
  assert.ok(await evaluate('document.documentElement.scrollWidth<=window.innerWidth')); const mobile = await call('Page.captureScreenshot', { format: 'png' }); await writeFile('artifacts/mobile.png', Buffer.from(mobile.data, 'base64')); console.log('PASS mobile width has no horizontal overflow');
  assert.deepEqual(await evaluate('Object.keys(localStorage)'), ['majlis.theme']);assert.ok(['light','dark'].includes(await evaluate('localStorage.getItem("majlis.theme")'))); assert.equal(await evaluate('sessionStorage.length'), 0);
  await click('start');await until('document.getElementById("captions").textContent.includes("quarterly")');await click('stop');assert.ok(await evaluate('!document.getElementById("copy-transcript").disabled'));
  clockOffset=9*3600_000;await evaluate('document.getElementById("notes-engine").value="ai";document.getElementById("ai-consent").checked=true');await click('generate-summary');await until('!document.getElementById("login-view").hidden');assert.equal(await evaluate('document.getElementById("captions").textContent'),'');assert.equal(await evaluate('document.getElementById("minutes-editor").value'),'');clockOffset=0;console.log('PASS session expiry clears all temporary notes and signs out');
  await click('logout'); await until('!document.getElementById("login-view").hidden'); assert.equal(await evaluate('document.getElementById("captions").textContent'), ''); assert.deepEqual(errors, []); console.log('PASS sign-out clears meeting data; only the appearance preference is stored');
  config.apiKey=''; const callsBeforeLocalTests=providerCalls;
  await call('Page.navigate', { url: config.origin + '/microphone-test' });
  await until('document.readyState === "complete" && document.getElementById("password")');
  await evaluate(`document.getElementById('password').value=${JSON.stringify(password)};document.getElementById('login-form').requestSubmit()`);
  await until('!document.getElementById("app-view").hidden');
  assert.equal(await evaluate('document.getElementById("translation-panel").hidden'), true);
  const initialMicCalls = await evaluate('window.micCalls'); await click('synthetic-start');
  await until('document.getElementById("audio-level").textContent.includes("dBFS")');
  assert.equal(await evaluate('window.micCalls'), initialMicCalls); assert.match(await evaluate('document.getElementById("audio-quality").textContent'), /Synthetic/);
  await click('test-stop'); assert.equal(await evaluate('document.getElementById("audio-level").textContent'), 'Off'); console.log('PASS synthetic test analyses real Web Audio without microphone');
  await click('test-start'); assert.equal(await evaluate('window.micCalls'), initialMicCalls);
  await evaluate('document.getElementById("test-consent").checked=true;document.getElementById("test-consent").dispatchEvent(new Event("change",{bubbles:true}));document.getElementById("microphone").value="boardroom-usb";document.getElementById("noiseSuppression").checked=false'); await click('test-start');
  await until('document.getElementById("audio-level").textContent.includes("dBFS")');
  assert.match(await evaluate('document.getElementById("applied-settings").textContent'), /Noise suppression: off/);
  assert.equal(await evaluate('window.lastConstraints.audio.deviceId.exact'), 'boardroom-usb'); assert.equal(await evaluate('window.lastConstraints.audio.noiseSuppression.ideal'), false);
  const testShot = await call('Page.captureScreenshot', { format: 'png' }); await writeFile('artifacts/microphone-test.png', Buffer.from(testShot.data, 'base64'));
  await click('calibrate'); await delay(2200); assert.match(await evaluate('document.getElementById("audio-detail").textContent'), /Room floor/);
  const tracksBefore = await evaluate('window.stoppedTracks'); await click('test-stop'); assert.ok(await evaluate(`window.stoppedTracks>${tracksBefore}`));
  assert.deepEqual(errors, []); assert.equal(providerCalls,callsBeforeLocalTests); console.log('PASS no-key authorised local test, actual setting feedback, calibration and track cleanup with zero provider calls');
  const dashboardReady='location.pathname==="/" && document.readyState==="complete" && !document.getElementById("app-view").hidden';
  const microphoneReady='location.pathname==="/microphone-test" && document.readyState==="complete" && !document.getElementById("app-view").hidden';
  async function reloadDashboard(){const previous=await evaluate('window.documentToken');await call('Page.reload');await until('window.documentToken !== '+JSON.stringify(previous)+' && '+dashboardReady);}
  async function assertTheme(theme){
    assert.equal(await evaluate('document.documentElement.classList.contains("dark")'),theme==='dark');
    assert.equal(await evaluate('localStorage.getItem("majlis.theme")'),theme);
    assert.equal(await evaluate('window.themeAtStylesheet'),theme);
    assert.equal(await evaluate('getComputedStyle(document.body).backgroundColor'),theme==='dark'?'rgb(17, 37, 33)':'rgb(245, 244, 239)');
    assert.match(await evaluate('document.getElementById("theme").getAttribute("aria-label")'),theme==='dark'?/light/:/dark/);
  }
  // Exercise both directions using actual navigation controls, in both themes.
  for(const theme of ['dark','light']){
    if(await evaluate('document.documentElement.classList.contains("dark")')!==(theme==='dark'))await click('theme');
    assert.equal(await evaluate('document.getElementById("back-to-majlis").textContent.trim()'),'← Back to Majlis');
    assert.ok(await evaluate('document.getElementById("back-to-majlis").getBoundingClientRect().top < document.querySelector(".heading").getBoundingClientRect().top'));
    await click('back-to-majlis');await until(dashboardReady);await assertTheme(theme);
    await click('microphone-test-link');await until(microphoneReady);await assertTheme(theme);
    await pointerClick('header .brand',true);await until(dashboardReady);await assertTheme(theme);
    await reloadDashboard();await assertTheme(theme);
    await click('microphone-test-link');await until(microphoneReady);await assertTheme(theme);
    const themeShot=await call('Page.captureScreenshot',{format:'png'});await writeFile(`artifacts/microphone-test-${theme}.png`,Buffer.from(themeShot.data,'base64'));
  }
  console.log('PASS both themes persist through Back, logo, dashboard/test navigation and reload before stylesheet parsing');
  // Leave the microphone test while capture is active and observe actual pagehide cleanup.
  await evaluate('document.getElementById("test-consent").checked=true;document.getElementById("test-consent").dispatchEvent(new Event("change",{bubbles:true}))');await click('test-start');await until('document.getElementById("audio-level").textContent.includes("dBFS")');
  const reportCount=cleanupReports.length;await click('back-to-majlis');await until(dashboardReady);await delay(100);
  assert.ok(cleanupReports.slice(reportCount).some(r=>r.path==='/microphone-test'&&r.stoppedTracks>0),JSON.stringify(cleanupReports.slice(reportCount)));console.log('PASS Back safely stops an active microphone test on page exit');
  // Unsaved notes: cancelling the native warning preserves the page, accepting it leaves safely.
  await evaluate('document.getElementById("retention").value="notes";document.getElementById("retention").dispatchEvent(new Event("change"))');await click('start');await until('document.getElementById("captions").textContent.includes("quarterly")');await click('stop');
  const promptsBefore=beforeUnloadPrompts;beforeUnloadChoice=false;
  await click('microphone-test-link');await delay(200);
  assert.ok(beforeUnloadPrompts>promptsBefore);assert.equal(await evaluate('location.pathname'),'/');assert.equal(await evaluate('document.getElementById("copy-transcript").disabled'),false);
  beforeUnloadChoice=true;await click('microphone-test-link');await until(microphoneReady);await assertTheme('light');
  await click('back-to-majlis');await until(dashboardReady);assert.equal(await evaluate('document.getElementById("captions").textContent'),'');assert.equal(await evaluate('document.getElementById("copy-transcript").disabled'),true);
  assert.deepEqual(await evaluate('Object.entries(localStorage)'),[['majlis.theme','light']]);assert.equal(await evaluate('sessionStorage.length'),0);console.log('PASS unsaved-notes navigation warning supports cancel/leave and stores no meeting data');
  // Regression: real pointer activation, not HTMLElement.click(), must work in both themes.
  async function pointerClick(id,selector=false){const point=await evaluate(`(()=>{const e=document.${selector?'querySelector':'getElementById'}(${JSON.stringify(id)});e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2};})()`);await call('Input.dispatchMouseEvent',{type:'mousePressed',...point,button:'left',clickCount:1});await call('Input.dispatchMouseEvent',{type:'mouseReleased',...point,button:'left',clickCount:1});}
  async function reloadMic(){const previous=await evaluate('window.documentToken');await call('Page.reload');await until('window.documentToken!=='+JSON.stringify(previous)+'&&'+microphoneReady);}
  function contrast(foreground,background){const luminance=value=>{const rgb=value.match(/[0-9.]+/g).slice(0,3).map(Number).map(x=>{x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;});return rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722;};const a=luminance(foreground),b=luminance(background);return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);}
  const regressionCalls=providerCalls,buttonStates=[];
  for(const theme of ['light','dark']){
    if(await evaluate('document.documentElement.classList.contains("dark")')!==(theme==='dark'))await click('theme');
    await pointerClick('microphone-test-link');await until(microphoneReady);await assertTheme(theme);
    for(const source of ['dashboard navigation','reload']){
      if(source==='reload')await reloadMic();
      if(await evaluate('document.getElementById("test-consent").checked'))await pointerClick('test-consent');
      assert.equal(await evaluate('document.getElementById("test-start").matches(":disabled")'),true);assert.equal(await evaluate('document.getElementById("synthetic-start").disabled'),false);
      const callsBefore=await evaluate('window.micCalls');await pointerClick('test-consent');
      if(source==='reload'){await evaluate('document.getElementById("test-start").disabled=true;window.dispatchEvent(new PageTransitionEvent("pageshow",{persisted:true}))');assert.equal(await evaluate('document.getElementById("test-start").disabled'),false);}
      const state=await evaluate(`(()=>{const b=document.getElementById('test-start'),style=getComputedStyle(b),r=b.getBoundingClientRect();return {checked:document.getElementById('test-consent').checked,disabled:b.disabled,effectiveDisabled:b.matches(':disabled'),opacity:style.opacity,foreground:style.color,background:style.backgroundColor,hitTarget:document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)?.id,meter:document.getElementById('audio-level').textContent};})()`);
      assert.equal(state.checked,true);assert.equal(state.disabled,false);assert.equal(state.effectiveDisabled,false);assert.equal(state.opacity,'1');assert.equal(state.hitTarget,'test-start');assert.ok(contrast(state.foreground,state.background)>=4.5);assert.equal(await evaluate('window.micCalls'),callsBefore);
      await pointerClick('test-start');await until('document.getElementById("audio-level").textContent.includes("dBFS")');assert.equal(await evaluate('document.getElementById("test-start").disabled && document.getElementById("synthetic-start").disabled'),true);assert.ok(await evaluate('document.getElementById("input-level").value > -70'));
      const stopped=await evaluate('window.stoppedTracks');await pointerClick('test-stop');assert.ok(await evaluate(`window.stoppedTracks>${stopped}`));assert.equal(await evaluate('document.getElementById("audio-level").textContent'),'Off');assert.equal(await evaluate('document.getElementById("test-start").disabled'),false);
      buttonStates.push({theme,source,...state,contrast:contrast(state.foreground,state.background),pointerStarts:true,stopReleases:true});
    }
    await pointerClick('back-to-majlis');await until(dashboardReady);
  }
  await writeFile('artifacts/mic-button-regression.json',JSON.stringify(buttonStates,null,2));console.log('PASS authorised mic-test button enables, has readable contrast and starts via pointer after navigation/reload in both themes');
  await pointerClick('microphone-test-link');await until(microphoneReady);await pointerClick('test-consent');
  await evaluate('window.denyMic=true');await pointerClick('test-start');await until('!document.getElementById("test-start").disabled');assert.match(await evaluate('document.getElementById("message").textContent'),/permission denied/);assert.equal(await evaluate('document.getElementById("synthetic-start").disabled'),false);assert.equal(await evaluate('document.getElementById("audio-level").textContent'),'Off');
  await evaluate('window.denyMic=false;window.holdMic=true;window.releaseMic=null');await pointerClick('test-start');await until('typeof window.releaseMic==="function"');assert.equal(await evaluate('document.getElementById("test-start").disabled && document.getElementById("synthetic-start").disabled && !document.getElementById("test-stop").disabled'),true);assert.match(await evaluate('document.getElementById("test-status").textContent'),/Waiting for browser microphone permission/);
  const stoppedPending=await evaluate('window.stoppedTracks');await pointerClick('test-stop');await evaluate('window.releaseMic();window.holdMic=false');await until(`window.stoppedTracks>${stoppedPending}`);assert.equal(await evaluate('document.getElementById("test-start").disabled'),false);assert.equal(providerCalls,regressionCalls);await pointerClick('back-to-majlis');await until(dashboardReady);console.log('PASS microphone permission denial and cancelled pending permission recover without capture leaks or provider calls');
  // Browser storage may be blocked by policy: theme selection must still work on this page.
  const blocked=await call('Page.addScriptToEvaluateOnNewDocument',{source:"Storage.prototype.getItem=function(){throw new DOMException('Blocked','SecurityError')};Storage.prototype.setItem=function(){throw new DOMException('Blocked','SecurityError')};"});
  await reloadDashboard();await click('theme');assert.equal(await evaluate('document.documentElement.classList.contains("dark")'),true);assert.deepEqual(errors,[]);
  await call('Page.removeScriptToEvaluateOnNewDocument',{identifier:blocked.identifier});console.log('PASS blocked appearance storage does not break the app or current-page theme toggle');
  await reloadDashboard();
  const layouts=[];
  for(const [width,height] of [[1920,1080],[1366,768],[390,844],[320,740]]){
    await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<600});await delay(100);
    for(const theme of ['light','dark']){
      if(await evaluate('document.documentElement.classList.contains("dark")')!==(theme==='dark'))await click('theme');
      const layout=await evaluate(`(()=>{const stage=document.getElementById('caption-stage').getBoundingClientRect(),panel=document.getElementById('translation-panel').getBoundingClientRect(),main=document.querySelector('main'),css=getComputedStyle(main),bar=document.getElementById('control-bar').getBoundingClientRect();return {width:innerWidth,height:innerHeight,captionWidth:stage.width,captionHeight:stage.height,captionTop:stage.top,captionBottom:stage.bottom,visibleHeight:Math.max(0,Math.min(stage.bottom,innerHeight)-Math.max(0,stage.top)),contentWidth:main.clientWidth-parseFloat(css.paddingLeft)-parseFloat(css.paddingRight),pageWidth:document.documentElement.scrollWidth,toolbarBottom:bar.bottom,statusWidth:document.getElementById('status').getBoundingClientRect().width,captionOverflow:getComputedStyle(document.getElementById('caption-stage')).overflowY,advancedHidden:document.getElementById('advanced-panel').hidden,settingsOpen:document.getElementById('session-controls').open,background:getComputedStyle(document.body).backgroundColor};})()`);
      assert.ok(layout.pageWidth<=width);assert.ok(layout.captionWidth>=layout.contentWidth*.98);assert.ok(layout.captionHeight>=240);assert.ok(layout.captionBottom<=height+1);assert.ok(layout.captionTop>=layout.toolbarBottom);assert.ok(layout.statusWidth>35);assert.equal(layout.captionOverflow,'auto');assert.equal(layout.advancedHidden,true);assert.equal(layout.settingsOpen,width>=900);assert.equal(layout.background,theme==='dark'?'rgb(17, 37, 33)':'rgb(245, 244, 239)');
      if(width>=900)assert.ok(layout.visibleHeight>=height*.43);
      layouts.push({...layout,theme});const shot=await call('Page.captureScreenshot',{format:'png'});await writeFile(`artifacts/captions-${width}-${theme}.png`,Buffer.from(shot.data,'base64'));
    }
  }
  await writeFile('artifacts/layout-measurements.json',JSON.stringify(layouts,null,2));console.log('PASS full-width viewport captions at desktop/laptop/mobile sizes in both themes without horizontal scrolling');
  // Native settings disclosure and Advanced keyboard behaviour remain accessible on narrow screens.
  await evaluate('document.getElementById("session-controls").querySelector("summary").click()');assert.equal(await evaluate('document.getElementById("session-controls").open'),true);await evaluate('document.getElementById("session-controls").querySelector("summary").click()');
  await evaluate('document.getElementById("advanced-toggle").focus()');assert.equal(await evaluate('document.activeElement.id'),'advanced-toggle');await call('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13,text:'\r',unmodifiedText:'\r'});await call('Input.dispatchKeyEvent',{type:'keyUp',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});await until('!document.getElementById("advanced-panel").hidden');assert.equal(await evaluate('document.getElementById("advanced-toggle").getAttribute("aria-expanded")'),'true');
  assert.ok(await evaluate('document.getElementById("enhancement").getBoundingClientRect().height>0 && document.getElementById("calibrate").getBoundingClientRect().height>0'));
  await evaluate('document.getElementById("enhancement").focus()');await call('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});assert.equal(await evaluate('document.getElementById("advanced-panel").hidden'),true);assert.equal(await evaluate('document.activeElement.id'),'advanced-toggle');assert.deepEqual(errors,[]);console.log('PASS mobile settings disclosure and keyboard-accessible Advanced Settings preserve all audio controls');


} finally { socket?.close(); browser?.kill('SIGTERM'); app.closeAllConnections(); await new Promise(r => app.close(r)); await delay(250); await rm(profile, { recursive: true, force: true }); }
