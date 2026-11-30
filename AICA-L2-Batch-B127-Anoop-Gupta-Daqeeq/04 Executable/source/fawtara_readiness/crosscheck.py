"""Customer-vendor cross-check (v2.0).

Finds parties that sit in both the customer and the vendor master, matched on
VATIN first, then CR number, then legal name. A match is not an error on its
own (contra and netting are common), but conflicting identifiers between the
two copies will make one side of the e-invoice flow reject. Group companies
trading with each other must carry an intercompany code on both sides.

Output: Excel workbook with live COUNTIF summary, links and print set-up.
"""

import time
from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl.styles import Font, PatternFill
from rapidfuzz import fuzz

from . import __version__
from .checks import prepare
from .excel_rules import back_link, print_setup, sheet_link
from .loader import load_master
from .security import AuditLog, Pseudonymiser, file_sha256, load_or_create_key, mask_identifier, offline_guard

HEAD_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FONT = Font(bold=True, color="FFFFFF")

ISSUES = [
    ("VATIN differs", "Same party, different VAT numbers in the two masters. One side of every invoice will carry the wrong VATIN."),
    ("VATIN missing on one side", "The VATIN is held in one master only. Copy the verified number across."),
    ("Name differs", "Same VATIN or CR but the legal names do not match. Align to the name on the OTA VATIN record."),
    ("Intercompany code missing", "Group company found without an intercompany code. Eliminations and netting will break."),
    ("Both customer and supplier", "No conflict. Confirm contra / netting and any self-billing agreement."),
]


def _side(p):
    cols = ["record_id", "entity", "customer_code", "name_en", "_vatin", "cr_number", "_key", "intercompany"]
    return p[cols].copy()


def match(cust: pd.DataFrame, vend: pd.DataFrame, group_vatins=()) -> pd.DataFrame:
    c, v = _side(cust), _side(vend)
    group_vatins = (set(group_vatins) | set(v.loc[v["intercompany"] != "", "_vatin"])
                    | set(c.loc[c["intercompany"] != "", "_vatin"])) - {""}
    c = c.rename(columns=lambda x: "c_" + x.lstrip("_"))
    v = v.rename(columns=lambda x: "v_" + x.lstrip("_"))
    rows, seen = [], set()
    for basis, k in (("VATIN", "vatin"), ("CR number", "cr_number"), ("Legal name", "key")):
        m = c[c["c_" + k] != ""].merge(v[v["v_" + k] != ""], left_on="c_" + k, right_on="v_" + k)
        for r in m.to_dict("records"):
            pair = (r["c_record_id"], r["v_record_id"])
            if pair in seen:
                continue
            seen.add(pair)
            vc, vv = r["c_vatin"], r["v_vatin"]
            issues = []
            if vc and vv and vc != vv:
                issues.append("VATIN differs")
            elif bool(vc) != bool(vv):
                issues.append("VATIN missing on one side")
            if fuzz.token_set_ratio(r["c_key"], r["v_key"]) < 90:
                issues.append("Name differs")
            if (vc in group_vatins or vv in group_vatins) and not (r["v_intercompany"] and r["c_intercompany"]):
                issues.append("Intercompany code missing")
            rows.append({
                "Match basis": basis, "Issue": "; ".join(issues) or "Both customer and supplier",
                "Action": "Review" if issues else "Info",
                "Customer entity": r["c_entity"], "Customer code": r["c_customer_code"], "Customer name": r["c_name_en"],
                "Customer VATIN": vc, "Customer CR": r["c_cr_number"],
                "Vendor entity": r["v_entity"], "Vendor code": r["v_customer_code"], "Vendor name": r["v_name_en"],
                "Vendor VATIN": vv, "Vendor CR": r["v_cr_number"],
                "Intercompany code": r["v_intercompany"] or r["c_intercompany"],
                "Customer record": r["c_record_id"], "Vendor record": r["v_record_id"],
            })
    return pd.DataFrame(rows)


