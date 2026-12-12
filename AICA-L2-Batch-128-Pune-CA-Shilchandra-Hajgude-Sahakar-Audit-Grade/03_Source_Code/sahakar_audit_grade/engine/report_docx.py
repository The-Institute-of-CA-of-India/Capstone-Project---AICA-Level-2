"""Word report: Audit Classification Certificate + Basis of Classification + parameter schedule. Times New Roman, black and white."""
from __future__ import annotations
import io
from typing import Dict, List, Optional
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, Cm

FONT = "Times New Roman"

def _style(doc):
    st = doc.styles["Normal"]; st.font.name = FONT; st.font.size = Pt(11)
    rpr = st.element.get_or_add_rPr(); rfonts = rpr.find('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rFonts')
    if rfonts is None:
        from docx.oxml import OxmlElement
        rfonts = OxmlElement('w:rFonts'); rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}' + attr.split(":")[1], FONT)
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21.0), Cm(29.7)
        s.left_margin = s.right_margin = Cm(2.0); s.top_margin = s.bottom_margin = Cm(2.0)

def _h(doc, text, size=13, bold=True, center=False, space_after=6):
    p = doc.add_paragraph(); run = p.add_run(text); run.bold = bold; run.font.size = Pt(size); run.font.name = FONT
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(space_after)
    return p

def _para(doc, text, italic=False, size=11, align_justify=True):
    p = doc.add_paragraph(); run = p.add_run(text); run.italic = italic; run.font.size = Pt(size); run.font.name = FONT
    if align_justify:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_after = Pt(6)
    return p

def _table(doc, header: List[str], rows: List[List], widths_cm: List[float] = None, size=9):
    t = doc.add_table(rows=1, cols=len(header)); t.style = "Table Grid"
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]; c.text = ""; r = c.paragraphs[0].add_run(str(h)); r.bold = True; r.font.size = Pt(size); r.font.name = FONT
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""; r = cells[i].paragraphs[0].add_run("" if v is None else str(v)); r.font.size = Pt(size); r.font.name = FONT
    if widths_cm:
        t.autofit = False
        for i, w in enumerate(widths_cm):
            t.columns[i].width = Cm(w)
            for cell in t.columns[i].cells:
                cell.width = Cm(w)
    doc.add_paragraph()
    return t

def build_report(session: dict, framework_path: str = None, regulatory_path: str = None) -> bytes:
    """The approval status and the mode are NOT parameters: the builder loads the framework from its file, hashes both
    configuration files, re-assesses the engagement, re-verifies the recorded approval and reads the validation status itself
    (engine.approval.fresh_assessment). Without a valid approval the report is a DRAFT; outside professional mode it carries the
    DEMONSTRATION banner and no auditor's statement or signature block."""
    from .approval import fresh_assessment, DEFAULT_FW_PATH, DEFAULT_REG_PATH
    A = fresh_assessment(session, framework_path or DEFAULT_FW_PATH, regulatory_path or DEFAULT_REG_PATH)
    narr = session.get("narrative") if isinstance(session.get("narrative"), dict) else {}
    return _render_report(A["framework"], session, A["metrics"], A["rows"], A["composite"], A["flags"], narr.get("text", ""), narr.get("source", "template"),
                          {"approved": A["approved"], "approval_reason": A["approval_reason"]}, A["mode"])

