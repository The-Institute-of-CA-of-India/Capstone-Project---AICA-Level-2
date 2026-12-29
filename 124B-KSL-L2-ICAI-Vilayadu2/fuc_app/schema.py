"""Data model: every field the client / firm must supply (requirement IDs in comments).

A field is (key, label, type, choices, required)
  type     : text | long | date | num | bool | choice | file
  required : True | False | "<bool key in same section>" (conditional) | "!<key>" (required when key is False)
"""
import copy

HEAD_ADMIN = "Programme management fee / admin"
HEADS = [
    "Material - Props", "Material - Program Design", "Material - Events",
    "Travel and conveyance", "Resource cost", "Printing & Stationery",
    "Communication cost", "Monitoring cost", HEAD_ADMIN,
]
# Statement B layout: (roman, label, [head keys])
STATEMENT_B_LAYOUT = [
    ("i", "Material expenditure (nature of spend for every material expenditure)",
     ["Material - Props", "Material - Program Design", "Material - Events"]),
    ("ii", "Travel and conveyance", ["Travel and conveyance"]),
    ("iii", "Resource cost", ["Resource cost"]),
    ("iv", "Printing & Stationery", ["Printing & Stationery"]),
    ("v", "Communication cost", ["Communication cost"]),
    ("vi", "Monitoring cost", ["Monitoring cost"]),
]
DOC_TYPES = ["Invoice", "Bill", "Cash Memo", "Payment Voucher", "Mail Confirmation", "HR Cost Policy"]
REVIEW_DOC_TYPES = {"Cash Memo", "Payment Voucher"}
CONSTITUTIONS = ["Trust", "Society", "Section 8 company"]
SIGNATORY_HINT = {"Trust": "Trustee", "Society": "Secretary", "Section 8 company": "Director"}

ENTITY = [
    ("name", "Entity legal name (E1)", "text", None, True),
    ("constitution", "Constitution (E2)", "choice", CONSTITUTIONS, True),
    ("pan", "PAN (E3)", "text", None, True),
    ("reg_no", "Registration number (E3)", "text", None, True),
    ("reg_date", "Registration date (E3)", "date", None, True),
    ("csr1_no", "CSR-1 registration number (E4) e.g. CSR00012345", "text", None, True),
    ("csr1_date", "CSR-1 registration date (E4)", "date", None, True),
    ("reg_12a", "12A number / date (E5)", "text", None, False),
    ("reg_80g", "80G number / date (E5)", "text", None, False),
    ("fcra", "FCRA status / number (E5)", "text", None, False),
    ("reg_office", "Registered office address with PIN (E6)", "long", None, True),
    ("project_office", "Project office address with PIN (E6) - if different", "long", None, False),
    ("governing_body", "Governing body: names and designations (E7)", "long", None, True),
    ("signatory_name", "Authorised signatory name (E7)", "text", None, True),
    ("signatory_designation", "Authorised signatory designation (E7)", "text", None, True),
    ("signatory_authority", "Authority letter / resolution reference (E7)", "file", None, False),
    ("accounting_basis", "Accounting basis (E8)", "choice", ["Mercantile", "Cash"], True),
    ("software", "Accounting software (E8)", "text", None, True),
    ("books_form", "Books maintained", "choice", ["both physically and in computerized system", "in computerized system", "physically"], True),
    ("audited", "Are the entity's accounts audited? (E9)", "bool", None, False),
    ("auditor", "Auditor name (E9)", "text", None, "audited"),
    ("audit_report_date", "Audit report date (E9)", "date", None, "audited"),
    ("audit_opinion", "Audit opinion type (E9)", "choice", ["Unmodified", "Qualified", "Adverse", "Disclaimer"], "audited"),
]

