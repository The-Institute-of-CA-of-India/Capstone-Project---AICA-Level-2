"""
report_generator.py
===================
Creates the downloadable Microsoft Word (.docx) files with python-docx:

  * Simulated ITAT order
  * Advocacy performance report
  * Pressure-test preparation report
  * Hearing transcript

Formatting: Bookman Old Style, 12 pt, black and white, justified, numbered
paragraphs, page numbers, and a disclaimer header on EVERY page:

    SIMULATED JUDICIAL ORDER / FOR EDUCATIONAL PURPOSES ONLY /
    NOT AN AUTHENTIC ITAT ORDER

No seals, emblems or signatures are reproduced.
"""

from __future__ import annotations

import io

from docx import Document
from docx.enum.section import WD_ORIENT  # noqa: F401  (kept for readers who want landscape)
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = "Bookman Old Style"
BLACK = RGBColor(0, 0, 0)
DISCLAIMER = ["SIMULATED JUDICIAL ORDER", "FOR EDUCATIONAL PURPOSES ONLY", "NOT AN AUTHENTIC ITAT ORDER"]


def format_inr(value) -> str:
    try:
        whole = int(round(float(value)))
    except (TypeError, ValueError):
        return str(value)
    s = str(abs(whole))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return ("-" if whole < 0 else "") + s


# ---------------------------------------------------------------------------
# Document set-up helpers
# ---------------------------------------------------------------------------

def _set_font(run, size=12, bold=False, italic=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = BLACK
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), FONT)


def _page_number_field(paragraph):
    """Insert 'Page X of Y' using Word field codes."""
    def field(code):
        run = paragraph.add_run()
        _set_font(run, 9)
        for tag, text in (("begin", None), (None, code), ("end", None)):
            if tag:
                el = OxmlElement("w:fldChar")
                el.set(qn("w:fldCharType"), tag)
            else:
                el = OxmlElement("w:instrText")
                el.set(qn("xml:space"), "preserve")
                el.text = text
            run._r.append(el)
    r = paragraph.add_run("Page ")
    _set_font(r, 9)
    field("PAGE")
    r = paragraph.add_run(" of ")
    _set_font(r, 9)
    field("NUMPAGES")


def new_document(header_lines=None) -> Document:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = FONT
    style.font.size = Pt(12)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    for section in doc.sections:
        section.top_margin = Cm(2.8)
        section.bottom_margin = Cm(2.4)
        section.left_margin = Cm(3.0)
        section.right_margin = Cm(2.5)
        header = section.header.paragraphs[0]
        header.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for i, line in enumerate(header_lines or DISCLAIMER):
            run = header.add_run(line + ("\n" if i < len(header_lines or DISCLAIMER) - 1 else ""))
            _set_font(run, 9, bold=True)
        _bottom_border(header)
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = footer.add_run("NyayaSim - educational simulation - not an authentic proceeding    |    ")
        _set_font(run, 8, italic=True)
        _page_number_field(footer)
    return doc


def _bottom_border(paragraph):
    ppr = paragraph._p.get_or_add_pPr()
    border = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "000000")):
        bottom.set(qn(k), v)
    border.append(bottom)
    ppr.append(border)


def heading(doc, text, size=12, center=False, space_before=10):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    _set_font(p.add_run(text), size, bold=True)
    return p


def para(doc, text, number=None, bold_prefix=None, italic=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=12):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    if number is not None:
        p.paragraph_format.left_indent = Cm(1.0)
        p.paragraph_format.first_line_indent = Cm(-1.0)
        _set_font(p.add_run(f"{number}.\t"), size)
    if bold_prefix:
        _set_font(p.add_run(bold_prefix), size, bold=True)
    _set_font(p.add_run(str(text)), size, italic=italic)
    return p


def table(doc, headers, rows, widths=None):
    """Bordered table. Pass headers=None for a simple two-column particulars table without a header row."""
    cols = len(headers) if headers else len(rows[0])
    t = doc.add_table(rows=1 if headers else 0, cols=cols)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, h in enumerate(headers or []):
        cell = t.rows[0].cells[i]
        cell.text = ""
        _set_font(cell.paragraphs[0].add_run(str(h)), 10, bold=True)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            _set_font(cells[i].paragraphs[0].add_run(str(v)), 10)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph()
    return t


def to_bytes(doc) -> bytes:
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# 1. Simulated order
# ---------------------------------------------------------------------------

