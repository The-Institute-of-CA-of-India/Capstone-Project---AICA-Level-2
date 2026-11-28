"""Tax Notice Summariser & Reply Drafter - DESKTOP app (ICAI AI L2 capstone).  No browser, no web server.

Click "Upload notice (PDF)", review the extracted details, tick the verification box, then download the Word reply
outline and/or the PowerPoint summary.

SETUP   pip install pdfplumber python-docx python-pptx        (tkinter ships with Python)
RUN     python notice_desktop.py
NOTE    Decision-support only, not legal advice. Verify every citation and time limit on the bare Act.
        Runs fully on your computer; nothing is uploaded anywhere.
"""
import sys


def _pause_and_exit(msg):
    print("\n" + "=" * 70 + "\n" + msg + "\n" + "=" * 70)
    try:
        input("\nPress Enter to close...")
    except Exception:
        pass
    sys.exit(1)


if sys.version_info < (3, 8):
    _pause_and_exit("This app needs Python 3.8 or newer. You have " + sys.version.split()[0] + ".")
_missing = []
for _mod, _pip in (("docx", "python-docx"), ("pptx", "python-pptx"), ("pdfplumber", "pdfplumber")):
    try:
        __import__(_mod)
    except ImportError:
        _missing.append(_pip)
if _missing:
    _pause_and_exit("Some packages are missing: " + ", ".join(_missing) + "\n\nInstall them by running this command, then start the app again:\n\n"
                    "    " + sys.executable + " -m pip install " + " ".join(_missing))

import io
import os
import re
import secrets
import subprocess
import tempfile
import threading
import time
from collections import OrderedDict
from datetime import date, datetime, timedelta


from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


# ====================================================================================================
# KNOWLEDGE BASE
# ====================================================================================================

KB_VERSION = "2026-11-28"
KB_SOURCES = [
    "CBDT, FAQs on the transition to the Income-tax Act, 2025 (incometaxindia.gov.in) - reassessment mapping, s.536 savings",
    "Income Tax Department, s.148 / s.148A text (incometaxindia.gov.in)",
    "ICAI NIRC seminar deck on the new Income-tax Act, 16.05.2026 (speaker's slides) - s.139->263, s.142->268, s.143->270",
    "Practitioner articles (TaxGuru, ClearTax, TaxClue, Taxscan) - sub-section mappings; they conflict in places",
    "CGST Act, 2017 as amended by Finance (No. 2) Act, 2024 (s.74A); secondary summaries of time limits and penalties",
]

OFFICIAL, SECONDARY, VERIFY = "OFFICIAL", "SECONDARY", "VERIFY"
STATUS_TEXT = {
    OFFICIAL: "Cross-checked against official source",
    SECONDARY: "From secondary sources - verify on bare Act",
    VERIFY: "Year-specific / changeable - must verify",
}

# Income-tax: old (1961 Act) -> new (2025 Act) numbering used by this tool
IT_MAP = [
    # old, new, subject, status
    ("139", "263", "Return of income", SECONDARY),
    ("142", "268", "Inquiry before assessment", SECONDARY),
    ("143", "270", "Processing / scrutiny / regular assessment (sub-section level differs between sources - check)", SECONDARY),
    ("144", "271", "Best judgment assessment", SECONDARY),
    ("144C", "275(1)", "Draft order (DRP) - as cited in CBDT FAQ Q7.19", OFFICIAL),
    ("147", "279", "Income escaping assessment", OFFICIAL),
    ("148", "280", "Notice for reassessment", OFFICIAL),
    ("148A", "281", "Show-cause before reassessment notice", OFFICIAL),
    ("149", "282", "Time limits for reassessment notice", OFFICIAL),
    ("150", "283", "Assessment in pursuance of orders", OFFICIAL),
    ("151", "284", "Sanction for notice", OFFICIAL),
    ("152", "285", "Other provisions (reassessment)", OFFICIAL),
    ("153", "286", "Time limit for completion of assessment", OFFICIAL),
    ("154", "287", "Rectification of mistake", SECONDARY),
    ("156", "289", "Notice of demand", SECONDARY),
    ("220", "411", "Default / recovery", SECONDARY),
    ("234B", "424", "Interest - default in advance tax", OFFICIAL),
    ("234C", "425", "Interest - deferment of advance tax", OFFICIAL),
    ("234F", "428", "Fee for default in furnishing return", OFFICIAL),
]


def it_new_number(old):
    base = old.split("(")[0].upper()
    for o, n, subj, st in IT_MAP:
        if o == base:
            return n, subj, st
    return None


def it_law_for(ay_start_year=None, tax_year_start=None, text_mentions_2025_act=False):
    """Decide which Income-tax Act governs.  ay_start_year: 2025 for AY 2025-26."""
    if text_mentions_2025_act or (tax_year_start is not None and tax_year_start >= 2026):
        return dict(act="Income-tax Act, 2025", confidence="Medium",
                    note="Notice refers to the 2025 Act / Tax Year 2026-27 or later. Use new section numbers.")
    if ay_start_year is not None:
        if ay_start_year <= 2026:
            return dict(act="Income-tax Act, 1961", confidence="High",
                        note="Assessment year up to 2026-27: CBDT's transition FAQs say proceedings for periods before "
                             "1 April 2026 continue under the 1961 Act (s.536(2)(c) of the 2025 Act), even if the notice "
                             "is issued after 1 April 2026. New-Act numbers are shown for reference only.")
        return dict(act="Income-tax Act, 2025", confidence="Medium",
                    note="Assessment/tax year after 2026-27: 2025 Act numbering applies.")
    return dict(act="Unknown", confidence="Low",
                note="Could not read the assessment/tax year. Decide which Act applies before citing any section.")


def gst_law_for(fy_start_year=None):
    if fy_start_year is None:
        return dict(act="CGST Act, 2017", demand="Unknown", confidence="Low",
                    note="Financial year not found. Demand notices: ss.73/74 apply up to FY 2023-24; s.74A from FY 2024-25.")
    if fy_start_year >= 2024:
        return dict(act="CGST Act, 2017", demand="s.74A", confidence="High",
                    note="FY 2024-25 onwards: demand notices fall under s.74A (inserted by Finance (No. 2) Act, 2024). "
                         "A notice citing s.73 or s.74 for this year may be open to challenge on jurisdiction - verify.")
    return dict(act="CGST Act, 2017", demand="s.73 / s.74", confidence="High",
                note="FY 2023-24 and earlier: ss.73 (non-fraud) / 74 (fraud, suppression, wilful misstatement) continue to apply.")


def P(ref, why, status=SECONDARY):
    return dict(ref=ref, why=why, status=status)


