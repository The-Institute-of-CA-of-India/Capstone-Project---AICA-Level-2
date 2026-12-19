// Session-memory only. No storage APIs, network requests, recording or automatic export.
export const sections = ['topics','figures','conclusions','decisions','unresolved','followUps'];
export const sectionNames = {topics:'Main topics',figures:'Financial figures and explanations',conclusions:'Key conclusions',decisions:'Decisions and resolutions',unresolved:'Unresolved matters',followUps:'Further discussion'};
export const MAX_TRANSCRIPT_CHARS = 160000;
export class MeetingTranscript {
  constructor() { this.clear(); }
  clear() { this.entries=[];this.startedAt=null;this.characters=0;this.revision=(this.revision||0)+1; }
  add(text,{source='',at=new Date().toISOString(),origin='live',incomplete=false}={}) {
    if (!text.trim()) return;
    const count=text.length+source.length;
    if(this.entries.length>=2000 || this.characters+count>MAX_TRANSCRIPT_CHARS)throw new Error('Meeting Notes memory limit reached. Stop, export your notes, then clear before continuing. No earlier entries were dropped.');
    if(!this.startedAt)this.startedAt=at;
    const entry={id:`T${String(this.entries.length+1).padStart(4,'0')}`,at,text,source,origin,incomplete};
    this.entries.push(entry);this.characters+=count;this.revision++;return entry;
  }
}
export function meetingDate(at=new Date().toISOString(),zone='Asia/Riyadh') {
  const parts=new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(at));
  const part=name=>parts.find(p=>p.type===name).value;return `${part('year')}-${part('month')}-${part('day')}`;
}
export function transcriptText(entries,meta={}) {
  const started=meta.startedAt || entries[0]?.at || new Date().toISOString(),zone=meta.zone||'Asia/Riyadh';
  return [`Majlis — ${meta.title||'Meeting transcript'}`,`Meeting date: ${meetingDate(started,zone)}`,`Started: ${new Date(started).toLocaleString('en-GB',{timeZone:zone})} (${zone})`,`Attendees: ${meta.attendees||'To be confirmed'}`,`Generated from temporary captions. Verify critical amounts and negations.`, '',...entries.flatMap(e=>[
    `[${e.id}] ${new Date(e.at).toLocaleTimeString('en-GB',{timeZone:zone})} · ${e.at}${e.origin==='demo'?' · SCRIPTED DEMO':e.origin==='source'?' · ORIGINAL SPEECH — UNTRANSLATED':''}${e.incomplete?' · INCOMPLETE':''}`,
    e.text,...(e.source&&e.source!==e.text?[`Source: ${e.source}`]:[]),''
  ])].join('\n');
}
const words=s=>s.replace(/\s+/g,' ').trim();
const numbers=s=>(s.match(/[0-9٠-٩]+(?:[.,٫٬][0-9٠-٩]+)*/g)||[]).map(n=>n.replace(/[٠-٩]/g,c=>'٠١٢٣٤٥٦٧٨٩'.indexOf(c)));
export function validateDraft(value,entries) {
  const byId=new Map(entries.map(e=>[e.id,e]));let rejected=0;
  function supported(fact) {
    if(!fact || typeof fact.text!=='string'||fact.text.length>2000||typeof fact.quote!=='string'||!fact.quote.trim()||fact.quote.length>4000||!byId.has(fact.reference)){rejected++;return null;}
    const e=byId.get(fact.reference),evidence=words(e.text+' '+(e.source||'')),quote=words(fact.quote);
    if(!evidence.includes(quote)||numbers(fact.text).some(n=>!numbers(quote).includes(n))){rejected++;return null;}
    return {text:fact.text,reference:fact.reference,quote:fact.quote};
  }
  const draft={};for(const key of sections)draft[key]=(Array.isArray(value?.[key])?value[key]:[]).slice(0,40).map(supported).filter(Boolean);
  draft.actions=(Array.isArray(value?.actions)?value.actions:[]).slice(0,40).flatMap(action=>{
    const fact=supported(action);if(!fact)return [];
    const explicit=name=>typeof action[name]==='string'&&action[name].trim()&&action[name].length<200&&words(fact.quote).includes(words(action[name]))?action[name]:'To be confirmed';
    return [{...fact,owner:explicit('owner'),deadline:explicit('deadline'),status:'To be confirmed'}];
  });
  return {draft,rejected};
}
export function localDraft(entries) {
  // Extractive only: quoted statements, never inferred owners, deadlines or decisions.
  const raw=Object.fromEntries(sections.map(k=>[k,[]]));raw.actions=[];
  for(const e of entries) {
    if(!e.text || /\[unclear\]/i.test(e.text))continue;
    const fact={text:e.text,quote:e.text,reference:e.id};raw.topics.push(fact);
    if(/[0-9٠-٩]|percent|million|KWD|دينار|بالمية/i.test(e.text))raw.figures.push(fact);
    if(/\b(we decided|we agreed|decision:|resolved to)\b/i.test(e.text))raw.decisions.push(fact);
    if(/\b(unresolved|to be confirmed|not decided|open question)\b/i.test(e.text))raw.unresolved.push(fact);
    if(/\b(further discussion|discuss again|review next)\b/i.test(e.text))raw.followUps.push(fact);
    if(/\b(action:|will prepare|will send|please send|please prepare)\b/i.test(e.text)){const owner=/^Action:\s+([^:,.]{1,80}?)\s+will\s/i.exec(e.text)?.[1]||'';const deadline=/\bby\s+([^.!?\n]{1,80})[.!]?$/i.exec(e.text)?.[1]||'';raw.actions.push({...fact,owner:/^(I|we|they|someone)$/i.test(owner)?'':owner,deadline});}
  }
  return validateDraft(raw,entries).draft;
}
export function minutesText(draft,meta={},startedAt) {
 const start=startedAt||new Date().toISOString(),zone=meta.zone||'Asia/Riyadh';
 return ['DRAFT MINUTES — REVIEW REQUIRED',`Title: ${meta.title||'To be confirmed'}`,`Date/time: ${new Date(start).toLocaleString('en-GB',{timeZone:zone})} (${zone})`,`Attendees: ${meta.attendees||'To be confirmed'}`,'',...sections.flatMap(k=>[sectionNames[k],...(draft[k]?.length?draft[k].map(f=>`- ${f.text} [${f.reference}]`):['To be confirmed — not established in the captured transcript.']),'']), 'Action items',...(draft.actions?.length?draft.actions.map(a=>`- ${a.text} | Owner: ${a.owner} | Deadline: ${a.deadline} | Status: ${a.status} [${a.reference}]`):['To be confirmed — no supported action items captured.']),'','References identify captured transcript entries. Review all draft statements against their quoted evidence; no automated check guarantees semantic accuracy.'].join('\n');
}
export function rtfDocument(text) {
 let escaped='';for(let i=0;i<text.length;i++){const c=text[i],code=text.charCodeAt(i);escaped+=c==='\n'?'\\par\n':/[\\{}]/.test(c)?'\\'+c:code>127?`\\u${code>32767?code-65536:code}?`:c;}
 return `{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0 Arial;}}\\uc1\\f0\\fs22\n${escaped}}`;
}
