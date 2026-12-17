"""Draft report and working paper exports."""
from io import BytesIO, StringIO
import csv, zipfile, json
from html import escape as html_escape
from datetime import date
from collections import Counter
from xml.sax.saxutils import escape
from engine import rupees, atr_status
from source_catalog import CATALOG

LIMITATION="Capstone pilot; not an assurance opinion. Automated tests cover only imported records and configured rules. Evidence, applicability, completeness and professional conclusions require independent review. Physical counts and external confirmations are not performed by software. Regulatory references and depreciation assumptions require CA verification. Financial exposures can overlap and are not aggregated."
def source_items(p):
    return (p.get("sources") or p.get("datasets",{})).items()
def label(d):
    return CATALOG.get(d.get("category",d.get("kind")),{}).get("label",d.get("kind","Unknown"))
def report_sections(p):
    findings=[f for f in p.get("findings",[]) if f.get("active",True) and f["review"]!="Rejected"]
    counts=Counter(f["rating"] for f in findings)
    result=p.get("result",{})
    sections=[("Engagement details",[f"Client: {p['name']} | Constitution: {p.get('entity','Not specified')}",f"Period: {p['start']} to {p['end']} | Frequency: {p['frequency']}",f"Scope: {p.get('scope') or 'Imported datasets and configured tests'}",f"Prepared for: {p.get('manager') or 'Audit management'}"]),
    ("Executive summary",[f"Ledger transactions processed: {result.get('ledger_rows',0):,}. Candidate observations (excluding rejected): {len(findings)}.", "Risk distribution: "+", ".join(f"{r}: {counts[r]}" for r in ["Critical","High","Medium","Low"]),f"Pending review: {sum(f['review']=='Pending' for f in findings)}. Run timestamp: {result.get('run_at','Not run')}.","No overall assurance rating is implied by these analytics."]),
    ("Methodology and scope limitations",[LIMITATION,"Data imports: "+("; ".join(f"{label(v)}: {len(v['rows'])}/{v['total']} valid; {len(v['rejected'])} rejected; file {v['name']}" + (" (supporting register)" if v.get("evidence_only") else "") + (f" [account {v['account']}]" if v.get("account") else "") for k,v in source_items(p)) or "None"),"Out-of-period records: "+str(result.get("excluded_outside_period",{})), "Missing datasets/tests must be treated as not performed.", "Selected supporting registers feed the specialist checks listed below; other registers are retained for manual review. Avoid overlapping consolidated and component ledger populations.", "Machine learning: "+result.get("ml_status","Not recorded")]),
    ("Bank and cash reconciliation",[])]
    banks=result.get("banks") or ({"Default bank":result["bank"]} if result.get("bank") else {})
    if not banks: sections[-1][1].append("Bank reconciliation not performed.")
    for account,bank in banks.items():
        if "matches" not in bank: sections[-1][1].append(f"{account}: {bank['status']}."); continue
        sections[-1][1].append(f"{account}: unique matches: {len(bank['matches'])}; unmatched book: {len(bank['unmatched_book'])}; unmatched statement: {len(bank['unmatched_statement'])}. Book movement INR {rupees(bank['book_movement']):,.2f}; statement movement INR {rupees(bank['statement_movement']):,.2f}. Ambiguous and amount/date-only matches require review.")
    cash=result.get("cash")
    if cash is None: sections[-1][1].append("Cash scrutiny not performed (cash data and opening balance required).")
    else: sections[-1][1].append(f"Calculated cash closing INR {rupees(cash['closing']):,.2f}; physical count: {'user-attested' if cash['verified'] else 'pending evidence'}; difference: {('INR '+format(rupees(cash['difference']),',.2f')) if cash['difference'] is not None else 'not assessed'}.")
    sections.append(("Specialist procedure coverage",[f"{c['test']}: {c['status']} | {c['detail']} | {c['findings']} candidates" for c in result.get("specialist_coverage",[])] or ["Not performed."]))
    sections.append(("Detailed module findings",[]))
    if not findings: sections[-1][1].append("No active non-rejected candidates. This does not imply absence of deficiencies.")
    for f in sorted(findings,key=lambda f: (f["module"],-f["likelihood"]*f["impact"])):
        ev="; ".join(f"{e['file']} row {e['row']} ({e['reference']})" for e in f["evidence"][:25])
        if len(f["evidence"])>25: ev+=f"; +{len(f['evidence'])-25} additional rows in working papers"
        sections.append((f"{f['module']} | {f['title']} | {f['rating']}",[
            f"Observation {f['id']} • Rule {f['rule']} • {f['count']} source rows",f"Condition: {f['condition']}",f"Criteria: {f['criteria']}",f"Evidence: {ev}",f"Potential exposure (unconfirmed, not additive): {('INR '+format(rupees(f['exposure']),',.2f')) if f['exposure'] is not None else 'Not quantified'}",f"Recommendation: {f['recommendation']}",f"Review: {f['review']} | {f['reviewer'] or 'Awaited'} | {f['review_notes']}",f"Management response: {f['management_response'] or 'Awaited'}",f"Agreed action: {f['action'] or 'Awaited'} | Owner: {f['owner'] or 'Awaited'} | Target: {f['target'] or 'Awaited'} | Status: {f['action_status']}"]))
    sections.append(("Follow-up on prior audit findings (ATR)",[]))
    if not p.get("atr"): sections[-1][1].append("No prior findings imported or entered; prior-period follow-up not assessed.")
    for r in p.get("atr",[]):
        sections[-1][1].append(f"{r['prior_id']}: {r['observation']} | Action: {r['agreed_action']} | Owner: {r['owner']} | Original target: {r['original_target']} | Revised: {r.get('revised_target') or 'None'} | Status: {atr_status(r,p['end'])} as at period end | Remarks: {r.get('remarks','')} | Reviewer: {r.get('reviewer','')}")
    sections.append(("Unresolved matters and management representations",["Obtain signed management responses, completeness of records, physical verification and other representations appropriate to this engagement.","Management representations do not replace sufficient appropriate evidence."]))
    sections.append(("Proposed conclusion and authorisation",["For senior manager review. No opinion or final conclusion is automatically issued.","Engagement partner: ______________________    Date: ______________________"]))
    return sections
