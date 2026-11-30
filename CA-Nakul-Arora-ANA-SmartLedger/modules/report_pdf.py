"""Stage 5b - PDF report (ReportLab), generated in memory."""
from __future__ import annotations

import io
from xml.sax.saxutils import escape

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (CondPageBreak, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from .config import APP_NAME, APP_TAGLINE, CATEGORIES, FIRM_NAME, FIRM_URL, REVIEW_STATUSES
from .report_common import DISCLAIMER, EXPOSURE_NOTE, GENERATOR, LIMITATIONS, RISK_NOTE, WORKFLOW, rule_descriptions
from .utils import format_inr

NAVY = colors.HexColor("#0B1F3A")
GOLD = colors.HexColor("#B8975A")
MUTED = colors.HexColor("#6B7280")
LIGHT = colors.HexColor("#F3EEE3")
AI_BG = colors.HexColor("#EEF2F8")
OFFLINE_BG = colors.HexColor("#FDF3E1")
RISK_BG = {"High": colors.HexColor("#FBE4E2"), "Medium": colors.HexColor("#FDF0D9"), "Low": colors.HexColor("#E3EDF4")}

_ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=_ss["Heading1"], fontName="Helvetica-Bold", fontSize=13, textColor=NAVY,
                    spaceBefore=10, spaceAfter=6)
H2 = ParagraphStyle("H2", parent=_ss["Heading2"], fontName="Helvetica-Bold", fontSize=10.5, textColor=NAVY,
                    spaceBefore=6, spaceAfter=4)
BODY = ParagraphStyle("Body", parent=_ss["BodyText"], fontName="Helvetica", fontSize=9, leading=12.5,
                      alignment=TA_LEFT, spaceAfter=4)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=7.5, leading=9.5)
CELL = ParagraphStyle("Cell", parent=BODY, fontSize=7.5, leading=9.5, spaceAfter=0)
BULLET = ParagraphStyle("Bullet", parent=BODY, leftIndent=10, bulletIndent=0)
TAG = ParagraphStyle("Tag", parent=BODY, fontName="Helvetica-Bold", fontSize=8, textColor=NAVY)


def _p(text, style=BODY):
    return Paragraph(escape(str(text)), style)


def _table(data, widths, header=True, risk_col=None, zebra=True):
    rows = [[c if isinstance(c, Paragraph) else _p(c, CELL) for c in row] for row in data]
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#D1D5DB")),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY)]
        rows[0] = [Paragraph(f"<font color='white'><b>{escape(str(c.text if isinstance(c, Paragraph) else c))}"
                             f"</b></font>", CELL) for c in data[0]]
        t = Table(rows, colWidths=widths, repeatRows=1)
    if risk_col is not None:
        for i, row in enumerate(data[1:], 1):
            if row[risk_col] in RISK_BG:
                style.append(("BACKGROUND", (risk_col, i), (risk_col, i), RISK_BG[row[risk_col]]))
    t.setStyle(TableStyle(style))
    return t


