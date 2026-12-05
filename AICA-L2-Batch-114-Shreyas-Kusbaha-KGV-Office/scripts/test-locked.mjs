import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
const port=5199;
const child=spawn(process.execPath,['server.js'],{env:{...process.env,KGV_MODE:'locked',PORT:String(port)},stdio:['ignore','pipe','pipe']});
try{
 let r;for(let i=0;i<100;i++){try{r=await fetch(`http://127.0.0.1:${port}/api/status`,{signal:AbortSignal.timeout(500)});break;}catch{}await new Promise(r=>setTimeout(r,50));}
 assert(r);assert.deepEqual(await r.json(),{service:'KGV Office',mode:'locked',cloudDatabaseEnabled:false});
 for(const p of ['/api/data','/api/phase5a','/api/phase6','/api/phase7','/api/phase9','/api/firebase-test']){
  const res=await fetch(`http://127.0.0.1:${port}${p}`,{method:'POST',body:'{}'});assert.equal(res.status,503);
 }
 for(const p of ['/server.js','/src/firebase.ts','/.env','/package.json'])assert.equal((await fetch(`http://127.0.0.1:${port}${p}`)).status,404);
 assert((await (await fetch(`http://127.0.0.1:${port}/`)).text()).includes('migration locked'));
 console.log('PASS: Locked mode denies protected APIs and source files; no database connections.');
}finally{child.kill();if(child.exitCode===null&&child.signalCode===null)await once(child,'exit');}
