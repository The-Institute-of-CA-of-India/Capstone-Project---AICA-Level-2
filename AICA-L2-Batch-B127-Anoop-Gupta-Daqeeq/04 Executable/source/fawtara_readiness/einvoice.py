"""Offline e-invoice XML checker (v2.0).

Runs the official OTA PINT OM 1.0.1 validation artefacts (compiled Schematron
XSLT shipped in the OTA resource packs) on UBL invoices, credit notes,
self-billing documents and Tax Data Documents, using Saxon-HE (saxonche).
Nothing is sent anywhere: the files never leave the PC.

Verdict per file:
  Rejected                 at least one 'fatal' rule failed
  Accepted with warnings   only 'warning' rules failed
  Accepted                 no rule failed
"""

import re
import time
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

import pandas as pd
from openpyxl.styles import Font, PatternFill

from . import __version__
from .config import PINT_VERSION, RESOURCES
from .excel_rules import back_link, print_setup, sheet_link
from .security import AuditLog, file_sha256, offline_guard

XSLT = RESOURCES / "xslt"
SVRL = "{http://purl.oclc.org/dsdl/svrl}"
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FONT = Font(bold=True, color="FFFFFF")
VERDICT_FILL = {"Rejected": PatternFill("solid", fgColor="F8CBAD"),
                "Accepted with warnings": PatternFill("solid", fgColor="FFE699"),
                "Accepted": PatternFill("solid", fgColor="C6EFCE"),
                "Not checked": PatternFill("solid", fgColor="D9D9D9")}

_proc = None
_compiled = {}


def available() -> bool:
    try:
        import saxonche  # noqa: F401
        return True
    except Exception:
        return False


def _processor():
    global _proc
    if _proc is None:
        from saxonche import PySaxonProcessor
        _proc = PySaxonProcessor(license=False)
    return _proc


def _executable(path: Path):
    if path not in _compiled:
        xp = _processor().new_xslt30_processor()
        _compiled[path] = xp.compile_stylesheet(stylesheet_file=str(path))
    return _compiled[path]


def detect(xml_path: Path):
    """(document kind, folder of XSLTs) from the root element and CustomizationID."""
    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as e:
        return f"Not well-formed XML ({e})", None
    tag = root.tag.split("}")[-1]
    cust = ""
    for el in root.iter():
        if el.tag.endswith("CustomizationID"):
            cust = (el.text or "").strip()
            break
    if tag == "TaxData":
        return "Tax Data Document", XSLT / "tdd" / "trn-tdd"
    if tag not in ("Invoice", "CreditNote"):
        return f"Unsupported document ({tag})", None
    sb = "selfbilling" in cust
    kind = ("Self-billed " if sb else "") + ("invoice" if tag == "Invoice" else "credit note")
    folder = XSLT / ("selfbilling" if sb else "invoice") / ("trn-invoice" if tag == "Invoice" else "trn-creditnote")
    if "@om-1" not in cust and "om-1" not in cust:
        kind += " (CustomizationID is not PINT OM)"
    return kind[0].upper() + kind[1:], folder


def _rule_id(text, rid):
    m = re.match(r"\s*\[([A-Za-z0-9\-]+)\]", text or "")
    return m.group(1) if m else (rid or "")


def validate_file(xml_path) -> dict:
    xml_path = Path(xml_path)
    kind, folder = detect(xml_path)
    out = {"file": xml_path.name, "document": kind, "verdict": "Not checked", "fatal": 0, "warning": 0, "issues": []}
    if folder is None:
        out["issues"].append({"rule": "XML", "flag": "fatal", "message": kind, "location": ""})
        out["fatal"] = 1
        out["verdict"] = "Rejected"
        return out
    proc = _processor()
    doc = proc.parse_xml(xml_file_name=str(xml_path))
    seen = set()
    for xsl in sorted(folder.glob("*.xslt")):
        svrl = _executable(xsl).transform_to_string(xdm_node=doc)
        root = ET.fromstring(svrl.encode("utf-8"))
        for fa in root.iter(f"{SVRL}failed-assert"):
            flag = (fa.get("flag") or "fatal").lower()
            text = "".join(t.text or "" for t in fa.iter(f"{SVRL}text")).strip()
            rule = _rule_id(text, fa.get("id"))
            key = (rule, fa.get("location"), text)
            if key in seen:
                continue
            seen.add(key)
            out["issues"].append({"rule": rule, "flag": "fatal" if flag in ("fatal", "error") else "warning",
                                  "message": re.sub(r"\s+", " ", text), "location": fa.get("location") or "",
                                  "artefact": xsl.name})
    out["fatal"] = sum(1 for i in out["issues"] if i["flag"] == "fatal")
    out["warning"] = sum(1 for i in out["issues"] if i["flag"] == "warning")
    out["verdict"] = "Rejected" if out["fatal"] else ("Accepted with warnings" if out["warning"] else "Accepted")
    return out


