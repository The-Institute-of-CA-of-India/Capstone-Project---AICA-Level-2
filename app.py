"""Local-first capstone application. Run python app.py."""
import base64, csv, json, os, re, secrets, sqlite3, threading, uuid, webbrowser
from datetime import date, datetime
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from engine import SCHEMAS, MODULES, preview, import_data, run_audit, iso, score, money, atr_status
from source_catalog import CATALOG
from reports import word_report,pdf_report,excel_report,html_report,csv_workpapers

ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get("AUDIT_AGENT_DATA",str(ROOT/"local_data")))
DATA.mkdir(parents=True,exist_ok=True)
TOKEN=secrets.token_urlsafe(32)
LOCK=threading.RLock()
@contextmanager
def conn():
    db=sqlite3.connect(DATA/"projects.sqlite3")
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
            yield db
    finally: db.close()
def projects():
    with conn() as db: return [json.loads(r[0]) for r in db.execute("SELECT data FROM projects")]
def load(id):
    if not re.fullmatch(r"[0-9a-f]{32}",id): raise ValueError("Invalid project ID")
    with conn() as db:
        row=db.execute("SELECT data FROM projects WHERE id=?",(id,)).fetchone()
    if not row: raise ValueError("Project not found")
    return migrate(json.loads(row[0]))
def save(p,event):
    p.setdefault("history",[]).append({"time":datetime.now().isoformat(timespec="seconds"),"event":event})
    with conn() as db: db.execute("INSERT OR REPLACE INTO projects VALUES (?,?)",(p["id"],json.dumps(p,allow_nan=False)))
    return p
def create(body):
    name=str(body.get("name","")).strip()
    if not name: raise ValueError("Enter client name")
    start,end=iso(body["start"]),iso(body["end"])
    if start>end: raise ValueError("Start date must precede end date")
    frequency=body["frequency"]
    if frequency not in ["Monthly","Quarterly","Half-yearly","Annual"]: raise ValueError("Invalid frequency")
    return {"id":uuid.uuid4().hex,"name":name,"entity":body.get("entity",""),"frequency":frequency,"start":start,"end":end,"scope":body.get("scope",""),"manager":body.get("manager",""),"threshold":500000,"tolerance":3,"ml":True,"datasets":{},"sources":{},"findings":[],"atr":[],"history":[],"stale":True}
def decode(body):
    raw=base64.b64decode(body["content"],validate=True); name=Path(body["name"].replace("\\","/")).name
    return raw,name
def migrate(p):
    """Retain each existing active dataset as a separately removable source."""
    if "sources" not in p:
        p["sources"]={}
        for kind,ds in p.get("datasets",{}).items():
            ds=dict(ds); ds.setdefault("category",kind); ds.setdefault("evidence_only",False)
            sid=ds["hash"]
            # Historical imports could have the same hash under different types.
            if sid in p["sources"]: sid=uuid.uuid4().hex
            ds["source_id"]=sid
            if kind in ("bank_book","bank_statement"):
                ds["account"]="Default bank"
                for r in ds["rows"]: r.setdefault("account","Default bank")
            p["sources"][sid]=ds
    p.setdefault("bank_accounts",{})
    return rebuild(p)

def rebuild(p):
    # Engine consumes one union per canonical type; all individual provenance
    # remains available in the source register and each row.
    aggregate={}
    for ds in p.get("sources",{}).values():
        k=ds["kind"]
        if k not in aggregate:
            aggregate[k]={**ds,"rows":list(ds["rows"]),"rejected":[{**r,"file":ds["name"]} for r in ds["rejected"]],"files":[ds["name"]]}
        else:
            d=aggregate[k]; d["rows"]+=ds["rows"]; d["rejected"] += [{**r,"file":ds["name"]} for r in ds["rejected"]]
            d["total"]+=ds["total"]; d["files"].append(ds["name"])
            d["name"]=f"{len(d['files'])} source files"
    p["datasets"]=aggregate
    return p

def invalidate(p):
    for f in p.get("findings",[]): f["active"]=False
    p["result"]={}; p["stale"]=True