DONOR = [
    ("company_name", "Company whose CSR is discharged (D1)", "text", None, True),
    ("company_short", "Company short name, e.g. LSC (D1)", "text", None, False),
    ("company_cin", "Company CIN (D1)", "text", None, True),
    ("company_addr", "Company registered address (D1)", "long", None, True),
    ("foundation_used", "Funds routed through a Foundation? (D2)", "bool", None, False),
    ("foundation_name", "Foundation name (D2)", "text", None, "foundation_used"),
    ("foundation_cin", "Foundation CIN (D2)", "text", None, "foundation_used"),
    ("foundation_addr", "Foundation office address (D2)", "long", None, "foundation_used"),
    ("foundation_description", "Foundation description for MRL / report (optional)", "long", None, False),
    ("contact", "Donor contact person and designation (D3)", "text", None, False),
    ("mou_date", "MoU / grant agreement date (D4)", "date", None, True),
    ("mou_term", "MoU term (D4)", "text", None, True),
    ("mou_file", "MoU copy incl. amendments (D4)", "file", None, False),
    ("fee_mode", "Programme fee: how determined (D5)", "choice", ["Fixed amount per agreement", "Rate x base x months/12"], True),
    ("fee_amount", "Fee amount if fixed (D5)", "num", None, False),
    ("fee_rate", "Fee rate % (D5)", "num", None, False),
    ("fee_base", "Fee base amount (annual) (D5)", "num", None, False),
    ("fee_months", "Months charged (D5)", "num", None, False),
    ("fee_text", "Fee description as per agreement (D5)", "long", None, True),
    ("end_use", "Donor end-use conditions, reporting format and dates (D6)", "long", None, True),
    ("donor_fy", "Donor financial year (D7)", "text", None, True),
    ("action_plan", "Approved Annual Action Plan reference (D7)", "text", None, True),
    ("ongoing", "Ongoing project? (D7)", "bool", None, False),
]

PROJECT = [
    ("title", "Project title as in MoU (P1)", "text", None, True),
    ("start", "Project start date (P2)", "date", None, True),
    ("end", "Project end date (P2)", "date", None, True),
    ("period_start", "Reporting period start (P3)", "date", None, True),
    ("period_end", "Reporting period end (P3)", "date", None, True),
    ("location", "Location - state, district (P4)", "text", None, True),
    ("beneficiaries", "Beneficiary description and count (P4)", "text", None, False),
    ("sch7_item", "Schedule VII item number (P5)", "text", None, True),
    ("sch7_desc", "Schedule VII item description (P5)", "long", None, True),
    ("budget_total", "Sanctioned budget outlay - total (P6)", "num", None, True),
    ("corpus", "Money given as corpus? (P9)", "bool", None, False),
    ("corpus_status", "If corpus: spent or idle (P9)", "text", None, "corpus"),
]

FUNDS = [
    ("received_prior", "Money received in earlier years (for 4c)", "num", None, False),
    ("adv_received_prior", "Advance received for prior / later year (R3, item 4d)", "num", None, False),
    ("adv_paid_prior", "Advance paid for prior year (R3, item 6b)", "num", None, False),
    ("interest_earned", "Interest earned on project funds (R4)", "num", None, False),
    ("interest_treatment", "Treatment of interest (R4)", "text", None, False),
    ("bank_name", "Project bank name (R5)", "text", None, True),
    ("bank_last4", "Account number - last four digits (R5)", "text", None, True),
    ("bank_ifsc", "IFSC (R5)", "text", None, True),
    ("bank_separate", "Separate project bank account? (R5)", "bool", None, False),
    ("refunds", "Refunds / excess returned to donor in period (R6)", "num", None, False),
    ("spend_basis", "Spend basis for Statement B (V10)", "choice",
     ["Incurred (mercantile - all non-excluded lines)", "Paid only (pending lines are commitments)"], True),
    ("bank_credits_total", "Total project credits per bank statement (for reconciliation)", "num", None, False),
    ("total_admin_annual", "Total office administration for the year - Annexure 3 (V18)", "num", None, True),
    ("admin_months", "Months in period charged to project (V18)", "num", None, True),
    ("admin_reco_note", "Explanation of admin reconciliation difference (if any)", "long", None, False),
]

MGMT = [
    ("unspent_option", "Treatment of unspent / excess amount (U2)", "choice",
     ["Excess set off against funds of next financial year", "Unspent carried forward to next financial year",
      "Unspent returned to donor"], True),
    ("unspent_reason", "Reason for the balance and plan to settle it (U2)", "long", None, True),
    ("next_fy_status", "Extension / new MoU for next year - status and date (U3)", "text", None, True),
    ("confirmed_closing", "Closing balance figure confirmed by client (U1) - excess as negative", "num", None, False),
    ("nonresident", "Payments to non-residents? (V16)", "bool", None, False),
    ("nonresident_details", "Details of non-resident payments (V16)", "long", None, "nonresident"),
    ("related_party", "Related-party payments? (V16)", "bool", None, False),
    ("related_details", "Details of related-party payments (V16)", "long", None, "related_party"),
    ("tds_exception", "Any TDS default (not deducted / short / not deposited)? (V15)", "bool", None, False),
    ("tds_details", "TDS default details (V15)", "long", None, "tds_exception"),
    ("cash_exception", "Payments above cash limits other than by banking channel? (V17)", "bool", None, False),
    ("cash_details", "Cash-limit exception details (V17)", "long", None, "cash_exception"),
    ("ineligible", "Expenditure not eligible as CSR? (U5)", "bool", None, False),
    ("ineligible_details", "Ineligible expenditure details; exclude those lines in Vouching (U5)", "long", None, "ineligible"),
]

