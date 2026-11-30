"""Builds the test pack: a 300-row quick-test master and a VATIN check list."""
import random
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fawtara_readiness.excel_rules import print_setup, sheet_link  # noqa: E402

OUT = Path("sample_data/test_pack")
OUT.mkdir(parents=True, exist_ok=True)
rng = random.Random(7)

src = pd.read_csv("sample_data/customer_master_30k.csv", dtype=str, keep_default_na=False)
gt = pd.read_csv("sample_data/ground_truth_30k.csv")
src.insert(0, "record_id", [f"R{i + 1:06d}" for i in range(len(src))])
picked = []
for code, grp in gt.groupby("code"):
    picked += rng.sample(list(grp["record_id"]), min(10, len(grp)))
dup_ids = set(gt.loc[gt["code"].isin(["DUP-01", "DUP-02"]), "record_id"])
gt_ids = set(gt["record_id"])
clean = [r for r in src["record_id"] if r not in gt_ids]
# complete duplicate pairs/groups so duplicate rules can fire
comp = []
for code in ("DUP-01", "DUP-02", "DUP-03"):
    for rid in rng.sample(sorted(gt.loc[gt["code"] == code, "record_id"]), 8):
        row = src.loc[src["record_id"] == rid].iloc[0]
        same = src[((src["Entity"] == row["Entity"]) & (src["VAT Number"] == row["VAT Number"]) & (row["VAT Number"] != ""))
                   | (src["Customer Name"] == row["Customer Name"])]
        comp += list(same["record_id"])[:4]
picked = list(dict.fromkeys(comp + picked + rng.sample(clean, 60)))[:300]
quick = src[src["record_id"].isin(picked)].drop(columns=["record_id"])

hdr_fill, hdr_font = PatternFill("solid", fgColor="1F3864"), Font(color="FFFFFF", bold=True)


def write_sheet(ws, df):
    ws.append(list(df.columns))
    for r in df.itertuples(index=False):
        ws.append(list(r))
    for c in ws[1]:
        c.fill, c.font = hdr_fill, hdr_font
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 18
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.number_format = "@"


wb = Workbook()
ws = wb.active
ws.title = "Customer Master"
write_sheet(ws, quick)
print_setup(ws, landscape=True)
wb.save(OUT / "01_quick_test_300_rows.xlsx")

vat = pd.DataFrame([
    ("OM1100012379", "Bank Muscat SAOG", "TEST", "Valid format", "Public example: should return a registered name"),
    ("OM1100000300", "Public example VATIN", "TEST", "Valid format", "Public example used in lookup guides"),
    ("om 1100 012379", "Bank Muscat SAOG (badly typed)", "TEST", "Valid after cleaning", "Same as row 1 once cleaned"),
    ("OM110001237", "Short number", "TEST", "Length 11 (expected 12: OM + 10 digits, IBR-003-OM)", "Do not look up: fix first"),
    ("OM0000000000", "Dummy number", "TEST", "Dummy / placeholder", "Do not look up"),
    ("1100012379", "Missing OM prefix", "TEST", "Must start with OM", "Do not look up"),
    ("OM11000O2379", "Letter O instead of zero", "TEST", "Invalid characters", "Do not look up"),
] + [(v, n, e, "Valid format", "Synthetic number: may show no record or an unrelated company")
     for v, n, e in src[src["VAT Number"].str.match(r"^OM\d{10}$") & ~src["VAT Number"].isin(["OM0000000000", "OM1111111111", "OM1234567890"])].sample(13, random_state=3)[["VAT Number", "Customer Name", "Entity"]].itertuples(index=False)],
    columns=["VAT Number", "Customer Name", "Entity", "Expected format result", "What to expect on OTA"])

wb = Workbook()
ws = wb.active
ws.title = "VAT List"
write_sheet(ws, vat)
n = len(vat) + 1
ws["F1"], ws["G1"] = "Format OK (formula)", "Cleaned VATIN (formula)"
for c in (ws["F1"], ws["G1"]):
    c.fill, c.font = hdr_fill, hdr_font
for i in range(2, n + 1):
    ws[f"G{i}"] = f'=UPPER(SUBSTITUTE(SUBSTITUTE(A{i}," ",""),"-",""))'
    ws[f"F{i}"] = f'=AND(LEFT(G{i},2)="OM",LEN(G{i})=12,ISNUMBER(--MID(G{i},3,10)),G{i}<>"OM0000000000")'
