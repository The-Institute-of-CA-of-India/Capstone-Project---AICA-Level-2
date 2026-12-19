import {test} from 'node:test';
import assert from 'node:assert/strict';
import {once} from 'node:events';
import {spawn} from 'node:child_process';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import net from 'node:net';
import {fileURLToPath} from 'node:url';
import {scryptSync} from 'node:crypto';
import {configuration,listenerConfiguration,createApp} from '../server.js';
const salt='a'.repeat(32),password='render-test-only-password';
const settings={NODE_ENV:'production',RENDER:'true',RENDER_EXTERNAL_URL:'https://majlis-test.onrender.com',APP_ORIGIN:'https://majlis-test.onrender.com',APP_PASSWORD_HASH:`scrypt:${salt}:${scryptSync(password,salt,64).toString('hex')}`,SESSION_SECRET:'render-test-only-secret-'.repeat(3)};
test('Render production requires explicit HTTPS origin, security values and matching external URL',()=>{
 assert.equal(configuration(settings).production,true);
 for(const patch of [{APP_ORIGIN:''},{APP_ORIGIN:'http://majlis-test.onrender.com'},{APP_ORIGIN:'https://other.onrender.com'},{APP_ORIGIN:settings.APP_ORIGIN+'/'},{APP_PASSWORD_HASH:''},{SESSION_SECRET:''},{NODE_ENV:'development'}])assert.throws(()=>configuration({...settings,...patch}));
 assert.equal(configuration({...settings,OPENAI_API_KEY:''}).apiKey,''); // free demo remains permitted
});
test('listener uses assigned Render port/host and preserves Windows loopback defaults',()=>{
 assert.deepEqual(listenerConfiguration({}),{host:'127.0.0.1',port:3000});assert.deepEqual(listenerConfiguration({HOST:'0.0.0.0',PORT:'10437'}),{host:'0.0.0.0',port:10437});
 for(const PORT of ['0','-1','abc','3000.5','65536'])assert.throws(()=>listenerConfiguration({PORT}),/PORT/);
});
test('proxy HTTP transport retains Secure cookies; forwarded headers cannot rewrite the trusted origin',async t=>{
 let providerCalls=0;const config=configuration({...settings,OPENAI_API_KEY:'server-render-test-only'}),app=createApp(config,{fetchImpl:async(url,options)=>{providerCalls++;assert.equal(url,'https://api.openai.com/v1/realtime/translations/client_secrets');assert.equal(options.headers.Authorization,'Bearer server-render-test-only');return new Response(JSON.stringify({value:'temporary-render-test-value',expires_at:Math.floor(Date.now()/1000)+60}));}});app.listen(0,'127.0.0.1');await once(app,'listening');t.after(()=>{app.closeAllConnections();app.close();});const base=`http://127.0.0.1:${app.address().port}`;
 const health=await fetch(base+'/healthz',{headers:{'x-forwarded-host':'evil.example','x-forwarded-proto':'http'}});assert.deepEqual(await health.json(),{ok:true});assert.equal(health.headers.get('set-cookie'),null);
 const login=await fetch(base+'/api/login',{method:'POST',headers:{origin:config.origin,'content-type':'application/json','x-forwarded-host':'evil.example','x-forwarded-proto':'http'},body:JSON.stringify({password})});assert.equal(login.status,200);assert.match(login.headers.get('set-cookie'),/HttpOnly; SameSite=Strict.*Secure/);assert.ok(login.headers.get('strict-transport-security'));const cookie=login.headers.get('set-cookie').split(';')[0];
 const rejected=await fetch(base+'/api/translation/session',{method:'POST',headers:{cookie,origin:'https://evil.example','x-forwarded-host':'majlis-test.onrender.com','x-forwarded-proto':'https','content-type':'application/json'},body:JSON.stringify({authorised:true,enhancement:'far_field'})});assert.equal(rejected.status,403);assert.equal(providerCalls,0);
 const minted=await fetch(base+'/api/translation/session',{method:'POST',headers:{cookie,origin:config.origin,'content-type':'application/json'},body:JSON.stringify({authorised:true,enhancement:'far_field'})});assert.equal(minted.status,200);assert.equal(minted.headers.get('cache-control'),'no-store');const result=await minted.json();assert.deepEqual(Object.keys(result).sort(),['client_secret','expires_at']);assert.ok(!JSON.stringify(result).includes('server-render-test-only'));assert.equal(providerCalls,1);
});
test('actual production entrypoint binds Render assigned port and fails closed without secrets',async t=>{
 const cwd=await mkdtemp(join(tmpdir(),'majlis-render-test-'));t.after(()=>rm(cwd,{recursive:true,force:true}));
 const probe=net.createServer();probe.listen(0,'127.0.0.1');await once(probe,'listening');const port=probe.address().port;await new Promise(r=>probe.close(r));
 const script=fileURLToPath(new URL('../server.js',import.meta.url));
 const child=spawn(process.execPath,[script],{cwd,env:{PATH:process.env.PATH,...settings,HOST:'0.0.0.0',PORT:String(port)},stdio:['ignore','pipe','pipe']});t.after(()=>{if(child.exitCode===null)child.kill('SIGTERM');});let output='';child.stdout.on('data',data=>output+=data);child.stderr.on('data',data=>output+=data);
 for(let i=0;i<100&&!output.includes('listening');i++)await new Promise(r=>setTimeout(r,30));assert.match(output,/listening/);assert.deepEqual(await(await fetch(`http://127.0.0.1:${port}/healthz`)).json(),{ok:true});const exit=once(child,'exit');child.kill('SIGTERM');await exit;
 const invalid=spawn(process.execPath,[script],{cwd,env:{PATH:process.env.PATH,NODE_ENV:'production',HOST:'0.0.0.0',PORT:String(port)},stdio:['ignore','pipe','pipe']});let error='';invalid.stderr.on('data',data=>error+=data);const [code]=await once(invalid,'exit');assert.equal(code,1);assert.match(error,/APP_ORIGIN/);
});
