// Offline only. Decrypts an encrypted backup to a NEW private JSON file; never writes Firestore.
import fs from 'node:fs';
import {privateDecrypt,createDecipheriv,constants} from 'node:crypto';
import {gunzipSync} from 'node:zlib';
const [input,keyPath,out]=process.argv.slice(2);
if(!input||!keyPath||!out)throw Error('Usage: node scripts/decrypt-backup.mjs encrypted.json private.pem new-output.json');
const e=JSON.parse(fs.readFileSync(input,'utf8'));
if(e.format!=='KGV-BACKUP-1'||e.algorithm!=='RSA-OAEP-SHA256+AES-256-GCM+GZIP')throw Error('Unsupported backup.');
const key=privateDecrypt({key:fs.readFileSync(keyPath),padding:constants.RSA_PKCS1_OAEP_PADDING,oaepHash:'sha256'},Buffer.from(e.wrappedKey,'base64'));
const d=createDecipheriv('aes-256-gcm',key,Buffer.from(e.iv,'base64'));d.setAuthTag(Buffer.from(e.tag,'base64'));
const plain=gunzipSync(Buffer.concat([d.update(Buffer.from(e.ciphertext,'base64')),d.final()]),{maxOutputLength:8*1024*1024});
const payload=JSON.parse(plain.toString());
if(payload.version!==1||payload.projectId!=='kgv-office'||!Array.isArray(payload.documents))throw Error('Invalid backup contents.');
fs.writeFileSync(out,plain,{flag:'wx',mode:0o600});
console.log('Backup authenticated and decrypted. Documents:',payload.documents.length);