def install_dataset(p,ds,raw):
    migrate(p)
    if any(d["hash"]==ds["hash"] for d in p["sources"].values()):
        raise ValueError("This exact file is already active. Remove its existing source before changing its mapping.")
    ds["source_id"]=ds["hash"]
    if ds["kind"] in ("bank_book","bank_statement"):
        # Case-insensitive account labels, without collapsing different labels.
        label=ds["account"]
        ds["account"]=next((d["account"] for d in p["sources"].values() if d.get("account","").casefold()==label.casefold()),"Default bank" if label.casefold()=="default bank" else label)
        for r in ds["rows"]: r["account"]=ds["account"]
    d=DATA/"originals"/p["id"]; d.mkdir(parents=True,exist_ok=True)
    (d/(ds["hash"]+Path(ds["name"]).suffix.lower())).write_bytes(raw)
    if ds["kind"]=="atr":
        existing={r["prior_id"] for r in p["atr"]}
        for row in ds["rows"]:
            if row["prior_id"] not in existing:
                r=dict(row); r["status"]="In Progress"; r["closure_evidence"]=""; r["closure_approved"]=False; r["reviewer"]=""
                r["source_id"]=ds["source_id"]; p["atr"].append(r); existing.add(r["prior_id"])
    p["sources"][ds["source_id"]]=ds
    rebuild(p); invalidate(p)

def remove_dataset(p, source_id, expected_hash):
    migrate(p)
    # Compatibility with the pre-update API only when a single source exists.
    if source_id not in p["sources"]:
        candidates=[sid for sid,d in p["sources"].items() if d["kind"]==source_id and d["hash"]==expected_hash]
        if len(candidates)==1: source_id=candidates[0]
    ds=p["sources"].get(source_id)
    if ds is None or ds["hash"]!=expected_hash:
        raise ValueError("The source is missing or changed. Refresh and confirm removal again.")
    archive={k:v for k,v in ds.items() if k!="rows"}
    archive.update({"valid":len(ds["rows"]),"removed_at":datetime.now().isoformat(timespec="seconds")})
    kind=ds["kind"]; account=ds.get("account","")
    if kind=="atr":
        linked=[r for r in p.get("atr",[]) if r.get("source_id")==source_id or (not r.get("source_id") and r.get("hash")==ds["hash"])]
        archive["archived_atr"]=linked
        p["atr"]=[r for r in p.get("atr",[]) if r not in linked]
    del p["sources"][source_id]
    if kind=="cash" and not any(d["kind"]=="cash" for d in p["sources"].values()):
        keys=["cash_opening","cash_count","cash_confirmed","cash_verifier","cash_date"]
        archive["prior_settings"]={k:p.get(k) for k in keys}
        for k in keys: p[k]=False if k=="cash_confirmed" else "" if k in {"cash_verifier","cash_date"} else None
    if kind in ("bank_book","bank_statement") and not any(d["kind"]==kind and d.get("account")==account for d in p["sources"].values()):
        field="book" if kind=="bank_book" else "statement"
        if account=="Default bank":
            k="bank_opening_"+field; archive["prior_settings"]={k:p.get(k)}; p[k]=None
        else:
            settings=p.get("bank_accounts",{}).get(account,{})
            archive["prior_settings"]={field:settings.get(field)}
            settings[field]=None
    p.setdefault("removed_sources",[]).append(archive)
    rebuild(p); invalidate(p)
    return save(p,f"Removed individual source: {ds['name']} ({archive['valid']} valid rows; SHA256 {ds['hash'][:16]}…). Original evidence and previous findings retained. Re-run required.")

def demo_project():
    p=create({"name":"Konkan Components Pvt. Ltd. (SYNTHETIC DEMO)","entity":"Private Limited Company","frequency":"Quarterly","start":"2026-04-01","end":"2026-06-30","scope":"Illustrative financial audit, ledger scrutiny and reconciliations","manager":"Senior Audit Manager"})
    p.update({"threshold":200000,"bank_opening_book":125000,"bank_opening_statement":125000,"cash_opening":25000,"cash_count":24000,"cash_confirmed":False,"cash_date":"2026-06-30","cash_verifier":""})
    for kind in SCHEMAS:
        file=ROOT/"sample_data"/(kind+".csv"); raw=file.read_bytes()
        ds=import_data(raw,file.name,kind,preview(raw,file.name,kind)["mapping"]); install_dataset(p,ds,raw)
    run_audit(p); return save(p,"Synthetic demonstration loaded and tested")
