"""Generate 12 sample GST tax invoice PDFs in sample_invoices/.

All vendors, the buyer, PANs and GSTINs are fictional. GSTINs follow the real
format (state code + PAN + entity no. + 'Z' + mod-36 checksum).

8 invoices are correct. 4 contain exactly one deliberate error each:
  1. Taxable value + taxes != invoice total
  2. IGST charged although vendor and buyer are in the same state
  3. Invoice number repeated from the same vendor
  4. Invalid GSTIN (checksum digit wrong)

An answer key is written to sample_answer_key.json (outside the PDF folder).

Usage:  python make_samples.py
"""
import json
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from gstin import corrupt_gstin, is_valid_gstin, make_gstin

OUT_DIR = Path(__file__).parent / "sample_invoices"
ANSWER_KEY = Path(__file__).parent / "sample_answer_key.json"

STATES = {
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "27": "Maharashtra",
    "29": "Karnataka",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "36": "Telangana",
}

# --------------------------------------------------------------------------- #
# Money / words helpers
# --------------------------------------------------------------------------- #
TWO = Decimal("0.01")


def money(x) -> Decimal:
    return Decimal(x).quantize(TWO, rounding=ROUND_HALF_UP)


def inr(x: Decimal) -> str:
    """Format using the Indian digit grouping, e.g. 1,18,450.00."""
    rupees, paise = f"{x:.2f}".split(".")
    neg = rupees.startswith("-")
    rupees = rupees.lstrip("-")
    if len(rupees) > 3:
        head, tail = rupees[:-3], rupees[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        rupees = ",".join(groups + [tail])
    return f"{'-' if neg else ''}{rupees}.{paise}"


_ONES = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve "
         "Thirteen Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen").split()
_TENS = "_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()


