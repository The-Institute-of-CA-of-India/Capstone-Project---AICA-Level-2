"""
Builds the parameter-wise regulatory validation master (xlsx) for CA sign-off.

For every parameter: official wording, page of the 19-page marksheet (from the auditor's working copy,
which carries '--- N ---' page markers), the application logic, whether the tool introduced any
interpretation (interpolation, tolerance, sub-band, boundary reading), and blank 'Verified by CA' columns.

Usage: python tools/build_validation_master.py [path_to_marksheet.xlsx]
       (the marksheet path is optional and is NOT shipped in the repository)
"""
import difflib, json, os, re, sys
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, Border, Side
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from engine.scoring import load_framework, iter_parameters

FONT = "Times New Roman"; THIN = Side(style="thin")

def page_index(marksheet_path):
    """Return list of (page, text) rows from the auditor's marksheet with '--- N ---' markers."""
    if not marksheet_path or not os.path.exists(marksheet_path):
        return []
    wb = load_workbook(marksheet_path, data_only=True); ws = wb[wb.sheetnames[0]] if "Camel Rating" not in wb.sheetnames else wb["Camel Rating"]
    page = 1; rows = []
    for r in range(1, ws.max_row + 1):
        b = ws.cell(r, 2).value; c = ws.cell(r, 3).value
        if isinstance(b, str) and re.match(r"^---\s*(\d+)\s*---$", b.strip()):
            page = int(re.match(r"^---\s*(\d+)\s*---$", b.strip()).group(1)); continue
        if isinstance(c, str) and c.strip():
            rows.append((page, re.sub(r"\s+", " ", c.strip()).lower()))
    return rows

def best_page(title, rows):
    if not rows:
        return ""
    t = re.sub(r"^\(?[a-z0-9]+\)?\s*", "", title.lower())
    t = re.sub(r"\s+", " ", t)[:60]
    best, bp = 0.0, ""
    for page, text in rows:
        r = difflib.SequenceMatcher(None, t, text[:60]).ratio()
        if r > best:
            best, bp = r, page
    return bp if best >= 0.45 else ""

def logic_text(p):
    if p["tier"] != "computed":
        return f"{p['tier']} / {p['kind']}" + (f"; options: " + " | ".join(f"{o['label']} = {o['marks']:g}" for o in p["options"]) if p.get("options") else "")
    bands = "; ".join(f"{b['label']}: [{'>=' if b.get('min_incl') else '>'} {b.get('min')} , {'<=' if b.get('max_incl', True) else '<'} {b.get('max')}] -> {b['marks'][0]:g}" + ("" if b['marks'][0] == b['marks'][1] else f"-{b['marks'][1]:g}") for b in p["bands"])
    return f"metric {p['metric']} ({p.get('metric_label', '')}); better = {p.get('better')}; bands: {bands}"

def interpretation(p):
    notes = []
    if p.get("note"):
        notes.append(p["note"])
    if p["tier"] == "computed":
        if any(b["marks"][0] != b["marks"][1] for b in p["bands"]):
            notes.append("Range band: tool interpolates linearly by position inside the band (overridable).")
        if p["id"] in ("C1",):
            notes.append("MRL read as the RBI minimum CRAR for the bank's tier on the balance-sheet date (config/regulatory_tables.json).")
        if p["id"] in ("A1",):
            notes.append("Net NPA per RBI definition: deductions = provisions + interest suspense/OIR + DICGC/ECGC claims pending + part payments in suspense.")
        if p["id"] in ("E3",):
            notes.append("NIM computed on average earning assets (advances + investments + bank balances).")
        if p["id"] in ("E7",):
            notes.append("Cost-income = (operating expenses + depreciation) / (NII + non-interest income).")
        if p["id"] in ("E4",):
            notes.append("Non-interest income excludes all interest (incl. interest on investments).")
        if p["id"] in ("E5",):
            notes.append("Retained earnings = net profit - dividend.")
        if p["id"] in ("O6",):
            notes.append("Cost of management = operating expenses excl. interest, provisions, depreciation; working capital = total assets.")
        if p["id"] in ("C3B",):
            notes.append("Plough-back measured on balance net profit after statutory reserve transfer.")
    return " ".join(notes)

def build(marksheet_path=None, out_path=None):
    fw = load_framework(os.path.join(ROOT, "config", "framework_camelsc_ucb_2005.json"))
    rows = page_index(marksheet_path)
    wb = Workbook(); ws = wb.active; ws.title = "Validation master"
    ws["A1"] = "PARAMETER-WISE REGULATORY VALIDATION MASTER - CAMELSC UCB MARKSHEET"; ws["A1"].font = Font(name=FONT, bold=True, size=12)
    ws["A2"] = fw["legal_basis"]; ws["A2"].font = Font(name=FONT, italic=True, size=9)
    ws["A3"] = "Status column: Pending = awaiting the firm's confirmation against the circular / marksheet. Columns J-L are for the signing reviewer."; ws["A3"].font = Font(name=FONT, italic=True, size=9)
    hdr = ["Id", "Component", "Parameter (official wording as encoded)", "Tier", "Kind", "Max", "Marksheet page", "Application logic", "Tool interpretation / deviation", "Verified by CA (name)", "Date", "Status / remarks"]
    for i, h in enumerate(hdr, start=1):
        c = ws.cell(5, i, h); c.font = Font(name=FONT, bold=True); c.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
    r = 6
    for comp, grp, p in iter_parameters(fw):
        vals = [p["id"], comp["name"], p["title"], p["tier"], p["kind"], p["max"], best_page(p["title"], rows), logic_text(p), interpretation(p), "", "", "Pending"]
        for i, v in enumerate(vals, start=1):
            c = ws.cell(r, i, v); c.font = Font(name=FONT, size=9); c.alignment = Alignment(wrap_text=True, vertical="top"); c.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
        r += 1
    # structural items
    extra = [
        ("WEIGHTS", "Composite", "Component weights 12/20/12/16/12/8/20", "structure", "-", "", best_page("weightage", rows), "weighted average of component marks", "", "", "", "Pending"),
        ("GRADES", "Composite", "Grade bands A >=75; B 61-74; C 51-60; D <=50 on the ROUNDED average", "structure", "-", "", best_page("grade", rows), "rounded weighted average", fw["composite"].get("grade_note", ""), "", "", "Pending"),
        ("O_DED_TRAINING", "Co-operation", "Deduct 15 marks if 1/3rd of directors, employees and officers not trained", "deduction", "-", 15, best_page("training", rows), "(directors + staff not trained)/(directors + staff) >= 1/3", "Pool = directors + officers + employees combined.", "", "", "Pending"),
        ("MRL", "Capital", "Minimum required CRAR by RBI tier", "regulatory", "-", "", "", "config/regulatory_tables.json (RBI Directions 28-11-2025)", "Tier 1 9%; Tier 2-4 12% from 31-03-2026 (10% / 11% earlier).", "", "", "Pending"),
    ]
    for vals in extra:
        for i, v in enumerate(vals, start=1):
            c = ws.cell(r, i, v); c.font = Font(name=FONT, size=9); c.alignment = Alignment(wrap_text=True, vertical="top"); c.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
        r += 1
    for i, w in enumerate([8, 18, 50, 10, 8, 6, 10, 70, 50, 16, 10, 18], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    out_path = out_path or os.path.join(ROOT, "config", "validation_master.xlsx")
    wb.save(out_path); return out_path, r - 6

if __name__ == "__main__":
    path, n = build(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"written {path} ({n} rows)")
