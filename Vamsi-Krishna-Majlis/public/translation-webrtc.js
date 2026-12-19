// Wire contract: OpenAI Cookbook browser-translation-demo at 500df203bbf57d5c9151194c5d341afeda235ef3.
// Uses the selected physical microphone. No SDK, PCM conversion, recording or audio playback.
import {TranslationStream} from './translation-stream.js';
export const TRANSLATION_CALL_URL='https://api.openai.com/v1/realtime/translations/calls';
export class TranslationWebRTC {
  constructor({createSecret,fetchImpl=(...args)=>fetch(...args),peerFactory=()=>new RTCPeerConnection(),audioFactory=()=>new Audio(),onCaption,onSource,onState=()=>{},onError=()=>{},onClosed=()=>{},onEvent=()=>{},stopAnalysis=()=>{}}){
    Object.assign(this,{createSecret,fetchImpl,peerFactory,audioFactory,onError,stopAnalysis,onEvent});this.closed=false;
    this.protocol=new TranslationStream({send:()=>{throw new Error('WebRTC does not send WebSocket session.close');},onCaption,onSource,onState,onError,onClosed,stopCapture:()=>this.releaseCapture(),closeTransport:()=>this.closeTransport()});
    this.state=onState;
  }
  releaseCapture(){for(const track of this.stream?.getTracks()||[])if(track.readyState!=='ended')track.stop();this.stream=null;this.stopAnalysis();}
  async connect(stream,{signal}={}){
    if(this.closed||signal?.aborted)throw new Error('Connection cancelled.');
    this.stream=stream;const pc=this.peerFactory();this.peer=pc;const dc=pc.createDataChannel('oai-events');this.channel=dc;
    const fail=()=>{if(!this.closed){this.onError('network');this.abort();}};
    pc.onconnectionstatechange=()=>{if(['failed','disconnected','closed'].includes(pc.connectionState))fail();};
    pc.ontrack=({streams,track})=>{if(this.closed){track?.stop();return;}this.remoteAudio??=this.audioFactory();this.remoteAudio.muted=true;this.remoteAudio.volume=0;this.remoteAudio.autoplay=false;this.remoteAudio.playsInline=true;this.remoteAudio.srcObject=streams[0]||null;};
    dc.onopen=()=>{if(!this.closed){this.ready=true;clearTimeout(this.openTimer);this.state('Listening');}};
    dc.onclose=fail;dc.onerror=fail;
    dc.onmessage=({data})=>{if(this.closed)return;try{if(typeof data!=='string'||data.length>1048576)throw new Error('Invalid event.');const event=JSON.parse(data);this.onEvent(event);this.protocol.receive(event);}catch{this.onError('provider_error');this.abort();}};
    for(const track of stream.getAudioTracks())pc.addTrack(track,stream);
    const cancel=()=>this.abort();signal?.addEventListener('abort',cancel,{once:true});this.detachSignal=()=>signal?.removeEventListener('abort',cancel);
    let credential=null,stage='offer';
    const check=()=>{if(this.closed||signal?.aborted)throw new Error('Connection cancelled.');};
    try{
      const offer=await pc.createOffer();check();await pc.setLocalDescription(offer);check();
      stage='credential';credential=await this.createSecret(signal);check();
      if(typeof credential?.client_secret!=='string'||!Number.isFinite(credential.expires_at)||credential.expires_at*1000<=Date.now())throw new Error('Translation credential expired. Start again.');
      stage='SDP exchange';const response=await this.fetchImpl(TRANSLATION_CALL_URL,{method:'POST',headers:{Authorization:`Bearer ${credential.client_secret}`,'Content-Type':'application/sdp'},body:offer.sdp,signal,redirect:'error'});
      credential=null;check();
      if(!response.ok)throw new Error('Translation WebRTC connection rejected. Check office network, model access and billing.');
      const answer=await response.text();check();
      if(!answer.startsWith('v=0')||answer.length>100000)throw new Error('Unexpected translation WebRTC answer.');
      stage='answer';await pc.setRemoteDescription({type:'answer',sdp:answer});check();
      if(!this.ready)this.openTimer=setTimeout(()=>{this.onError('timeout');this.abort();},15000);
    }catch{const cancelled=this.closed||signal?.aborted;this.abort();throw new Error(cancelled?'Connection cancelled.':`Translation WebRTC setup failed (${stage}). Check model access, short-lived credential expiry and office network.`);}finally{credential=null;this.detachSignal?.();this.detachSignal=null;}
  }
  // Cookbook termination is local dc.close()/pc.close(). Passive drain is bounded;
  // no general-Realtime hangup endpoint or unverified WebRTC control event is sent.
  finish({timeoutMs=4000}={}){return this.protocol.finish({timeoutMs,sendClose:false});}
  abort(){this.releaseCapture();if(!this.protocol.closed)this.protocol.abort();else this.closeTransport();}
  closeTransport(){if(this.closed)return;this.closed=true;clearTimeout(this.openTimer);this.detachSignal?.();this.releaseCapture();
    if(this.channel){this.channel.onopen=this.channel.onclose=this.channel.onerror=this.channel.onmessage=null;this.channel.close();this.channel=null;}
    if(this.peer){this.peer.ontrack=this.peer.onconnectionstatechange=null;this.peer.close();this.peer=null;}
    if(this.remoteAudio){for(const track of this.remoteAudio.srcObject?.getTracks()||[])track.stop();this.remoteAudio.pause();this.remoteAudio.srcObject=null;this.remoteAudio=null;}
  }
}