def run_crosscheck(customer_file, vendor_file, out_dir, mask=False, own_file=None, as_of=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    audit = AuditLog(out_dir / "audit_log.jsonl")
    t0 = time.time()
    with offline_guard():
        audit.write("crosscheck_started", customer_file=Path(customer_file).name, vendor_file=Path(vendor_file).name,
                    customer_sha256=file_sha256(customer_file), vendor_sha256=file_sha256(vendor_file), version=__version__)
        cust = prepare(load_master(customer_file)[0], as_of)
        vend = prepare(load_master(vendor_file)[0], as_of)
        group = []
        if own_file:
            group = list(prepare(load_master(own_file)[0], as_of)["_vatin"])
        res = match(cust, vend, group)
        if mask and not res.empty:
            ps = Pseudonymiser(load_or_create_key(Path.home() / ".fawtara_readiness" / "pseudonym.key"))
            for col in ("Customer VATIN", "Customer CR", "Vendor VATIN", "Vendor CR"):
                res[col] = res[col].map(mask_identifier)
            for col in ("Customer name", "Vendor name"):
                res[col] = res[col].map(lambda v: ps.token(v, "NAME"))
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out = out_dir / f"Daqeeq_CrossCheck_{stamp}{'_MASKED' if mask else '_CONFIDENTIAL'}.xlsx"
        _write(out, res, len(cust), len(vend), Path(customer_file).name, Path(vendor_file).name, mask)
        audit.write("crosscheck_completed", matches=len(res), output_file=out.name, output_sha256=file_sha256(out),
                    seconds=round(time.time() - t0, 1))
    return {"output": out, "matches": len(res), "review": int((res["Action"] == "Review").sum()) if len(res) else 0,
            "df": res, "seconds": round(time.time() - t0, 1)}


def _write(path, res, n_c, n_v, cf, vf, mask):
    cols = ["Match basis", "Issue", "Action", "Customer entity", "Customer code", "Customer name", "Customer VATIN",
            "Customer CR", "Vendor entity", "Vendor code", "Vendor name", "Vendor VATIN", "Vendor CR",
            "Intercompany code", "Customer record", "Vendor record"]
    res = res.reindex(columns=cols) if len(res) else pd.DataFrame(columns=cols)
    n = len(res) + 1
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        pd.DataFrame().to_excel(w, sheet_name="Summary")
        res.to_excel(w, sheet_name="Matches", index=False)
        ws = w.sheets["Matches"]
        for c in ws[1]:
            c.fill, c.font = HEAD_FILL, HEAD_FONT
        ws.freeze_panes = "A2"
        if len(res):
            ws.auto_filter.ref = f"A1:P{n}"
        for col, wd in zip("ABCDEFGHIJKLMNOP", (11, 34, 9, 18, 13, 36, 15, 11, 18, 13, 36, 15, 11, 14, 11, 11)):
            ws.column_dimensions[col].width = wd
        print_setup(ws, landscape=True, last_col="P", last_row=n)
        back_link(ws)

        s = w.sheets["Summary"]
        s["A1"] = "Customer-vendor cross-check"
        s["A1"].font = Font(bold=True, size=14, color="1F3864")
        s["A2"] = f"Customer master: {cf} ({n_c:,} records)   Vendor master: {vf} ({n_v:,} records)"
        s["A3"] = "Output: " + ("Masked (shareable)" if mask else "Confidential (internal use only)") + \
                  f"   Engine {__version__}   Run {datetime.now():%Y-%m-%d %H:%M}"
        s["A5"], s["B5"], s["C5"], s["D5"] = "Issue", "Matches", "Meaning", "Open"
        for c in s[5]:
            c.fill, c.font = HEAD_FILL, HEAD_FONT
        r = 6
        for issue, meaning in ISSUES:
            s.cell(row=r, column=1, value=issue)
            s.cell(row=r, column=2, value=f'=COUNTIF(Matches!$B$2:$B${max(n, 2)},"*{issue}*")')
            s.cell(row=r, column=3, value=meaning)
            sheet_link(s.cell(row=r, column=4), "Matches", "A1", "Open list")
            r += 1
        s.cell(row=r, column=1, value="Total matched pairs").font = Font(bold=True)
        s.cell(row=r, column=2, value=f'=COUNTA(Matches!$A$2:$A${max(n, 2)})').font = Font(bold=True)
        s.cell(row=r + 1, column=1, value="Pairs to review")
        s.cell(row=r + 1, column=2, value=f'=COUNTIF(Matches!$C$2:$C${max(n, 2)},"Review")')
        s.cell(row=r + 3, column=1, value="Formulas count the Matches sheet live: filter the Issue column there to "
                                          "see the records behind each number.")
        s.column_dimensions["A"].width, s.column_dimensions["B"].width = 30, 10
        s.column_dimensions["C"].width, s.column_dimensions["D"].width = 90, 12
        print_setup(s, landscape=True, title_rows=None, last_col="D", last_row=r + 3)
