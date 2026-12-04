"""
Builds Documentation/Project_Report.pdf (ICAI Capstone project report).
Figures are taken live from the reconciliation engine; screenshots placed in
Documentation/Screenshots/ are embedded automatically.
Run from anywhere:  python Documentation/build_report.py
"""
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "Application"))

from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,  # noqa: E402
                                Spacer, Table, TableStyle)

import prompts as P  # noqa: E402
from engine import fmt_inr, reconcile_source  # noqa: E402
from legal_rag import load_kb  # noqa: E402

NAVY, TEAL, EM, AMB, RED = (colors.HexColor(c) for c in ("#0B2545", "#13817D", "#2E9E5B", "#E8A33D", "#C0392B"))
ss = getSampleStyleSheet()
B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=10, leading=14.2, spaceAfter=4)
BL = ParagraphStyle("BL", parent=B, leftIndent=12, bulletIndent=2)
SM = ParagraphStyle("SM", parent=B, fontSize=8.5, leading=11)
H1 = ParagraphStyle("H1", parent=ss["Heading1"], textColor=NAVY, fontSize=15, spaceBefore=10, spaceAfter=6)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=TEAL, fontSize=12, spaceBefore=6, spaceAfter=3)
CEN = ParagraphStyle("CEN", parent=B, alignment=TA_CENTER)


def rs(v):
    return "Rs. " + fmt_inr(v, symbol=False)


def tbl(data, widths, head=NAVY, font=8.8):
    data = [[c if not isinstance(c, str) else Paragraph(c, SM) for c in row] for row in data]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), head), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("FONTSIZE", (0, 0), (-1, -1), font), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF6F6")])]))
    return t


def bullets(items):
    return [Paragraph(i, BL, bulletText="•") for i in items]


def white_head(rows):
    rows[0] = [f'<font color="white"><b>{c}</b></font>' for c in rows[0]]
    return rows