ws.column_dimensions["B"].width = 34
ws.column_dimensions["E"].width = 52
ws.column_dimensions["F"].width = 20
ws.column_dimensions["G"].width = 22
print_setup(ws, landscape=True, last_col="G", last_row=n)
s = wb.create_sheet("Summary")
s["A1"] = "VAT list: format summary"
s["A1"].font = Font(size=14, bold=True, color="1F3864")
s["A3"], s["B3"] = "Measure", "Count"
for c in (s["A3"], s["B3"]):
    c.fill, c.font = hdr_fill, hdr_font
s["A4"], s["B4"] = "VATINs in list", f"=COUNTA('VAT List'!A2:A{n})"
s["A5"], s["B5"] = "Valid format (formula)", f"=COUNTIF('VAT List'!F2:F{n},TRUE)"
s["A6"], s["B6"] = "Format problems", "=B4-B5"
sheet_link(s["A8"], "VAT List", text="Open the VAT list")
sheet_link(ws.cell(row=1, column=9), "Summary", text="Summary")
s.column_dimensions["A"].width = 30
print_setup(s, landscape=False, title_rows=None)
wb.save(OUT / "02_vat_check_list.xlsx")
# ---- vendor quick test (200 rows) covering every vendor error code
vsrc = pd.read_csv("sample_data/vendor_master_6k.csv", dtype=str, keep_default_na=False)
vgt = pd.read_csv("sample_data/vendor_ground_truth.csv")
vsrc.insert(0, "record_id", [f"R{i + 1:06d}" for i in range(len(vsrc))])
vp = []
for code, grp in vgt.groupby("code"):
    ids = list(grp["record_id"])
    if code in ("VND-05", "DUP-01", "DUP-03"):          # keep whole groups so the rule can fire
        key = {"VND-05": "IBAN", "DUP-01": "Supplier Name", "DUP-03": "Supplier Name"}[code]
        for rid in rng.sample(ids, min(3, len(ids))):
            val = vsrc.loc[vsrc["record_id"] == rid, key].iloc[0]
            vp += list(vsrc.loc[vsrc[key] == val, "record_id"])[:4]
    else:
        vp += rng.sample(ids, min(6, len(ids)))
vgt_ids = set(vgt["record_id"])
vclean = [r for r in vsrc["record_id"] if r not in vgt_ids]
vp = list(dict.fromkeys(vp + rng.sample(vclean, 60)))[:200]
vq = vsrc[vsrc["record_id"].isin(vp)].drop(columns=["record_id"])
wb = Workbook()
ws = wb.active
ws.title = "Vendor Master"
write_sheet(ws, vq)
print_setup(ws, landscape=True)
wb.save(OUT / "03_vendor_quick_test_200_rows.xlsx")

import shutil  # noqa: E402
shutil.copy("sample_data/own_entities.xlsx", OUT / "04_own_entities.xlsx")

# ---- e-invoice XML samples: official OTA examples plus one deliberately broken file
ex = Path("fawtara_readiness/resources/pint_om/examples")
xml_dir = OUT / "05_einvoice_xml"
xml_dir.mkdir(exist_ok=True)
chosen = [ex / "invoice/trn-invoice/FullInvoice.xml", ex / "invoice/trn-invoice/SimplifiedTaxInvoice.xml",
          ex / "invoice/trn-invoice/SpecialZone-SEZAD.xml", ex / "invoice/trn-creditnote" / sorted(
              (ex / "invoice/trn-creditnote").glob("*.xml"))[0].name, ex / "selfbilling/trn-invoice/Self-Billing.xml"]
for x in chosen:
    shutil.copy(x, xml_dir / x.name)
if chosen:
    txt = chosen[0].read_text(encoding="utf-8")
    import re  # noqa: E402
    broken = re.sub(r"(<cbc:CompanyID>)OM\d{10}", r"\1OM12345", txt, count=1)
    broken = re.sub(r"<cbc:Telephone>[^<]*</cbc:Telephone>", "", broken, count=1)
    (xml_dir / "BROKEN_short_VATIN_no_phone.xml").write_text(broken, encoding="utf-8")
print(len(quick), "quick rows;", len(vat), "VATINs;", len(vq), "vendor rows;", len(chosen) + 1, "XML files")