def _words_below_1000(n: int) -> str:
    parts = []
    if n >= 100:
        parts.append(f"{_ONES[n // 100]} Hundred")
        n %= 100
    if n >= 20:
        parts.append(_TENS[n // 10] + (f" {_ONES[n % 10]}" if n % 10 else ""))
    elif n:
        parts.append(_ONES[n])
    return " ".join(parts)


def amount_in_words(x: Decimal) -> str:
    rupees = int(x)
    paise = int((x - rupees) * 100)
    parts = []
    for div, name in ((10_000_000, "Crore"), (100_000, "Lakh"), (1_000, "Thousand")):
        if rupees >= div:
            parts.append(f"{_words_below_1000(rupees // div)} {name}")
            rupees %= div
    if rupees:
        parts.append(_words_below_1000(rupees))
    text = "Rupees " + (" ".join(parts) or "Zero")
    if paise:
        text += f" and {_words_below_1000(paise)} Paise"
    return text + " Only"


# --------------------------------------------------------------------------- #
# Master data (all fictional)
# --------------------------------------------------------------------------- #
@dataclass
class Party:
    name: str
    address: str
    city: str
    state_code: str
    pan: str
    gstin: str = ""

    def __post_init__(self):
        if not self.gstin:
            self.gstin = make_gstin(self.state_code, self.pan)

    @property
    def state(self) -> str:
        return STATES[self.state_code]


BUYER = Party("Tejas Retail Solutions Pvt Ltd",
              "4th Floor, Prestige Arcade, 80 Feet Road, Koramangala",
              "Bengaluru - 560034", "29", "AAFCT6720J")

VENDORS = {
    "shree_vinayak": Party("Shree Vinayak Traders",
                           "No. 17, 2nd Cross, Chickpet", "Bengaluru - 560053",
                           "29", "ABKFS4821L"),
    "kaveri": Party("Kaveri Office Supplies Pvt Ltd",
                    "Plot 22, Hebbal Industrial Area", "Mysuru - 570016",
                    "29", "AAGCK7314Q"),
    "deccan": Party("Deccan Packaging Industries",
                    "Sy. No. 141, IDA Jeedimetla", "Hyderabad - 500055",
                    "36", "AAJFD5527M"),
    "marudhar": Party("Marudhar Steel Fabricators Pvt Ltd",
                      "E-48, Basni Industrial Area Phase II", "Jodhpur - 342005",
                      "08", "AADCM6402H"),
    "sahyadri": Party("Sahyadri IT Services LLP",
                      "Office 503, Baner Business Bay, Baner Road", "Pune - 411045",
                      "27", "AAQFS1189B"),
    "coromandel": Party("Coromandel Electricals",
                        "112, Anna Salai, Teynampet", "Chennai - 600018",
                        "33", "AAEFC2290N"),
    "ganga": Party("Ganga Logistics Pvt Ltd",
                   "C-56, Sector 63", "Noida - 201301",
                   "09", "AAHCG8851D"),
    "malabar": Party("Malabar Cleaning Solutions",
                     "Door 39/1120, MG Road, Ernakulam", "Kochi - 682016",
                     "32", "ACZFM4417R"),
    "nilgiri": Party("Nilgiri Print House",
                     "8/14, Avinashi Road, Peelamedu", "Coimbatore - 641004",
                     "33", "AAKFN3075G"),
}

# Error 4: Nilgiri's GSTIN has a wrong check character.
VENDORS["nilgiri"].gstin = corrupt_gstin(VENDORS["nilgiri"].gstin)


# --------------------------------------------------------------------------- #
# Invoice definitions
# --------------------------------------------------------------------------- #
# Items: (description, HSN/SAC, qty, unit, rate, gst_rate_percent)
INVOICES = [
    # ---------- 8 correct invoices ----------
    dict(file="INV_01.pdf", vendor="shree_vinayak", no="SVT/26-27/0142",
         date=date(2026, 4, 18), error=None, items=[
             ("A4 Copier Paper 75 GSM (500 sheets)", "4802", 120, "Ream", "265.00", 12),
             ("Ball Point Pens (box of 50)", "9608", 20, "Box", "340.00", 18),
             ("Box Files - Lever Arch", "4820", 60, "Nos", "95.00", 18),
         ]),
    dict(file="INV_02.pdf", vendor="kaveri", no="KOS/2627/00318",
         date=date(2026, 5, 6), error=None, items=[
             ("Ergonomic Office Chair - Mesh Back", "9401", 12, "Nos", "6450.00", 18),
             ("Steel Filing Cabinet 4-Drawer", "9403", 4, "Nos", "11800.00", 18),
         ]),
    dict(file="INV_03.pdf", vendor="deccan", no="DPI/26-27/1027",
         date=date(2026, 5, 22), error=None, items=[
             ("Corrugated Boxes 5-Ply 18x12x12 in", "4819", 2500, "Nos", "38.50", 12),
             ("BOPP Packing Tape 48mm x 65m", "3919", 400, "Roll", "42.00", 18),
         ]),
    dict(file="INV_04.pdf", vendor="marudhar", no="MSF/2026-27/0091",
         date=date(2026, 6, 10), error=None, items=[
             ("Heavy Duty Slotted Angle Racks 7ft", "9403", 30, "Set", "8750.00", 18),
             ("Installation and Anchoring Charges", "995468", 1, "Job", "18000.00", 18),
         ]),
    dict(file="INV_05.pdf", vendor="sahyadri", no="SIS/26-27/0087",
         date=date(2026, 7, 1), error=None, items=[
             ("POS Software Annual Maintenance - 14 stores", "998313", 14, "Store", "9500.00", 18),
             ("On-site Support Visits", "998713", 6, "Visit", "4200.00", 18),
         ]),
    dict(file="INV_06.pdf", vendor="coromandel", no="CE/0645/26-27",
         date=date(2026, 7, 19), error=None, items=[
             ("LED Panel Light 2x2 ft 36W", "9405", 180, "Nos", "1240.00", 18),
             ("FR PVC Insulated Wire 2.5 sq mm (90 m coil)", "8544", 40, "Coil", "2180.00", 18),
             ("Modular Switch 6A", "8536", 300, "Nos", "68.00", 18),
         ]),
    dict(file="INV_07.pdf", vendor="ganga", no="GLPL/NDA/26-27/2214",
         date=date(2026, 8, 12), error=None, items=[
             ("Road Freight Noida to Bengaluru - 32 ft MXL", "996511", 3, "Trip", "68500.00", 12),
             ("Loading and Unloading Charges", "996719", 3, "Trip", "4500.00", 18),
         ]),
    dict(file="INV_08.pdf", vendor="malabar", no="MCS/26-27/0419",
         date=date(2026, 9, 3), error=None, items=[
             ("Floor Cleaner Concentrate 5 L", "3402", 150, "Can", "520.00", 18),
             ("Microfibre Mop Refills", "6307", 200, "Nos", "145.00", 5),
             ("Housekeeping Trolley with Bucket", "8716", 10, "Nos", "7650.00", 18),
         ]),

    # ---------- 4 invoices with exactly one error each ----------
    # (1) Totals do not reconcile: grand total overstated by Rs 900.
    dict(file="INV_09.pdf", vendor="deccan", no="DPI/26-27/1188",
         date=date(2026, 9, 24), error="TOTAL_MISMATCH", total_delta="900.00",
         items=[
             ("Corrugated Boxes 3-Ply 12x10x8 in", "4819", 4000, "Nos", "21.75", 12),
             ("Stretch Wrap Film 18 in x 23 micron", "3920", 120, "Roll", "610.00", 18),
         ]),
    # (2) Karnataka vendor -> Karnataka buyer, but IGST charged.
    dict(file="INV_10.pdf", vendor="shree_vinayak", no="SVT/26-27/0207",
         date=date(2026, 10, 9), error="IGST_ON_INTRA_STATE", items=[
             ("Thermal Billing Rolls 79mm x 50m", "4811", 600, "Roll", "62.00", 18),
             ("Barcode Labels 50x25 mm (1000/roll)", "4821", 80, "Roll", "310.00", 18),
         ]),
    # (3) Same invoice number as INV_05 from the same vendor.
    dict(file="INV_11.pdf", vendor="sahyadri", no="SIS/26-27/0087",
         date=date(2026, 10, 28), error="DUPLICATE_INVOICE_NO", items=[
             ("Cloud Backup Subscription - Quarterly", "998315", 1, "Qtr", "36000.00", 18),
             ("Data Migration Services", "998313", 1, "Job", "22500.00", 18),
         ]),
    # (4) Vendor GSTIN has an invalid checksum character.
    dict(file="INV_12.pdf", vendor="nilgiri", no="NPH/26-27/0356",
         date=date(2026, 11, 14), error="INVALID_GSTIN", items=[
             ("Shelf Talkers - 4 colour print 300 GSM", "4911", 5000, "Nos", "6.40", 18),
             ("Standee Banners 6x3 ft with stand", "4911", 28, "Nos", "1850.00", 18),
         ]),
]


# --------------------------------------------------------------------------- #
# Computation
# --------------------------------------------------------------------------- #
def compute(inv: dict) -> dict:
    vendor = VENDORS[inv["vendor"]]
    intra_state = vendor.state_code == BUYER.state_code
    # Error 2: force IGST even though it is an intra-state supply.
    use_igst = (not intra_state) or inv["error"] == "IGST_ON_INTRA_STATE"

    lines = []
    taxable = cgst = sgst = igst = Decimal("0")
    for desc, hsn, qty, unit, rate, gst in inv["items"]:
        amount = money(Decimal(rate) * qty)
        if use_igst:
            i_amt = money(amount * gst / 100)
            c_amt = s_amt = Decimal("0")
        else:
            c_amt = s_amt = money(amount * gst / 200)
            i_amt = Decimal("0")
        taxable += amount
        cgst += c_amt
        sgst += s_amt
        igst += i_amt
        lines.append(dict(desc=desc, hsn=hsn, qty=qty, unit=unit, rate=Decimal(rate),
                          gst=gst, amount=amount, cgst=c_amt, sgst=s_amt, igst=i_amt))

    correct_total = taxable + cgst + sgst + igst
    printed_total = correct_total + Decimal(inv.get("total_delta", "0"))
    return dict(vendor=vendor, use_igst=use_igst, lines=lines, taxable=taxable,
                cgst=cgst, sgst=sgst, igst=igst,
                correct_total=correct_total, printed_total=printed_total)


# --------------------------------------------------------------------------- #
# PDF rendering
# --------------------------------------------------------------------------- #
styles = getSampleStyleSheet()
S_TITLE = ParagraphStyle("t", parent=styles["Title"], fontSize=16, spaceAfter=2)
S_SMALL = ParagraphStyle("s", parent=styles["Normal"], fontSize=8.5, leading=11)
S_BOLD = ParagraphStyle("b", parent=S_SMALL, fontName="Helvetica-Bold")
S_VENDOR = ParagraphStyle("v", parent=styles["Normal"], fontSize=13,
                          fontName="Helvetica-Bold", leading=16)


def party_block(label: str, p: Party) -> list:
    return [
        Paragraph(label, S_BOLD),
        Paragraph(f"<b>{p.name}</b>", S_SMALL),
        Paragraph(f"{p.address}, {p.city}", S_SMALL),
        Paragraph(f"State: {p.state} (Code {p.state_code})", S_SMALL),
        Paragraph(f"GSTIN: <b>{p.gstin}</b>", S_SMALL),
    ]


def render(inv: dict, calc: dict) -> None:
    v: Party = calc["vendor"]
    doc = SimpleDocTemplate(str(OUT_DIR / inv["file"]), pagesize=A4,
                            leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm,
                            title=f"Tax Invoice {inv['no']}", author=v.name)
    story = []

    # Header: vendor
    story.append(Paragraph(v.name, S_VENDOR))
    story.append(Paragraph(f"{v.address}, {v.city}, {v.state}", S_SMALL))
    story.append(Paragraph(f"GSTIN: <b>{v.gstin}</b> &nbsp;&nbsp; PAN: {v.pan}", S_SMALL))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph("TAX INVOICE", S_TITLE))
    story.append(Paragraph("(Original for Recipient)", ParagraphStyle(
        "c", parent=S_SMALL, alignment=1)))
    story.append(Spacer(1, 3 * mm))

    # Invoice meta + buyer
    meta = [
        Paragraph(f"<b>Invoice No:</b> {inv['no']}", S_SMALL),
        Paragraph(f"<b>Invoice Date:</b> {inv['date']:%d-%m-%Y}", S_SMALL),
        Paragraph(f"<b>Place of Supply:</b> {BUYER.state} ({BUYER.state_code})", S_SMALL),
        Paragraph("<b>Reverse Charge:</b> No", S_SMALL),
    ]
    t = Table([[party_block("Bill To / Ship To:", BUYER), meta]],
              colWidths=[105 * mm, 77 * mm])
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, colors.black),
        ("INNERGRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story += [t, Spacer(1, 4 * mm)]

    # Line items
    if calc["use_igst"]:
        head = ["#", "Description", "HSN/SAC", "Qty", "Rate", "Taxable Value",
                "IGST %", "IGST Amt"]
        rows = [[str(i), Paragraph(l["desc"], S_SMALL), l["hsn"],
                 f"{l['qty']} {l['unit']}", inr(l["rate"]), inr(l["amount"]),
                 f"{l['gst']}%", inr(l["igst"])]
                for i, l in enumerate(calc["lines"], 1)]
        widths = [8, 62, 17, 20, 20, 25, 13, 22]
    else:
        head = ["#", "Description", "HSN/SAC", "Qty", "Rate", "Taxable Value",
                "CGST", "SGST"]
        rows = [[str(i), Paragraph(l["desc"], S_SMALL), l["hsn"],
                 f"{l['qty']} {l['unit']}", inr(l["rate"]), inr(l["amount"]),
                 f"{l['gst'] / 2:g}%\n{inr(l['cgst'])}",
                 f"{l['gst'] / 2:g}%\n{inr(l['sgst'])}"]
                for i, l in enumerate(calc["lines"], 1)]
        widths = [8, 62, 17, 20, 20, 25, 18, 17]
    items = Table([head] + rows, colWidths=[w * mm for w in widths], repeatRows=1)
    items.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E8E8")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story += [items, Spacer(1, 4 * mm)]

    # Totals
    tot = [["Total Taxable Value", inr(calc["taxable"])]]
    if calc["use_igst"]:
        tot.append(["IGST", inr(calc["igst"])])
    else:
        tot += [["CGST", inr(calc["cgst"])], ["SGST", inr(calc["sgst"])]]
    tot.append(["Invoice Total (INR)", inr(calc["printed_total"])])
    totals = Table(tot, colWidths=[50 * mm, 35 * mm], hAlign="RIGHT")
    totals.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 10),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E8E8E8")),
    ]))
    story += [totals, Spacer(1, 3 * mm)]
    story.append(Paragraph(
        f"<b>Amount in words:</b> {amount_in_words(calc['printed_total'])}", S_SMALL))
    story.append(Spacer(1, 6 * mm))

    # Footer
    story.append(Paragraph(
        f"Bank: {v.name} | A/c No. XXXXXXXX{v.pan[5:9]} | IFSC: XXXX0001234", S_SMALL))
    story.append(Paragraph(
        "Declaration: We declare that this invoice shows the actual price of the goods/"
        "services described and that all particulars are true and correct.", S_SMALL))
    story.append(Spacer(1, 12 * mm))
    story.append(Paragraph(f"For <b>{v.name}</b>", ParagraphStyle(
        "r", parent=S_SMALL, alignment=2)))
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph("Authorised Signatory", ParagraphStyle(
        "r2", parent=S_SMALL, alignment=2)))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(
        "<i>Sample document generated for testing. All names and GSTINs are fictional.</i>",
        ParagraphStyle("f", parent=S_SMALL, fontSize=7, textColor=colors.grey)))

    doc.build(story)


