"""Fresh vendor and own-entity sample files for user testing, each with an answer key.

    python tools/make_user_samples.py OUT_DIR VENDOR_CSV VENDOR_TRUTH
"""
import random
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fawtara_readiness.catalogue import CATALOGUE  # noqa: E402
from fawtara_readiness.excel_rules import print_setup, sheet_link  # noqa: E402

OUT, VSRC, VGT = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
OUT.mkdir(parents=True, exist_ok=True)
rng = random.Random(2027)
HF, HFont = PatternFill("solid", fgColor="1F3864"), Font(bold=True, color="FFFFFF")
TEXT = {"VAT Number", "CR Number", "Identifier Value", "Post Code", "Phone", "IBAN"}


def write_input(path, sheet, df):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(list(df.columns))
    for c in ws[1]:
        c.fill, c.font = HF, HFont
    for row in df.itertuples(index=False):
        ws.append([("" if pd.isna(v) else v) for v in row])
    for j, col in enumerate(df.columns, 1):
        letter = ws.cell(1, j).column_letter
        ws.column_dimensions[letter].width = min(max(12, len(col) + 3, int(df[col].astype(str).str.len().quantile(.9)) + 2), 42)
        if col in TEXT:
            for r in range(2, len(df) + 2):
                ws.cell(r, j).number_format = "@"
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    print_setup(ws, landscape=True, last_col=ws.cell(1, len(df.columns)).column_letter, last_row=len(df) + 1)
    wb.save(path)


def answer_key(path, truth, n_records, title, src_name):
    """truth: DataFrame [row in file, party code, party name, code]. Summary uses live COUNTIF formulas."""
    wb = Workbook()
    s = wb.active
    s.title = "Summary"
    d = wb.create_sheet("Planted errors")
    hdr = ["Row in test file", "Party code", "Party name", "Error code", "Severity", "Error", "Official rule"]
    d.append(hdr)
    for r in truth.itertuples(index=False):
        e = CATALOGUE[r.code]
        d.append([r.row, r.party, r.name, r.code, e.severity, e.title, e.rule_ref])
    for c in d[1]:
        c.fill, c.font = HF, HFont
    for col, w in zip("ABCDEFG", (10, 16, 36, 10, 10, 60, 28)):
        d.column_dimensions[col].width = w
    d.freeze_panes = "A2"
    n = len(truth) + 1
    d.auto_filter.ref = f"A1:G{n}"
    print_setup(d, landscape=True, last_col="G", last_row=n)
    sheet_link(d.cell(1, 9), "Summary", text="Back to Summary")

    s["A1"] = title
    s["A1"].font = Font(bold=True, size=14, color="1F3864")
    s["A2"] = f"Test file: {src_name}   Records: {n_records}"
    s["A3"] = "Compare with the app's report: each code's count here should match the app's findings for that code."
    s.append([])
    s.append(["Error code", "Error", "Severity", "Planted (formula)", "Open"])
    for c in s[5]:
        c.fill, c.font = HF, HFont
    codes = sorted(truth["code"].unique())
    for k, code in enumerate(codes, 6):
        e = CATALOGUE[code]
        s.cell(k, 1, code)
        s.cell(k, 2, e.title)
        s.cell(k, 3, e.severity)
        s.cell(k, 4, f"=COUNTIF('Planted errors'!$D$2:$D${max(n, 2)},A{k})")
        sheet_link(s.cell(k, 5), "Planted errors", "A1", "Open list")
    t = 6 + len(codes)
    s.cell(t, 1, "Total planted errors").font = Font(bold=True)
    s.cell(t, 4, f"=SUM(D6:D{t - 1})").font = Font(bold=True)
    s.cell(t + 1, 1, "Records with at least one planted error")
    s.cell(t + 1, 4, f"=SUMPRODUCT(1/COUNTIF('Planted errors'!$A$2:$A${max(n, 2)},'Planted errors'!$A$2:$A${max(n, 2)}))")
    s.cell(t + 3, 1, "Not counted here: LIF-01 dormant records (depend on the As-of date) and DUP-02 probable "
                     "duplicates the engine may find among similar names. Set As-of date to 25-Nov-2026.")
    for col, w in zip("ABCDE", (14, 62, 10, 18, 11)):
        s.column_dimensions[col].width = w
    print_setup(s, landscape=True, title_rows=None, last_col="E", last_row=t + 3)
    wb.save(path)


