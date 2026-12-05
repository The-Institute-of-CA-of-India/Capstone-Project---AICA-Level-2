import {randomBytes,createCipheriv,publicEncrypt,constants,createPublicKey} from 'node:crypto';
import {gzipSync} from 'node:zlib';
// Explicit business-data collection list; excludes runtime secrets and Firebase Auth credentials.
export const backupCollections=['users','employees','clients','tasks','informationRequests','transferRequests','notifications','attendanceDays','leaveRequests','attendanceCorrections','officeHolidays','attendancePolicies','attendanceAudit','complianceTypes','complianceObligations','accountAudit'];
function serial(v){
 if(v===null||typeof v==='string'||typeof v==='boolean'||(typeof v==='number'&&Number.isFinite(v)))return v;
 if(v&&typeof v.toMillis==='function'&&Number.isInteger(v.seconds)&&Number.isInteger(v.nanoseconds))return {__kgvTimestamp:[v.seconds,v.nanoseconds]};
 if(v instanceof Date)return {__kgvTimestamp:[Math.floor(v.getTime()/1000),(v.getTime()%1000)*1000000]};
 if(Array.isArray(v))return v.map(serial);
 if(v&&Object.getPrototypeOf(v)===Object.prototype)return Object.fromEntries(Object.entries(v).map(([k,x])=>[k,serial(x)]));
 throw Error('Unsupported backup field type.');
}
export function encryptBackup(payload,pem){
 const publicKey=createPublicKey(pem);
 if(publicKey.asymmetricKeyType!=='rsa'||publicKey.asymmetricKeyDetails.modulusLength<3072)throw Error('RSA public key of at least 3072 bits required.');
 const plain=Buffer.from(JSON.stringify(payload));
 if(plain.length>8*1024*1024)throw Error('Backup size limit exceeded.');
 const key=randomBytes(32),iv=randomBytes(12),cipher=createCipheriv('aes-256-gcm',key,iv);
 const ciphertext=Buffer.concat([cipher.update(gzipSync(plain)),cipher.final()]);
 const wrapped=publicEncrypt({key:publicKey,padding:constants.RSA_PKCS1_OAEP_PADDING,oaepHash:'sha256'},key);
 return {format:'KGV-BACKUP-1',algorithm:'RSA-OAEP-SHA256+AES-256-GCM+GZIP',wrappedKey:wrapped.toString('base64'),iv:iv.toString('base64'),tag:cipher.getAuthTag().toString('base64'),ciphertext:ciphertext.toString('base64')};
}
export async function buildBackup(db,pem){
 const docs=await db.runTransaction(async tx=>{
  const snaps=await Promise.all(backupCollections.map(n=>tx.get(db.collection(n).limit(5001))));
  if(snaps.some(s=>s.size>5000))throw Error('Backup collection limit exceeded.');
  const rows=snaps.flatMap((s,i)=>s.docs.map(d=>({path:backupCollections[i]+'/'+d.id,data:serial(d.data())})));
  if(rows.length>5000)throw Error('Backup document limit exceeded.');
  const tasks=snaps[backupCollections.indexOf('tasks')].docs;
  if(tasks.length>1000)throw Error('Backup task limit exceeded.');
  const events=await Promise.all(tasks.map(t=>tx.get(t.ref.collection('events').limit(5001))));
  if(events.some(s=>s.size>5000)||rows.length+events.reduce((n,s)=>n+s.size,0)>5000)throw Error('Backup event limit exceeded.');
  return rows.concat(events.flatMap((s,i)=>s.docs.map(d=>({path:'tasks/'+tasks[i].id+'/events/'+d.id,data:serial(d.data())}))));
 },{readOnly:true});
 return encryptBackup({version:1,projectId:'kgv-office',generatedAt:new Date().toISOString(),documents:docs},pem);
}
