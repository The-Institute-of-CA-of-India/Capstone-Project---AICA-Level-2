from engine import *
def request(company,kind,lo,hi,detail=True):
 root=E.fromstring('<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>JTAVerify</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES><TDL><TDLMESSAGE><COLLECTION NAME="JTAVerify"><TYPE>'+kind+'</TYPE><NATIVEMETHOD/></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>')
 sv=root.find('.//STATICVARIABLES');tag(sv,'SVCURRENTCOMPANY',company)
 for n,d in [('SVFROMDATE',lo),('SVTODATE',hi)]:E.SubElement(sv,n,TYPE='Date').text=dt.datetime.strptime(d,'%Y%m%d').strftime('%d-%b-%Y')
 methods='MasterID,AlterID,Date,VoucherTypeName,GUID'
 if detail:methods+=',VoucherNumber,IsOptional,IsCancelled,PartyLedgerName,Reference,Narration,AllLedgerEntries.*'
 root.find('.//NATIVEMETHOD').text='Name,GUID,BooksFrom,StartingFrom' if kind=='Company' else methods
 return send(E.tostring(root))
def daybook(company,lo,hi):
 root=E.fromstring('<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>Day Book</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES></DESC></BODY></ENVELOPE>')
 sv=root.find('.//STATICVARIABLES');tag(sv,'SVCURRENTCOMPANY',company)
 for n,d in [('SVFROMDATE',lo),('SVTODATE',hi)]:E.SubElement(sv,n,TYPE='Date').text=dt.datetime.strptime(d,'%Y%m%d').strftime('%d-%b-%Y')
 return send(E.tostring(root))
from collections import Counter
import calendar
def period(mode,anchor,end=''):
 d=dt.datetime.strptime(day(anchor),'%Y%m%d')
 if mode=='Month':return d.strftime('%Y%m01'),d.strftime('%Y%m')+str(calendar.monthrange(d.year,d.month)[1])
 if mode=='Financial year':
  year=d.year-int(d.month<4);return str(year)+'0401',str(year+1)+'0331'
 lo,hi=day(anchor),day(end);check(lo<=hi,'From date exceeds end date');return lo,hi
def valid(x):
 check(x.findtext('./HEADER/STATUS')=='1' and x.find('./BODY/DATA') is not None and x.find('.//LINEERROR') is None,'Incomplete Tally response. Check permissions and company.')
def company_id(co,lo,hi):
 x=request(co,'Company',lo,hi);valid(x)
 matches=[a for a in x.findall('./BODY/DATA/COLLECTION/COMPANY') if a.get('NAME')==co]
 check(len(matches)==1 and matches[0].findtext('GUID'),'Open one matching Tally company and retry.')
 start=matches[0].findtext('BOOKSFROM') or matches[0].findtext('STARTINGFROM')
 check(start and day(start)<=lo,'Selected period starts before the company books. Use Custom dates.')
 return matches[0].findtext('GUID')
def checked_collection(co,lo,hi,detail):
 response=request(co,'Voucher',lo,hi,detail);valid(response)
 coll=response.find('./BODY/DATA/COLLECTION')
 check(coll is not None,'Voucher collection unavailable')
 items=coll.findall('VOUCHER')
 check(len(items)==len(coll),'Unexpected collection content')
 idx={}
 for v in items:
  mid=s(v.findtext('MASTERID'));date=day(v.findtext('DATE'))
  check(mid.isdigit() and int(mid)>0 and mid not in idx and lo<=date<=hi,'Incomplete voucher IDs or dates in '+lo+' to '+hi)
  idx[mid]=(date,s(v.findtext('ALTERID')),s(v.findtext('GUID')),s(v.findtext('VOUCHERTYPENAME')))
 return items,idx
