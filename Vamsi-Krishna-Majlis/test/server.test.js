import { test } from 'node:test';
import assert from 'node:assert/strict';
import { scryptSync } from 'node:crypto';
import { once } from 'node:events';
import { createApp, configuration } from '../server.js';
const password = 'test-only-long-password'; const salt = 'a'.repeat(32);
const env = { APP_PASSWORD_HASH: `scrypt:${salt}:${scryptSync(password, salt, 64).toString('hex')}`, SESSION_SECRET: 'test-only-secret-'.repeat(4), APP_ORIGIN: 'http://localhost:3000' };
async function fixture(t, overrides = {}, dependencies = {}) {
  const config = { ...configuration(env), ...overrides }; const server = createApp(config, dependencies); server.listen(0, '127.0.0.1'); await once(server, 'listening');
  t.after(() => { server.closeAllConnections(); server.close(); });
  const base = `http://127.0.0.1:${server.address().port}`; let cookie = '';
  const request = (path, data, extra = {}) => fetch(base + path, { method: data === undefined ? 'GET' : 'POST', headers: { origin: config.origin, cookie, 'content-type': 'application/json', ...extra }, body: data === undefined ? undefined : JSON.stringify(data) });
  async function login() { const response = await request('/api/login', { password }); assert.equal(response.status, 200); cookie = response.headers.get('set-cookie').split(';')[0]; return response; }
  return { request, login, base, config };
}
test('configuration fails closed, requires HTTPS for production', () => {
  assert.throws(() => configuration({}), /PASSWORD/); assert.throws(() => configuration({ ...env, SESSION_SECRET: 'short' }), /SECRET/);
  assert.throws(() => configuration({ ...env, NODE_ENV: 'production' }), /HTTPS/);
});
test('login, session, logout and API-key non-disclosure', async t => {
  const f = await fixture(t, { apiKey: 'never-return-this-key' });
  assert.equal((await f.request('/api/call', {})).status, 401);
  assert.equal((await f.request('/api/login', { password: 'wrong' })).status, 401);
  const login = await f.login(); assert.match(login.headers.get('set-cookie'), /HttpOnly; SameSite=Strict/);
  const session = await f.request('/api/session'); const text = await session.text(); assert.ok(!text.includes('never-return')); assert.equal(JSON.parse(text).authenticated, true);
  assert.equal((await f.request('/api/logout', {})).status, 200); assert.equal((await (await f.request('/api/session')).json()).authenticated, false);
});
test('production cookie is Secure and security headers are present', async t => {
  const f = await fixture(t, { production: true, origin: 'https://private.example' }); const res = await f.login(); assert.match(res.headers.get('set-cookie'), /Secure/);
  assert.ok(res.headers.get('strict-transport-security')); assert.match(res.headers.get('content-security-policy'), /frame-ancestors 'none'/);
  assert.equal(res.headers.get('cache-control'), 'no-store');
});
test('rejects foreign origins, oversized bodies, invalid JSON, forged cookies and arbitrary paths', async t => {
  const f = await fixture(t);
  assert.equal((await f.request('/api/login', { password }, { origin: 'https://evil.example' })).status, 403);
  assert.equal((await f.request('/api/login', { password: 'x'.repeat(3000) })).status, 413);
  assert.equal((await fetch(f.base + '/api/login', { method: 'POST', headers: { origin: f.config.origin }, body: '{' })).status, 400);
  assert.equal((await (await f.request('/api/session', undefined, { cookie: 'majlis=forged.signature' })).json()).authenticated, false);
  assert.equal((await f.request('/server.js')).status, 404); assert.equal((await f.request('/.env')).status, 404);
});
test('five attempts trigger a bounded global login throttle', async t => {
  let time = 0; const f = await fixture(t, {}, { now: () => time });
  for (let n = 0; n < 5; n++) assert.equal((await f.request('/api/login', { password: 'wrong' })).status, 401);
  assert.equal((await f.request('/api/login', { password })).status, 429); time = 900001; await f.login();
});
test('expired sessions cannot create calls', async t => {
  let time = 0; const f = await fixture(t, {}, { now: () => time }); await f.login(); time = 8 * 3600_000;
  assert.equal((await f.request('/api/stop', {})).status, 401);
});
test('live mode is disabled without a key', async t => {
  const f = await fixture(t); await f.login(); assert.equal((await f.request('/api/call', {})).status, 503);
});
test('authorised call uses text-only interpretation; one call limit; stop hangs up', async t => {
  const calls = []; const f = await fixture(t, { apiKey: 'server-secret' }, { fetchImpl: async (url, options) => {
    calls.push({ url, options }); if (url.endsWith('/hangup')) return new Response(null, { status: 200 });
    return new Response('v=0\r\nanswer', { status: 201, headers: { location: '/v1/realtime/calls/rtc_test' } });
  } }); await f.login();
  const input = { authorised: true, profile: 'kw', sdp: 'v=0\r\noffer' };
  assert.equal((await f.request('/api/call', { ...input, authorised: false })).status, 400); assert.equal(calls.length, 0);
  const response = await f.request('/api/call', input); assert.equal(response.status, 200); assert.equal((await response.json()).sdp, 'v=0\r\nanswer');
  const session = JSON.parse(calls[0].options.body.get('session')); assert.deepEqual(session.output_modalities, ['text']); assert.match(session.instructions, /Kuwaiti/); assert.match(session.instructions, /basis points/); assert.equal(session.audio.input.turn_detection.create_response, false);
  assert.equal(calls[0].options.headers.Authorization, 'Bearer server-secret');
  assert.equal((await f.request('/api/call', input)).status, 409);
  await f.request('/api/stop', {}); assert.ok(calls[1].url.endsWith('/rtc_test/hangup'));
});
test('upstream errors are redacted and retry is possible', async t => {
  const f = await fixture(t, { apiKey: 'secret' }, { fetchImpl: async () => new Response('private provider diagnostic secret', { status: 401 }) }); await f.login();
  for (let n = 0; n < 2; n++) { const res = await f.request('/api/call', { authorised: true, profile: 'gulf', sdp: 'v=0' }); assert.equal(res.status, 502); assert.ok(!(await res.text()).includes('private provider')); }
});
test('Stop during pending setup terminates a late provider call', async t => {
  let release, entered; const pending = new Promise(r => { release = r; }); const started = new Promise(r => { entered = r; }); let hungUp = false;
  const f = await fixture(t, { apiKey: 'secret' }, { fetchImpl: async url => {
    if (url.endsWith('/hangup')) { hungUp = true; return new Response(null, { status: 200 }); }
    entered(); await pending; return new Response('v=0', { headers: { location: '/v1/realtime/calls/rtc_late' } });
  } }); await f.login(); const req = f.request('/api/call', { authorised: true, profile: 'ar', sdp: 'v=0' }); await started;
  await f.request('/api/stop', {}); release(); assert.equal((await req).status, 409); assert.equal(hungUp, true);
});
test('server call timeout terminates unattended sessions', async t => {
  let terminate; const terminated = new Promise(r => { terminate = r; });
  const f = await fixture(t, { apiKey: 'secret' }, { maxCallMs: 20, fetchImpl: async url => { if (url.endsWith('/hangup')) { terminate(); return new Response(null, { status: 200 }); } return new Response('v=0', { headers: { location: '/v1/realtime/calls/rtc_timed' } }); } }); await f.login();
  assert.equal((await f.request('/api/call', { authorised: true, profile: 'kw', sdp: 'v=0' })).status, 200); await terminated;
});
test('boardroom settings are bounded and passed to the provider', async t => {
  let upstream;
  const f = await fixture(t, {apiKey:'test-only-key'}, {fetchImpl: async (_, options) => { upstream=JSON.parse(options.body.get('session')); return new Response('v=0', {headers:{location:'/v1/realtime/calls/rtc_audio'}}); }}); await f.login();
  const input={authorised:true,profile:'kw',sdp:'v=0'};
  assert.equal((await f.request('/api/call',{...input,sensitivity:'anything'})).status,400);
  assert.equal((await f.request('/api/call',{...input,enhancement:'anything'})).status,400);
  assert.equal((await f.request('/api/call',{...input,sensitivity:'quiet',enhancement:'off'})).status,200);
  assert.equal(upstream.audio.input.turn_detection.threshold,.35); assert.equal(upstream.audio.input.noise_reduction,null);
  assert.match(upstream.instructions,/Never infer speech from silence/);
});
test('microphone test and shared audio module are served without adding an audio upload endpoint', async t => {
  const f=await fixture(t); const page=await f.request('/microphone-test'); assert.equal(page.status,200); assert.match(await page.text(),/local test|local analysis|Local analysis/);
  const module=await f.request('/audio.js'); assert.equal(module.status,200); assert.match(module.headers.get('content-type'),/javascript/);
  await f.login(); assert.equal((await f.request('/api/audio',{})).status,404);
});
test('a dedicated translation model cannot be silently sent to the old interpreter endpoint', async t => {
 let calls=0;const f=await fixture(t,{apiKey:'test-only-key',model:'gpt-realtime-translate'},{fetchImpl:async()=>{calls++;throw new Error('must not call');}});await f.login();
 assert.equal((await (await f.request('/api/session')).json()).liveAvailable,false);
 const res=await f.request('/api/call',{authorised:true,profile:'kw',sdp:'v=0'});assert.equal(res.status,503);assert.match((await res.json()).error,/separate API adapter/);assert.equal(calls,0);
});
test('bilingual session enables independent Arabic-English transcription without auto responses',async t=>{
 let session;const f=await fixture(t,{apiKey:'test-key'},{fetchImpl:async(_,options)=>{session=JSON.parse(options.body.get('session'));return new Response('v=0',{headers:{location:'/v1/realtime/calls/rtc_bilingual'}});}});await f.login();
 assert.equal((await f.request('/api/call',{authorised:true,profile:'kw',sdp:'v=0',workflow:'bilingual'})).status,200);
 assert.deepEqual(session.audio.input.transcription.languages,['ar','en']);assert.equal(session.audio.input.transcription.model,'gpt-live-transcribe');assert.equal(session.audio.input.turn_detection.create_response,false);
});
test('translation requires an active authorised bilingual call and Stop cancels processing',async t=>{
 let started,aborted=false;const pending=new Promise(r=>{started=r;});
 const f=await fixture(t,{apiKey:'test-key'},{fetchImpl:async(url,options)=>{
  if(url.includes('/chat/completions')){started();return await new Promise((resolve,reject)=>options.signal.addEventListener('abort',()=>{aborted=true;reject(new Error('aborted'));},{once:true}));}
  return url.endsWith('/hangup')?new Response(null,{status:200}):new Response('v=0',{headers:{location:'/v1/realtime/calls/rtc_cancel'}});
 }});await f.login();assert.equal((await f.request('/api/translate',{source:'مرحبا',authorised:true})).status,409);
 await f.request('/api/call',{authorised:true,profile:'kw',sdp:'v=0',workflow:'bilingual'});
 assert.equal((await f.request('/api/translate',{source:'مرحبا'})).status,400);
 const request=f.request('/api/translate',{source:'مرحبا',authorised:true});await pending;await f.request('/api/stop',{});assert.equal((await request).status,502);assert.equal(aborted,true);
});
test('AI notes require explicit consent and reject ungrounded financial facts',async t=>{
 let calls=0;const f=await fixture(t,{apiKey:'test-key'},{fetchImpl:async(_,options)=>{calls++;const data=JSON.parse(options.body);assert.equal(data.response_format.type,'json_schema');assert.equal(data.store,false);return new Response(JSON.stringify({choices:[{finish_reason:'stop',message:{content:JSON.stringify({topics:[],figures:[{text:'Revenue is 99 percent.',reference:'T0001',quote:'Revenue is 12 percent.'}],conclusions:[],decisions:[],unresolved:[],followUps:[],actions:[]})}}]}));}});await f.login();
 const entries=[{id:'T0001',text:'Revenue is 12 percent.',source:'',at:'2026-11-02T10:00:00Z'}];
 assert.equal((await f.request('/api/notes',{entries,mode:'notes'})).status,400);assert.equal(calls,0);
 const res=await f.request('/api/notes',{entries,mode:'notes',authorised:true});assert.equal(res.status,200);const body=await res.json();assert.equal(body.draft.figures.length,0);assert.equal(body.rejected,1);
 assert.equal((await f.request('/api/notes',{entries:[...entries,...entries],mode:'notes',authorised:true})).status,400);
});
test('explicit Clear/cancel aborts pending AI work and does not retain a server transcript',async t=>{
 let entered,aborted=false;const started=new Promise(r=>entered=r);
 const f=await fixture(t,{apiKey:'test-key'},{fetchImpl:async(_,options)=>{entered();return await new Promise((resolve,reject)=>options.signal.addEventListener('abort',()=>{aborted=true;reject(new Error('cancel'));},{once:true}));}});await f.login();
 const request=f.request('/api/notes',{mode:'notes',authorised:true,entries:[{id:'T0001',text:'Synthetic content',at:'2026-11-02T10:00:00Z'}]});await started;await f.request('/api/notes/cancel',{});assert.equal((await request).status,502);assert.equal(aborted,true);
 const session=await(await f.request('/api/session')).text();assert.ok(!session.includes('Synthetic content'));assert.ok(!session.includes('entries'));
});