NOTICE_TYPES = {
    # ------------------------------------------------------------------ INCOME TAX
    "IT_143_1": dict(
        act="IT", title="Intimation / notice u/s 143(1) (CPC processing, proposed adjustment)",
        sections=[r"143\(1\)"], forms=[],
        phrases=[r"intimation", r"proposed adjustment", r"processing of (?:your )?return", r"cpc", r"mismatch", r"26as|ais"],
        what="Return processed centrally. The notice either proposes (or makes) adjustments - e.g. TDS credit mismatch, "
             "arithmetical error, disallowance apparent from the return - and may create a demand or reduce a refund.",
        provisions=[
            P("s.143(1)(a) (1961 Act)", "Permitted adjustments: arithmetical errors, incorrect claims apparent from the return, "
              "disallowance of items in audit report, items in Form 26AS/16A/16 not included. Check the adjustment is within these heads."),
            P("First proviso to s.143(1)", "Adjustment cannot be made without first intimating the taxpayer and considering a response "
              "- check whether a prior notice was issued and the response window."),
            P("Time limit to issue intimation (s.143(1) provisos)", "Intimation is time-barred after the statutory period from the end of the "
              "financial year of filing - check the period for this year.", VERIFY),
            P("s.154 rectification", "Route to correct a mistake apparent from the record; also available against the intimation."),
            P("s.156 / s.220(1)", "Demand payable within the period in the notice (commonly 30 days) - interest under s.220(2) on default.", VERIFY),
            P("s.234A/234B/234C", "Check interest computation on the demand."),
            P("2025 Act: s.270 (processing)", "Reference only for pre-April-2026 periods; sub-section numbering differs between sources.", SECONDARY),
        ],
        reply_window=("As stated in the notice. Commonly 30 days to respond to a proposed adjustment and 30 days to pay a demand.", 30),
        reply_points=[
            "State the adjustment proposed/made and whether you AGREE or DISAGREE with each item.",
            "Reconcile the figure with the return filed, computation of income, Form 26AS and AIS/TIS - show the working.",
            "For TDS mismatch: list deductor TAN, amount per 26AS vs claimed, and any pending correction by the deductor.",
            "If disagreeing: respond online (Response to proposed adjustment / outstanding demand) with reasons and evidence.",
            "If the intimation is wrong on its face: request rectification under s.154.",
            "Check interest and fee computations; request revised intimation / demand reduction.",
        ],
        documents=["Filed ITR and acknowledgement", "Computation of income", "Form 26AS, AIS and TIS", "TDS certificates (Form 16/16A)",
                   "Challans for taxes paid", "Audit report (if applicable)", "Intimation / notice copy with DIN"],
        escalation=["Rectification u/s 154 (check time limit)", "Appeal to CIT(A) under s.246A - check limitation (commonly 30 days from service) and Form 35",
                    "Stay of demand application if paying under protest is not feasible"],
    ),
    "IT_139_9": dict(
        act="IT", title="Notice of defective return u/s 139(9)",
        sections=[r"139\(9\)"], forms=[], phrases=[r"defective", r"defect", r"rectif(?:y|ication) the defect", r"invalid"],
        what="The return has a defect listed in the notice. If not rectified in time it may be treated as invalid (as if never filed), "
             "which can affect carry-forward of losses, refunds and later notices.",
        provisions=[
            P("s.139(9) (1961 Act)", "Assessing Officer may inform the defect; assessee gets a stated period (commonly 15 days, extendable on application) to rectify."),
            P("Explanation to s.139(9)", "Lists the defects (e.g. self-assessment tax not paid before filing, mismatches in prescribed particulars) - match the notice's defect to the list."),
            P("s.139(5) / (4)", "Revised / belated return routes if the return is held invalid - check last dates for the year.", VERIFY),
            P("s.140A", "Self-assessment tax (with interest) is a common cause; paying it before rectification matters."),
            P("2025 Act: s.263 (return of income)", "Reference only for periods governed by the 1961 Act.", SECONDARY),
        ],
        reply_window=("As stated in the notice. Statutory default commonly 15 days from the date of intimation; extension by application.", 15),
        reply_points=[
            "Identify each defect named in the notice and say how it is being cured.",
            "File the corrected return through the e-filing portal (respond to defective return notice) before the deadline.",
            "Pay any self-assessment tax and interest shortfall; attach challan details.",
            "If the deadline has passed: apply for extension / condonation with reasons.",
        ],
        documents=["Filed ITR and acknowledgement", "Notice copy with DIN", "Tax payment challans", "Supporting schedules for the defective item"],
        escalation=["Revised/belated return if the original is held invalid and time permits", "Condonation request"],
    ),
    "IT_142_1": dict(
        act="IT", title="Notice u/s 142(1) - inquiry before assessment",
        sections=[r"142\(1\)", r"142\(2A\)"], forms=[],
        phrases=[r"questionnaire", r"produce", r"furnish the (?:following )?(?:information|documents)", r"accounts", r"books of account"],
        what="The Assessing Officer calls for a return, accounts, documents or information before assessment. "
             "Non-compliance can lead to best-judgment assessment and penalty.",
        provisions=[
            P("s.142(1)(i)-(iii) (1961 Act)", "Return not filed / production of accounts and documents / furnishing of information - identify which limb the notice invokes."),
            P("s.144 best judgment assessment", "Consequence of non-compliance with a s.142(1) notice - treat the date as critical."),
            P("s.272A(1)(d)", "Penalty for failure to comply with a notice - check the current amount.", VERIFY),
            P("s.142(2A) special audit", "Only if the notice mentions it - separate procedure and approval."),
            P("2025 Act: s.268 (inquiry before assessment)", "Reference only for periods governed by the 1961 Act.", SECONDARY),
        ],
        reply_window=("Date stated in the notice (no fixed statutory default). Seek extension in writing before expiry if needed.", None),
        reply_points=[
            "Answer each query or document request in the order of the notice's annexure; do not skip any.",
            "Where information is unavailable, say so and give a date by which it will be provided.",
            "Upload through the e-proceedings tab and keep the acknowledgement.",
            "If more time is needed, file an extension request before the due date, with reasons.",
        ],
        documents=["Books of account and ledgers", "Bank statements", "Audit report and financial statements", "Contracts / invoices for items queried", "Notice annexure with DIN"],
        escalation=["Request personal / video-conference hearing if available", "Written extension request"],
    ),
    "IT_143_2": dict(
        act="IT", title="Scrutiny notice u/s 143(2)",
        sections=[r"143\(2\)", r"143\(3\)"], forms=[],
        phrases=[r"scrutiny", r"selected for", r"examine the correctness", r"faceless"],
        what="The return has been selected for scrutiny. The Assessing Officer will examine the correctness of the return and call for information; assessment follows.",
        provisions=[
            P("s.143(2) (1961 Act)", "Notice must be served within the statutory period from the end of the financial year of filing - check it (jurisdictional).", VERIFY),
            P("s.143(3) / s.153", "Assessment order and its time limit for the relevant year.", VERIFY),
            P("s.144B (faceless assessment)", "Procedure: e-proceedings, show-cause, video conference."),
            P("2025 Act: s.270 (some sources cite s.278 for the notice)", "Sub-section mapping conflicts between sources; reference only for 1961-Act periods.", SECONDARY),
        ],
        reply_window=("Date stated in the notice.", None),
        reply_points=[
            "Check the notice date against the return filing date for limitation.",
            "Acknowledge the notice; request the reason for selection / issues if not stated.",
            "Provide the information asked in the annexure, with reconciliations to the return.",
            "Keep submissions consistent with the return and earlier explanations.",
        ],
        documents=["Filed ITR, computation, audit report", "Financial statements", "Evidence for deductions and exemptions claimed", "Notice copy with DIN"],
        escalation=["Hearing request", "Challenge jurisdiction/limitation if the notice is time-barred"],
    ),
    "IT_148A": dict(
        act="IT", title="Show-cause notice u/s 148A(1) (before reassessment)",
        sections=[r"148A"], forms=[],
        phrases=[r"show[- ]cause", r"escaped assessment", r"information which suggests", r"why a notice under section 148 should not be issued"],
        what="The Assessing Officer has information suggesting income escaped assessment and gives an opportunity to explain why a s.148 notice should not be issued.",
        provisions=[
            P("s.148A(1)-(3) (1961 Act)", "Show-cause notice with information, reply within the stated period, then a speaking order deciding whether it is a fit case for s.148.", OFFICIAL),
            P("s.149", "Time limits for issuing the s.148 notice, which depend on the year and the amount escaped - check for this assessment year.", OFFICIAL),
            P("s.151", "Prior approval of the specified authority required for notice - check it is referred to.", OFFICIAL),
            P("s.147 / s.148", "Reassessment power and the notice that follows if you do not satisfy the Officer.", OFFICIAL),
            P("2025 Act: ss.279-286 (148A -> 281)", "CBDT FAQs map 147->279, 148->280, 148A->281, 149->282, 151->284. For AY up to 2026-27 the 1961 Act still governs.", OFFICIAL),
        ],
        reply_window=("As stated in the notice - check the period the notice allows against the statutory range.", None),
        reply_points=[
            "Reply within the period; if more time is needed, request it in writing before expiry.",
            "Address the 'information' cited: say whether it is correct, and reconcile it to the return filed.",
            "Show that the income is already disclosed / explained, with evidence (documents, bank trails, TDS).",
            "Raise limitation and procedural points: time limit under s.149, approval under s.151, information not 'suggesting' escapement.",
            "Ask that the s.148A(3) order be passed after considering the reply, with a hearing if sought.",
        ],
        documents=["Return filed for the year and computation", "Evidence for the transaction in the notice", "Bank statements and contracts", "TDS / AIS reconciliation", "Notice copy with DIN and annexed information"],
        escalation=["If a s.148 notice follows: file return in response and seek reasons", "Writ / appeal only on professional advice"],
    ),
    "IT_148": dict(
        act="IT", title="Notice u/s 148 (reassessment)",
        sections=[r"\b148\b(?!A)", r"section 148 of"], forms=[],
        phrases=[r"reassess", r"re-assess", r"file (?:a )?return of income", r"income chargeable to tax has escaped"],
        what="Notice requiring a return of income for a past year because income is alleged to have escaped assessment. Usually follows a s.148A(3) order.",
        provisions=[
            P("s.148 (1961 Act)", "Return to be furnished within the period in the notice (not exceeding three months from end of the month of issue, per the section text).", OFFICIAL),
            P("s.148A(3) order", "Notice must be accompanied by the order under s.148A(3) - check it is attached.", OFFICIAL),
            P("s.149 / s.151", "Limitation and sanction.", OFFICIAL),
            P("s.147", "Scope of reassessment.", OFFICIAL),
            P("2025 Act: s.280 (notice), s.281, s.282, s.284", "Reference for the new Act; 1961 Act governs AY up to 2026-27.", OFFICIAL),
        ],
        reply_window=("Return due within the period in the notice. Statutory outer limit: see s.148.", None),
        reply_points=[
            "File the return of income in response to the notice (portal: e-File, response to notice u/s 148) within the period.",
            "Request a copy of the reasons / information relied on, if not supplied.",
            "File objections to jurisdiction, limitation or approval where applicable - they generally need to be raised before the assessment is completed.",
            "Reconcile the income items in the reasons to the books and prior returns.",
        ],
        documents=["Original return and any revised return", "Computation", "Evidence for the items alleged as escaped", "Notice and s.148A(3) order with DIN"],
        escalation=["Objections to reopening / speaking order", "Appeal against the final assessment"],
    ),
    "IT_156": dict(
        act="IT", title="Notice of demand u/s 156",
        sections=[r"\b156\b", r"220\(1\)"], forms=[],
        phrases=[r"notice of demand", r"demand (?:is )?(?:payable|raised)", r"pay the (?:amount|demand)", r"outstanding demand"],
        what="A demand for tax, interest or penalty has been raised and is payable within the stated period, failing which interest and recovery follow.",
        provisions=[
            P("s.156 / s.220(1) (1961 Act)", "Demand and the payment period (commonly 30 days) - interest on default under s.220(2).", VERIFY),
            P("s.220(6)", "Stay of demand where an appeal is pending - application route."),
            P("s.154", "Rectification if the demand has an apparent error."),
            P("s.246A / s.249", "First appeal and its limitation (commonly 30 days) - verify."),
            P("2025 Act: s.289 (notice of demand), s.411 (default)", "Reference only; secondary sources.", SECONDARY),
        ],
        reply_window=("Payment: period stated in the notice (commonly 30 days).", 30),
        reply_points=[
            "Say whether the demand is accepted (pay) or disputed (respond online with reasons).",
            "Match the demand to the order/intimation it arises from; check tax, interest and penalty components separately.",
            "Seek rectification/appeal/stay as applicable within time.",
        ],
        documents=["Order/intimation the demand arises from", "Challans for payments already made", "Computation of correct liability"],
        escalation=["Appeal to CIT(A) (check limitation)", "Stay application u/s 220(6)"],
    ),
    # ------------------------------------------------------------------ GST
    "GST_ASMT_10": dict(
        act="GST", title="Notice of discrepancies in returns - ASMT-10 (scrutiny of returns, s.61)",
        sections=[r"\b61\b"], forms=[r"ASMT-?\s?10"],
        phrases=[r"scrutiny of returns?", r"discrepanc", r"gstr-?3b", r"gstr-?2[ab]", r"input tax credit"],
        what="Scrutiny of returns found discrepancies (e.g. ITC claimed in GSTR-3B versus GSTR-2A/2B, turnover mismatches). "
             "You are asked to explain or correct them, normally in Form ASMT-11.",
        provisions=[
            P("s.61 CGST Act and rule 99", "Scrutiny of returns; notice of discrepancies in ASMT-10; reply in ASMT-11 within the stated period (commonly 30 days, extendable)."),
            P("s.16 (incl. s.16(2)(aa)) and s.16(4)", "Eligibility, and the requirement that the credit is reflected in GSTR-2B; time limit for claiming ITC.", VERIFY),
            P("s.17(5)", "Blocked credits - check if the disputed ITC falls here."),
            P("s.50 / s.73-74A", "Interest on wrongly availed/utilised ITC; further proceedings if the explanation is not accepted. Which of s.73/74 or s.74A applies depends on the financial year.", VERIFY),
            P("ASMT-12", "Acceptance of the reply and closure of proceedings."),
        ],
        reply_window=("As stated in the notice; statutory default commonly 30 days (extendable).", 30),
        reply_points=[
            "List each discrepancy and reconcile it: GSTR-1 vs GSTR-3B vs GSTR-2A/2B vs books and GSTR-9.",
            "For ITC differences: supplier-wise reconciliation, invoices missing in 2B, reasons (timing, supplier default, amendments).",
            "If the discrepancy is accepted: pay tax and interest (DRC-03) and state so in ASMT-11.",
            "If disputed: give the factual and legal grounds with documents.",
            "Request a hearing / further time if the data is voluminous.",
        ],
        documents=["GSTR-1, 3B, 9/9C for the period", "GSTR-2A/2B", "Purchase register and ledgers", "Supplier invoices and payment proof", "Reconciliation workings", "Notice copy with reference number"],
        escalation=["Proceedings under s.73/74/74A if the reply is not accepted - then reply to the SCN"],
    ),
    "GST_DRC_01": dict(
        act="GST", title="Show cause notice - DRC-01 (demand under s.73 / s.74 / s.74A)",
        sections=[r"\b73\b", r"\b74\b", r"74A"], forms=[r"DRC-?\s?01(?!A)"],
        phrases=[r"show cause", r"demand", r"why .* should not be", r"personal hearing", r"tax, interest and penalty"],
        what="Show cause notice proposing a demand of tax with interest and penalty. A reply in DRC-06 and personal hearing follow; an order in DRC-07 is passed later.",
        provisions=[
            P("s.74A (FY 2024-25 onwards) / s.73-74 (up to FY 2023-24)", "The correct section depends on the financial year. A mismatch between the section cited and the year can be a ground of challenge - verify.", VERIFY),
            P("Time limit for notice and order", "s.74A: commonly cited as 42 months from the annual return due date for the notice and 12 months from notice for the order (extendable); s.73/74 have their own limits - check the year.", VERIFY),
            P("s.75 general provisions", "Hearing, adjournments, order must be within the scope of the notice."),
            P("Rule 142 and DRC-06", "Procedure and form of reply to the SCN."),
            P("Pay-and-close options", "Paying tax and interest (and penalty where prescribed) within the stated days of the notice can end proceedings - amounts and days differ by section.", VERIFY),
            P("s.50", "Interest on tax not paid / wrongly utilised."),
            P("s.107", "Appeal against the order (limitation commonly 3 months from communication; pre-deposit applies).", VERIFY),
        ],
        reply_window=("As stated in the notice; DRC-06 reply commonly within 30 days.", 30),
        reply_points=[
            "Check the section vs financial year, and the notice period against the limitation for that section.",
            "Respond to each ground separately: facts, documents, legal position.",
            "Challenge quantification: reconcile the demand to returns and books; point out arithmetical or double counting.",
            "Say whether any part is accepted and paid (DRC-03) and claim the reduced-penalty/closure benefit if available.",
            "Request personal hearing and note dates; keep all communications on the portal.",
        ],
        documents=["SCN with annexures and reference number", "Returns for the period (GSTR-1/3B/9)", "Books, invoices, e-way bills", "Reconciliations", "Payment challans / DRC-03"],
        escalation=["Appeal under s.107 against the order (verify limitation and pre-deposit)", "Rectification / review where available"],
    ),
    "GST_DRC_01A": dict(
        act="GST", title="Intimation of tax ascertained - DRC-01A (pre-show-cause)",
        sections=[], forms=[r"DRC-?\s?01A"],
        phrases=[r"intimation of tax ascertained", r"pre-?show cause", r"part b"],
        what="Pre-show-cause intimation that tax is payable. You can pay with interest (DRC-03) or file Part B with reasons for disagreement.",
        provisions=[
            P("Rule 142(1A) and DRC-01A", "Intimation before issue of an SCN; payment via DRC-03 or explanation in Part B."),
            P("s.73(5)/74(5) or s.74A(5)", "Voluntary payment before notice; consequences differ by section and year.", VERIFY),
        ],
        reply_window=("As stated in the intimation.", None),
        reply_points=["Pay the ascertained amount with interest if accepted, and record it in Part B.",
                      "If disputed: file Part B with reconciliation and reasons so the officer can drop or reduce the demand."],
        documents=["Intimation copy", "Reconciliations and returns", "DRC-03 challan if paid"],
        escalation=["SCN may follow under s.73/74/74A"],
    ),
    "GST_REG_03": dict(
        act="GST", title="Show cause for cancellation of registration - REG-03 / REG-17",
        sections=[], forms=[r"REG-?\s?(?:03|17)"],
        phrases=[r"cancellation of registration", r"cancel", r"not filed returns", r"suspend"],
        what="Notice proposing cancellation (or suspension) of GST registration; a reply in the prescribed form within a short period is required.",
        provisions=[
            P("s.29 and rule 21/22", "Grounds for cancellation and procedure; reply to the show cause within the stated working days (commonly 7)."),
            P("Revocation (s.30, rule 23)", "If cancelled, application for revocation within the limitation period.", VERIFY),
        ],
        reply_window=("As stated; commonly 7 working days from service.", 7),
        reply_points=["Address the ground cited (e.g. returns not filed) - file pending returns and pay dues.",
                      "Reply in the prescribed form on the portal within the window; attach proof."],
        documents=["Filed returns / challans", "Business address proof if the ground is non-existence"],
        escalation=["Revocation application if cancelled"],
    ),
    "GST_GSTR_3A": dict(
        act="GST", title="Notice for non-filing of returns - GSTR-3A",
        sections=[r"\b46\b"], forms=[r"GSTR-?\s?3A"],
        phrases=[r"failure to (?:file|furnish)", r"not filed", r"furnish the return"],
        what="Notice that a return was not filed. If you do not file within the period, the officer may proceed to assess under s.62.",
        provisions=[
            P("s.46 and rule 68", "Notice for non-filing; file the return within the stated days (commonly 15)."),
            P("s.62", "Best judgment assessment on continued default.", VERIFY),
            P("s.47", "Late fee - check current amounts.", VERIFY),
        ],
        reply_window=("As stated; commonly 15 days.", 15),
        reply_points=["File the pending return(s) with tax and interest, and late fee.", "Attach acknowledgement in the reply."],
        documents=["Return acknowledgement", "Challans"], escalation=["Assessment u/s 62 if default continues"],
    ),
    "OTHER": dict(
        act="ANY", title="Notice type not recognised",
        sections=[], forms=[], phrases=[],
        what="The tool could not match this notice to a known type. Read the notice and select the closest type, or draft manually.",
        provisions=[P("Section named in the notice", "Verify the section on the bare Act before any reply.", VERIFY)],
        reply_window=("As stated in the notice.", None),
        reply_points=["Identify the authority, section, period and each allegation.", "Reply point by point with documents."],
        documents=["Notice copy", "Returns and books for the period"], escalation=["Professional advice on remedies"],
    ),
}

