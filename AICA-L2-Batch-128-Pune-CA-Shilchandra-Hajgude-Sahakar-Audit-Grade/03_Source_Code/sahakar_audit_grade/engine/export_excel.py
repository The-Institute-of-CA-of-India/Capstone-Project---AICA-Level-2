"""Excel export: the classification marksheet, workings, checks and audit trail. Times New Roman, black and white."""
from __future__ import annotations
import io
from typing import Dict, List
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter

FONT = "Times New Roman"
THIN = Side(style="thin", color="000000")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

def _f(bold=False, size=10, italic=False):
    return Font(name=FONT, bold=bold, size=size, italic=italic)

def _write_row(ws, r, values, bold=False, border=True, wrap=False, size=10, italic=False):
    for c, v in enumerate(values, start=1):
        cell = ws.cell(row=r, column=c, value=v)
        cell.font = _f(bold, size, italic)
        cell.alignment = Alignment(wrap_text=wrap, vertical="top")
        if border:
            cell.border = BORDER

def _widths(ws, widths):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

_APPROVAL_INFO: dict = {}

def _status_banner(session: dict) -> str:
    info = _APPROVAL_INFO
    demo = info.get("mode", "demonstration") != "professional"
    prefix = "DEMONSTRATION ONLY - NOT FOR STATUTORY USE  |  " if demo else ""
    if info.get("approved"):
        a = session["approval"]
        return prefix + f"{'SIMULATED ' if demo else ''}APPROVED by {a.get('by')} ({a.get('designation')}) on {a.get('at')}  |  snapshot hash {a.get('snapshot_hash', '')[:16]}"
    if session.get("stage") == "approved":
        return prefix + f"DRAFT - NOT FOR SIGNING  (approval recorded but not valid on re-verification: {info.get('approval_reason', 'not re-verified')})"
    return prefix + "DRAFT - NOT FOR SIGNING  (classification not yet approved by the statutory auditor)"

def _sheet_name(comp: dict) -> str:
    return f"{comp['code']} - {comp['name'][:24]}"

def build_workbook(session: dict, framework_path: str = None, regulatory_path: str = None) -> bytes:
    """Formula-linked workbook: component totals are MAX(0,SUM()) formulas over the Final column; the composite sheet references them.
    The approval status and the mode are NOT parameters: the builder loads the framework from its file, hashes both configuration
    files, re-assesses the engagement, re-verifies the recorded approval and reads the validation status itself
    (engine.approval.fresh_assessment). Without a valid approval the workbook is a DRAFT; outside professional mode it carries
    the DEMONSTRATION banner."""
    from .approval import fresh_assessment, DEFAULT_FW_PATH, DEFAULT_REG_PATH
    A = fresh_assessment(session, framework_path or DEFAULT_FW_PATH, regulatory_path or DEFAULT_REG_PATH)
    narrative = (session.get("narrative") or {}).get("text", "") if isinstance(session.get("narrative"), dict) else ""
    return _render_workbook(A["framework"], session, A["metrics"], A["rows"], A["composite"], A["flags"], narrative,
                            {"approved": A["approved"], "approval_reason": A["approval_reason"]}, A["mode"])

