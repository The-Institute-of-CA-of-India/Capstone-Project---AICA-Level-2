import {isIP,BlockList} from 'node:net';
// Academic edition: refuse cloud deployment even if deployment variables are supplied.
export const mode=process.env.KGV_MODE||'locked';
if(process.env.K_SERVICE||!['locked','emulator'].includes(mode))throw Error('Academic edition supports local emulators only.');
export const production=false;
export const projectId='demo-kgv-office';
export function environmentAllowed(){
 if(production)return !process.env.FIREBASE_AUTH_EMULATOR_HOST&&!process.env.FIRESTORE_EMULATOR_HOST&&!process.env.GOOGLE_APPLICATION_CREDENTIALS;
 return mode==='emulator'&&!process.env.K_SERVICE&&process.env.FIREBASE_AUTH_EMULATOR_HOST==='127.0.0.1:9099'&&process.env.FIRESTORE_EMULATOR_HOST==='127.0.0.1:8080';
}
export async function verifiedUser(req,auth){
 if(production){
  if(!req.kgvVerified?.uid)throw Error('Cloud access gate required.');
  return req.kgvVerified;
 }
 const token=req.headers.authorization?.match(/^Bearer ([^\s]+)$/)?.[1];
 if(!token||token.length>8192)throw Error('Invalid token.');
 return auth.verifyIdToken(token,true);
}
// Only enable after testing the actual direct run.app endpoint from both networks.
// Never use the first XFF value or walk left through untrusted header entries.
export function officeAllowed(headers,cfg){
 const host=typeof headers.host==='string'?headers.host.toLowerCase():'';
 const approved=typeof cfg.directHost==='string'?cfg.directHost.toLowerCase():'';
 if(cfg.employeeAccessEnabled!==true||!approved.endsWith('.run.app')||host!==approved)return false;
 const xff=headers['x-forwarded-for'];
 if(typeof xff!=='string'||xff.length>1024)return false;
 const ip=xff.split(',').at(-1).trim();
 if(!isIP(ip)||!Array.isArray(cfg.officeIps))return false;
 if(ip.includes('%'))return false;
 const list=new BlockList();
 for(const item of cfg.officeIps){if(typeof item!=='string')continue;const a=item.trim(),v=isIP(a);if(v&&!a.includes('%'))list.addAddress(a,v===6?'ipv6':'ipv4');}
 // Optional verified router LAN /64 only. Never infer prefix from a device IP.
 if(Array.isArray(cfg.officeIpv6Prefixes))for(const item of cfg.officeIpv6Prefixes){
  if(typeof item!=='string')continue;const m=item.trim().match(/^([0-9a-f:]+)\/64$/i);if(!m||isIP(m[1])!==6||! /^[23]/.test(m[1]))continue;
  const [left,right='']=m[1].split('::');const l=left?left.split(':'):[],r=right?right.split(':'):[];const expanded=m[1].includes('::')?[...l,...Array(8-l.length-r.length).fill('0'),...r]:l;
  if(expanded.length!==8||expanded.slice(4).some(x=>parseInt(x,16)!==0))continue;
  list.addSubnet(m[1],64,'ipv6');
 }
 return list.check(ip,isIP(ip)===6?'ipv6':'ipv4');
}
export function validRuntime(cfg){
 return cfg?.enabled===true&&typeof cfg.qrSigningKey==='string'&&/^[a-f0-9]{64}$/i.test(cfg.qrSigningKey);
}