# ====================================================================================================
# PDF READING AND FIELD EXTRACTION
# ====================================================================================================


MAX_PAGES = 30
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
NUMWORDS = {"seven": 7, "ten": 10, "fifteen": 15, "thirty": 30, "forty-five": 45, "sixty": 60, "ninety": 90,
            "fourteen": 14, "twenty-one": 21, "twenty": 20}

DATE_RE = (r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}"
           r"|\d{1,2}(?:st|nd|rd|th)?[\s\-]+(?:January|February|March|April|May|June|July|August|September|October|November|December|"
           r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*[\s\-,.]+\d{2,4})")


def parse_date(s):
    s = s.strip().replace(",", " ")
    m = re.match(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})$", s)
    if m:
        d, mo, y = int(m[1]), int(m[2]), int(m[3])
        y += 2000 if y < 100 else 0
    else:
        m = re.match(r"(\d{1,2})(?:st|nd|rd|th)?[\s\-]+([A-Za-z]+)[\s\-.]+(\d{2,4})$", s)
        if not m:
            return None
        d, mo, y = int(m[1]), MONTHS.get(m[2][:3].lower()), int(m[3])
        y += 2000 if y < 100 else 0
        if not mo:
            return None
    try:
        return date(y, mo, d)
    except ValueError:
        return None


# ----------------------------------------------------------------------------- reading
def read_pdf(data: bytes):
    """Return (pages: list[str], method: 'text'|'ocr', warnings)."""
    warnings = []
    pages = []
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                warnings.append(f"Only the first {MAX_PAGES} pages were read.")
            for pg in pdf.pages[:MAX_PAGES]:
                pages.append(pg.extract_text() or "")
    except Exception:
        pages = []
    if sum(len(p.strip()) for p in pages) >= 80:
        return pages, "text", warnings

    # scanned PDF -> OCR
    try:
        import pytesseract
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            pdf_path = os.path.join(td, "n.pdf")
            open(pdf_path, "wb").write(data)
            subprocess.run(["pdftoppm", "-r", "200", "-l", str(min(MAX_PAGES, 10)), "-png", pdf_path,
                            os.path.join(td, "p")], check=True, timeout=90, capture_output=True)
            imgs = sorted(f for f in os.listdir(td) if f.startswith("p") and f.endswith(".png"))
            pages = [pytesseract.image_to_string(Image.open(os.path.join(td, f))) for f in imgs]
        if sum(len(p.strip()) for p in pages) >= 80:
            warnings.append("This PDF is scanned; text was read by OCR and may contain errors. Check every field against the notice.")
            return pages, "ocr", warnings
    except Exception:
        pass
    raise ValueError("Could not read any text from this PDF (it may be an image-only scan of poor quality, or protected). "
                     "Paste the notice text instead.")


# ----------------------------------------------------------------------------- helpers
class Field(dict):
    def __init__(self, value=None, conf="Low", snippet="", page=None, how="found"):
        super().__init__(value=value, conf=conf, snippet=snippet.strip()[:200], page=page, how=how)


def lines_of(pages):
    out = []
    for pi, p in enumerate(pages, 1):
        for ln in p.splitlines():
            ln = ln.strip()
            if ln:
                out.append((pi, ln))
    return out


def first(pattern, lines, flags=re.I, group=1):
    for pi, ln in lines:
        m = re.search(pattern, ln, flags)
        if m:
            return m.group(group).strip(" :-"), ln, pi
    return None


def money_to_float(s):
    s = re.sub(r"[^\d.]", "", s.replace(",", ""))
    try:
        return float(s)
    except ValueError:
        return None


