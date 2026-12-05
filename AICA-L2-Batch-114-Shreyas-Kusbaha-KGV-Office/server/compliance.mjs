import {environmentAllowed,projectId as runtimeProject,verifiedUser,production} from './runtime.mjs';
import {createHash} from 'node:crypto';
import {initializeApp,getApps} from 'firebase-admin/app';
import {getAuth} from 'firebase-admin/auth';
import {getFirestore,FieldValue,Timestamp} from 'firebase-admin/firestore';
const projectId=runtimeProject,DAY=86400000,IST=19800000;
const stamp=()=>FieldValue.serverTimestamp();
const today=()=>new Date(Date.now()+IST).toISOString().slice(0,10);
const closed=s=>['Completed','Cancelled'].includes(s);
const frequencies=['Monthly','Quarterly','Half-yearly','Annual','Event-based','Custom'];
class Problem extends Error{constructor(m,s=400){super(m);this.status=s;}}
function check(x,m,s=400){if(!x)throw new Problem(m,s);}
function text(v,max,required=false){check(typeof v==='string','Invalid text.');v=v.trim();check(v.length<=max&&(!required||v.length>0),'Missing or oversized field.');return v;}
function id(v){check(typeof v==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(v),'Invalid record ID.');return v;}
function date(v){check(typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v,'Invalid date. Use YYYY-MM-DD.');return v;}
function fy(v){v=text(v,7,true);check(/^\d{4}-\d{2}$/.test(v)&&Number(v.slice(5))===(Number(v.slice(0,4))+1)%100,'Financial year must look like 2026-27.');return v;}
function hash(a){return createHash('sha256').update(JSON.stringify(a)).digest('hex');}
function normalize(s){return s.normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase();}
function serial(v){if(v instanceof Timestamp)return v.toMillis();if(Array.isArray(v))return v.map(serial);if(v&&typeof v==='object')return Object.fromEntries(Object.entries(v).map(([k,x])=>[k,serial(x)]));return v;}
function record(s){check(s.exists,'Record not found.',404);return {...s.data(),id:s.id};}
function rows(s){return s.docs.map(record);}
function local(){check(environmentAllowed(),'Local Firebase emulators required.',503);}
function dayDiff(a,b){return Math.round((Date.parse(a+'T00:00:00Z')-Date.parse(b+'T00:00:00Z'))/DAY);}
export function makeComplianceHandler(){
 local();const app=getApps().find(a=>a.name==='kgv-phase7')||initializeApp({projectId},'kgv-phase7');
 const db=getFirestore(app),auth=getAuth(app),users=db.collection('users'),employees=db.collection('employees'),clients=db.collection('clients'),types=db.collection('complianceTypes'),obligations=db.collection('complianceObligations'),notices=db.collection('notifications');
 async function execute(op,p,uid){return db.runTransaction(async tx=>{
  const actor=record(await tx.get(users.doc(uid))),director=actor.role==='director';
  check(director||actor.role==='employee','Access denied.',403);if(production&&director)check(actor.status==='Active','Director inactive.',403);
  if(!director){const emp=record(await tx.get(employees.doc(id(actor.employeeId))));check(emp.status==='Active'&&emp.accountUid===uid,'Inactive or unlinked account.',403);}
  const now=Date.now(),day=today();
  const notify=(targets,title,message,targetId)=>{for(const recipientUid of new Set(targets.filter(Boolean)))tx.create(notices.doc(),{recipientUid,title,message,taskId:'',kind:'compliance',targetId,createdAt:stamp(),readAt:null});};
  if(op==='notification/list'){
   const list=rows(await tx.get(notices.where('recipientUid','==',uid))).sort((a,b)=>(b.createdAt?.toMillis()??0)-(a.createdAt?.toMillis()??0));return {notices:serial(list)};
  }
  if(op==='notification/read'){
   const ref=notices.doc(id(p.id)),n=record(await tx.get(ref));check(n.recipientUid===uid,'Not your notification.',403);if(!n.readAt)tx.update(ref,{readAt:stamp()});return {};
  }
  if(op==='overview'){
   const list=rows(await tx.get(director?obligations:obligations.where('assigneeUid','==',uid))).sort((a,b)=>a.dueDate.localeCompare(b.dueDate)||a.clientName.localeCompare(b.clientName));
   let master=[],people=[],customers=[];
   if(director){const [ts,es,cs,us]=await Promise.all([tx.get(types),tx.get(employees),tx.get(clients),tx.get(users)]);const um=new Map(us.docs.map(x=>[x.id,x.data()]));master=rows(ts);people=rows(es).filter(e=>e.status==='Active'&&e.accountUid&&um.get(e.accountUid)?.role==='employee'&&um.get(e.accountUid)?.employeeId===e.id).map(e=>({id:e.id,name:e.name,uid:e.accountUid}));customers=rows(cs).filter(c=>c.status==='Active').map(c=>({id:c.id,name:c.name}));}
   // In-app only, evaluated when a user opens the app. One event per due-date/stage/recipient.
   const pending=list.filter(r=>['Open','Rework'].includes(r.status)&&dayDiff(r.dueDate,day)<=3);
   const existing=new Set((await tx.get(notices.where('recipientUid','==',uid))).docs.map(d=>d.id));let added=0;
   for(const r of pending){const left=dayDiff(r.dueDate,day),stage=left<0?'overdue':left===0?'today':'soon',key='c7-'+hash([uid,r.id,r.dueDate,stage]);if(existing.has(key)||added>=40)continue;added++;tx.create(notices.doc(key),{recipientUid:uid,title:stage==='overdue'?'Compliance overdue':stage==='today'?'Compliance due today':'Compliance due within 3 days',message:`${r.typeName} | ${r.clientName} | ${r.dueDate} | ${r.employeeName}`,taskId:'',kind:'compliance',targetId:r.id,createdAt:stamp(),readAt:null});}
   return {today:day,obligations:serial(list),types:serial(master),employees:people,clients:customers};
  }
  if(op==='type/create'){
   check(director,'Director required.',403);const name=text(p.name,120,true);check(frequencies.includes(p.frequency),'Invalid frequency.');const ref=types.doc(hash(normalize(name))),snap=await tx.get(ref);check(!snap.exists,'Compliance type already exists.',409);tx.create(ref,{name,frequency:p.frequency,status:'Active',createdBy:uid,createdAt:stamp()});return {id:ref.id};
  }
  if(op==='type/status'){
   check(director,'Director required.',403);const ref=types.doc(id(p.id)),r=record(await tx.get(ref));check(['Active','Inactive'].includes(p.status),'Invalid status.');tx.update(ref,{status:p.status,updatedAt:stamp(),updatedBy:uid});return {};
  }
  if(op==='create'){
   check(director,'Director required.',403);check(Array.isArray(p.rows)&&p.rows.length>=1&&p.rows.length<=50,'Enter 1 to 50 obligations per batch.');
   const [ts,es,cs,us]=await Promise.all([tx.get(types),tx.get(employees),tx.get(clients),tx.get(users)]);const maps=s=>new Map(s.docs.map(x=>[x.id,x.data()])),tm=maps(ts),em=maps(es),cm=maps(cs),um=maps(us);
   const batch=p.rows.map((r,i)=>{try{check(r&&typeof r==='object','Invalid row.');const clientId=id(r.clientId),typeId=id(r.typeId),employeeId=id(r.employeeId),c=cm.get(clientId),t=tm.get(typeId),e=em.get(employeeId);check(c?.status==='Active','Select an active client.');check(t?.status==='Active','Select an active compliance type.');check(e?.status==='Active'&&e.accountUid&&um.get(e.accountUid)?.role==='employee'&&um.get(e.accountUid)?.employeeId===employeeId,'Select an active linked employee.');const financialYear=fy(r.financialYear),period=text(r.period,100,true),scope=text(r.scope??'',100),dueDate=date(r.dueDate),instructions=text(r.instructions??'',1000),key=hash([clientId,typeId,financialYear,normalize(period),normalize(scope)]);return {id:key,clientId,clientName:c.name,typeId,typeName:t.name,frequency:t.frequency,employeeId,employeeName:e.name,assigneeUid:e.accountUid,financialYear,period,scope,dueDate,originalDueDate:dueDate,instructions};}catch(err){throw new Problem(`Row ${i+1}: ${err.message}`,err.status??400);}});
   check(new Set(batch.map(x=>x.id)).size===batch.length,'Duplicate obligations in this batch. Use distinct periods or registration labels.',409);
   const snapshots=await tx.getAll(...batch.map(r=>obligations.doc(r.id)));check(snapshots.every(s=>!s.exists),'An obligation with the same client, type, year, period and registration already exists. No rows saved.',409);
   for(const r of batch){const {id:key,...data}=r;tx.create(obligations.doc(key),{...data,status:'Open',revision:1,createdBy:uid,createdByName:actor.name,createdAt:stamp(),updatedAt:stamp(),filedDate:'',reference:'',evidence:'',reviewSince:null,completedAt:null,history:[{action:'Created',actorUid:uid,actorName:actor.name,at:now,detail:`Due ${r.dueDate}; assigned to ${r.employeeName}`}]});notify([r.assigneeUid],'New compliance assignment',`${r.typeName} | ${r.clientName} | Due ${r.dueDate}`,key);}
   return {count:batch.length,ids:batch.map(r=>r.id)};
  }
  if(op==='action'){
   const ref=obligations.doc(id(p.id)),r=record(await tx.get(ref));check(director||r.assigneeUid===uid,'Not your compliance assignment.',403);check(!closed(r.status),'Closed obligations cannot be changed.',409);check(Number.isInteger(p.revision)&&p.revision===r.revision,'Record changed. Refresh and retry.',409);check(Array.isArray(r.history)&&r.history.length<200,'History limit reached. Contact administrator.',409);
   const action=text(p.action,30,true),reason=text(p.reason??'',1000),change={revision:r.revision+1,updatedAt:stamp()},target=r.id;let detail=reason,title='',to=[];
   if(action==='submit'){
    check(['Open','Rework'].includes(r.status),'Only open work can be submitted.',409);const filedDate=date(p.filedDate);check(filedDate<=day,'Filing date cannot be in the future.');const reference=text(p.reference??'',200),evidence=text(p.evidence??'',1000);check(reference||evidence,'Enter filing acknowledgement or evidence reference.');Object.assign(change,{status:'Submitted',filedDate,reference,evidence,reviewSince:stamp()});detail=`Filed ${filedDate}; acknowledgement: ${reference}; evidence: ${evidence}; ${reason}`;title='Compliance submitted for review';to=rows(await tx.get(users.where('role','==','director'))).map(u=>u.id);
   }else if(action==='approve'||action==='rework'){
    check(director,'Director approval required.',403);check(r.status==='Submitted','Only submitted obligations can be reviewed.',409);if(action==='rework')check(reason,'Enter rework reason.');Object.assign(change,{status:action==='approve'?'Completed':'Rework',completedAt:action==='approve'?stamp():null,reviewSince:null});title=action==='approve'?'Compliance approved':'Compliance returned for rework';to=[r.assigneeUid];
   }else if(action==='revise'){
    check(director,'Director required.',403);check(reason,'Enter reason for deadline revision.');const d=date(p.dueDate);check(d!==r.dueDate,'Deadline unchanged.');change.dueDate=d;detail=`${r.dueDate} to ${d}: ${reason}`;title='Compliance deadline revised';to=[r.assigneeUid];
   }else if(action==='reassign'){
    check(director,'Director required.',403);check(reason,'Enter reassignment reason.');check(r.status!=='Submitted','Review submitted work before reassignment.',409);const employeeId=id(p.employeeId),e=record(await tx.get(employees.doc(employeeId)));check(e.status==='Active'&&e.accountUid&&employeeId!==r.employeeId,'Select another active linked employee.');const u=record(await tx.get(users.doc(id(e.accountUid))));check(u.role==='employee'&&u.employeeId===employeeId,'Employee login not linked.');Object.assign(change,{employeeId,employeeName:e.name,assigneeUid:e.accountUid});detail=`${r.employeeName} to ${e.name}: ${reason}`;title='Compliance responsibility changed';to=[r.assigneeUid,e.accountUid];
   }else if(action==='cancel'){
    check(director,'Director required.',403);check(reason,'Enter cancellation reason.');Object.assign(change,{status:'Cancelled',reviewSince:null});title='Compliance cancelled';to=[r.assigneeUid];
   }else throw new Problem('Invalid action.');
   // A single transaction protects the obligation, history and notifications.
   change.history=[...r.history,{action,actorUid:uid,actorName:actor.name,at:now,detail}];tx.update(ref,change);notify(to,title,`${r.typeName} | ${r.clientName} | ${r.period}`,target);return {};
  }
  throw new Problem('Unknown operation.',404);
 });}
 return async function handler(req,res,next){if(req.url?.split('?')[0]!=='/api/phase7'){if(next)return next();res.writeHead(404).end();return;}const send=(status,data)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(data));};try{local();check(req.method==='POST','POST required.',405);const token=req.headers.authorization?.match(/^Bearer (.+)$/)?.[1];check(token,'Sign in first.',401);let decoded;try{decoded=await verifiedUser(req,auth);}catch{throw new Problem('Invalid login.',401);}let raw='';for await(const chunk of req){raw+=chunk;check(raw.length<=262144,'Request too large.',413);}let body;try{body=JSON.parse(raw);}catch{throw new Problem('Invalid JSON.');}check(body&&typeof body.op==='string'&&body.data&&typeof body.data==='object','Invalid request.');send(200,await execute(body.op,body.data,decoded.uid));}catch(e){if(!(e instanceof Problem))console.error('KGV compliance:',e.message);send(e instanceof Problem?e.status:500,{error:e instanceof Problem?e.message:'Compliance operation failed; see Terminal.'});}};
}
