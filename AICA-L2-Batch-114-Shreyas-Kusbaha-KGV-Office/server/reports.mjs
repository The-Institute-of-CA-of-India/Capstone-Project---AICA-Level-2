import {policyFor,punctuality,payrollState} from './punctuality.mjs';
const DAY=86400000, IST=19800000, H=3600000;
const day=ms=>new Date(ms+IST).toISOString().slice(0,10);
const base=s=>Date.parse(s+'T00:00:00+05:30');
const ms=v=>typeof v==='number'&&Number.isFinite(v)?v:typeof v?.toMillis==='function'?v.toMillis():null;
const fmt=v=>ms(v)===null?'':new Date(ms(v)+IST).toISOString().slice(0,19).replace('T',' ');
const hrs=v=>Math.round(v/H*100)/100;
const closed=s=>['Completed','Cancelled'].includes(s);
const unresolved=s=>['Open','Provided'].includes(s);
const min=s=>Number(s.slice(0,2))*60+Number(s.slice(3));
const clock=t=>new Date(t+IST).toISOString().slice(11,16);
export function validateRange(start,end,now=Date.now()){
 for(const d of [start,end])if(typeof d!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(d)||!Number.isFinite(base(d))||day(base(d))!==d)throw Error('Choose valid start and end dates.');
 const a=base(start),b=base(end)+DAY;if(a>=b||b-a>366*DAY||end>day(now))throw Error('Choose a range of 1–366 days ending no later than today.');
 return {a,b:Math.min(b,now),today:day(now)};
}
export function buildReport(data,start,end,now=Date.now()){
 const {a,b,today}=validateRange(start,end,now),within=t=>t!==null&&t>=a&&t<b,dateWithin=d=>typeof d==='string'&&d>=start&&d<=end;
 const {users=[],employees=[],clients=[],tasks=[],informationRequests:infos=[],transferRequests:transfers=[],complianceObligations:comps=[],attendanceDays:attendance=[],leaveRequests:leaves=[],attendanceCorrections:corrections=[],officeHolidays:holidays=[],attendancePolicies:policies=[],events={}}=data;
 const pol=[...policies].sort((x,y)=>x.effective.localeCompare(y.effective)),holiday=new Set(holidays.map(x=>x.date));
 const policy=d=>policyFor(d,pol);
 const working=d=>policy(d).days.includes(new Date(base(d)+IST).getUTCDay())&&!holiday.has(d);
 function scheduled(x,y){let total=0;for(let t=base(day(x));t<y;t+=DAY){const d=day(t);if(!working(d))continue;const p=policy(d);total+=Math.max(0,Math.min(y,t+min(p.end)*60000)-Math.max(x,t+min(p.start)*60000));}return total;}
 const names=new Map(employees.map(e=>[e.id,e.name]));const userNames=new Map(users.map(u=>[u.id,u.name]));const userEmp=new Map(employees.filter(e=>e.accountUid).map(e=>[e.accountUid,e.id]));
 const empRows=new Map(),dirRows=new Map(),clientRows=new Map();
 function emp(id,name){const key=id||'unlinked';if(!empRows.has(key))empRows.set(key,{id:key,name:names.get(id)||name||'Unlinked',open:0,overdue:0,blocked:0,completed:0,onTime:0,rework:0,processing:0,processingSched:0,wait:0,review:0,ready:0,other:0,infoOwed:0,verify:0});return empRows.get(key);}
 function director(uid){const key=uid||'unknown';if(!dirRows.has(key))dirRows.set(key,{id:key,name:userNames.get(uid)||'Unknown director',reviewOwed:0,reviewTime:0,reviewSched:0,infoOwed:0,transfers:0});return dirRows.get(key);}
 function client(id,name){const key=id||'internal';if(!clientRows.has(key))clientRows.set(key,{id:key,name:clients.find(c=>c.id===id)?.name||name||'Internal office work',open:0,overdue:0,blocked:0,completed:0,complianceOpen:0,complianceLate:0,complianceFiled:0});return clientRows.get(key);}
 for(const e of employees)emp(e.id,e.name);for(const u of users.filter(u=>u.role==='director'))director(u.id);for(const c of clients)client(c.id,c.name);
 const taskDetails=[],historyRows=[],issues=[];let periodCompleted=0,periodOnTime=0,historyGaps=0;
 const currentTasks=tasks.filter(t=>!closed(t.status));
 for(const t of tasks){
  const e=emp(t.employeeId,t.employeeName),c=client(t.clientId,t.clientName),due=ms(t.dueAt);
  const blockers=infos.filter(i=>i.taskId===t.id&&i.blocking&&unresolved(i.status));
  if(!closed(t.status)){e.open++;c.open++;if(due!==null&&due<now){e.overdue++;c.overdue++;}if(t.status==='Awaiting information'||blockers.length){e.blocked++;c.blocked++;}if(t.status==='Submitted')director(t.createdBy).reviewOwed++;}
  const ev=[...(events[t.id]||[])].sort((x,y)=>x.revision-y.revision);
  const valid=ev.length>0&&ev.length===t.revision&&ev.every((v,i)=>v.revision===i+1&&ms(v.at)!==null&&(!i||(ms(v.at)>=ms(ev[i-1].at)&&v.fromStatus===ev[i-1].toStatus)))&&ev[0].toStatus==='Assigned'&&ev.at(-1).toStatus===t.status;
  const last=ev.at(-1),finished=closed(t.status)?ms(last?.at):null;
  const relevant=(ms(t.createdAt)??now)<b&&(!closed(t.status)||finished===null||finished>=a);
  if(!valid&&relevant){historyGaps++;issues.push([t.id,t.title,'Missing or inconsistent task events; duration excluded']);}
  const buckets={processing:0,wait:0,review:0,ready:0,other:0},sched={...buckets};
  if(valid){
   for(let i=0;i<ev.length;i++){const v=ev[i],stamp=ms(v.at);if(within(stamp))historyRows.push([t.id,t.title,v.revision,fmt(v.at),v.action,v.fromStatus,v.toStatus,v.actorName||'',v.employeeName||'',fmt(v.dueAt)]);
    if(v.action==='rework'&&within(stamp))emp(v.employeeId,v.employeeName).rework++;
    if(closed(v.toStatus))continue;
    const x=Math.max(a,stamp),y=Math.min(b,i+1<ev.length?ms(ev[i+1].at):now);if(y<=x)continue;
    const k=v.toStatus==='In progress'?'processing':v.toStatus==='Awaiting information'?'wait':v.toStatus==='Submitted'?'review':v.toStatus==='Ready to resume'?'ready':'other';
    const duration=y-x,work=scheduled(x,y),owner=emp(v.employeeId,v.employeeName);buckets[k]+=duration;sched[k]+=work;owner[k]+=duration;if(k==='processing')owner.processingSched+=work;if(k==='review'){const d=director(t.createdBy);d.reviewTime+=duration;d.reviewSched+=work;}
   }
   if(t.status==='Completed'&&within(finished)){const owner=emp(last.employeeId,last.employeeName);owner.completed++;c.completed++;periodCompleted++;const finalDue=ms(last.dueAt);if(finalDue!==null&&finished<=finalDue){owner.onTime++;periodOnTime++;}}
  }
  if(relevant||!closed(t.status))taskDetails.push([t.id,t.title,t.employeeName,t.clientName,t.status,fmt(t.createdAt),fmt(t.originalDueAt),fmt(t.dueAt),fmt(finished),!closed(t.status)&&due!==null&&due<now?'Yes':'No',blockers.map(i=>i.status==='Provided'?i.ownerName+' (verification)':i.recipientName).join('; '),valid?'Complete':'Incomplete',...Object.values(buckets).map(v=>valid?hrs(v):''),Object.values(buckets).reduce((s,v)=>s+v,0)>0&&valid?hrs(Object.values(buckets).reduce((s,v)=>s+v,0)):valid?0:'',...Object.values(sched).map(v=>valid?hrs(v):'')]);
 }
 function owed(uid,kind){if(userEmp.has(uid)){const e=emp(userEmp.get(uid));e[kind]++;}else if(kind==='infoOwed'&&users.some(u=>u.id===uid&&u.role==='director'))director(uid).infoOwed++;}
 const infoRows=[],providerRows=new Map(),responseRows=[];
 for(const i of infos){const t=tasks.find(t=>t.id===i.taskId);if(!t||closed(t.status)||!unresolved(i.status))continue;const provider=i.status==='Open',uid=provider?i.recipientUid:i.ownerUid,name=provider?i.recipientName:i.ownerName,since=ms(provider?i.pendingSince??i.createdAt:i.providedAt),due=ms(i.dueAt);owed(uid,provider?'infoOwed':'verify');const p=providerRows.get(uid)||{name,provide:0,verify:0,overdue:0};p[provider?'provide':'verify']++;if(provider&&due!==null&&due<now)p.overdue++;providerRows.set(uid,p);
  infoRows.push([i.id,i.taskId,i.taskTitle,i.clientName,i.description,i.blocking?'Yes':'No',i.status,name,provider?'Provide information':'Verify information',fmt(since),fmt(due),since===null?'':hrs(Math.max(0,now-since)),provider&&due!==null&&due<now?'Yes':'No']);}
 // Per-request durations may overlap across requests; do not add them to task turnaround.
 for(const i of infos){const logs=Array.isArray(i.history)?[...i.history]:[];let phase='',from=null,providerTime=0,verificationTime=0,providerScheduled=0,verificationScheduled=0,invalid=!logs.length||logs[0]?.action!=='Requested';
  function add(until){if(from===null||!phase)return;const x=Math.max(a,from),y=Math.min(b,until);if(y<=x)return;if(phase==='Open'){providerTime+=y-x;providerScheduled+=scheduled(x,y);}else if(phase==='Provided'){verificationTime+=y-x;verificationScheduled+=scheduled(x,y);}}
  for(const l of logs){const time=ms(l.at);if(time===null||(from!==null&&time<from)){invalid=true;break;}if(l.action==='Owner changed')continue;const next={Requested:'Open',Reopened:'Open',Provided:'Provided',Confirmed:'Resolved',Cancelled:'Cancelled'}[l.action];if(!next){invalid=true;break;}add(time);phase=next;from=time;}
  if(!invalid){add(now);if(phase!==i.status)invalid=true;}
  if(invalid){if((ms(i.createdAt)??now)<b)responseRows.push([i.id,i.taskId,i.taskTitle,i.recipientName,i.status,'Incomplete','','','','']);}
  else if(providerTime||verificationTime||within(ms(i.createdAt))||unresolved(i.status))responseRows.push([i.id,i.taskId,i.taskTitle,i.recipientName,i.status,'Complete',hrs(providerTime),hrs(providerScheduled),hrs(verificationTime),hrs(verificationScheduled)]);
 }
 // Each transfer is one shared approval obligation, not one per director.
 const transferRows=transfers.filter(r=>r.status==='Pending'||within(ms(r.createdAt))||within(ms(r.decidedAt))).map(r=>[r.id,r.taskId,r.taskTitle||'',r.requesterName||'',r.suggestedName||r.suggestedEmployeeName||'',r.status,fmt(r.createdAt),fmt(r.decidedAt),r.decidedByName||'']);
 const pendingTransfers=transfers.filter(r=>r.status==='Pending').length;
 const compRows=[];let filed=0,onTime=0,originalOnTime=0;const openComps=comps.filter(c=>['Open','Rework'].includes(c.status));
 for(const r of comps){const c=client(r.clientId,r.clientName),isOpen=['Open','Rework'].includes(r.status),late=isOpen&&r.dueDate<today,hasFiling=['Submitted','Completed'].includes(r.status)&&dateWithin(r.filedDate);if(isOpen){c.complianceOpen++;if(late)c.complianceLate++;}if(hasFiling){filed++;c.complianceFiled++;if(r.filedDate<=r.dueDate)onTime++;if(r.filedDate<=r.originalDueDate)originalOnTime++;}
  if(isOpen||r.status==='Submitted'||dateWithin(r.dueDate)||hasFiling||within(ms(r.completedAt)))compRows.push([r.id,r.clientName,r.typeName,r.period,r.scope||'',r.employeeName,r.status,r.originalDueDate,r.dueDate,r.filedDate||'',hasFiling?(r.filedDate<=r.dueDate?'Yes':'No'):'',hasFiling?(r.filedDate<=r.originalDueDate?'Yes':'No'):'',late?'Yes':'No',r.reference||'']);}
 const attendanceRows=[],attendanceTotals=[];const attMap=new Map(attendance.map(r=>[r.employeeId+'|'+r.date,r]));
 for(const e of employees){const z={present:0,absent:0,leave:0,late:0,early:0,missing:0,minutes:0,unknown:0,countedLate:0,pendingPayroll:0};
  for(let t=a;t<base(end)+DAY;t+=DAY){const d=day(t),r=attMap.get(e.id+'|'+d),l=leaves.find(l=>l.employeeId===e.id&&l.status==='Approved'&&l.chargeDates?.includes(d)),p=policy(d),checkIn=ms(r?.checkIn),checkOut=ms(r?.checkOut);const afterEnd=d<today||d===today&&clock(now)>=p.end;let status;
   if(e.joiningDate&&d<e.joiningDate)status='Not employed';else if(l?.portion==='Full')status='Leave';else if(l)status=checkIn!==null?'Half-day leave + present':'Half-day leave';else if(checkIn!==null)status='Present';else if(holiday.has(d))status='Holiday';else if(!working(d))status='Weekly off';else if(!afterEnd)status='Not checked in';else if(e.status==='Inactive'||!e.joiningDate)status='Not assessed';else status='Absent';
   if(status==='Not employed')continue;const valid=checkIn!==null&&checkOut!==null&&checkOut>=checkIn;const minutes=valid?Math.floor((checkOut-checkIn)/60000):null,normal=working(d)&&!l&&checkIn!==null,flags=punctuality(r,d,p,working(d),l,now),late=flags.late,early=normal&&checkOut!==null&&clock(checkOut)<p.end,missing=checkIn!==null&&checkOut===null&&afterEnd;
   if(checkIn!==null)z.present++;if(status==='Absent')z.absent++;if(l)z.leave+=l.portion==='Full'?1:0.5;if(late)z.late++;if(flags.counted)z.countedLate++;if(early)z.early++;if(missing)z.missing++;if(minutes!==null)z.minutes+=minutes;if(status==='Not assessed')z.unknown++;
   const payroll=payrollState(r,attendance.filter(a=>a.employeeId===e.id),pol,holidays,leaves.filter(a=>a.employeeId===e.id));if(['Pending','Reassess after correction'].includes(payroll))z.pendingPayroll++;attendanceRows.push([e.id,e.name,d,status,fmt(checkIn),fmt(checkOut),minutes===null?'':Math.round(minutes/60*100)/100,late?'Yes':'No',early?'Yes':'No',missing?'Yes':'No',flags.credit,flags.review,flags.waived?'Yes':'No',payroll,flags.reviewReason,flags.decisionReason,flags.decidedByName]);
  }attendanceTotals.push([e.id,e.name,e.status,z.present,z.absent,z.leave,z.late,z.early,z.missing,Math.round(z.minutes/60*100)/100,z.unknown,z.countedLate,z.pendingPayroll]);}
 const leaveRows=leaves.filter(l=>l.start<=end&&l.end>=start||within(ms(l.createdAt))||l.status==='Pending').map(l=>[l.id,l.employeeName,l.type,l.start,l.end,l.portion,l.units,l.status,fmt(l.createdAt),fmt(l.decidedAt),l.decidedByName||'']);
 const reviewRows=currentTasks.filter(t=>t.status==='Submitted').map(t=>{const review=ms(t.reviewSince)??ms(events[t.id]?.findLast?.(v=>v.toStatus==='Submitted'&&v.fromStatus!=='Submitted')?.at);return [t.id,t.title,t.employeeName,userNames.get(t.createdBy)||t.createdByName,fmt(review),review===null?'':hrs(now-review),review!==null&&now-review>=24*H?'Yes':'No'];});
 const meta=[['Period start (IST)',start],['Period end (IST)',end],['Generated (IST)',fmt(now)],['Backlog basis','Current as of generation, independent of selected period'],['Period metrics','Event intervals clipped to selected dates; completions counted on final approval'],['Processing','In progress status only; not measured labour or billable time'],['Waiting','Awaiting information status; simultaneous blockers not added to turnaround'],['Information response history','Per-request open and provided durations may overlap; not additive. Provider identified; historical verification owner not attributed after transfer.'],['Other time','Assigned, acknowledged, rework pending and other nonclosed stages'],['Scheduled hours','Overlap with effective office policy and holidays; not actual attendance or leave-adjusted hours'],['Attendance','Check-in to check-out, no break deductions; unknown joining date or inactive missing punches not assessed as absent. Physical attendance and internal credit separate; no payroll deduction computed or posted'],['Filing timeliness','Latest recorded filing only for Submitted or Completed records, against current and original dates'],['Review attribution','Task creator is designated reviewer; either director may actually approve; shared approvals counted once'],['Missing history','Incomplete task histories excluded from period durations and completion KPIs'],['Historical limitations','Current master names and status; no historical employment end date; no retrospective as-of backlog'],['Privacy','Director-only local report; no files uploaded to Google']];
 const tables=[
  {name:'Definitions',headers:['Item','Basis'],rows:meta},
  {name:'Employee performance',headers:['Employee ID','Employee','Open now','Overdue now','Blocked now','Completed in period','On time in period','Rework events','Processing h','Scheduled processing h','Waiting h','Review h','Ready h','Other h','Info owed now','Verification owed now'],rows:[...empRows.values()].map(e=>[e.id,e.name,e.open,e.overdue,e.blocked,e.completed,e.onTime,e.rework,hrs(e.processing),hrs(e.processingSched),hrs(e.wait),hrs(e.review),hrs(e.ready),hrs(e.other),e.infoOwed,e.verify])},
  {name:'Director accountability',headers:['UID','Director','Reviews owed now','Review calendar h','Review scheduled h','Information owed now'],rows:[...dirRows.values()].map(d=>[d.id,d.name,d.reviewOwed,hrs(d.reviewTime),hrs(d.reviewSched),d.infoOwed])},
  {name:'Task turnaround',headers:['Task ID','Task','Current employee','Client','Current status','Assigned IST','Original due IST','Current due IST','Closed IST','Overdue now','Current blockers','History','Processing h','Waiting h','Review h','Ready h','Other h','Total calendar h','Scheduled processing h','Scheduled waiting h','Scheduled review h','Scheduled ready h','Scheduled other h'],rows:taskDetails},
  {name:'Task event register',headers:['Task ID','Task','Revision','Time IST','Action','From','To','Actor','Assigned employee','Due IST'],rows:historyRows},
  {name:'Information outstanding',headers:['Request ID','Task ID','Task','Client','Information','Blocking','Status','Responsible person','Obligation','Pending since IST','Provider due IST','Pending calendar h','Provider overdue'],rows:infoRows},
  {name:'Information response history',headers:['Request ID','Task ID','Task','Provider','Current status','History','Provider calendar h','Provider scheduled h','Verification calendar h','Verification scheduled h'],rows:responseRows},
  {name:'Information by person',headers:['UID','Person','Provide now','Verify now','Overdue provider requests'],rows:[...providerRows.entries()].map(([uid,p])=>[uid,p.name,p.provide,p.verify,p.overdue])},
  {name:'Management review queue',headers:['Task ID','Task','Employee','Designated director','Submitted IST','Pending calendar h','24h escalation'],rows:reviewRows},
  {name:'Transfer register',headers:['Transfer ID','Task ID','Task','Requester','Suggested employee','Status','Requested IST','Decided IST','Decided by'],rows:transferRows},
  {name:'Client performance',headers:['Client ID','Client','Open tasks now','Overdue tasks now','Blocked tasks now','Completed tasks in period','Open compliance now','Overdue compliance now','Filed in period'],rows:[...clientRows.values()].map(c=>[c.id,c.name,c.open,c.overdue,c.blocked,c.completed,c.complianceOpen,c.complianceLate,c.complianceFiled])},
  {name:'Compliance register',headers:['ID','Client','Type','Period','Registration','Employee','Status','Original due','Current due','Filed date','On time current in period','On time original in period','Overdue now','Reference'],rows:compRows},
  {name:'Attendance summary',headers:['Employee ID','Employee','Current employment status','Days with check-in','Absent days','Leave units','Late arrivals','Early departures','Missing checkouts','Recorded hours','Not assessed days','Counted late arrivals in range','Pending payroll reviews in range'],rows:attendanceTotals},
  {name:'Attendance daily',headers:['Employee ID','Employee','Date','Status','Check-in IST','Check-out IST','Recorded hours','Late','Early','Missing checkout','Internal attendance credit (not payroll absence)','Late review','Late count waived','Payroll review (no deduction posted)','Employee explanation','Decision reason','Decided by'],rows:attendanceRows},
  {name:'Leave register',headers:['ID','Employee','Type','From','To','Portion','Total request units','Status','Requested IST','Decided IST','Decided by'],rows:leaveRows},
  {name:'Data quality',headers:['Task ID','Task','Issue'],rows:issues}
 ];
 const metrics={active:currentTasks.length,overdue:currentTasks.filter(t=>ms(t.dueAt)!==null&&ms(t.dueAt)<now).length,blocked:currentTasks.filter(t=>t.status==='Awaiting information'||infos.some(i=>i.taskId===t.id&&i.blocking&&unresolved(i.status))).length,info:infoRows.length,reviews:reviewRows.length,transfers:pendingTransfers,complianceOpen:openComps.length,complianceOverdue:openComps.filter(c=>c.dueDate<today).length,leavePending:leaves.filter(l=>l.status==='Pending').length,correctionsPending:corrections.filter(l=>l.status==='Pending').length,completed:periodCompleted,onTime:periodOnTime,filed,onTimeFiled:onTime,originalOnTimeFiled:originalOnTime,historyGaps};
 tables.unshift({name:'Management summary',headers:['Metric','Value'],rows:[['Period start',start],['Period end',end],['Generated IST',fmt(now)],...Object.entries(metrics)]});
 return {start,end,generatedAt:fmt(now),metrics,tables};
}
