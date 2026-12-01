"""Builds Facility360_Demo.html (single self-contained file) and the demo master files.
   python build_geo.py   (once; needs /tmp/geo/taluk.geojson)   ->  goa_geo.json
   python build.py                                              ->  ../../Facility360_Demo.html, ../../demo_files/*"""
import json, sys, calendar, datetime as dt
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT.parent
sys.path.insert(0, str(ROOT))
from fm import geo
B, TU = ROOT / "data/base", ROOT / "data/test_uploads"
rd = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)
sites = rd(B / "sites.csv")
sites["start_month"] = sites.site_id.map({"S03": "2026-04"}).fillna("2025-12")
emp = pd.concat([rd(B / "employees.csv"), rd(TU / "2_employee_joiners_leavers_2026-12.csv")]).drop_duplicates("emp_id", keep="last")
att = pd.concat([rd(B / "attendance.csv"), rd(TU / "1_attendance_2026-12.csv")])
cons = pd.concat([rd(B / "consumption.csv"), rd(TU / "3_consumption_2026-12.csv")])
cmp_ = pd.concat([rd(B / "complaints.csv"), rd(TU / "4_complaints_2026-12.csv")])
fin = pd.concat([rd(B / "financials.csv"), rd(TU / "5_financials_2026-12.csv")])
att["month"] = att.work_date.str[:7]
att["ot"] = att.ot_hours.astype(float)
mus = att.groupby(["emp_id", "site_id", "month"]).agg(days_present=("status", lambda s: int((s == "P").sum())), days_absent=("status", lambda s: int((s == "A").sum())),
                                                      days_leave=("status", lambda s: int((s == "L").sum())), ot_hours=("ot", lambda s: round(float(s.sum()), 1))).reset_index()
MONTHS = sorted(mus.month.unique())
COLS = dict(attendance_summary=["emp_id", "site_id", "month", "days_present", "days_absent", "days_leave", "ot_hours"],
            employees=["emp_id", "site_id", "emp_name", "designation", "join_date", "exit_date", "exit_reason"],
            consumption=["site_id", "month", "item", "unit", "qty_used", "std_qty", "unit_cost"],
            complaints=["complaint_id", "site_id", "category", "severity", "opened_at", "closed_at", "sla_hours"],
            financials=["site_id", "month", "invoice_amount", "labour_cost", "other_direct"],
            sites=["site_id", "site_name", "industry", "locality", "contracted_hc", "rate_per_head", "fixed_fee", "sla_target", "start_month"])

def pack(m):
    e = emp.copy()
    jm, xm = e.join_date.str[:7], e.exit_date.str[:7]
    e = e[(jm == m) | (xm == m)].copy()
    later = e.exit_date.str[:7] > m                       # exit not yet known when this month's pack was prepared
    e.loc[later, ["exit_date", "exit_reason"]] = ""
    return dict(attendance_summary=mus[mus.month == m], employees=e, consumption=cons[cons.month == m],
                complaints=cmp_[cmp_.opened_at.str[:7] == m], financials=fin[fin.month == m])

def compact(df, kind):
    return dict(cols=COLS[kind], rows=df[COLS[kind]].astype(str).values.tolist())

packs = {m: {k: compact(v, k) for k, v in pack(m).items()} for m in MONTHS}
# ---------- demo files on disk (what the presenter uploads)
DF = OUT / "demo_files"
DF.mkdir(exist_ok=True)
for f in DF.glob("*"):
    f.unlink()
def xl(path, sheets):
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df[COLS[name]].to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            for i, c in enumerate(COLS[name]):
                ws.column_dimensions[chr(65 + i)].width = max(12, len(c) + 2)
base_m = [m for m in MONTHS if m <= "2026-11"]
allp = {m: pack(m) for m in MONTHS}
mst = {k: pd.concat([allp[m][k] for m in base_m]) for k in ["attendance_summary", "employees", "consumption", "complaints", "financials"]}
mst["employees"] = mst["employees"].drop_duplicates("emp_id", keep="last")      # one row per employee, latest status
xl(DF / "00_Master_12_months_Dec2025-Nov2026.xlsx", dict(sites=sites, **mst))
for i, m in enumerate(MONTHS, 1):
    xl(DF / f"{i:02d}_Monthly_pack_{m}.xlsx", allp[m])
(TU / "7_attendance_2026-12_with_errors.csv").exists() and (DF / "99_Attendance_Dec2026_with_6_errors.csv").write_text((TU / "7_attendance_2026-12_with_errors.csv").read_text())
(DF / "README.md").write_text(f"""# Facility360 demo files

| File | Use |
|---|---|
| 00_Master_12_months_Dec2025-Nov2026.xlsx | One workbook, 6 sheets (sites + 12 months of attendance summary, joiners/leavers, consumption, complaints, financials) |
| 01-12_Monthly_pack_YYYY-MM.xlsx | One month each, Dec 2025 to Nov 2026 - import Apr, May, Jun ... to show the trends build up |
| 13_Monthly_pack_2026-12.xlsx | "Next month" - shows a new month arriving after the 12-month history |
| 99_Attendance_Dec2026_with_6_errors.csv | Validation demo: 6 bad rows are rejected with reasons |

Suggested demo: Import Data -> "Start empty" -> load packs Apr..Nov (or the 12-month master) -> Trends & Comparison tab.
All data are fictional. Amounts INR ex-GST.
""")
data = dict(sites=json.loads(sites.to_json(orient="records")), packs=packs, base_months=base_m,
            loc={k: dict(taluka=v[0], lat=v[1], lon=v[2]) for k, v in geo.LOCALITIES.items()},
            geo=json.loads((Path(__file__).parent / "goa_geo.json").read_text()), ai=json.loads((Path(__file__).parent / "ai_data.json").read_text()))
errs = (TU / "7_attendance_2026-12_with_errors.csv").read_text()
sheetjs = Path("/tmp/sheetjs/package/dist/xlsx.full.min.js").read_text()
html = (Path(__file__).parent / "template.html").read_text()
html = html.replace("/*SHEETJS*/", sheetjs).replace("/*DATA*/null", json.dumps(data, separators=(",", ":"))).replace("/*ERRFILE*/null", json.dumps(errs))
out = OUT / "Facility360_Demo.html"
out.write_text(html)
print(out, f"{out.stat().st_size/1e6:.2f} MB;", len(MONTHS), "months; demo files:", len(list(DF.glob('*'))))