ABC_DEMO_ID="abc-complete-v2.0"
def abc_demo_project():
    """One bundled fictional engagement; do not overwrite any user changes."""
    for existing in projects():
        if existing.get("demo_id")==ABC_DEMO_ID:
            return load(existing["id"])
    root=ROOT/"ABC_Ltd_Sample_Data"
    # Use non-overlapping transaction sources. The combined GL and repeated
    # component exports stay in the sample folder for alternative manual tests.
    chosen_phase1={"assets.csv","atr.csv","cash.csv","bank_A_book.csv",
                   "bank_A_statement.csv","bank_B_book.csv","bank_B_statement.csv"}
    chosen_detail={"03_Purchase_Register.csv","06_Sales_Register.csv",
                   "08_Other_Income_Ledger.csv","09_Journal_Vouchers.csv",
                   "Phase1_Ledger_Loans.csv","Phase1_Ledger_Payroll.csv"}
    prepared=[]
    with (root/"ABC_Ltd_File_Mapping.csv").open(encoding="utf-8-sig",newline="") as handle:
        for row in csv.DictReader(handle):
            path=Path(row["File in ABC pack"])
            if not (path.name in chosen_phase1 or path.name in chosen_detail or
                    path.name.startswith("07_0") or row["Coverage"]=="Evidence only"):
                continue
            kind=row["Dataset key"]
            defaults={"ledger":row["Default ledger head"]} if row["Default ledger head"] else {}
            raw=(root/path).read_bytes()
            mapping=preview(raw,path.name,kind,defaults)["mapping"]
            ds=import_data(raw,path.name,kind,mapping,defaults,account=row["Bank label"] or "Default bank")
            if len(ds["rows"])!=int(row["Valid rows in test"]) or len(ds["rejected"])!=int(row["Rejected rows in test"]):
                raise ValueError("Bundled sample mapping differs from validated mapping: "+path.name)
            prepared.append((ds,raw))
    p=create({"name":"ABC Ltd. (SYNTHETIC DEMO) - Complete Internal Audit",
              "entity":"Public limited company (fictional)","frequency":"Quarterly",
              "start":"2026-04-01","end":"2026-06-30",
              "scope":"Fictional defence-sector support equipment manufacturer. Ledger scrutiny, banking, cash, assets and ATR; selected cross-register and configured compliance checks.",
              "manager":"Demo Senior Manager"})
    p.update(demo_id=ABC_DEMO_ID,review_as_of="2026-08-31",sales_taxable_confirmed=True,threshold=500000,tolerance=3,ml=True,
             cash_opening=25000,cash_count=23200,cash_confirmed=True,
             cash_verifier="SYNTHETIC DEMO - not actual signed evidence",cash_date="2026-06-30")
    for ds,raw in prepared:
        install_dataset(p,ds,raw)
    p["bank_accounts"]={"Bank A":{"book":10000000,"statement":10000000},
                        "Bank B":{"book":5000000,"statement":5000000}}
    run_audit(p)
    return save(p,"Bundled ABC Ltd. fictional demonstration loaded. All data and cash verification inputs are synthetic.")

def summary(p):
    migrate(p)
    def metadata(d):
        return {**{i:v for i,v in d.items() if i!="rows"},"valid":len(d["rows"]),"preview":d["rows"][:25]}
    return {**p,"datasets":{k:metadata(d) for k,d in p["datasets"].items()},
            "sources":{sid:metadata(d) for sid,d in p["sources"].items()},
            "catalog":CATALOG}
def set_settings(p,body):
    for k in ["threshold","bank_opening_book","bank_opening_statement","cash_opening","cash_count"]:
        v=body.get(k)
        if v is None or v=="": p[k]=None
        else:
            value=money(v)/100
            if k in ["threshold","cash_count"] and value<0: raise ValueError(k+" cannot be negative")
            p[k]=value
    if p["threshold"] is None or p["threshold"]<=0: raise ValueError("Threshold must be positive")
    p["tolerance"]=int(body.get("tolerance",3))
    if not 0<=p["tolerance"]<=30: raise ValueError("Date tolerance must be 0–30 days")
    p["ml"]=bool(body.get("ml")); p["cash_confirmed"]=bool(body.get("cash_confirmed")); p["cash_verifier"]=str(body.get("cash_verifier","")).strip(); p["cash_date"]=iso(body["cash_date"]) if body.get("cash_date") else ""
    if "bank_accounts" in body:
        for account,fields in body["bank_accounts"].items():
            if not any(d.get("account")==account for d in p["sources"].values()): raise ValueError("Unknown bank account")
            p["bank_accounts"][account]={k:None if fields.get(k) in ("",None) else money(fields[k])/100 for k in ("book","statement")}
    p["review_as_of"]=iso(body.get("review_as_of") or p["end"])
    p["sales_taxable_confirmed"]=bool(body.get("sales_taxable_confirmed",False))
    invalidate(p)