# --------------------------------------------------------------------------- #
def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)

    # Sanity checks on master data
    assert is_valid_gstin(BUYER.gstin), BUYER.gstin
    for key, p in VENDORS.items():
        assert is_valid_gstin(p.gstin) == (key != "nilgiri"), (key, p.gstin)

    key = []
    for inv in INVOICES:
        calc = compute(inv)
        render(inv, calc)
        v = calc["vendor"]
        key.append({
            "file": inv["file"],
            "vendor": v.name,
            "vendor_gstin": v.gstin,
            "invoice_no": inv["no"],
            "invoice_date": inv["date"].isoformat(),
            "taxable_value": str(calc["taxable"]),
            "cgst": str(calc["cgst"]),
            "sgst": str(calc["sgst"]),
            "igst": str(calc["igst"]),
            "printed_total": str(calc["printed_total"]),
            "expected_error": inv["error"],
        })
        status = inv["error"] or "OK"
        print(f"{inv['file']}  {v.name:<36} {inv['no']:<22} "
              f"{inr(calc['printed_total']):>14}  {status}")

    ANSWER_KEY.write_text(json.dumps(key, indent=2), encoding="utf-8")
    print(f"\nWrote {len(INVOICES)} PDFs to {OUT_DIR}")
    print(f"Answer key: {ANSWER_KEY}")


if __name__ == "__main__":
    main()