test('streamed Arabic route keeps origin/session/consent/active-call checks and redacts provider errors',async t=>{
 const {jsonEvents}=await import('../public/event-stream.js');let calls=0;
 const f=await fixture(t,{apiKey:'server-only'},{fetchImpl:async(url)=>{calls++;if(url.endsWith('/hangup'))return new Response(null,{status:200});if(url.endsWith('/calls'))return new Response('v=0',{headers:{location:'/v1/realtime/calls/rtc_stream'}});return new Response('private secret error',{status:403});}});
 const input={source:'الإيرادات 12 بالمئة',authorised:true};assert.equal((await f.request('/api/translate/stream',input)).status,401);await f.login();assert.equal((await f.request('/api/translate/stream',input)).status,409);assert.equal(calls,0);
 await f.request('/api/call',{authorised:true,sdp:'v=0',profile:'kw',workflow:'bilingual'});assert.equal((await f.request('/api/translate/stream',{...input,authorised:false})).status,400);assert.equal((await f.request('/api/translate/stream',input,{origin:'https://evil.example'})).status,403);
 const response=await f.request('/api/translate/stream',input);assert.match(response.headers.get('content-type'),/text\/event-stream/);const events=[];for await(const event of jsonEvents(response.body))events.push(event);assert.deepEqual(events,[{type:'error',code:'translation_unavailable'}]);assert.ok(!JSON.stringify(events).includes('secret'));
});
test('Stop cancels an in-flight streaming text request and releases its task lock',async t=>{
 const {jsonEvents}=await import('../public/event-stream.js');let aborted=false;
 const f=await fixture(t,{apiKey:'test-only'},{fetchImpl:async(url,options)=>{
 if(url.endsWith('/hangup'))return new Response(null,{status:200});if(url.endsWith('/calls'))return new Response('v=0',{headers:{location:'/v1/realtime/calls/rtc_stream'}});
 return new Response(new ReadableStream({start(c){c.enqueue(new TextEncoder().encode('data: {"choices":[{"delta":{"content":"Tentative "}}]}\n\n'));options.signal.addEventListener('abort',()=>{aborted=true;c.error(new Error('cancelled'));},{once:true});}}));
 }});await f.login();await f.request('/api/call',{authorised:true,sdp:'v=0',profile:'kw',workflow:'bilingual'});
 const response=await f.request('/api/translate/stream',{source:'مرحبا',authorised:true});const iterator=jsonEvents(response.body);assert.deepEqual((await iterator.next()).value,{type:'delta',delta:'Tentative '});await f.request('/api/stop',{});assert.equal(aborted,true);assert.equal((await iterator.next()).value.type,'error');await iterator.return();
 assert.equal((await f.request('/api/translate/stream',{source:'مرحبا',authorised:true})).status,409);
});