def inr_fmt(x):
    s = f"{abs(x):,.0f}"
    # Indian grouping
    n = int(round(abs(x)))
    t = str(n)
    if len(t) > 3:
        head, last3 = t[:-3], t[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        t = ",".join(parts + [last3])
    return "Rs " + t


# ----------------------------------------------------------------------------- main
def analyse(pages, today=None):
    today = today or date.today()
    lines = lines_of(pages)
    full = "\n".join(l for _, l in lines)
    F = {}
    notes = []

    # --- authority
    it_score = len(re.findall(r"income[- ]tax|assessing officer|\bPAN\b|assessment year|\bCPC\b|\bITBA\b", full, re.I))
    gst_score = len(re.findall(r"\bGSTIN\b|\bCGST\b|goods and services tax|\bDRC-|\bASMT-|\bREG-|\bGSTR-|proper officer", full, re.I))
    act = "GST" if gst_score > it_score else ("IT" if it_score > 0 else "UNKNOWN")
    F["authority"] = Field({"IT": "Income Tax", "GST": "GST", "UNKNOWN": "Unknown"}[act],
                           "High" if abs(it_score - gst_score) >= 3 else "Medium",
                           f"keyword score IT={it_score}, GST={gst_score}", None, "inferred")

    # --- identifiers
    pan = re.search(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", full)
    gstin = re.search(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", full)
    if act == "IT" and pan:
        F["taxpayer_id"] = Field(pan.group(0), "High", _line_with(lines, pan.group(0))[0], _line_with(lines, pan.group(0))[1])
    elif gstin:
        F["taxpayer_id"] = Field(gstin.group(0), "High", _line_with(lines, gstin.group(0))[0], _line_with(lines, gstin.group(0))[1])
    elif pan:
        F["taxpayer_id"] = Field(pan.group(0), "Medium", _line_with(lines, pan.group(0))[0], _line_with(lines, pan.group(0))[1])
    else:
        F["taxpayer_id"] = Field("", "Low")

    r = first(r"(?:name of (?:the )?(?:assessee|taxpayer|taxable person|registered person)|assessee name|taxpayer name|legal name)\s*[:\-]\s*(.+)", lines)
    if not r:
        r = first(r"^(?:to,?\s*)?(M/s\.?\s+.+)$", lines)
    F["taxpayer_name"] = Field(r[0], "High" if r else "Low", r[1] if r else "", r[2] if r else None) if r else Field("", "Low")

    r = first(r"(?:DIN|document identification number)[^:\n]{0,40}:\s*([A-Z0-9][A-Z0-9/\-()]{9,})", lines)
    F["din"] = Field(r[0], "High", r[1], r[2]) if r else Field("", "Low")
    r = first(r"(?:reference|ref\.?|notice|case|order)\s*(?:id|no\.?|number)\s*[:\-]\s*([A-Z0-9/\-()]{5,})", lines)
    F["reference"] = Field(r[0], "Medium", r[1], r[2]) if r else Field("", "Low")

    # --- sections and forms cited
    secs = []
    for pi, ln in lines:
        for m in re.finditer(r"(?<![A-Za-z])(?:section|sec\.?|u/s|s\.)\s*(\d{1,3}[A-Z]{0,2}(?:\s?\(\s?[0-9A-Za-z]+\s?\))*)", ln, re.I):
            s = re.sub(r"\s+", "", m.group(1))
            s = re.match(r"\d+[A-Za-z]*", s).group(0).upper() + s[len(re.match(r"\d+[A-Za-z]*", s).group(0)):]
            if s not in secs:
                secs.append(s)
    forms = []
    for m in re.finditer(r"\b(ASMT-?\s?1[0-3]|DRC-?\s?0[1-9]A?|REG-?\s?\d{2}|GSTR-?\s?3A|GSTR-?\s?\d+[A-Z]?)\b", full, re.I):
        f = re.sub(r"[\s]", "", m.group(1)).upper()
        f = re.sub(r"^([A-Z]+)(\d)", r"\1-\2", f) if "-" not in f else f
        if f not in forms:
            forms.append(f)
    F["sections"] = Field(", ".join(secs), "High" if secs else "Low", "", None, "found")
    F["forms"] = Field(", ".join(forms), "High" if forms else "Low", "", None, "found")

    # --- period
    ay = first(r"assessment\s*year\s*[:\-]?\s*(\d{4})\s*[-–/]\s*(\d{2,4})", lines, group=0)
    ty = first(r"\btax\s*year\s*[:\-]?\s*(\d{4})\s*[-–/]\s*(\d{2,4})", lines, group=0)
    fy = first(r"(?:financial\s*year|F\.?Y\.?)\s*[:\-]?\s*(\d{4})\s*[-–/]\s*(\d{2,4})", lines, group=0)
    ay_start = ty_start = fy_start = None
    period_val, period_src = "", None
    for tag, r_ in (("AY", ay), ("TY", ty), ("FY", fy)):
        if r_:
            m = re.search(r"(\d{4})\s*[-–/]\s*(\d{2,4})", r_[0])
            if tag == "AY":
                ay_start = int(m[1])
            if tag == "TY":
                ty_start = int(m[1])
            if tag == "FY":
                fy_start = int(m[1])
            if not period_val:
                period_val = f"{'Assessment Year' if tag == 'AY' else 'Tax Year' if tag == 'TY' else 'Financial Year'} {m[1]}-{m[2][-2:]}"
                period_src = r_
    if not period_val and act == "GST":
        r = first(r"period\s*[:\-]?\s*(.+)", lines)
        if r:
            ym = re.findall(r"(20\d{2})", r[0])
            period_val = r[0]
            if ym:
                y = int(ym[0])
                mm = re.match(r"([A-Za-z]{3})", r[0].strip())
                fy_start = y if (mm and MONTHS.get(mm[1].lower(), 4) >= 4) else y - 1
            period_src = r
    F["period"] = Field(period_val, "High" if period_src else "Low", period_src[1] if period_src else "", period_src[2] if period_src else None)

    # --- notice date
    nd = None
    r = first(r"(?:date of (?:issue|notice|order)|notice date|dated?|issued on)\s*[:\-]?\s*" + DATE_RE, lines)
    if r:
        nd = parse_date(r[0])
        if nd:
            F["notice_date"] = Field(nd.isoformat(), "High", r[1], r[2])
    if not nd:
        for pi, ln in lines[:25]:
            m = re.search(DATE_RE, ln)
            if m and parse_date(m.group(1)):
                nd = parse_date(m.group(1))
                F["notice_date"] = Field(nd.isoformat(), "Medium", ln, pi, "first date near top")
                break
    F.setdefault("notice_date", Field("", "Low"))

    # --- due date
    due, due_f = None, None
    for pi, ln in lines:
        m = re.search(r"(?:on or before|not later than|latest by|reply (?:by|on or before)|respond (?:by|on or before)|"
                      r"due date(?: for (?:reply|response|compliance))?|last date(?: for (?:reply|response))?)\s*[:\-]?\s*" + DATE_RE, ln, re.I)
        if m and parse_date(m.group(1)):
            due = parse_date(m.group(1))
            due_f = Field(due.isoformat(), "High", ln, pi)
            break
    if not due:
        for pi, ln in lines:
            m = re.search(r"within\s+(\d{1,3}|seven|ten|fifteen|thirty|forty-five|sixty|ninety|fourteen|twenty|twenty-one)\s*(?:\(\d+\)\s*)?"
                          r"(working\s+)?days", ln, re.I)
            if m and nd:
                n = m.group(1).lower()
                n = int(n) if n.isdigit() else NUMWORDS.get(n)
                if n:
                    if m.group(2):
                        d, k = nd, 0
                        while k < n:
                            d += timedelta(days=1)
                            if d.weekday() < 5:
                                k += 1
                        due = d
                    else:
                        due = nd + timedelta(days=n)
                    due_f = Field(due.isoformat(), "Low", ln, pi,
                                  f"computed: notice date + {n} {'working ' if m.group(2) else ''}days; check date of service")
                    break
    F["due_date"] = due_f or Field("", "Low", "No reply date found in the notice.")

    # --- amounts
    amts = []
    for pi, ln in lines:
        for m in re.finditer(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d{1,2})?)|\b([\d]{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?)\b", ln):
            raw = m.group(1) or m.group(2)
            v = money_to_float(raw)
            if v is None or v < 1:
                continue
            low = ln[max(0, m.start() - 50):m.start()].lower()   # text just before this amount
            label = ("total demand" if re.search(r"total (?:demand|amount|payable|liability)|net (?:demand|amount payable)|demand payable|amount payable", low)
                     else "tax" if re.search(r"\btax\b|igst|cgst|sgst", low) and not re.search(r"interest|penalty", low)
                     else "difference" if re.search(r"difference|shortfall|disallowed", low)
                     else "interest" if "interest" in low else "penalty" if "penalt" in low
                     else "refund" if "refund" in low else "other")
            amts.append(dict(value=v, label=label, line=ln, page=pi))
    seen, uniq = set(), []
    for a in amts:
        k = (a["value"], a["label"])
        if k not in seen:
            seen.add(k)
            uniq.append(a)
    head = next((a for a in uniq if a["label"] == "total demand"), None)
    diff = next((a for a in uniq if a["label"] == "difference"), None)
    if head:
        F["amount"] = Field(f"{head['value']:.2f}", "High", head["line"], head["page"], "labelled total")
    elif diff:
        F["amount"] = Field(f"{diff['value']:.2f}", "Medium", diff["line"], diff["page"], "labelled difference/shortfall; check")
    elif uniq:
        big = max(uniq, key=lambda a: a["value"])
        F["amount"] = Field(f"{big['value']:.2f}", "Low", big["line"], big["page"], "largest amount in notice; check")
    else:
        F["amount"] = Field("", "Low", "No amount found.")
    amounts = uniq[:12]

    # --- issue lines
    key = re.compile(r"discrepanc|mismatch|difference|not (?:been )?(?:filed|paid|reflected|disclosed)|excess|short|escaped|defect|failed|failure|"
                     r"reason|whereas|information|reported|claimed|ITC|TDS|26AS|AIS|scrutiny|demand|alleged|availed|cancelled|ineligible|short ?paid|suppress|wrongly|erroneous|liable|contravention|credit|defective", re.I)
    issue = []
    meta = re.compile(r"^[A-Za-z0-9 &./()\-]{2,45}:\s")
    paras, cur = [], []
    for _, l in lines:
        if meta.match(l) or l.isupper() or (len(l) < 45 and not re.search(r"[,.;:]$", l)):
            if cur:
                paras.append(" ".join(cur))
                cur = []
            continue
        cur.append(l)
    if cur:
        paras.append(" ".join(cur))
    for para_ in paras:
        for sent in re.split(r"(?<!Rs\.)(?<!No\.)(?<!Ref\.)(?<=[.;])\s+(?=[A-Z0-9])", para_):
            s_ = sent.strip()
            if 40 <= len(s_) <= 320 and key.search(s_) and s_ not in issue and not re.match(r"^(?:Note|Disclaimer|SAMPLE|NOTICE|FORM)\b", s_):
                issue.append(s_)
            if len(issue) >= 5:
                break

    # --- classify
    kind, scores = classify(full, secs, forms, act)
    law = None
    if act == "IT":
        law = it_law_for(ay_start, ty_start, bool(re.search(r"income[- ]tax act,?\s*2025", full, re.I)))
    elif act == "GST":
        law = gst_law_for(fy_start)

    if not pages or sum(len(p) for p in pages) < 200:
        notes.append("Very little text was found; check that the whole notice was read.")
    if re.search(r"\border\b.*\b(?:DRC-?07|assessment order|order[- ]in[- ]original)|DRC-?07", full, re.I):
        notes.append("This looks like an ORDER (e.g. DRC-07 / assessment order), not a notice. A reply outline may not be the right remedy - "
                     "check appeal limitation immediately.")

    flags = consistency_flags(act, kind, secs, fy_start, ay_start, law)
    return dict(flags=flags, fields=F, act=act, kind=kind, scores=scores, law=law, amounts=amounts, issue_lines=issue,
                sections=secs, forms=forms, ay_start=ay_start, fy_start=fy_start, ty_start=ty_start, notes=notes,
                text=full[:20000])


def _line_with(lines, needle):
    for pi, ln in lines:
        if needle in ln:
            return ln, pi
    return "", None


def classify(full, secs, forms, act):
    scores = {}
    for k, t in NOTICE_TYPES.items():
        if k == "OTHER":
            continue
        if act in ("IT", "GST") and t["act"] != act:
            continue
        sc = 0
        for f in t["forms"]:
            if re.search(f, " ".join(forms) + " " + full, re.I):
                sc += 6
        for s in t["sections"]:
            if any(re.search(s, x) for x in secs) or re.search(r"(?:section|sec\.?|u/s)\s*" + s, full, re.I):
                sc += 5
        for p in t["phrases"]:
            if re.search(p, full, re.I):
                sc += 1
        scores[k] = sc
    if not scores:
        return "OTHER", {}
    best = max(scores, key=scores.get)
    # tie / low-confidence guard
    if scores[best] < 3:
        return "OTHER", scores
    return best, scores


def reply_deadline(kind, due_field, notice_date_field, today=None):
    """Return dict with date, days_left, source."""
    today = today or date.today()
    t = NOTICE_TYPES[kind]
    if due_field and due_field.get("value"):
        d = date.fromisoformat(due_field["value"])
        return dict(date=d, days_left=(d - today).days, source=due_field.get("how") if due_field.get("how") != "found" else "stated in notice",
                    conf=due_field.get("conf"))
    days = t["reply_window"][1]
    if days and notice_date_field and notice_date_field.get("value"):
        nd = date.fromisoformat(notice_date_field["value"])
        d = nd + timedelta(days=days)
        return dict(date=d, days_left=(d - today).days, source=f"statutory/standard default of {days} days from notice date (verify date of service)", conf="Low")
    return dict(date=None, days_left=None, source="not stated", conf="Low")


def consistency_flags(act, kind, secs, fy_start, ay_start, law):
    """Cross-checks between what the notice cites and the year it relates to."""
    out = []
    base = {re.match(r"\d+[A-Z]*", x).group(0) for x in secs if re.match(r"\d+", x)}
    if act == "GST" and kind in ("GST_DRC_01", "GST_ASMT_10") and fy_start is not None:
        if fy_start >= 2024 and ({"73", "74"} & base) and "74A" not in base:
            out.append(dict(level="high", text=f"The notice cites s.73/s.74 but the period is FY {fy_start}-{str(fy_start + 1)[-2:]}. "
                            "From FY 2024-25 demand notices are meant to be issued under s.74A. This may be a ground of challenge - verify on the Act "
                            "and the notification dates before replying."))
        if fy_start <= 2023 and "74A" in base:
            out.append(dict(level="high", text=f"The notice cites s.74A but the period is FY {fy_start}-{str(fy_start + 1)[-2:]}, which s.73/74 govern. Verify."))
    if act == "IT" and ay_start is not None and ay_start <= 2026 and any(int(b) >= 262 for b in base if b.isdigit()):
        out.append(dict(level="medium", text="The notice cites section numbers from the Income-tax Act, 2025 for an assessment year that the 1961 Act governs. Check which Act the notice invokes."))
    return out

# ====================================================================================================
# WORD REPLY OUTLINE
# ====================================================================================================



NAVY = RGBColor(0x1F, 0x38, 0x64)
RED = RGBColor(0xB0, 0x1E, 0x1E)
BOX = "☐"          # empty checkbox
STATUS_SHORT = {OFFICIAL: "Official source checked", SECONDARY: "Secondary source - verify",
                VERIFY: "Year-specific - must verify"}
STATUS_FILL = {OFFICIAL: "E2EFDA", SECONDARY: "FFF2CC", VERIFY: "F8CBAD"}


def _shade(cell, fill):
    pr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), fill)
    pr.append(sh)


def _table(doc, header, rows, widths, fills=None, size=9):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(h)
        r.bold, r.font.size, r.font.color.rgb = True, Pt(size), RGBColor(255, 255, 255)
        _shade(c, "1F3864")
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            run = p.add_run(str(v))
            run.font.size = Pt(size)
            if fills and fills[ri] and i == fills[ri][0]:
                _shade(cells[i], fills[ri][1])
    for i, w in enumerate(widths):
        t.columns[i].width = Cm(w)
        for row in t.rows:
            row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def dmy(v):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})$", v or "")
    return f"{m[3]}/{m[2]}/{m[1]}" if m else (v or "")


