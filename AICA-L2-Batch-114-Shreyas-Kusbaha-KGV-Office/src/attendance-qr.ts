export type PunchAction = 'in' | 'out';
export type AttendanceQR = {token:string;action:PunchAction};
const marker = '#kgv-attendance=';
const tokenPattern = /^KGV7\.(in|out)\.\d{1,14}\.[A-Za-z0-9_-]{43}\.[A-Za-z0-9_-]{43}$/;
export function parseToken(token:string):AttendanceQR|null {
 const m=tokenPattern.exec(token.trim());
 return m ? {token:token.trim(),action:m[1] as PunchAction}:null;
}
export function attendanceUrl(origin:string,token:string):string {
 if(!parseToken(token))throw Error('Invalid attendance token.');
 return new URL('/'+marker+encodeURIComponent(token),origin).href;
}
export function parseAttendanceQR(raw:string,origin:string):AttendanceQR|null {
 const token=parseToken(raw);if(token)return token;
 try{
  const url=new URL(raw);
  if(url.origin!==origin||url.username||url.password||url.pathname!=='/'||url.search||!url.hash.startsWith(marker))return null;
  return parseToken(decodeURIComponent(url.hash.slice(marker.length)));
 }catch{return null;}
}
export function attendanceLinkPresent(hash:string):boolean{return hash.startsWith(marker);}
