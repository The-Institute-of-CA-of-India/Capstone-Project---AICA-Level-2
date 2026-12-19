import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,writeFile,readFile,lstat,symlink,rm,readdir} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {replaceApiKey,saveApiKey} from '../scripts/configure-api-key.js';
const key='sk-test-fixture-not-a-real-key';
test('key update preserves existing password, secret, model, comments and CRLF settings',()=>{
 const original='# private settings\r\nAPP_PASSWORD_HASH=unchanged\r\nSESSION_SECRET=unchanged\r\nOPENAI_API_KEY=\r\nOPENAI_REALTIME_MODEL=gpt-realtime\r\nPORT=4321\r\n';
 assert.equal(replaceApiKey(original,key),original.replace('OPENAI_API_KEY=\r','OPENAI_API_KEY='+key+'\r'));
 assert.equal(replaceApiKey(original,''),original);
 assert.equal(replaceApiKey('PORT=3000',key),'PORT=3000\nOPENAI_API_KEY='+key+'\n');
});
test('does not confuse multiline setting content or comments with API key assignments',()=>{
 const original='# OPENAI_API_KEY=not-assignment\nOTHER="first\nOPENAI_API_KEY=part-of-other-setting\nlast"\nOPENAI_API_KEY=\n';
 assert.equal(replaceApiKey(original,key),original.slice(0,-1)+key+'\n');
 assert.throws(()=>replaceApiKey('OTHER="unfinished',key));
});
test('rejects duplicate key assignments, injection and multiline keys without rewriting settings',()=>{
 assert.throws(()=>replaceApiKey('OPENAI_API_KEY=one\nexport OPENAI_API_KEY=two',key),/Multiple/);
 assert.throws(()=>replaceApiKey('OPENAI_API_KEY="multiline\nsecret"',key),/multiple lines/);
 assert.throws(()=>replaceApiKey('OPENAI_API_KEY=',key+'\nHOST=0.0.0.0'));
});
test('writes only the local key, preserves file permissions and cleans up temporary state',async t=>{
 const folder=await mkdtemp(join(tmpdir(),'majlis-config-'));t.after(()=>rm(folder,{recursive:true,force:true}));
 const file=join(folder,'.env'),contents='APP_PASSWORD_HASH=keep\nSESSION_SECRET=keep\nPORT=3456\nOPENAI_API_KEY=\n';
 await writeFile(file,contents,{mode:0o600});assert.equal(await saveApiKey(file,key),true);
 assert.equal(await readFile(file,'utf8'),replaceApiKey(contents,key));
 if(process.platform!=='win32')assert.equal((await lstat(file)).mode & 0o777,0o600);
 assert.deepEqual(await readdir(folder),['.env']);assert.equal(await saveApiKey(file,''),false);
});
test('refuses missing configuration, symlinks and competing update locks',async t=>{
 const folder=await mkdtemp(join(tmpdir(),'majlis-config-'));t.after(()=>rm(folder,{recursive:true,force:true}));
 const file=join(folder,'.env');await assert.rejects(saveApiKey(file,key));
 await writeFile(file,'OPENAI_API_KEY=\n');await writeFile(file+'.majlis.lock','');
 await assert.rejects(saveApiKey(file,key),{code:'EEXIST'});assert.equal(await readFile(file,'utf8'),'OPENAI_API_KEY=\n');await rm(file+'.majlis.lock');
 if(process.platform!=='win32'){const link=join(folder,'linked-env');await symlink(file,link);await assert.rejects(saveApiKey(link,key),/regular/);assert.equal(await readFile(file,'utf8'),'OPENAI_API_KEY=\n');}
});