def build(out=os.path.join(HERE, "Project_Report.pdf")):
    r = reconcile_source(os.path.join(ROOT, "Sample_Inputs", "sample.csv"), "2023-24")
    kb = load_kb()
    shots = sorted(glob.glob(os.path.join(HERE, "Screenshots", "*.png")) +
                   glob.glob(os.path.join(HERE, "Screenshots", "*.jpg")))
    fig = lambda n: os.path.join(HERE, "figures", n)  # noqa: E731
    E = []

    # 1. Cover
    E += [Spacer(1, 30 * mm),
          Paragraph('<font size=30 color="#0B2545"><b>GST IntelliScrutiny AI</b></font>', CEN), Spacer(1, 8 * mm),
          Paragraph('<font size=13 color="#13817D">AI-Powered GST Scrutiny, Reconciliation and Litigation '
                    'Assistance System</font>', CEN), Spacer(1, 4 * mm),
          Paragraph('<font size=11><i>From GST Notices to Intelligent Responses</i></font>', CEN), Spacer(1, 12 * mm),
          Image(fig("architecture.png"), width=165 * mm, height=84 * mm), Spacer(1, 12 * mm),
          Paragraph('<font size=12><b>Individual Capstone Project – AICA Level 2 (ICAI)</b><br/>'
                    'Batch 113 · Version 3.0 – Capstone Edition</font>', CEN), Spacer(1, 6 * mm),
          Paragraph('<font size=12>Submitted by <b>CA Sumit Notani</b><br/>Sumit Notani and Associates</font>', CEN),
          Spacer(1, 18 * mm),
          Paragraph('<font size=8 color="#777777">Educational prototype. Not approved or endorsed by ICAI. '
                    'All case data is synthetic.</font>', CEN), PageBreak()]

    # 2. Participant details
    E.append(Paragraph("1. Participant and Course Details", H1))
    E.append(tbl(white_head([["Particular", "Details"], ["Participant", "CA Sumit Notani"],
                             ["Firm", "Sumit Notani and Associates"],
                             ["Course", "ICAI – AI for Chartered Accountants (AICA) Level 2"],
                             ["Batch", "113"], ["Course completion", "25 November 2026"],
                             ["Submission deadline (ICAI Ver 7.0)", "Within 10 days of batch completion – 5 December 2026"],
                             ["Submission mode", "GitHub fork + pull request; video link and details via ICAI Google Form"],
                             ["Project type", "Individual Capstone Project"],
                             ["Project", "GST IntelliScrutiny AI – Version 3.0 Capstone Edition"],
                             ["Primary users", "Chartered Accountants, GST practitioners, taxation professionals"]]),
                 [60 * mm, 110 * mm]))

    E.append(Paragraph("2. Executive Summary", H1))
    E.append(Paragraph(
        "GST IntelliScrutiny AI is a working, locally run Streamlit application that assists a Chartered Accountant "
        "in responding to GST scrutiny notices and show cause notices. It reads a notice PDF, extracts and classifies its "
        "particulars (with Google Gemini or offline patterns), reconciles GSTR-1, GSTR-3B and GSTR-2A/2B figures using a "
        "deterministic Python Decimal engine, retrieves relevant GST provisions from a curated knowledge base filtered by "
        "financial year (retrieval-augmented generation), drafts an issue-wise reply, verifies the draft against the "
        "engine's figures, and exports Word, Excel and PDF reports. AI is used for language tasks only; every figure comes "
        "from the engine, and every output remains a draft subject to the CA's professional judgement.", B))
    E.append(Paragraph(
        f"On the synthetic ASMT-10 case (ABC Trading Enterprises, FY 2023-24) the engine computes a gross discrepancy of "
        f"{rs(r.total_gross)}, verified reconciling adjustments of {rs(r.total_valid_adjustments)} and an unresolved "
        f"difference of {rs(r.total_unresolved)} – <b>{r.reconciled_pct}% reconciled</b>. A further "
        f"{rs(r.total_unsupported_adjustments)} explanation lacking evidence is shown but deliberately not counted. "
        "48 automated tests pass.", B))

    E.append(Paragraph("3. Problem Statement", H1))
    E.append(Paragraph("CAs regularly handle ASMT-10, DRC-01A, DRC-01 and DRC-07 communications alleging differences "
                       "such as:", B))
    E += bullets(["GSTR-1 vs GSTR-3B outward liability differences, and GSTR-3B vs GSTR-2A/2B ITC differences",
                  "excess or ineligible ITC, short payment, interest and penalty demands",
                  "differences between books and returns, and evidence and documentation gaps"])
    E.append(Paragraph("Done manually, this means reading long notices, extracting allegations, reconciling multiple "
                       "returns, researching law that changes by financial year (for example GSTR-2B conditions from "
                       "1 January 2022, and Section 74A for FY 2024-25 onwards), drafting replies and checking them. "
                       "The work is slow and repetitive, and it is easy to make arithmetic or citation errors.", B))

    E.append(Paragraph("4. Project Objectives", H1))
    E += bullets(["Automate extraction and analysis of GST notices; identify issues raised",
                  "Accurate, deterministic reconciliation with validation of evidence and inputs",
                  "Retrieve relevant statutory provisions for the correct financial year",
                  "Generate AI-assisted preliminary replies and professional reports",
                  "Highlight unresolved discrepancies for professional attention",
                  "Demonstrate AICA Level 2 technologies with responsible-AI and confidentiality safeguards",
                  "Keep verification and accountability with the Chartered Accountant"])

    E.append(Paragraph("5. Proposed Solution", H1))
    E.append(Paragraph("A six-module assistant that follows the CA's natural workflow: notice &gt; verify &gt; reconcile &gt; "
                       "research &gt; draft &gt; verify &gt; export. Each AI step has a deterministic offline fallback, so the "
                       "tool remains usable without internet or an API key.", B))
    E.append(tbl(white_head([["Module", "Function", "Key technology"],
                             ["1 Dashboard", "Case cards, discrepancy and reconciliation charts (live from engine)", "Streamlit, Plotly"],
                             ["2 AI Notice Analyzer", "PDF text extraction, classification, structured extraction, issues; user verification", "PyMuPDF/pypdf, regex, Gemini P02–P04 (JSON)"],
                             ["3 Reconciliation Engine", "Head-wise GSTR-1 vs 3B and 3B vs 2A/2B; evidence-gated adjustments; flags", "Python Decimal, Pandas, Gemini P05 (explain only)"],
                             ["4 Legal Research (RAG)", "TF-IDF retrieval with FY filter; grounded answer with citations", "scikit-learn, Gemini P06–P07"],
                             ["5 AI Reply Generator", "13-part issue-wise draft; deterministic and AI verification", "Gemini P08–P09, offline template"],
                             ["6 Reports & Export", "Word (review-gated), Excel (4 sheets), PDF report", "python-docx, OpenPyXL, ReportLab"]]),
                 [38 * mm, 78 * mm, 54 * mm]))

    E.append(Paragraph("6. Application Architecture", H1))
    E.append(Image(fig("architecture.png"), width=170 * mm, height=87 * mm))
    E.append(Paragraph("Source modules: <i>app.py</i> (UI), <i>engine.py</i> (reconciliation and validation), "
                       "<i>notice_parser.py</i> (document intelligence and masking), <i>legal_rag.py</i> (retrieval), "
                       "<i>gemini_client.py</i> (REST API client and error handling), <i>prompts.py</i> (P01–P12), "
                       "<i>workflows.py</i> (orchestration and fallbacks), <i>reports.py</i> (exports), "
                       "<i>knowledge.json</i> (curated legal base).", B))

    E.append(Paragraph("7. Technologies Used", H1))
    E.append(tbl(white_head([["Technology", "Actual use in the project"],
                             ["Generative AI", "Gemini notice analysis, reconciliation narrative, legal answers, reply drafting, draft review"],
                             ["Prompt engineering", "Layered system prompt (P10) + task prompts, delimited context, JSON schema, low temperature"],
                             ["Python programming", "Modular code base; Decimal arithmetic; data validation"],
                             ["API integration", "Gemini REST generateContent via requests; 8 failure modes handled"],
                             ["Document intelligence", "PDF text extraction, scanned-PDF detection, pattern extraction"],
                             ["NLP", "Issue/allegation segmentation, TF-IDF n-gram retrieval, identifier masking"],
                             ["RAG", "Retrieve &gt; FY filter &gt; numbered sources &gt; grounded answer with [S#] citations"],
                             ["Workflow automation", "Notice &gt; reconciliation &gt; law &gt; draft &gt; checks &gt; reports"],
                             ["Data visualisation", "Plotly grouped bar and donut charts, summary cards"],
                             ["Deployment", "Local Streamlit app at 127.0.0.1:8501 with Windows launchers"],
                             ["Vibe coding", "Built iteratively with an AI coding assistant using P01, P11, P12"],
                             ["Responsible AI", "Masking, consent, untrusted-input handling, review gate, disclaimers"]]),
                 [42 * mm, 128 * mm]))

    E.append(Paragraph("8. Alignment with AICA Level 2 Learning", H1))
    E.append(Paragraph("The project applies the course themes end to end. It moves from <i>using</i> AI to "
                       "<i>building</i> with AI: prompt design, API-based generative AI, retrieval-augmented generation, "
                       "Python data processing and visualisation, workflow automation, deployment of a usable tool, and "
                       "governance of AI in professional practice (ethics, confidentiality, human-in-the-loop review).", B))

    E.append(Paragraph("9. Module-wise Functionality", H1))
    for title, items in [
        ("Dashboard", ["Taxpayer, FY, notice type, case status", "Total, outward and ITC discrepancy; verified adjustments; unresolved; reconciled %",
                       "Grouped bar chart, donut chart, issue-wise table – all computed by the engine"]),
        ("AI Notice Analyzer", ["Upload a text PDF; scanned PDFs are detected and the user is asked for OCR or manual text",
                                "Offline pattern extraction or Gemini analysis (classification, 16 fields, issue list)",
                                "Editable form; saved as 'verified by user'; allegations are not treated as liability"]),
        ("Reconciliation Engine", ["Standard CSV/Excel input; head-wise IGST/CGST/SGST/Cess",
                                   "Validates duplicates, invalid numbers, missing fields and evidence, negative or excessive adjustments, head mismatches, GSTR-2A/2B regime by FY",
                                   "Adjustments count only with an evidence reference and VERIFIED status"]),
        ("Legal Research", [f"{len(kb['entries'])} curated entries with reference, summary, applicable FY, effective information, source and verification status",
                            "Sections 73/74 for FY up to 2023-24 and Section 74A from FY 2024-25 handled by the FY filter"]),
        ("Reply Generator", ["AI or template draft with the 13 required parts; tokens for name and GSTIN restored locally",
                             "Checks: disclaimer, untraceable amounts, unresolved mention, risky phrases; optional AI review (P09)"]),
        ("Reports", ["Excel: Summary (with formula cross-check), Head-wise, Detailed items, Validation flags",
                     "PDF analysis report; Word reply only after review confirmation"])]:
        E.append(Paragraph(title, H2))
        E += bullets(items)

    E.append(Paragraph("10. Prompt Engineering Methodology", H1))
    E.append(Paragraph("Each Gemini call combines P10 (confidentiality and anti-hallucination guardrails) with a task "
                       "prompt and clearly tagged context blocks. Uploaded text is enclosed in "
                       "&lt;untrusted_document&gt; tags so that it is treated as data. Notice extraction uses JSON mode "
                       "with an explicit schema; drafting prohibits invented facts, case law, admissions and guarantees, "
                       "and requires placeholders for missing information.", B))
    E.append(tbl(white_head([["ID", "Prompt", "Status"]] + [[p["id"], p["title"], p["status"].title()] for p in P.PROMPTS]),
                 [16 * mm, 110 * mm, 44 * mm]))

    E.append(Paragraph("11. Gemini API Integration", H1))
    E += bullets(["Endpoint: generativelanguage.googleapis.com v1beta models/{model}:generateContent; key sent in the x-goog-api-key header",
                  "Password-masked key held in session memory only; configurable model (default gemini-3.5-flash-lite); Test connection button",
                  "Handled: invalid key, network failure, quota (429), model unavailable (404), timeout, empty response, non-JSON response, invalid structured JSON",
                  "Disclosure caption and consent checkbox before any transmission; identifier masking on by default"])

    E.append(Paragraph("12. RAG Methodology", H1))
    E.append(Paragraph("(1) Accept the query &gt; (2) TF-IDF vectorisation (unigrams and bigrams; reference, title and "
                       "keywords weighted) &gt; (3) filter by applicable financial year, listing excluded provisions &gt; "
                       "(4) top-5 retrieval &gt; (5) numbered sources passed to Gemini &gt; (6) answer citing [S#] only &gt; "
                       "(7) references displayed with verification status &gt; (8) 'Points requiring verification'. "
                       "Without AI, an offline research note is produced from the same retrieval.", B))

    E.append(Paragraph("13. Reconciliation Methodology", H1))
    E += bullets(["Gross discrepancy = GSTR-1 - GSTR-3B (outward); GSTR-3B ITC - GSTR-2B/2A (ITC); counted only when adverse",
                  "Unresolved = Gross - valid adjustments; Reconciled % = valid adjustments ÷ gross × 100 (N/A when gross is zero)",
                  "All arithmetic in Python Decimal, quantised to paise with ROUND_HALF_UP",
                  "GSTR-2B vs 2A chosen and warned by FY (no retrospective application of 2B conditions)"])

    E.append(Paragraph("14. Synthetic Case Study and Results", H1))
    E.append(Paragraph("Fictional taxpayer ABC Trading Enterprises (dummy GSTIN format 27AAAAA0000A1Z5), ASMT-10 for "
                       "FY 2023-24 alleging short liability of Rs. 1,50,000 and excess ITC of Rs. 85,000. All documents "
                       "are marked SYNTHETIC.", B))
    rows = [["Particulars", "Outward", "ITC", "Total"]] + [[a, rs(b), rs(c), rs(d)] for a, b, c, d in r.summary_rows()]
    E.append(tbl(white_head(rows), [76 * mm, 31 * mm, 31 * mm, 32 * mm]))
    E.append(Spacer(1, 4))
    E.append(Table([[Image(fig("demo_bar_chart.png"), width=112 * mm, height=59 * mm),
                     Image(fig("demo_donut_chart.png"), width=56 * mm, height=56 * mm)]]))
    E.append(Paragraph(f"Reconciled {r.reconciled_pct}% · unresolved {r.unresolved_pct}%. The unresolved "
                       f"{rs(r.total_unresolved)} is presented as a matter for examination, not as a determined "
                       "liability.", B))
    adj = [["ID", "Adjustment", "Amount", "Evidence", "Counted"]]
    for it in r.items:
        if it.is_adjustment:
            adj.append([it.record_id, it.description, rs(it.total), it.evidence_ref or "—",
                        "Yes" if it.is_valid_adjustment else "No – " + it.exclusion_reason])
    E.append(tbl(white_head(adj), [13 * mm, 77 * mm, 24 * mm, 36 * mm, 20 * mm], font=7.8))

    E.append(Paragraph("15. Sample Inputs and Outputs", H1))
    E.append(tbl(white_head([["File", "Description"],
                             ["Sample_Inputs/sample_notice.pdf", "Synthetic ASMT-10 notice"],
                             ["Sample_Inputs/sample.csv", "Reconciliation input (11 rows)"],
                             ["Sample_Inputs/sample_evidence_references.csv", "Fictional evidence register"],
                             ["Sample_Outputs/sample_output.xlsx", "Excel reconciliation report generated by the engine"],
                             ["Sample_Outputs/sample_reply.docx", "Draft reply – offline template (labelled as non-AI)"],
                             ["Sample_Outputs/sample_report.pdf", "PDF analysis report"]]), [75 * mm, 95 * mm]))

    E.append(Paragraph("16. Application Screenshots", H1))
    if shots:
        for s in shots:
            E.append(KeepTogether([Image(s, width=170 * mm, height=95 * mm, kind="proportional"),
                                   Paragraph(os.path.splitext(os.path.basename(s))[0].replace("_", " "), CEN)]))
    else:
        E.append(Paragraph("<b>Pending.</b> Actual screenshots will be captured from the running application on the "
                           "participant's Windows PC and added here (Documentation/Screenshots &gt; re-run "
                           "build_report.py). No conceptual mock-ups are used as evidence of execution.", B))

    E.append(Paragraph("17. Testing Results (actual)", H1))
    E.append(Paragraph("Automated: <b>48 tests passed, 0 failed</b> (pytest; 02-12-2026). They cover reconciliation "
                       "accuracy, aggregates, duplicates, missing evidence, invalid input, FY-based retrieval, invalid "
                       "and scanned PDFs, sample extraction, formula injection, disclaimers, Word/PDF export, simulated "
                       "Gemini responses (success and 8 error types), masking, and a UI smoke test of all pages. "
                       "Live Gemini and Windows UI acceptance tests are performed by the participant using "
                       "Acceptance_Checklist.txt; results are recorded there. No accuracy or time-saving figures are claimed.", B))

    E.append(Paragraph("18. Professional Ethics and Confidentiality", H1))
    E += bullets(["CA Act 1949, Second Schedule Part I Clause (1); ICAI Code of Ethics – integrity, objectivity, competence and due care, confidentiality, professional behaviour; DPDP Act 2023 where applicable",
                  "Synthetic data; no API keys stored; disclosure and consent before external AI; identifier masking",
                  "Uploaded text treated as untrusted; formula-injection protection; deterministic figures; draft checks",
                  "No automatic filing; mandatory review confirmation; no claim of ICAI endorsement"])

    E.append(Paragraph("19. Project Limitations", H1))
    E += bullets(["Text-based PDFs only – no built-in OCR", "Knowledge base is a curated set of research summaries; not verbatim, not exhaustive; no case law",
                  "Standard CSV/Excel input; no GST portal JSON ingestion", "No automatic limitation, interest or penalty computation",
                  "AI output may be inaccurate; depends on model availability and quota", "Single-user local application"])

    E.append(Paragraph("20. Future Enhancements", H1))
    E += bullets(["OCR for scanned notices", "Import of GSTR-1/3B/2B JSON from the GST portal", "Rule 88B interest and limitation calculators",
                  "Expanded, versioned statutory database with verbatim text", "DRC-06 / APL-01 drafting", "Multi-client case register"])

    E.append(Paragraph("21. ICAI Capstone Compliance Matrix (Ver 7.0)", H1))
    E.append(tbl(white_head([["ICAI requirement", "Deliverable / status"],
                             ["Individual project", "Yes – CA Sumit Notani"],
                             ["Based on learning of all five days", "Sections 7–8"],
                             ["Within 10 days of batch completion", "Deadline 5 Dec 2026 – participant action"],
                             ["Upload to GitHub (fork + pull request)", "Project folder ready; ICAI_Submission_Guide.md"],
                             ["Google Form for evaluation", "https://forms.gle/cucnBGn34bVHFaxt9 – participant action"],
                             ["Video with face + technical content; YouTube unlisted / Drive; link accessible to anyone", "Video_Script.md; link in Video_Link.txt"],
                             ["30 marks, pass 15", "—"]]), [80 * mm, 90 * mm]))
    E.append(Paragraph("Additional (recommended, not prescribed): project report, prompt documentation, user manual, "
                       "testing report, UAT checklist, ethics note, presentation, ZIP backup.", SM))

    E.append(Paragraph("22. Conclusion", H1))
    E.append(Paragraph("GST IntelliScrutiny AI shows that a practising CA can build a practical, responsible AI "
                       "assistant: generative AI handles language, deterministic code handles numbers, retrieval grounds "
                       "the law, and the professional remains in control of every conclusion.", B))

    E.append(Paragraph("23. Official Reference Sources", H1))
    E += bullets(["India Code – https://www.indiacode.nic.in/", "CBIC GST – https://cbic-gst.gov.in/",
                  "CBIC Tax Information Portal – https://taxinformation.cbic.gov.in/",
                  "ICAI AICA Level 2 reference document Ver 7.0 – https://ai.icai.org/assets/upload/attachment/AICA_L2.pdf",
                  "Google Gemini API documentation – https://ai.google.dev/"])

    def footer(c, d):
        c.saveState()
        c.setFont("Helvetica", 7.5)
        c.setFillColor(colors.HexColor("#777777"))
        if d.page > 1:
            c.drawString(18 * mm, 9 * mm, "GST IntelliScrutiny AI · AICA Level 2 – Batch 113 · CA Sumit Notani")
            c.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Page {d.page}")
        c.setFillColor(NAVY)
        c.rect(0, A4[1] - 5 * mm, A4[0], 5 * mm, stroke=0, fill=1)
        c.setFillColor(TEAL)
        c.rect(0, A4[1] - 6.2 * mm, A4[0], 1.2 * mm, stroke=0, fill=1)
        c.restoreState()

    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title="GST IntelliScrutiny AI – Project Report", author="CA Sumit Notani")
    doc.build(E, onFirstPage=footer, onLaterPages=footer)
    print("Written", out, "| screenshots embedded:", len(shots))


if __name__ == "__main__":
    build()
