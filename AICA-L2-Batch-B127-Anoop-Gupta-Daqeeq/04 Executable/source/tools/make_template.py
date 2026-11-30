"""Builds the three input templates (customer, vendor, own entity), aligned to PINT OM 1.0.1.

Each template has the input sheet (drop-downs, text formats, example rows) and a
Field Guide with live completeness formulas, links and print set-up.

    python tools/make_template.py
"""
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fawtara_readiness.excel_rules import print_setup, sheet_link  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "sample_data")
HDR_FILL, HDR_FONT = PatternFill("solid", fgColor="1F3864"), Font(color="FFFFFF", bold=True)
EX_FILL = PatternFill("solid", fgColor="FFF2CC")
ZONES = '"MO,SEZAD,SHRFZ,SLLFZ,AFZ,OTH"'
IDS = '"CR,TIN,CID,PASNUM,OTHID,ICID,SZLN"'

COMMON_HEAD = [
    ("Entity", "Optional", "Your company / entity code. Leave blank for a single company.", "OPCO-TRADING", None),
]
CUSTOMER = COMMON_HEAD + [
    ("Customer Code", "Recommended", "ERP / Tally / Zoho code for the party", "TRD-10001", None),
    ("Customer Name", "Required", "Legal name in English (IBT-044)", "Al Noor Steel LLC", None),
    ("Arabic Name", "Recommended", "Legal name in Arabic", "شركة النور للصلب", None),
    ("VAT Number", "Required if registered", "OM followed by exactly 10 digits (IBR-003-OM)", "OM1100012379", None),
    ("CR Number", "Recommended", "Commercial registration number", "1234567", None),
    ("Identifier Type", "When no VATIN", "CR, TIN, CID, PASNUM, OTHID, ICID or SZLN (CL-06-OM)", "", IDS),
    ("Identifier Value", "When no VATIN", "Number for the identifier type (IBR-016-OM); SZLN for free-zone parties", "", None),
    ("Customer Type", "Required", "B2B, B2B Not Registered, B2G or B2C (ERP labels also accepted)", "B2B",
     '"B2B,B2B Not Registered,B2G,B2C"'),
    ("Country", "Required", "ISO 3166 code (OM, AE, SA...) or country name", "OM", None),
    ("Zone", "Required for Oman", "MO = Mainland Oman; SEZAD, SHRFZ, SLLFZ, AFZ, OTH for special zones (CL-13-OM)", "MO", ZONES),
    ("Governorate", "Optional", "Address information only", "Muscat", None),
    ("City", "Required", "City or wilayat (IBT-052)", "Seeb", None),
    ("Address Line 1", "Required", "Way / street and building (IBT-050)", "Way 1234, Building 56", None),
    ("Address Line 2", "Required", "Area and block (IBT-051)", "Al Hail, Block 245", None),
    ("Address Line 3", "Required", "PO Box or landmark (IBT-163)", "PO Box 410", None),
    ("Post Code", "Required", "Oman 3-digit postal code (IBT-053)", "111", None),
    ("Phone", "Recommended", "+968 and 8 digits", "+968 92345678", None),
    ("Email", "Recommended", "Accounts email", "accounts@alnoor.om", None),
    ("Intercompany Code", "Group companies", "Trading-partner code when the customer is a group company", "", None),
    ("Created Date", "Optional", "YYYY-MM-DD or DD/MM/YYYY", "2012-03-15", None),
    ("Last Transaction Date", "Recommended", "Used to find dormant records", "2026-10-30", None),
    ("Status", "Optional", "Active or Blocked", "Active", '"Active,Blocked"'),
]
VENDOR = COMMON_HEAD + [
    ("Supplier Code", "Recommended", "ERP / Tally / Zoho code for the supplier", "VTRD-50001", None),
    ("Supplier Name", "Required", "Legal name in English (IBT-027 on the supplier's invoice)", "Gulf Cables Supplies LLC", None),
    ("Arabic Name", "Recommended", "Legal name in Arabic", "شركة الخليج للكابلات", None),
    ("VAT Number", "Required if registered", "OM followed by exactly 10 digits (IBR-003-OM / IBR-006-OM)", "OM1100045672", None),
    ("CR Number", "Recommended", "Commercial registration number", "1456789", None),
    ("Identifier Type", "When no VATIN", "CR, TIN, CID, PASNUM, OTHID, ICID or SZLN (CL-06-OM)", "", IDS),
    ("Identifier Value", "When no VATIN", "Number for the identifier type; TIN for foreign suppliers", "", None),
    ("Supplier Type", "Required", "Registered Supplier, Unregistered Supplier or Foreign Supplier", "Registered Supplier",
     '"Registered Supplier,Unregistered Supplier,Foreign Supplier"'),
    ("Country", "Required", "ISO 3166 code or country name", "OM", None),
    ("Zone", "Required for Oman", "MO or special zone code (CL-13-OM)", "MO", ZONES),
    ("City", "Required", "City (IBT-037)", "Sohar", None),
    ("Address Line 1", "Required", "Way / street and building (IBT-035)", "Way 410, Building 12", None),
    ("Address Line 2", "Required", "Area and block (IBT-036)", "Falaj Al Qabail, Block 3", None),
    ("Address Line 3", "Required", "PO Box or landmark (IBT-162)", "PO Box 77", None),
    ("Post Code", "Required", "Postal code (IBT-038)", "311", None),
    ("Phone", "Required", "Seller telephone is mandatory (IBR-011-OM)", "+968 26845511", None),
    ("Email", "Recommended", "Accounts receivable email of the supplier", "ar@gulfcables.om", None),
    ("IBAN", "Recommended", "Supplier IBAN (checked with ISO 13616 mod-97)", "OM81 0180 0000 0129 9123 456", None),
    ("Bank Country", "Optional", "Country of the supplier's bank", "OM", None),
    ("Reverse Charge", "Foreign suppliers", "Y or N: reverse charge on imported services", "N", '"Y,N"'),
    ("WHT Treatment", "Foreign suppliers", "WHT category or exemption (Income Tax Law, Article 52)", "", None),
    ("Beneficiary SWIFT", "Foreign suppliers", "Supplier's bank SWIFT/BIC: 8 or 11 characters (payment control VND-08/09)", "", None),
    ("Intermediary Bank", "Foreign suppliers", "Intermediary / correspondent bank name (payment control VND-08)", "", None),
    ("Intermediary SWIFT", "Foreign suppliers", "Intermediary bank SWIFT/BIC (payment control VND-08/09)", "", None),
    ("Intercompany Code", "Group companies", "Trading-partner code when the supplier is a group company", "", None),
    ("Created Date", "Optional", "YYYY-MM-DD or DD/MM/YYYY", "2015-06-01", None),
    ("Last Transaction Date", "Recommended", "Used to find dormant records", "2026-11-02", None),
    ("Status", "Optional", "Active or Blocked", "Active", '"Active,Blocked"'),
]
OWN = [
    ("Entity", "Required", "Your entity code as used in the customer and vendor masters", "OPCO-TRADING", None),
    ("Legal Name", "Required", "Legal name in English as registered with OTA (IBT-027)", "Horizon Group Trading LLC", None),
    ("Arabic Name", "Recommended", "Legal name in Arabic", "شركة مجموعة الأفق للتجارة", None),
    ("VAT Number", "Required", "Your VATIN: OM + 10 digits (IBR-006-OM)", "OM1100900011", None),
    ("CR Number", "Required", "Commercial registration number", "1090011", None),
    ("Party Type", "Required", "Registered Business", "Registered Business", None),
    ("Country", "Required", "OM", "OM", None),
    ("Zone", "Required", "MO or your free-zone code (CL-13-OM)", "MO", ZONES),
    ("Identifier Type", "Free zones", "SZLN for free-zone entities (IBR-151-OM)", "", IDS),
    ("Identifier Value", "Free zones", "Special zone licence number", "", None),
    ("City", "Required", "City (IBT-037)", "Muscat", None),
    ("Address Line 1", "Required", "IBT-035", "Way 3011, Building 120", None),
    ("Address Line 2", "Required", "IBT-036", "Al Khuwair, Block 230", None),
    ("Address Line 3", "Required", "IBT-162", "PO Box 1500", None),
    ("Post Code", "Required", "IBT-038", "133", None),
    ("Phone", "Required", "Seller telephone (IBR-011-OM)", "+968 24400000", None),
    ("Email", "Recommended", "Finance email", "finance@horizon-group.om", None),
    ("Status", "Optional", "Active", "Active", '"Active,Blocked"'),
]
TEXT_COLS = {"VAT Number", "CR Number", "Identifier Value", "Post Code", "Phone", "IBAN"}

