import {environmentAllowed,projectId as runtimeProject,verifiedUser,production} from './runtime.mjs';
import {initializeApp,getApps} from 'firebase-admin/app';
import {getAuth} from 'firebase-admin/auth';
import {getFirestore,FieldValue,Timestamp} from 'firebase-admin/firestore';
class Problem extends Error{constructor(message,status=400){super(message);this.status=status;}}
const check=(v,m,s=400)=>{if(!v)throw new Problem(m,s);};
const validId=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(v);
const employeeKeys=['name','designation','department','email','phone','joiningDate'];
const clientKeys=['name','tradeName','entityType','contactPerson','email','phone','services'];
const plain=v=>v&&typeof v==='object'&&!Array.isArray(v);
function pack(v){
 if(v instanceof Timestamp)return {__kgvTimestamp:[v.seconds,v.nanoseconds]};
 if(Array.isArray(v))return v.map(pack);
 if(v&&typeof v==='object')return Object.fromEntries(Object.entries(v).map(([k,x])=>[k,pack(x)]));
 return v;
}
function masterFields(kind,fields){
 const keys=kind==='employees'?employeeKeys:clientKeys;
 check(plain(fields)&&Object.keys(fields).length===keys.length&&keys.every(k=>Object.hasOwn(fields,k)),'Invalid master fields.');
 const out={};
 for(const k of keys){check(typeof fields[k]==='string','Invalid field.');out[k]=fields[k].trim();check(out[k].length<=(k==='services'?500:k==='joiningDate'?10:160),'Field is too long.');}
 check(out.name&&(kind==='employees'?out.designation&&out.email:out.entityType),'Required field missing.');
 if(out.email)check(/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(out.email),'Invalid email.');
 if(out.joiningDate)check(/^\d{4}-\d{2}-\d{2}$/.test(out.joiningDate)&&Number.isFinite(Date.parse(out.joiningDate))&&new Date(out.joiningDate).toISOString().slice(0,10)===out.joiningDate,'Invalid joining date.');
 return out;
}
export function makeCloudDataHandler(){
 check(environmentAllowed(),'Local emulators required.',503);
 const projectId=runtimeProject;
 const app=getApps().find(a=>a.name==='kgv-cloud-boundary')||initializeApp({projectId},'kgv-cloud-boundary');
 const db=getFirestore(app),auth=getAuth(app);
 async function execute(p,uid){
  return db.runTransaction(async tx=>{
   const u=await tx.get(db.collection('users').doc(uid));
   const actor=u.data();check(actor&&['director','employee'].includes(actor.role)&&typeof actor.name==='string','Account not authorised.',403);
   const director=actor.role==='director';
   if(production&&director)check(actor.status==='Active','Director inactive.',403);
   if(!director){
    check(validId(actor.employeeId),'Employee not linked.',403);
    const e=(await tx.get(db.collection('employees').doc(actor.employeeId))).data();
    check(e?.status==='Active'&&e.accountUid===uid,'Inactive or unlinked employee.',403);
   }
   if(p.op==='profile')return {name:actor.name,role:actor.role};
   if(p.op==='list'){
    const {kind,field,value,parent,sort}=p;
    check(['employees','clients','tasks','informationRequests','transferRequests','events'].includes(kind),'Unknown register.',400);
    let q;
    if(kind==='events'){
     check(validId(parent)&&!field&&!value&&(!sort||sort==='revision'),'Invalid event query.');
     const task=await tx.get(db.collection('tasks').doc(parent));
     check(task.exists&&(director||task.data().assigneeUid===uid),'Task not accessible.',403);
     q=task.ref.collection('events');
    }else{
     check(!parent,'Invalid register path.');
     q=db.collection(kind);
     if(['employees','clients'].includes(kind)){
      check(director,'Director access required.',403);
      check(!field&&!value&&(!sort||sort==='name'),'Invalid master query.');
     }else{
      check(!sort,'Invalid sort.');
      if(director){check(!field&&!value,'Invalid director query.');}
      else{
       const allowed={tasks:['assigneeUid'],informationRequests:['ownerUid','recipientUid'],transferRequests:['requesterUid','newEmployeeUid']};
       check(allowed[kind]?.includes(field)&&value===uid,'Query not authorised.',403);
       q=q.where(field,'==',uid);
      }
     }
    }
    const snap=await tx.get(q.limit(1001));check(snap.size<=1000,'Register exceeds candidate limit; pagination required.',409);
    let docs=snap.docs.map(d=>({id:d.id,data:pack(d.data())}));
    if(sort==='name')docs.sort((a,b)=>String(a.data.name||'').localeCompare(String(b.data.name||'')));
    if(sort==='revision')docs.sort((a,b)=>Number(a.data.revision||0)-Number(b.data.revision||0));
    return {docs};
   }
   if(p.op==='master/save'||p.op==='master/status'){
    check(director,'Director access required.',403);
    check(['employees','clients'].includes(p.kind),'Invalid master.');
    const col=db.collection(p.kind);
    const stamp=FieldValue.serverTimestamp();
    if(p.op==='master/status'){
     check(validId(p.id)&&['Active','Inactive'].includes(p.status),'Invalid status.');
     const r=col.doc(p.id);const current=await tx.get(r);check(current.exists,'Record not found.',404);
     if(production&&p.kind==='employees'&&current.data().accountUid){
       const account=db.collection('users').doc(current.data().accountUid);
       const a=await tx.get(account);
       check(a.data()?.role==='employee'&&a.data()?.employeeId===p.id,'Employee link inconsistent.',409);
       tx.update(account,{status:p.status,accessAfter:stamp,updatedAt:stamp,updatedBy:uid});
       tx.create(db.collection('accountAudit').doc(),{action:'status',employeeId:p.id,accountUid:account.id,status:p.status,actorUid:uid,at:stamp});
     }
     tx.update(r,{status:p.status,updatedAt:stamp,updatedBy:uid});return {};
    }
    const fields=masterFields(p.kind,p.fields);
    if(p.id){
     check(validId(p.id),'Invalid ID.');
     const r=col.doc(p.id);const current=await tx.get(r);check(current.exists,'Record not found.',404);
     if(production&&p.kind==='employees'&&current.data().accountUid){
       check(fields.email===current.data().email,'Linked login email cannot be changed in the employee register.',409);
       const account=db.collection('users').doc(current.data().accountUid),a=await tx.get(account);
       check(a.data()?.role==='employee'&&a.data()?.employeeId===p.id,'Employee link inconsistent.',409);
       tx.update(account,{name:fields.name,updatedAt:stamp,updatedBy:uid});
     }
     tx.update(r,{...fields,updatedAt:stamp,updatedBy:uid});return {id:r.id};
    }
    const r=col.doc();
    tx.create(r,{...fields,status:'Active',...(p.kind==='employees'?{accountUid:''}:{}),createdAt:stamp,createdBy:uid,updatedAt:stamp,updatedBy:uid});
    return {id:r.id};
   }
   throw new Problem('Unknown operation.',404);
  });
 }
 return async(req,res)=>{
  const send=(status,data)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(data));};
  try{
   check(req.method==='POST','POST required.',405);
   const token=req.headers.authorization?.match(/^Bearer (.+)$/)?.[1];check(token,'Sign in first.',401);
   let decoded;try{decoded=await verifiedUser(req,auth);}catch{throw new Problem('Invalid or revoked login.',401);}
   let raw='';for await(const chunk of req){raw+=chunk;check(raw.length<=65536,'Request too large.',413);}
   let p;try{p=JSON.parse(raw);}catch{throw new Problem('Invalid JSON.');}
   check(plain(p)&&typeof p.op==='string','Invalid request.');
   send(200,await execute(p,decoded.uid));
  }catch(e){if(!(e instanceof Problem))console.error('KGV data:',e.message);send(e instanceof Problem?e.status:500,{error:e instanceof Problem?e.message:'Data operation failed.'});}
 };
}