def inr(x):
    n = int(round(float(x)))
    t = str(abs(n))
    if len(t) > 3:
        head, last3 = t[:-3], t[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        t = ",".join(parts + [last3])
    return "Rs " + t


def build_reply(result, fields, kind, verification, today=None, reviewer=""):
    """result: output of extract.analyse; fields: dict of user-confirmed values; kind: notice type key."""
    today = today or date.today()
    T = NOTICE_TYPES[kind]
    act = result["act"]
    law = result["law"] or {}
    dl = reply_deadline(kind, {"value": fields.get("due_date"), "conf": "High", "how": "confirmed by user"} if fields.get("due_date") else None,
                        {"value": fields.get("notice_date")} if fields.get("notice_date") else None, today)

    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(2.0)
    sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.6)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    st.paragraph_format.space_after = Pt(4)
    for name, size in (("Heading 1", 13), ("Heading 2", 11)):
        h = doc.styles[name]
        h.font.name, h.font.size, h.font.bold, h.font.color.rgb = "Calibri", Pt(size), True, NAVY
        h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(10), Pt(3)

    # header/footer banner
    for part in (sec.header, sec.footer):
        p = part.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run("DRAFT FOR PROFESSIONAL REVIEW - NOT TO BE FILED UNTIL VERIFIED AGAINST THE NOTICE AND THE BARE ACT")
        r.bold, r.font.size, r.font.color.rgb = True, Pt(8), RED

    p = doc.add_paragraph()
    r = p.add_run("Reply outline: " + T["title"])
    r.bold, r.font.size, r.font.color.rgb = True, Pt(16), NAVY
    p = doc.add_paragraph()
    p.add_run(f"Prepared {today:%d %b %Y} with the Tax Notice Summariser (knowledge base reviewed {KB_VERSION}). "
              "Square brackets [ ] mark facts only you can supply.").italic = True

    # ------------------------------------------------------------------ 1 snapshot
    doc.add_heading("1. Notice snapshot (as confirmed by the reviewer)", 1)
    F = result["fields"]
    rows = []
    label = [("taxpayer_name", "Taxpayer"), ("taxpayer_id", "PAN / GSTIN"), ("din", "DIN"), ("reference", "Reference no."),
             ("notice_date", "Notice date"), ("period", "Period"), ("sections", "Sections cited"), ("forms", "Forms cited"),
             ("due_date", "Reply due date"), ("amount", "Headline amount")]
    for k, lab in label:
        v = fields.get(k, F.get(k, {}).get("value", ""))
        if k in ("notice_date", "due_date"):
            v = dmy(v)
        if k == "amount" and v:
            try:
                v = inr(float(v))
            except ValueError:
                pass
        conf = F.get(k, {}).get("conf", "-")
        src = F.get(k, {}).get("snippet", "")
        rows.append((lab, v or "[not found - fill in]", conf, src[:70]))
    _table(doc, ["Field", "Value", "Extraction confidence", "Where found"], rows, [3.2, 6.2, 2.6, 5.0], size=8.5)
    if result["amounts"]:
        doc.add_paragraph("Other amounts seen in the notice (check each against the notice): " +
                          "; ".join(f"{inr(a['value'])} ({a['label']})" for a in result["amounts"][:8]) + ".").runs[0].font.size = Pt(9)

    # ------------------------------------------------------------------ 2 what it is about
    doc.add_heading("2. What the notice is about", 1)
    doc.add_paragraph(T["what"])
    if result["issue_lines"]:
        doc.add_paragraph("Key lines from the notice (verbatim, for you to read against the original):").runs[0].bold = True
        for s in result["issue_lines"][:5]:
            doc.add_paragraph(s, style="List Bullet").runs[0].font.size = Pt(9.5)
    for f in result.get("flags", []):
        p = doc.add_paragraph()
        r = p.add_run(("ATTENTION: " if f["level"] == "high" else "Note: ") + f["text"])
        r.bold, r.font.color.rgb = True, RED
    for n in result.get("notes", []):
        doc.add_paragraph("Note: " + n).runs[0].italic = True

    # ------------------------------------------------------------------ 3 governing law
    doc.add_heading("3. Governing law and provisions to check", 1)
    if law:
        p = doc.add_paragraph()
        p.add_run(f"Which law applies: {law.get('act', '')}" + (f" - demand provision {law['demand']}" if law.get("demand") else "") + ". ").bold = True
        p.add_run(law.get("note", ""))
    rows, fills = [], []
    for pv in T["provisions"]:
        rows.append((pv["ref"], pv["why"], STATUS_SHORT[pv["status"]], BOX))
        fills.append((2, STATUS_FILL[pv["status"]]))
    _table(doc, ["Provision", "Why it matters here", "Status of this reference", "Checked"], rows, [4.0, 7.6, 3.6, 1.8], fills, size=8.5)
    if act == "IT" and law.get("act", "").endswith("1961"):
        doc.add_paragraph("Income-tax Act, 2025 reference numbers (for convenience only; the 1961 Act governs this period):").runs[0].bold = True
        cited = {re.match(r"\d+[A-Z]*", s).group(0) for s in result["sections"] if re.match(r"\d+", s)}
        mp = [(o, n, subj, STATUS_SHORT[st_]) for (o, n, subj, st_) in IT_MAP if o in cited]
        if mp:
            _table(doc, ["Old section", "New section", "Subject", "Status"], mp, [2.5, 2.5, 8.5, 3.5], size=8.5)
        else:
            doc.add_paragraph("No cited section matched the mapping table.")

    # ------------------------------------------------------------------ 4 deadlines
    doc.add_heading("4. Deadlines", 1)
    dtxt = dl["date"].strftime("%d %b %Y") if dl["date"] else "not stated"
    left = ""
    if dl["days_left"] is not None:
        left = (f"{dl['days_left']} day(s) from today" if dl["days_left"] >= 0 else f"OVERDUE by {-dl['days_left']} day(s) - seek extension / act immediately")
    p = doc.add_paragraph()
    r = p.add_run(f"Reply due: {dtxt}  {('(' + left + ')') if left else ''}")
    r.bold = True
    if dl["days_left"] is not None and dl["days_left"] < 0:
        r.font.color.rgb = RED
    doc.add_paragraph(f"Basis: {dl['source']}. {T['reply_window'][0]}")
    doc.add_paragraph("Time limits (limitation for the notice itself, payment periods, appeal periods) change by year and section. "
                      "Confirm each on the bare Act before relying on it. " + BOX + " Deadlines verified")

    # ------------------------------------------------------------------ 5 outline
    doc.add_heading("5. Draft reply outline", 1)
    nm = fields.get("taxpayer_name") or "[Name of taxpayer]"
    pid = fields.get("taxpayer_id") or "[PAN/GSTIN]"
    for ln in ["To,", "The [designation of officer / proper officer]", "[Office / jurisdiction]", "",
               f"Sub: Reply to {T['title'].split(' - ')[0]} dated {dmy(fields.get('notice_date')) or '[date]'}"
               f" - {nm} ({pid}) - {fields.get('period') or '[period]'}",
               f"Ref: Notice/DIN {fields.get('din') or fields.get('reference') or '[no.]'}", "", "Respected Sir/Madam,", ""]:
        doc.add_paragraph(ln).paragraph_format.space_after = Pt(0)
    doc.add_heading("A. Preliminary", 2)
    doc.add_paragraph("1. Acknowledge receipt of the notice on [date of service] and state that this reply is filed within time / "
                      "with a request for condonation of delay [delete one].")
    doc.add_paragraph("2. State, without prejudice, any jurisdictional or limitation objection: [applicable? give the facts and the provision "
                      "relied on - verify before including].")
    doc.add_heading("B. Facts", 2)
    doc.add_paragraph("3. [Brief facts: the taxpayer, nature of business, return/filing history for the period.]")
    doc.add_paragraph("4. [Facts relevant to the issue raised in the notice, with dates and amounts.]")
    doc.add_heading("C. Submissions on each point raised", 2)
    for i, pt in enumerate(T["reply_points"], 5):
        doc.add_paragraph(f"{i}. {pt}  [Your facts / working / evidence reference: ______ ]")
    doc.add_heading("D. Request", 2)
    doc.add_paragraph("It is requested that the proceedings be dropped / the demand be reduced to [amount] / a personal hearing be granted "
                      "[delete as applicable], and that the submissions and documents enclosed be taken on record.")
    doc.add_paragraph("Enclosures: [list the documents in section 6, numbered, with page references]")
    doc.add_paragraph("Place: [ ]   Date: [ ]            Signature: [ ]   Name / authority: [ ]")

    # ------------------------------------------------------------------ 6 documents
    doc.add_heading("6. Documents to gather", 1)
    for d_ in T["documents"]:
        doc.add_paragraph(f"{BOX}  {d_}")

    # ------------------------------------------------------------------ 7 next steps
    doc.add_heading("7. If the reply is not accepted", 1)
    for e in T["escalation"]:
        doc.add_paragraph(e, style="List Bullet")
    doc.add_paragraph("Limitation for appeals and payments is short. Diary the dates as soon as any order or demand is received.").runs[0].italic = True

    # ------------------------------------------------------------------ 8 verification record
    doc.add_page_break()
    doc.add_heading("8. Verification record (complete before filing)", 1)
    doc.add_paragraph("This outline was generated by software from the notice text and a knowledge base that is itself unverified in places. "
                      "Nothing here is legal advice or a statement of law. The reviewer's confirmations are recorded below.")
    items = [("fields", "Every extracted field in section 1 was compared with the original notice and corrected where needed."),
             ("act", "The applicable Act and section (old vs new Income-tax Act; ss.73/74 vs s.74A for GST) were confirmed for the period of the notice."),
             ("provisions", "Each provision in section 3 was checked against the bare Act / official source, and the 'Checked' boxes were ticked."),
             ("deadlines", "The reply date and any limitation or payment periods were confirmed, including the date of service of the notice."),
             ("review", "A qualified professional reviewed the draft and takes responsibility for the final reply.")]
    for key, text in items:
        done = verification.get(key)
        doc.add_paragraph(f"{'☑' if done else BOX}  {text}" + ("  (confirmed in the tool)" if done else ""))
    doc.add_paragraph(f"Reviewer: {reviewer or '____________________'}      Membership no.: ______________      Date: ______________")
    doc.add_heading("Knowledge-base sources (reviewed " + KB_VERSION + ")", 2)
    for s in KB_SOURCES:
        doc.add_paragraph(s, style="List Bullet").runs[0].font.size = Pt(9)
    doc.add_paragraph("Status key: 'Official source checked' = confirmed against an official publication when the knowledge base was built; "
                      "'Secondary source' = taken from practitioner material, which can conflict; 'Year-specific' = limits and amounts that change by year.").runs[0].font.size = Pt(9)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# =====================================================================================================