ERR_ROWS = {
    "Customer": [
        {"Customer Code": "TRD-10002", "Customer Name": "AL NOOR STEEL L.L.C. (OLD)", "VAT Number": "om 1100 012379",
         "Customer Type": "Registered Business", "Country": "Oman", "City": "Seeb", "Post Code": "PC 111",
         "Last Transaction Date": "2019-02-11", "Status": "Active"},
        {"Customer Code": "TRD-10003", "Customer Name": "Sohar Free Zone Trading LLC", "VAT Number": "OM1100077788",
         "Customer Type": "B2B", "Country": "OM", "Zone": "SHRFZ", "City": "Sohar", "Address Line 1": "Plot 22",
         "Post Code": "322", "Status": "Active"},
    ],
    "Vendor": [
        {"Supplier Code": "VTRD-50002", "Supplier Name": "Emirates Consulting FZ LLC", "Supplier Type": "Foreign Supplier",
         "Country": "AE", "City": "Dubai", "Address Line 1": "Office 1204", "IBAN": "AE07 0331 2345 6789 0123 455",
         "Beneficiary SWIFT": "EBILAEAD", "Intermediary Bank": "", "Intermediary SWIFT": "CITI33",
         "Status": "Active"},
    ],
    "Own entity": [],
}


def build(kind, fields, sheet, fname):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    names = [f[0] for f in fields]
    for j, (name, *_rest) in enumerate(fields, 1):
        c = ws.cell(1, j, name)
        c.fill, c.font, c.alignment = HDR_FILL, HDR_FONT, Alignment(wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = max(14, len(name) + 4)
    for j, f in enumerate(fields, 1):
        ws.cell(2, j, f[3])
    for k, row in enumerate(ERR_ROWS[kind], 3):
        base = {"Entity": "OPCO-TRADING"}
        base.update(row)
        for j, nm in enumerate(names, 1):
            c = ws.cell(k, j, base.get(nm, ""))
            c.fill = EX_FILL
    last = get_column_letter(len(fields))
    for j, nm in enumerate(names, 1):
        if nm in TEXT_COLS:
            col = get_column_letter(j)
            for r in range(2, 1001):
                ws[f"{col}{r}"].number_format = "@"
    for j, f in enumerate(fields, 1):
        if f[4]:
            dv = DataValidation(type="list", formula1=f[4], allow_blank=True)
            ws.add_data_validation(dv)
            col = get_column_letter(j)
            dv.add(f"{col}2:{col}1000")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{last}1"
    print_setup(ws, landscape=True, last_col=last, last_row=1000)
    sheet_link(ws.cell(1, len(fields) + 2), "Field Guide", text="Field guide")

    g = wb.create_sheet("Field Guide")
    heads = ["Column header", "Need", "What to enter (PINT OM 1.0.1 reference)", "Example", "Rows filled", "% filled", "Go to column"]
    for j, h in enumerate(heads, 1):
        c = g.cell(1, j, h)
        c.fill, c.font = HDR_FILL, HDR_FONT
    n = len(fields) + 3
    name_col = get_column_letter(2 if kind != "Own entity" else 1)
    for i, (name, need, desc, ex, _) in enumerate(fields, 2):
        col = get_column_letter(i - 1)
        g.cell(i, 1, name); g.cell(i, 2, need); g.cell(i, 3, desc); g.cell(i, 4, ex)
        g.cell(i, 5, f"=COUNTA('{sheet}'!{col}2:{col}100000)")
        g.cell(i, 6, f"=IF($E${n}=0,0,E{i}/$E${n})").number_format = "0%"
        sheet_link(g.cell(i, 7), sheet, f"{col}1", col)
    g.cell(n, 1, "Total records (rows with a name or a code)").font = Font(bold=True)
    code_col = "B" if kind != "Own entity" else "A"
    nm_col = "C" if kind != "Own entity" else "B"
    g.cell(n, 5, f"=MAX(COUNTA('{sheet}'!{nm_col}2:{nm_col}100000),COUNTA('{sheet}'!{code_col}2:{code_col}100000))").font = Font(bold=True)
    notes = ["Notes",
             "1. Headers do not have to match exactly: ERP, Tally and Zoho headers are recognised by the app.",
             "2. Extra columns are ignored and never loaded (data minimisation).",
             "3. Row 2 is a clean example; shaded rows are deliberate error examples. Delete all example rows before pasting your data.",
             "4. Save as .xlsx (first sheet is read) or .csv (UTF-8 keeps Arabic text).",
             "5. Rule references: OTA PINT OM 1.0.1 (IBR-xxx-OM rules, CL code lists).",
             "6. Use masked or synthetic data outside the company network (PDPL, Royal Decree 6/2022)."]
    for k, t in enumerate(notes):
        g.cell(n + 2 + k, 1, t).font = Font(bold=(k == 0))
    for col, w in zip("ABCDEFG", [24, 20, 70, 28, 12, 10, 12]):
        g.column_dimensions[col].width = w
    for row in g.iter_rows(min_row=2, max_row=n):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    g.freeze_panes = "A2"
    print_setup(g, landscape=True, last_col="G", last_row=n + 2 + len(notes))
    sheet_link(g.cell(1, 9), sheet, text="Back to input sheet")
    wb.active = 0
    OUT.mkdir(parents=True, exist_ok=True)
    wb.save(OUT / fname)
    return OUT / fname


if __name__ == "__main__":
    for kind, fields, sheet, fname in [("Customer", CUSTOMER, "Customer Master", "Fawtara_Customer_Template.xlsx"),
                                       ("Vendor", VENDOR, "Vendor Master", "Fawtara_Vendor_Template.xlsx"),
                                       ("Own entity", OWN, "Own Entities", "Fawtara_OwnEntity_Template.xlsx")]:
        print(build(kind, fields, sheet, fname))