ENGAGEMENT = [
    ("el_date", "Engagement letter date (F1)", "date", None, True),
    ("el_fee", "Engagement fee (F1)", "text", None, False),
    ("firm_name", "Firm name (F2)", "text", None, True),
    ("firm_frn", "Firm registration number FRN (F2)", "text", None, True),
    ("firm_addr", "Firm address with PIN (F2)", "long", None, True),
    ("partner_name", "Signing partner name (F2)", "text", None, True),
    ("partner_mno", "Partner membership number (F2)", "text", None, True),
    ("firm_logo", "Firm logo image for letterhead (optional)", "file", None, False),
    ("udin", "UDIN (F3) - enter before signing", "text", None, False),
    ("mrl_date", "MRL date (not later than report date)", "date", None, True),
    ("report_date", "Report date / date of signing (F4)", "date", None, True),
    ("place", "Place of signing (F4)", "text", None, True),
    ("ind_independence", "Independence confirmed (F5)", "bool", None, False),
    ("ind_acceptance", "Engagement acceptance procedures done (F5)", "bool", None, False),
    ("ind_ethics", "Code of Ethics compliance confirmed (F5)", "bool", None, False),
    ("ind_sqc", "SQC 1 / quality control applied (F5)", "bool", None, False),
    ("prepared_by", "Prepared by (maker)", "text", None, False),
    ("reviewed_by", "Reviewed by (checker) - must differ from maker", "text", None, False),
]

SECTIONS = {  # key -> (tab title, field list)
    "entity": ("Entity", ENTITY), "donor": ("Donor & agreement", DONOR),
    "project": ("Project", PROJECT), "funds": ("Bank, funds & admin", FUNDS),
    "mgmt": ("Management decisions", MGMT), "engagement": ("Firm & engagement", ENGAGEMENT),
}

# ----- tables -----------------------------------------------------------------
# (key, label, width, type, choices)
BUDGET_COLS = [
    ("code", "Code", 60, "text", None), ("category", "Category", 110, "text", None),
    ("name", "Budget item", 150, "text", None), ("budget", "Total budget", 90, "num", None),
    ("q1", "Q1 actual", 80, "num", None), ("q2", "Q2 actual", 80, "num", None),
    ("q3", "Q3 actual", 80, "num", None), ("q4", "Q4 actual", 80, "num", None),
    ("head", "Statement B head (P8)", 170, "choice", HEADS),
    ("remark", "Reviewer remark", 150, "text", None), ("reply", "Client reply", 150, "text", None),
]
RECEIPT_COLS = [
    ("date", "Date of receipt in bank", 110, "date", None), ("amount", "Amount", 90, "num", None),
    ("bank", "Bank", 110, "text", None), ("utr", "UTR / reference", 140, "text", None),
    ("tranche", "Tranche", 80, "text", None), ("verified", "Verified to bank stmt", 110, "bool", None),
]
OPENING_COLS = [("donor", "Donor", 200, "text", None), ("date", "Date of receipt", 110, "date", None),
                ("amount", "Amount", 100, "num", None)]
PHASING_COLS = [("fy", "Financial year e.g. 2025-26", 160, "text", None), ("amount", "Budget for year", 120, "num", None)]
COMMIT_COLS = [("party", "Party", 160, "text", None), ("description", "Description", 220, "text", None),
               ("amount", "Amount", 90, "num", None),
               ("kind", "Type", 100, "choice", ["Commitment", "Advance paid", "Advance received"])]