test('dedicated secret endpoint enforces authentication, consent, origin and server-side protocol',async t=>{
 const calls=[];const f=await fixture(t,{apiKey:'permanent-test-only'},{fetchImpl:async(url,options)=>{calls.push({url,options});return new Response(JSON.stringify({value:'short-lived-test-value',expires_at:Math.floor(Date.now()/1000)+60,session:{private:'must not return'}}));}});
 const input={authorised:true,enhancement:'far_field'};
 assert.equal((await f.request('/api/translation/session',input)).status,401);await f.login();assert.equal((await f.request('/api/translation/session',{...input,authorised:false})).status,400);assert.equal((await f.request('/api/translation/session',input,{origin:'https://evil.example'})).status,403);assert.equal(calls.length,0);
 const res=await f.request('/api/translation/session',input);assert.equal(res.status,200);assert.equal(res.headers.get('cache-control'),'no-store');const value=await res.json();assert.deepEqual(Object.keys(value).sort(),['client_secret','expires_at']);assert.equal(value.client_secret,'short-lived-test-value');assert.equal((await(await f.request('/api/session')).json()).translationActive,true);assert.ok(!JSON.stringify(value).includes('permanent'));assert.ok(!JSON.stringify(value).includes('must not'));
 assert.equal(calls[0].url,'https://api.openai.com/v1/realtime/translations/client_secrets');assert.equal(calls[0].options.headers.Authorization,'Bearer permanent-test-only');const request=JSON.parse(calls[0].options.body);assert.deepEqual(request,{expires_after:{anchor:'created_at',seconds:60},session:{model:'gpt-realtime-translate',audio:{input:{noise_reduction:{type:'far_field'},transcription:{model:'gpt-realtime-whisper'}},output:{language:'en'}}}});
 assert.equal((await f.request('/api/translation/session',input)).status,409);assert.equal((await f.request('/api/call',{authorised:true,profile:'kw',sdp:'v=0'})).status,409);
 const stop=await(await f.request('/api/stop',{})).json();assert.equal(stop.terminationMethod,'browser_webrtc');assert.equal(stop.providerTerminationConfirmed,null);assert.equal((await(await f.request('/api/session')).json()).translationActive,false);assert.equal(calls.length,1);
});
test('dedicated failures are redacted, no-key is blocked and mint retry rate is bounded',async t=>{
 const noKey=await fixture(t);await noKey.login();assert.equal((await noKey.request('/api/translation/session',{authorised:true,enhancement:'off'})).status,503);
 const f=await fixture(t,{apiKey:'test-only'},{fetchImpl:async()=>new Response('provider-private-key-diagnostics',{status:403})});await f.login();for(let i=0;i<3;i++){const response=await f.request('/api/translation/session',{authorised:true,enhancement:'off'});assert.equal(response.status,502);assert.ok(!(await response.text()).includes('private-key'));}assert.equal((await f.request('/api/translation/session',{authorised:true,enhancement:'off'})).status,429);
});
test('Stop during dedicated secret mint never returns a late usable value or invokes generic hangup',async t=>{
 let release,entered;const pending=new Promise(r=>release=r),started=new Promise(r=>entered=r);const calls=[];
 const f=await fixture(t,{apiKey:'test-only'},{fetchImpl:async(url)=>{calls.push(url);entered();await pending;return new Response(JSON.stringify({value:'late-temporary-value',expires_at:Math.floor(Date.now()/1000)+60}));}});await f.login();const request=f.request('/api/translation/session',{authorised:true,enhancement:'off'});await started;await f.request('/api/stop',{});release();const res=await request;assert.equal(res.status,409);assert.ok(!(await res.text()).includes('late-temporary-value'));assert.equal(calls.length,1);
});