# POWERPOINT
# =====================================================================================================
def build_deck(result, fields, kind, today=None):
    from pptx import Presentation
    from pptx.util import Inches, Pt as PPt
    from pptx.dml.color import RGBColor as PRGB
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
    from pptx.enum.shapes import MSO_SHAPE

    today = today or date.today()
    T = NOTICE_TYPES[kind]
    F = result["fields"]
    law = result["law"] or {}
    dl = reply_deadline(kind, {"value": fields.get("due_date"), "conf": "High", "how": "confirmed by user"} if fields.get("due_date") else None,
                        {"value": fields.get("notice_date")} if fields.get("notice_date") else None, today)
    C_NAVY, C_TEAL, C_ORG = PRGB(0x1F, 0x38, 0x64), PRGB(0x1B, 0x8A, 0x8F), PRGB(0xE0, 0x7B, 0x39)
    C_GREY, C_LIGHT, WHITE, C_RED = PRGB(0x45, 0x4B, 0x55), PRGB(0xEE, 0xF2, 0xF8), PRGB(255, 255, 255), PRGB(0xB0, 0x1E, 0x1E)
    FILL = {OFFICIAL: PRGB(0xE2, 0xEF, 0xDA), SECONDARY: PRGB(0xFF, 0xF2, 0xCC), VERIFY: PRGB(0xF8, 0xCB, 0xAD)}

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    n = [0]

    def tb(sl, x, y, w, h, lines, size=16, bold=False, color=C_GREY, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, space=6):
        s = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = s.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        for i, ln in enumerate(lines if isinstance(lines, list) else [lines]):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            p.space_after = PPt(space)
            r = p.add_run()
            r.text = ln
            r.font.size, r.font.bold, r.font.color.rgb, r.font.name = PPt(size), bold, color, "Calibri"
        return s

    def slide(title_text):
        sl = prs.slides.add_slide(blank)
        n[0] += 1
        bar = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(1.05))
        bar.fill.solid()
        bar.fill.fore_color.rgb = C_NAVY
        bar.line.fill.background()
        tb(sl, 0.6, 0.15, 12.2, 0.8, title_text, 28, True, WHITE, anchor=MSO_ANCHOR.MIDDLE)
        tb(sl, 0.6, 7.05, 11, 0.3, f"DRAFT - verify before use  |  Knowledge base reviewed {KB_VERSION}", 11, True, C_RED)
        tb(sl, 12.1, 7.05, 0.7, 0.3, str(n[0]), 11, False, C_GREY, PP_ALIGN.RIGHT)
        return sl

    def card(sl, x, y, w, h, head, body, fill=C_LIGHT, hc=C_NAVY, size=15):
        r = sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
        r.adjustments[0] = 0.05
        r.fill.solid()
        r.fill.fore_color.rgb = fill
        r.line.fill.background()
        tb(sl, x + 0.15, y + 0.08, w - 0.3, 0.5, head, 17, True, hc)
        tb(sl, x + 0.15, y + 0.6, w - 0.3, h - 0.65, body, size, False, C_GREY)

    def table(sl, x, y, w, rows, widths, size=12, fills=None, rowh=0.5):
        t = sl.shapes.add_table(len(rows), len(widths), Inches(x), Inches(y), Inches(w), Inches(rowh * len(rows))).table
        t.rows[0].height = Inches(0.45)
        for ri_ in range(1, len(rows)):
            t.rows[ri_].height = Inches(rowh)
        for j, wd in enumerate(widths):
            t.columns[j].width = Inches(wd)
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                c = t.cell(i, j)
                c.text = str(v)
                p = c.text_frame.paragraphs[0]
                p.font.size, p.font.name = PPt(size), "Calibri"
                c.text_frame.word_wrap = True
                if i == 0:
                    p.font.bold, p.font.color.rgb = True, WHITE
                    c.fill.solid()
                    c.fill.fore_color.rgb = C_NAVY
                elif fills and fills.get((i, j)) is not None:
                    c.fill.solid()
                    c.fill.fore_color.rgb = fills[(i, j)]
        return t

    def clip(s, k):
        s = str(s or "")
        return s if len(s) <= k else s[:k - 1].rstrip() + "…"

    dmy_ = lambda v: dmy(v) if v else ""
    amt = fields.get("amount") or ""
    try:
        amt_txt = inr(float(amt)) if amt else "not found"
    except ValueError:
        amt_txt = amt
    late = dl["days_left"] is not None and dl["days_left"] < 0
    due_txt = (dl["date"].strftime("%d %b %Y") if dl["date"] else "not stated")
    left_txt = ("" if dl["days_left"] is None else (f"{dl['days_left']} days left" if dl["days_left"] >= 0 else f"OVERDUE by {-dl['days_left']} days"))

    # 1 title
    sl = prs.slides.add_slide(blank)
    n[0] += 1
    bg = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    bg.fill.solid()
    bg.fill.fore_color.rgb = C_NAVY
    bg.line.fill.background()
    tb(sl, 0.9, 1.9, 11.5, 1.8, clip(T["title"], 90), 38, True, WHITE)
    tb(sl, 0.9, 3.9, 11.5, 1.2, [clip(fields.get("taxpayer_name") or "[Taxpayer]", 70) + "   |   " + (fields.get("taxpayer_id") or ""),
                                  (fields.get("period") or "") + "   |   Notice dated " + dmy_(fields.get("notice_date"))], 20, False, PRGB(0xBF, 0xD7, 0xEA))
    tb(sl, 0.9, 6.2, 11.5, 0.8, "DRAFT FOR PROFESSIONAL REVIEW - verify against the notice and the bare Act before any use", 15, True, PRGB(0xFF, 0xC0, 0x7A))

    # 2 at a glance
    sl = slide("The notice at a glance")
    rows = [("Item", "Detail")]
    for lab, v in [("Authority", F["authority"]["value"]), ("Notice type", T["title"]), ("Taxpayer", fields.get("taxpayer_name")),
                   ("PAN / GSTIN", fields.get("taxpayer_id")), ("DIN / reference", fields.get("din") or fields.get("reference")),
                   ("Notice date", dmy_(fields.get("notice_date"))), ("Period", fields.get("period")),
                   ("Sections / forms cited", ", ".join(x for x in (fields.get("sections"), fields.get("forms")) if x)),
                   ("Reply due", f"{due_txt}   {left_txt}"), ("Headline amount", amt_txt)]:
        rows.append((lab, clip(v or "[not found]", 110)))
    fills = {(9, 1): PRGB(0xF8, 0xCB, 0xAD)} if late else {}
    table(sl, 0.6, 1.25, 12.1, rows, [3.2, 8.9], size=15, fills=fills, rowh=0.5)

    # 3 what it says
    sl = slide("What the notice is about")
    tb(sl, 0.6, 1.25, 12.1, 1.3, clip(T["what"], 330), 19, False, C_GREY)
    lines = result["issue_lines"][:4] or ["(no key lines detected - read the notice)"]
    card(sl, 0.6, 2.7, 12.1, 2.7, "Key lines from the notice (verbatim)", ["• " + clip(s, 210) for s in lines], size=16)
    y = 5.6
    for f in result.get("flags", [])[:2]:
        tb(sl, 0.6, y, 12.1, 0.9, "ATTENTION: " + clip(f["text"], 260), 14, True, C_RED)
        y += 0.9

    # 4 law
    sl = slide("Which law applies")
    act_line = law.get("act", "Not determined") + (f"  -  demand provision {law['demand']}" if law.get("demand") else "")
    card(sl, 0.6, 1.3, 12.1, 2.0, act_line, [clip(law.get("note", ""), 420), f"Confidence: {law.get('confidence', 'Low')}"], size=17)
    if result["act"] == "IT" and str(law.get("act", "")).endswith("1961"):
        cited = {re.match(r"\d+[A-Z]*", s).group(0) for s in result["sections"] if re.match(r"\d+", s)}
        mp = [(o, nw, clip(subj, 90), {OFFICIAL: "Official", SECONDARY: "Secondary - verify", VERIFY: "Verify"}[st_]) for (o, nw, subj, st_) in IT_MAP if o in cited]
        if mp:
            tb(sl, 0.6, 3.55, 12, 0.4, "Income-tax Act, 2025 numbers (reference only - the 1961 Act governs this period)", 15, True, C_NAVY)
            fl = {(i + 1, 3): (FILL[OFFICIAL] if r[3] == "Official" else FILL[SECONDARY]) for i, r in enumerate(mp)}
            table(sl, 0.6, 4.0, 12.1, [("Old section", "New section", "Subject", "Status")] + mp[:6], [2.0, 2.0, 5.9, 2.2], size=13, fills=fl, rowh=0.45)
    else:
        tb(sl, 0.6, 3.6, 12.1, 2.5, ["Check before replying:", "• Is the section cited correct for the financial year?",
                                      "• Is the notice within the limitation period for that section?",
                                      "• Were the notification dates and procedure followed?"], 19, True, C_GREY)

    # 5 provisions
    provs = T["provisions"]
    chunks = [provs[i:i + 4] for i in range(0, len(provs), 4)] or [[]]
    for ci, ch in enumerate(chunks):
        sl = slide("Provisions to check" + (f" ({ci + 1}/{len(chunks)})" if len(chunks) > 1 else ""))
        rows = [("Provision", "Why it matters here", "Status")]
        fills = {}
        for i, p_ in enumerate(ch, 1):
            rows.append((clip(p_["ref"], 70), clip(p_["why"], 240), {OFFICIAL: "Official source checked", SECONDARY: "Secondary - verify", VERIFY: "Year-specific - verify"}[p_["status"]]))
            fills[(i, 2)] = FILL[p_["status"]]
        table(sl, 0.6, 1.25, 12.1, rows, [3.3, 6.6, 2.2], size=14, fills=fills, rowh=1.15)
        tb(sl, 0.6, 6.6, 12.1, 0.4, "Green = cross-checked against an official source; yellow/orange = verify on the bare Act yourself.", 12, False, C_GREY)

    # 6 deadline + reply plan
    sl = slide("Deadline and reply plan")
    card(sl, 0.6, 1.3, 4.2, 2.6, "Reply due", [due_txt, left_txt or "date not stated", clip(dl["source"], 90)],
         fill=PRGB(0xF8, 0xCB, 0xAD) if late else C_LIGHT, hc=C_RED if late else C_NAVY, size=20)
    tb(sl, 0.6, 4.1, 4.2, 2.6, [clip(T["reply_window"][0], 150), "Limitation and appeal periods change by year - verify each."], 15, False, C_GREY)
    pts = T["reply_points"][:6]
    card(sl, 5.0, 1.3, 7.7, 5.4, "Reply outline - points to cover", [f"{i}. {clip(p_, 150)}" for i, p_ in enumerate(pts, 1)], size=17)

    # 7 documents + escalation
    sl = slide("Documents to gather and next steps")
    card(sl, 0.6, 1.3, 6.0, 5.4, "Documents checklist", ["☐  " + clip(d, 70) for d in T["documents"][:9]], size=18)
    card(sl, 6.8, 1.3, 5.9, 5.4, "If the reply is not accepted", ["• " + clip(e, 120) for e in T["escalation"][:5]] +
         ["", "Diary appeal and payment dates the day any order is received."], fill=PRGB(0xDD, 0xEE, 0xEF), hc=C_TEAL, size=18)

    # 8 verification
    sl = slide("Verify before use")
    checks = ["Extracted fields compared with the original notice", "Applicable Act / section confirmed for the period",
              "Each provision checked on the bare Act or an official source", "Deadlines and service date confirmed",
              "Reviewed and approved by a qualified professional"]
    card(sl, 0.6, 1.3, 6.4, 4.6, "Reviewer checklist", ["☐  " + c for c in checks], size=19)
    card(sl, 7.2, 1.3, 5.5, 4.6, "Sources used by the knowledge base", ["• " + clip(s, 120) for s in KB_SOURCES[:4]], fill=PRGB(0xFF, 0xF6, 0xDD), hc=C_ORG, size=13)
    tb(sl, 0.6, 6.1, 12.1, 0.8, "Generated by software from the notice text. Not legal advice. Citations, limits and penalties must be verified on the bare Act before any reply is filed.", 16, True, C_RED)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# =====================================================================================================