def validate_many(paths, out_dir=None, progress=None):
    """Validate a list of XML files; optionally write the Excel report. Returns (results, report path)."""
    t0 = time.time()
    paths = [Path(p) for p in paths]
    audit = AuditLog(Path(out_dir) / "audit_log.jsonl") if out_dir else None
    results = []
    with offline_guard():
        for k, p in enumerate(paths, 1):
            try:
                results.append(validate_file(p))
            except Exception as e:                     # keep going: one bad file must not stop the batch
                results.append({"file": p.name, "document": "Error", "verdict": "Not checked", "fatal": 0,
                                "warning": 0, "issues": [{"rule": "ERROR", "flag": "fatal", "message": str(e),
                                                          "location": "", "artefact": ""}]})
            if progress:
                progress(k, len(paths))
        report = None
        if out_dir:
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            report = Path(out_dir) / f"Daqeeq_EInvoiceCheck_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
            write_report(report, results)
            audit.write("einvoice_check", files=len(paths), rejected=sum(r["verdict"] == "Rejected" for r in results),
                        output_file=report.name, output_sha256=file_sha256(report), seconds=round(time.time() - t0, 1))
    return results, report


def write_report(path, results):
    files = pd.DataFrame([{"File": r["file"], "Document": r["document"], "Verdict": r["verdict"],
                           "Fatal": r["fatal"], "Warnings": r["warning"]} for r in results])
    issues = pd.DataFrame([{"File": r["file"], "Rule": i["rule"], "Flag": i["flag"], "Message": i["message"],
                            "Location (XPath)": i["location"], "Artefact": i.get("artefact", "")}
                           for r in results for i in r["issues"]],
                          columns=["File", "Rule", "Flag", "Message", "Location (XPath)", "Artefact"])
    nf, ni = len(files) + 1, len(issues) + 1
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        pd.DataFrame().to_excel(w, sheet_name="Summary")
        for name, df, widths, last in (("Files", files, (44, 34, 24, 8, 10), "E"),
                                       ("Issues", issues, (36, 16, 9, 110, 60, 38), "F")):
            df.to_excel(w, sheet_name=name, index=False)
            ws = w.sheets[name]
            for c in ws[1]:
                c.fill, c.font = HEAD_FILL, HEAD_FONT
            for col, wd in zip("ABCDEF", widths):
                ws.column_dimensions[col].width = wd
            ws.freeze_panes = "A2"
            if len(df):
                ws.auto_filter.ref = f"A1:{last}{len(df) + 1}"
            print_setup(ws, landscape=True, last_col=last, last_row=len(df) + 1)
            back_link(ws)
        from openpyxl.styles import Alignment
        wi = w.sheets["Issues"]
        for row in wi.iter_rows(min_row=2, max_row=ni):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        ws = w.sheets["Files"]
        for i in range(2, nf + 1):
            c = ws.cell(row=i, column=3)
            if c.value in VERDICT_FILL:
                c.fill = VERDICT_FILL[c.value]
            # live count of issues for this file, as a cross-check of the Fatal + Warnings columns
            ws.cell(row=i, column=6, value=f'=COUNTIF(Issues!$A$2:$A${max(ni, 2)},A{i})')
        ws.cell(row=1, column=6, value="Issues (formula)").font = HEAD_FONT
        ws.cell(row=1, column=6).fill = HEAD_FILL
        ws.column_dimensions["F"].width = 16

        s = w.sheets["Summary"]
        s["A1"] = "E-invoice XML check (offline)"
        s["A1"].font = Font(bold=True, size=14, color="1F3864")
        s["A2"] = f"Rules: {PINT_VERSION}"
        s["A3"] = f"Engine {__version__}   Run {datetime.now():%Y-%m-%d %H:%M}   Files are checked on this PC only."
        s["A5"], s["B5"], s["C5"] = "Measure", "Count", "Open"
        for c in s[5]:
            c.fill, c.font = HEAD_FILL, HEAD_FONT
        rows = [("Files checked", f"=COUNTA(Files!$A$2:$A${max(nf, 2)})", "Files"),
                ("Accepted", f'=COUNTIF(Files!$C$2:$C${max(nf, 2)},"Accepted")', "Files"),
                ("Accepted with warnings", f'=COUNTIF(Files!$C$2:$C${max(nf, 2)},"Accepted with warnings")', "Files"),
                ("Rejected", f'=COUNTIF(Files!$C$2:$C${max(nf, 2)},"Rejected")', "Files"),
                ("Fatal rule failures", f'=COUNTIF(Issues!$C$2:$C${max(ni, 2)},"fatal")', "Issues"),
                ("Warnings", f'=COUNTIF(Issues!$C$2:$C${max(ni, 2)},"warning")', "Issues")]
        for k, (lab, f, tgt) in enumerate(rows, 6):
            s.cell(row=k, column=1, value=lab)
            s.cell(row=k, column=2, value=f)
            sheet_link(s.cell(row=k, column=3), tgt, text="Open")
        s.cell(row=13, column=1, value="Verdict: Rejected = at least one fatal rule failed; the OTA platform would "
                                       "refuse the document. Fix the master data field named in the message, then re-issue.")
        s.column_dimensions["A"].width, s.column_dimensions["B"].width, s.column_dimensions["C"].width = 30, 10, 10
        print_setup(s, landscape=True, title_rows=None, last_col="C", last_row=13)
