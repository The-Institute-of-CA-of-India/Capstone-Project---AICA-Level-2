import {environmentAllowed,projectId as runtimeProject,verifiedUser,production} from './runtime.mjs';
import { initializeApp, getApps } from 'firebase-admin/app';
import { getAuth } from 'firebase-admin/auth';
import { getFirestore, FieldValue, Timestamp } from 'firebase-admin/firestore';

const projectId = runtimeProject;
const closed = s => ['Completed','Cancelled'].includes(s);
const unresolved = r => ['Open','Provided'].includes(r.status);
const blocking = r => r.blocking && unresolved(r);
const stamp = () => FieldValue.serverTimestamp();
class Problem extends Error { constructor(message, status=400) { super(message); this.status=status; } }
function check(ok, message, status=400) { if (!ok) throw new Problem(message,status); }
function text(v, max, required=false) { check(typeof v==='string','Invalid text.'); const s=v.trim(); check(s.length<=max && (!required || s.length>0),'Invalid or missing text.'); return s; }
function id(v) { check(typeof v==='string' && /^[A-Za-z0-9_-]{1,128}$/.test(v),'Invalid record ID.'); return v; }
function date(v) { check(typeof v==='string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(v),'Choose a date and time.'); const d=new Date(v+':00+05:30'); check(Number.isFinite(d.getTime()) && d.getTime()>Date.now(),'Choose a future date (IST).'); return Timestamp.fromDate(d); }
function optional(v,max) { return text(v??'',max); }
function record(s, message='Record not found.') { check(s.exists,message,404); return {id:s.id,...s.data()}; }
function assertLocal() {
  check(environmentAllowed(),'Phase 5A is emulator-only.',503);
}
export function makeHandler() {
  assertLocal();
  const app=getApps().find(a=>a.name==='kgv-phase5a') || initializeApp({projectId},'kgv-phase5a');
  const db=getFirestore(app), auth=getAuth(app);
  const users=db.collection('users'), employees=db.collection('employees'), clients=db.collection('clients');
  const tasks=db.collection('tasks'), infos=db.collection('informationRequests'), transfers=db.collection('transferRequests'), notices=db.collection('notifications');
  async function execute(op, p, uid) {
    return db.runTransaction(async tx=>{
      const actor=record(await tx.get(users.doc(uid)),'Account not authorised.');
      const director=actor.role==='director';
      if(production&&director)check(actor.status==='Active','Director inactive.',403);
      check(director || actor.role==='employee','Account not authorised.',403);
      if (!director) {
        const e=record(await tx.get(employees.doc(id(actor.employeeId))),'Employee account not linked.');
        check(e.status==='Active' && e.accountUid===uid,'Employee account inactive.',403);
      }
      // All reads precede writes. The office is small; directory and per-task dependencies are bounded by actual records.
      async function directory() {
        const [us,es]=await Promise.all([tx.get(users),tx.get(employees)]);
        const em=new Map(es.docs.map(d=>[d.id,d.data()]));
        return us.docs.flatMap(d=>{
          const u=d.data();
          if(u.role==='director'&&(!production||u.status==='Active')) return [{uid:d.id,name:u.name,role:'director',employeeId:''}];
          const e=em.get(u.employeeId);
          return u.role==='employee' && e?.status==='Active' && e.accountUid===d.id
            ? [{uid:d.id,name:e.name,role:'employee',employeeId:u.employeeId}] : [];
        });
      }
      if(op==='directory') return {people:await directory()};
      if(op==='notification/read') {
        const r=notices.doc(id(p.id)), n=record(await tx.get(r));
        check(n.recipientUid===uid,'Not your notification.',403);
        if(!n.readAt) tx.update(r,{readAt:stamp()});
        return {};
      }
      const people=await directory();
      const directors=people.filter(x=>x.role==='director').map(x=>x.uid);
      const person=(u)=>{const a=people.find(x=>x.uid===u);check(a,'Select an active, linked account.');return a;};
      const employee=(eid)=>{const a=people.find(x=>x.role==='employee'&&x.employeeId===eid);check(a,'Select an active employee with a linked login.');return a;};
      const notify=(recipients,title,message,taskId,kind='task',targetId=taskId)=>{
        for(const recipientUid of new Set(recipients.filter(Boolean))) {
          tx.create(notices.doc(),{recipientUid,title,message,taskId,kind,targetId,createdAt:stamp(),readAt:null});
        }
      };
      const actorName=actor.name;
      if(op==='task/create') {
        check(director,'Only directors can allocate tasks.',403);
        const e=employee(id(p.employeeId));
        let clientId='',clientName='Internal office work';
        if(p.clientId){ clientId=id(p.clientId);const c=record(await tx.get(clients.doc(clientId)));check(c.status==='Active','Client is inactive.');clientName=c.name; }
        const title=text(p.title,180,true),description=optional(p.description,4000),dueAt=date(p.due);
        check(['Low','Normal','High','Urgent'].includes(p.priority),'Invalid priority.');
        check(['Simple','Moderate','Complex'].includes(p.complexity),'Invalid complexity.');
        const ref=tasks.doc(), ev=ref.collection('events').doc();
        tx.create(ref,{title,description,employeeId:e.employeeId,employeeName:e.name,assigneeUid:e.uid,clientId,clientName,priority:p.priority,complexity:p.complexity,status:'Assigned',createdBy:uid,createdByName:actorName,createdAt:stamp(),updatedAt:stamp(),updatedBy:uid,dueAt,originalDueAt:dueAt,revision:1,lastEventId:ev.id,lastAction:'create',reviewSince:null});
        tx.create(ev,{action:'create',fromStatus:'',toStatus:'Assigned',actorName,actorUid:uid,note:'',at:stamp(),revision:1,employeeId:e.employeeId,employeeName:e.name,dueAt});
        notify([e.uid],'New task assigned',title,ref.id);
        return {id:ref.id};
      }
      let request=null, transfer=null, taskId;
      if(op.startsWith('info/') && op!=='info/create') { request=record(await tx.get(infos.doc(id(p.id)))); taskId=request.taskId; }
      else if(op==='transfer/decide'){transfer=record(await tx.get(transfers.doc(id(p.id)))); taskId=transfer.taskId;}
      else taskId=id(p.taskId);
      const ref=tasks.doc(id(taskId)), task=record(await tx.get(ref));
      const [ir,tr]=await Promise.all([tx.get(infos.where('taskId','==',taskId)),tx.get(transfers.where('taskId','==',taskId))]);
      const requests=ir.docs.map(d=>({id:d.id,...d.data()})), pending=tr.docs.map(d=>({id:d.id,...d.data()})).filter(t=>t.status==='Pending');
      const owner=task.assigneeUid===uid;
      const openBlockers=()=>requests.filter(blocking);
      check(!closed(task.status),'This task is closed.',409);
      function event(action, status, note='', changes={}) {
        const ev=ref.collection('events').doc();
        const next={...task,...changes,status};
        tx.update(ref,{...changes,status,updatedAt:stamp(),updatedBy:uid,revision:task.revision+1,lastEventId:ev.id,lastAction:action});
        tx.create(ev,{action,fromStatus:task.status,toStatus:status,actorName,actorUid:uid,note,at:stamp(),revision:task.revision+1,employeeId:next.employeeId,employeeName:next.employeeName,dueAt:next.dueAt});
      }
      const log=(action,note='')=>({action,actorUid:uid,actorName,note,at:Timestamp.now()});
      function updateInfo(r,changes,action,note='') {
        tx.update(infos.doc(r.id),{...changes,updatedAt:stamp(),history:FieldValue.arrayUnion(log(action,note))});
        Object.assign(r,changes);
      }
      function updateTransfer(t,changes) {tx.update(transfers.doc(t.id),{...changes,updatedAt:stamp()});}
      function cancelTransfers(reason) {
        for(const t of pending){updateTransfer(t,{status:'Withdrawn',decisionReason:reason,decidedBy:uid,decidedByName:actorName,decidedAt:stamp()});notify([t.requesterUid],'Transfer request closed',reason,taskId,'transfer',t.id);}
      }
      function closeRequests(reason) {
        for(const r of requests.filter(unresolved)){updateInfo(r,{status:'Cancelled'},'Cancelled',reason);notify([r.recipientUid,r.ownerUid],'Information request closed',reason,taskId,'info',r.id);}
      }
      function reassign(e,reason,action) {
        check(e.uid!==task.assigneeUid,'Choose a different employee.');
        check(task.status!=='Submitted','Review submitted work before transferring.');
        for(const r of requests.filter(unresolved)) {
          if(r.recipientUid===e.uid){updateInfo(r,{status:'Cancelled'},'Cancelled','New task owner was the information provider.');notify([r.ownerUid,r.recipientUid],'Information request closed','New owner was the information provider.',taskId,'info',r.id);}
          else {updateInfo(r,{ownerUid:e.uid,ownerName:e.name},'Owner changed',reason);notify([r.recipientUid,e.uid],'Information request reassigned',r.description,taskId,'info',r.id);}
        }
        event(action,'Assigned',reason,{employeeId:e.employeeId,employeeName:e.name,assigneeUid:e.uid,reviewSince:null});
        notify([task.assigneeUid,e.uid,task.createdBy],'Task reassigned',task.title,taskId);
      }
      if(op==='task/action') {
        const a=p.action,n=optional(p.note,2000); let status=task.status, changes={};
        check(director||owner,'Not your task.',403);
        if(['rework','extend','reassign','comment','cancel'].includes(a))check(n,'Enter a reason or comment.');
        switch(a){
          case 'acknowledge':check(owner&&task.status==='Assigned','Cannot acknowledge this task.',403);status=openBlockers().length?'Awaiting information':'Acknowledged';notify([task.createdBy],'Task acknowledged',task.title,taskId);break;
          case 'start':check(owner&&['Acknowledged','Awaiting information','Ready to resume','Rework'].includes(task.status),'Cannot start this task.',403);check(!openBlockers().length,'Resolve all blocking requests first.');status='In progress';break;
          case 'submit':check(owner&&task.status==='In progress','Cannot submit this task.',403);check(!openBlockers().length,'Resolve all blocking requests first.');status='Submitted';changes.reviewSince=stamp();cancelTransfers('Task submitted for review.');notify([task.createdBy],'Task submitted for review',task.title,taskId);break;
          case 'approve':check(director&&task.status==='Submitted','Only directors can approve submitted work.',403);status='Completed';changes.reviewSince=null;closeRequests('Task completed.');cancelTransfers('Task completed.');notify([task.assigneeUid,task.createdBy],'Task completed',task.title,taskId);break;
          case 'rework':check(director&&task.status==='Submitted','Only directors can return submitted work.',403);status='Rework';changes.reviewSince=null;notify([task.assigneeUid],'Rework requested',task.title,taskId);break;
          case 'extend':check(director,'Only directors can change deadlines.',403);changes.dueAt=date(p.due);notify([task.assigneeUid],'Task deadline changed',task.title,taskId);break;
          case 'reassign':check(director,'Only directors can reassign tasks.',403);check(!pending.length,'Decide the pending transfer request first.');reassign(employee(id(p.employeeId)),n,'reassign');return {};
          case 'cancel':check(director,'Only directors can cancel tasks.',403);status='Cancelled';changes.reviewSince=null;closeRequests('Task cancelled.');cancelTransfers('Task cancelled.');notify([task.assigneeUid],'Task cancelled',task.title,taskId);break;
          case 'comment':notify([owner?task.createdBy:task.assigneeUid],'Task comment added',task.title,taskId);break;
          default:throw new Problem('Unsupported task action.');
        }
        event(a,status,n,changes);return {};
      }
      if(op==='info/create') {
        check(owner||director,'Not authorised to request information.',403);
        check(task.status!=='Submitted','Return submitted work for rework first.');
        check(task.assigneeUid,'Link or reassign this task to an active employee first.');
        const recipient=person(id(p.recipientUid));check(recipient.uid!==task.assigneeUid && recipient.uid!==uid,'Select another person.');
        const description=text(p.description,2000,true),dueAt=date(p.due);
        check(typeof p.blocking==='boolean','Choose whether this is blocking.');
        const r=infos.doc();
        tx.create(r,{taskId,taskTitle:task.title,clientName:task.clientName,requesterUid:uid,requesterName:actorName,ownerUid:task.assigneeUid,ownerName:task.employeeName,recipientUid:recipient.uid,recipientName:recipient.name,description,blocking:p.blocking,dueAt,status:'Open',createdAt:stamp(),pendingSince:stamp(),updatedAt:stamp(),providedAt:null,providedBy:'',providedByName:'',source:'',reference:'',remarks:'',resolvedAt:null,history:[log('Requested',description)]});
        let status=task.status;
        if(p.blocking && (status!=='Assigned'||owner))status='Awaiting information';else if(status==='Assigned' && owner)status='Acknowledged';
        event('info_request',status,`${recipient.name}: ${description}${p.blocking?' (blocking)':''}`);
        notify([recipient.uid],'Information requested from you',description,taskId,'info',r.id);
        if(owner&&task.status==='Assigned')notify([task.createdBy],'Task acknowledged with information request',task.title,taskId);
        if(director&&!owner)notify([task.assigneeUid],'Information request raised',description,taskId,'info',r.id);
        return {id:r.id};
      }
      if(op.startsWith('info/')) {
        const r=requests.find(x=>x.id===request.id);
        check(r,'Request not found.',404);
        check(task.status!=='Submitted','Return submitted work for rework before changing requests.');
        const isOwner=r.ownerUid===uid, isProvider=r.recipientUid===uid;
        let status=task.status, n='';
        if(op==='info/provide') {
          check(director||isOwner||isProvider,'Not authorised to update information.',403);
          check(r.status==='Open','Request is not open.');
          const source=text(p.source,80,true),reference=optional(p.reference,1000),remarks=optional(p.remarks,2000);
          check(['Email','WhatsApp','Physical documents','Google Drive','Internal communication','Other'].includes(source),'Choose a valid source.');
          check(reference||remarks,'Add a reference or remarks.');
          n=`${r.description} | ${source} | ${reference} | ${remarks}`;
          updateInfo(r,{status:'Provided',providedAt:stamp(),providedBy:uid,providedByName:actorName,source,reference,remarks,resolvedAt:null},'Provided',n);
          notify([r.ownerUid],'Information available - verify it',r.description,taskId,'info',r.id);
          if(uid!==r.recipientUid)notify([r.recipientUid],'Information recorded by another person',r.description,taskId,'info',r.id);
        }else if(op==='info/resolve') {
          check(director||isOwner,'Only the task owner or director can confirm information.',403);check(r.status==='Provided','Information must be provided first.');
          n=optional(p.note,2000);updateInfo(r,{status:'Resolved',resolvedAt:stamp()},'Confirmed',n);
          notify([r.recipientUid],'Information accepted',r.description,taskId,'info',r.id);
        }else if(op==='info/reopen') {
          check(director||isOwner,'Only the task owner or director can reopen.',403);check(['Provided','Resolved'].includes(r.status),'Request cannot be reopened.');
          n=text(p.note,2000,true);updateInfo(r,{status:'Open',pendingSince:stamp(),resolvedAt:null},'Reopened',n);
          notify([r.recipientUid],'Information request reopened',r.description,taskId,'info',r.id);
        }else if(op==='info/cancel') {
          check(director,'Only directors can cancel information requests.',403);check(unresolved(r),'Request is not outstanding.');
          n=text(p.note,2000,true);updateInfo(r,{status:'Cancelled'},'Cancelled',n);notify([r.recipientUid,r.ownerUid],'Information request cancelled',r.description,taskId,'info',r.id);
        }else throw new Problem('Unknown information action.');
        if(openBlockers().length && status!=='Assigned')status='Awaiting information';
        if(!openBlockers().length && status==='Awaiting information') {status='Ready to resume';notify([task.assigneeUid],'All blocking information resolved',task.title,taskId);}
        event(op.replace('/','_'),status,n||r.description);return {};
      }
      if(op==='transfer/create') {
        check(owner&&actor.role==='employee','Only the assigned employee can request transfer.',403);
        check(task.status!=='Submitted','Submitted work cannot be transferred.');check(!pending.length,'A transfer request is already pending.');
        const reason=text(p.reason,2000,true);let suggestedUid='',suggestedName='';
        if(p.suggestedUid){const e=person(id(p.suggestedUid));check(e.role==='employee'&&e.uid!==uid,'Choose another employee.');suggestedUid=e.uid;suggestedName=e.name;}
        const t=transfers.doc();
        tx.create(t,{taskId,taskTitle:task.title,requesterUid:uid,requesterName:actorName,suggestedUid,suggestedName,reason,status:'Pending',createdAt:stamp(),updatedAt:stamp(),decidedAt:null,decidedBy:'',decidedByName:'',decisionReason:'',newEmployeeUid:'',newEmployeeName:''});
        event('transfer_request',task.status==='Assigned'?(openBlockers().length?'Awaiting information':'Acknowledged'):task.status,reason);
        notify(directors,'Transfer approval required',task.title,taskId,'transfer',t.id);
        return {id:t.id};
      }
      if(op==='transfer/decide') {
        check(director,'Only directors can decide transfer requests.',403);check(transfer.status==='Pending'&&transfer.requesterUid===task.assigneeUid,'Transfer is no longer pending.');
        const reason=text(p.reason,2000,true);
        if(p.approve===true){const e=person(id(p.newEmployeeUid));check(e.role==='employee','Select an employee.');reassign(e,reason,'transfer_approve');updateTransfer(transfer,{status:'Approved',decisionReason:reason,decidedAt:stamp(),decidedBy:uid,decidedByName:actorName,newEmployeeUid:e.uid,newEmployeeName:e.name});notify([transfer.requesterUid,e.uid],'Transfer approved',task.title,taskId,'transfer',transfer.id);}
        else if(p.approve===false){updateTransfer(transfer,{status:'Rejected',decisionReason:reason,decidedAt:stamp(),decidedBy:uid,decidedByName:actorName});event('transfer_reject',task.status,reason);notify([transfer.requesterUid],'Transfer request rejected',task.title,taskId,'transfer',transfer.id);}
        else throw new Problem('Choose approve or reject.');
        return {};
      }
      throw new Problem('Unknown operation.',404);
    });
  }
  return async function handler(req,res,next) {
    if(req.url?.split('?')[0]!=='/api/phase5a'){if(next)return next();res.writeHead(404).end();return;}
    const send=(code,data)=>{res.writeHead(code,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(data));};
    try {
      assertLocal();check(req.method==='POST','POST required.',405);
      const token=req.headers.authorization?.match(/^Bearer (.+)$/)?.[1];check(token,'Sign in first.',401);
      let decoded;try{decoded=await verifiedUser(req,auth);}catch{throw new Problem('Invalid login.',401);}
      let raw='';for await(const chunk of req){raw+=chunk;check(raw.length<=65536,'Request too large.',413);}
      let body;try{body=JSON.parse(raw);}catch{throw new Problem('Invalid request JSON.');}
      check(body&&typeof body.op==='string'&&body.data&&typeof body.data==='object','Invalid request.');
      send(200,await execute(body.op,body.data,decoded.uid));
    }catch(e){if(!(e instanceof Problem))console.error('KGV local service:',e.message);send(e.status||500,{error:e instanceof Problem?e.message:'Operation failed. See local Terminal for details.'});}
  };
}
