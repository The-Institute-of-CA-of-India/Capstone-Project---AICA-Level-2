import {environmentAllowed,projectId as runtimeProject,verifiedUser,production} from './runtime.mjs';
import {randomBytes} from 'node:crypto';
import {policyFor,punctuality,monthCount,payrollState,makePersonalQr,validPersonalQr,UPGRADE_DATE} from './punctuality.mjs';
import {initializeApp,getApps} from 'firebase-admin/app';
import {getAuth} from 'firebase-admin/auth';
import {getFirestore,FieldValue,Timestamp} from 'firebase-admin/firestore';
const projectId=runtimeProject;
const dayMs=86400000, ist=19800000;
const stamp=()=>FieldValue.serverTimestamp();
const dayOf=(ms=Date.now())=>new Date(ms+ist).toISOString().slice(0,10);
const minuteOf=ms=>new Date(ms+ist).toISOString().slice(11,16);
const baseDay=d=>Date.parse(d+'T00:00:00+05:30');
const addDays=(d,n)=>dayOf(baseDay(d)+n*dayMs);
const types=['Casual','Sick','Paid','Unpaid','Compensatory'];
const closed=(r)=>r.status==='Approved';
class Problem extends Error{constructor(message,status=400){super(message);this.status=status;}}
function check(x,m,s=400){if(!x)throw new Problem(m,s);}
function text(v,max,required=false){check(typeof v==='string','Invalid text.');const s=v.trim();check(s.length<=max&&(!required||s.length),'Invalid or missing text.');return s;}
function id(v){check(typeof v==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(v),'Invalid ID.');return v;}
function date(v){check(typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(baseDay(v))&&dayOf(baseDay(v))===v,'Invalid date.');return v;}
function time(v){check(typeof v==='string'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(v),'Invalid time.');return v;}
function mins(v){return Number(v.slice(0,2))*60+Number(v.slice(3));}
function range(a,b){const n=Math.round((baseDay(b)-baseDay(a))/dayMs);check(n>=0&&n<=30,'Select a period of at most 31 days.');return Array.from({length:n+1},(_,i)=>addDays(a,i));}
function record(s){check(s.exists,'Record not found.',404);return {id:s.id,...s.data()};}
function rows(s){return s.docs.map(d=>({id:d.id,...d.data()}));}
function local(){check(environmentAllowed(),'Emulator only.',503);}
function serial(v){if(v instanceof Timestamp)return v.toMillis();if(Array.isArray(v))return v.map(serial);if(v&&typeof v==='object')return Object.fromEntries(Object.entries(v).map(([k,x])=>[k,serial(x)]));return v;}
export function makeAttendanceHandler(qrKey){
 local();const key=production?Buffer.from(qrKey||'', 'hex'):randomBytes(32);if(key.length!==32)throw Error('Persistent QR key required.');
 const app=getApps().find(a=>a.name==='kgv-phase6')||initializeApp({projectId},'kgv-phase6');
 const db=getFirestore(app),auth=getAuth(app), users=db.collection('users'), employees=db.collection('employees'), attendance=db.collection('attendanceDays'), leaves=db.collection('leaveRequests'), corrections=db.collection('attendanceCorrections'), holidays=db.collection('officeHolidays'), policies=db.collection('attendancePolicies'), notices=db.collection('notifications'), audit=db.collection('attendanceAudit');
 async function execute(op,p,uid){return db.runTransaction(async tx=>{
  const now=Date.now(),today=dayOf(now),actor=record(await tx.get(users.doc(uid))),director=actor.role==='director';
  check(director||actor.role==='employee','Access denied.',403);if(production&&director)check(actor.status==='Active','Director inactive.',403);
  let employee=null;if(!director){employee=record(await tx.get(employees.doc(id(actor.employeeId))));check(employee.status==='Active'&&employee.accountUid===uid,'Inactive or unlinked employee.',403);}
  const directors=op==='station'?[]:rows(await tx.get(users.where('role','==','director'))).filter(x=>!production||x.status==='Active').map(x=>x.id);
  const notify=(targets,title,message,kind,targetId)=>{for(const recipientUid of new Set(targets.filter(Boolean)))tx.create(notices.doc(),{recipientUid,title,message,taskId:'',kind,targetId,createdAt:stamp(),readAt:null});};
  const log=(kind,targetId,action,detail)=>tx.create(audit.doc(),{kind,targetId,action,actorUid:uid,actorName:actor.name,detail,at:stamp()});
  const employeeId=employee?.id, me=employee?.name??actor.name;
  const attendanceRef=(eid,d)=>attendance.doc(`${eid}_${d}`);
  if(op==='station'){check(!director,'Employee login required for personal QR.',403);check(['in','out'].includes(p.action),'Invalid action.');const a=(await tx.get(attendanceRef(employeeId,today))).data();check(p.action==='in'?!a?.checkIn:!!a?.checkIn&&!a.checkOut,'Attendance action already recorded or not available.',409);return makePersonalQr(key,uid,p.action,now);}
  if(op==='overview'){
   const month=text(p.month,7,true);check(/^\d{4}-(0[1-9]|1[0-2])$/.test(month),'Invalid month.');const start=date(month+'-01');const end=dayOf(Date.UTC(Number(month.slice(0,4)),Number(month.slice(5)),0)-ist);const days=range(start,end);
   const [es,as,ls,cs,hs,ps]=await Promise.all([
    director?tx.get(employees):Promise.resolve(null),
    tx.get(director?attendance:attendance.where('employeeId','==',employeeId)),
    tx.get(director?leaves:leaves.where('employeeId','==',employeeId)),
    tx.get(director?corrections:corrections.where('employeeId','==',employeeId)),tx.get(holidays),tx.get(policies)]);
   const allA=rows(as),allL=rows(ls),allC=rows(cs),allH=rows(hs),allP=rows(ps).sort((a,b)=>a.effective.localeCompare(b.effective));
   const people=(director?rows(es):[employee]).filter(e=>e.status==='Active'||allA.some(a=>a.employeeId===e.id&&a.date.startsWith(month))||allL.some(l=>l.employeeId===e.id&&l.start<=end&&l.end>=start)).map(e=>({id:e.id,name:e.name,status:e.status,joiningDate:e.joiningDate||'',accountUid:e.accountUid||''}));
   const policyOn=d=>policyFor(d,allP);
   const holidayOn=d=>allH.find(h=>h.date===d);
   function daily(e,d){const a=allA.find(a=>a.employeeId===e.id&&a.date===d),l=allL.find(l=>l.employeeId===e.id&&l.start<=d&&l.end>=d&&closed(l)&&l.chargeDates.includes(d)),policy=policyOn(d),holiday=holidayOn(d),weekday=new Date(baseDay(d)+ist).getUTCDay();const working=policy.days.includes(weekday)&&!holiday;
    const checkIn=a?.checkIn?.toMillis()??null,checkOut=a?.checkOut?.toMillis()??null;let status;
    if(e.joiningDate&&d<e.joiningDate)status='Not employed';else if(l?.portion==='Full')status='Leave';else if(l)status=checkIn?'Half-day leave + present':'Half-day leave';else if(checkIn)status='Present';else if(holiday)status='Holiday';else if(!working)status='Weekly off';else if(d>today)status='Upcoming';else if(d===today&&minuteOf(now)<policy.end)status='Not checked in';else if((e.status==='Inactive'||!e.joiningDate)&&!a)status='Not assessed';else status='Absent';
    const normal=working&&!l&&!!checkIn;const punctual=punctuality(a,d,policy,working,l,now);const payrollReview=payrollState(a,allA.filter(x=>x.employeeId===e.id),allP,allH,allL.filter(x=>x.employeeId===e.id));return {employeeId:e.id,name:e.name,date:d,status,checkIn,checkOut,minutes:checkIn&&checkOut?Math.floor((checkOut-checkIn)/60000):null,...punctual,payrollReview,early:normal&&!!checkOut&&minuteOf(checkOut)<policy.end,missingCheckout:!!checkIn&&!checkOut&&(d<today||(d===today&&minuteOf(now)>=policy.end)),leavePortion:l?.portion??'',revision:a?.revision??0};
   }
   const register=people.flatMap(e=>days.map(d=>daily(e,d)));const todayRows=people.filter(e=>e.status==='Active').map(e=>daily(e,today));
   const currentMonth=today.slice(0,7);const punctualitySummary=(director?rows(es):[employee]).filter(e=>e.status==='Active').map(e=>({employeeId:e.id,name:e.name,count:monthCount(allA.filter(a=>a.employeeId===e.id),currentMonth,allP,allH,allL.filter(l=>l.employeeId===e.id))}));const reviewRows=allA.filter(a=>a.date>=UPGRADE_DATE).map(a=>daily({id:a.employeeId,name:a.name,status:'Active'},a.date)).filter(a=>a.review!=='Not required'||['Pending','Reassess after correction'].includes(a.payrollReview));return serial({today,serverNow:now,people,register,todayRows,punctualitySummary,reviewRows,leaves:allL.sort((a,b)=>(b.createdAt?.toMillis()??0)-(a.createdAt?.toMillis()??0)),corrections:allC.sort((a,b)=>(b.createdAt?.toMillis()??0)-(a.createdAt?.toMillis()??0)),holidays:allH.sort((a,b)=>a.date.localeCompare(b.date)),policy:policyOn(today),policies:allP});
  }
  if(op==='punch'){
   check(!director,'Employee login required.',403);check(['in','out'].includes(p.action),'Invalid action.');check(validPersonalQr(key,uid,p.action,now,p.token),'QR expired, wrong account or wrong action. Scan your current personal code.');
   const ref=attendanceRef(employeeId,today),snap=await tx.get(ref);const a=snap.data();
   const ls=rows(await tx.get(leaves.where('employeeId','==',employeeId)));
   check(a?.[p.action==='in'?'lastQrIn':'lastQrOut']!==p.token,'QR already used.',409);
   if(p.action==='in'){
    check(!employee.joiningDate||employee.joiningDate<=today,'Employment has not started.');check(!a?.checkIn,'Already checked in.',409);check(!ls.some(l=>closed(l)&&l.portion==='Full'&&l.chargeDates.includes(today)),'Full-day leave is approved; contact management.');
    const [ps,hs,ats]=await Promise.all([tx.get(policies),tx.get(holidays),tx.get(attendance.where('employeeId','==',employeeId))]);const pp=rows(ps),hh=rows(hs),policy=policyFor(today,pp);const punch={employeeId,name:me,date:today,checkIn:Timestamp.fromMillis(now),checkOut:null,revision:(a?.revision??0)+1,updatedAt:stamp(),lastQrIn:p.token};
    const late=punctuality(punch,today,policy,policy.days.includes(new Date(baseDay(today)+ist).getUTCDay())&&!hh.some(h=>h.date===today),ls.find(l=>closed(l)&&l.chargeDates.includes(today))).counted;
    if(late){const count=monthCount(rows(ats).filter(r=>r.date!==today).concat(punch),today.slice(0,7),pp,hh,ls);punch.lateReview={status:'Required'};if(count>=3)punch.payrollReview={status:'Pending'};notify([uid],count>=2?'Punctuality warning':'Late check-in recorded',count>=3?'Salary deduction review flagged; no automatic deduction.':count===2?'Second late arrival this month. Next delay triggers salary deduction review.':'Submit your late attendance explanation.','attendance',ref.id);notify(directors,'Late check-in recorded',me+' | '+today+' | late count '+count,'attendance',ref.id);}
    tx.set(ref,punch,{merge:true});
   }else{check(a?.checkIn&&!a.checkOut,'Check-in required, or already checked out.',409);check(now>a.checkIn.toMillis(),'Check-out must follow check-in.');tx.update(ref,{checkOut:Timestamp.fromMillis(now),lastQrOut:p.token,revision:a.revision+1,updatedAt:stamp()});}
   log('attendance',ref.id,p.action,'QR attendance');return {ok:true,action:p.action,recordedAt:now,date:today};
  }
  if(['late/request','late/decide','payroll/decide'].includes(op)){
   check(op==='late/request'?!director:director,'Access denied.',403);
   const eid=director?id(p.employeeId):employeeId,d=date(p.date),ref=attendanceRef(eid,d);const a=record(await tx.get(ref));check(d>=UPGRADE_DATE&&d<=today,'Date outside attendance review period.');const [ps,hs,ls]=await Promise.all([tx.get(policies),tx.get(holidays),tx.get(leaves.where('employeeId','==',eid))]);const pp=rows(ps),hh=rows(hs),ll=rows(ls),policy=policyFor(d,pp);const state=punctuality(a,d,policy,policy.days.includes(new Date(baseDay(d)+ist).getUTCDay())&&!hh.some(h=>h.date===d),ll.find(l=>closed(l)&&l.chargeDates.includes(d)));const reason=text(p.reason,2000,true);
   if(op==='late/request'){check(!director&&state.late&&['Required','Rejected'].includes(state.review),'No eligible late review.',409);tx.update(ref,{lateReview:{status:'Pending',reason,requestedAt:stamp(),requestedBy:uid},updatedAt:stamp()});notify(directors,'Late attendance review requested',me+' | '+d,'attendance',ref.id);log('late',ref.id,'request',reason);return {};}
   check(director,'Director required.',403);const target=record(await tx.get(employees.doc(eid)));
   if(op==='late/decide'){check(state.late&&state.review==='Pending','No pending late review.',409);check(typeof p.approve==='boolean'&&typeof p.waive==='boolean'&&(!p.waive||p.approve),'Invalid decision.');const status=p.approve?'Approved':'Rejected';tx.update(ref,{lateReview:{...a.lateReview,status,waived:p.waive,decisionReason:reason,decidedBy:uid,decidedByName:actor.name,decidedAt:stamp()},updatedAt:stamp()});notify([target.accountUid],'Late attendance '+status.toLowerCase(),d+' | '+reason,'attendance',ref.id);log('late',ref.id,status,{reason,waived:p.waive});return {};}
   const records=rows(await tx.get(attendance.where('employeeId','==',eid)));check(['Pending','Reassess after correction'].includes(payrollState(a,records,pp,hh,ll)),'No pending payroll review.',409);check(['No deduction','Refer to payroll'].includes(p.decision),'Invalid payroll disposition.');tx.update(ref,{payrollReview:{status:p.decision,reason,decidedBy:uid,decidedByName:actor.name,decidedAt:stamp()},updatedAt:stamp()});log('payroll',ref.id,p.decision,reason);notify([target.accountUid],'Payroll review decision',d+' | '+p.decision+' (no deduction posted by KGV Office)','attendance',ref.id);return {};
  }
  if(op==='policy/save'){
   check(director,'Director required.',403);const effective=date(p.effective);check(effective>today,'Policy changes must start on a future date.');const start=time(p.start),end=time(p.end);check(start<end,'Office end time must follow start time.');check(Array.isArray(p.days)&&p.days.length>0&&p.days.length<=7&&p.days.every(n=>Number.isInteger(n)&&n>=0&&n<=6)&&new Set(p.days).size===p.days.length,'Select valid working days.');check(Number.isInteger(p.grace)&&p.grace>=0&&p.grace<=120,'Grace must be 0–120 minutes.');const ref=policies.doc(effective);check(!(await tx.get(ref)).exists,'A policy already starts on this date.');
   // No retroactive changes to previously approved leave calculations.
   const future=rows(await tx.get(leaves.where('status','==','Approved')));check(!future.some(l=>l.end>=effective),'Existing approved leave extends beyond this date; resolve it before changing policy.');
   tx.create(ref,{effective,start,end,days:p.days,grace:p.grace,createdAt:stamp(),createdBy:uid});log('policy',ref.id,'create',`${start}-${end}`);return {};
  }
  if(op==='holiday/save'||op==='holiday/remove'){
   check(director,'Director required.',403);const d=date(p.date);check(d>today,'Holidays may only be changed for future dates.');const ref=holidays.doc(d),snap=await tx.get(ref);const approved=rows(await tx.get(leaves.where('status','==','Approved')));check(!approved.some(l=>l.start<=d&&l.end>=d),'Approved leave exists on this date; resolve it first.');
   if(op==='holiday/save'){const name=text(p.name,160,true);tx.set(ref,{date:d,name,updatedAt:stamp(),updatedBy:uid});log('holiday',d,'save',name);}else{check(snap.exists,'Holiday not found.',404);tx.delete(ref);log('holiday',d,'remove',snap.data().name);}return {};
  }
  if(op==='leave/create'){
   check(!director,'Employee required.',403);const start=date(p.start),end=date(p.end),days=range(start,end);check(start>=today,'Leave cannot be requested for past dates.');check(!employee.joiningDate||start>=employee.joiningDate,'Leave cannot precede joining date.');check(types.includes(p.type),'Invalid leave type.');check(['Full','AM','PM'].includes(p.portion)&& (p.portion==='Full'||start===end),'Half-day leave must be a single day.');const reason=text(p.reason,2000,true);
   const [ls,hs,ps]=await Promise.all([tx.get(leaves.where('employeeId','==',employeeId)),tx.get(holidays),tx.get(policies)]);const all=rows(ls);check(!all.some(l=>['Pending','Approved'].includes(l.status)&&l.start<=end&&l.end>=start),'Overlapping leave request.');const ph=rows(hs),pp=rows(ps).sort((a,b)=>a.effective.localeCompare(b.effective));const chargeDates=days.filter(d=>policyFor(d,pp).days.includes(new Date(baseDay(d)+ist).getUTCDay())&&!ph.some(h=>h.date===d));check(chargeDates.length,'No scheduled working days in range.');const ref=leaves.doc();tx.create(ref,{employeeId,employeeName:me,employeeUid:uid,start,end,portion:p.portion,type:p.type,reason,chargeDates,units:chargeDates.length*(p.portion==='Full'?1:0.5),status:'Pending',createdAt:stamp(),updatedAt:stamp()});notify(directors,'Leave approval requested',me+' | '+start+' to '+end,'leave',ref.id);log('leave',ref.id,'request',reason);return {id:ref.id};
  }
  if(op==='leave/decide'){
   check(director,'Director approval required.',403);const ref=leaves.doc(id(p.id)),l=record(await tx.get(ref));check(l.status==='Pending','Already decided.',409);check(typeof p.approve==='boolean','Choose approval or rejection.');const reason=text(p.reason??'',2000,!p.approve);
   if(p.approve){check(l.start>=today,'Leave start has passed; use attendance correction instead.');const [es,ls,hs,ps,...ats]=await Promise.all([tx.get(employees.doc(l.employeeId)),tx.get(leaves.where('employeeId','==',l.employeeId)),tx.get(holidays),tx.get(policies),...l.chargeDates.map(d=>tx.get(attendanceRef(l.employeeId,d)))]);check(es.data()?.status==='Active','Employee inactive.');check(!rows(ls).some(r=>r.id!==l.id&&closed(r)&&r.start<=l.end&&r.end>=l.start),'Overlapping approved leave.');const pp=rows(ps).sort((a,b)=>a.effective.localeCompare(b.effective)),ph=rows(hs);const charge=range(l.start,l.end).filter(d=>policyFor(d,pp).days.includes(new Date(baseDay(d)+ist).getUTCDay())&&!ph.some(h=>h.date===d));check(JSON.stringify(charge)===JSON.stringify(l.chargeDates),'Calendar changed; reject and request again.');if(l.portion==='Full')check(!ats.some(s=>s.data()?.checkIn),'Attendance already recorded; full-day leave cannot be approved.');}
   const status=p.approve?'Approved':'Rejected';tx.update(ref,{status,decisionReason:reason,decidedBy:uid,decidedByName:actor.name,decidedAt:stamp(),updatedAt:stamp()});notify([l.employeeUid],'Leave '+status.toLowerCase(),l.start+' to '+l.end,'leave',ref.id);log('leave',ref.id,status,reason);return {};
  }
  if(op==='leave/cancel'){
   check(director,'Director required.',403);const ref=leaves.doc(id(p.id)),l=record(await tx.get(ref));check(l.status==='Approved'&&l.start>today,'Only future approved leave may be cancelled.',409);const reason=text(p.reason,2000,true);tx.update(ref,{status:'Cancelled',decisionReason:reason,decidedBy:uid,decidedByName:actor.name,decidedAt:stamp(),updatedAt:stamp()});notify([l.employeeUid],'Approved leave cancelled',l.start+' to '+l.end,'leave',ref.id);log('leave',ref.id,'Cancelled',reason);return {};
  }
  if(op==='leave/withdraw'){
   const ref=leaves.doc(id(p.id)),l=record(await tx.get(ref));check(!director&&l.employeeUid===uid,'Not your leave.',403);check(l.status==='Pending','Only pending leave can be withdrawn.');tx.update(ref,{status:'Withdrawn',updatedAt:stamp()});notify(directors,'Leave request withdrawn',me,'leave',ref.id);log('leave',ref.id,'Withdrawn','');return {};
  }
  if(op==='correction/create'){
   check(!director,'Employee required.',403);const d=date(p.date);check(d<=today,'Future attendance cannot be corrected.');check(!employee.joiningDate||d>=employee.joiningDate,'Attendance cannot precede joining date.');const inTime=time(p.inTime),outTime=p.outTime?time(p.outTime):'';check(!outTime||outTime>inTime,'Check-out must follow check-in.');const inMs=Date.parse(d+'T'+inTime+':00+05:30'),outMs=outTime?Date.parse(d+'T'+outTime+':00+05:30'):null;check(inMs<=now&&(!outMs||outMs<=now),'Attendance times cannot be in the future.');const reason=text(p.reason,2000,true);const [a,cs]=await Promise.all([tx.get(attendanceRef(employeeId,d)),tx.get(corrections.where('employeeId','==',employeeId))]);check(!rows(cs).some(r=>r.date===d&&r.status==='Pending'),'A correction is already pending for this date.');const ref=corrections.doc();tx.create(ref,{employeeId,employeeName:me,employeeUid:uid,date:d,inTime,outTime,reason,baseRevision:a.data()?.revision??0,status:'Pending',createdAt:stamp(),updatedAt:stamp()});notify(directors,'Attendance correction requested',me+' | '+d,'attendance',ref.id);log('correction',ref.id,'request',reason);return {id:ref.id};
  }
  if(op==='correction/decide'){
   check(director,'Director approval required.',403);const ref=corrections.doc(id(p.id)),c=record(await tx.get(ref));check(c.status==='Pending','Already decided.',409);check(typeof p.approve==='boolean','Choose approval or rejection.');const reason=text(p.reason??'',2000,!p.approve);
   if(p.approve){const aRef=attendanceRef(c.employeeId,c.date),[a,ls]=await Promise.all([tx.get(aRef),tx.get(leaves.where('employeeId','==',c.employeeId))]);check((a.data()?.revision??0)===c.baseRevision,'Attendance changed; reject and request again.',409);check(!rows(ls).some(l=>closed(l)&&l.portion==='Full'&&l.chargeDates.includes(c.date)),'Full-day leave conflicts with correction.');const checkIn=Timestamp.fromMillis(Date.parse(c.date+'T'+c.inTime+':00+05:30')),checkOut=c.outTime?Timestamp.fromMillis(Date.parse(c.date+'T'+c.outTime+':00+05:30')):null;tx.set(aRef,{...(a.data()||{}),employeeId:c.employeeId,name:c.employeeName,date:c.date,checkIn,checkOut,revision:c.baseRevision+1,updatedAt:stamp(),...(a.data()?.checkIn?.toMillis()!==checkIn.toMillis()?{lateReview:{status:'Required'},payrollReview:a.data()?.payrollReview?.status?{status:'Reassess after correction'}:null}:{})});log('attendance',aRef.id,'correction',{before:a.data()??null,after:{checkIn,checkOut},reason:c.reason});}
   const status=p.approve?'Approved':'Rejected';tx.update(ref,{status,decisionReason:reason,decidedBy:uid,decidedByName:actor.name,decidedAt:stamp(),updatedAt:stamp()});notify([c.employeeUid],'Attendance correction '+status.toLowerCase(),c.date,'attendance',ref.id);log('correction',ref.id,status,reason);return {};
  }
  throw new Problem('Unknown operation.',404);
 });}
 return async function handler(req,res,next){if(req.url?.split('?')[0]!=='/api/phase6'){if(next)return next();res.writeHead(404).end();return;}const send=(status,data)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(data));};try{local();check(req.method==='POST','POST required.',405);const token=req.headers.authorization?.match(/^Bearer (.+)$/)?.[1];check(token,'Sign in first.',401);let decoded;try{decoded=await verifiedUser(req,auth);}catch{throw new Problem('Invalid login.',401);}let raw='';for await(const chunk of req){raw+=chunk;check(raw.length<=65536,'Request too large.',413);}let body;try{body=JSON.parse(raw);}catch{throw new Problem('Invalid JSON.');}check(body&&typeof body.op==='string'&&body.data&&typeof body.data==='object','Invalid request.');send(200,await execute(body.op,body.data,decoded.uid));}catch(e){if(!(e instanceof Problem))console.error('KGV attendance:',e.message);send(e instanceof Problem?e.status:500,{error:e instanceof Problem?e.message:'Attendance operation could not be confirmed. Check the register and contact your director if necessary.'});}};
}