def order_docx(order: dict, case: dict) -> bytes:
    doc = new_document()
    heading(doc, order.get("bench_title") or "IN THE INCOME TAX APPELLATE TRIBUNAL (SIMULATED)", 13, True, 0)
    heading(doc, "BEFORE THE JUDICIAL MEMBER AND THE ACCOUNTANT MEMBER (SIMULATED BENCH)", 11, True, 0)
    heading(doc, order.get("appeal_line", ""), 12, True, 4)
    table(doc, None, [
        ["Appellant", order.get("appellant") or case.get("appellant", "")],
        ["Respondent", order.get("respondent") or case.get("respondent", "")],
        ["Assessee represented by", order.get("appearances", {}).get("assessee", "")],
        ["Revenue represented by", order.get("appearances", {}).get("revenue", "")],
        ["Nature of proceedings", "Simulated hearing generated by NyayaSim for training"],
    ], widths=[5.5, 10])
    heading(doc, "O R D E R", 13, True)

    n = 1
    def numbered(text):
        nonlocal n
        for chunk in [c.strip() for c in str(text).split("\n\n") if c.strip()]:
            para(doc, chunk, number=n)
            n += 1

    sections = [
        ("Background of the appeal", order.get("background")),
        ("Brief facts", order.get("brief_facts")),
        ("Findings of the Assessing Officer", order.get("ao_findings")),
        ("Findings of the CIT(A)", order.get("cita_findings")),
        ("Submissions of the Authorised Representative", order.get("ar_submissions")),
        ("Submissions of the Departmental Representative", order.get("dr_submissions")),
    ]
    heading(doc, "Grounds of appeal")
    for i, g in enumerate(order.get("grounds", []), start=1):
        para(doc, g, bold_prefix=f"Ground {i}: ")
    for title, body in sections:
        if body:
            heading(doc, title)
            numbered(body)
    if order.get("evidence_considered"):
        heading(doc, "Documentary evidence considered")
        for e in order["evidence_considered"]:
            para(doc, f"- {e}")
    heading(doc, "Discussion and findings")
    numbered(order.get("discussion", ""))
    heading(doc, "Ground-wise adjudication")
    table(doc, ["Ground", "Finding", "Decision"],
          [[g.get("ground", ""), g.get("finding", ""), g.get("decision", "")] for g in order.get("ground_wise", [])],
          widths=[4.5, 8, 3])
    heading(doc, "Result")
    numbered(f"{order.get('operative_conclusion', '')}\n\nIn the result: {order.get('outcome', '')}.")
    if order.get("unverified_points"):
        heading(doc, "Points requiring further legal research or professional verification")
        for u in order["unverified_points"]:
            para(doc, f"- {u}")
    para(doc, "Pronounced in the simulated proceedings.", align=WD_ALIGN_PARAGRAPH.CENTER, italic=True)
    table(doc, None, [["JUDICIAL MEMBER (Simulated)", "ACCOUNTANT MEMBER (Simulated)"]], widths=[7.7, 7.7])
    para(doc, "No signature or seal is reproduced. This document was generated by an AI-assisted educational "
              "simulation (NyayaSim, developed by CA Manjunath M. Hegde). It is not an order of the Income Tax "
              "Appellate Tribunal and must not be relied upon or cited." +
         (" Generated in OFFLINE DEMONSTRATION MODE from a pre-written template." if order.get("offline") else ""),
         italic=True, size=10)
    return to_bytes(doc)


# ---------------------------------------------------------------------------
# 2. Advocacy report
# ---------------------------------------------------------------------------

REPORT_HEADER = ["NYAYASIM ADVOCACY PERFORMANCE REPORT", "FOR EDUCATIONAL PURPOSES ONLY",
                 "SIMULATED PROCEEDINGS - NOT AN AUTHENTIC ITAT RECORD"]


def scorecard_docx(card: dict, case: dict, hearing: dict) -> bytes:
    doc = new_document(REPORT_HEADER)
    heading(doc, "ADVOCACY PERFORMANCE REPORT", 14, True, 0)
    para(doc, f"Authorised Representative: CA Manjunath M. Hegde | Case: {case.get('assessee', '')} | "
              f"AY {case.get('assessment_year', '')} | Bench temperament: {hearing.get('temperament')} | "
              f"Hearing length: {hearing.get('length')}", align=WD_ALIGN_PARAGRAPH.CENTER, size=10)
    heading(doc, f"Overall score: {card['overall']} / 100  -  {card['grade']}", 13, True)
    if card.get("normalised"):
        para(doc, f"Raw score {card['raw_score']} out of {card['applicable_max']} applicable marks, normalised to 100 "
                  "because one or more criteria were not applicable.", italic=True, size=10)
    table(doc, ["Criterion", "Score", "Max", "Reason"],
          [[c["name"], c["score"] if c["applicable"] else "N/A", c["max"], c["reason"]] for c in card["criteria"]],
          widths=[4.5, 1.5, 1.2, 8.5])
    lists = [("Strengths", "strengths"), ("Weaknesses", "weaknesses"), ("Missed arguments", "missed_arguments"),
             ("Unanswered questions", "unanswered_questions"),
             ("Evidence that could have been better presented", "evidence_improvements"),
             ("Suggested improvements", "suggestions")]
    for title, key in lists:
        if card.get(key):
            heading(doc, title)
            for i, item in enumerate(card[key], start=1):
                para(doc, item, number=i)
    if card.get("factual_errors"):
        heading(doc, "Factual errors and corrections")
        table(doc, ["Statement made", "Issue", "Corrected?", "Correction"],
              [[f.get("quote", ""), f.get("error", ""), "Yes" if f.get("corrected") else "No",
                f.get("correction_quote", "")] for f in card["factual_errors"]], widths=[4.5, 5, 2, 4.5])
    if card.get("better_answers"):
        heading(doc, "WHAT YOU COULD HAVE SAID BETTER")
        for i, b in enumerate(card["better_answers"], start=1):
            para(doc, b.get("question", ""), number=i, bold_prefix="Question: ")
            para(doc, b.get("user_response", ""), bold_prefix="Your response: ")
            para(doc, b.get("weakness", ""), bold_prefix="Weakness: ")
            para(doc, b.get("improved_response", ""), bold_prefix="Suggested improved response: ")
    if card.get("summary"):
        heading(doc, "Summary")
        para(doc, card["summary"])
    para(doc, "This evaluation is AI-assisted and illustrative only. It assesses advocacy, not the merits of the "
              "appeal, and does not penalise accent, microphone quality or speech-recognition errors." +
         (" Generated in OFFLINE DEMONSTRATION MODE using transparent heuristics." if card.get("offline") else ""),
         italic=True, size=10)
    return to_bytes(doc)


