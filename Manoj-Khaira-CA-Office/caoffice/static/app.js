'use strict';
new MutationObserver(()=>{for(const c of document.querySelectorAll('.stack td:not([data-l])')){let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}).observe(document,{childList:true,subtree:true})

{
const $=s=>document.querySelector(s);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const p2=n=>String(n).padStart(2,'0');
const ymd=d=>d.getFullYear()+'-'+p2(d.getMonth()+1)+'-'+p2(d.getDate());
const pd=s=>{const[a,b,c]=String(s).split('-').map(Number);return new Date(a,(b||1)-1,c||1)};
const today=()=>ymd(new Date());
const addDays=(s,n)=>{const d=pd(s);d.setDate(d.getDate()+n);return ymd(d)};
const diff=(a,b)=>Math.round((pd(a)-pd(b))/864e5);
const MN=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const fmtD=s=>{if(!s)return'—';const d=pd(s);return d.getDate()+' '+MN[d.getMonth()]+' '+d.getFullYear()};
const inr=n=>'₹'+Math.round(+n||0).toLocaleString('en-IN');
const uid=()=>Date.now().toString(36)+Math.random().toString(36).slice(2,7);
const sum=a=>a.reduce((x,y)=>x+(+y||0),0);
const fyOf=s=>{const d=pd(s),y=d.getFullYear(),m=d.getMonth()+1;return m>=4?y+'-'+p2((y+1)%100):(y-1)+'-'+p2(y%100)};

const TYPES=['Individual','HUF','Partnership firm','LLP','Private Ltd company','Public Ltd company','Trust / Society'];
const SERV=['Income Tax','GST','TDS','Audit','ROC','Accounting','Payroll'];
const STAT=['To do','Awaiting docs','In progress','Under review','Done'];
const CO=c=>/company/i.test(c.type);
const S={clients:[],tasks:[],invoices:[],staff:[],firm:{}};
const COLS=['clients','tasks','invoices','staff'];
const F={q:'',status:'open',staff:'',cq:'',ct:'',bq:'',bs:'',month:today().slice(0,7)};
let revision=-1,mode='connecting';

/* ---------- storage (Python API) ---------- */
async function api(method,url,body){
  let r;
  try{r=await fetch(url,{method,credentials:'same-origin',headers:{'X-CAOffice':'1',...(body===undefined?{}:{'Content-Type':'application/json'})},body:body===undefined?undefined:typeof body==='string'?body:JSON.stringify(body)})}
  catch(e){setMode('off');throw new Error('Cannot reach the server')}
  if(r.status===401){location.assign('/login');throw new Error('Please sign in')}
  const j=await r.json().catch(()=>({}));
  if(!r.ok)throw new Error(j.error||('Server error '+r.status));
  return j}
async function refresh(){const j=await api('GET','/api/state');for(const k of [...COLS,'firm'])S[k]=j[k];revision=j.revision;setMode('db');render()}
/* run one write, then reload the server's copy; true on success */
async function change(fn,failed){
  let ok=false;try{await fn();ok=true}catch(e){toast(failed+': '+e.message)}
  try{await refresh()}catch(e){if(ok)toast(e.message)}
  return ok}
const rec=(col,id)=>'/api/records/'+col+'/'+encodeURIComponent(id);
const put=(col,o)=>change(()=>api('PUT',rec(col,o.id),o),'Could not save');
const del=(col,id)=>change(()=>api('DELETE',rec(col,id)),'Could not delete');
const putFirm=f=>change(()=>api('PUT','/api/firm',f),'Could not save');
function setMode(m){mode=m;const el=$('#mode');el.className='mode '+(m==='db'?'on':m==='off'?'loc':'');
  el.innerHTML='<s></s>'+(m==='db'?'Saved on the office server · shared with signed-in users':m==='off'?'Server unreachable — changes are not being saved':'Connecting…')}
async function logout(){try{await api('POST','/api/auth/logout')}catch(e){}location.assign('/login')}

/* ---------- helpers ---------- */
const cname=id=>(S.clients.find(c=>c.id===id)||{}).name||'—';
const sname=id=>(S.staff.find(s=>s.id===id)||{}).name||'';
const isDone=t=>t.status==='Done';
const tot=i=>{const f=+i.fee||0;return f+f*(+i.gst||0)/100+(+i.ope||0)};
const bal=i=>Math.max(0,tot(i)-(+i.received||0));
const ist=i=>{if(bal(i)<1)return'Paid';if(+i.received>0)return'Part paid';return diff(today(),i.date)>30?'Overdue':'Unpaid'};
const dueChip=t=>{if(isDone(t))return'<span class="chip ok">Done</span>';const d=diff(t.due,today());
  if(d<0)return`<span class="chip late">${-d} day${d==-1?'':'s'} late</span>`;if(d===0)return'<span class="chip late">Today</span>';
  return`<span class="chip ${d<=7?'soon':''}">in ${d} day${d==1?'':'s'}</span>`};
const staffOpts=()=>[['','Unassigned'],...S.staff.map(s=>[s.id,s.name])];
const clientOpts=()=>[['','— Office / internal —'],...[...S.clients].sort((a,b)=>a.name.localeCompare(b.name)).map(c=>[c.id,c.name])];
let tt;function toast(m){const t=$('#toast');t.textContent=m;t.hidden=false;clearTimeout(tt);tt=setTimeout(()=>t.hidden=true,3200)}

/* ---------- statutory due dates (default dates; extensions not included) ---------- */
function statutory(y,m){
  const L=[],pm=m===1?12:m-1,py=m===1?y-1:y,pl=MN[pm-1]+' '+py,fyPrev='FY '+(y-1)+'-'+p2(y%100);
  const add=(day,title,svc,period,ok)=>L.push({due:y+'-'+p2(m)+'-'+p2(day),title,svc,period,ok:ok||(()=>true)});
  add(m===4?30:7,'TDS/TCS payment','TDS',pl);
  add(11,'GSTR-1','GST',pl);add(20,'GSTR-3B','GST',pl);
  const q={7:['Q1',y+'-06-30'],10:['Q2',y+'-09-30'],1:['Q3',(y-1)+'-12-31'],5:['Q4',y+'-03-31']}[m];
  if(q)add(31,'TDS/TCS returns '+q[0],'TDS',q[0]+' FY '+fyOf(q[1]));
  if([3,6,9,12].includes(m))add(15,'Advance tax instalment','Income Tax','FY '+fyOf(y+'-'+p2(m)+'-01'));
  if(m===5){add(30,'LLP Form 11 (annual return)','ROC',fyPrev,c=>c.type==='LLP')}
  if(m===7)add(31,'Income tax return (non-audit)','Income Tax',fyPrev,c=>['Individual','HUF'].includes(c.type)&&!(c.services||[]).includes('Audit'));
  if(m===9)add(30,'Tax audit report','Audit',fyPrev);
  if(m===10){add(30,'AOC-4 (financial statements)','ROC',fyPrev,CO);add(30,'LLP Form 8 (accounts)','ROC',fyPrev,c=>c.type==='LLP');
    add(31,'Income tax return (audit / company)','Income Tax',fyPrev,c=>!['Individual','HUF'].includes(c.type)||(c.services||[]).includes('Audit'))}
  if(m===11)add(29,'MGT-7 (annual return)','ROC',fyPrev,CO);
  if(m===12)add(31,'GSTR-9 (annual return)','GST',fyPrev);
  return L.sort((a,b)=>a.due.localeCompare(b.due));
}
function planFor(ym){const[y,m]=ym.split('-').map(Number);const out=[];
  for(const s of statutory(y,m))for(const c of S.clients){if(!(c.services||[]).includes(s.svc)||!s.ok(c))continue;
    if(S.tasks.some(t=>t.client===c.id&&t.title===s.title&&t.due===s.due))continue;
    out.push({id:uid(),client:c.id,title:s.title,period:s.period,due:s.due,staff:c.staff||'',status:'To do',priority:'Normal',notes:''})}
  return out}

/* ---------- forms ---------- */
const SPEC={
 clients:[{k:'name',l:'Client name',req:1,w:1},{k:'type',l:'Constitution',t:'select',o:TYPES},{k:'staff',l:'Handled by',t:'select',o:staffOpts},
  {k:'pan',l:'PAN',ph:'ABCDE1234F'},{k:'gstin',l:'GSTIN',ph:'15 characters'},{k:'phone',l:'Phone',t:'tel'},{k:'email',l:'Email',t:'email'},
  {k:'services',l:'Services',t:'checks',o:SERV,w:1},{k:'fee',l:'Annual fee (₹)',t:'number'},{k:'since',l:'Client since',t:'date'},
  {k:'address',l:'Address',t:'area',w:1},{k:'notes',l:'Notes (login IDs go in your password manager, not here)',t:'area',w:1}],
 tasks:[{k:'title',l:'Work',req:1,w:1,list:'wl',ph:'e.g. GSTR-3B, ITR filing, Statutory audit'},{k:'client',l:'Client',t:'select',o:clientOpts},{k:'period',l:'Period',ph:'e.g. Nov 2026 / FY 2025-26'},
  {k:'due',l:'Due date',t:'date',req:1},{k:'staff',l:'Assigned to',t:'select',o:staffOpts},{k:'status',l:'Status',t:'select',o:STAT},{k:'priority',l:'Priority',t:'select',o:['Normal','High']},
  {k:'ack',l:'Acknowledgement / ARN no.'},{k:'doneOn',l:'Completed on',t:'date'},{k:'notes',l:'Notes',t:'area',w:1}],
 invoices:[{k:'no',l:'Invoice no.',req:1},{k:'date',l:'Invoice date',t:'date',req:1},{k:'client',l:'Client',t:'select',o:clientOpts,w:1},
  {k:'desc',l:'Description of services',t:'area',w:1,req:1},{k:'sac',l:'SAC code'},{k:'fee',l:'Professional fee (₹)',t:'number',req:1},
  {k:'gst',l:'GST rate',t:'select',o:[['18','18%'],['0','No GST (unregistered / exempt)']]},{k:'supply',l:'Place of supply',t:'select',o:[['intra','Same state (CGST + SGST)'],['inter','Other state (IGST)']]},
  {k:'ope',l:'Reimbursements, no GST (₹)',t:'number'},{k:'received',l:'Amount received (₹)',t:'number'},{k:'recvDate',l:'Received on',t:'date'},{k:'mode',l:'Payment mode / ref.'}],
 staff:[{k:'name',l:'Name',req:1},{k:'role',l:'Role',t:'select',o:['Partner','Manager','Senior','Article assistant','Accountant','Admin']},{k:'phone',l:'Phone',t:'tel'},{k:'email',l:'Email',t:'email'}],
 firm:[{k:'name',l:'Firm name',w:1},{k:'frn',l:'Firm reg. no. (FRN)'},{k:'gstin',l:'GSTIN'},{k:'pan',l:'PAN'},{k:'phone',l:'Phone'},{k:'email',l:'Email'},{k:'prefix',l:'Invoice prefix',ph:'INV'},
  {k:'address',l:'Address',t:'area',w:1},{k:'bank',l:'Bank details for invoices',t:'area',w:1}]
};
const NAMES={clients:'client',tasks:'work item',invoices:'invoice',staff:'team member'};
function fld(f,v){const id='f_'+f.k,val=v??'';
  if(f.t==='checks')return`<div class="fld w"><span>${esc(f.l)}</span><div class="checks">${f.o.map(o=>`<label class="ck"><input type="checkbox" name="${f.k}" value="${esc(o)}"${(val||[]).includes(o)?' checked':''}>${esc(o)}</label>`).join('')}</div></div>`;
  let i;
  if(f.t==='select'){const o=typeof f.o==='function'?f.o():f.o;i=`<select id="${id}" name="${f.k}">${o.map(x=>{const[a,b]=Array.isArray(x)?x:[x,x];return`<option value="${esc(a)}"${String(a)===String(val)?' selected':''}>${esc(b)}</option>`}).join('')}</select>`}
  else if(f.t==='area')i=`<textarea id="${id}" name="${f.k}" rows="3">${esc(val)}</textarea>`;
  else i=`<input id="${id}" name="${f.k}" type="${f.t||'text'}" value="${esc(val)}"${f.req?' required':''}${f.t==='number'?' step="any" min="0" inputmode="decimal"':''}${f.list?` list="${f.list}"`:''}${f.ph?` placeholder="${esc(f.ph)}"`:''}>`;
  return`<label class="fld${f.w?' w':''}"><span>${esc(f.l)}${f.req?' *':''}</span>${i}</label>`}
function readForm(fm,spec){const o={};for(const f of spec){if(f.t==='checks')o[f.k]=[...fm.querySelectorAll(`[name="${f.k}"]:checked`)].map(x=>x.value);
  else{let v=fm.elements[f.k].value.trim();if(f.t==='number')v=v===''?0:+v;if(f.k==='pan'||f.k==='gstin')v=v.toUpperCase();o[f.k]=v}}return o}
function nextInvNo(date){const fy=fyOf(date||today()),pre=(S.firm.prefix||'INV')+'/'+fy+'/';
  const n=Math.max(0,...S.invoices.filter(i=>String(i.no).startsWith(pre)).map(i=>parseInt(String(i.no).slice(pre.length))||0));return pre+String(n+1).padStart(3,'0')}
function defaults(col,extra){const t=today();return Object.assign({
  clients:{type:'Individual',services:[]},tasks:{status:'To do',priority:'Normal',due:t},staff:{role:'Senior'},
  invoices:{date:t,no:nextInvNo(t),gst:'18',supply:'intra',sac:'9982'}}[col]||{},extra||{})}

function modal(title,inner){$('#ov').innerHTML=`<div class="sheet" role="dialog" aria-modal="true" aria-labelledby="mt"><header><h2 id="mt">${esc(title)}</h2><button class="x" data-act="close" aria-label="Close">×</button></header>${inner}</div>`;
  $('#ov').hidden=false;const f=$('#ov input,#ov select,#ov textarea');if(f&&matchMedia('(min-width:700px)').matches)f.focus()}
function closeModal(){$('#ov').hidden=true;$('#ov').innerHTML=''}
function edit(col,id,extra){const ex=id&&S[col].find(x=>x.id===id);const o=ex?{...ex}:defaults(col,extra);
  let rel='';
  if(col==='clients'&&ex){const ts=S.tasks.filter(t=>t.client===id&&!isDone(t)).sort((a,b)=>a.due.localeCompare(b.due)),iv=S.invoices.filter(i=>i.client===id);
    rel=`<div class="rel"><h3>Open work (${ts.length})</h3>${ts.length?ts.map(t=>`<div class="row small" style="padding:4px 0"><span>${esc(t.title)} <span class="mut">${esc(t.period||'')}</span></span>${dueChip(t)}</div>`).join(''):'<p class="mut small">Nothing open.</p>'}
    <h3>Fees</h3><p class="small">Billed ${inr(sum(iv.map(tot)))} · Outstanding <b>${inr(sum(iv.map(bal)))}</b></p>
    <div class="acts"><button type="button" class="btn sm" data-act="add" data-col="tasks" data-client="${esc(id)}">Add work</button><button type="button" class="btn sm" data-act="add" data-col="invoices" data-client="${esc(id)}">Raise invoice</button></div></div>`}
  modal((ex?'Edit ':'New ')+NAMES[col],`<form id="mf" data-col="${col}" data-id="${esc(ex?id:'')}"><div class="fbody">${SPEC[col].map(f=>fld(f,o[f.k])).join('')}</div>
   <datalist id="wl">${['GSTR-1','GSTR-3B','GSTR-9','TDS/TCS payment','TDS/TCS returns','Advance tax instalment','Income tax return','Tax audit report','Statutory audit','Books of accounts','AOC-4','MGT-7','Notice reply','Assessment hearing','Net worth certificate','15CA/15CB'].map(x=>`<option value="${x}">`).join('')}</datalist>
   ${rel}<div class="ffoot"><div>${ex?`<button type="button" class="btn dan" data-act="del" data-col="${col}" data-id="${esc(id)}">Delete</button>`:''}</div>
   <div class="acts"><button type="button" class="btn" data-act="close">Cancel</button><button class="btn pri">Save</button></div></div></form>`)}

/* ---------- invoice document ---------- */
function words(n){n=Math.floor(n);if(!n)return'Zero';const a=['','One','Two','Three','Four','Five','Six','Seven','Eight','Nine','Ten','Eleven','Twelve','Thirteen','Fourteen','Fifteen','Sixteen','Seventeen','Eighteen','Nineteen'],b=['','','Twenty','Thirty','Forty','Fifty','Sixty','Seventy','Eighty','Ninety'];
  const two=x=>x<20?a[x]:b[Math.floor(x/10)]+(x%10?' '+a[x%10]:''),three=x=>(x>=100?a[Math.floor(x/100)]+' Hundred'+(x%100?' ':''):'')+(x%100?two(x%100):'');
  let s='';const cr=Math.floor(n/1e7);n%=1e7;const l=Math.floor(n/1e5);n%=1e5;const t=Math.floor(n/1e3);n%=1e3;
  if(cr)s+=words(cr)+' Crore ';if(l)s+=two(l)+' Lakh ';if(t)s+=two(t)+' Thousand ';if(n)s+=three(n);return s.trim()}
const INVCSS=`.inv{font:14px/1.5 Manrope,Arial,sans-serif;color:#101418;background:#fff;padding:28px;max-width:800px;margin:auto}.inv h1{font-size:24px;margin:0}.inv .top{display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap;border-bottom:3px solid #101418;padding-bottom:14px;margin-bottom:16px}.inv .r{text-align:right}.inv table{width:100%;border-collapse:collapse;margin:14px 0}.inv th,.inv td{border:1px solid #cfd5dc;padding:8px;text-align:left;vertical-align:top}.inv td.n,.inv th.n{text-align:right;white-space:nowrap}.inv .g{color:#5b6673;font-size:12.5px}.inv .tot td{font-weight:800;background:#ffd84a}.inv pre{font:inherit;white-space:pre-wrap;margin:0}`;
function invDoc(i){const f=S.firm,c=S.clients.find(x=>x.id===i.client)||{},fee=+i.fee||0,g=+i.gst||0,tax=fee*g/100,half=tax/2,T=tot(i);
  const r=(l,v,cl='')=>`<tr class="${cl}"><td colspan="2" class="n">${l}</td><td class="n">${inr(v).replace('₹','₹ ')}</td></tr>`;
  return`<div class="inv"><div class="top"><div><h1>${esc(f.name||'M A & Company')}</h1><div class="g">Chartered Accountants${f.frn?' · FRN '+esc(f.frn):''}</div><pre class="g">${esc(f.address||'')}</pre><div class="g">${f.gstin?'GSTIN '+esc(f.gstin)+' · ':''}${f.pan?'PAN '+esc(f.pan):''}</div><div class="g">${esc([f.phone,f.email].filter(Boolean).join(' · '))}</div></div>
  <div class="r"><h1>${g?'Tax invoice':'Invoice'}</h1><div>No. <b>${esc(i.no)}</b></div><div>Date ${fmtD(i.date)}</div></div></div>
  <div class="g">Bill to</div><b>${esc(c.name||'—')}</b><pre>${esc(c.address||'')}</pre><div class="g">${c.gstin?'GSTIN '+esc(c.gstin)+' · ':''}${c.pan?'PAN '+esc(c.pan):''}</div>
  <table><tr><th>Description</th><th>SAC</th><th class="n">Amount</th></tr><tr><td><pre>${esc(i.desc)}</pre></td><td>${esc(i.sac||'')}</td><td class="n">${inr(fee).replace('₹','₹ ')}</td></tr>
  ${g?(i.supply==='inter'?r('IGST @ '+g+'%',tax):r('CGST @ '+g/2+'%',half)+r('SGST @ '+g/2+'%',half)):''}${+i.ope?r('Reimbursement of expenses',+i.ope):''}${r('Total',T,'tot')}${+i.received?r('Received',+i.received)+r('Balance due',bal(i)):''}</table>
  <div>Amount in words: <b>Rupees ${words(T)} only</b></div>${f.bank?`<p class="g" style="margin-top:14px">Bank details</p><pre>${esc(f.bank)}</pre>`:''}
  <p style="margin-top:40px" class="r">For ${esc(f.name||'M A & Company')}<br><br><br>Partner</p></div>`}
function viewInv(id){const i=S.invoices.find(x=>x.id===id);if(!i)return;
  modal('Invoice '+i.no,`<style>${INVCSS}</style><div style="padding:12px;overflow-x:auto">${invDoc(i)}</div><div class="ffoot"><button class="btn" data-act="edit" data-col="invoices" data-id="${esc(id)}">Edit / record payment</button>
  <button class="btn pri" data-act="dlinv" data-id="${esc(id)}">Download invoice</button></div><p class="mut small" style="padding:0 22px 16px">Downloads as a web page; open it and use your browser's Print → Save as PDF.</p>`)}
const download=url=>{const a=document.createElement('a');a.href=url;a.download='';document.body.appendChild(a);a.click();a.remove()};

/* ---------- views ---------- */
function taskRows(list,compact){
  if(!list.length)return'<div class="empty">Nothing here.</div>';
  return`<table class="stack"><thead><tr><th>Due</th><th>Client</th><th>Work</th>${compact?'':'<th>Period</th>'}<th>Assigned</th><th>Status</th></tr></thead><tbody>${list.map(t=>`<tr class="click" data-act="edit" data-col="tasks" data-id="${esc(t.id)}">
   <td><span class="nw">${fmtD(t.due)}</span><br>${dueChip(t)}</td><td><b>${esc(cname(t.client))}</b></td><td>${esc(t.title)}${t.priority==='High'?' <span class="chip red">High</span>':''}${compact&&t.period?`<br><span class="small mut">${esc(t.period)}</span>`:''}</td>${compact?'':`<td>${esc(t.period||'')}</td>`}<td>${esc(sname(t.staff))||'<span class="mut">—</span>'}</td>
   <td><select class="st" data-status="${esc(t.id)}" aria-label="Status">${STAT.map(s=>`<option${s===t.status?' selected':''}>${s}</option>`).join('')}</select></td></tr>`).join('')}</tbody></table>`}

function vDash(){const t=today(),open=S.tasks.filter(x=>!isDone(x)),over=open.filter(x=>x.due<t),wk=open.filter(x=>x.due>=t&&x.due<=addDays(t,7));
  const outst=sum(S.invoices.map(bal)),[y,m]=t.split('-').map(Number);
  const welcome=!S.clients.length?`<div class="welcome"><h2>Set up your office</h2><ol><li>Add your firm details and team under <a href="#team">Team &amp; firm</a>.</li><li>Add clients and tick the services you handle for each.</li><li>Use <b>Plan a month</b> to create all GST, TDS, income-tax and ROC work due that month in one go.</li></ol>
    <div class="acts"><button class="btn pri" data-act="add" data-col="clients">Add first client</button><button class="btn" data-act="sample">Try with sample data</button></div></div>`:'';
  const load=[...S.staff.map(s=>({n:s.name,id:s.id})),{n:'Unassigned',id:''}].map(s=>({...s,c:open.filter(x=>(x.staff||'')===s.id).length,o:over.filter(x=>(x.staff||'')===s.id).length})).filter(s=>s.c||s.id);
  const mx=Math.max(1,...load.map(s=>s.c));
  return`<div class="head"><div><h1>${esc(S.firm.name||'M A & Company')}</h1><p class="mut" style="margin:6px 0 0">${pd(t).toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long',year:'numeric'})}</p></div>
   <div class="acts"><button class="btn pri" data-act="add" data-col="tasks">Add work</button><button class="btn" data-act="plan">Plan a month</button></div></div>${welcome}
   <div class="kpis"><div class="kpi ${over.length?'hot':''}"><b>${over.length}</b><span>Overdue work</span></div><div class="kpi"><b>${wk.length}</b><span>Due in next 7 days</span></div>
   <div class="kpi"><b>${open.length}</b><span>Open work items</span></div><div class="kpi"><b>${inr(outst)}</b><span>Fees outstanding</span></div></div>
   <div class="grid2"><div><section class="sec"><h2>Due next <small>overdue first</small></h2>${taskRows(open.sort((a,b)=>a.due.localeCompare(b.due)).slice(0,12),true)}
     ${open.length>12?`<p><a href="#work">See all ${open.length} open items</a></p>`:''}</section></div>
   <div><section class="sec"><h2>Team workload</h2>${load.length?load.map(s=>`<div class="load"><div class="row"><b>${esc(s.n)}</b><span class="small">${s.c} open${s.o?` · <span style="color:var(--red)">${s.o} overdue</span>`:''}</span></div><div class="bar"><i style="width:${s.c/mx*100}%"></i></div></div>`).join(''):'<div class="empty">Add your team to see workload.</div>'}</section>
   <section class="sec"><h2>Statutory dates <small>${MN[m-1]} ${y}</small></h2>${statutory(y,m).map(s=>`<div class="row load"><span><b>${esc(s.title)}</b><br><span class="small mut">${esc(s.period)} · ${esc(s.svc)}</span></span><span class="chip${s.due<t?'':' soon'}">${fmtD(s.due)}</span></div>`).join('')}
   <p class="small mut">Default dates under the current rules; check for government extensions and edit dates as needed.</p></section></div></div>`}

function vWork(){const t=today();let L=S.tasks.filter(x=>F.status==='all'||(F.status==='open'&&!isDone(x))||(F.status==='done'&&isDone(x))||(F.status==='over'&&!isDone(x)&&x.due<t)||x.status===F.status);
  if(F.staff)L=L.filter(x=>(x.staff||'')===(F.staff==='_'?'':F.staff));
  if(F.q){const q=F.q.toLowerCase();L=L.filter(x=>(x.title+' '+cname(x.client)+' '+(x.period||'')+' '+(x.notes||'')).toLowerCase().includes(q))}
  L.sort((a,b)=>F.status==='done'?b.due.localeCompare(a.due):a.due.localeCompare(b.due));
  return`<div class="head"><div><h1>Work register</h1><p class="mut" style="margin:6px 0 0">${L.length} item${L.length==1?'':'s'} shown</p></div><div class="acts"><button class="btn pri" data-act="add" data-col="tasks">Add work</button><button class="btn" data-act="plan">Plan a month</button><button class="btn" data-act="csv" data-col="tasks">Export CSV</button></div></div>
   <div class="tools"><input type="search" id="wq" placeholder="Search client, work, period…" value="${esc(F.q)}" aria-label="Search work">
   <select id="wst" aria-label="Status filter">${[['open','All open'],['over','Overdue'],...STAT.slice(0,4).map(s=>[s,s]),['done','Done'],['all','Everything']].map(([a,b])=>`<option value="${a}"${F.status===a?' selected':''}>${b}</option>`).join('')}</select>
   <select id="wsf" aria-label="Staff filter"><option value="">Everyone</option>${S.staff.map(s=>`<option value="${esc(s.id)}"${F.staff===s.id?' selected':''}>${esc(s.name)}</option>`).join('')}<option value="_"${F.staff==='_'?' selected':''}>Unassigned</option></select></div>${taskRows(L)}`}

function vCal(){const[y,m]=F.month.split('-').map(Number),pre=F.month+'-';const by={};
  for(const t of S.tasks.filter(x=>x.due&&x.due.startsWith(pre)))(by[t.due]=by[t.due]||{t:[],s:[]}).t.push(t);
  for(const s of statutory(y,m))(by[s.due]=by[s.due]||{t:[],s:[]}).s.push(s);
  const days=Object.keys(by).sort();
  return`<div class="head"><div><h1>${new Date(y,m-1,1).toLocaleDateString('en-IN',{month:'long',year:'numeric'})}</h1><p class="mut" style="margin:6px 0 0">Client work and statutory due dates</p></div>
   <div class="acts"><button class="btn" data-act="mon" data-d="-1" aria-label="Previous month">‹ Prev</button><input type="month" id="cm" class="btn" value="${F.month}" aria-label="Month"><button class="btn" data-act="mon" data-d="1" aria-label="Next month">Next ›</button><button class="btn pri" data-act="plan">Plan this month</button></div></div>
   ${days.length?`<div class="agenda">${days.map(d=>{const x=by[d],dt=pd(d);return`<div class="d"><b>${dt.getDate()}</b><span>${dt.toLocaleDateString('en-IN',{weekday:'short'})}</span></div><div class="it">
    ${x.s.map(s=>{const n=S.tasks.filter(t=>t.title===s.title&&t.due===s.due),o=n.filter(t=>!isDone(t)).length;return`<div class="row"><span><b>${esc(s.title)}</b> <span class="mut small">${esc(s.period)}</span></span><span class="small mut">${n.length?`${n.length-o}/${n.length} clients done`:'statutory date'}</span></div>`}).join('')}
    ${x.t.filter(t=>!x.s.some(s=>s.title===t.title)).map(t=>`<div class="row"><a href="#" data-act="edit" data-col="tasks" data-id="${esc(t.id)}">${esc(cname(t.client))} — ${esc(t.title)}</a>${dueChip(t)}</div>`).join('')}</div>`}).join('')}</div>`:'<div class="empty">Nothing due this month.</div>'}`}

function vClients(){let L=[...S.clients];if(F.ct)L=L.filter(c=>c.type===F.ct);
  if(F.cq){const q=F.cq.toLowerCase();L=L.filter(c=>[c.name,c.pan,c.gstin,c.phone,c.email].join(' ').toLowerCase().includes(q))}
  L.sort((a,b)=>a.name.localeCompare(b.name));
  return`<div class="head"><div><h1>Clients</h1><p class="mut" style="margin:6px 0 0">${S.clients.length} on the register</p></div><div class="acts"><button class="btn pri" data-act="add" data-col="clients">Add client</button><button class="btn" data-act="csv" data-col="clients">Export CSV</button></div></div>
   <div class="tools"><input type="search" id="cq" placeholder="Search name, PAN, GSTIN, phone…" value="${esc(F.cq)}" aria-label="Search clients"><select id="ct" aria-label="Constitution"><option value="">All types</option>${TYPES.map(t=>`<option${F.ct===t?' selected':''}>${t}</option>`).join('')}</select></div>
   ${L.length?`<table class="stack"><thead><tr><th>Client</th><th>PAN</th><th>GSTIN</th><th>Services</th><th>Handled by</th><th class="num">Open work</th><th class="num">Outstanding</th></tr></thead><tbody>${L.map(c=>{const o=S.tasks.filter(t=>t.client===c.id&&!isDone(t)),ov=o.filter(t=>t.due<today()).length,b=sum(S.invoices.filter(i=>i.client===c.id).map(bal));
   return`<tr class="click" data-act="edit" data-col="clients" data-id="${esc(c.id)}"><td><b>${esc(c.name)}</b><br><span class="small mut">${esc(c.type)}${c.phone?' · '+esc(c.phone):''}</span></td><td class="nw">${esc(c.pan||'')}</td><td class="nw">${esc(c.gstin||'')}</td>
   <td>${(c.services||[]).map(s=>`<span class="chip">${esc(s)}</span>`).join('')}</td><td>${esc(sname(c.staff))}</td><td class="num">${o.length}${ov?` <span class="chip late">${ov} late</span>`:''}</td><td class="num">${b?inr(b):'—'}</td></tr>`}).join('')}</tbody></table>`:`<div class="empty">${S.clients.length?'No clients match.':'No clients yet. Add your first one.'}</div>`}`}

function vBill(){const fy=fyOf(today()),fyI=S.invoices.filter(i=>fyOf(i.date)===fy);let L=[...S.invoices];
  if(F.bs)L=L.filter(i=>ist(i)===F.bs);if(F.bq){const q=F.bq.toLowerCase();L=L.filter(i=>(i.no+' '+cname(i.client)+' '+i.desc).toLowerCase().includes(q))}
  L.sort((a,b)=>b.date.localeCompare(a.date)||String(b.no).localeCompare(String(a.no)));const od=S.invoices.filter(i=>ist(i)==='Overdue');
  const cls={Paid:'ok','Part paid':'soon',Overdue:'late',Unpaid:''};
  return`<div class="head"><div><h1>Billing</h1><p class="mut" style="margin:6px 0 0">FY ${fy}</p></div><div class="acts"><button class="btn pri" data-act="add" data-col="invoices">Raise invoice</button><button class="btn" data-act="csv" data-col="invoices">Export CSV</button></div></div>
   <div class="kpis"><div class="kpi"><b>${inr(sum(fyI.map(tot)))}</b><span>Billed this FY</span></div><div class="kpi"><b>${inr(sum(fyI.map(i=>+i.received||0)))}</b><span>Received this FY</span></div>
   <div class="kpi"><b>${inr(sum(S.invoices.map(bal)))}</b><span>Outstanding (all years)</span></div><div class="kpi ${od.length?'hot':''}"><b>${od.length}</b><span>Unpaid over 30 days</span></div></div>
   <div class="tools"><input type="search" id="bq" placeholder="Search invoice no., client…" value="${esc(F.bq)}" aria-label="Search invoices"><select id="bs" aria-label="Payment status"><option value="">All invoices</option>${['Unpaid','Overdue','Part paid','Paid'].map(s=>`<option${F.bs===s?' selected':''}>${s}</option>`).join('')}</select></div>
   ${L.length?`<table class="stack"><thead><tr><th>Invoice</th><th>Date</th><th>Client</th><th class="num">Total</th><th class="num">Balance</th><th>Status</th><th></th></tr></thead><tbody>${L.map(i=>`<tr><td class="nw"><b>${esc(i.no)}</b></td><td class="nw">${fmtD(i.date)}</td><td>${esc(cname(i.client))}</td><td class="num">${inr(tot(i))}</td><td class="num">${bal(i)?inr(bal(i)):'—'}</td>
   <td><span class="chip ${cls[ist(i)]}">${ist(i)}</span></td><td class="nw"><button class="btn sm" data-act="inv" data-id="${esc(i.id)}">View</button> <button class="btn sm" data-act="edit" data-col="invoices" data-id="${esc(i.id)}">Edit</button></td></tr>`).join('')}</tbody></table>`:'<div class="empty">No invoices yet.</div>'}`}

function vTeam(){const f=S.firm,hasS=[...S.clients,...S.tasks,...S.invoices,...S.staff].some(x=>x.sample);
  return`<div class="head"><div><h1>Team &amp; firm</h1></div><div class="acts"><button class="btn pri" data-act="add" data-col="staff">Add team member</button></div></div>
   <div class="grid2"><section class="sec"><h2>Team <small>${S.staff.length}</small></h2>${S.staff.length?`<table class="stack"><thead><tr><th>Name</th><th>Role</th><th>Contact</th><th class="num">Open work</th></tr></thead><tbody>${S.staff.map(s=>`<tr class="click" data-act="edit" data-col="staff" data-id="${esc(s.id)}"><td><b>${esc(s.name)}</b></td><td>${esc(s.role)}</td><td class="small">${esc([s.phone,s.email].filter(Boolean).join(' · '))}</td><td class="num">${S.tasks.filter(t=>t.staff===s.id&&!isDone(t)).length}</td></tr>`).join('')}</tbody></table>`:'<div class="empty">No team members yet.</div>'}
   <h2 style="margin:30px 0 12px">Backup &amp; data</h2><div class="acts"><button class="btn" data-act="backup">Download full backup</button><button class="btn" data-act="import">Restore from backup</button>${hasS?'<button class="btn dan" data-act="unsample">Remove sample data</button>':''}</div>
   <p class="small mut">Data is stored on the office server. Everyone who can sign in can see and change it. Download a backup regularly.</p>
   <h2 style="margin:30px 0 12px">Account</h2><div class="acts"><button class="btn" data-act="logout">Sign out</button></div></section>
   <section class="sec"><h2>Firm details <small>printed on invoices</small></h2><form id="firmf"><div class="fbody" style="padding:0">${SPEC.firm.map(x=>fld(x,f[x.k])).join('')}</div><p><button class="btn pri">Save firm details</button></p></form></section></div>`}

const VIEWS={dashboard:vDash,work:vWork,calendar:vCal,clients:vClients,billing:vBill,team:vTeam};
function route(){const h=location.hash.slice(1);return VIEWS[h]?h:'dashboard'}
function render(){const r=route(),ae=document.activeElement,fid=ae&&ae.id&&$('#view').contains(ae)?ae.id:null,ss=fid&&ae.selectionStart;
  $('#view').innerHTML=VIEWS[r]();document.querySelectorAll('#nav a').forEach(a=>a.getAttribute('href')==='#'+r?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'));
  const ov=S.tasks.filter(x=>!isDone(x)&&x.due<today()).length,b=$('#ovb');b.hidden=!ov;b.textContent=ov;$('#firmName').textContent=S.firm.name||'M A & Company';
  if(fid){const el=document.getElementById(fid);if(el){el.focus();try{if(ss!=null)el.setSelectionRange(ss,ss)}catch(e){}}}}

/* ---------- planner ---------- */
function plan(ym){ym=ym||F.month;const P=planFor(ym),[y,m]=ym.split('-').map(Number),st=statutory(y,m);
  modal('Plan a month',`<div class="fbody"><label class="fld"><span>Month the work falls due</span><input type="month" id="pm" value="${ym}"></label><div class="fld"><span>Will create</span><b style="font-size:28px">${P.length} work item${P.length==1?'':'s'}</b></div>
   <div class="fld w"><span>Based on each client's ticked services</span>${st.map(s=>{const n=P.filter(p=>p.title===s.title).length;return`<div class="row small" style="padding:4px 0;border-bottom:1px solid var(--line)"><span><b>${esc(s.title)}</b> · ${esc(s.period)} · due ${fmtD(s.due)}</span><span class="mut">${n} client${n==1?'':'s'}</span></div>`}).join('')}
   <p class="small mut">Existing items with the same client, work and due date are skipped. Each item goes to the client's handling staff member. Dates are statutory defaults — edit them if an extension is notified.</p></div></div>
   <div class="ffoot"><span></span><div class="acts"><button class="btn" data-act="close">Cancel</button><button class="btn pri" data-act="doplan" data-ym="${ym}"${P.length?'':' disabled'}>Create ${P.length} items</button></div></div>`)}

/* ---------- sample data ---------- */
async function sample(){if(await change(()=>api('POST','/api/sample'),'Could not add sample data'))toast('Sample data added — remove it any time from Team & firm')}

/* ---------- events ---------- */
let armed=null;
document.addEventListener('click',e=>{const b=e.target.closest('[data-act]');if(!b)return;if(e.target.closest('select.st'))return;const a=b.dataset.act,ds=b.dataset;
  if(b.tagName==='A'||a==='close'||a==='del')e.preventDefault();
  if(a==='close')closeModal();
  else if(a==='add')edit(ds.col,null,ds.client?{client:ds.client,staff:(S.clients.find(c=>c.id===ds.client)||{}).staff||''}:null);
  else if(a==='edit')edit(ds.col,ds.id);
  else if(a==='del'){if(armed!==b){armed=b;b.classList.add('arm');b.textContent='Tap again to delete';return}closeModal();del(ds.col,ds.id).then(ok=>ok&&toast('Deleted'))}
  else if(a==='plan')plan();
  else if(a==='doplan'){closeModal();F.month=ds.ym;let n=0;change(async()=>{n=(await api('POST','/api/plan',{month:ds.ym})).created},'Could not plan the month').then(ok=>ok&&toast(n+' work items created'))}
  else if(a==='mon'){const[y,m]=F.month.split('-').map(Number),d=new Date(y,m-1+(+ds.d),1);F.month=d.getFullYear()+'-'+p2(d.getMonth()+1);render()}
  else if(a==='inv')viewInv(ds.id);
  else if(a==='dlinv')download('/api/invoices/'+encodeURIComponent(ds.id)+'/download');
  else if(a==='sample')sample();
  else if(a==='unsample'){if(armed!==b){armed=b;b.classList.add('arm');b.textContent='Tap again to remove';return}change(()=>api('DELETE','/api/sample'),'Could not remove sample data').then(ok=>ok&&toast('Sample data removed'))}
  else if(a==='csv')download('/api/export/'+ds.col+'.csv');
  else if(a==='backup')download('/api/backup');
  else if(a==='logout')logout();
  else if(a==='import')$('#imp').click();
  armed=a==='del'||a==='unsample'?armed:null});
$('#ov').addEventListener('click',e=>{if(e.target.id==='ov')closeModal()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('#ov').hidden)closeModal()});
document.addEventListener('submit',async e=>{e.preventDefault();const fm=e.target;
  if(fm.id==='firmf'){if(await putFirm(readForm(fm,SPEC.firm)))toast('Firm details saved');return}
  if(fm.id!=='mf')return;const col=fm.dataset.col,id=fm.dataset.id,o=readForm(fm,SPEC[col]);
  const miss=SPEC[col].find(f=>f.req&&!o[f.k]);if(miss){toast(miss.l+' is required');fm.elements[miss.k].focus();return}
  if(col==='invoices'&&S.invoices.some(i=>i.no===o.no&&i.id!==id)){toast('That invoice number is already used');return}
  const old=id?S[col].find(x=>x.id===id):null;const data={...(old||{}),...o,id:id||uid()};
  if(col==='tasks'&&data.status==='Done'&&!data.doneOn)data.doneOn=today();
  const btn=fm.querySelector('.btn.pri');if(btn.disabled)return;btn.disabled=true;
  if(await put(col,data)){closeModal();toast('Saved')}else btn.disabled=false});
document.addEventListener('input',e=>{const id=e.target.id,v=e.target.value;
  if(id==='wq'){F.q=v;render()}else if(id==='cq'){F.cq=v;render()}else if(id==='bq'){F.bq=v;render()}});
document.addEventListener('change',e=>{const t=e.target,id=t.id;
  if(t.dataset.status){const k=S.tasks.find(x=>x.id===t.dataset.status);if(k){const r={...k,status:t.value};if(t.value==='Done'&&!r.doneOn)r.doneOn=today();put('tasks',r).then(ok=>ok&&toast(r.title+' → '+t.value))}}
  else if(id==='wst'){F.status=t.value;render()}else if(id==='wsf'){F.staff=t.value;render()}else if(id==='ct'){F.ct=t.value;render()}else if(id==='bs'){F.bs=t.value;render()}
  else if(id==='cm'&&t.value){F.month=t.value;render()}else if(id==='pm'&&t.value)plan(t.value);
  else if(id==='f_date'&&$('#mf')?.dataset.col==='invoices'&&!$('#mf').dataset.id)$('#f_no').value=nextInvNo(t.value);
  else if(id==='imp'&&t.files[0]){const file=t.files[0];t.value='';file.text().then(async text=>{
    try{JSON.parse(text)}catch(err){toast('That file is not a valid backup');return}
    let r;if(await change(async()=>{r=await api('POST','/api/restore',text)},'Could not restore'))
      toast('Restored '+r.restored+' records'+(r.skipped.length?' · '+r.skipped.length+' skipped':''))})}});
addEventListener('hashchange',()=>{closeModal();render();scrollTo(0,0)});

/* ---------- start ---------- */
render();
refresh().catch(e=>{setMode('off');toast(e.message)});
/* pick up other people's changes, without disturbing someone who is typing */
async function poll(){
  if(document.hidden||!$('#ov').hidden||document.activeElement?.closest('#firmf,select'))return;
  try{const j=await api('GET','/api/revision');if(j.revision!==revision)await refresh();else if(mode!=='db')setMode('db')}catch(e){}}
setInterval(poll,10000);
addEventListener('focus',poll);
}