VOUCH_COLS = [
    ("code", "Code", 50, "text", None), ("party", "Party name", 160, "text", None),
    ("gstin", "GSTIN", 110, "text", None), ("pan", "PAN", 90, "text", None),
    ("date", "Invoice date", 90, "date", None), ("inv_no", "Invoice no.", 90, "text", None),
    ("taxable", "Taxable value", 85, "num", None), ("cgst", "CGST", 60, "num", None),
    ("sgst", "SGST", 60, "num", None), ("igst", "IGST", 60, "num", None),
    ("nature", "Nature of expense", 130, "text", None), ("desc", "Description", 170, "text", None),
    ("doctype", "Document type", 110, "choice", DOC_TYPES),
    ("paid_amt", "Paid amount", 80, "num", None), ("paid_date", "Paid date", 90, "date", None),
    ("paid_acc", "Paid account", 90, "text", None), ("paid_by", "Paid by (mode)", 90, "text", None),
    ("remarks", "Remarks", 130, "text", None), ("doc_path", "Scanned document", 140, "file", None),
    ("alloc_pct", "Allocation %", 70, "num", None), ("alloc_basis", "Allocation basis", 120, "text", None),
    ("tds_amt", "TDS amount", 70, "num", None), ("tds_challan", "TDS challan", 100, "text", None),
    ("excluded", "Exclude from spend", 80, "bool", None), ("excl_reason", "Exclusion reason", 120, "text", None),
    ("dup_cleared", "Duplicate cleared", 80, "bool", None),
]
QUERY_COLS = [
    ("ref", "Line / code", 90, "text", None), ("query", "Query", 260, "text", None),
    ("raised_by", "Raised by", 90, "text", None), ("raised_on", "Raised on", 90, "date", None),
    ("reply", "Client reply", 260, "text", None),
    ("status", "Status", 80, "choice", ["Open", "Replied", "Closed"]),
]
TABLES = {  # project key -> columns
    "budget": BUDGET_COLS, "receipts": RECEIPT_COLS, "opening": OPENING_COLS, "phasing": PHASING_COLS,
    "commitments": COMMIT_COLS, "vouching": VOUCH_COLS, "queries": QUERY_COLS,
}

# Import targets: key -> list of header synonyms (lower case, matched as substring on cleaned header)
SYNONYMS = {
    "vouching": {
        "code": ["code"], "party": ["party name", "party", "vendor", "supplier"],
        "gstin": ["gstin"], "pan": ["pan"],
        "date": ["invoice date", "inv date", "bill date", "date"],
        "inv_no": ["invoice number", "invoice no", "inv no", "bill no"],
        "taxable": ["taxable value", "taxable", "base amount", "basic"],
        "cgst": ["cgst"], "sgst": ["sgst"], "igst": ["igst"],
        "nature": ["nature of expense", "nature"], "desc": ["description", "particulars"],
        "doctype": ["type of invoice", "type of document", "document type", "doc type"],
        "paid_amt": ["paid amount", "paid amt"], "paid_date": ["paid date"],
        "paid_acc": ["paid ac", "paid account"], "paid_by": ["paid by"],
        "remarks": ["remarks", "remark"],
    },
    "receipts": {
        "date": ["date of receipt", "date"], "amount": ["amount of receipt", "amount", "credit"],
        "bank": ["bank"], "utr": ["utr", "reference", "ref"], "tranche": ["tranche"],
    },
    "budget": {
        "code": ["sr. no", "sr no", "code"], "name": ["budget item", "item", "particulars"],
        "budget": ["total budget", "budget"], "q1": ["q1"], "q2": ["q2"], "q3": ["q3"], "q4": ["q4"],
    },
}

FIELD_LABELS = {k: {f[0]: f[1] for f in fl} for k, (_, fl) in SECTIONS.items()}


def blank_project():
    p = {
        "version": 1,
        "meta": {"issue_no": 0, "locked_of": []},
        "entity": {}, "donor": {}, "project": {}, "funds": {}, "mgmt": {}, "engagement": {},
        "budget": [], "receipts": [], "opening": [], "phasing": [], "commitments": [],
        "vouching": [], "queries": [], "audit": [], "issues": [],
    }
    for sec, (_, fields) in SECTIONS.items():
        for key, _l, typ, choices, _r in fields:
            p[sec][key] = False if typ == "bool" else ""
    p["entity"]["accounting_basis"] = "Mercantile"
    p["entity"]["books_form"] = "both physically and in computerized system"
    p["donor"]["fee_mode"] = "Fixed amount per agreement"
    p["funds"]["spend_basis"] = "Incurred (mercantile - all non-excluded lines)"
    p["mgmt"]["unspent_option"] = SECTIONS["mgmt"][1][0][3][0]
    return p


def ensure_shape(p):
    """Fill any missing keys in a loaded project (forward compatibility)."""
    base = blank_project()
    for k, v in base.items():
        if k not in p:
            p[k] = copy.deepcopy(v)
        elif isinstance(v, dict):
            for kk, vv in v.items():
                p[k].setdefault(kk, vv)
    return p
