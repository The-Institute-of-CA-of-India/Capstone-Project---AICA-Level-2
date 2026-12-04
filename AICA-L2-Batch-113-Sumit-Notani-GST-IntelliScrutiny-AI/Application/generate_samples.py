"""
Regenerates the synthetic demonstration files:
  Sample_Inputs/sample_notice.pdf          (fictional ASMT-10)
  Sample_Outputs/sample_output.xlsx        (engine output)
  Sample_Outputs/sample_reply.docx         (offline-template draft reply)
  Sample_Outputs/sample_report.pdf         (analysis report)
Run:  python generate_samples.py
All content is SYNTHETIC and prepared exclusively for educational demonstration.
"""
import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IN_DIR = os.path.join(ROOT, "Sample_Inputs")
OUT_DIR = os.path.join(ROOT, "Sample_Outputs")

SYN = "SYNTHETIC DOCUMENT - PREPARED EXCLUSIVELY FOR EDUCATIONAL DEMONSTRATION (AICA LEVEL 2 CAPSTONE). NOT A REAL NOTICE."


def make_notice(path):
    ss = getSampleStyleSheet()
    B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=10, leading=14)
    C = ParagraphStyle("C", parent=B, alignment=1)
    R = ParagraphStyle("R", parent=B, textColor=colors.red, alignment=1, fontSize=8.5)
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm, title="Synthetic ASMT-10")
    E = [Paragraph(SYN, R), Spacer(1, 6),
         Paragraph("<b>FORM GST ASMT-10</b><br/>[See rule 99]", C),
         Paragraph("<b>Notice for intimating discrepancies in the return after scrutiny</b>", C),
         Paragraph("Office of the Deputy Commissioner of State Tax, Ward-7, Fictional Nagar (SYNTHETIC)", C),
         Spacer(1, 8)]
    meta = [["Reference No.", "ASMT10/FN/W7/2023-24/0457"],
            ["Date of notice", "18-11-2026"],
            ["To", "ABC Trading Enterprises (fictional)"],
            ["Name of the taxpayer", "ABC Trading Enterprises"],
            ["GSTIN", "27AAAAA0000A1Z5 (dummy format - not a real GSTIN)"],
            ["Address", "Unit 1, Imaginary Market, Fictional Nagar - 400000"],
            ["Tax Period", "April 2023 to March 2024"],
            ["Financial Year", "2023-24"]]
    t = Table(meta, colWidths=[55 * mm, 115 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                           ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F7"))]))
    E += [t, Spacer(1, 8)]
    E.append(Paragraph(
        "This is to inform that during scrutiny of the returns furnished by you for the above mentioned tax "
        "period under Section 61 of the CGST Act, 2017 read with Rule 99 of the CGST Rules, 2017, the following "
        "discrepancies have been noticed:", B))
    E.append(Spacer(1, 4))
    disc = [["Sl.", "Description of discrepancy", "IGST (Rs.)", "CGST (Rs.)", "SGST (Rs.)", "Total (Rs.)"],
            ["1", Paragraph("Short declaration of output tax liability: tax liability declared in GSTR-1 "
                            "(Rs. 18,50,000) exceeds liability declared in GSTR-3B (Rs. 17,00,000)", B),
             "60,000", "45,000", "45,000", "1,50,000"],
            ["2", Paragraph("Excess Input Tax Credit availed: ITC availed in GSTR-3B (Rs. 10,40,000) exceeds "
                            "ITC available in GSTR-2B (Rs. 9,55,000), contrary to Section 16(2)(aa) of the "
                            "CGST Act, 2017 and Rule 36(4) of the CGST Rules, 2017", B),
             "35,000", "25,000", "25,000", "85,000"],
            ["", "Total discrepancy", "95,000", "70,000", "70,000", "2,35,000"]]
    t = Table(disc, colWidths=[9 * mm, 77 * mm, 21 * mm, 21 * mm, 21 * mm, 22 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B2545")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]))
    E += [t, Spacer(1, 8)]
    E.append(Paragraph("Total tax involved: Rs. 2,35,000/- (Rupees Two Lakh Thirty-Five Thousand only), along with "
                       "applicable interest under Section 50 of the CGST Act, 2017.", B))
    E.append(Spacer(1, 6))
    E.append(Paragraph(
        "You are hereby directed to explain the reasons for the aforesaid discrepancies within 30 days from the "
        "date of service of this notice. If no explanation is received by the aforesaid date, it will be presumed "
        "that you have nothing to say in the matter and proceedings in accordance with law may be initiated "
        "against you, including under Section 73 of the CGST Act, 2017, without making any further reference to "
        "you in this regard.", B))
    E.append(Spacer(1, 6))
    E.append(Paragraph("<b>Documents required to be furnished along with the reply:</b>", B))
    for d in ["1. Reconciliation of outward tax liability between GSTR-1 and GSTR-3B for FY 2023-24",
              "2. Reconciliation of ITC between GSTR-3B and GSTR-2B for FY 2023-24",
              "3. Copies of credit notes, amendments and supporting documents relied upon",
              "4. Proof of payment of tax, if any, made through Form GST DRC-03"]:
        E.append(Paragraph(d, B))
    E.append(Spacer(1, 6))
    E.append(Paragraph("You may reply in Form GST ASMT-11.", B))
    E.append(Spacer(1, 14))
    E.append(Paragraph("Proper Officer: Deputy Commissioner of State Tax, Ward-7, Fictional Nagar (SYNTHETIC)", B))
    E.append(Paragraph("Signature: [Digitally signed - SYNTHETIC]", B))
    E.append(Spacer(1, 10))
    E.append(Paragraph(SYN, R))
    doc.build(E)


def main():
    import sys
    sys.path.insert(0, HERE)
    from engine import reconcile_source
    from legal_rag import LegalRetriever
    from notice_parser import extract_pdf_text, offline_extract
    from reports import build_docx, build_pdf, build_xlsx
    from workflows import TEMPLATE_LABEL, deterministic_checks, offline_reply

    os.makedirs(IN_DIR, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    notice_path = os.path.join(IN_DIR, "sample_notice.pdf")
    make_notice(notice_path)

    with open(notice_path, "rb") as f:
        ext = extract_pdf_text(f.read())
    notice = offline_extract(ext["text"])
    result = reconcile_source(os.path.join(IN_DIR, "sample.csv"), notice.get("financial_year") or "2023-24")
    hits, _ = LegalRetriever().search("GSTR-1 vs GSTR-3B short liability and excess ITC GSTR-2B scrutiny ASMT-10 "
                                      "reply section 61 rule 99", notice.get("financial_year"))
    explanations = ("The differences arise mainly from a duplicate invoice amended in a later month, credit notes "
                    "reported in the following financial year, an advance taxed in FY 2022-23, ITC of the previous "
                    "year availed in April 2023, ITC re-availed under rule 37 and reverse charge ITC. (SYNTHETIC)")
    reply = offline_reply(notice, result, explanations, hits)
    findings = [f"{i.severity}: {i.message}" for i in result.issues] + deterministic_checks(reply, result, notice)

    with open(os.path.join(OUT_DIR, "sample_output.xlsx"), "wb") as f:
        f.write(build_xlsx(result, notice))
    with open(os.path.join(OUT_DIR, "sample_reply.docx"), "wb") as f:
        f.write(build_docx(reply, notice, result, TEMPLATE_LABEL))
    with open(os.path.join(OUT_DIR, "sample_report.pdf"), "wb") as f:
        f.write(build_pdf(notice, result, findings, [h.entry for h in hits],
                          observations="SYNTHETIC CASE. Unresolved difference of Rs. 25,000 requires examination "
                                       "of the rate-difference item (evidence pending) and the residual ITC "
                                       "difference before any conclusion is drawn.",
                          case_title="ABC Trading Enterprises (SYNTHETIC) - ASMT-10 - FY 2023-24"))
    print("Notice fields extracted (offline):")
    for k in ("notice_type", "taxpayer_name", "gstin", "notice_reference", "notice_date", "financial_year",
              "tax_amount", "response_deadline"):
        print(f"  {k}: {notice.get(k)}")
    print(f"Reconciled: {result.reconciled_pct}%  Unresolved: {result.total_unresolved}")
    print("Sample files written to", IN_DIR, "and", OUT_DIR)


if __name__ == "__main__":
    main()