def _render_report(framework: dict, session: dict, metrics: Dict, comp_rows: List[dict], composite: dict, flags: List[dict], narrative: str, narrative_source: str,
                   approval_info: Optional[dict], mode: str) -> bytes:
    """Rendering only - private. approval_info and mode are always derived by build_report, never supplied by a caller."""
    doc = Document(); _style(doc)
    bank = session["bank"]; dec = session["decisions"]
    approved = bool(approval_info and approval_info.get("approved"))
    invalid_note = "" if (approved or session.get("stage") != "approved") else f" Approval recorded but not valid on re-verification: {(approval_info or {}).get('approval_reason', 'not re-verified')}."
    demo = mode != "professional"
    for sec in doc.sections:
        hp = sec.header.paragraphs[0]; hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        head = ("DEMONSTRATION ONLY - NOT FOR STATUTORY USE" if demo else "") + ("" if approved else ("  |  " if demo else "") + "DRAFT - NOT FOR SIGNING")
        if approved and not demo:
            head = f"Approved {session['approval'].get('at', '')[:10]} - snapshot {session['approval'].get('snapshot_hash', '')[:12]}"
        run = hp.add_run(head); run.bold = True; run.font.size = Pt(14 if (demo or not approved) else 8); run.font.name = FONT
    _h(doc, "AUDIT CLASSIFICATION OF URBAN CO-OPERATIVE BANK", 14, center=True, space_after=2)
    if demo:
        _h(doc, "DEMONSTRATION ONLY - NOT FOR STATUTORY USE. This document illustrates the application's output on fictional demonstration data" + (" with a simulated approval." if approved else "."), 10, center=True)
    if not approved:
        _h(doc, "DRAFT - NOT FOR SIGNING. Working document; the classification has not been approved by the statutory auditor." + invalid_note, 10, center=True)
    _h(doc, "(Rule 69(9) of the Maharashtra Co-operative Societies Rules, 1961 - CAMELSC model)", 10, bold=False, center=True)
    _h(doc, bank.get("name", ""), 12, center=True, space_after=2)
    _h(doc, f"Financial year {bank.get('fy', '')}  |  Position as on {bank.get('as_on', '')}", 10, bold=False, center=True, space_after=12)

    _h(doc, "1. Composite rating", 12)
    rows = [[i + 1, r["name"], f"{r['total']:.2f}", f"{r['max']:.0f}", f"{r['weight_used']:.0%}", f"{r['weighted']:.2f}"] for i, r in enumerate(composite["rows"])]
    rows.append(["", "Weighted average", "", "", f"{composite['weights_sum']:.0%}", f"{composite['weighted_average']:.2f}"])
    rows.append(["", "Rounded weighted average", "", "", "", str(composite["weighted_average_rounded"])])
    _table(doc, ["Sr.", "Component", "Marks", "Out of", "Weight", "Weighted"], rows, [1.0, 6.5, 2.0, 2.0, 2.0, 2.5])
    _para(doc, f"On the basis of the weighted average of the component ratings, the bank is classified in AUDIT CLASS '{composite['grade']}' "
               f"({composite['grade_label']}).{'' if composite['complete'] else '  PROVISIONAL: ' + str(composite['pending_count']) + ' parameter(s) remain unscored and are counted as nil.'}")

    _h(doc, "2. Basis of classification", 12)
    for para in (narrative or "").split("\n\n"):
        _para(doc, para)
    _para(doc, f"(Narrative drafted {'with AI assistance from the auditor-approved marks and rationales' if narrative_source == 'ai' else 'from the auditor-approved marks using standard templates'}; reviewed and adopted by the auditor.)", italic=True, size=9)

    _h(doc, "3. Parameter-wise schedule of marks", 12)
    for comp in framework["components"]:
        crow = next(x for x in comp_rows if x["code"] == comp["code"])
        _h(doc, f"{comp['name']} - {crow['total']:.2f} / {crow['max']:.0f}", 11)
        rows = []
        for grp in comp["groups"]:
            for p in grp["parameters"]:
                d = dec.get(p["id"]) or {}
                basis = d.get("rationale", "") or ""
                if p["tier"] == "computed" and d.get("proposed_band"):
                    mv = d.get("metric_value")
                    mvs = "" if mv is None else (f"{mv:,.2f}" if isinstance(mv, (int, float)) and mv != float("inf") else str(mv))
                    basis = (f"{p.get('metric_label', '')} {mvs}; {d.get('proposed_band')}" + (f". {basis}" if basis else ""))
                elif p["kind"] == "choice" and d.get("choice_index") is not None and p.get("options"):
                    basis = p["options"][int(d["choice_index"])]["label"] + (f". {basis}" if basis else "")
                ev = d.get("evidence_ref", "")
                rows.append([p["id"], p["title"], p["tier"][0].upper(), f"{p['max']:g}", "" if d.get("final") is None else f"{d['final']:g}", basis + (f" [Evidence: {ev}]" if ev else "")])
        _table(doc, ["Id", "Parameter", "T", "Max", "Marks", "Basis / rationale / evidence"], rows, [1.2, 6.0, 0.7, 1.0, 1.2, 7.0], size=8)
    _para(doc, "T = tier: C computed from financial inputs; E verified from records (AI may have proposed); J professional judgement of the auditor.", italic=True, size=9)

    _h(doc, "4. Consistency review", 12)
    res = session.get("flag_resolutions", {})
    if flags:
        _table(doc, ["Severity", "Parameters", "Observation", "Detail", "Auditor's resolution"],
               [[f["severity"], ", ".join(f["params"]), f["title"], f["detail"],
                 (res.get(f["key"], {}).get("status", "open") + (": " + res[f["key"]]["note"] if res.get(f["key"], {}).get("note") else "")) ] for f in flags], [1.6, 2.4, 4.0, 5.3, 4.0], size=8)
    else:
        _para(doc, "No inconsistencies between computed ratios and judgement marks were flagged.")

    if approved:
        a = session["approval"]
        _h(doc, "5. Auditor's statement", 12)
        _para(doc, "The marks for computed parameters were derived from the audited financial statements and returns of the bank using the formulae set out in the workings; "
                   "marks for evidence-based parameters were awarded after verification of the records cited; marks for judgement parameters represent our professional "
                   "judgement formed during the course of the statutory audit and are supported by the rationale recorded against each parameter. The classification "
                   "tool used is an aid to documentation and arithmetic; the classification awarded is our own opinion.")
        _para(doc, f"{'Simulated approval (demonstration mode)' if demo else 'Approval'} recorded in the working-paper file by {a.get('by')} ({a.get('designation')}) on {a.get('at')}; readiness checklist independently re-verified at export; "
                   f"framework hash {a.get('framework_hash', '')[:16]}, regulatory tables hash {a.get('regulatory_hash', '')[:16]}, snapshot hash {a.get('snapshot_hash', '')}.", italic=True, size=9)
        _para(doc, f"For {bank.get('auditor', '____________________')}\nChartered Accountants\n\n\nPartner\nMembership No. ________   Co-op. Audit Empanelment No. ________\nUDIN: ______________\nPlace: ________   Date: ________", align_justify=False)
    else:
        _h(doc, "5. Status", 12)
        _para(doc, "This is a draft working document. The auditor's statement and signature block are printed only after the classification has passed the readiness "
                   "checklist (all inputs validated, every parameter scored, every computed proposal acknowledged, every judgement mark justified, consistency flags "
                   "resolved, AI citations verified, narrative confirmed) and has been approved and locked in the application.")
    bio = io.BytesIO(); doc.save(bio); return bio.getvalue()


