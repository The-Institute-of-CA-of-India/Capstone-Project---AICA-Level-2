import assert from 'node:assert/strict';
import {randomBytes} from 'node:crypto';
import {makePersonalQr,validPersonalQr} from '../server/punctuality.mjs';
import {attendanceUrl,parseAttendanceQR,attendanceLinkPresent} from '../src/attendance-qr.ts';
const origin='https://example.run.app',key=randomBytes(32),now=3000000000123;
let checks=0;const check=(actual,expected)=>{assert.deepEqual(actual,expected);checks++;};
for(const action of ['in','out']){
 const {token,expiresAt}=makePersonalQr(key,'employee-a',action,now);
 const url=attendanceUrl(origin,token),parsed=parseAttendanceQR(url,origin);
 check(parsed,{token,action});check(parseAttendanceQR(token,origin),parsed);
 check(new URL(url).pathname,'/');check(new URL(url).search,'');check(attendanceLinkPresent(new URL(url).hash),true);
 check(validPersonalQr(key,'employee-a',action,now,parsed.token),true);
 check(validPersonalQr(key,'employee-b',action,now,parsed.token),false);
 check(validPersonalQr(key,'employee-a',action==='in'?'out':'in',now,parsed.token),false);
 check(validPersonalQr(key,'employee-a',action,expiresAt,parsed.token),false);
 check(parseAttendanceQR(url.replace(origin,'https://wrong.example'),origin),null);
 check(parseAttendanceQR(url.replace('/#','/bad#'),origin),null);
 check(parseAttendanceQR(url.replace('/#','/?leak=1#'),origin),null);
 check(parseAttendanceQR(url.replace('#kgv-attendance=','#kgv-attendance=%ZZ'),origin),null);
 check(parseAttendanceQR(url.replace('https://','https://name@'),origin),null);
 const tampered=token.slice(0,-1)+(token.endsWith('A')?'B':'A');
 check(validPersonalQr(key,'employee-a',action,now,parseAttendanceQR(tampered,origin).token),false);
}
check(parseAttendanceQR('random notes',origin),null);check(attendanceLinkPresent('#other'),false);
assert.throws(()=>attendanceUrl(origin,'invalid'));checks++;
console.log(`PASS: ${checks} QR link format, parsing, binding and expiry assertions.`);
