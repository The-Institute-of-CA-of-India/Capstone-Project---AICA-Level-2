"""Balance confirmation letters, one page per party."""
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle
import scan
from export_pdf import fonts, inr

def parties(d):
    out = []
    for n, L in sorted(d["ledgers"].items(), key=lambda x: x[0].lower()):
        chain = " ".join(L.get("chain", [])).upper()
        if abs(L["cy"]) >= 0.005 and (scan.kind(L) == "party" or "UNSECURED" in chain):
            out.append((n, L["cy"], "CREDITOR" in chain))
    return out

def export(model, d, path):
    rows = parties(d)
    if not rows: raise ValueError("No debtor, creditor or unsecured loan ledger has a balance.")
    F, FB = fonts()
    p = ParagraphStyle("p", fontName=F, fontSize=10.5, leading=15, spaceAfter=6)
    b = ParagraphStyle("b", parent=p, fontName=FB)
    h = ParagraphStyle("h", parent=b, fontSize=13, alignment=1, spaceAfter=2)
    c = ParagraphStyle("c", parent=p, fontSize=9, alignment=1, spaceAfter=10)
    s = d["sign"]
    entity = d["entity"] or d["company"]
    info = d.get("tax", {}).get("info", {})
    year = d["fy_start"] + 1
    auditor = s["firm"] or "____________________"
    who = {"Partnership Firm": "Partner", "Proprietorship": "Proprietor", "HUF": "Karta"}.get(d["constitution"], "Authorised signatory")
    story = []
    for i, (name, bal, creditor) in enumerate(rows):
        if i: story.append(PageBreak())
        side = "Debit (receivable from you)" if bal > 0 else "Credit (payable to you)"
        story += [Paragraph(escape(entity), h), Paragraph(escape(info.get("address", "")), c),
                  Paragraph(f"Ref: BC/{year}/{i + 1:03d} &nbsp;&nbsp;&nbsp;&nbsp; Date: ______________", p),
                  Paragraph(f"To,<br/>{escape(name)}<br/>Address: ______________________________", p),
                  Paragraph(f"Subject: Confirmation of balance as at 31 March {year}", b),
                  Paragraph("Dear Sir / Madam,", p),
                  Paragraph("For the audit of our accounts, please confirm the balance of your account as shown in our books:", p),
                  Table([[Paragraph(f"Balance as at 31 March {year}", b), Paragraph(f"Rs. {inr(abs(bal))} &nbsp; {side}", b)]],
                        colWidths=[65 * mm, 105 * mm], style=TableStyle([("GRID", (0, 0), (-1, -1), 0.6, colors.black),
                                                                          ("VALIGN", (0, 0), (-1, -1), "MIDDLE")])),
                  Spacer(1, 3 * mm),
                  Paragraph(f"Please sign the reply below and send it <b>directly to our auditors, {escape(auditor)}</b>, within 15 days. "
                            "If your balance differs, attach your ledger account. This is not a request for payment.", p)]
        if creditor and bal < 0:
            story.append(Paragraph("Please also state whether you are a micro or small enterprise under the MSMED Act, 2006, "
                                   "and give your Udyam registration number.", p))
        story += [Spacer(1, 2 * mm), Paragraph("Yours faithfully,", p), Paragraph(f"For {escape(entity)}", p), Spacer(1, 9 * mm),
                  Paragraph(who, p), Spacer(1, 4 * mm),
                  Table([[""]], colWidths=[170 * mm], rowHeights=[1], style=TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.6, colors.black, None, (3, 3))])),
                  Spacer(1, 3 * mm), Paragraph("REPLY TO THE AUDITORS", h),
                  Paragraph(f"To: {escape(auditor)}, Chartered Accountants<br/>Ref: BC/{year}/{i + 1:03d} &nbsp; Party: {escape(name)}", p),
                  Paragraph(f"The balance of Rs. {inr(abs(bal))} {side.split()[0]} in the books of {escape(entity)} as at 31 March {year}:", p),
                  Paragraph("[ &nbsp; ] agrees with our books.<br/>[ &nbsp; ] does not agree. Balance in our books: Rs. ______________ (statement attached).", p)]
        if creditor and bal < 0:
            story.append(Paragraph("MSME status: Micro / Small / Not applicable &nbsp;&nbsp; Udyam No.: ____________________", p))
        story += [Spacer(1, 5 * mm), Paragraph("PAN: ______________ &nbsp;&nbsp; Name: ______________ &nbsp;&nbsp; Signature and stamp: ______________", p)]
    SimpleDocTemplate(path, pagesize=A4, topMargin=14 * mm, bottomMargin=12 * mm, leftMargin=20 * mm, rightMargin=20 * mm,
                      title=f"{entity} - Balance confirmations").build(story)
    return len(rows)
