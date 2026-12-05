"""Generate three synthetic Industrial All Risks (property) policy wordings as PDFs.

Every party, address and figure is fictional. The files are test inputs for the
AI Analyser (extraction with clause and page provenance) and for comparing
wordings year on year.

    python samples/generate_policy_wordings.py

Writes, next to this script:
    property_policy_2025-26.pdf          base wording, FY2025-26
    property_policy_2024-25.pdf          same policy, previous year
    property_policy_2025-26_variant.pdf  FY2025-26 alternative terms (Option B):
                                         narrower fire and explosion exclusion,
                                         deductible INR 25 crore -> INR 40 crore,
                                         claim notification 30 days -> 14 days

Output is byte-for-byte reproducible (reportlab invariant mode). The expected
differences are listed in samples/README.md.
"""

from __future__ import annotations

import copy
from pathlib import Path

from reportlab import rl_config

rl_config.invariant = 1  # fixed dates and IDs, so re-running gives identical files

from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfgen import canvas as rl_canvas  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT_DIR = Path(__file__).resolve().parent
CRORE = 10_000_000


# -----------------------------------------------------------------------------
# Money in Indian format: 25,00,00,000
# -----------------------------------------------------------------------------


def indian(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def inr(rupees: int) -> str:
    """'INR 25,00,00,000 (INR 25 crore)'."""
    whole = rupees % CRORE == 0
    cr_text = indian(rupees // CRORE) if whole else f"{rupees / CRORE:,.2f}"
    return f"INR {indian(rupees)} (INR {cr_text} crore)"


def cr(crore: float) -> str:
    """Short form for tables: 'INR 2,150 crore'."""
    return f"INR {crore:,.0f} crore" if crore == int(crore) else f"INR {crore:,.2f} crore"


# -----------------------------------------------------------------------------
# Policy data. BASE is the FY2025-26 wording; the other two are edits of it.
# -----------------------------------------------------------------------------

FIRE_EXPLOSION_BROAD = [
    "Loss or damage caused by or arising from the explosion or implosion of any boiler, economiser, "
    "pressure vessel, pipeline or other vessel or apparatus in which pressure is generated or contained, "
    "whether or not followed by fire, including any resulting fire or explosion loss or damage to any "
    "other Property Insured.",
    "Loss or damage caused by the Property Insured undergoing any heating or drying process, or by its own "
    "fermentation, natural heating or spontaneous combustion, together with any fire so caused and any "
    "resulting loss or damage to other Property Insured.",
]

FIRE_EXPLOSION_NARROW = [
    "Loss of or damage to any boiler, economiser or other vessel or apparatus in which pressure is generated "
    "or contained, caused by its own explosion or implosion. Resulting fire or explosion damage to any other "
    "Property Insured is not excluded.",
    "Loss of or damage to only that part of the Property Insured which itself undergoes fermentation, natural "
    "heating or spontaneous combustion. Resulting fire damage to any other Property Insured is not excluded.",
]

BASE = {
    "file": "property_policy_2025-26.pdf",
    "fy": "FY2025-26",
    "version": "Wording 2025-26 v1",
    "title_note": None,
    "policy_no": "IG/PAR/2025-26/0101",
    "period": "1 April 2025 to 31 March 2026, both days inclusive (Indian Standard Time)",
    "insured": "Veltora Refining &amp; Terminals Pvt Ltd",
    "insured_address": "Plot 14, Coastal Industrial Estate, Hazira, Surat, Gujarat 394270 (fictional address)",
    "insurer": "Saptarishi General Insurance Co. Ltd",
    "insurer_address": "Saptarishi House, 22 Marine Lines, Mumbai 400020 (fictional address)",
    "panel": [
        ("Saptarishi General Insurance Co. Ltd", "Lead", 40),
        ("Kestrel General Insurance Ltd", "Follower", 30),
        ("Nilgiri General Assurance Co. Ltd", "Follower", 30),
    ],
    "broker": "Lighthouse Insurance Brokers Pvt Ltd",
    "locations": [
        "Hazira refinery and jetty complex, Coastal Industrial Estate, Hazira, Gujarat",
        "Kandla tank farm, Survey No. 112, Kandla, Gujarat",
        "Registered office, Veltora Tower, Sector 30A, Vashi, Navi Mumbai, Maharashtra",
    ],
    "items": [  # (item, basis, crore)
        ("Buildings and civil structures", "Reinstatement value", 2150),
        ("Plant, machinery and equipment", "Reinstatement value", 8900),
        ("Stocks (crude, intermediates and finished products)", "Market value", 1450),
    ],
    "deductible": 25 * CRORE,
    "rate_permille": 1.50,  # premium per mille of total sum insured
    "notify_days": 30,
    "sub_limits": [  # (clause title, limit text)
        ("Earthquake (fire and shock)", f"{cr(2500)} in the annual aggregate"),
        ("Storm, tempest, flood and inundation (STFI)", f"{cr(3000)} any one loss"),
        ("Removal of debris", f"1% of the admitted claim, subject to a maximum of {cr(50)} any one loss"),
        ("Architects', surveyors' and consulting engineers' fees", f"3% of the admitted claim, subject to a maximum of {cr(25)} any one loss"),
        ("Expediting expenses (overtime, express freight)", f"{cr(10)} any one loss"),
        ("Property in transit within India", f"{cr(5)} any one transit"),
        ("Temporary removal of property for repair or maintenance", f"{cr(15)} any one loss"),
        ("Fire brigade charges", f"{cr(2)} any one loss"),
    ],
    "fire_explosion": FIRE_EXPLOSION_BROAD,
}

PRIOR_YEAR = copy.deepcopy(BASE)
PRIOR_YEAR.update(
    file="property_policy_2024-25.pdf",
    fy="FY2024-25",
    version="Wording 2024-25 v1",
    policy_no="IG/PAR/2024-25/0101",
    period="1 April 2024 to 31 March 2025, both days inclusive (Indian Standard Time)",
    items=[
        ("Buildings and civil structures", "Reinstatement value", 2050),
        ("Plant, machinery and equipment", "Reinstatement value", 8400),
        ("Stocks (crude, intermediates and finished products)", "Market value", 1350),
    ],
    rate_permille=1.60,
)
PRIOR_YEAR["sub_limits"] = [
    (t, f"{cr(2000)} in the annual aggregate") if t.startswith("Earthquake") else (t, v) for t, v in BASE["sub_limits"]
]

VARIANT = copy.deepcopy(BASE)
VARIANT.update(
    file="property_policy_2025-26_variant.pdf",
    version="Wording 2025-26 v2 (Option B)",
    title_note="Alternative terms, Option B. Differs from Wording 2025-26 v1 at clauses 1.8, 1.10, 4.4 and 7.1.",
    deductible=40 * CRORE,
    notify_days=14,
    fire_explosion=FIRE_EXPLOSION_NARROW,
)

POLICIES = [BASE, PRIOR_YEAR, VARIANT]


# -----------------------------------------------------------------------------
# Layout
# -----------------------------------------------------------------------------

styles = getSampleStyleSheet()
BODY = ParagraphStyle("Body", parent=styles["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13, spaceAfter=4)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=8, leading=10, textColor=colors.HexColor("#555555"))
TITLE = ParagraphStyle("Title", parent=BODY, fontName="Helvetica-Bold", fontSize=16, leading=20, alignment=TA_CENTER, spaceAfter=2)
SUBTITLE = ParagraphStyle("Subtitle", parent=BODY, alignment=TA_CENTER, fontSize=10, leading=13)
SECTION = ParagraphStyle("Section", parent=BODY, fontName="Helvetica-Bold", fontSize=12, leading=16, spaceBefore=6, spaceAfter=6,
                         textColor=colors.HexColor("#0B6E62"))
CLAUSE = ParagraphStyle("Clause", parent=BODY, leftIndent=28, firstLineIndent=-28)
SUBCLAUSE = ParagraphStyle("SubClause", parent=BODY, leftIndent=46, firstLineIndent=-18)
BANNER = ParagraphStyle("Banner", parent=SMALL, alignment=TA_CENTER, textColor=colors.HexColor("#B3261E"), fontName="Helvetica-Bold")

TEAL = colors.HexColor("#0F9D8A")
GRID = colors.HexColor("#C8D3D1")


def clause(num: str, title: str, text: str) -> Paragraph:
    return Paragraph(f"<b>{num}</b>&nbsp;&nbsp;&nbsp;<b>{title}.</b> {text}", CLAUSE)


def sub(label: str, text: str) -> Paragraph:
    return Paragraph(f"({label})&nbsp;&nbsp;{text}", SUBCLAUSE)


def table(rows, widths, header=True):
    t = Table(rows, colWidths=widths, hAlign="LEFT")
    style = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.5, GRID),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]
    if header:
        style += [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E7F5F2"))]
    t.setStyle(TableStyle(style))
    return t


def cell(text: str) -> Paragraph:
    return Paragraph(text, ParagraphStyle("Cell", parent=BODY, fontSize=9, leading=11, spaceAfter=0))


def build_story(p: dict) -> list:
    total_cr = sum(c for _, _, c in p["items"])
    premium = round(total_cr * CRORE * p["rate_permille"] / 1000)
    gst = round(premium * 0.18)
    s: list = []

    # Cover block
    s += [
        Paragraph("SPECIMEN: SYNTHETIC DOCUMENT FOR SOFTWARE TESTING. ALL PARTIES, ADDRESSES AND FIGURES ARE FICTIONAL.", BANNER),
        Spacer(1, 3 * mm),
        Paragraph(p["insurer"], SUBTITLE),
        Paragraph("Industrial All Risks Policy", TITLE),
        Paragraph(f"Policy Wording and Schedule · {p['fy']} · {p['version']}", SUBTITLE),
    ]
    if p["title_note"]:
        s += [Spacer(1, 1 * mm), Paragraph(p["title_note"], ParagraphStyle("Note", parent=SUBTITLE, textColor=colors.HexColor("#8A5A00")))]
    s += [Spacer(1, 3 * mm)]

    # 1. Schedule
    s += [Paragraph("Section 1. Schedule", SECTION)]
    s += [
        clause("1.1", "Policy number", p["policy_no"]),
        clause("1.2", "Insured", f"{p['insured']}, {p['insured_address']}, and its subsidiary companies as declared."),
        clause("1.3", "Insurer", f"{p['insurer']}, {p['insurer_address']}, as lead insurer, with the co-insurers below, "
                                 "each liable only for its own share:"),
        table([["Insurer", "Role", "Share"]] + [[n, r, f"{sh}%"] for n, r, sh in p["panel"]] + [["Total", "", "100%"]],
              [95 * mm, 30 * mm, 25 * mm]),
        Spacer(1, 3 * mm),
        clause("1.4", "Broker", p["broker"]),
        clause("1.5", "Period of insurance", p["period"]),
        clause("1.6", "Locations", "The Property Insured is covered only while at the following premises:"),
    ]
    s += [sub(chr(97 + i), loc) for i, loc in enumerate(p["locations"])]
    s += [
        clause("1.7", "Sum insured", "Separately for each item, on the basis shown:"),
        table(
            [["Item", "Description", "Basis of valuation", "Sum insured"]]
            + [[str(i + 1), cell(d), b, cr(c)] for i, (d, b, c) in enumerate(p["items"])]
            + [["", cell("<b>Total sum insured</b>"), "", cr(total_cr)]],
            [12 * mm, 78 * mm, 38 * mm, 34 * mm],
        ),
        Spacer(1, 3 * mm),
        clause("1.8", "Deductible", f"{inr(p['deductible'])} each and every loss, applying to all perils and to all items "
                                    "combined. The deductible is borne by the Insured and applies before any sub-limit."),
        clause("1.9", "Premium", f"Rate {p['rate_permille']:.2f} per mille of the total sum insured:"),
        table(
            [["Net premium", inr(premium)], ["GST at 18%", inr(gst)], ["Total payable", inr(premium + gst)]],
            [40 * mm, 95 * mm],
            header=False,
        ),
        Spacer(1, 3 * mm),
        clause("1.10", "Claim notification period", f"{p['notify_days']} days from the occurrence of the loss. See clause 7.1."),
        clause("1.11", "Jurisdiction", "India. Disputes are subject to the jurisdiction of courts in Mumbai, Maharashtra."),
        PageBreak(),
    ]

    # 2. Insuring clause
    s += [Paragraph("Section 2. Insuring Clause", SECTION)]
    s += [
        clause("2.1", "Cover", "In consideration of the Insured having paid the premium stated in clause 1.9, the Insurer will "
                               "indemnify the Insured against sudden and unforeseen physical loss of, destruction of, or damage "
                               "to the Property Insured at the Locations during the Period of Insurance, caused by any accidental "
                               "cause not excluded under Section 4."),
        clause("2.2", "Basis of settlement", "Items valued on reinstatement value are settled at the cost of repairing or "
                                             "replacing the damaged property with property of like kind and capacity, but not "
                                             "better or more extensive than when new. Stocks are settled at market value at "
                                             "the time and place of loss."),
        clause("2.3", "Limit of liability", "The Insurer's liability for any one loss shall not exceed the sum insured for "
                                            "each item under clause 1.7, or the applicable sub-limit under Section 3, "
                                            "whichever is lower."),
        clause("2.4", "Deductible", "Each claim is reduced by the deductible stated in clause 1.8."),
        Spacer(1, 4 * mm),
    ]

    # 3. Sub-limits
    s += [Paragraph("Section 3. Sub-limits", SECTION)]
    s += [Paragraph("The following limits form part of, and do not increase, the sum insured. They apply after the deductible.", BODY)]
    s += [clause(f"3.{i + 1}", t, v + ".") for i, (t, v) in enumerate(p["sub_limits"])]
    s += [PageBreak()]

    # 4. Exclusions
    fe = p["fire_explosion"]
    s += [Paragraph("Section 4. Exclusions", SECTION), Paragraph("The Insurer will not indemnify the Insured for:", BODY)]
    s += [
        clause("4.1", "War", "Loss or damage caused by war, invasion, act of foreign enemy, hostilities (whether war be declared "
                             "or not), civil war, rebellion, revolution, insurrection, military or usurped power, or confiscation "
                             "or nationalisation by any government or public authority."),
        clause("4.2", "Nuclear", "Loss or damage caused by ionising radiation or contamination by radioactivity from any nuclear "
                                 "fuel or nuclear waste, or by any nuclear weapons material."),
        clause("4.3", "Terrorism", "Loss or damage caused by any act of terrorism. Terrorism cover, where purchased, is provided "
                                   "under a separate policy."),
        KeepTogether([clause("4.4", "Fire and explosion", "")] + [sub(chr(97 + i), t) for i, t in enumerate(fe)]),
        clause("4.5", "Wear and tear", "Wear and tear, gradual deterioration, rust, corrosion, erosion, scratching of painted "
                                       "or polished surfaces, or any loss that develops gradually over time."),
        clause("4.6", "Breakdown", "Mechanical or electrical breakdown or derangement of the machine or apparatus in which it "
                                   "originates. Resulting fire or other insured damage to other property is not excluded."),
        clause("4.7", "Pollution", "Pollution or contamination, unless directly caused by a peril not otherwise excluded."),
        clause("4.8", "Cyber", "Loss of or damage to data or software, or any loss caused by a cyber act or cyber incident, "
                               "unless it results in fire or explosion damage to the Property Insured."),
        clause("4.9", "Consequential loss", "Loss of profit, loss of market, delay, penalties under contract or any other "
                                            "consequential or indirect loss."),
        clause("4.10", "Unexplained loss", "Unexplained disappearance, inventory shortage, or theft without forcible and "
                                           "violent entry to or exit from the premises."),
        clause("4.11", "Wilful act", "Loss or damage caused by the wilful act or gross negligence of the Insured or anyone "
                                     "acting on the Insured's behalf."),
        clause("4.12", "Sanctions", "Any claim where payment would expose the Insurer to a sanction, prohibition or "
                                    "restriction under United Nations resolutions or the laws of India."),
        PageBreak(),
    ]

    # 5. Warranties
    s += [Paragraph("Section 5. Warranties", SECTION),
          Paragraph("The Insured warrants the following throughout the Period of Insurance. If a warranty is breached, the "
                    "Insurer is not liable for any loss connected with that breach.", BODY)]
    s += [
        clause("5.1", "Fire protection", "All fixed fire-fighting installations, including hydrant and deluge systems, "
                                         "foam systems and fire pumps, are maintained in working order and tested at least "
                                         "once every quarter, with test records kept for inspection."),
        clause("5.2", "Hot work", "No welding, cutting or other hot work is carried out without a written hot-work permit, a "
                                  "gas test and a fire watch that continues for at least 60 minutes after the work ends."),
        clause("5.3", "Detection and shutdown", "Hydrocarbon gas detection and emergency shutdown systems are kept operational. "
                                                "Any bypass longer than 24 hours is authorised in writing by the plant manager."),
        clause("5.4", "Unoccupancy", "No Location is left unoccupied for more than 30 consecutive days without written notice "
                                     "to the Insurer."),
        clause("5.5", "Housekeeping", "Combustible waste is removed from process areas at least once every 24 hours."),
        Spacer(1, 4 * mm),
    ]

    # 6. Conditions
    s += [Paragraph("Section 6. General Conditions", SECTION)]
    s += [
        clause("6.1", "Reasonable precautions", "The Insured shall take all reasonable precautions to prevent loss or damage "
                                                "and shall maintain the Property Insured in an efficient condition."),
        clause("6.2", "Alteration of risk", "The Insured shall notify the Insurer in writing of any material change in the "
                                            "business, processes or Locations, and cover for the changed risk depends on the "
                                            "Insurer's written agreement."),
        clause("6.3", "Payment of premium", "No risk is assumed by the Insurer until the premium has been received, in line "
                                            "with Section 64VB of the Insurance Act, 1938."),
        clause("6.4", "Average", "If, at the time of loss, the sum insured for an item is less than 85% of the value of that "
                                 "item, the Insurer is liable only for that proportion of the loss which the sum insured bears "
                                 "to the value."),
        clause("6.5", "Contribution", "If other insurance covers the same loss, the Insurer is liable only for its rateable "
                                      "proportion."),
        clause("6.6", "Subrogation", "The Insured shall do all things reasonably required to enable the Insurer to enforce "
                                     "any rights against third parties, before or after payment of a claim."),
        clause("6.7", "Cancellation", "The Insurer may cancel this policy by giving 15 days' written notice, refunding the "
                                      "unexpired premium pro rata. The Insured may cancel at any time, and the refund is "
                                      "calculated at the Insurer's short-period rates."),
        clause("6.8", "Arbitration", "Disputes on the amount payable only, liability being admitted, are referred to "
                                     "arbitration under the Arbitration and Conciliation Act, 1996."),
        clause("6.9", "Fraud", "If any claim is fraudulent in any respect, all benefit under this policy for that claim is "
                               "forfeited."),
        clause("6.10", "Records and inspection", "The Insurer may inspect the Locations and the Insured's maintenance and "
                                                 "fire-protection records at any reasonable time."),
        PageBreak(),
    ]

    # 7. Claims
    n = p["notify_days"]
    s += [Paragraph("Section 7. Claims Procedure", SECTION)]
    s += [
        clause("7.1", "Notification", f"On the occurrence of any loss or damage that may give rise to a claim, the Insured "
                                      f"shall give written notice to the Insurer as soon as reasonably practicable, and in any "
                                      f"case within {n} days of the occurrence. A claim notified after {n} days may be declined "
                                      f"to the extent that the delay has prejudiced the Insurer."),
        clause("7.2", "Police report", "Loss or damage by theft, riot, strike or malicious act shall be reported to the police "
                                       "within 24 hours of discovery."),
        clause("7.3", "Claim documents", "The Insured shall submit a written claim with supporting documents, including a "
                                         "statement of loss and repair or replacement estimates, within 60 days of the "
                                         "occurrence, or within any longer period the Insurer allows in writing."),
        clause("7.4", "Preservation and mitigation", "The Insured shall take all reasonable steps to minimise the loss and "
                                                     "shall preserve damaged property for inspection by the surveyor, unless "
                                                     "disposal is needed for safety or to prevent further loss."),
        clause("7.5", "Survey", "The Insurer will appoint a licensed surveyor and loss assessor in accordance with applicable "
                                "IRDAI regulations. The Insured shall give the surveyor access to the Locations, records and "
                                "personnel."),
        clause("7.6", "Settlement", "The Insurer will settle or reject the claim in accordance with applicable IRDAI regulations "
                                    "after receiving the surveyor's final report and all documents reasonably required."),
        Spacer(1, 10 * mm),
        Paragraph(f"Signed for and on behalf of {p['insurer']}.", BODY),
        Paragraph("Specimen document: not signed and not a contract of insurance.", SMALL),
    ]
    return s


class NumberedCanvas(rl_canvas.Canvas):
    """Draws 'Page X of Y' and a running header on every page (two-pass)."""

    def __init__(self, *args, policy: dict, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved: list[dict] = []
        self._policy = policy

    def showPage(self):  # noqa: N802 (reportlab API)
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._decorate(total)
            super().showPage()
        super().save()

    def _decorate(self, total: int):
        p = self._policy
        w, h = A4
        self.setStrokeColor(TEAL)
        self.setLineWidth(0.8)
        self.line(18 * mm, h - 14 * mm, w - 18 * mm, h - 14 * mm)
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#555555"))
        self.drawString(18 * mm, h - 12 * mm, f"{p['insurer']} · Industrial All Risks Policy")
        self.drawRightString(w - 18 * mm, h - 12 * mm, "SPECIMEN · synthetic test document")
        self.line(18 * mm, 15 * mm, w - 18 * mm, 15 * mm)
        self.drawString(18 * mm, 10 * mm, f"Policy {p['policy_no']} · {p['version']}")
        self.setFont("Helvetica-Bold", 9)
        self.setFillColor(colors.black)
        self.drawRightString(w - 18 * mm, 10 * mm, f"Page {self._pageNumber} of {total}")


def render(p: dict) -> Path:
    path = OUT_DIR / p["file"]
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=f"Industrial All Risks Policy {p['policy_no']} ({p['version']})",
        author=p["insurer"],
        subject="Synthetic specimen policy wording for InsureGuard testing. All parties fictional.",
        creator="InsureGuard samples/generate_policy_wordings.py",
    )
    doc.build(build_story(p), canvasmaker=lambda *a, **k: NumberedCanvas(*a, policy=p, **k))
    return path


def main() -> None:
    for p in POLICIES:
        print("wrote", render(p).relative_to(OUT_DIR.parent))


if __name__ == "__main__":
    main()