# WEB APP
# =====================================================================================================
SAMPLES = {
    "Income Tax: intimation u/s 143(1), AY 2025-26": """SAMPLE (synthetic) - INTIMATION UNDER SECTION 143(1) OF THE INCOME-TAX ACT, 1961
DIN & Notice Ref No.: SAMPLE/CPC/2526/A1/100000001
Date of notice: 12/11/2026
Name of Assessee: Sunrise Traders Private Limited
PAN: AABCS1234F
Assessment Year: 2025-26
Your return of income for the above assessment year has been processed under section 143(1).
There is a mismatch between the TDS credit claimed in the return and the credit available in Form 26AS.
Credit for tax deducted at source claimed in return: Rs. 4,85,000. Credit as per Form 26AS: Rs. 3,92,500.
Difference disallowed as an adjustment under section 143(1)(a): Rs. 92,500.
Tax payable on adjustment: Rs. 92,500
Interest under section 234B: Rs. 21,930
Interest under section 234C: Rs. 12,000
Total demand payable: Rs. 1,26,430
If you disagree with the adjustment you may respond online within 30 days of this notice.
The demand is payable within 30 days; failing which interest under section 220(2) will be charged.""",
    "Income Tax: show cause u/s 148A(1), AY 2022-23 (overdue)": """SAMPLE (synthetic) - SHOW CAUSE NOTICE UNDER SECTION 148A(1) OF THE INCOME-TAX ACT, 1961
DIN: SAMPLE/ITBA/AST/S/148A(1)/2026-27/1000000003(1)
Date: 14/11/2026
Name of Assessee: Meera Kapoor
PAN: BQRPK7788M
Assessment Year: 2022-23
Whereas information has been received which suggests that income chargeable to tax has escaped assessment
for the above assessment year. The information indicates a cash deposit of Rs. 18,50,000 in a savings account
that does not appear to be reflected in the return of income filed.
You are hereby given an opportunity to show cause why a notice under section 148 should not be issued.
Your reply must reach this office on or before 26/11/2026 through the e-filing portal.""",
    "GST: show cause notice DRC-01 under s.73 for FY 2024-25 (wrong section)": """SAMPLE (synthetic) - FORM GST DRC-01 - SUMMARY OF SHOW CAUSE NOTICE
SCN Reference No.: SAMPLE/DRC01/2026/001377
Date: 16/11/2026
GSTIN: 33AAHCT3344R1ZQ
Legal name: Tamil Textiles Exports Pvt Ltd
Financial Year: 2024-25
Show cause notice under section 73 of the CGST Act, 2017 for the financial year 2024-25.
It is alleged that tax was short paid because outward supplies in GSTR-1 exceed the turnover in GSTR-3B.
Tax: Rs. 2,40,000
Interest under section 50: Rs. 31,000
Total demand: Rs. 2,71,000
Reply in Form DRC-06 on or before 16/12/2026.""",
    "GST: ASMT-10 scrutiny notice, FY 2023-24": """SAMPLE (synthetic) - FORM GST ASMT-10 - NOTICE FOR INTIMATING DISCREPANCIES IN THE RETURN AFTER SCRUTINY
Reference No.: SAMPLE/ASMT10/2026/000501
Date: 10/11/2026
GSTIN: 27AABCS1234F1Z5
Legal name: Sunrise Traders Private Limited
Financial Year: 2023-24
On scrutiny of the returns filed under section 61 of the CGST Act, the following discrepancies were noticed:
Input tax credit claimed in GSTR-3B exceeds the credit reflected in GSTR-2A/2B for the year.
ITC claimed in GSTR-3B: Rs. 28,40,000. ITC as per GSTR-2B: Rs. 24,15,000. Difference: Rs. 4,25,000.
You are requested to explain the discrepancy in Form ASMT-11 within 30 days of the receipt of this notice.""",
}

# =====================================================================================================
# DESKTOP WINDOW
# =====================================================================================================
FIELD_KEYS = [("taxpayer_name", "Taxpayer name"), ("taxpayer_id", "PAN / GSTIN"), ("din", "DIN"),
              ("reference", "Reference no."), ("notice_date", "Notice date (YYYY-MM-DD)"), ("period", "Period"),
              ("sections", "Sections cited"), ("forms", "Forms cited"),
              ("due_date", "Reply due date (YYYY-MM-DD)"), ("amount", "Headline amount (Rs)")]


def load_notice(path):
    """PDF path -> (analysis result, warnings). Raises ValueError with a plain message."""
    with open(path, "rb") as fh:
        data = fh.read()
    if not data.startswith(b"%PDF"):
        raise ValueError("That file is not a PDF.")
    pages, _how, warnings = read_pdf(data)
    if not any((p or "").strip() for p in pages):
        raise ValueError("No readable text found in this PDF (it may be a scan). Install Tesseract OCR, or use a text PDF.")
    return analyse(pages), warnings


def make_file(res, values, kind, fmt):
    """fmt 'docx' or 'pptx' -> bytes. values = the (possibly corrected) field values from the screen."""
    fields = {k: (values.get(k) or "").strip()[:300] for k, _ in FIELD_KEYS}
    if fmt == "docx":
        return build_reply(res, fields, kind, {"fields": True, "act": True, "review": True})
    return build_deck(res, fields, kind)


