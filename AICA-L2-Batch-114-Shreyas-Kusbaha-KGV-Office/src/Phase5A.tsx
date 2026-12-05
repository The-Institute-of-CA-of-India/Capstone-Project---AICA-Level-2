import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { collection, onSnapshot, query, where, Timestamp } from './cloud-data';
import { auth, db } from './firebase';
import { complianceApi } from './Compliance';
import { Bell, ArrowLeftRight, AlertCircle, FileQuestion, CheckCircle, Clock } from 'lucide-react';

type Role = 'director' | 'employee';
export type Person = {uid:string; name:string; role:Role; employeeId:string};
type History = {action:string; actorName:string; note:string; at:Timestamp};
type Info = {id:string; taskId:string; taskTitle:string; clientName:string; ownerUid:string; ownerName:string; recipientUid:string; recipientName:string; requesterUid:string; requesterName:string; description:string; blocking:boolean; dueAt:Timestamp; status:string; createdAt:Timestamp; pendingSince?:Timestamp; updatedAt:Timestamp; providedAt:Timestamp|null; providedByName:string; source:string; reference:string; remarks:string; history:History[]};
type Transfer = {id:string; taskId:string; taskTitle:string; requesterUid:string; requesterName:string; suggestedUid:string; suggestedName:string; reason:string; status:string; createdAt:Timestamp; decidedByName:string; decisionReason:string; newEmployeeName:string; newEmployeeUid:string};
export type Notice = {id:string; recipientUid:string; title:string; message:string; taskId:string; kind:string; targetId:string; createdAt:Timestamp|null; readAt:Timestamp|null};
type TaskLite = {id:string; title:string; status:string; employeeName:string; assigneeUid:string; createdBy:string; createdByName:string; updatedAt:Timestamp|null; dueAt:Timestamp; reviewSince?:Timestamp|null};
const active = (r:Info)=>['Open','Provided'].includes(r.status);
const closed = (s:string)=>['Completed','Cancelled'].includes(s);
const elapsed = (now:number,from:Timestamp|null|undefined)=>{if(!from)return 'Pending';const m=Math.max(0,Math.floor((now-from.toMillis())/60000));return `${Math.floor(m/1440)}d ${Math.floor(m%1440/60)}h ${m%60}m`;};
const fmt = (v:Timestamp|null|undefined)=>v ? new Intl.DateTimeFormat('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'}).format(v.toDate()) : 'Pending';
function future(){const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(Date.now()+86400000)); const part=(type:string)=>parts.find(p=>p.type===type)?.value;return `${part('year')}-${part('month')}-${part('day')}T17:00`;}
export async function phase5aApi<T=Record<string,unknown>>(op:string,data:Record<string,unknown>={}):Promise<T>{
  const user=auth.currentUser;if(!user)throw new Error('Sign in first.');
  const response=await fetch('/api/phase5a',{method:'POST',headers:{'Content-Type':'application/json',Authorization:`Bearer ${await user.getIdToken()}`},body:JSON.stringify({op,data})});
  const result=await response.json().catch(()=>({error:'Local service unavailable. Restart KGV Office.'}));
  if(!response.ok)throw new Error(result.error||'Operation failed.');if(op!=='directory')window.dispatchEvent(new Event('kgv-data-refresh'));return result as T;
}
function useRows<T extends {id:string}>(kind:string,role:Role|undefined,uid:string,fields:string[]){
  const [rows,setRows]=useState<T[]>([]);const [error,setError]=useState('');const [scope,setScope]=useState('');
  const key=fields.join('|');
  useEffect(()=>{
    setRows([]);setError('');setScope(`${role??''}:${uid}`);if(!role||!uid)return;
    const refs=role==='director'&&kind!=='notifications'?[collection(db,kind)]:key.split('|').filter(Boolean).map(field=>query(collection(db,kind),where(field,'==',uid)));
    let live=true;const buckets=new Map<number,T[]>();
    const stops=refs.map((ref,i)=>onSnapshot(ref,snapshot=>{
      if(!live)return;buckets.set(i,snapshot.docs.map(d=>({...d.data(),id:d.id} as T)));
      const merged=new Map<string,T>();for(const list of buckets.values())for(const item of list)merged.set(item.id,item);
      setRows([...merged.values()]);
    },err=>{if(live){setError(err.message);buckets.delete(i);const merged=new Map<string,T>();for(const list of buckets.values())for(const item of list)merged.set(item.id,item);setRows([...merged.values()]);}}));
    return()=>{live=false;stops.forEach(stop=>stop());};
  },[kind,role,uid,key]);
  return {rows:scope===`${role??''}:${uid}`?rows:[],error:scope===`${role??''}:${uid}`?error:''};
}
// Trusted endpoint and regular refresh keep notification retrieval independent of Firestore listener state.
function useNotices(role:Role|undefined,uid:string){
 const key=role&&uid?role+':'+uid:'';
 type Wire=Omit<Notice,'createdAt'|'readAt'>&{createdAt:number|null;readAt:number|null};
 const [state,setState]=useState<{key:string;rows:Notice[];error:string}>({key:'',rows:[],error:''});
 useEffect(()=>{let live=true,busy=false,again=false;if(!key)return;async function load(){if(!live)return;if(busy){again=true;return;}busy=true;try{const result=await complianceApi<{notices:Wire[]}>('notification/list');const rows=result.notices.map(n=>({...n,createdAt:typeof n.createdAt==='number'?Timestamp.fromMillis(n.createdAt):null,readAt:typeof n.readAt==='number'?Timestamp.fromMillis(n.readAt):null}));if(live)setState({key,rows,error:''});}catch(e){if(live)setState(old=>({key,rows:old.key===key?old.rows:[],error:'Notifications: '+(e as Error).message}));}finally{busy=false;if(again){again=false;void load();}}}void load();const timer=window.setInterval(()=>{if(!document.hidden)void load();},120000);window.addEventListener('kgv-notifications-refresh',load);window.addEventListener('focus',load);return()=>{live=false;window.clearInterval(timer);window.removeEventListener('kgv-notifications-refresh',load);window.removeEventListener('focus',load);};},[key]);
 return {rows:state.key===key?state.rows:[],error:state.key===key?state.error:''};
}
export function useActionData(role:Role|undefined){
  const uid=auth.currentUser?.uid??'';
  const i=useRows<Info>('informationRequests',role,uid,['ownerUid','recipientUid']);
  const t=useRows<Transfer>('transferRequests',role,uid,['requesterUid','newEmployeeUid']);
  const n=useNotices(role,uid);
  const [people,setPeople]=useState<Person[]>([]);const [dirError,setDirError]=useState('');
  useEffect(()=>{let live=true;setPeople([]);setDirError('');if(!role||!uid)return;const refresh=()=>phase5aApi<{people:Person[]}>('directory').then(r=>{if(live){setPeople(r.people);setDirError('');}}).catch(e=>{if(live)setDirError(e.message);});void refresh();const timer=window.setInterval(()=>{if(!document.hidden)void refresh();},180000);return()=>{live=false;window.clearInterval(timer);};},[role,uid]);
  return {uid,infos:i.rows,transfers:t.rows,notices:n.rows.sort((a,b)=>(b.createdAt?.toMillis()??0)-(a.createdAt?.toMillis()??0)),people,error:i.error||t.error||n.error||dirError,unread:n.rows.filter(x=>!x.readAt).length};
}
export type ActionData=ReturnType<typeof useActionData>;
function InfoCard({r,role,data,now,onTask,focus}:{r:Info;role:Role;data:ActionData;now:number;onTask?:(id:string)=>void;focus?:string}){
  const [action,setAction]=useState('');const [source,setSource]=useState('Email');const [reference,setReference]=useState('');const [note,setNote]=useState('');const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [history,setHistory]=useState(false);
  const director=role==='director',owner=data.uid===r.ownerUid,provider=data.uid===r.recipientUid;
  const actions:{id:string;label:string}[]=[];
  if(r.status==='Open'&&(director||owner||provider))actions.push({id:'provide',label:'Record information received'});
  if(r.status==='Provided'&&(director||owner))actions.push({id:'resolve',label:'Confirm sufficient'});
  if(['Provided','Resolved'].includes(r.status)&&(director||owner))actions.push({id:'reopen',label:'Reopen - information insufficient'});
  if(active(r)&&director)actions.push({id:'cancel',label:'Cancel request'});
  async function save(e:FormEvent<HTMLFormElement>){e.preventDefault();setBusy(true);setError('');try{await phase5aApi('info/'+action,{id:r.id,source,reference,remarks:note,note});setAction('');setNote('');setReference('');}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return <article className={`a5-card ${focus===r.id?'a5-focus':''}`} id={`a5-${r.id}`}>
    <div className="a5-line"><strong>{r.description}</strong><span className="status-pill grey">{r.status}</span></div>
    <p className="muted">{r.taskTitle} | {r.clientName}</p>
    <div className="a5-line"><span>Information provider: <b>{r.recipientName}</b></span><span>{r.blocking?'Blocking':'Non-blocking'}</span></div>
    <div className="a5-line"><span>Task owner: {r.ownerName}</span><span>Due: {fmt(r.dueAt)}</span></div>
    {r.status==='Open'&&<p className={r.dueAt.toMillis()<now?'overdue-text':'muted'}>Pending with {r.recipientName}{r.dueAt.toMillis()<now?' - overdue':''} since {fmt(r.pendingSince??r.createdAt)} ({elapsed(now,r.pendingSince??r.createdAt)})</p>}
    {r.status==='Provided'&&<p className="muted">Awaiting verification by {r.ownerName} for {elapsed(now,r.providedAt)}. Provider is no longer marked as owing this information.</p>}
    {r.providedAt&&<div className="a5-evidence">Last receipt recorded by {r.providedByName} on {fmt(r.providedAt)} via {r.source}. {r.reference&&<p>Reference: {r.reference}</p>}{r.remarks&&<p>{r.remarks}</p>}</div>}
    {onTask&&(director||owner)&&<button className="secondary-button" onClick={()=>onTask(r.taskId)}>Open task</button>}
    {actions.length>0&&<form onSubmit={save}>
      <label>Information action</label><select value={action} onChange={e=>{setAction(e.target.value);setNote('');}}><option value="">Select action</option>{actions.map(a=><option key={a.id} value={a.id}>{a.label}</option>)}</select>
      {action==='provide'&&<><label>Received through</label><select value={source} onChange={e=>setSource(e.target.value)}>{['Email','WhatsApp','Physical documents','Google Drive','Internal communication','Other'].map(s=><option key={s}>{s}</option>)}</select><label>Document reference / restricted Drive link</label><input value={reference} maxLength={1000} onChange={e=>setReference(e.target.value)}/></>}
      {action&&<><label>{action==='provide'?'Remarks (or provide a reference)':'Reason / remarks'}</label><textarea rows={2} maxLength={2000} value={note} required={['reopen','cancel'].includes(action)} onChange={e=>setNote(e.target.value)}/><div className="form-actions"><button className="action-button" disabled={busy}>{busy?'Saving...':'Confirm action'}</button></div></>}
    </form>}
    {error&&<p className="error">{error}</p>}
    <button className="secondary-button" onClick={()=>setHistory(!history)}>{history?'Hide':'Show'} request history</button>
    {history&&<div>{(r.history||[]).map((h,i)=><p className="history-entry" key={i}><b>{h.action}</b> - {h.actorName} - {fmt(h.at)}<br/>{h.note}</p>)}</div>}
  </article>;
}
function TransferCard({t,role,data,onTask,focus}:{t:Transfer;role:Role;data:ActionData;onTask?:(id:string)=>void;focus?:string}){
  const [decision,setDecision]=useState('');const [target,setTarget]=useState(t.suggestedUid||'');const [reason,setReason]=useState('');const [busy,setBusy]=useState(false);const [error,setError]=useState('');
  async function save(e:FormEvent<HTMLFormElement>){e.preventDefault();setBusy(true);setError('');try{await phase5aApi('transfer/decide',{id:t.id,approve:decision==='approve',newEmployeeUid:target,reason});setDecision('');setReason('');}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return <article className={`a5-card ${focus===t.id?'a5-focus':''}`} id={`a5-${t.id}`}><div className="a5-line"><strong>{t.taskTitle}</strong><span className="status-pill grey">{t.status}</span></div><p>Requested by: {t.requesterName} | {fmt(t.createdAt)}</p><p>{t.reason}</p>{t.suggestedName&&<p>Suggested: {t.suggestedName}</p>}{t.status==='Pending'&&<p className="muted">Original employee remains accountable until approval.</p>}{t.decidedByName&&<p>Decided by {t.decidedByName}: {t.decisionReason} {t.newEmployeeName&&` | New owner: ${t.newEmployeeName}`}</p>}
    {onTask&&<button className="secondary-button" onClick={()=>onTask(t.taskId)}>Open task</button>}
    {role==='director'&&t.status==='Pending'&&<form onSubmit={save}><label>Management decision</label><select required value={decision} onChange={e=>setDecision(e.target.value)}><option value="">Select</option><option value="approve">Approve transfer</option><option value="reject">Reject transfer</option></select>{decision==='approve'&&<><label>New employee</label><select required value={target} onChange={e=>setTarget(e.target.value)}><option value="">Select employee</option>{data.people.filter(p=>p.role==='employee'&&p.uid!==t.requesterUid).map(p=><option key={p.uid} value={p.uid}>{p.name}</option>)}</select></>}{decision&&<><label>Decision reason *</label><textarea required rows={2} maxLength={2000} value={reason} onChange={e=>setReason(e.target.value)}/><div className="form-actions"><button className="action-button" disabled={busy}>Confirm decision</button></div></>}</form>}
    {error&&<p className="error">{error}</p>}</article>;
}
export function TaskDependencies({task,role,data,now}:{task:TaskLite;role:Role;data:ActionData;now:number}){
  const [mode,setMode]=useState('');const [recipient,setRecipient]=useState('');const [description,setDescription]=useState('');const [due,setDue]=useState(future);const [isBlocking,setBlocking]=useState(true);const [suggested,setSuggested]=useState('');const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [message,setMessage]=useState('');
  const infos=data.infos.filter(r=>r.taskId===task.id), transfers=data.transfers.filter(t=>t.taskId===task.id);
  const canRequest=!closed(task.status)&&task.status!=='Submitted'&&(role==='director'||task.assigneeUid===data.uid);
  async function save(e:FormEvent<HTMLFormElement>){e.preventDefault();setBusy(true);setError('');setMessage('');try{if(mode==='info')await phase5aApi('info/create',{taskId:task.id,recipientUid:recipient,description,due,blocking:isBlocking});else await phase5aApi('transfer/create',{taskId:task.id,suggestedUid:suggested,reason:description});setMode('');setDescription('');setMessage('Request sent.');}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return <section className="a5-section"><h3><FileQuestion size={19}/> Dependencies and transfer requests</h3><p className="muted">{infos.filter(r=>r.blocking&&active(r)).length} unresolved blocking request(s). The original deadline remains unchanged.</p>
    {canRequest&&<div className="a5-line"><button className="secondary-button" onClick={()=>{setMode('info');setDescription('');}}>Request information</button>{role==='employee'&&!transfers.some(t=>t.status==='Pending')&&<button className="secondary-button" onClick={()=>{setMode('transfer');setDescription('');}}>Request transfer</button>}</div>}
    {mode&&<form className="a5-card" onSubmit={save}>
      {mode==='info'?<><label>Request information from *</label><select required value={recipient} onChange={e=>setRecipient(e.target.value)}><option value="">Select director or employee</option>{data.people.filter(p=>p.uid!==data.uid&&p.uid!==task.assigneeUid).map(p=><option key={p.uid} value={p.uid}>{p.name} ({p.role})</option>)}</select><label>Information / documents required *</label><textarea required rows={3} maxLength={2000} value={description} onChange={e=>setDescription(e.target.value)}/><label>Required by (IST) *</label><input type="datetime-local" required value={due} onChange={e=>setDue(e.target.value)}/><label className="a5-check"><input type="checkbox" checked={isBlocking} onChange={e=>setBlocking(e.target.checked)}/> Prevents further work (blocking)</label></>:<><label>Reason for transfer *</label><textarea required rows={3} maxLength={2000} value={description} onChange={e=>setDescription(e.target.value)}/><label>Suggested employee (optional)</label><select value={suggested} onChange={e=>setSuggested(e.target.value)}><option value="">Management decides</option>{data.people.filter(p=>p.role==='employee'&&p.uid!==data.uid).map(p=><option key={p.uid} value={p.uid}>{p.name}</option>)}</select></>}
      <div className="form-actions"><button type="button" className="secondary-button" onClick={()=>setMode('')}>Cancel</button><button className="action-button" disabled={busy}>{busy?'Sending...':'Send request'}</button></div></form>}
    {error&&<p className="error">{error}</p>}{message&&<p className="success-box">{message}</p>}
    {infos.map(r=><InfoCard key={r.id} r={r} role={role} data={data} now={now}/>)}{transfers.map(t=><TransferCard key={t.id} t={t} role={role} data={data}/>)}
  </section>;
}
export function ActionCenter({role,data,tasks,now,view,focus,onTask,onNotice}:{role:Role;data:ActionData;tasks:TaskLite[];now:number;view:'dashboard'|'notifications'|'approvals';focus:string;onTask:(id:string)=>void;onNotice:(n:Notice)=>void}){
  const director=role==='director';const open=data.infos.filter(active);const owed=open.filter(r=>r.status==='Open'&&r.recipientUid===data.uid);const verify=open.filter(r=>r.status==='Provided'&&r.ownerUid===data.uid);const blocked=new Set(open.filter(r=>r.blocking).map(r=>r.taskId));const pending=data.transfers.filter(t=>t.status==='Pending');const review=tasks.filter(t=>t.status==='Submitted');
  const overdue=open.filter(r=>r.status==='Open'&&r.dueAt.toMillis()<now);const reviewOverdue=review.filter(t=>now-(t.reviewSince?.toMillis()??t.updatedAt?.toMillis()??now)>=86400000);
  const [error,setError]=useState('');const [showAll,setShowAll]=useState(false);
  useEffect(()=>{if(focus){const e=document.getElementById(`a5-${focus}`);e?.scrollIntoView({block:'center',behavior:'smooth'});}},[focus,data.infos.length,data.transfers.length]);
  function openTask(id:string){if(tasks.some(t=>t.id===id))onTask(id);else setError('You no longer have access to that task. You can still review your request or notification.');}
  async function read(n:Notice){setError('');try{if(!n.readAt)await complianceApi('notification/read',{id:n.id});window.dispatchEvent(new Event('kgv-notifications-refresh'));onNotice(n);}catch(e){setError((e as Error).message);}}
  const cards=director?[['Blocked tasks',blocked.size],['Information outstanding',open.length],['Transfer approvals',pending.length],['Submitted for review',review.length]]:[['Information I owe',owed.length],['Information to verify',verify.length],['My blocked tasks',new Set(open.filter(r=>r.ownerUid===data.uid&&r.blocking).map(r=>r.taskId)).size],['My transfer requests',pending.filter(t=>t.requesterUid===data.uid).length]];
  const visibleInfos=data.infos.filter(r=>showAll||active(r)||r.id===focus);const visibleTransfers=data.transfers.filter(t=>showAll||t.status==='Pending'||t.id===focus);
  return <section className="panel a5-center"><div className="a5-line"><h3>{view==='notifications'?'Notification centre':view==='approvals'?'Management approvals':'Action centre - who owes what'}</h3><span>{data.unread} unread</span></div>{(error||data.error)&&<p className="error">{error||data.error}</p>}
    {view==='dashboard'&&<div className="a5-grid">{cards.map(([label,value])=><div className="stat-card" key={label}><small>{label}</small><h2>{value}</h2></div>)}</div>}
    {view==='dashboard'&&director&&<><h3>Accountability by person</h3><div className="table-scroll"><table className="register-table"><thead><tr><th>Person</th><th>Own open tasks</th><th>Information owed</th><th>Verification owed</th><th>Blocked own tasks</th><th>Reviews owed</th></tr></thead><tbody>{data.people.map(p=><tr key={p.uid}><td>{p.name}</td><td>{tasks.filter(t=>t.assigneeUid===p.uid&&!closed(t.status)).length}</td><td>{open.filter(r=>r.recipientUid===p.uid&&r.status==='Open').length}</td><td>{open.filter(r=>r.ownerUid===p.uid&&r.status==='Provided').length}</td><td>{new Set(open.filter(r=>r.ownerUid===p.uid&&r.blocking).map(r=>r.taskId)).size}</td><td>{review.filter(t=>t.createdBy===p.uid).length}</td></tr>)}</tbody></table></div></>}
    {(view==='dashboard'||view==='notifications')&&<><h3><AlertCircle size={18}/> Live overdue alerts</h3>{overdue.length===0&&reviewOverdue.length===0&&<p className="muted">No visible overdue information or review obligations.</p>}{overdue.map(r=><div className="a5-card" key={r.id}><b>{r.description}</b><p className="overdue-text">Information overdue - {r.recipientName} | {fmt(r.dueAt)}</p></div>)}{reviewOverdue.map(t=><div className="a5-card" key={t.id}><b>{t.title}</b><p className="overdue-text">Review pending 24 calendar hours or more - {t.createdByName}</p><button className="secondary-button" onClick={()=>openTask(t.id)}>Open task</button></div>)}<small>Live alerts update while the app is open. Scheduled delivery comes in Phase 8.</small></>}
    {(view==='notifications'||view==='dashboard')&&<><h3><Bell size={18}/> {view==='dashboard'?'Recent notifications':'All notifications'}</h3>{(view==='dashboard'?data.notices.slice(0,6):data.notices).map(n=><div key={n.id} className={`a5-card ${n.readAt?'':'a5-unread'}`}><div className="a5-line"><b>{n.title}</b><small>{fmt(n.createdAt)}</small></div><p>{n.message}</p><button className="secondary-button" onClick={()=>read(n)}>{n.readAt?'Open':'Read and open'}</button></div>)}{!data.notices.length&&<p className="muted">No notifications.</p>}</>}
    {view!=='notifications'&&<><div className="a5-line"><h3><FileQuestion size={18}/> Information requests</h3><button className="secondary-button" onClick={()=>setShowAll(!showAll)}>{showAll?'Outstanding only':'Include history'}</button></div>{visibleInfos.map(r=><InfoCard key={r.id} r={r} role={role} data={data} now={now} onTask={openTask} focus={focus}/>)}{!visibleInfos.length&&<p className="muted">No information requests to display.</p>}<h3><ArrowLeftRight size={18}/> Transfer requests</h3>{visibleTransfers.map(t=><TransferCard key={t.id} t={t} role={role} data={data} onTask={openTask} focus={focus}/>)}{!visibleTransfers.length&&<p className="muted">No transfer requests to display.</p>}</>}
    {view==='approvals'&&<><h3><CheckCircle size={18}/> Submitted work</h3>{review.map(t=><div className="a5-card" key={t.id}><b>{t.title}</b><p>{t.employeeName} | Reviewing director: {t.createdByName}</p><button className="secondary-button" onClick={()=>openTask(t.id)}>Review task</button></div>)}{!review.length&&<p className="muted">No submitted tasks.</p>}</>}
  </section>;
}
