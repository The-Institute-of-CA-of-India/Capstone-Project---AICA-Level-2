import {createHash} from 'node:crypto';
const active=s=>!['Completed','Cancelled'].includes(s);
const key=id=>createHash('sha256').update('kgv-compliance:'+id).digest('hex').slice(0,24);
const validEmail=s=>typeof s==='string'&&/^[A-Za-z0-9][A-Za-z0-9._+%-]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/.test(s)&&!s.endsWith('.test');
export function buildSnapshot(data, recipients, now=Date.now()){
 const {users,employees,tasks,informationRequests,transferRequests,complianceObligations,leaveRequests,attendanceCorrections}=data;
 const em=new Map(employees.map(e=>[e.id,e]));
 const people=users.filter(u=>u.role==='director'||(u.role==='employee'&&em.get(u.employeeId)?.status==='Active'&&em.get(u.employeeId)?.accountUid===u.id));
 const all=tasks.filter(t=>active(t.status)), infos=informationRequests.filter(i=>['Open','Provided'].includes(i.status));
 const open=complianceObligations.filter(c=>['Open','Rework'].includes(c.status));
 const reviews=complianceObligations.filter(c=>c.status==='Submitted');
 const rows=[];const seen=new Set();
 for(const p of people){const email=recipients[p.id];if(!email)continue;if(!validEmail(email)||seen.has(email.toLowerCase()))throw Error('Use a distinct valid recipient email per account.');seen.add(email.toLowerCase());const director=p.role==='director';const own=director?all:all.filter(t=>t.assigneeUid===p.id);const comp=director?open:open.filter(c=>c.assigneeUid===p.id);rows.push({email,role:p.role,activeTasks:own.length,overdueTasks:own.filter(t=>typeof t.dueAt?.toMillis==='function'&&t.dueAt.toMillis()<now).length,blockedTasks:own.filter(t=>t.status==='Awaiting information').length,infoOwed:infos.filter(i=>i.recipientUid===p.id&&i.status==='Open').length,verifyOwed:infos.filter(i=>i.ownerUid===p.id&&i.status==='Provided').length,reviewOwed:director?all.filter(t=>t.status==='Submitted'&&t.createdBy===p.id).length:0,transferApprovals:director?transferRequests.filter(t=>t.status==='Pending').length:0,complianceReviews:director?reviews.length:0,leaveApprovals:director?leaveRequests.filter(t=>t.status==='Pending').length:0,correctionApprovals:director?attendanceCorrections.filter(t=>t.status==='Pending').length:0,complianceDates:comp.map(c=>c.dueDate).filter(d=>/^\d{4}-\d{2}-\d{2}$/.test(d))});}
 if(!rows.length)throw Error('No active mapped recipient accounts.');
 return {version:1,mode:'LOCAL_TEST',generatedAt:new Date(now).toISOString(),recipients:rows,calendar:open.filter(c=>/^\d{4}-\d{2}-\d{2}$/.test(c.dueDate)).map(c=>({key:key(c.id),date:c.dueDate}))};
}

