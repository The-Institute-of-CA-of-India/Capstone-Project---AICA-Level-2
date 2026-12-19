import {test} from 'node:test';
import assert from 'node:assert/strict';
import {LiveDiagnostics} from '../public/live-diagnostics.js';
import {TurnBuffer} from '../public/turn-buffer.js';
import {TranslationStream,translationSession} from '../public/translation-stream.js';
import {assessLiveTurn} from '../public/audio.js';
import {jsonEvents} from '../public/event-stream.js';
import {streamTranslation} from '../meeting-ai.js';

test('diagnostics measure timings without retaining arbitrary speech, payloads or errors',()=>{
 let now=0;const d=new LiveDiagnostics(()=>now);now=200;d.captured();d.frame({db:-28,transcript:'confidential',audio:'secret'});d.setConnection('Listening');
 for(let i=0;i<20;i++){d.speechStart('id'+i);now+=2000+i*10;d.fragment('id'+i);d.visible('id'+i);now+=300;d.complete('id'+i);}
 d.reject('arbitrary secret');d.error('timeout');const snapshot=d.snapshot();assert.equal(snapshot.samples,20);assert.equal(snapshot.captureMs,200);assert.equal(snapshot.firstVisibleMs,2200);assert.equal(snapshot.firstTranslationFragmentMs,2200);assert.equal(snapshot.firstCaptionMedianMs,2090);assert.equal(snapshot.firstCaptionP95Ms,2180);assert.equal(snapshot.completionMedianMs,2390);assert.equal(snapshot.errors,1);assert.deepEqual(snapshot.rejected,{timeout:1});assert.ok(!JSON.stringify(snapshot).includes('confidential'));assert.ok(!JSON.stringify(snapshot).includes('secret'));d.reset();assert.equal(d.snapshot().samples,0);
});
test('p95 is withheld for insufficient samples and diagnostic memory stays bounded',()=>{let now=0;const d=new LiveDiagnostics(()=>now);d.speechStart('one');now=1000;d.visible('one');assert.equal(d.snapshot().firstCaptionP95Ms,null);for(let i=0;i<200;i++)d.speechStart(i);assert.ok(d.turns.size<=100);});
test('source results arriving before commit retain their later established order',()=>{const q=new TurnBuffer();q.result('b','English');q.result('a','إيرادات');q.commit('a');q.commit('b');assert.equal(q.take().source,'إيرادات');assert.equal(q.take().source,'English');assert.equal(q.take(),null);});
test('missing source turn times out and cannot permanently block subsequent Arabic/English turns',()=>{let now=0;const q=new TurnBuffer({clock:()=>now});q.commit('missing');q.commit('next');q.result('next','التدفق النقدي');assert.equal(q.take(),null);now=12001;assert.equal(q.take().timedOut,true);assert.equal(q.take().source,'التدفق النقدي');q.clear();assert.equal(q.turns.size,0);});
test('source duplicate completions and bounded orphan results do not duplicate or grow without limit',()=>{let now=0;const q=new TurnBuffer({clock:()=>now,limit:2});assert.equal(q.result('a','first'),true);assert.equal(q.result('a','second'),false);q.result('b','other');assert.throws(()=>q.result('c','overflow'),/limit/);now=13000;q.expireOrphans();assert.equal(q.turns.size,0);});
test('live quality policy warns on audible uncertainty, blocks silence/clipping/calibrated noise',()=>{
 const audible={db:-52,snr:null,clipRatio:0,speechLike:false};assert.equal(assessLiveTurn(Array(8).fill(audible)).allow,true);assert.equal(assessLiveTurn(Array(8).fill(audible)).warning,true);
 for(const frame of [{...audible,db:-90},{...audible,clipRatio:.5},{...audible,snr:2}])assert.equal(assessLiveTurn(Array(8).fill(frame)).allow,false);assert.equal(assessLiveTurn([]).code,'missing_measurements');
});
test('dedicated session config targets English without unsupported dialect/VAD/prompt settings',()=>{assert.deepEqual(translationSession(),{model:'gpt-realtime-translate',audio:{input:{noise_reduction:{type:'far_field'}},output:{language:'en'}}});const c=translationSession({sourceModel:'gpt-live-transcribe',enhancement:'off'});assert.equal(c.audio.input.transcription.model,'gpt-live-transcribe');assert.equal(c.audio.input.noise_reduction,null);assert.ok(!JSON.stringify(c).includes('instructions'));});
test('dedicated append-only deltas preserve same-time fragments, dedupe event IDs and drain final output',()=>{
 const captions=[],source=[],sent=[];let closed=false;const p=new TranslationStream({send:e=>sent.push(e),onCaption:(...e)=>captions.push(e),onSource:s=>source.push(s),onClosed:()=>closed=true});
 p.receive({type:'session.output_transcript.delta',event_id:'a',elapsed_ms:200,delta:'Revenue '});p.receive({type:'session.output_transcript.delta',event_id:'a',elapsed_ms:200,delta:'Revenue '});p.receive({type:'session.output_transcript.delta',event_id:'b',elapsed_ms:200,delta:'is 2.4 million KWD.'});assert.equal(captions.at(-1)[0],'Revenue is 2.4 million KWD.');assert.equal(captions.at(-1)[1],false);
 p.receive({type:'session.input_transcript.delta',event_id:'source',delta:'الإيرادات'});assert.equal(source[0],'الإيرادات');p.finish();p.finish();assert.deepEqual(sent,[{type:'session.close'}]);p.receive({type:'session.output_transcript.delta',event_id:'c',delta:' Not dollars.'});p.receive({type:'session.closed',event_id:'end'});assert.equal(captions.at(-1)[0],'Revenue is 2.4 million KWD. Not dollars.');assert.equal(captions.at(-1)[1],true);assert.equal(closed,true);p.receive({type:'session.output_transcript.delta',event_id:'late',delta:'late'});assert.equal(captions.length,4);
});
test('dedicated display chunks do not silently discard long text; interruption remains labelled',()=>{const outputs=[];const p=new TranslationStream({send:()=>{},onCaption:(...a)=>outputs.push(a)});const text='cash flow '.repeat(1300);p.receive({type:'session.output_transcript.delta',event_id:'a',delta:text});p.abort();assert.equal(outputs.filter(a=>a[1]).map(a=>a[0]).join(''),text);assert.equal(outputs.at(-1)[2].boundary,'interrupted');});
function sse(events,split=7){const text=events.map(e=>'data: '+JSON.stringify(e)+'\r\n\r\n').join('')+'data: [DONE]\r\n\r\n';return new ReadableStream({start(c){const bytes=new TextEncoder().encode(text);for(let i=0;i<bytes.length;i+=split)c.enqueue(bytes.slice(i,i+split));c.close();}});}
test('SSE parser handles fragmented UTF-8 and split CRLF boundaries',async()=>{const result=[];for await(const e of jsonEvents(sse([{delta:'إيرادات ٢٫٤ مليون'}],1)))result.push(e);assert.deepEqual(result,[{delta:'إيرادات ٢٫٤ مليون'}]);});
test('streamed Arabic translation delivers tentative fragments before validated final text',async()=>{
 const deltas=[];let payload;const result=await streamTranslation('المبلغ ٢٫٤ مليون KWD مو دولار',{apiKey:'test-only'},async(_,options)=>{payload=JSON.parse(options.body);return new Response(sse([{choices:[{delta:{content:'The amount is '}}]},{choices:[{delta:{content:'2.4 million KWD, not dollars.'}}]},{choices:[{delta:{},finish_reason:'stop'}]}]));},AbortSignal.timeout(1000),d=>deltas.push(d));assert.equal(payload.store,false);assert.equal(payload.stream,true);assert.equal(deltas.length,2);assert.equal(result.text,'The amount is 2.4 million KWD, not dollars.');
});
test('streamed financial mismatch is explicitly withheld, and truncated output fails',async()=>{
 const provider=text=>async()=>new Response(sse([{choices:[{delta:{content:text}}]},{choices:[{delta:{},finish_reason:'stop'}]}]));
 const result=await streamTranslation('النسبة 12 بالمئة',{apiKey:'test-only'},provider('The ratio is 21 percent.'),undefined,()=>{});assert.match(result.text,/verification/);
 await assert.rejects(()=>streamTranslation('عربي',{apiKey:'test-only'},async()=>new Response(sse([{choices:[{delta:{content:'partial'}}]}])),undefined,()=>{}),/complete/);
});
test('dedicated Stop releases capture before bounded drain, accepts final delta, and times out safely',async()=>{
 let capture=false,transport=false;const p=new TranslationStream({send:()=>{},stopCapture:()=>capture=true,closeTransport:()=>transport=true});const result=p.finish({timeoutMs:20});assert.equal(capture,true);assert.equal(transport,false);assert.deepEqual(await result,{complete:false});assert.equal(transport,true);
});
test('dedicated simulated 30-minute event sequence stays bounded without missing or repeating text',()=>{
 let final='';const p=new TranslationStream({send:()=>{},onCaption:(text,done)=>{if(done)final+=text;}});let expected='';
 for(let i=0;i<9000;i++){const delta=i%3===0?'KWD ':'cash flow ';expected+=delta;p.receive({type:'session.output_transcript.delta',event_id:'e'+i,elapsed_ms:i*200,delta});}p.receive({type:'session.closed',event_id:'end'});assert.equal(final,expected);assert.equal(p.text,'');assert.equal(p.seen.size,0);
});
test('streamed numeric validation rejects sign changes and repeated invented figures',async()=>{
 const provider=text=>async()=>new Response(sse([{choices:[{delta:{content:text}}]},{choices:[{delta:{},finish_reason:'stop'}]}]));
 for(const [source,text] of [['النتيجة -12 بالمئة','The result is 12 percent.'],['المبلغ 2.4 مليون','The amount is 2.4 million, 2.4 million.']]){const result=await streamTranslation(source,{apiKey:'test-only'},provider(text),undefined,()=>{});assert.match(result.text,/verification/);}
});