def _boxed(flowables, bg, border):
    t = Table([[flowables]], colWidths=[174 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("BOX", (0, 0), (-1, -1), 0.8, border),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t


def _decorate(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setFillColor(NAVY)
    canvas.rect(0, h - 22 * mm, w, 22 * mm, fill=1, stroke=0)
    canvas.setFillColor(GOLD)
    canvas.rect(0, h - 23 * mm, w, 1 * mm, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 15)
    canvas.drawString(18 * mm, h - 12 * mm, APP_NAME)
    canvas.setFont("Helvetica", 8.5)
    canvas.drawString(18 * mm, h - 17.5 * mm, APP_TAGLINE)
    canvas.setFillColor(GOLD)
    canvas.drawRightString(w - 18 * mm, h - 12 * mm, FIRM_URL)
    canvas.setFillColor(colors.white)
    canvas.drawRightString(w - 18 * mm, h - 17.5 * mm, FIRM_NAME)
    canvas.setStrokeColor(GOLD)
    canvas.line(18 * mm, 14 * mm, w - 18 * mm, 14 * mm)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(18 * mm, 9.5 * mm, f"Confidential - for professional review only | {GENERATOR}")
    canvas.drawRightString(w - 18 * mm, 9.5 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf_report(findings: pd.DataFrame, summary: dict, cfg, meta: dict, ai=None,
                     ai_content: dict | None = None) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=30 * mm,
                            bottomMargin=20 * mm, title=f"{APP_NAME} - Ledger Scrutiny Report",
                            author=FIRM_NAME, subject="Ledger scrutiny exception report")
    s = summary
    story = [
        Paragraph("Ledger Scrutiny &amp; Financial Exception Report", ParagraphStyle(
            "T", parent=H1, fontSize=17, spaceBefore=0, spaceAfter=2)),
        _p(f"Entity: {meta.get('entity', '-')}   |   Generated: {meta.get('generated_at', '-')}   |   "
           f"Reviewer: {meta.get('reviewer') or 'Not specified'}", SMALL),
        Spacer(1, 6),
    ]

    # Legend for content provenance
    story.append(_boxed([_p("How to read this report", TAG), _p(
        "[D] Deterministic findings - produced by Python rules; all figures computed by Python.  "
        "[AI] AI-assisted interpretation - generated by Google Gemini or OpenAI (as labelled) from masked data; requires professional review.  "
        "[T] Offline template - deterministic text, not AI-generated.", SMALL)], LIGHT, GOLD))

    # 1. Scope
    story.append(Paragraph("1. Scope of analysis", H1))
    vinfo = meta.get("validation", {})
    story.append(_table([
        ["Item", "Detail"],
        ["Source file", meta.get("file_name", "-")],
        ["Financial period", f"{cfg.period_start:%d-%b-%Y} to {cfg.period_end:%d-%b-%Y}"],
        ["Rows received / analysed", f"{vinfo.get('rows_received', s['total_transactions'])} / {s['total_transactions']}"],
        ["Date range in data", f"{vinfo.get('date_min', '-')} to {vinfo.get('date_max', '-')}"],
        ["Materiality threshold", f"INR {format_inr(cfg.materiality, 0)}"],
        ["Checks applied", f"{len(cfg.enabled_checks)} of {len(CATEGORIES)} deterministic rules"],
    ], [55 * mm, 119 * mm]))

    # 2. Executive summary
    story.append(Paragraph("2. Executive summary", H1))
    story.append(Paragraph("2.1 Deterministic summary [D]", H2))
    story.append(_p(
        f"{s['total_transactions']} transactions with a gross value of INR {format_inr(s['total_value'])} were "
        f"scrutinised. {s['total_exceptions']} exception indicators were raised on {s['flagged_transactions']} unique "
        f"transactions ({s['flagged_pct']:.1f}%), of which {s['high_risk_exceptions']} are High risk. Unique financial "
        f"exposure is INR {format_inr(s['unique_exposure'])} (gross before de-duplication: "
        f"INR {format_inr(s['gross_flagged_amount'])}; {s['multi_exception_transactions']} transactions carry "
        f"multiple flags)."))
    kpi = [["Total transactions", "Total value (INR)", "Txns flagged", "Exceptions", "High risk", "Unique exposure (INR)"],
           [str(s["total_transactions"]), format_inr(s["total_value"], 0), str(s["flagged_transactions"]),
            str(s["total_exceptions"]), str(s["high_risk_exceptions"]), format_inr(s["unique_exposure"], 0)]]
    story.append(_table(kpi, [29 * mm] * 6))
    story.append(_p(EXPOSURE_NOTE, SMALL))
    if ai is not None and ai_content:
        tag = "[AI]" if ai.is_ai else "[T]"
        story.append(Paragraph(f"2.2 {'AI-assisted' if ai.is_ai else 'Offline template'} summary {tag}", H2))
        story.append(_boxed([_p(ai.label, TAG), _p(ai_content.get("executive_summary", ""))],
                            AI_BG if ai.is_ai else OFFLINE_BG, NAVY if ai.is_ai else GOLD))

    # 3. Exception summary
    cat_rows = [["Category", "Findings", "Gross amount (INR)"]] + [
        [c["category_label"], str(c["findings"]), format_inr(c["amount"])] for c in s["by_category"]]
    risk_rows = [["Risk", "Findings"]] + [[k, str(v)] for k, v in s["by_risk"].items()]
    pair = Table([[_table(cat_rows, [62 * mm, 18 * mm, 32 * mm]),
                   _table(risk_rows, [30 * mm, 22 * mm], risk_col=0)]], colWidths=[116 * mm, 58 * mm])
    pair.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(KeepTogether([Paragraph("3. Exception summary [D]", H1), pair]))
    story.append(_p(RISK_NOTE.format(mat=format_inr(cfg.materiality, 0)), SMALL))

    story.append(Paragraph("3.1 High-risk findings (top 25 by amount)", H2))
    high = findings[findings["risk"] == "High"].sort_values("amount", ascending=False).head(25)
    rows = [["ID", "Date", "Ledger", "Category", "Amount (INR)", "Reason", "Review"]] + [
        [f.finding_id, f"{f.date:%d-%m-%Y}", f.ledger, f.category_label, format_inr(f.amount), f.reason,
         f.review_status] for f in high.itertuples()]
    story.append(_table(rows, [18 * mm, 18 * mm, 24 * mm, 25 * mm, 19 * mm, 48 * mm, 22 * mm]) if len(rows) > 1
                 else _p("No High-risk findings."))

    # 4. AI-assisted observations
    story.append(CondPageBreak(60 * mm))
    story.append(Paragraph("4. AI-assisted observations", H1))
    if ai is None or not ai_content:
        story.append(_p("No AI-assisted interpretation was generated. This report relies on deterministic findings only."))
    else:
        tag = "[AI]" if ai.is_ai else "[T]"
        story.append(_boxed([_p(f"{ai.label} - {ai.generated_at}", TAG)],
                            AI_BG if ai.is_ai else OFFLINE_BG, NAVY if ai.is_ai else GOLD))
        for title, key in [("Professional observations", "observations"),
                           ("Potential accounting implications (subject to verification)", "accounting_implications")]:
            story.append(Paragraph(f"{title} {tag}", H2))
            story += [Paragraph(escape(str(x)), BULLET, bulletText="\u2022") for x in ai_content.get(key, [])]
        if ai.guard_warnings:
            story.append(Paragraph("Hallucination guard warnings", H2))
            story += [Paragraph(escape(w), BULLET, bulletText="!") for w in ai.guard_warnings]
        if ai_content.get("client_queries"):
            story.append(Paragraph(f"Draft client queries {tag} - for reviewer approval before issue", H2))
            q = [["#", "Finding ID(s)", "Draft query"]] + [
                [str(i), ", ".join(x.get("finding_ids", [])), x.get("query", "")]
                for i, x in enumerate(ai_content["client_queries"], 1)]
            story.append(_table(q, [8 * mm, 30 * mm, 136 * mm]))

    # 5. Recommended actions
    story.append(CondPageBreak(50 * mm))
    story.append(Paragraph("5. Recommended actions", H1))
    story.append(Paragraph("5.1 Verification procedures by category [D]", H2))
    present = list(dict.fromkeys(findings["category"]))
    story.append(_table([["Category", "Recommended verification procedure"]] +
                        [[CATEGORIES[c]["label"], CATEGORIES[c]["procedure"]] for c in present],
                        [45 * mm, 129 * mm]))
    if ai is not None and ai_content:
        tag = "[AI]" if ai.is_ai else "[T]"
        story.append(Paragraph(f"5.2 Suggested corrective actions {tag} - subject to verification", H2))
        story += [Paragraph(escape(str(x)), BULLET, bulletText="•") for x in ai_content.get("corrective_actions", [])]

    # 6. Review status
    story.append(Paragraph("6. Human-in-the-loop review status", H1))
    counts = findings["review_status"].value_counts().reindex(REVIEW_STATUSES, fill_value=0)
    story.append(_table([["Status", "Findings"]] + [[k, str(int(v))] for k, v in counts.items()], [80 * mm, 30 * mm]))
    if meta.get("ai_reviewed"):
        story.append(_p(f"AI-assisted content reviewed by: {meta.get('reviewer') or 'reviewer'}.", SMALL))

    # 7. Methodology, limitations and disclaimer
    story.append(PageBreak())
    story.append(Paragraph("7. Methodology", H1))
    story.append(_table([["Stage", "Performed by", "Description"]] + [list(w) for w in WORKFLOW],
                        [48 * mm, 36 * mm, 90 * mm]))
    story.append(Spacer(1, 6))
    story.append(_table([["Category", "Rule applied", "Base risk"]] + [list(x) for x in rule_descriptions(cfg)],
                        [42 * mm, 112 * mm, 20 * mm]))
    story.append(Paragraph("8. Limitations", H1))
    story += [Paragraph(escape(x), BULLET, bulletText="•") for x in LIMITATIONS]
    story.append(KeepTogether([Paragraph("9. Professional judgement disclaimer", H1),
                               _boxed([_p(DISCLAIMER, SMALL)], LIGHT, GOLD)]))

    doc.build(story, onFirstPage=_decorate, onLaterPages=_decorate)
    return buf.getvalue()