def representation_sections(p):
    return [("Completeness of records",["We confirm that the records, explanations and relevant documents requested for the agreed scope have been made available, except as listed below. Exceptions: ____________________"]),
        ("Physical cash and asset / inventory verification",["Verification date, actual count, location, responsible officers, discrepancies and supporting signed schedules: ____________________"]),
        ("Related parties, statutory compliance and contingencies",["Disclose known related parties, identified non-compliance, disputes, contingencies and known or suspected fraud within the agreed scope: ____________________"]),
        ("Response to audit findings",["Observation ID: ______   Management response: ______   Corrective action: ______   Owner: ______   Target: ______   Supporting evidence: ______"]),
        ("Management acknowledgement",["Adapt each representation to actual circumstances. Sign only after factual validation. These representations do not substitute for other audit evidence.","Name: __________________  Designation: __________________","Signature: __________________  Date: __________________"])]

def word_report(p,rep=False):
    try:
        from docx import Document
        from docx.shared import Inches, Pt, RGBColor
    except ImportError as exc: raise ValueError("Word export needs python-docx. Use HTML report/representation or install extras.") from exc
    d=Document(); sec=d.sections[0]; sec.top_margin=Inches(.7); sec.bottom_margin=Inches(.7)
    styles=d.styles; styles["Normal"].font.name="Calibri"; styles["Normal"].font.size=Pt(10)
    for nm in ["Title","Heading 1","Heading 2"]: styles[nm].font.color.rgb=RGBColor.from_string("13455B")
    d.add_heading("Management representation templates" if rep else "Internal audit report",0)
    d.add_paragraph("INTERNAL AUDIT AI AGENT | DRAFT – SUBJECT TO REVIEW")
    if rep: d.add_paragraph(f"To the internal audit team | {p['name']} | {p['start']} to {p['end']}")
    sections=representation_sections(p) if rep else report_sections(p)
    for h,paras in sections:
        d.add_heading(h,1)
        for t in paras: d.add_paragraph(t)
    sec.footer.paragraphs[0].text="Confidential • For authorised internal use only"
    b=BytesIO(); d.save(b); return b.getvalue()