# ---------------------------------------------------------------------------
# 3. Pressure test report
# ---------------------------------------------------------------------------

def pressure_docx(report: dict, case: dict) -> bytes:
    doc = new_document(["NYAYASIM PRESSURE TEST - PREPARATION REPORT", "FOR EDUCATIONAL PURPOSES ONLY",
                        "AI-ASSISTED ANALYSIS - VERIFY BEFORE RELIANCE"])
    heading(doc, "PRESSURE TEST OF THE APPEAL", 14, True, 0)
    para(doc, f"{case.get('assessee', '')} | AY {case.get('assessment_year', '')} | {case.get('appeal_number', '')}",
         align=WD_ALIGN_PARAGRAPH.CENTER, size=10)
    if report.get("overall_assessment"):
        heading(doc, "Overall assessment")
        para(doc, report["overall_assessment"])
    heading(doc, "Weaknesses by severity")
    table(doc, ["Severity", "Issue", "Explanation", "Remedy"],
          [[w.get("severity", ""), w.get("issue", ""), w.get("explanation", ""), w.get("remedy", "")]
           for w in report.get("weaknesses", [])], widths=[2.2, 4, 5, 4.5])
    heading(doc, "Difficult questions likely from the Bench")
    for i, q in enumerate(report.get("bench_questions", []), start=1):
        para(doc, f"{q.get('question', '')} ({q.get('asked_by', 'Bench')}) - {q.get('why_it_matters', '')}", number=i)
    for title, key in (("Likely objections of the Revenue", "revenue_objections"),
                       ("Missing documentary evidence", "missing_evidence"),
                       ("Contradictory facts", "contradictions"),
                       ("Legal propositions not supported by the material", "unsupported_propositions"),
                       ("Suggestions for strengthening the appeal", "strengthening_suggestions")):
        if report.get(key):
            heading(doc, title)
            for i, item in enumerate(report[key], start=1):
                para(doc, item, number=i)
    return to_bytes(doc)


# ---------------------------------------------------------------------------
# 4. Transcript
# ---------------------------------------------------------------------------

def transcript_docx(hearing: dict, case: dict) -> bytes:
    doc = new_document(["NYAYASIM HEARING TRANSCRIPT", "SIMULATED PROCEEDINGS - FOR EDUCATIONAL PURPOSES ONLY",
                        "NOT AN AUTHENTIC ITAT RECORD"])
    heading(doc, "TRANSCRIPT OF SIMULATED HEARING", 14, True, 0)
    para(doc, f"{case.get('appeal_number', '')} | {case.get('assessee', '')} | AY {case.get('assessment_year', '')}",
         align=WD_ALIGN_PARAGRAPH.CENTER, size=10)
    for i, e in enumerate(hearing.get("transcript", []), start=1):
        who = "AR (CA Manjunath M. Hegde)" if e["role"] == "ar" else e["speaker"]
        p = para(doc, e["text"], number=i, bold_prefix=f"{who} [{e['stage']}, {e['time']}]: ", size=11)
        p.paragraph_format.space_after = Pt(4)
        if e.get("flags"):
            para(doc, "Fact-check: " + "; ".join(e["flags"]), italic=True, size=9)
        if e.get("refs"):
            para(doc, "References: " + "; ".join(f"{r['document']} p.{r['page']}" for r in e["refs"] if r),
                 italic=True, size=9)
        if e.get("warnings"):
            para(doc, "Caution: " + " ".join(e["warnings"]), italic=True, size=9)
    return to_bytes(doc)
