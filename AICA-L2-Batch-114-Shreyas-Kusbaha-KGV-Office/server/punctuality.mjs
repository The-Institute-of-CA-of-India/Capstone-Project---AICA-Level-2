import {createHmac,timingSafeEqual} from 'node:crypto';
export const IST=19800000;
export const UPGRADE_DATE='2026-12-01';
export const oldPolicy={effective:'0000-01-01',days:[1,2,3,4,5,6],start:'09:30',end:'18:00',grace:10};
export function policyFor(d,policies=[]){const saved=[...policies].filter(p=>p.effective<=d).sort((a,b)=>a.effective.localeCompare(b.effective)).at(-1)||oldPolicy;return d>=UPGRADE_DATE&&saved.effective<UPGRADE_DATE?{...saved,effective:UPGRADE_DATE,start:'10:00',grace:10}:saved;}
export const millis=v=>typeof v==='number'?v:v?.toMillis?.()??null;
export const dayOf=t=>new Date(t+IST).toISOString().slice(0,10);
export const base=d=>Date.parse(d+'T00:00:00+05:30');
const min=s=>Number(s.slice(0,2))*60+Number(s.slice(3));
export function punctuality(r,d,p,working,leave,now=Date.now()){
 const t=millis(r?.checkIn);const eligible=working&&t!==null&&(d>=UPGRADE_DATE?!['Full','AM'].includes(leave?.portion):!leave);
 // Exact server-time cutoff for new policy; historical reporting retains the old minute convention.
 const late=eligible&&(d>=UPGRADE_DATE?t>base(d)+(min(p.start)+p.grace)*60000:Math.floor((t-base(d))/60000)>min(p.start)+p.grace);
 const review=late&&d>=UPGRADE_DATE?(r?.lateReview?.status||'Required'):'Not required';
 const waived=late&&review==='Approved'&&r?.lateReview?.waived===true;
 return {late,counted:late&&d>=UPGRADE_DATE&&!waived,review,credit:t===null?'Not applicable':!late||d<UPGRADE_DATE?'Normal':review==='Approved'?'Approved — late':review==='Rejected'||(review==='Required'&&now>=base(d)+min(p.end)*60000)?'Absent (internal credit only)':'Withheld (internal credit only)',payrollReview:r?.payrollReview?.status||'',reviewReason:r?.lateReview?.reason||'',decisionReason:r?.lateReview?.decisionReason||'',decidedByName:r?.lateReview?.decidedByName||'',waived};
}
export function payrollState(record,records,policies,holidays,leaves){const explicit=record?.payrollReview?.status;if(explicit)return explicit;if(!record?.date)return "";const d=record.date;const p=policyFor(d,policies);const state=punctuality(record,d,p,p.days.includes(new Date(base(d)+IST).getUTCDay())&&!holidays.some(h=>h.date===d),leaves.find(l=>l.status==='Approved'&&l.chargeDates?.includes(d)));return state.counted&&monthCount(records.filter(r=>r.date<=d),d.slice(0,7),policies,holidays,leaves)>=3?'Pending':'';}
export function monthCount(records,month,policies,holidays,leaves){return records.filter(r=>r.date?.startsWith(month)&&punctuality(r,r.date,policyFor(r.date,policies),policyFor(r.date,policies).days.includes(new Date(base(r.date)+IST).getUTCDay())&&!holidays.some(h=>h.date===r.date),leaves.find(l=>l.status==='Approved'&&l.chargeDates?.includes(r.date))).counted).length;}
const sig=(key,s)=>createHmac('sha256',key).update(s).digest('base64url');
const binding=(key,uid)=>sig(key,'employee:'+uid);
export function makePersonalQr(key,uid,action,now){const slot=Math.floor(now/30000),s=`KGV7.${action}.${slot}.${binding(key,uid)}`;return {token:`${s}.${sig(key,s)}`,expiresAt:(slot+1)*30000,serverNow:now};}
export function validPersonalQr(key,uid,action,now,token){if(typeof token!=='string'||token.length>200)return false;const expected=makePersonalQr(key,uid,action,now).token;const a=Buffer.from(token),b=Buffer.from(expected);return a.length===b.length&&timingSafeEqual(a,b);}