def build_requisition(req: dict) -> bytes:
    """Bank-specific audit information requisition (Word)."""
    doc = Document(); _style(doc)
    bank = req.get("bank", {})
    _h(doc, "STATUTORY AUDIT - INFORMATION AND DOCUMENT REQUISITION", 13, center=True, space_after=2)
    _h(doc, "(for the CAMELSC audit classification under Rule 69(9), MCS Rules, 1961)", 10, bold=False, center=True)
    _para(doc, f"To,\nThe Chief Executive Officer,\n{bank.get('name', '')}\n\nFinancial year: {bank.get('fy', '')}   Position as on: {bank.get('as_on', '')}", align_justify=False)
    _para(doc, "Kindly furnish the following information and records to enable us to complete the audit classification of the bank. Items marked as missing inputs are figures "
               "required for the computed parameters; the documents listed component-wise are required to verify the evidence-based and judgement parameters.")
    if req.get("missing_inputs"):
        _h(doc, "A. Financial inputs still required", 11)
        _table(doc, ["Sr.", "Information required"], [[i + 1, m.replace("Missing: ", "")] for i, m in enumerate(req["missing_inputs"])], [1.2, 15.0])
    _h(doc, "B. Records required, component-wise", 11)
    rows = []
    n = 0
    for blk in req.get("document_requests", []):
        for d in blk["documents"]:
            n += 1; rows.append([n, blk["component"], d])
    if rows:
        _table(doc, ["Sr.", "Component", "Document / record"], rows, [1.2, 3.5, 11.5])
    else:
        _para(doc, "No outstanding document requests - all evidence parameters carry an evidence reference.")
    _h(doc, "C. Parameters awaiting evidence", 11)
    prow = [[blk["component"], "; ".join(blk["for_parameters"])] for blk in req.get("document_requests", []) if blk["for_parameters"]]
    if prow:
        _table(doc, ["Component", "Parameters"], prow, [3.5, 12.7], size=8)
    _para(doc, "Please provide the records within seven days. Records in Marathi may be furnished as they are.\n\nFor the statutory auditors\n\n\nPartner", align_justify=False)
    bio = io.BytesIO(); doc.save(bio); return bio.getvalue()
