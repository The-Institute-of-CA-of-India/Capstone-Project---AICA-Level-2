import assert from 'node:assert/strict';
import {generateKeyPairSync,privateDecrypt,createDecipheriv,constants} from 'node:crypto';
import {gunzipSync} from 'node:zlib';
import {encryptBackup} from '../server/backup.mjs';
const {publicKey,privateKey}=generateKeyPairSync('rsa',{modulusLength:3072});
const pem=publicKey.export({type:'spki',format:'pem'});
const payload={version:1,projectId:'demo-kgv-office',documents:[{path:'tasks/synthetic',data:{title:'Synthetic only',dueAt:{__kgvTimestamp:[1,2]}}}]};
const envelope=encryptBackup(payload,pem);
function decrypt(e){
 const key=privateDecrypt({key:privateKey,padding:constants.RSA_PKCS1_OAEP_PADDING,oaepHash:'sha256'},Buffer.from(e.wrappedKey,'base64'));
 const d=createDecipheriv('aes-256-gcm',key,Buffer.from(e.iv,'base64'));d.setAuthTag(Buffer.from(e.tag,'base64'));
 return JSON.parse(gunzipSync(Buffer.concat([d.update(Buffer.from(e.ciphertext,'base64')),d.final()])).toString());
}
assert.deepEqual(decrypt(envelope),payload);
const altered=Buffer.from(envelope.ciphertext,'base64');altered[0]^=1;
assert.throws(()=>decrypt({...envelope,ciphertext:altered.toString('base64')}));
assert.notEqual(encryptBackup(payload,pem).ciphertext,envelope.ciphertext);
console.log('PASS: encrypted backup round-trip, tamper rejection, fresh encryption.');
