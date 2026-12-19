// Bounded SSE parser shared by server provider streams and browser translation streams.
export async function* jsonEvents(body){
  const reader=body.getReader(),decoder=new TextDecoder();let buffer='';
  try{for(;;){const {value,done}=await reader.read();buffer=(buffer+decoder.decode(value,{stream:!done})).replace(/\r\n/g,'\n');if(buffer.length>128000)throw new Error('Event stream exceeded its limit.');let end;while((end=buffer.indexOf('\n\n'))!==-1){const block=buffer.slice(0,end);buffer=buffer.slice(end+2);const data=block.split('\n').filter(l=>l.startsWith('data:')).map(l=>l.slice(5).trimStart()).join('\n');if(data==='[DONE]')return;if(data)yield JSON.parse(data);}if(done){if(buffer.trim())throw new Error('Incomplete event stream.');return;}}}finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}