def draft_text(res, values, kind):
    """Plain-text version of the Word reply outline (same content), for the Draft reply tab."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(io.BytesIO(make_file(res, values, kind, "docx")))
    out = []
    for el in doc.element.body.iterchildren():
        if el.tag.endswith("}p"):
            t = Paragraph(el, doc).text.strip()
            if t:
                out.append(t)
            else:
                out.append("")
        elif el.tag.endswith("}tbl"):
            for r in Table(el, doc).rows:
                cells = []
                for c in r.cells:
                    t = " ".join(c.text.split())
                    if not cells or cells[-1] != t:
                        cells.append(t)
                out.append("  |  ".join(cells))
            out.append("")
    txt = "\n".join(out)
    while "\n\n\n" in txt:
        txt = txt.replace("\n\n\n", "\n\n")
    return txt.strip()


def summary_text(res, kind):
    T = NOTICE_TYPES[kind]
    F = res["fields"]
    dl = reply_deadline(kind, F["due_date"], F["notice_date"])
    L = res["law"] or dict(act="Not determined", confidence="Low", note="")
    if dl["date"]:
        due = dl["date"].strftime("%d %b %Y") + (f"  ({dl['days_left']} days left)" if dl["days_left"] >= 0 else f"  (OVERDUE by {-dl['days_left']} days)")
    else:
        due = "not stated"
    amt = F["amount"]["value"]
    out = [T["title"], "", "What it is: " + T["what"], "",
           "Reply due: " + due, "Amount: " + (inr(float(amt)) if amt else "not found"),
           "Law that applies: %s  (confidence %s)" % (L["act"], L["confidence"])]
    if L.get("note"):
        out.append(L["note"])
    if res["flags"]:
        out += ["", "FLAGS - check these first:"] + ["  ! " + str(f) for f in res["flags"]]
    if res["issue_lines"]:
        out += ["", "Key lines from the notice:"] + ["  - " + l for l in res["issue_lines"][:4]]
    out += ["", "Provisions to check (verify each on the bare Act):"]
    lab = {OFFICIAL: "official source checked", SECONDARY: "secondary source - verify", VERIFY: "year-specific - must verify"}
    out += ["  - %s  [%s]\n      %s" % (p["ref"], lab[p["status"]], p["why"]) for p in T["provisions"]]
    return "\n".join(out)


def run_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    root = tk.Tk()
    root.title("Tax Notice Summariser & Reply Drafter")
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry("%dx%d+%d+%d" % (min(1100, sw - 60), min(720, sh - 120), 30, 30))
    root.minsize(760, 480)
    state = dict(res=None, kind=None, warnings=[])
    vars_ = {k: tk.StringVar() for k, _ in FIELD_KEYS}
    type_names = {t["title"]: k for k, t in NOTICE_TYPES.items()}
    type_var = tk.StringVar()
    confirm = tk.IntVar(value=0)
    status = tk.StringVar(value="Click 'Upload notice (PDF)' to start.")

    top = ttk.Frame(root, padding=10)
    top.pack(fill="x")
    up_btn = ttk.Button(top, text="Upload notice (PDF)")
    up_btn.pack(side="left")
    ttk.Label(top, textvariable=status, foreground="#1f3864").pack(side="left", padx=12)

    bot = ttk.Frame(root, padding=10)
    bot.pack(side="bottom", fill="x")
    chk = ttk.Checkbutton(
        bot, variable=confirm, command=lambda: refresh_buttons(),
        text="I compared the details with the original notice and confirmed which Act / section applies. This is a draft; I will verify\n"
             "every provision, deadline and the final reply with a qualified professional before anything is filed.")
    chk.pack(anchor="w")
    row = ttk.Frame(bot)
    row.pack(anchor="w", pady=(8, 0))
    word_btn = ttk.Button(row, text="Download Word reply outline", state="disabled", width=30)
    ppt_btn = ttk.Button(row, text="Download PowerPoint", state="disabled", width=24)
    word_btn.pack(side="left")
    ppt_btn.pack(side="left", padx=8)
    draft_btn = ttk.Button(row, text="Download draft reply", state="disabled", width=22)
    draft_btn.pack(side="left")
    ttk.Label(row, text="<- tick the box above to enable", foreground="#b45309").pack(side="left", padx=6)
    ttk.Label(bot, text="Decision-support only. Not legal advice.", foreground="#777").pack(anchor="w", pady=(8, 0))

    body = ttk.Frame(root, padding=(10, 0))
    body.pack(fill="both", expand=True)
    left = ttk.LabelFrame(body, text="Extracted details (correct anything that is wrong)", padding=8)
    left.pack(side="left", fill="y")
    ttk.Label(left, text="Notice type").grid(row=0, column=0, sticky="w")
    combo = ttk.Combobox(left, textvariable=type_var, values=list(type_names), state="readonly", width=44)
    combo.grid(row=1, column=0, columnspan=2, sticky="we", pady=(0, 6))
    for i, (k, lab) in enumerate(FIELD_KEYS):
        r0, c0 = 2 + 2 * (i // 2), i % 2
        ttk.Label(left, text=lab).grid(row=r0, column=c0, sticky="w", padx=(0, 8))
        ttk.Entry(left, textvariable=vars_[k], width=24).grid(row=r0 + 1, column=c0, sticky="we", pady=(0, 4), padx=(0, 8))
    nb = ttk.Notebook(body)
    nb.pack(side="left", fill="both", expand=True, padx=(10, 0))

    def make_tab(title):
        fr = ttk.Frame(nb, padding=6)
        nb.add(fr, text=title)
        t = tk.Text(fr, wrap="word", font=("Segoe UI", 10), state="disabled")
        sbar = ttk.Scrollbar(fr, command=t.yview)
        t.configure(yscrollcommand=sbar.set)
        sbar.pack(side="right", fill="y")
        t.pack(fill="both", expand=True)
        return t

    txt = make_tab("Summary & provisions")
    dtxt = make_tab("Draft reply")

    def set_text(widget, content):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")

    def refresh_buttons():
        ok = "!disabled" if (state["res"] and confirm.get()) else "disabled"
        word_btn.state([ok])
        ppt_btn.state([ok])
        draft_btn.state([ok])

    def show():
        kind = state["kind"]
        set_text(txt, summary_text(state["res"], kind))
        show_draft()

    def show_draft(_=None):
        if not state["res"]:
            set_text(dtxt, "Upload a notice to see the draft reply here.")
            return
        try:
            set_text(dtxt, "DRAFT - for review only. Verify every provision, date and figure before use.\n\n"
                     + draft_text(state["res"], {k: v.get() for k, v in vars_.items()}, state["kind"]))
        except Exception as e:
            set_text(dtxt, "Could not build the draft: %s: %s" % (type(e).__name__, e))

    nb.bind("<<NotebookTabChanged>>", show_draft)

    def on_type(_=None):
        if state["res"] and type_var.get() in type_names:
            state["kind"] = type_names[type_var.get()]
            show()

    combo.bind("<<ComboboxSelected>>", on_type)
    set_text(dtxt, "Upload a notice to see the draft reply here.")

    def upload():
        path = filedialog.askopenfilename(title="Select the notice", filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")])
        if not path:
            return
        status.set("Reading " + os.path.basename(path) + " ...")
        root.update_idletasks()
        try:
            res, warnings = load_notice(path)
        except ValueError as e:
            status.set("Could not read the notice.")
            messagebox.showerror("Notice", str(e))
            return
        except Exception as e:
            status.set("Could not read the notice.")
            messagebox.showerror("Notice", "Unexpected problem reading this PDF: %s: %s" % (type(e).__name__, e))
            return
        state.update(res=res, kind=res["kind"], warnings=warnings)
        for k, _ in FIELD_KEYS:
            v = res["fields"][k]["value"]
            vars_[k].set("" if v in (None, "") else str(v))
        type_var.set(NOTICE_TYPES[res["kind"]]["title"])
        confirm.set(0)
        show()
        if warnings:
            messagebox.showwarning("Please note", "\n".join(str(w) for w in warnings))
        status.set("Loaded: " + os.path.basename(path) + "   - check the details, tick the box, then download.")
        refresh_buttons()

    def save(fmt):
        if not state["res"] or not confirm.get():
            messagebox.showinfo("Verify first", "Tick the verification box before downloading.")
            return
        ext, name, label = (".docx", "Notice_Reply_Outline.docx", "Word document") if fmt == "docx" else (".pptx", "Notice_Summary.pptx", "PowerPoint")
        path = filedialog.asksaveasfilename(defaultextension=ext, initialfile=name, filetypes=[(label, "*" + ext)])
        if not path:
            return
        try:
            data = make_file(state["res"], {k: v.get() for k, v in vars_.items()}, state["kind"], fmt)
            with open(path, "wb") as fh:
                fh.write(data)
        except PermissionError:
            messagebox.showerror("Save", "Cannot write there. Close the file if it is open in Word/PowerPoint, or choose another folder.")
            return
        except Exception as e:
            messagebox.showerror("Save", "Could not create the file: %s: %s" % (type(e).__name__, e))
            return
        status.set("Saved: " + path)
        messagebox.showinfo("Saved", "Saved to:\n" + path)

    def save_draft():
        if not state["res"] or not confirm.get():
            messagebox.showinfo("Verify first", "Tick the verification box before downloading.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".docx", initialfile="Draft_Reply.docx",
                                            filetypes=[("Word document", "*.docx"), ("Plain text", "*.txt")])
        if not path:
            return
        try:
            vals = {k: v.get() for k, v in vars_.items()}
            if path.lower().endswith(".txt"):
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write("DRAFT - for review only. Verify every provision, date and figure before use.\n\n"
                             + draft_text(state["res"], vals, state["kind"]))
            else:
                with open(path, "wb") as fh:
                    fh.write(make_file(state["res"], vals, state["kind"], "docx"))
        except PermissionError:
            messagebox.showerror("Save", "Cannot write there. Close the file if it is open, or choose another folder.")
            return
        except Exception as e:
            messagebox.showerror("Save", "Could not create the file: %s: %s" % (type(e).__name__, e))
            return
        status.set("Saved: " + path)
        messagebox.showinfo("Saved", "Saved to:\n" + path)

    draft_btn.configure(command=save_draft)
    up_btn.configure(command=upload)
    word_btn.configure(command=lambda: save("docx"))
    ppt_btn.configure(command=lambda: save("pptx"))
    root.mainloop()


if __name__ == "__main__":
    try:
        import tkinter  # noqa: F401
    except ImportError:
        _pause_and_exit("This Python has no tkinter (the window toolkit).\n"
                        "Windows/Mac: reinstall Python from python.org (tick 'tcl/tk').  Ubuntu/Debian: sudo apt install python3-tk")
    try:
        run_gui()
    except Exception as e:
        _pause_and_exit("The app could not start: %s: %s" % (type(e).__name__, e))
