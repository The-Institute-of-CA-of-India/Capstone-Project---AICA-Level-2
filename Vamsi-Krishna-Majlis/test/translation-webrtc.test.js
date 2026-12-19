import {test} from 'node:test';
import assert from 'node:assert/strict';
import {TranslationWebRTC,TRANSLATION_CALL_URL} from '../public/translation-webrtc.js';
function fixture(overrides={}){
 const calls=[],captions=[],sources=[],states=[],errors=[];let stops=0,analyses=0,remoteStops=0;
 const track={readyState:'live',stop(){this.readyState='ended';stops++;}};
 const stream={getTracks:()=>[track],getAudioTracks:()=>[track]};
 const remoteTrack={stop(){remoteStops++;}},remote={getTracks:()=>[remoteTrack]};
 const dc={readyState:'connecting',send(){throw new Error('Unexpected general control event');},close(){this.readyState='closed';}};
 const peer={connectionState:'new',createDataChannel(label){assert.equal(label,'oai-events');return dc;},addTrack(t,s){assert.equal(t,track);assert.equal(s,stream);},async createOffer(){return {type:'offer',sdp:'v=0\r\noffer'};},async setLocalDescription(offer){this.localDescription=offer;},async setRemoteDescription(answer){this.remoteDescription=answer;this.connectionState='connected';this.ontrack?.({streams:[remote],track:remoteTrack});dc.readyState='open';dc.onopen?.();},close(){this.connectionState='closed';}};
 const audio={play(){throw new Error('Must never play audio');},pause(){this.paused=true;}};
 const adapter=new TranslationWebRTC({peerFactory:()=>peer,audioFactory:()=>audio,createSecret:async()=>({client_secret:'test-ephemeral-only',expires_at:Math.floor(Date.now()/1000)+60}),fetchImpl:async(url,options)=>{calls.push({url,options});return new Response('v=0\r\nanswer');},onCaption:(...args)=>captions.push(args),onSource:(...args)=>sources.push(args),onState:s=>states.push(s),onError:e=>errors.push(e),stopAnalysis:()=>analyses++,...overrides});
 return {adapter,peer,dc,audio,stream,track,calls,captions,sources,states,errors,get stops(){return stops;},get remoteStops(){return remoteStops;},get analyses(){return analyses;}};
}
test('dedicated WebRTC uses ephemeral SDP endpoint and muted receiver while text continues',async()=>{
 const f=fixture();await f.adapter.connect(f.stream);
 assert.equal(f.calls[0].url,TRANSLATION_CALL_URL);assert.equal(f.calls[0].options.headers.Authorization,'Bearer test-ephemeral-only');assert.equal(f.calls[0].options.headers['Content-Type'],'application/sdp');assert.equal(f.calls[0].options.body,'v=0\r\noffer');assert.equal(f.calls[0].options.redirect,'error');
 assert.equal(f.audio.muted,true);assert.equal(f.audio.volume,0);assert.equal(f.audio.autoplay,false);assert.ok(f.audio.srcObject);assert.equal(f.remoteStops,0);
 for(const e of [{type:'session.input_transcript.delta',event_id:'s',delta:'English cash flow.'},{type:'session.output_transcript.delta',event_id:'t',delta:'التجربة — test'}])f.dc.onmessage({data:JSON.stringify(e)});
 assert.equal(f.sources[0][0],'English cash flow.');assert.equal(f.captions[0][0],'التجربة — test');f.adapter.abort();assert.equal(f.stops,1);assert.equal(f.remoteStops,1);assert.equal(f.audio.srcObject,null);
});
test('WebRTC Stop releases capture synchronously and drains without session.close or hangup',async()=>{
 const f=fixture();await f.adapter.connect(f.stream);const finish=f.adapter.finish({timeoutMs:30});assert.equal(f.track.readyState,'ended');assert.equal(f.peer.connectionState,'connected');f.dc.onmessage({data:JSON.stringify({type:'session.output_transcript.delta',event_id:'late',delta:'Final queued words.'})});assert.deepEqual(await finish,{complete:false});assert.equal(f.peer.connectionState,'closed');assert.equal(f.dc.readyState,'closed');assert.equal(f.captions.at(-1)[2].boundary,'interrupted');assert.equal(f.calls.length,1);
});
test('SDP rejection and malformed answer redact provider details and release microphone',async()=>{
 for(const response of [new Response('private-secret-provider-details',{status:401}),new Response('not SDP')]){const f=fixture({fetchImpl:async()=>response});await assert.rejects(()=>f.adapter.connect(f.stream),/setup failed/);assert.equal(f.stops,1);assert.equal(f.peer.connectionState,'closed');assert.ok(!JSON.stringify(f.adapter).includes('private-secret'));}
});
test('expired ephemeral credential never reaches the calls endpoint',async()=>{let calls=0;const f=fixture({createSecret:async()=>({client_secret:'expired',expires_at:1}),fetchImpl:async()=>{calls++;throw new Error('unexpected');}});await assert.rejects(()=>f.adapter.connect(f.stream),/setup failed/);assert.equal(calls,0);assert.equal(f.stops,1);});
test('Stop during secret creation never posts late SDP or retains a late credential',async()=>{
 let release,entered;const pending=new Promise(r=>release=r),started=new Promise(r=>entered=r);const f=fixture({createSecret:async()=>{entered();await pending;return {client_secret:'late-ephemeral',expires_at:Math.floor(Date.now()/1000)+60};}});const task=f.adapter.connect(f.stream);await started;f.adapter.abort();release();await assert.rejects(()=>task,/cancelled/);assert.equal(f.calls.length,0);assert.equal(f.stops,1);assert.ok(!JSON.stringify(f.adapter).includes('late-ephemeral'));
});
test('completed handshake detaches setup cancellation without aborting a live session',async()=>{const f=fixture(),controller=new AbortController();await f.adapter.connect(f.stream,{signal:controller.signal});controller.abort();assert.equal(f.peer.connectionState,'connected');f.adapter.abort();});
test('connection loss and invalid provider payload stop capture and do not replay',async()=>{const f=fixture();await f.adapter.connect(f.stream);f.peer.connectionState='disconnected';f.peer.onconnectionstatechange();assert.deepEqual(f.errors,['network']);assert.equal(f.stops,1);assert.equal(f.peer.connectionState,'closed');assert.equal(f.calls.length,1);});
test('malformed data-channel events are redacted and shut down capture',async()=>{const f=fixture();await f.adapter.connect(f.stream);f.dc.onmessage({data:'not JSON private speech'});assert.deepEqual(f.errors,['provider_error']);assert.equal(f.stops,1);assert.equal(f.peer.connectionState,'closed');});