def pdf_report(p):
    try:
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    except ImportError as exc: raise ValueError("PDF export needs reportlab. Use HTML report and browser Print to PDF, or install extras.") from exc
    b=BytesIO(); doc=SimpleDocTemplate(b,pagesize=A4,rightMargin=43,leftMargin=43,topMargin=44,bottomMargin=42)
    styles=getSampleStyleSheet(); styles.add(ParagraphStyle(name="AuditBody",fontName="Helvetica",fontSize=9,leading=12,spaceAfter=7,textColor=colors.HexColor("#22354a")))
    styles["Heading2"].textColor=colors.HexColor("#0f6170")
    flow=[Paragraph("INTERNAL AUDIT REPORT",styles["Title"]),Paragraph("DRAFT - SUBJECT TO REVIEW",styles["Heading2"]),Spacer(1,8)]
    def safe(s): return escape(str(s).replace("₹","INR ").replace("•"," | ").replace("–","-"))
    for h,paras in report_sections(p):
        flow.append(Paragraph(safe(h),styles["Heading2"]))
        for t in paras: flow.append(Paragraph(safe(t),styles["AuditBody"]))
    def footer(c,d):
        c.setFont("Helvetica",8); c.setFillColor(colors.HexColor("#456070")); c.drawString(43,24,"CONFIDENTIAL | INTERNAL AUDIT AI AGENT | DRAFT"); c.drawRightString(A4[0]-43,24,f"Page {d.page}")
    doc.build(flow,onFirstPage=footer,onLaterPages=footer); return b.getvalue()
def workpaper_records(p):
    findings=[]; evidence=[]
    for f in p.get("findings",[]):
        findings.append({k: (rupees(v) if k=="exposure" and v is not None else v) for k,v in f.items() if k!="evidence"})
        for e in f["evidence"]: evidence.append({"observation_id":f["id"],**e})
    sheets={"Findings":findings,"Evidence":evidence,"ATR":[{**r,"computed_status":atr_status(r,p["end"])} for r in p.get("atr",[])],"Assets":p.get("result",{}).get("assets",[]),
            "Import quality":[{"dataset":label(v),"file":v["name"],"account":v.get("account",""),"coverage":"Supporting register" if v.get("evidence_only") else "Automated test input","SHA256":v["hash"],"total":v["total"],"valid":len(v["rows"]),"rejected":len(v["rejected"])} for k,v in source_items(p)],
            "Column mapping":[{"dataset":label(v),"file":v["name"],"field":field,"source_column":column,"default_ledger":v.get("defaults",{}).get("ledger",""),"amount_mode":v.get("amount_mode","signed")} for k,v in source_items(p) for field,column in v.get("mapping",{}).items()],
            "Rejected records":[{"dataset":label(v),"file":v["name"],**r} for k,v in source_items(p) for r in v["rejected"]],"Activity":p.get("history",[]),"Ledger head coverage":p.get("result",{}).get("ledger_head_counts",[])}
    sheets["Specialist coverage"]=p.get("result",{}).get("specialist_coverage",[])
    banks=p.get("result",{}).get("banks") or ({"Default bank":p["result"]["bank"]} if p.get("result",{}).get("bank") else {})
    sheets["Bank coverage"]=[{"account":a,"status":v.get("status","Reconciled for review"),"matches":len(v.get("matches",[])),"unmatched_book":len(v.get("unmatched_book",[])),"unmatched_statement":len(v.get("unmatched_statement",[]))} for a,v in banks.items()]
    sheets["Bank matches"]=[{"account":a,**r} for a,v in banks.items() for r in v.get("matches",[])]
    for k in ["unmatched_book","unmatched_statement"]: sheets[k]=[{"account":a,**r,"amount":rupees(r["amount"])} for a,v in banks.items() for r in v.get(k,[])]
    return sheets

