// Dedicated Translation protocol, independent of the legacy response.create adapter.
// Transport is injected: WebSocket close events and WebRTC transport close have separate policies.
export function translationSession({enhancement='far_field',sourceModel}={}) {
  return {model:'gpt-realtime-translate',audio:{input:{noise_reduction:enhancement==='off'?null:{type:'far_field'},...(sourceModel?{transcription:{model:sourceModel}}:{})},output:{language:'en'}}};
}
export class TranslationStream {
  constructor({send,onCaption=()=>{},onSource=()=>{},onState=()=>{},onError=()=>{},onClosed=()=>{},stopCapture=()=>{},closeTransport=()=>{}}){Object.assign(this,{send,onCaption,onSource,onState,onError,onClosed,stopCapture,closeTransport});this.seen=new Set();this.text='';this.source='';this.closed=false;this.finishing=false;this.chunks=0;this.sourceChunks=0;}
  receive(event){
    if(this.closed||!event||typeof event.type!=='string')return;
    // elapsed_ms is alignment metadata: multiple legitimate deltas share it.
    if(typeof event.event_id==='string'){if(this.seen.has(event.event_id))return;if(this.seen.size>=100000){this.onError('event_limit');this.abort();return;}this.seen.add(event.event_id);}
    if(event.type==='error'){this.onError('provider_error');return;}
    if(event.type==='session.created'||event.type==='session.updated'){if(!this.finishing)this.onState('Listening');return;}
    if(event.type==='session.input_transcript.delta'&&typeof event.delta==='string'){this.source+=event.delta;while(this.source.length>6000){let cut=this.source.lastIndexOf(' ',6000);if(cut<1)cut=6000;this.onSource(this.source.slice(0,cut),true,{boundary:'display',index:this.sourceChunks++});this.source=this.source.slice(cut);}this.onSource(this.source,false,{boundary:'partial',index:this.sourceChunks});return;}
    if(event.type==='session.output_transcript.delta'&&typeof event.delta==='string'){
      this.onState(this.finishing?'Finishing':'Translating');this.text+=event.delta;
      // Bound display chunks without truncating the stream or inserting spaces.
      while(this.text.length>6000){let cut=this.text.lastIndexOf(' ',6000);if(cut<1)cut=6000;this.onCaption(this.text.slice(0,cut),true,{boundary:'display',index:this.chunks++});this.text=this.text.slice(cut);}
      if(this.text)this.onCaption(this.text,false,{boundary:'partial',index:this.chunks});return;
    }
    // Output audio is deliberately never played. This does not imply text-only billing.
    if(event.type==='session.closed'){this.flush('session_closed');this.closed=true;this.source='';this.seen.clear();this.settle?.({complete:true});this.onClosed();this.closeTransport();}
  }
  flush(boundary='interrupted'){if(this.source){this.onSource(this.source,true,{boundary,index:this.sourceChunks++});this.source='';}if(this.text){this.onCaption(this.text,true,{boundary,index:this.chunks++});this.text='';}}
  finish({timeoutMs=4000,sendClose=true}={}){if(this.finishPromise)return this.finishPromise;if(this.closed)return Promise.resolve({complete:true});if(!Number.isFinite(timeoutMs)||timeoutMs<=0||timeoutMs>10000)throw new Error('Invalid drain deadline.');this.finishing=true;this.stopCapture();this.onState('Finishing');this.finishPromise=new Promise(resolve=>{const timer=setTimeout(()=>{this.onError('drain_timeout');this.abort();},timeoutMs);this.settle=value=>{clearTimeout(timer);resolve(value);};});try{if(sendClose)this.send({type:'session.close'});}catch{this.onError('transport_error');this.abort();}return this.finishPromise;}
  abort(){this.flush('interrupted');this.closed=true;this.source='';this.seen.clear();this.settle?.({complete:false});this.closeTransport();}
}
