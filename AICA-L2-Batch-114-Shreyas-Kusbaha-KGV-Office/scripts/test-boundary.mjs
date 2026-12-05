import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {initializeApp,deleteApp} from 'firebase/app';
import {getAuth,connectAuthEmulator,signInWithEmailAndPassword,signOut} from 'firebase/auth';
import {getFirestore,connectFirestoreEmulator,doc,getDocFromServer,setDoc,terminate} from 'firebase/firestore';
import {initializeApp as initAdmin,deleteApp as deleteAdmin} from 'firebase-admin/app';
import {getFirestore as adminFirestore} from 'firebase-admin/firestore';
if(process.env.FIREBASE_AUTH_EMULATOR_HOST!=='127.0.0.1:9099'||process.env.FIRESTORE_EMULATOR_HOST!=='127.0.0.1:8080')throw Error('Local emulators required.');
const projectId='demo-kgv-office';
const app=initializeApp({apiKey:'demo-key',projectId,authDomain:projectId+'.firebaseapp.com',appId:'1:123456789:web:kgv-office-demo'});
const auth=getAuth(app);connectAuthEmulator(auth,'http://127.0.0.1:9099');
const db=getFirestore(app);connectFirestoreEmulator(db,'127.0.0.1',8080);
const admin=initAdmin({projectId});const adb=adminFirestore(admin);
const child=spawn(process.execPath,['server.js'],{env:{...process.env,KGV_MODE:'emulator',PORT:'5180'},stdio:['ignore','inherit','inherit']});
let ready=false,count=0,clientId='',taskId='';
const pass=m=>{count++;console.log('PASS: '+m);};
const login=async(email,password)=>{await signOut(auth);await signInWithEmailAndPassword(auth,email,password);};
const director=()=>login('director@kgv.test','DemoDirector123!');
const employee=()=>login('employee@kgv.test','DemoEmployee123!');
const employee2=()=>login('employee2@kgv.test','DemoEmployee234!');
async function req(path,p,expected=200,token){
 const t=token===undefined?(auth.currentUser?await auth.currentUser.getIdToken():''):token;
 const res=await fetch('http://127.0.0.1:5180'+path,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+t},body:JSON.stringify(p),signal:AbortSignal.timeout(30000)});
 const result=await res.json();assert.equal(res.status,expected,JSON.stringify(result));return result;
}
const data=(p,status=200)=>req('/api/data',p,status);
const phase=(op,data={},status=200)=>req('/api/phase5a',{op,data},status);
try{
 for(let i=0;i<100;i++){try{const r=await fetch('http://127.0.0.1:5180/api/status',{signal:AbortSignal.timeout(1000)});const j=await r.json();if(j.mode==='emulator'){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,100));}
 assert(ready,'Candidate server did not start.');
 await data({op:'profile'},401);pass('Unauthenticated API blocked');
 await req('/api/data',{op:'profile'},401,'invalid-token');pass('Invalid token blocked');
 await director();assert.equal((await data({op:'profile'})).role,'director');pass('Director profile retrieved through backend');
 await assert.rejects(getDocFromServer(doc(db,'users','demo-director')),e=>e.code==='permission-denied');
 await assert.rejects(setDoc(doc(db,'clients','forbidden'),{name:'forbidden'}),e=>e.code==='permission-denied');pass('Direct Firestore reads and writes denied even for directors');
 const fields={name:'Candidate Test Client',tradeName:'',entityType:'LLP',contactPerson:'',email:'',phone:'',services:'Synthetic'};
 clientId=(await data({op:'master/save',kind:'clients',id:null,fields})).id;
 assert((await data({op:'list',kind:'clients',sort:'name'})).docs.some(x=>x.id===clientId));
 await data({op:'master/save',kind:'clients',id:clientId,fields:{...fields,name:'Updated Test Client'}});
 await data({op:'master/status',kind:'clients',id:clientId,status:'Inactive'});
 assert.equal((await adb.collection('clients').doc(clientId).get()).data().status,'Inactive');
 await data({op:'master/status',kind:'clients',id:clientId,status:'Active'});pass('Director create/edit/status via backend');
 await data({op:'master/save',kind:'clients',id:clientId,fields:{...fields,role:'director'}},400);pass('Unapproved fields rejected');
 await data({op:'list',kind:'users'},400);pass('Arbitrary collection blocked');
 const due=new Date(Date.now()+172800000+19800000).toISOString().slice(0,10)+'T17:00';
 taskId=(await phase('task/create',{title:'Candidate Test Task',description:'Synthetic',employeeId:'demo-linked-employee',clientId,priority:'Normal',complexity:'Simple',due})).id;
 await employee();assert.equal((await data({op:'profile'})).role,'employee');
 await data({op:'list',kind:'clients',sort:'name'},403);
 await data({op:'master/status',kind:'clients',id:clientId,status:'Inactive'},403);pass('Employee management access blocked');
 await data({op:'list',kind:'tasks'},403);await data({op:'list',kind:'tasks',field:'assigneeUid',value:'demo-employee-2'},403);
 assert((await data({op:'list',kind:'tasks',field:'assigneeUid',value:'demo-employee'})).docs.some(x=>x.id===taskId));pass('Employee task query restricted to own UID');
 assert((await data({op:'list',kind:'events',parent:taskId,sort:'revision'})).docs.length===1);
 await phase('task/action',{taskId,action:'approve'},403);
 await phase('task/action',{taskId,action:'acknowledge'});
 await phase('task/action',{taskId,action:'start'});
 await phase('task/action',{taskId,action:'submit'});pass('Existing task workflow and employee approval restriction');
 await employee2();await data({op:'list',kind:'events',parent:taskId,sort:'revision'},403);pass('Other employee cannot read task events');
 await director();await phase('task/action',{taskId,action:'approve'});pass('Director can close submitted work');
 const month=new Date(Date.now()+19800000).toISOString().slice(0,7);
 await req('/api/phase6',{op:'overview',data:{month}});await req('/api/phase7',{op:'overview',data:{}});pass('Attendance and compliance endpoints respond');
 const punch=(op,data={},status=200)=>req('/api/phase6',{op,data},status);
 await punch('station',{action:'in'},403);
 await employee();let qr=await punch('station',{action:'in'});if(qr.expiresAt-Date.now()<20000){await new Promise(r=>setTimeout(r,Math.max(0,qr.expiresAt-Date.now()+100)));qr=await punch('station',{action:'in'});}const personal=qr.token;
 await employee2();await punch('punch',{action:'in',token:personal},400);pass('Personal QR cannot be used by another employee');
 await employee();await punch('punch',{action:'out',token:personal},400);const inReceipt=await punch('punch',{action:'in',token:personal});assert.equal(inReceipt.ok,true);assert.equal(inReceipt.action,'in');assert(Number.isFinite(inReceipt.recordedAt));await punch('punch',{action:'in',token:personal},409);pass('Personal check-in and duplicate prevention');
 const checkin=(await punch('overview',{month})).todayRows[0];assert(checkin.checkIn);if(checkin.review==='Required'){await punch('late/request',{date:checkin.date,reason:'Synthetic late arrival'});await employee2();await punch('late/decide',{employeeId:checkin.employeeId,date:checkin.date,approve:true,waive:false,reason:'Not authorised'},403);await director();await punch('late/decide',{employeeId:checkin.employeeId,date:checkin.date,approve:true,waive:false,reason:'Synthetic approval'});await employee();assert.equal((await punch('overview',{month})).todayRows[0].review,'Approved');pass('Late review requested and approved without changing physical attendance');}
 const out=(await punch('station',{action:'out'})).token;const outReceipt=await punch('punch',{action:'out',token:out});assert.equal(outReceipt.ok,true);assert.equal(outReceipt.action,'out');assert(Number.isFinite(outReceipt.recordedAt));assert((await punch('overview',{month})).todayRows[0].checkOut);pass('Personal check-out recorded');
 await director();
 const day=new Date(Date.now()+19800000).toISOString().slice(0,10);
 const report=await req('/api/phase9',{op:'report',start:day,end:day});assert(report.tables.some(x=>x.name==='Task turnaround'));pass('Report engine responds');
 const r=await fetch('http://127.0.0.1:5180/api/phase9',{method:'POST',headers:{Authorization:'Bearer '+await auth.currentUser.getIdToken(),'Content-Type':'application/json'},body:JSON.stringify({op:'xlsx',start:day,end:day}),signal:AbortSignal.timeout(30000)});
 assert.equal(r.status,200);assert.equal(Buffer.from(await r.arrayBuffer()).readUInt32LE(0),0x04034b50);pass('Excel export signature verified');
 await adb.collection('employees').doc('demo-linked-employee').update({status:'Inactive'});await employee();await data({op:'profile'},403);await phase('directory',{},403);pass('Inactive employee rejected by new and existing APIs');
 console.log(`ALL ${count} MIGRATION BOUNDARY CHECKS PASSED`);
}finally{
 await adb.collection('employees').doc('demo-linked-employee').update({status:'Active'}).catch(()=>{});
 if(taskId){const ref=adb.collection('tasks').doc(taskId);for(const x of (await ref.collection('events').get()).docs)await x.ref.delete();await ref.delete();for(const x of (await adb.collection('notifications').where('taskId','==',taskId).get()).docs)await x.ref.delete();}
 if(clientId)await adb.collection('clients').doc(clientId).delete();
 await signOut(auth);await terminate(db);await deleteApp(app);await deleteAdmin(admin);
 child.kill();if(child.exitCode===null&&child.signalCode===null)await once(child,'exit');
}
process.exit(0);