def excel_report(p):
    try: import xlsxwriter
    except ImportError as exc: raise ValueError("Excel export needs xlsxwriter. Use CSV working papers ZIP or install extras.") from exc
    b=BytesIO()
    with xlsxwriter.Workbook(b,{"strings_to_formulas":False,"strings_to_urls":False}) as w:
        header=w.add_format({"bold":True,"bg_color":"#13455B","font_color":"#FFFFFF","text_wrap":True})
        for sheet,records in workpaper_records(p).items():
            ws=w.add_worksheet(sheet)
            records=records or [{"Status":"No records"}]
            columns=list(dict.fromkeys(k for r in records for k in r))
            ws.write_row(0,0,columns,header)
            for i,r in enumerate(records,1):
                for j,k in enumerate(columns):
                    v=r.get(k)
                    if isinstance(v,(list,dict)): v=json.dumps(v,ensure_ascii=False)
                    if v is not None: ws.write(i,j,v)
            ws.freeze_panes(1,0); ws.autofilter(0,0,len(records),len(columns)-1); ws.set_column(0,len(columns)-1,23)
    return b.getvalue()

def html_report(p,rep=False):
    title="Management representation templates" if rep else "Internal audit report"
    sections=representation_sections(p) if rep else report_sections(p)
    esc=lambda s:html_escape(str(s),quote=True)
    body="".join("<section><h2>"+esc(h)+"</h2>"+"".join("<p>"+esc(t)+"</p>" for t in paras)+"</section>" for h,paras in sections)
    return ("<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>"+title+"</title><style>body{font:15px/1.5 Arial,sans-serif;background:#e9f0f3;color:#203747;margin:0}main{max-width:850px;margin:24px auto;background:white;padding:32px;box-sizing:border-box}h1,h2{color:#13455b}h2{font-size:18px;border-top:1px solid #c8d9df;padding-top:15px;break-after:avoid}p{overflow-wrap:anywhere;white-space:pre-wrap}header{border-bottom:3px solid #168a80;padding-bottom:15px}.draft{font-weight:bold;color:#a34622}footer{color:#546b78}@media print{body{background:white}main{margin:0;padding:0;max-width:none}h2{break-after:avoid}}</style><main><header><div>INTERNAL AUDIT AI AGENT</div><h1>"+title+"</h1><div class='draft'>CONFIDENTIAL — DRAFT / SUBJECT TO REVIEW</div><p>"+esc(p['name'])+" | "+esc(p['start'])+" to "+esc(p['end'])+"</p></header>"+body+"<footer>For authorised internal use only. Use browser Print / Save as PDF if required.</footer></main></html>").encode('utf-8')

def csv_workpapers(p):
    b=BytesIO()
    def safe(v):
        if isinstance(v,(list,dict)): v=json.dumps(v,ensure_ascii=False)
        # Prevent formula execution in spreadsheet programs on CSV open.
        if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')): return "'"+v
        return v
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        for name,records in workpaper_records(p).items():
            records=records or [{"Status":"No records"}]
            cols=list(dict.fromkeys(k for r in records for k in r)); out=StringIO(newline='')
            writer=csv.DictWriter(out,fieldnames=cols); writer.writeheader()
            for r in records: writer.writerow({k:safe(v) for k,v in r.items()})
            z.writestr(name+'.csv',out.getvalue().encode('utf-8-sig'))
        z.writestr('README.txt','Confidential draft working papers. Text that could be treated as a formula is escaped with a leading apostrophe. Source evidence remains in the audit database. Review findings before use. Do not sum overlapping exposures.')
    return b.getvalue()