def _render_workbook(framework: dict, session: dict, metrics: Dict, comp_rows: List[dict], composite: dict, flags: List[dict], narrative: str,
                     approval_info: dict, mode: str) -> bytes:
    """Rendering only - private. approval_info and mode are always derived by build_workbook, never supplied by a caller."""
    global _APPROVAL_INFO
    _APPROVAL_INFO = dict(approval_info or {}); _APPROVAL_INFO["mode"] = mode
    wb = Workbook()
    bank = session["bank"]; dec = session["decisions"]
    total_cells: Dict[str, str] = {}   # comp code -> "'Sheet'!G12"

    # ---------------- Component sheets first (so the composite can reference them)
    ws_summary = wb.active; ws_summary.title = "Composite Rating"
    for comp in framework["components"]:
        ws = wb.create_sheet(_sheet_name(comp))
        ws["A1"] = f"{comp['name'].upper()} - URBAN CO-OP. BANKS MARKSHEET"; ws["A1"].font = _f(True, 12)
        ws["A2"] = bank.get("name", ""); ws["A2"].font = _f(True)
        ws["A3"] = _status_banner(session); ws["A3"].font = _f(True, 10)
        r = 5
        _write_row(ws, r, ["Id", "Parameter", "Tier", "Max", "Metric / basis", "Proposed", "Final", "Status", "Rationale", "Evidence reference"], bold=True); r += 1
        first_data = r
        for grp in comp["groups"]:
            _write_row(ws, r, [grp["title"]] + [""] * 9, bold=True, border=False); r += 1
            for p in grp["parameters"]:
                d = dec.get(p["id"]) or {}
                basis = ""
                if p["tier"] == "computed":
                    mv = d.get("metric_value")
                    basis = f"{p.get('metric_label', '')}: {mv if mv is None else (round(mv, 2) if isinstance(mv, (int, float)) and mv != float('inf') else mv)} -> {d.get('proposed_band') or ''}"
                elif p["kind"] == "choice" and d.get("choice_index") is not None and p.get("options"):
                    basis = p["options"][int(d["choice_index"])]["label"]
                _write_row(ws, r, [p["id"], p["title"], p["tier"], p["max"], basis, d.get("proposed"), d.get("final"), d.get("status", "pending"),
                                   d.get("rationale", ""), d.get("evidence_ref", "")], wrap=True); r += 1
        crow = next(x for x in comp_rows if x["code"] == comp["code"])
        if crow["deduction"]:
            _write_row(ws, r, ["", "; ".join(crow["deduction_notes"]), "", "", "", "", -crow["deduction"], "", "", ""], bold=True); r += 1
        last_data = r - 1
        _write_row(ws, r, ["", "TOTAL (formula)", "", f"=SUM(D{first_data}:D{last_data})", "", "", f"=MAX(0,SUM(G{first_data}:G{last_data}))", f"{len(crow['pending'])} pending / {len(crow['proposed'])} proposed", "", ""], bold=True)
        total_cells[comp["code"]] = f"'{_sheet_name(comp)}'!G{r}"
        r += 1
        _write_row(ws, r, ["", "Engine total (reconciliation)", "", "", "", "", crow["total"], f'=IF(ABS(G{r-1}-G{r})<0.005,"RECONCILED","CHECK")', "", ""], italic=True)
        ws.protection.sheet = True; ws.protection.password = ""   # formulas protected; values are exported, not edited here
        _widths(ws, [7, 60, 11, 6, 42, 9, 8, 14, 45, 30])

    # ---------------- Summary (formula-linked)
    ws = ws_summary
    ws["A1"] = "AUDIT CLASSIFICATION - COMPOSITE RATING (CAMELSC)"; ws["A1"].font = _f(True, 13)
    ws["A2"] = bank.get("name", ""); ws["A2"].font = _f(True, 11)
    ws["A3"] = f"Financial year {bank.get('fy', '')}   |   As on {bank.get('as_on', '')}   |   Framework: {framework['name']}"; ws["A3"].font = _f(size=10, italic=True)
    ws["A4"] = _status_banner(session); ws["A4"].font = _f(True, 11)
    r = 6
    _write_row(ws, r, ["Sr.", "Component", "Marks obtained (linked)", "Out of", "Weight", "Weighted (formula)", "Parameters pending"], bold=True); r += 1
    first = r
    for i, row in enumerate(composite["rows"], start=1):
        _write_row(ws, r, [i, row["name"], f"={total_cells[row['code']]}", row["max"], row["weight_used"], f"=C{r}*E{r}", len(row["pending"])])
        cell = ws.cell(row=r, column=2); cell.hyperlink = f"#{total_cells[row['code']].split('!')[0]}!A1"; cell.font = Font(name=FONT, underline="single", size=10)
        r += 1
    last = r - 1
    _write_row(ws, r, ["", "Total (weighted average)", "", "", f"=SUM(E{first}:E{last})", f"=SUM(F{first}:F{last})", composite["pending_count"]], bold=True); tot_row = r; r += 1
    _write_row(ws, r, ["", "Rounded weighted average", "", "", "", f"=ROUND(F{tot_row},0)", ""], bold=True); rnd_row = r; r += 1
    gb = framework["composite"]["grade_bands"]
    grade_formula = f'=IF(F{rnd_row}>={gb[0]["min"]},"A",IF(F{rnd_row}>={gb[1]["min"]},"B",IF(F{rnd_row}>={gb[2]["min"]},"C","D")))'
    _write_row(ws, r, ["", "AUDIT CLASS AWARDED (formula)", "", "", "", grade_formula, f"Engine result: {composite['grade']} ({composite['weighted_average']})"], bold=True); r += 1
    _write_row(ws, r, ["", "Reconciliation: Excel vs engine", "", "", "", f'=IF(ABS(F{tot_row}-{composite["weighted_average"]})<0.01,"RECONCILED","CHECK")', f"engine weighted average {composite['weighted_average']}"], italic=True); r += 2
    ws.protection.sheet = True; ws.protection.password = ""
    ws.cell(row=r, column=1, value=composite["note"]).font = _f(italic=True); r += 2
    ws.cell(row=r, column=1, value="Grade bands: " + "; ".join(f"{g['grade']} = {g['label']}" for g in framework["composite"]["grade_bands"])).font = _f(); r += 1
    ws.cell(row=r, column=1, value=framework["legal_basis"]).font = _f(italic=True); r += 2
    ws.cell(row=r, column=1, value="Marks are proposed by the tool for computed parameters only; all final marks, in particular those requiring professional judgement, are the auditor's own. See 'Basis of Classification'.").font = _f(italic=True); r += 1
    ws.cell(row=r, column=1, value="Cells in columns C and F of this sheet and the TOTAL rows of the component sheets are live Excel formulas; the 'Engine result' column shows the application's own computation for reconciliation.").font = _f(italic=True)
    _widths(ws, [6, 34, 22, 10, 10, 20, 28])

    # ---------------- Metrics
    ws = wb.create_sheet("Workings")
    ws["A1"] = "TIER-1 METRICS AND WORKINGS"; ws["A1"].font = _f(True, 12)
    r = 3; _write_row(ws, r, ["Metric", "Value", "Unit", "Formula", "Working"], bold=True); r += 1
    for k, m in metrics.items():
        work = "; ".join(f"{kk}: {vv:,.2f}" if isinstance(vv, (int, float)) else f"{kk}: {vv}" for kk, vv in (m.working or {}).items())
        val = m.value if m.value != float("inf") else "infinite"
        _write_row(ws, r, [m.label, val, m.unit, m.formula, work], wrap=True); r += 1
    _widths(ws, [42, 14, 8, 60, 70])

    # ---------------- Inputs
    ws = wb.create_sheet("Inputs")
    ws["A1"] = "FINANCIAL AND STRUCTURAL INPUTS"; ws["A1"].font = _f(True, 12)
    from .inputs import FIELDS
    r = 3; _write_row(ws, r, ["Group", "Field", "Current year", "Previous year", "Unit"], bold=True); r += 1
    for f in FIELDS:
        v = session["inputs"].get(f.key, {})
        _write_row(ws, r, [f.group, f.label, v.get("CY"), v.get("PY") if "PY" in f.years else "", f.unit]); r += 1
    _widths(ws, [22, 80, 18, 18, 8])

    # ---------------- Basis narrative
    ws = wb.create_sheet("Basis of Classification")
    ws["A1"] = "BASIS OF CLASSIFICATION"; ws["A1"].font = _f(True, 12)
    r = 3
    for para in (narrative or "").split("\n\n"):
        c = ws.cell(row=r, column=1, value=para); c.font = _f(); c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[r].height = max(30, 15 * (len(para) // 110 + 1)); r += 1
    _widths(ws, [120])

    # ---------------- Checks
    ws = wb.create_sheet("Consistency checks")
    ws["A1"] = "CONSISTENCY CHECKS (RECONSIDER FLAGS)"; ws["A1"].font = _f(True, 12)
    r = 3; _write_row(ws, r, ["Severity", "Parameters", "Finding", "Detail", "Resolution", "Resolution note"], bold=True); r += 1
    res = session.get("flag_resolutions", {})
    for fl in flags:
        rr = res.get(fl["key"], {})
        _write_row(ws, r, [fl["severity"], ", ".join(fl["params"]), fl["title"], fl["detail"], rr.get("status", "open"), rr.get("note", "")], wrap=True); r += 1
    if not flags:
        ws.cell(row=r, column=1, value="No inconsistencies flagged.").font = _f(italic=True)
    _widths(ws, [10, 28, 50, 70, 12, 50])

    # ---------------- Audit trail
    ws = wb.create_sheet("Audit trail")
    ws["A1"] = "AUDIT TRAIL OF DECISIONS"; ws["A1"].font = _f(True, 12)
    r = 3; _write_row(ws, r, ["Time", "Kind", "Parameter", "Old", "New", "By", "Detail"], bold=True); r += 1
    for e in session.get("log", []):
        _write_row(ws, r, [e.get("at"), e.get("kind"), e.get("param"), str(e.get("old")), str(e.get("new")), e.get("by"), e.get("detail"), (e.get("hash") or "")[:16]], wrap=True); r += 1
    _widths(ws, [20, 14, 10, 10, 10, 10, 80, 18])
    ws.cell(row=3, column=8, value="Chain hash").font = _f(True)
    from .session_store import verify_chain
    vc = verify_chain(session)
    ws.cell(row=1, column=4, value=f"Hash chain: {'INTACT' if vc['ok'] else 'BROKEN at entry ' + str(vc.get('first_bad_seq'))} ({vc['entries']} entries)").font = _f(True)

    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()
