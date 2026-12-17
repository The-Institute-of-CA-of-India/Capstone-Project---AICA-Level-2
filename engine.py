"""Deterministic audit analytics. All monetary inputs use integer paise internally."""
from __future__ import annotations
import base64, csv, hashlib, io, json, re, statistics
from collections import defaultdict, Counter
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from source_catalog import CATALOG, ALIASES

VERSION = "2.0 Capstone Edition"
MODULES = ["Purchase","Sales","Expense","Other Income","Fixed Assets","Inventory","Receivables","Payables","Payroll","GST","TDS","Journal","Loans","Other"]
RISK = {**{x:"Low" for x in range(1,6)}, **{x:"Medium" for x in range(6,12)}, **{x:"High" for x in range(12,20)}, **{x:"Critical" for x in range(20,26)}}
SCHEMAS = {
 "ledger": {"required":["date","voucher","ledger","module","amount"], "optional":["party","invoice","reference","narration","branch","due_date"]},
 "bank_book": {"required":["date","reference","amount"],"optional":["narration"]},
 "bank_statement": {"required":["date","reference","amount"],"optional":["narration"]},
 "cash": {"required":["date","reference","amount"],"optional":["narration"]},
 "assets": {"required":["asset_id","description","put_to_use","cost","useful_life","residual_value"],"optional":["location","verification_status"]},
 "atr": {"required":["prior_id","observation","agreed_action","owner","original_target","status"],"optional":["revised_target","remarks","risk"]}
}
MONEY_FIELDS={"amount","cost","residual_value"}
DATE_FIELDS={"date","due_date","put_to_use","original_target","revised_target"}
def money(v):
    x=Decimal(str(v).replace(",","").replace("₹","").strip())
    if not x.is_finite(): raise ValueError("Non-finite amount")
    return int((x*100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
def rupees(p): return round(p/100,2)
def normalize(v): return re.sub(r"[^a-z0-9]","",str(v).lower())
def iso(v):
    s=str(v).strip()
    for fmt in ("%Y-%m-%d","%d/%m/%Y","%d-%m-%Y","%Y/%m/%d","%Y-%m-%d %H:%M:%S"):
        try: return datetime.strptime(s,fmt).date().isoformat()
        except ValueError: pass
    raise ValueError("Use YYYY-MM-DD or DD/MM/YYYY")
def score(l,i):
    l,i=int(l),int(i)
    if not 1<=l<=5 or not 1<=i<=5: raise ValueError("Scores must be 1–5")
    return RISK[l*i]

def read_file(raw, name):
    """CSV works with Python alone; XLSX uses optional openpyxl. First sheet only."""
    suffix=Path(name).suffix.lower()
    if len(raw)>20*1024*1024: raise ValueError("Maximum file size is 20 MB")
    if suffix==".csv":
        try: text=raw.decode("utf-8-sig")
        except UnicodeDecodeError: text=raw.decode("cp1252")
        stream=csv.reader(io.StringIO(text,newline=""),strict=True)
    elif suffix==".xlsx":
        try: from openpyxl import load_workbook
        except ImportError as exc: raise ValueError("Excel import needs openpyxl. Use CSV now or run START_AUDIT_AGENT.bat --install-extras.") from exc
        book=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
        try:
            sheet=book.worksheets[0]
            if (sheet.max_column or 0)>100 or (sheet.max_row or 0)>100001: raise ValueError("Excel exceeds 100 columns or 100,000 data rows; trim unused formatting first")
            return _read_records(sheet.values)
        finally: book.close()
    else: raise ValueError("Supported file formats: CSV and XLSX (first worksheet)")
    try: return _read_records(stream)
    except csv.Error as exc: raise ValueError("Invalid CSV: "+str(exc)) from exc

def _read_records(stream):
    stream=iter(stream)
    header=next(stream,None)
    if not header: raise ValueError("Missing header row")
    def stringify(v): return "" if v is None else str(v)
    columns=[stringify(c).strip() for c in header]
    if len(columns)>100: raise ValueError("Maximum 100 columns")
    if not all(columns): raise ValueError("Blank column header: rename or remove blank columns")
    if len(set(columns))!=len(columns): raise ValueError("Duplicate column headers")
    records=[]
    for number,row in enumerate(stream,2):
        if number>100001: raise ValueError("Maximum 100,000 data records per file")
        if not row or all(v is None or str(v).strip()=="" for v in row): continue
        if len(row)!=len(columns): raise ValueError(f"Record {number} has {len(row)} fields; expected {len(columns)}. Correct source before importing.")
        records.append((number,dict(zip(columns,map(stringify,row)))))
    return columns,records
def schema_for(kind, defaults=None, amount_mode="signed"):
    if kind not in CATALOG: raise ValueError("Unknown dataset type")
    spec=CATALOG[kind]
    base=spec["base"]
    required=list(spec["required"] if base=="evidence" else SCHEMAS[base]["required"])
    optional=list(spec["optional"] if base=="evidence" else SCHEMAS[base]["optional"])
    defaults=defaults or {}
    if base=="ledger":
        optional+=["po_number","grn_number","supplier_gstin","customer_gstin","vendor_id","customer_id","item_code","gst_amount_INR","gross_invoice_INR","quantity","unit_rate_INR"]
        if spec["module"]:
            required.remove("module")
            optional.append("module")
        if defaults.get("ledger") or spec["head"]:
            required.remove("ledger"); optional.append("ledger")
    if base in ("ledger","bank_book","bank_statement","cash") and amount_mode!="signed":
        if amount_mode not in ("debit_minus_credit","credit_minus_debit"):
            raise ValueError("Invalid amount convention")
        required.remove("amount"); optional += ["debit","credit"]
    return required,optional

def preview(raw,name,kind,defaults=None,amount_mode="signed"):
    columns,records=read_file(raw,name); required,optional=schema_for(kind,defaults,amount_mode)
    fields=required+optional
    mapping={k:"" for k in fields}; used=set()
    # Exact names always take precedence over aliases.
    for k in fields:
        match=next((c for c in columns if normalize(c)==normalize(k) and c not in used),"")
        if match: mapping[k]=match; used.add(match)
    for k in fields:
        if mapping[k]: continue
        aliases=[normalize(v) for v in ALIASES.get(k,[])]
        for alias in aliases:
            match=next((c for c in columns if normalize(c)==alias and c not in used),"")
            if match: mapping[k]=match; used.add(match); break
    return {"columns":list(columns),"mapping":mapping,"rows":len(records),"preview":[r for _,r in records[:5]],"required":required,"optional":optional}

def import_data(raw,name,kind,mapping,defaults=None,amount_mode="signed",account="Default bank"):
    columns,records=read_file(raw,name); spec=CATALOG.get(kind)
    if spec is None: raise ValueError("Unknown dataset type")
    base=spec["base"]; defaults=defaults or {}
    required,optional=schema_for(kind,defaults,amount_mode); fields=required+optional
    for k in required:
        if not mapping.get(k) or mapping[k] not in columns: raise ValueError(f"Map required field: {k}")
    mapping={k:v for k,v in mapping.items() if k in fields and v}
    for k,v in mapping.items():
        if v not in columns: raise ValueError("Unknown source column: "+str(v))
    cols=list(mapping.values())
    if len(cols)!=len(set(cols)): raise ValueError("Each source column may map to only one field")
    if base in ("ledger","bank_book","bank_statement","cash") and amount_mode!="signed" and not (mapping.get("debit") or mapping.get("credit")):
        raise ValueError("Map at least one debit or credit column")
    if base in ("bank_book","bank_statement"):
        account=str(account).strip()
        if not account or len(account)>100: raise ValueError("Enter the bank account label (maximum 100 characters)")
    digest=hashlib.sha256(raw).hexdigest()
    rows=[]; rejects=[]
    for idx, src in records:
        try:
            row={}
            for f in fields:
                c=mapping.get(f,""); value=str(src.get(c,"")).strip() if c else ""
                if f in required and not value and f!="reference": raise ValueError(f"{f} is blank")
                if base!="evidence":
                    if value and f in MONEY_FIELDS: value=money(value)
                    elif value and f in DATE_FIELDS: value=iso(value)
                    elif value and f=="useful_life":
                        value=float(value)
                        if not 0<value<=100: raise ValueError("Useful life must be >0 and <=100 years")
                row[f]=value
            if base in ("ledger","bank_book","bank_statement","cash") and amount_mode!="signed":
                if not row.get("debit") and not row.get("credit"): raise ValueError("Debit and credit both blank")
                dr=money(row.pop("debit","") or 0); cr=money(row.pop("credit","") or 0)
                row["amount"]=dr-cr if amount_mode=="debit_minus_credit" else cr-dr
            if base=="ledger":
                selected=spec["module"]
                rawmodule=row.get("module") or selected
                canonical=next((m for m in MODULES if normalize(m)==normalize(rawmodule)),None)
                if not canonical: raise ValueError("Unrecognised module: "+str(rawmodule))
                if selected and canonical!=selected: raise ValueError("Module conflicts with selected dataset type")
                row["module"]=canonical
                row["ledger"]=row.get("ledger") or str(defaults.get("ledger") or spec["head"] or "").strip()
                if not row["ledger"]: raise ValueError("Ledger head is blank")
                if not row.get("reference"): row["reference"]=row.get("po_number") or row.get("grn_number") or ""
            if base=="assets" and (row["cost"]<0 or not 0<=row["residual_value"]<=row["cost"]): raise ValueError("Cost/residual values invalid")
            if base=="atr":
                canonical=next((s for s in ["Closed","In Progress","Overdue"] if normalize(s)==normalize(row["status"])),None)
                if not canonical: raise ValueError("Invalid status")
                row["status"]=canonical
                if row.get("revised_target") and row["revised_target"]<row["original_target"]: raise ValueError("Revised target earlier than original")
            row.update({"source":name,"row":idx,"hash":digest,"rid":f"{digest[:16]}:{idx}"})
            if base in ("bank_book","bank_statement"): row["account"]=account
            rows.append(row)
        except (ValueError,InvalidOperation,TypeError,OverflowError) as exc:
            rejects.append({"row":idx,"reason":str(exc)})
    return {"kind":base if base!="evidence" else kind,"category":kind,"name":name,"hash":digest,"rows":rows,"rejected":rejects,"total":len(records),"mapping":mapping,"defaults":defaults,"amount_mode":amount_mode,"account":account if base in ("bank_book","bank_statement") else "","evidence_only":base=="evidence"}
def within(rows, start,end): return [r for r in rows if start<=r["date"]<=end]
def findings_id(rule,rows):
    return hashlib.sha256((rule+"|"+"|".join(sorted(r["rid"] for r in rows))).encode()).hexdigest()[:16]
def finding(rule,module,title,rows,reason,advice,l=3,i=3,exposure=None,criteria="Client-approved internal control criteria; validate applicability"):
    return {"id":findings_id(rule,rows),"ledger_heads":sorted({r["ledger"] for r in rows if r.get("ledger")}),"rule":rule,"module":module,"title":title,"condition":reason,"recommendation":advice,"criteria":criteria,"likelihood":l,"impact":i,"rating":score(l,i),"exposure":exposure,"evidence":[{"file":r["source"],"row":r["row"],"hash":r["hash"],"reference":r.get("voucher") or r.get("reference") or r.get("asset_id") or r.get("invoice") or r.get("po_number") or r.get("grn_number") or r.get("record_id") or r.get("employee_id") or r.get("item_code") or r.get("loan_id") or r.get("challan_reference") or r.get("return_period") or ""} for r in rows],"count":len(rows),"review":"Pending","reviewer":"","review_notes":"","owner":"","action":"","management_response":"","target":"","action_status":"In Progress","closure_evidence":"","closure_approved":False,"active":True}

def ledger_tests(rows, threshold, ml=False):
    out=[]; groups=defaultdict(list); ledgergroups=defaultdict(list)
    for r in rows:
        key=(r["module"],normalize(r.get("party","")),normalize(r.get("invoice","")),r["amount"])
        if key[1] and key[2]: groups[key].append(r)
        ledgergroups[(r["module"],normalize(r["ledger"]))].append(r)
    for key,rs in groups.items():
        if len(rs)>1:
            amt=abs(key[3])*(len(rs)-1)
            out.append(finding("DUP_INVOICE",key[0],"Potential duplicate invoice",rs,"Same module, party, invoice and signed amount. Repeated rows may be valid.", "Check original invoices, reversals, instalments and payment history; correct confirmed duplicates. Add a duplicate invoice control.",4,4,amt))
    for (mod,led),rs in ledgergroups.items():
        big=[r for r in rs if abs(r["amount"])>=threshold]
        for r in big:
            out.append(finding("MATERIAL",mod,"High-value transaction requiring review",[r],f"Absolute amount exceeds or equals configured review threshold of INR {rupees(threshold):,.2f}.","Inspect authorisation, supporting evidence, classification and business purpose.",3,3))
        if mod in {"Purchase","Sales","Expense","Other Income"}:
            for r in rs:
                if not r.get("invoice") and not r.get("reference"):
                    out.append(finding("NO_SUPPORT_REF",mod,"Missing invoice or supporting reference",[r],"No invoice number or supporting reference in the imported record; absence of evidence is not established.","Request and inspect vouchers or supporting documents; update cross-reference.",3,3))
        if len(rs)>=8:
            vals=[abs(r["amount"]) for r in rs]; mid=statistics.median(vals)
            deviations=[abs(v-mid) for v in vals]; mad=statistics.median(deviations)
            if mad>0:
                for r,v in zip(rs,vals):
                    if v>mid and (v-mid)/mad>=6:
                        out.append(finding("ROBUST_OUTLIER",mod,"Unusual ledger amount",[r],"Amount is at least six median absolute deviations above the ledger median.","Investigate the transaction, compare with historical trend and inspect source documentation.",3,3))
        if mod in {"Receivables","Payables"}:
            # Due date tests are run independently; the amount is not presumed outstanding.
            pass
        if mod=="Journal":
            for r in rs:
                if abs(r["amount"])>=threshold//4 and abs(r["amount"])%1000000==0:
                    out.append(finding("ROUND_JOURNAL",mod,"Round-number journal entry",[r],"Material round-number journal entry; not evidence of misstatement.","Inspect posting rationale, approval, supporting calculation and reversal.",3,3))
    if ml and len(rows)>=30: out.extend(ml_tests(rows,ledgergroups))
    return out

def ml_tests(rows,ledgergroups=None):
    out=[]
    if ledgergroups is None:
        ledgergroups=defaultdict(list)
        for r in rows: ledgergroups[(r["module"],normalize(r["ledger"]))].append(r)
    from sklearn.ensemble import IsolationForest
    import numpy as np
    # Amount relative to ledger peers, day of month and module frequency; unsupervised only.
    features=[]
    counts=Counter(r["module"] for r in rows)
    for r in rows:
        peers=ledgergroups[(r["module"],normalize(r["ledger"]))]
        med=max(1,statistics.median(abs(p["amount"]) for p in peers))
        features.append([np.log1p(abs(r["amount"])),np.log1p(abs(r["amount"])/med),int(r["date"][-2:]),counts[r["module"]]/len(rows)])
    model=IsolationForest(n_estimators=100,contamination=0.03,random_state=42,n_jobs=1)
    pred=model.fit_predict(features)
    for r,p in zip(rows,pred):
        if p==-1: out.append(finding("ML_ISOLATION",r["module"],"Machine-learning anomaly",[r],"Isolation Forest identified an unusual combination of amount, peer-relative amount, posting day and module frequency. Statistical signal only.","Review context and evidence before drawing conclusions; document false positives.",2,3))
    return out

def bank_reconcile(book,stmt,tolerance):
    # Unique mutual matches, with exact nonblank reference preferred, then amount/date.
    by_amount=defaultdict(list)
    for s in stmt: by_amount[s["amount"]].append(s)
    options={}
    for b in book:
        cand=[s for s in by_amount[b["amount"]] if abs((date.fromisoformat(s["date"])-date.fromisoformat(b["date"])).days)<=tolerance]
        ref=[s for s in cand if normalize(b["reference"]) and normalize(b["reference"])==normalize(s["reference"])]
        options[b["rid"]]=ref or cand
    reverse=defaultdict(list)
    for rid,ss in options.items():
        for s in ss: reverse[s["rid"]].append(rid)
    pairs=[]; matched_b=set(); matched_s=set()
    for b in book:
        candidates=options[b["rid"]]
        if len(candidates)==1 and len(reverse[candidates[0]["rid"]])==1:
            s=candidates[0]; matched_b.add(b["rid"]); matched_s.add(s["rid"])
            pairs.append({"book_row":b["row"],"statement_row":s["row"],"book_file":b.get("source",""),"statement_file":s.get("source",""),"book_reference":b["reference"],"statement_reference":s["reference"],"book_date":b["date"],"statement_date":s["date"],"amount":rupees(b["amount"]),"basis":"Reference + amount + date" if normalize(b["reference"]) and normalize(b["reference"])==normalize(s["reference"]) else "Unique amount + date (verify)"})
    ub=[r for r in book if r["rid"] not in matched_b]; us=[r for r in stmt if r["rid"] not in matched_s]
    return {"matches":pairs,"unmatched_book":ub,"unmatched_statement":us,"book_movement":sum(r["amount"] for r in book),"statement_movement":sum(r["amount"] for r in stmt),"unmatched_book_movement":sum(r["amount"] for r in ub),"unmatched_statement_movement":sum(r["amount"] for r in us)}

def cash_test(rows, opening, counted, confirmed, verifier, verification_date, end):
    bal=opening; negative=[]
    for r in sorted(rows,key=lambda x:x["date"]):
        bal+=r["amount"]
        if bal<0: negative.append(r)
    findings=[]
    if negative: findings.append(finding("NEG_CASH","Cash","Negative running cash balance",negative,"Cash book running balance falls below zero using supplied opening balance and transaction ordering.","Validate opening balance, transaction order, missing receipts and posting errors.",4,4))
    verified=confirmed and counted is not None and bool(verifier.strip()) and verification_date==end
    diff=counted-bal if verified else None
    if verified and diff!=0:
        findings.append(finding("CASH_DIFF","Cash","Physical cash discrepancy",rows,"User-entered physical count differs from computed cash book closing balance; verify signed count sheet.","Investigate shortage/excess and obtain independently signed cash verification evidence.",4,4,abs(diff)))
    return {"closing":bal,"verified":verified,"difference":diff,"negative_count":len(negative),"findings":findings}

def asset_calc(row,start,end):
    # Illustrative SLM, using actual days of service over actual days in the supplied audit-year span.
    put=date.fromisoformat(row["put_to_use"]); a=date.fromisoformat(start); b=date.fromisoformat(end)
    days=max(0,(b-max(put,a)).days+1)
    annual=Decimal(row["cost"]-row["residual_value"])/Decimal(str(row["useful_life"]))
    # Actual/actual by calendar year for each day segment, capped at depreciable cost.
    def dep(lo,hi):
        total=Decimal(0); cur=lo
        while cur<=hi:
            stop=min(hi,date(cur.year,12,31)); year_days=(date(cur.year+1,1,1)-date(cur.year,1,1)).days
            total+=annual*Decimal((stop-cur).days+1)/Decimal(year_days); cur=stop+timedelta(days=1)
        return total
    prior=min(Decimal(row["cost"]-row["residual_value"]),dep(put,a-timedelta(days=1))) if put<a else Decimal(0)
    current=min(max(Decimal(0),Decimal(row["cost"]-row["residual_value"])-prior),dep(max(a,put),b)) if days else Decimal(0)
    return {"asset_id":row["asset_id"],"description":row["description"],"cost":rupees(row["cost"]),"put_to_use":row["put_to_use"],"days_in_service":days,"period_depreciation":rupees(int(current.quantize(Decimal("1"), rounding=ROUND_HALF_UP))),"estimated_closing_wdv":rupees(int((Decimal(row["cost"])-prior-current).quantize(Decimal("1"), rounding=ROUND_HALF_UP))),"source_row":row["row"],"verification_status":row.get("verification_status","")}

def atr_status(row,asof):
    if row.get("status")=="Closed" and row.get("closure_evidence") and row.get("closure_approved") and row.get("reviewer"): return "Closed"
    target=row.get("revised_target") or row.get("original_target")
    return "Overdue" if target and target<asof else "In Progress"

def run_audit(project):
    start,end=project["start"],project["end"]
    data=project.get("datasets",{})
    def allrows(k): return data.get(k,{}).get("rows",[])
    def period(k): return within(allrows(k),start,end)
    led=period("ledger")
    out=ledger_tests(led,money(project.get("threshold",500000)),False)
    ml_status="Not requested"
    if project.get("ml"):
        if len(led)<30:
            ml_status="Not performed: fewer than 30 ledger rows"
        else:
            try:
                out.extend(ml_tests(led))
                ml_status="Performed"
            except Exception as exc:
                # Only the optional ML stage may fail open; mandatory audit
                # rules still raise normally, and no ML result is certified.
                ml_status="Not performed: machine-learning stage unavailable ("+type(exc).__name__+": "+str(exc)+")"
    banks={}
    b,s=period("bank_book"),period("bank_statement")
    source_accounts={r.get("account","Default bank") for k in ("bank_book","bank_statement") for r in allrows(k)}
    for account in sorted(source_accounts):
        book=[r for r in b if r.get("account","Default bank")==account]
        statement=[r for r in s if r.get("account","Default bank")==account]
        has_book=any(r.get("account","Default bank")==account for r in allrows("bank_book"))
        has_statement=any(r.get("account","Default bank")==account for r in allrows("bank_statement"))
        if not (has_book and has_statement):
            banks[account]={"status":"Not performed: bank book or statement missing"}
            continue
        bank=bank_reconcile(book,statement,int(project.get("tolerance",3)))
        bank["status"]="Reconciled for review"
        for k in ("unmatched_book","unmatched_statement"):
            for r in bank[k]:
                out.append(finding("BANK_"+k,"Bank","Unmatched bank "+("book entry" if k=="unmatched_book" else "statement entry"),[r],f"Account {account}: no unambiguous one-to-one match within the selected date tolerance.","Verify timing differences, missing postings and ambiguous matches; obtain bank statement support.",3,3))
        settings=project.get("bank_accounts",{}).get(account,{})
        bo,so=(project.get("bank_opening_book"),project.get("bank_opening_statement")) if account=="Default bank" else (settings.get("book"),settings.get("statement"))
        bank["opening_book"]=bo; bank["opening_statement"]=so
        if bo is not None and so is not None:
            bank.update({"book_closing":money(bo)+bank["book_movement"],"statement_closing":money(so)+bank["statement_movement"],"unexplained_opening_difference":money(bo)-money(so)})
        banks[account]=bank
    bank=next((v for v in banks.values() if "matches" in v),None)
    cash=None
    if "cash" in data and project.get("cash_opening") is not None:
        cash=cash_test(period("cash"),money(project["cash_opening"]),money(project["cash_count"]) if project.get("cash_count") is not None else None,project.get("cash_confirmed",False),project.get("cash_verifier",""),project.get("cash_date",""),end)
        out+=cash.pop("findings")
    assets=[]
    for r in allrows("assets"):
        assets.append(asset_calc(r,start,end))
        if normalize(r.get("verification_status"))!="verified":
            out.append(finding("ASSET_VERIFY","Fixed Assets","Asset verification evidence pending",[r],"Asset register does not indicate verified physical status.","Obtain signed physical verification results and reconcile to the register.",2,3))
    from specialist import run_specialist
    specialist_findings, specialist_coverage=run_specialist(project)
    out.extend(specialist_findings)
    old={f["id"]:f for f in project.get("findings",[])}
    for f in out:
        if f["id"] in old and all(old[f["id"]].get(k)==f.get(k) for k in ("condition","exposure","criteria","recommendation")):
            for k in ["likelihood","impact","rating","review","reviewer","review_notes","owner","action","management_response","target","action_status","closure_evidence","closure_approved"]:
                if k in old[f["id"]]: f[k]=old[f["id"]][k]
    active={f["id"] for f in out}
    for f in old.values():
        if f["id"] not in active:
            f=dict(f); f["active"]=False; out.append(f)
    project["findings"]=out
    project["result"]={"specialist_coverage":specialist_coverage,"ml_status":ml_status,"ledger_rows":len(led),"ledger_abs_value":sum(abs(r["amount"]) for r in led),"module_counts":dict(Counter(r["module"] for r in led)),"ledger_head_counts": [{"module":m,"head":h,"rows":n} for (m,h),n in sorted(Counter((r["module"],r["ledger"]) for r in led).items())],"bank":bank,"banks":banks,"cash":cash,"assets":assets,"run_at":datetime.now().isoformat(timespec="seconds"),"version":VERSION,"excluded_outside_period":{k:len(allrows(k))-len(period(k)) for k in ["ledger","bank_book","bank_statement","cash"]}}
    project["stale"]=False
    return project