# ---------------------------------------------------------------- vendor sample: 500 rows, every vendor code
v = pd.read_csv(VSRC, dtype=str, keep_default_na=False)
gt = pd.read_csv(VGT)
v.insert(0, "record_id", [f"R{i + 1:06d}" for i in range(len(v))])
pick = []
for code, g in gt.groupby("code"):
    ids = list(g["record_id"])
    if code in ("VND-05", "DUP-01", "DUP-03"):
        key = {"VND-05": "IBAN", "DUP-01": "Supplier Name", "DUP-03": "Supplier Name"}[code]
        for rid in rng.sample(ids, min(6, len(ids))):
            val = v.loc[v["record_id"] == rid, key].iloc[0]
            pick += list(v.loc[v[key] == val, "record_id"])
    else:
        pick += rng.sample(ids, min(14, len(ids)))
gt_ids = set(gt["record_id"])
clean = [r for r in v["record_id"] if r not in gt_ids]
pick = list(dict.fromkeys(pick))
pick = pick + rng.sample(clean, max(0, 500 - len(pick)))
vs = v[v["record_id"].isin(pick[:500])].reset_index(drop=True)
truth = gt[gt["record_id"].isin(vs["record_id"])]
# group codes count only when another member of the same group is also in the sample
from fawtara_readiness.normalise import name_key  # noqa: E402
vs["_nk"] = vs["Supplier Name"].map(name_key)
vs["_ib"] = vs["IBAN"].str.replace(" ", "").str.upper()
grp_key = {"DUP-01": "_nk", "DUP-03": "_nk", "VND-05": "_ib"}
keep = []
for t in truth.itertuples(index=False):
    if t.code in grp_key:
        col = grp_key[t.code]
        val = vs.loc[vs["record_id"] == t.record_id, col].iloc[0]
        peers = set(vs.loc[(vs[col] == val) & (vs["record_id"] != t.record_id), "record_id"])
        keep.append(bool(val) and bool(peers & set(truth.loc[truth["code"] == t.code, "record_id"])))
    else:
        keep.append(True)
truth = truth[keep]
# VND-07 is defined by the data: active, no IBAN, used (or created, if never used) in the 3 years to 25-Nov-2026
recent = vs["Last Transaction Date"].where(vs["Last Transaction Date"] != "", vs["Created Date"]) >= "2023-11-25"
nob = vs[(vs["Status"] == "Active") & (vs["IBAN"] == "") & recent]["record_id"]
truth = pd.concat([truth[truth["code"] != "VND-07"], pd.DataFrame({"record_id": nob, "code": "VND-07"})])
vs = vs.drop(columns=["_nk", "_ib"])
# group-based codes only count when the whole group made it into the sample
pos = {rid: i + 2 for i, rid in enumerate(vs["record_id"])}
vt = pd.DataFrame({"row": truth["record_id"].map(pos), "party": truth["record_id"].map(dict(zip(vs.record_id, vs["Supplier Code"]))),
                   "name": truth["record_id"].map(dict(zip(vs.record_id, vs["Supplier Name"]))), "code": truth["code"]})
vs = vs.drop(columns=["record_id"])
vfile = OUT / "Vendor_Master_Sample_500.xlsx"
write_input(vfile, "Vendor Master", vs)

# ---------------------------------------------------------------- own-entity sample: 12 companies, 10 planted errors
base = dict(Country="OM", Zone="MO", **{"Identifier Type": "", "Identifier Value": "", "Party Type": "Registered Business",
                                        "Governorate": "Muscat", "City": "Muscat", "Address Line 1": "Way 3011, Building 120",
                                        "Address Line 2": "Al Khuwair, Block 230", "Address Line 3": "PO Box 1500",
                                        "Post Code": "133", "Status": "Active"})
