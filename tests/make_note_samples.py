"""Creates the sample Debit / Credit Note registers (Tally layout) and the CDNR sheet of the sample GSTR-8A.

Run from the project folder:  python tests/make_note_samples.py
"""
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Font

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gstrecon.gstin import make_gstin  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent / "sample_data"
HEAD = ["SUNRISE MANUFACTURING PVT LTD", "Plot 12, MIDC, Pune", None, None]
OTHER = make_gstin("27", "AAKCS7777P")          # a party that is not in the 8A at all
D = lambda s: datetime.strptime(s, "%d-%m-%Y")


def tally(path, title, cols, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title
    for i, v in enumerate(HEAD + [title, "1-Apr-25 to 31-Mar-26"], start=1):
        ws.cell(i, 1, v)
    ws.append(cols)
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(r)
    n = ws.max_row
    tot = [None, "Grand Total"] + [""] * 3 + [None] * (len(cols) - 5)
    for j in range(5, len(cols)):
        vals = [ws.cell(i, j + 1).value for i in range(len(HEAD) + 4, n + 1)]
        if any(isinstance(v, (int, float)) for v in vals):
            tot[j] = round(sum(v for v in vals if isinstance(v, (int, float))), 2)
    ws.append(tot)
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    wb.save(path)


# ---- Tally Debit Note Register: notes issued to suppliers (purchase returns / rate differences) ----------------
dn_cols = ["Date", "Particulars", "Voucher Type", "Voucher No.", "GSTIN/UIN", "Gross Total", "PURCHASE",
           "INPUT CGST (9%)", "INPUT SGST (9%)", "INPUT IGST (18%)", "ROUND OFF", "SALES", "IGST OUTPUT",
           "TDS ON PURCHASE (194Q)"]
dn = [
    [D("18-07-2025"), "EASTERN OFFICE SUPPLIES", "Debit Note", "DN/01/2025-26", "27ABCPE1111F1ZJ", 5900, 5000, 450, 450, None, None, None, None, None],
    [D("08-09-2025"), "BHARAT ELECTRICALS PVT LTD", "Debit Note", "BEL-CN-07", "29AAFCB5678C1ZI", 11800, 10000, None, None, 1800, None, None, None, None],
    [D("15-06-2025"), "CHETAN PACKAGING", "Debit Note", "DN/03/2025-26", "27AAGFC4321D1ZY", 2300, 2000, 150, 150, None, None, None, None, None],
    [D("30-09-2025"), "BHARAT ELECTRICALS PVT LTD", "Debit Note", "DN/04/2025-26", "29AAFCB5678C1ZI", 1770, 1500, None, None, 270, None, None, None, None],
    [D("31-10-2025"), "KONKAN STEEL TRADERS", "Debit Note", "DN/05/2025-26", OTHER, 3540, 3000, 270, 270, None, None, None, None, None],
    [D("30-11-2025"), "GLOBE RENTALS LLP", "Debit Note", "DN/06/2025-26", "27AAJCG3333H1ZN", 850, None, None, None, None, None, None, None, 850],
    [D("05-12-2025"), "HORIZON TEXTILES", "Debit Note", "DN/07/2025-26", "33AAHCH4444J1ZK", 4720, None, None, None, None, None, 4000, 720, None],
]
tally(ROOT / "Sample_Tally_Debit_Note_Register.xlsx", "Debit Note Register", dn_cols, dn)

# ---- Tally Credit Note Register: customer notes, and a supplier's debit note booked as Credit Note ----------------
cn_cols = ["Date", "Particulars", "Voucher Type", "Voucher No.", "GSTIN/UIN", "Gross Total", "RENT", "INPUT CGST (9%)",
           "INPUT SGST (9%)", "SALES", "IGST OUTPUT", "ROUND OFF", "Discount Allowed"]
cn = [
    [D("02-05-2025"), "GLOBE RENTALS LLP", "Credit Note", "CN/01/2025-26", "27AAJCG3333H1ZN", 3540, 3000, 270, 270, None, None, None, None],
    [D("06-08-2025"), "HORIZON TEXTILES", "Credit Note", "CN/02/2025-26", "33AAHCH4444J1ZK", 23600, None, None, None, 20000, 3600, None, None],
    [D("31-10-2025"), "KONKAN STEEL TRADERS", "Credit Note", "CN/03/2025-26", OTHER, 1200, None, None, None, None, None, None, 1200],
]
tally(ROOT / "Sample_Tally_Credit_Note_Register.xlsx", "Credit Note Register", cn_cols, cn)

# ---- GSTR-8A CDNR sheet: notes reported by suppliers (layout as the B2B sheet) --------------------------------
p = ROOT / "Sample_GSTR-8A.xlsx"
wb = openpyxl.load_workbook(p)
if "CDNR" in wb.sheetnames:
    del wb["CDNR"]
ws = wb.create_sheet("CDNR")
ws.cell(1, 1, "Credit / Debit notes (original) received from registered persons")
ws.append([])
ws.append([])
ws.append([])
ws.append(["GSTIN of supplier", "Trade/Legal name of the Supplier", "Credit note/Debit note details", None, None, None,
           "Place of supply", "Supply Attract Reverse Charge", "Rate (%)", "Taxable Value (₹)", "Tax Amount", None, None,
           None, "GSTR-1/5 Filing Status"])
ws.append([None, None, "Note type", "Note number", "Note date", "Note Value (₹)", None, None, None, None,
           "Integrated Tax  (₹)", "Central Tax (₹)", "State/UT tax (₹)", "Cess  (₹)", None])
for a, b in (("C5", "F5"), ("K5", "N5"), ("A5", "A6"), ("B5", "B6"), ("G5", "G6"), ("H5", "H6"), ("I5", "I6"),
             ("J5", "J6"), ("O5", "O6")):
    ws.merge_cells(f"{a}:{b}")
for r in [
    ["27ABCPE1111F1ZJ", "EASTERN OFFICE SUPPLIES", "Credit Note", "EOS-CN-11", "20-07-2025", 5900, "Maharashtra", "N", 18, 5000, 0, 450, 450, 0, "Y"],
    ["29AAFCB5678C1ZI", "BHARAT ELECTRICALS PVT LTD", "Credit Note", "BEL/CN/7", "10-09-2025", 11800, "Maharashtra", "N", 18, 10000, 1800, 0, 0, 0, "Y"],
    ["27AAGFC4321D1ZY", "CHETAN PACKAGING", "Credit Note", "CP/CN/3", "16-06-2025", 2360, "Maharashtra", "N", 18, 2000, 0, 180, 180, 0, "Y"],
    ["27AAJCG3333H1ZN", "GLOBE RENTALS LLP", "Debit Note", "GRL-DN-1", "01-05-2025", 3540, "Maharashtra", "N", 18, 3000, 0, 270, 270, 0, "Y"],
    ["33AAHCH4444J1ZK", "HORIZON TEXTILES", "Credit Note", "HT/CN/90", "22-11-2025", 9440, "Maharashtra", "N", 18, 8000, 1440, 0, 0, 0, "Y"],
]:
    ws.append(r)
wb.save(p)
print("sample note files written")