def snapshot(co,lo,hi):
 uid=company_id(co,lo,hi)
 rows,full=checked_collection(co,lo,hi,True)
 first=dt.datetime.strptime(lo,'%Y%m%d').date();end=dt.datetime.strptime(hi,'%Y%m%d').date()
 check(first<=end,'Invalid period')
 combined={}
 while first<=end:
  stop=min(first.replace(day=calendar.monthrange(first.year,first.month)[1]),end)
  if first.strftime('%Y%m%d')==lo and stop==end and stop>first:stop=first+(stop-first)//2
  _,part=checked_collection(co,first.strftime('%Y%m%d'),stop.strftime('%Y%m%d'),False)
  check(not set(part).intersection(combined),'Voucher repeated across periods')
  combined.update(part);first=stop+dt.timedelta(days=1)
 check(combined==full,'The period and monthly voucher lists differ. Refresh before posting.')
 y=daybook(co,lo,hi);valid(y)
 check(y.findtext('./BODY/DESC/STATICVARIABLES/SVCURRENTCOMPANY')==co,'Day Book company mismatch')
 data=y.find('./BODY/DATA');other=data.findall('.//VOUCHER')
 check(other or (not len(data) and not s(data.text)),'Unsupported Day Book format')
 for a in other:
  date=day(a.findtext('DATE'))
  if lo<=date<=hi:
   mid=s(a.findtext('MASTERID'))
   check(mid in full and full[mid][0]==date,'An in-period Day Book entry is absent from the verified collection.')
 check(uid==company_id(co,lo,hi),'Company changed while checking')
 return sorted_snapshot(uid,rows)
def sorted_snapshot(uid,rows):
 return uid,sorted(rows,key=lambda x:int(x.findtext('MASTERID')))
def clean(x):return ' '.join(s(x).casefold().split())
def codes(v):return {clean(i) for i in [v['ref'],v.get('number')] if s(i)}
def amt(v):return sum((money(t[1]) for t in v['lines'] if money(t[1])>0),money(0))
def party(v):
 if v['type']=='Journal':return ' / '.join(sorted(set(clean(x[0]) for x in v['lines'])))
 return clean(v['party'])
def convert(a):
 pick=lambda name:s(a.findtext(name))
 lines=a.findall('ALLLEDGERENTRIES.LIST') or a.findall('LEDGERENTRIES.LIST')
 ledger=[(s(t.findtext('LEDGERNAME')),money(t.findtext('AMOUNT'))) for t in lines]
 return dict(date=pick('DATE'),type=pick('VOUCHERTYPENAME'),ref=pick('REFERENCE') or pick('VOUCHERNUMBER'),number=pick('VOUCHERNUMBER'),party=pick('PARTYLEDGERNAME'),lines=ledger,mid=pick('MASTERID'),alter=pick('ALTERID'),guid=pick('GUID'),note=pick('NARRATION'),cancel=pick('ISCANCELLED')=='Yes',optional=pick('ISOPTIONAL')=='Yes',raw=a)
def linked(src,t):
 return bool(src.get('fp') and (' '+src['fp'][:16]+']') in t['note'] and '[JTA ' in t['note'])
def summarize(x):
 if not x:return ''
 return ' | '.join(f'{z[0]} {abs(money(z[1]))} {"Dr" if money(z[1])<0 else "Cr"}' for z in x['lines'])