cos = [("OPCO-TRADING", "Al Waha Group Trading LLC", "شركة مجموعة الواحة للتجارة"),
       ("OPCO-CONTRACTING", "Al Waha Contracting LLC", "شركة الواحة للمقاولات"),
       ("OPCO-FOODS", "Al Waha Foods SAOC", "شركة الواحة للأغذية"),
       ("OPCO-AUTO", "Al Waha Motors LLC", "شركة الواحة للسيارات"),
       ("OPCO-HEALTH", "Al Waha Healthcare SPC", "شركة الواحة للرعاية الصحية"),
       ("OPCO-LOGISTICS", "Al Waha Logistics LLC", "شركة الواحة للخدمات اللوجستية"),
       ("OPCO-SOHAR", "Al Waha Sohar Industries FZC", "شركة الواحة صحار للصناعات"),
       ("OPCO-DUQM", "Al Waha Duqm Marine LLC", "شركة الواحة الدقم البحرية"),
       ("OPCO-SALALAH", "Al Waha Salalah Trading LLC", "شركة الواحة صلالة للتجارة"),
       ("OPCO-PROPERTY", "Al Waha Properties SAOC", "شركة الواحة للعقارات"),
       ("OPCO-TECH", "Al Waha Technology LLC", "شركة الواحة للتقنية"),
       ("OPCO-HOLDING", "Al Waha Holding SAOG", "شركة الواحة القابضة")]
rows = []
for k, (ent, nm, ar) in enumerate(cos):
    rows.append({"Entity": ent, "Legal Name": nm, "Arabic Name": ar, "VAT Number": f"OM11009{k + 1:05d}",
                 "CR Number": str(1095000 + k), **base, "Phone": f"+968 2440{k:04d}",
                 "Email": f"finance.{ent.split('-')[1].lower()}@alwaha-group.om"})
o = pd.DataFrame(rows)
o.loc[6, ["Zone", "City", "Governorate", "Post Code", "Identifier Type", "Identifier Value"]] = ["SHRFZ", "Sohar", "North Al Batinah", "322", "SZLN", "SH-40412"]
o.loc[7, ["Zone", "City", "Governorate", "Post Code"]] = ["SEZAD", "Duqm", "Al Wusta", "701"]   # no SZLN
o.loc[8, ["City", "Governorate", "Post Code"]] = ["Salalah", "Dhofar", "211"]
plant = [(1, "VAT Number", "OM110090002", "VAT-02"),            # 11 characters (IBR-003-OM)
         (2, "Phone", "", "CON-04"),                             # seller telephone (IBR-011-OM)
         (3, "Address Line 3", "", "ADR-05"),                    # seller address (IBR-010-OM)
         (4, "Post Code", "", "ADR-06"),
         (5, "VAT Number", "", "VAT-01"),                        # seller VATIN (IBR-006-OM)
         (7, "Identifier Type", "", "ADR-07"),                   # SEZAD without SZLN (IBR-151-OM)
         (8, "Zone", "Free Zone", "ADR-02"),                     # not a CL-13-OM code
         (9, "VAT Number", "OM 1100 900010", "VAT-06"),          # formatting only
         (10, "Email", "finance at alwaha-group.om", "CON-01"),
         (11, "Legal Name", "Al Waha Holding SAOG (OLD)", "NAM-05")]
for i, col, val, _ in plant:
    o.loc[i, col] = val
ot = pd.DataFrame({"row": [i + 2 for i, *_ in plant], "party": [o.loc[i, "Entity"] for i, *_ in plant],
                   "name": [o.loc[i, "Legal Name"] for i, *_ in plant], "code": [c for *_, c in plant]})
cols = ["Entity", "Legal Name", "Arabic Name", "VAT Number", "CR Number", "Party Type", "Country", "Zone", "Identifier Type",
        "Identifier Value", "Governorate", "City", "Address Line 1", "Address Line 2", "Address Line 3", "Post Code",
        "Phone", "Email", "Status"]
ofile = OUT / "Own_Entity_Master_Sample_12.xlsx"
write_input(ofile, "Own Entities", o[cols])

answer_key(OUT / "Vendor_Master_Sample_500_ANSWER_KEY.xlsx", vt, len(vs), "Vendor sample: planted errors", vfile.name)
answer_key(OUT / "Own_Entity_Master_Sample_12_ANSWER_KEY.xlsx", ot, len(o), "Own-entity sample: planted errors", ofile.name)
print(len(vs), "vendor rows,", len(vt), "planted;", len(o), "own entities,", len(ot), "planted")
