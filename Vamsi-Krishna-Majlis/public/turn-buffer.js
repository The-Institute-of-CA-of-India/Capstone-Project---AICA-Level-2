// Hold out-of-order transcription events until commit establishes speech order.
export class TurnBuffer {
  constructor({clock=()=>performance.now(),timeoutMs=12000,limit=50}={}){Object.assign(this,{clock,timeoutMs,limit});this.turns=new Map();this.order=[];this.finished=new Set();}
  commit(id,extra={}){if(this.finished.has(id))return null;let turn=this.turns.get(id);if(turn?.committed)return turn;if(!turn){if(this.turns.size>=this.limit)throw new Error('Recognition backlog reached its limit.');turn={id,created:this.clock()};this.turns.set(id,turn);}Object.assign(turn,extra,{committed:true});this.order.push(id);return turn;}
  result(id,source,failed=false){if(this.finished.has(id))return false;let turn=this.turns.get(id);if(!turn){if(this.turns.size>=this.limit)throw new Error('Recognition backlog reached its limit.');turn={id,created:this.clock()};this.turns.set(id,turn);}if(turn.complete)return false;Object.assign(turn,{source,failed,complete:true});return true;}
  take(){const turn=this.turns.get(this.order[0]);if(!turn)return null;if(!turn.complete&&this.clock()-turn.created<this.timeoutMs)return null;if(!turn.complete)Object.assign(turn,{complete:true,failed:true,timedOut:true});this.order.shift();this.turns.delete(turn.id);this.finished.add(turn.id);if(this.finished.size>5000)this.finished.delete(this.finished.values().next().value);return turn;}
  expireOrphans(){let count=0;for(const [id,turn] of this.turns)if(!turn.committed&&this.clock()-turn.created>=this.timeoutMs){this.turns.delete(id);count++;}return count;}
  clear(){this.turns.clear();this.order.length=0;this.finished.clear();}
}