def classify(inputs,actual,hist,lo,hi,kind):
 targets=[t for t in actual if clean(t['type'])==clean(kind)]
 past={}
 for h in hist:
  if h['kind']!=kind or h['status']=='Exported':continue
  old=json.loads(h['detail'])
  if not lo<=old['date']<=hi:continue
  past.setdefault(h['fp'],(h,old))
 used=set();results=[]
 for v in inputs:
  prior=past.get(v['fp'])
  if not prior:prior=next(((h,u) for h,u in past.values() if codes(v)&codes(u) and party(v)==party(u)),None)
  h,old=prior or ({},None)
  hits=[];reason=''
  for t in actual:
   same=clean(t['type'])==clean(kind)
   tagmatch=linked(v,t) or (old and linked(old,t))
   idmatch=h.get('master') not in (None,'','0') and h.get('master')==t['mid']
   refmatch=bool(codes(v)&codes(t))
   partymatch=party(v)==party(t)
   if tagmatch or idmatch or (same and ((refmatch and (partymatch or amt(v)==amt(t) or not party(t))) or (partymatch and amt(v)==amt(t) and (v['date']==t['date'] or not codes(t))))):
    hits.append(t)
  t=hits[0] if len(hits)==1 else None
  ambiguous=sum(1 for w in inputs if codes(w)&codes(v) and party(w)==party(v))>1
  if not lo<=v['date']<=hi:status='Outside period'
  elif v.get('problem'):status='Unverified';reason=v['problem']
  elif ambiguous or len(hits)>1:status='Possible duplicate';reason='Several candidates. Check manually.'
  elif t:
   used.add(t['mid']);same=clean(t['type'])==clean(kind)
   verified=linked(v,t) or (old and linked(old,t))
   if not same:status='Possible duplicate';reason='Voucher type changed'
   elif t['cancel']:status='Cancelled'
   elif t['optional'] or not t['lines'] or sum(l[1] for l in t['lines']) or not party(t):status='Unverified';reason='Optional or incomplete voucher'
   elif codes(v)&codes(t) and party(v)==party(t):
    if amt(v)!=amt(t):status='Modified'
    elif verified or (h.get('master')==t['mid'] and h.get('status')=='Posted'):status='Already posted'
    else:status='Existing in Tally';reason='No verified app link. May be manual.'
   elif verified:status='Modified';reason='Reference or party changed. Investigate in Tally.'
   else:status='Possible duplicate';reason='Partial match or reused ID'
  elif h.get('status') in ('Cancelled','Cancellation verified'):status='Cancelled'
  elif h.get('status') in ('Pending','Uncertain'):status='Unverified';reason='Previous request unresolved. Verify manually.'
  elif h:status='Missing in Tally';reason='Previously posted. Absence does not prove deletion.'
  else:status='New'
  if status in ('New','Missing in Tally') and any(not z['cancel'] and (not z['lines'] or not party(z) or not z['ref']) for z in targets):
   status='Unverified';reason='Incomplete matching fields in Tally'
  results.append(dict(v=v,t=t,h=h,old=old,status=status,reason=reason))
 for t in targets:
  if t['mid'] not in used:results.append(dict(v=None,t=t,h={},old=None,status='Tally only',reason='Cancelled' if t['cancel'] else 'No unique Excel match'))
 for r in results:
  if r['v'] and r['t'] and sum(1 for z in results if z['v'] and z['t'] is r['t'])>1:r['status']='Possible duplicate'
 return results
def display(r):
 v=r['v'];t=r['t'];x=v or t;h=r['h'];old=r['old']
 return {'Status':r['status'],'Reference':x['ref'],'Party':x['party'] or party(x),'Excel total':amt(v) if v and not v.get('historical') and not v.get('problem') else '', 'Tally total':amt(t) if t else '', 'Prior app total':amt(old) if old else '', 'Tally ref':t['ref'] if t else '', 'Tally party':t['party'] if t else '', 'Date':x['date'],'Tally date':t['date'] if t else '', 'Master ID':t['mid'] if t else '', 'Previous ID':h.get('master',''),'Reason':r['reason'],'Tally entries':summarize(t),'Excel entries':summarize(v) if v and not v.get('historical') else '','Previous entries':summarize(old)}
def safe_update(v,t):
 check(t and linked(v,t) and t['number'] and t['alter'] and t['guid'] and t['date']==v['date'] and t['type']==v['type'] and clean(t['ref'])==clean(v['ref']) and party(t)==party(v),'Only a uniquely linked, unchanged identity can be updated. Review manually.')
 check(not t['cancel'] and not t['optional'] and not any(x[4] or x[2] for x in v['lines']) and not any(t['raw'].find('.//'+n) is not None for n in ['BILLALLOCATIONS.LIST','INVENTORYALLOCATIONS.LIST','ALLINVENTORYENTRIES.LIST','COSTCENTREALLOCATIONS.LIST','BANKALLOCATIONS.LIST']),'Special allocations require review in Tally.')
 check(Counter((l[0],money(l[1])<0) for l in v['lines'])==Counter((l[0],l[1]<0) for l in t['lines']),'Ledger structure changed. Update manually.')
def update_xml(co,v,t,b):
 safe_update(v,t)
 root=E.fromstring(xml(co,[v],b));node=root.find('.//VOUCHER')
 node.attrib.update(ACTION='Alter',DATE=t['date'],TAGNAME='Voucher Number',TAGVALUE=t['number'])
 tag(node,'MASTERID',t['mid']);tag(node,'VOUCHERNUMBER',t['number'])
 node.find('NARRATION').text=t['note']
 return E.tostring(root)