def review(p,b):
    f=next((x for x in p["findings"] if x["id"]==b["finding_id"]),None)
    if not f: raise ValueError("Finding not found")
    for k in ["reviewer","review_notes","owner","action","management_response","closure_evidence"]: f[k]=str(b.get(k,"")).strip()
    f["target"]=iso(b["target"]) if b.get("target") else ""
    f["likelihood"],f["impact"]=int(b["likelihood"]),int(b["impact"]); f["rating"]=score(f["likelihood"],f["impact"])
    f["review"]=b["review"]
    if f["review"] not in ["Pending","Accepted","Rejected"]: raise ValueError("Invalid review status")
    if f["review"]!="Pending" and not (f["reviewer"] and f["review_notes"]): raise ValueError("Reviewer and review notes required")
    f["action_status"]=b["action_status"]
    if f["action_status"] not in ["In Progress","Closed"]: raise ValueError("Invalid action status")
    f["closure_approved"]=bool(b.get("closure_approved"))
    if f["action_status"]=="Closed" and not (f["closure_approved"] and f["closure_evidence"] and f["reviewer"] and f["review"]=="Accepted"): raise ValueError("Closure requires accepted review, reviewer, evidence and explicit approval")
    return save(p,"Manager updated observation "+f["id"])
def update_atr(p,b):
    prior_id=str(b["prior_id"]).strip()
    if not prior_id: raise ValueError("Prior observation ID required")
    row=next((x for x in p["atr"] if x["prior_id"]==prior_id),None)
    new=row is None
    if new: row={"prior_id":prior_id,"original_target":iso(b["original_target"])}
    for k in ["observation","agreed_action","owner","remarks","reviewer","closure_evidence"]: row[k]=str(b.get(k,"")).strip()
    if not row["observation"] or not row["agreed_action"] or not row["owner"]: raise ValueError("Observation, action and owner required")
    row["revised_target"]=iso(b["revised_target"]) if b.get("revised_target") else ""
    if row["revised_target"] and row["revised_target"]<row["original_target"]: raise ValueError("Revised target precedes original target")
    row["status"]=b["status"]; row["closure_approved"]=bool(b.get("closure_approved"))
    if row["status"] not in ["Closed","In Progress"]: raise ValueError("Invalid status")
    if row["status"]=="Closed" and not (row["reviewer"] and row["closure_evidence"] and row["closure_approved"]): raise ValueError("Closure requires reviewer, evidence and approval")
    if new: p["atr"].append(row)
    return save(p,"ATR updated: "+prior_id)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send(self,code,content,ctype="application/json; charset=utf-8",filename=None):
        if isinstance(content,dict) or isinstance(content,list): content=json.dumps(content,ensure_ascii=False,allow_nan=False).encode()
        elif isinstance(content,str): content=content.encode()
        self.send_response(code); self.send_header("Content-Type",ctype); self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store"); self.send_header("X-Content-Type-Options","nosniff"); self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
        if filename: self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        self.end_headers(); self.wfile.write(content)
    def valid_host(self):
        host=self.headers.get("Host","")
        return host in {f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}
    def authorised(self):
        return self.valid_host() and secrets.compare_digest(self.headers.get("X-Audit-Token",""),TOKEN) and self.headers.get("Origin","") in {"",f"http://127.0.0.1:{self.server.server_port}",f"http://localhost:{self.server.server_port}"}
    def do_GET(self):
        try:
            if not self.valid_host(): return self.send(403,{"error":"Local access only"})
            path=urlparse(self.path).path
            if path=="/": return self.send(200,(ROOT/"static"/"index.html").read_text(encoding="utf-8").replace("__SESSION_TOKEN__",TOKEN),"text/html; charset=utf-8")
            if path=="/style.css": return self.send(200,(ROOT/"static"/"style.css").read_bytes(),"text/css")
            if path=="/app.js": return self.send(200,(ROOT/"static"/"app.js").read_bytes(),"text/javascript")
            if not self.authorised(): return self.send(403,{"error":"Invalid session token"})
            if path=="/api/projects": return self.send(200,[{"id":p["id"],"name":p["name"],"start":p["start"],"end":p["end"]} for p in projects()])
            if path.startswith("/api/project/"): return self.send(200,summary(load(path.split("/")[-1])))
            return self.send(404,{"error":"Not found"})
        except Exception as exc: self.send(400,{"error":str(exc)})
    def do_POST(self):
        try:
            if not self.authorised(): return self.send(403,{"error":"Invalid session token"})
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=30*1024*1024: raise ValueError("Invalid request size")
            body=json.loads(self.rfile.read(size)); path=urlparse(self.path).path
            with LOCK:
                if path=="/api/create": return self.send(200,summary(save(create(body),"Engagement created")))
                if path=="/api/demo": return self.send(200,summary(abc_demo_project()))
                p=load(body["id"])
                if path=="/api/preview":
                    raw,name=decode(body); return self.send(200,preview(raw,name,body["kind"],body.get("defaults"),body.get("amount_mode","signed")))
                if path=="/api/upload":
                    raw,name=decode(body); d=import_data(raw,name,body["kind"],body["mapping"],body.get("defaults"),body.get("amount_mode","signed"),body.get("account","Default bank"))
                    if not d["rows"]: raise ValueError("No valid rows: "+str(d["rejected"][:5]))
                    install_dataset(p,d,raw); return self.send(200,summary(save(p,f"Imported {d['kind']}: {d['name']} ({len(d['rows'])} valid, {len(d['rejected'])} rejected)")))
                if path=="/api/remove-source":
                    return self.send(200,summary(remove_dataset(p,body.get("source_id",body.get("kind")),body.get("expected_hash"))))
                if path=="/api/settings":
                    set_settings(p,body); return self.send(200,summary(save(p,"Audit settings changed")))
                if path=="/api/run": return self.send(200,summary(save(run_audit(p),"Automated audit engine executed")))
                if path=="/api/review": return self.send(200,summary(review(p,body)))
                if path=="/api/atr": return self.send(200,summary(update_atr(p,body)))
                if path=="/api/export":
                    kind=body["format"]
                    if p["stale"] and kind not in ("representation","representation_html"): raise ValueError("Run audit after changing data/settings before exporting")
                    outputs={"word":(word_report,"application/vnd.openxmlformats-officedocument.wordprocessingml.document","Internal_Audit_Draft.docx"),"pdf":(pdf_report,"application/pdf","Internal_Audit_Draft.pdf"),"excel":(excel_report,"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","Audit_Working_Papers.xlsx"),"representation":(lambda p:word_report(p,True),"application/vnd.openxmlformats-officedocument.wordprocessingml.document","Management_Representation_Templates.docx")}
                    outputs.update({"html":(html_report,"text/html; charset=utf-8","Internal_Audit_Draft.html"),"csv":(csv_workpapers,"application/zip","Audit_Working_Papers_CSV.zip"),"representation_html":(lambda p:html_report(p,True),"text/html; charset=utf-8","Management_Representation_Templates.html")})
                    fun,mime,name=outputs[kind]; return self.send(200,fun(p),mime,name)
                return self.send(404,{"error":"Not found"})
        except Exception as exc: self.send(400,{"error":str(exc)})
def main():
    port=int(os.environ.get("AUDIT_AGENT_PORT","8765"))
    try:
        server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    except OSError as exc:
        raise SystemExit(f"Could not start on port {port}. Close the older audit app if it is running, then retry. Details: {exc}")
    url=f"http://127.0.0.1:{port}"
    print(f"INTERNAL AUDIT AI AGENT running at {url}\nPress Ctrl+C to stop. Data stored locally at {DATA}")
    if os.environ.get("AUDIT_AGENT_NO_BROWSER")!="1": threading.Timer(.7,lambda:webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=="__main__": main()
