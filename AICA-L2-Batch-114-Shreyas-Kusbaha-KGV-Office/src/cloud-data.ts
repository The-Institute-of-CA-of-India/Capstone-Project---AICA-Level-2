import { Timestamp } from "firebase/firestore";
import { auth } from "./firebase";
export { Timestamp };
type Ref = { kind:string; parent?:string; field?:string; value?:string; sort?:string; id?:string };
type Row = { id:string; data:Record<string,unknown> };
type Snapshot = { docs:{id:string;data:()=>Record<string,unknown>}[] };
async function api<T>(p:Record<string,unknown>):Promise<T>{
 const user=auth.currentUser;
 if(!user)throw new Error("Sign in first.");
 const token=await user.getIdToken();
 const response=await fetch("/api/data",{method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:JSON.stringify(p)});
 const data=await response.json();
 if(!response.ok)throw new Error(data.error||"Data operation failed.");
 if(auth.currentUser?.uid!==user.uid)throw new Error("Session changed.");
 return data as T;
}
function revive(v:unknown):unknown{
 if(Array.isArray(v))return v.map(revive);
 if(v&&typeof v==="object"){
  const o=v as Record<string,unknown>;
  const t=o.__kgvTimestamp;
  if(Object.keys(o).length===1&&Array.isArray(t)&&t.length===2&&typeof t[0]==="number"&&typeof t[1]==="number")return new Timestamp(t[0],t[1]);
  return Object.fromEntries(Object.entries(o).map(([k,x])=>[k,revive(x)]));
 }
 return v;
}
export function collection(_context:unknown,...parts:string[]):Ref{
 if(parts.length===1)return {kind:parts[0]};
 if(parts.length===3&&parts[0]==="tasks"&&parts[2]==="events")return {kind:"events",parent:parts[1]};
 throw new Error("Unsupported register.");
}
export function doc(_context:unknown,kind:string,id:string):Ref{return {kind,id};}
export function where(field:string,operator:string,value:string):Partial<Ref>{
 if(operator!=="==")throw new Error("Unsupported filter.");
 return {field,value};
}
export function orderBy(sort:string):Partial<Ref>{return {sort};}
export function query(ref:Ref,...constraints:Partial<Ref>[]):Ref{return Object.assign({},ref,...constraints);}
export async function getDocFromServer(ref:Ref){
 if(ref.kind!=="users"||ref.id!==auth.currentUser?.uid)throw new Error("Profile access denied.");
 const data=await api<{name:string;role:"director"|"employee"}>({op:"profile"});
 return {exists:()=>true,data:()=>data};
}
export function onSnapshot(ref:Ref,success:(s:Snapshot)=>void,error:(e:Error)=>void){
 const uid=auth.currentUser?.uid;
 let live=true,busy=false,again=false;
 async function load(){
  if(!live||!uid||auth.currentUser?.uid!==uid)return;
  if(busy){again=true;return;}
  busy=true;
  try{
   const value=await api<{docs:Row[]}>({op:"list",...ref});
   if(live&&auth.currentUser?.uid===uid)success({docs:value.docs.map(d=>({id:d.id,data:()=>revive(d.data) as Record<string,unknown>}))});
  }catch(e){if(live)error(e instanceof Error?e:new Error("Register unavailable."));}
  finally{busy=false;if(again&&live){again=false;void load();}}
 }
 const visible=()=>{if(!document.hidden)void load();};
 void load();
 const timer=window.setInterval(visible,120000);
 window.addEventListener("focus",visible);
 window.addEventListener("kgv-data-refresh",visible);
 return ()=>{live=false;window.clearInterval(timer);window.removeEventListener("focus",visible);window.removeEventListener("kgv-data-refresh",visible);};
}
export async function saveMaster(kind:string,id:string|null,fields:Record<string,string>){
 await api({op:"master/save",kind,id,fields});window.dispatchEvent(new Event("kgv-data-refresh"));
}
export async function changeMasterStatus(kind:string,id:string,status:string){
 await api({op:"master/status",kind,id,status});window.dispatchEvent(new Event("kgv-data-refresh"));
}
