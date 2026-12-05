import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {timingSafeEqual,createHash} from 'node:crypto';
import {mode,production,projectId,environmentAllowed,officeAllowed,validRuntime} from './server/runtime.mjs';

const root=path.dirname(fileURLToPath(import.meta.url)),dist=path.join(root,'dist');
const local=mode==='emulator';
if(!['locked','emulator','cloud'].includes(mode))throw Error('Unsupported runtime mode.');
if(mode!=='locked'&&!environmentAllowed())throw Error('Unsafe runtime configuration.');
const send=(res,status,data)=>{res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(data));};
const handlers=new Map();
let db,auth,makeAttendanceHandler,localAttendance;
if(local||production){
  const {initializeApp,getApps}=await import('firebase-admin/app');
  const {getFirestore}=await import('firebase-admin/firestore');
  const {getAuth}=await import('firebase-admin/auth');
  const app=getApps().find(a=>a.name==='kgv-runtime')||initializeApp({projectId},'kgv-runtime');
  db=getFirestore(app);auth=getAuth(app);
  const {makeCloudDataHandler}=await import('./server/cloud-data.mjs');
  const {makeHandler}=await import('./server/phase5a.mjs');
  ({makeAttendanceHandler}=await import('./server/attendance.mjs'));
  const {makeComplianceHandler}=await import('./server/compliance.mjs');
  const {makeReportsHandler}=await import('./server/report-handler.mjs');
  handlers.set('/api/data',makeCloudDataHandler());
  handlers.set('/api/phase5a',makeHandler());
  handlers.set('/api/phase7',makeComplianceHandler());
  handlers.set('/api/phase9',makeReportsHandler());
  if(local)localAttendance=makeAttendanceHandler();
}
const runtimeRef=()=>db.collection('systemConfig').doc('runtime');
function bearer(req){
 const h=req.headers.authorization;
 if(typeof h!=='string'||h.length>8200)return '';
 return /^Bearer ([^\s]+)$/.exec(h)?.[1]||'';
}
function equalSecret(a,b){
 if(typeof a!=='string'||typeof b!=='string'||!a||!b)return false;
 return timingSafeEqual(createHash('sha256').update(a).digest(),createHash('sha256').update(b).digest());
}
async function accessGate(req,res){
 if(process.env.K_SERVICE!=='academic-cloud-disabled'){send(res,503,{error:'Published runtime required.'});return;}
 const token=bearer(req);
 if(!token){send(res,401,{error:'Sign in first.'});return;}
 let decoded;
 try{decoded=await auth.verifyIdToken(token,true);}
 catch{send(res,401,{error:'Invalid, expired or revoked login.'});return;}
 try{
   const [c,u]=await Promise.all([runtimeRef().get(),db.collection('users').doc(decoded.uid).get()]);
   const cfg=c.data(),actor=u.data();
   if(!validRuntime(cfg)){send(res,503,{error:'Production access is not activated.'});return;}
   if(!actor||actor.status!=='Active'||!['director','employee'].includes(actor.role)){send(res,403,{error:'Account not authorised.'});return;}
   if(actor.accessAfter&&(!Number.isFinite(actor.accessAfter.seconds)||!Number.isFinite(decoded.auth_time)||decoded.auth_time<=actor.accessAfter.seconds)){send(res,401,{error:'Sign out and sign in again.'});return;}
   if(actor.role==='employee'){
     if(!officeAllowed(req.headers,cfg)){send(res,403,{error:'Office network access required.'});return;}
     if(typeof actor.employeeId!=='string'||!/^[A-Za-z0-9_-]{1,128}$/.test(actor.employeeId)){send(res,403,{error:'Employee not linked.'});return;}
     const employee=(await db.collection('employees').doc(actor.employeeId).get()).data();
     if(employee?.status!=='Active'||employee.accountUid!==decoded.uid){send(res,403,{error:'Employee inactive or unlinked.'});return;}
   }
   req.kgvVerified=decoded;
   return {cfg,actor};
 }catch{send(res,503,{error:'Office access verification unavailable.'});}
}
async function snapshot(req,res){
 if(process.env.K_SERVICE!=='academic-cloud-disabled')return send(res,503,{error:'Published runtime required.'});
 if(req.method!=='GET')return send(res,405,{error:'Method not allowed.'});
 // Refuse before any database read if the server-side secret has not been installed.
 const secret=process.env.KGV_AUTOMATION_TOKEN;
 if(typeof secret!=='string'||!/^[a-f0-9]{64}$/i.test(secret)||!equalSecret(bearer(req),secret))return send(res,401,{error:'Automation not authorised.'});
 try{
   const cfg=(await runtimeRef().get()).data();
   if(!validRuntime(cfg)||cfg.automationEnabled!==true)return send(res,503,{error:'Automation disabled.'});
   const names=['users','employees','tasks','informationRequests','transferRequests','complianceObligations','leaveRequests','attendanceCorrections'];
   const data=await db.runTransaction(async tx=>{
     const rows=await Promise.all(names.map(n=>tx.get(db.collection(n).limit(1001))));
     if(rows.some(r=>r.size>1000))throw Error('Snapshot limit exceeded.');
     const out=Object.fromEntries(names.map((n,i)=>[n,rows[i].docs.map(d=>({...d.data(),id:d.id}))]));
     out.users=out.users.filter(u=>u.status==='Active');
     return out;
   },{readOnly:true});
   const {buildSnapshot}=await import('./server/snapshot.mjs');
   const recipients=cfg.reminderRecipients;
   if(!recipients||typeof recipients!=='object'||Array.isArray(recipients))return send(res,503,{error:'Reminder recipients not configured.'});
   const result={...buildSnapshot(data,recipients),mode:'PRODUCTION'};
   if(JSON.stringify(result).length>45000)return send(res,409,{error:'Snapshot limit exceeded.'});
   return send(res,200,result);
 }catch{return send(res,503,{error:'Snapshot unavailable.'});}
}
async function backup(req,res){
 if(process.env.K_SERVICE!=='academic-cloud-disabled')return send(res,503,{error:'Published runtime required.'});
 if(req.method!=='GET')return send(res,405,{error:'Method not allowed.'});
 const secret=process.env.KGV_BACKUP_TOKEN;
 if(typeof secret!=='string'||!/^[a-f0-9]{64}$/i.test(secret)||!equalSecret(bearer(req),secret))return send(res,401,{error:'Backup not authorised.'});
 try{
   const cfg=(await runtimeRef().get()).data();
   if(!validRuntime(cfg)||cfg.backupEnabled!==true||typeof cfg.backupPublicKey!=='string')return send(res,503,{error:'Backup disabled.'});
   const {buildBackup}=await import('./server/backup.mjs');
   return send(res,200,await buildBackup(db,cfg.backupPublicKey));
 }catch{return send(res,503,{error:'Encrypted backup unavailable.'});}
}
async function linkAccount(req,res,ctx){
 if(ctx.actor.role!=='director')return send(res,403,{error:'Director required.'});
 let raw='';
 try{
   for await(const chunk of req){raw+=chunk;if(raw.length>4096)return send(res,413,{error:'Request too large.'});}
   let p;try{p=JSON.parse(raw);}catch{return send(res,400,{error:'Invalid JSON.'});}
   if(!p||typeof p.employeeId!=='string'||!/^[A-Za-z0-9_-]{1,128}$/.test(p.employeeId))return send(res,400,{error:'Invalid employee ID.'});
   const ref=db.collection('employees').doc(p.employeeId),before=(await ref.get()).data();
   if(!before||before.status!=='Active'||before.accountUid||typeof before.email!=='string')return send(res,409,{error:'Select an active employee without a linked login.'});
   let account;try{account=await auth.getUserByEmail(before.email);}catch{return send(res,409,{error:'Create the employee login in Firebase first.'});}
   if(account.disabled||!account.email||account.email.toLowerCase()!==before.email.toLowerCase()||!account.providerData.some(x=>x.providerId==='password'))return send(res,409,{error:'An enabled email/password account is required.'});
   if(account.email.endsWith('.test')&&!before.email.endsWith('.test'))return send(res,409,{error:'Temporary authentication test account cannot be linked.'});
   const user=db.collection('users').doc(account.uid);
   const linked=await db.runTransaction(async tx=>{
     const [actor,e,u]=await Promise.all([tx.get(db.collection('users').doc(req.kgvVerified.uid)),tx.get(ref),tx.get(user)]);
     if(actor.data()?.role!=='director'||actor.data()?.status!=='Active'||!e.exists||e.data().status!=='Active'||e.data().accountUid||e.data().email!==before.email||u.exists)return false;
     const now=new Date();
     tx.create(user,{name:e.data().name,email:account.email,role:'employee',employeeId:ref.id,status:'Active',accessAfter:now,createdAt:now,createdBy:req.kgvVerified.uid});
     tx.update(ref,{accountUid:account.uid,updatedAt:now,updatedBy:req.kgvVerified.uid});
     tx.create(db.collection('accountAudit').doc(),{action:'link',employeeId:ref.id,accountUid:account.uid,actorUid:req.kgvVerified.uid,at:now});
     return true;
   });
   return linked?send(res,200,{linked:true}):send(res,409,{error:'Account or employee already linked or changed.'});
 }catch{return send(res,503,{error:'Account link unavailable.'});}
}
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.woff2':'font/woff2','.woff':'font/woff','.svg':'image/svg+xml','.png':'image/png','.ico':'image/x-icon','.json':'application/json'};
const lockedHtml='<!doctype html><html lang="en"><meta charset="utf-8"><title>KGV Office | Migration locked</title><h1>KGV Office — migration locked</h1><p>Cloud database operations are disabled. Local synthetic testing is required before activation.</p></html>';
const server=http.createServer(async(req,res)=>{
 res.setHeader('X-Content-Type-Options','nosniff');
 res.setHeader('Referrer-Policy','no-referrer');
 res.setHeader('X-Frame-Options','DENY');
 let url;try{url=new URL(req.url,'http://localhost');}catch{return send(res,400,{error:'Invalid request.'});}
 const route=url.pathname;
 const buildReady=()=>{try{return fs.readFileSync(path.join(dist,'.kgv-target'),'utf8').trim()===mode;}catch{return false;}};
 if(route==='/api/status'&&req.method==='GET')return send(res,200,production?{service:'KGV Office',mode:'cloud-candidate',privateActivationRequired:true}:{service:'KGV Office',mode,cloudDatabaseEnabled:false});
 if(mode==='locked'){
   if(route.startsWith('/api/'))return send(res,503,{error:'Cloud database access is disabled.'});
   if(route==='/'&&['GET','HEAD'].includes(req.method)){res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'});return res.end(req.method==='HEAD'?'':lockedHtml);}
   return send(res,404,{error:'Not found.'});
 }
 if(production&&!buildReady())return send(res,503,{error:'Cloud frontend build not ready.'});
 if(production&&route==='/api/automation/snapshot')return snapshot(req,res);
 if(production&&route==='/api/automation/backup')return backup(req,res);
 if(handlers.has(route)||route==='/api/phase6'||(production&&['/api/network-check','/api/accounts/link'].includes(route))){
   if(production&&req.method!=='POST')return send(res,405,{error:'POST required.'});
   let ctx;
   if(production){ctx=await accessGate(req,res);if(!ctx)return;}
   if(route==='/api/accounts/link')return linkAccount(req,res,ctx);
   if(route==='/api/network-check'){
     if(ctx.actor.role!=='director')return send(res,403,{error:'Director required.'});
     const raw=req.headers['x-forwarded-for'];
     return send(res,200,{observedLastHop:typeof raw==='string'?raw.split(',').at(-1).trim():null,officeMatch:officeAllowed(req.headers,{...ctx.cfg,employeeAccessEnabled:true})});
   }
   req.url=route;
   try{
     const handler=route==='/api/phase6'?(production?makeAttendanceHandler(ctx.cfg.qrSigningKey):localAttendance):handlers.get(route);
     return await handler(req,res);
   }catch{if(!res.headersSent)return send(res,500,{error:'Operation failed.'});res.end();return;}
 }
 if(route.startsWith('/api/'))return send(res,404,{error:'Not found.'});
 if(!['GET','HEAD'].includes(req.method))return send(res,405,{error:'Method not allowed.'});
 if(!buildReady())return send(res,503,{error:'Frontend build not ready.'});
 let pathname;try{pathname=decodeURIComponent(route);}catch{return send(res,400,{error:'Invalid path.'});}
 // Allow only the built entry page and generated static assets, not arbitrary files.
 if(pathname!=='/'&&!pathname.startsWith('/assets/'))return send(res,404,{error:'Not found.'});
 if(pathname.split('/').some(s=>s.startsWith('.'))||pathname.includes('\\')||pathname.includes('\0'))return send(res,404,{error:'Not found.'});
 const file=path.resolve(dist,'.'+(pathname==='/'?'/index.html':pathname));
 if(!file.startsWith(dist+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return send(res,404,{error:'Not found.'});
 if(!fs.realpathSync(file).startsWith(fs.realpathSync(dist)+path.sep))return send(res,404,{error:'Not found.'});
 res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream','Cache-Control':'no-store'});
 if(req.method==='HEAD')return res.end();
 const stream=fs.createReadStream(file);stream.on('error',()=>res.destroy());stream.pipe(res);
});
server.requestTimeout=30000;
server.headersTimeout=15000;
const port=Number(process.env.PORT||(local?'5173':'3000'));
if(!Number.isInteger(port)||port<1||port>65535)throw Error('Invalid PORT.');
server.listen(port,'127.0.0.1',()=>console.log(`KGV Office ${mode}: port ${port}`));
