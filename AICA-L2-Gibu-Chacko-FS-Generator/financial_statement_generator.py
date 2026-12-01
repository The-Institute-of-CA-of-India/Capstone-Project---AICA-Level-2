#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
financial_statement_generator.py
================================
Converts raw accounting data (general ledger / journal, or trial balance) into a
formula-driven Excel financial-statements workbook for a trading business in Oman.

Runs locally and offline.  Output is written with openpyxl; every derived figure in the
workbook is an Excel formula that traces  source data -> mapped trial balance -> notes ->
primary statements.  Source files are only ever opened for reading.

Usage
-----
  GUI (Windows):      python financial_statement_generator.py
  Command line:       python financial_statement_generator.py --help

This program prepares DRAFT statements and does not assert IFRS compliance.  Every statement of
compliance, accounting-policy choice, tax position and judgement is left as a preparer input.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import shutil
import sys
import tempfile
import time
import traceback
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import openpyxl
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as CL
from openpyxl.utils.datetime import from_excel
from openpyxl.worksheet.datavalidation import DataValidation

__version__ = "1.5.0"
D0 = Decimal("0")
TOL = Decimal("0.0005")
FORMULA_FLAG_LIMIT = 5000      # above this many source lines, O(n^2) flag formulas become static values


class InputError(Exception):
    """Raised for problems in the user's input; the message names file, worksheet, row/account."""


# ----------------------------------------------------------------------------------------------
# 1. REGISTERS  (captions, legal forms, standards, narrative rules, mapping rules)
# ----------------------------------------------------------------------------------------------
# Caption register: code, label, section, normal side, note key, cash-flow class.
# Sections: NCA, CA, EQ, NCL, CL (statement of financial position) and PL (profit or loss).
CAPTIONS: List[Tuple[str, str, str, str, str, str]] = [
    ("PPE_COST", "Property and equipment - cost", "NCA", "Dr", "PPE", "Investing - property and equipment"),
    ("PPE_AD", "Property and equipment - accumulated depreciation and impairment", "NCA", "Cr", "PPE", "Non-cash - covered by depreciation add-back"),
    ("ROU_ASSET", "Right-of-use assets", "NCA", "Dr", "LEASE", "Financing - leases (net)"),
    ("INV", "Inventories - merchandise at cost", "CA", "Dr", "INV", "Operating - working capital"),
    ("INV_ALLOW", "Inventories - write-down allowance", "CA", "Cr", "INV", "Operating - working capital"),
    ("TRADE_REC", "Trade receivables", "CA", "Dr", "REC", "Operating - working capital"),
    ("ECL_ALLOW", "Allowance for expected credit losses", "CA", "Cr", "REC", "Operating - working capital"),
    ("OTH_REC", "Other receivables and deposits", "CA", "Dr", "REC", "Operating - working capital"),
    ("VAT_REC", "VAT receivable", "CA", "Dr", "REC", "Operating - working capital"),
    ("PREPAY", "Prepayments", "CA", "Dr", "PREP", "Operating - working capital"),
    ("RP_REC", "Due from related parties", "CA", "Dr", "RP", "Operating - working capital"),
    ("TAX_REC", "Income tax receivable", "CA", "Dr", "TAX", "Operating - income tax paid"),
    ("CASH_BANK", "Cash at bank", "CA", "Dr", "CASH", "Cash and cash equivalents"),
    ("CASH_HAND", "Cash on hand", "CA", "Dr", "CASH", "Cash and cash equivalents"),
    ("EQ_CAPITAL", "Capital (owner's capital / share capital)", "EQ", "Cr", "EQUITY", "Financing - owner contributions"),
    ("EQ_DRAW", "Drawings / dividends", "EQ", "Dr", "EQUITY", "Financing - drawings / dividends"),
    ("EQ_RES_LEGAL", "Legal / statutory reserve", "EQ", "Cr", "EQUITY", "Financing - other equity movements"),
    ("EQ_RES_OTHER", "Other reserves", "EQ", "Cr", "EQUITY", "Financing - other equity movements"),
    ("EQ_OCI", "Other comprehensive income reserve", "EQ", "Cr", "EQUITY", "Non-cash - other comprehensive income"),
    ("EQ_RE", "Retained earnings / accumulated results", "EQ", "Cr", "EQUITY", "Financing - other equity movements"),
    ("EMP_BEN", "Employee end-of-service benefits", "NCL", "Cr", "EMP", "Operating - working capital"),
    ("LEASE_NC", "Lease liabilities - non-current", "NCL", "Cr", "LEASE", "Financing - leases (net)"),
    ("BORR_NC", "Borrowings - non-current", "NCL", "Cr", "BORR", "Financing - borrowings (net)"),
    ("DEF_TAX", "Deferred tax liability", "NCL", "Cr", "TAX", "Operating - income tax paid"),
    ("TRADE_PAY", "Trade payables", "CL", "Cr", "PAY", "Operating - working capital"),
    ("ACCRUALS", "Accruals", "CL", "Cr", "PAY", "Operating - working capital"),
    ("OTH_PAY", "Other payables", "CL", "Cr", "PAY", "Operating - working capital"),
    ("VAT_PAY", "VAT payable", "CL", "Cr", "PAY", "Operating - working capital"),
    ("RP_PAY", "Due to related parties", "CL", "Cr", "RP", "Operating - working capital"),
    ("LEASE_C", "Lease liabilities - current", "CL", "Cr", "LEASE", "Financing - leases (net)"),
    ("BORR_C", "Borrowings - current", "CL", "Cr", "BORR", "Financing - borrowings (net)"),
    ("PROV", "Provisions", "CL", "Cr", "PROV", "Operating - working capital"),
    ("TAX_PAY", "Income tax payable", "CL", "Cr", "TAX", "Operating - income tax paid"),
    ("REV", "Revenue", "PL", "Cr", "REV", "Profit or loss"),
    ("COGS", "Cost of goods sold", "PL", "Dr", "COS", "Profit or loss"),
    ("PURCH", "Purchases of goods for resale (periodic system)", "PL", "Dr", "COS", "Profit or loss"),
    ("INV_CHG", "Change in inventories (periodic system)", "PL", "Dr", "COS", "Profit or loss"),
    ("OTH_INC", "Other income", "PL", "Cr", "OTHINC", "Profit or loss"),
    ("OPEX_STAFF", "Staff costs", "PL", "Dr", "OPEX", "Profit or loss"),
    ("OPEX_RENT", "Rent", "PL", "Dr", "OPEX", "Profit or loss"),
    ("OPEX_INSUR", "Insurance", "PL", "Dr", "OPEX", "Profit or loss"),
    ("OPEX_BANK", "Bank charges", "PL", "Dr", "OPEX", "Profit or loss"),
    ("OPEX_DEPR", "Depreciation", "PL", "Dr", "OPEX", "Profit or loss - non-cash add-back"),
    ("OPEX_UTIL", "Utilities and communications", "PL", "Dr", "OPEX", "Profit or loss"),
    ("OPEX_PROF", "Professional fees", "PL", "Dr", "OPEX", "Profit or loss"),
    ("OPEX_OTHER", "Other operating expenses", "PL", "Dr", "OPEX", "Profit or loss"),
    ("ECL_EXP", "Impairment loss on trade receivables (IFRS 9)", "PL", "Dr", "REC", "Profit or loss"),
    ("FIN_INC", "Finance income", "PL", "Cr", "FIN", "Profit or loss"),
    ("FIN_COST", "Finance costs", "PL", "Dr", "FIN", "Profit or loss"),
    ("TAX_CUR", "Income tax expense - current", "PL", "Dr", "TAX", "Profit or loss - tax"),
    ("TAX_DEF", "Income tax expense - deferred", "PL", "Dr", "TAX", "Profit or loss - tax"),
]
CAP: Dict[str, dict] = {c[0]: dict(code=c[0], label=c[1], sect=c[2], side=c[3], note=c[4], cf=c[5], idx=i)
                        for i, c in enumerate(CAPTIONS)}
BS_SECTS = ("NCA", "CA", "EQ", "NCL", "CL")
PL_CAPS = [c for c, v in CAP.items() if v["sect"] == "PL"]
PL_NOTAX = [c for c in PL_CAPS if c not in ("TAX_CUR", "TAX_DEF")]
EQ_CAPS = [c for c, v in CAP.items() if v["sect"] == "EQ"]
CASH_CAPS = ["CASH_BANK", "CASH_HAND"]
OPEX_CAPS = [c for c in PL_CAPS if CAP[c]["note"] == "OPEX"]
COS_CAPS = ["COGS", "PURCH", "INV_CHG"]


def kind_of(cap: str) -> str:
    return "PL" if CAP[cap]["sect"] == "PL" else "BS"


LEGAL_FORMS: "OrderedDict[str, dict]" = OrderedDict([
    ("Sole proprietorship / establishment", dict(multi=False, total="Owner's equity", cap="Owner's capital", draw="Drawings",
                                                  re="Owner's current account", soce="Statement of changes in owner's equity",
                                                  company=False)),
    ("Partnership", dict(multi=False, total="Partners' equity", cap="Partners' capital", draw="Partners' drawings",
                         re="Partners' current accounts", soce="Statement of changes in partners' equity", company=False)),
    ("Limited liability company (LLC)", dict(multi=True, total="Shareholders' equity", cap="Share capital", draw="Dividends",
                                              re="Retained earnings", soce="Statement of changes in equity", company=True)),
    ("Closed joint stock company (SAOC)", dict(multi=True, total="Shareholders' equity", cap="Share capital", draw="Dividends",
                                                re="Retained earnings", soce="Statement of changes in equity", company=True)),
    ("Public joint stock company (SAOG)", dict(multi=True, total="Shareholders' equity", cap="Share capital", draw="Dividends",
                                                re="Retained earnings", soce="Statement of changes in equity", company=True)),
    ("Branch of a foreign company", dict(multi=False, total="Head office equity", cap="Assigned capital", draw="Remittances to head office",
                                          re="Head office current account", soce="Statement of changes in head office equity",
                                          company=False)),
])
FRAMEWORKS = ["IFRS Accounting Standards - annual financial statements",
              "IAS 34 Interim Financial Reporting - interim financial statements",
              "Management accounts - no IFRS compliance asserted"]

# Standards register: configurable per reporting period.  'verified' = checked against ifrs.org in the
# session that produced this program; everything else must be verified by the preparer.  A preparer
# can override the whole table with --standards-file (JSON list of the same fields).
STANDARDS_REGISTER_DATE = "2026-11-25"
STANDARDS_REGISTER: List[dict] = [
    dict(id="IAS21-LE", name="Amendments to IAS 21 - Lack of Exchangeability", effective="2025-01-01", verified=False,
         relevance="Applies when a currency is not exchangeable into another; unlikely for an OMR-only trading entity."),
    dict(id="IFRS9-7-CM", name="Amendments to IFRS 9 and IFRS 7 - Classification and Measurement of Financial Instruments",
         effective="2026-01-01", verified=True,
         relevance="Clarifies derecognition of financial liabilities settled by electronic transfer and classification features."),
    dict(id="IFRS9-7-NDE", name="Amendments to IFRS 9 and IFRS 7 - Contracts Referencing Nature-dependent Electricity",
         effective="2026-01-01", verified=False,
         relevance="Relevant only to contracts referencing nature-dependent electricity."),
    dict(id="AI-V11", name="Annual Improvements to IFRS Accounting Standards - Volume 11", effective="2026-01-01", verified=True,
         relevance="Minor amendments to several standards; assess each against the entity's transactions."),
    dict(id="IFRS18", name="IFRS 18 Presentation and Disclosure in Financial Statements (replaces IAS 1)", effective="2027-01-01",
         verified=True, relevance="New statement of profit or loss categories, management-defined performance measures and "
                                  "aggregation rules; will change the primary statements. Early application permitted."),
    dict(id="IFRS19", name="IFRS 19 Subsidiaries without Public Accountability: Disclosures", effective="2027-01-01", verified=True,
         relevance="Reduced-disclosure option for eligible subsidiaries only."),
]

# Narrative classification rules for journals that carry NO account column.  Each rule gives the
# account suggested for the debit line and for the credit line of a matching narrative.  These are
# SUGGESTIONS; they are shown in the Journal sheet (blue input cells) and must be approved.
NARRATIVE_RULES: List[dict] = [
    dict(id="N01", rx=r"personal capital|capital (contribution|introduced|injection)|owner deposited", dr="Bank", cr="Owner capital"),
    dict(id="N02", rx=r"purchased (office )?(equipment|furniture|computer|vehicle|machinery)", dr="Office equipment", cr="Bank"),
    dict(id="N03", rx=r"insurance premium.*(advance|prepaid)|prepaid insurance", dr="Prepaid insurance", cr="Bank"),
    dict(id="N04", rx=r"purchased goods for resale on credit|purchase of goods.*on credit|credit purchase", dr="Inventory", cr="Trade payables"),
    dict(id="N05", rx=r"cash sales", dr="Cash on hand", cr="Sales revenue"),
    dict(id="N06", rx=r"issued goods from stock|cost of goods sold|cost of sales", dr="Cost of goods sold", cr="Inventory"),
    dict(id="N07", rx=r"credit sale", dr="Trade receivables", cr="Sales revenue"),
    dict(id="N08", rx=r"deposited cash from the (shop )?till|cash deposited (in|into) (the )?bank", dr="Bank", cr="Cash on hand"),
    dict(id="N09", rx=r"received (bank transfer|payment|cheque).*(from|part payment)", dr="Bank", cr="Trade receivables"),
    dict(id="N10", rx=r"paid .*(wholesale|supplier).*(bill|invoice)|payment to supplier", dr="Trade payables", cr="Bank"),
    dict(id="N11", rx=r"shop rent|monthly rent|rent paid|paid .*rent", dr="Shop rent", cr="Bank"),
    dict(id="N12", rx=r"wages|salary|salaries|payroll", dr="Wages", cr="Bank"),
    dict(id="N13", rx=r"owner took cash|owner.?s? drawings|personal use", dr="Owner drawings", cr="Cash on hand"),
    dict(id="N14", rx=r"bank service charge|bank charge|bank fee", dr="Bank charges", cr="Bank"),
    dict(id="N15", rx=r"insurance allocation|insurance expense|release of prepaid insurance", dr="Insurance expense", cr="Prepaid insurance"),
    dict(id="N16", rx=r"depreciation", dr="Depreciation expense", cr="Accumulated depreciation"),
    dict(id="N17", rx=r"electricity|water bill|telephone|internet|utilit", dr="Utilities", cr="Bank"),
]

# Account-name -> caption suggestions.  Order matters; an account that matches rules with DIFFERENT
# captions is flagged Ambiguous.  Lookaheads keep the rules mutually exclusive for normal names.
MAPPING_RULES: List[Tuple[str, str, str]] = [
    ("M01", r"^(?!.*(charge|fee|interest|loan|overdraft|guarantee|commission)).*\b(bank|cash at bank|current account)\b", "CASH_BANK"),
    ("M02", r"cash on hand|petty cash|cash in hand|cash float|\btill\b", "CASH_HAND"),
    ("M03", r"bank (charge|fee|service|commission)", "OPEX_BANK"),
    ("M04", r"(provision|allowance) for (doubtful|bad|credit|ecl|impairment)|doubtful debt(s)? (provision|allowance)|\becl\b allowance", "ECL_ALLOW"),
    ("M05", r"bad debt|impairment loss|credit loss expense|ecl expense", "ECL_EXP"),
    ("M06", r"^(?!.*(vat|related|other|staff|employee|tax)).*(receivable|debtor)", "TRADE_REC"),
    ("M07", r"vat (receivable|input|recoverable)|input vat", "VAT_REC"),
    ("M08", r"^(?!.*(cost of|purchase|expense|write)).*\b(inventory|inventories|stock|merchandise|goods for resale)\b", "INV"),
    ("M09", r"^purchases?\b|purchases of goods", "PURCH"),
    ("M10", r"cost of (goods )?sold|cost of sales|\bcogs\b", "COGS"),
    ("M11", r"prepaid|prepayment|advances? to suppliers?", "PREPAY"),
    ("M12", r"accumulated (depreciation|amortisation|amortization)|provision for depreciation", "PPE_AD"),
    ("M13", r"^(?!.*(accumulated|provision for)).*(depreciation|amortisation expense|amortization expense)", "OPEX_DEPR"),
    ("M14", r"^(?!.*(accumulated|depreciation|expense|rent|insurance|repair|maintenance|prepaid)).*(equipment|furniture|fixtures?|vehicles?|machinery|computers?|building|leasehold|property and equipment|plant|fixed assets?)", "PPE_COST"),
    ("M15", r"vat (payable|output)|output vat", "VAT_PAY"),
    ("M16", r"^(?!.*(vat|related|tax|salar|wage|interest)).*(payable|creditor)", "TRADE_PAY"),
    ("M17", r"accrued|accrual", "ACCRUALS"),
    ("M18", r"end[- ]of[- ]service|gratuity|eosb|employee benefit", "EMP_BEN"),
    ("M19", r"right[- ]of[- ]use", "ROU_ASSET"),
    ("M20", r"deferred tax", "DEF_TAX"),
    ("M21", r"(income )?tax (payable|liability)|provision for (income )?tax", "TAX_PAY"),
    ("M22", r"(income )?tax (expense|charge)", "TAX_CUR"),
    ("M23", r"due (to|from) related|related part", "RP_PAY"),
    ("M24", r"^(?!.*(working|expenditure|gain|drawing)).*\bcapital\b", "EQ_CAPITAL"),
    ("M25", r"drawing|withdrawal|dividend", "EQ_DRAW"),
    ("M26", r"legal reserve|statutory reserve", "EQ_RES_LEGAL"),
    ("M27", r"revaluation reserve|other comprehensive|\boci\b", "EQ_OCI"),
    ("M28", r"^(?!.*(legal|statutory|revaluation)).*\breserves?\b", "EQ_RES_OTHER"),
    ("M29", r"retained (earnings|profit)|accumulated (profit|loss)|profit and loss (account|appropriation)", "EQ_RE"),
    ("M30", r"^(?!.*(cost of|other|interest|finance)).*(\bsales\b|\brevenue\b|turnover)", "REV"),
    ("M31", r"interest income|finance income", "FIN_INC"),
    ("M32", r"interest expense|finance cost|loan interest", "FIN_COST"),
    ("M33", r"other income|miscellaneous income|sundry income|gain on", "OTH_INC"),
    ("M34", r"^(?!.*(prepaid|payable|accrued|advance)).*\brent\b", "OPEX_RENT"),
    ("M35", r"wage|salar|payroll|\bstaff\b|bonus|overtime", "OPEX_STAFF"),
    ("M36", r"^(?!.*(prepaid|payable|accrued)).*insurance", "OPEX_INSUR"),
    ("M37", r"electricity|\bwater\b|telephone|internet|utilit|communication", "OPEX_UTIL"),
    ("M38", r"audit|legal fee|professional|consult", "OPEX_PROF"),
    ("M39", r"repair|maintenance|marketing|advertis|transport|travel|stationery|licen[cs]e|office expense|general expense|sundry expense|miscellaneous expense", "OPEX_OTHER"),
]
AMBIGUOUS_RX: List[Tuple[str, str, str]] = [
    ("A01", r"^\s*cash\s*$", "Cash: bank (CASH_BANK) or on hand (CASH_HAND)?"),
    ("A02", r"loan|borrowing|overdraft|term finance", "Borrowings: current (BORR_C) or non-current (BORR_NC) split required"),
    ("A03", r"lease liabilit", "Lease liabilities: current (LEASE_C) or non-current (LEASE_NC) split required"),
    ("A04", r"^\s*(equity|owner'?s? (equity|account)|current account)\s*$", "Equity: capital, drawings or retained earnings?"),
]
CODE_RANGE_HINT = {"1": "BS_A", "2": "BS_L", "3": "BS_E", "4": "PL_R", "5": "PL_X", "6": "PL_X", "7": "PL_X", "8": "PL_X", "9": "PL_X"}

# ----------------------------------------------------------------------------------------------
# 2. STYLE
# ----------------------------------------------------------------------------------------------
NUM_FMT = '#,##0.000_);(#,##0.000);"-"_)'
DATE_FMT = "dd-mmm-yyyy"
FONT = "Arial"
NAVY, TEAL, LGREY, YELLOW, ORANGE, GREEN, REDF = "1F3864", "DDEBF7", "F2F2F2", "FFF2CC", "FCE4D6", "E2EFDA", "F8CBAD"
F_BASE = Font(name=FONT, size=10)
F_BOLD = Font(name=FONT, size=10, bold=True)
F_TITLE = Font(name=FONT, size=14, bold=True, color=NAVY)
F_SUB = Font(name=FONT, size=10, color="595959")
F_HDR = Font(name=FONT, size=10, bold=True, color="FFFFFF")
F_INPUT = Font(name=FONT, size=10, color="0000FF")
F_LINK = Font(name=FONT, size=10, color="006100")
F_NOTE = Font(name=FONT, size=9, italic=True, color="7F7F7F")
F_FLAG = Font(name=FONT, size=9, italic=True, color="C00000")
FILL_HDR = PatternFill("solid", fgColor=NAVY)
FILL_SEC = PatternFill("solid", fgColor=TEAL)
FILL_IN = PatternFill("solid", fgColor=YELLOW)
FILL_GREY = PatternFill("solid", fgColor=LGREY)
FILL_WARN = PatternFill("solid", fgColor=ORANGE)
FILL_PASS = PatternFill("solid", fgColor=GREEN)
FILL_FAIL = PatternFill("solid", fgColor=REDF)
THIN = Side(style="thin", color="808080")
B_TOP = Border(top=THIN)
B_TOT = Border(top=THIN, bottom=Side(style="double", color="808080"))
WRAP = Alignment(wrap_text=True, vertical="top")
RIGHT = Alignment(horizontal="right")
NP = "Not provided"      # information missing - never a zero
SHEETS = ["Position", "Performance", "Equity", "Cash flows", "Policies", "Notes", "Tax working", "Trial balance", "Journal",
          "Source TB", "Mapping", "Inputs", "Registers", "Coverage", "Exceptions", "Checks", "Preparer guide"]
# fixed row layout of the 'Tax working' sheet (statements and notes link to these rows before the sheet is built)
TW = dict(method=6, rate=7, aaetr=8, regime=9, pbt=12, dep=13, nonded=14, taxdep=15, exempt=16, otherperm=17, taxable_pre=18, losses=19, taxable=20, tax_amt=21,
          discrete=22, cur_method=23, prior=24, cur_total=25, cur_led=26, cur_new=27, d_ppe=31, d_inv=32, d_rec=33, d_emp=34, d_oth=35, d_loss=36, d_tot=37,
          dta_flag=38, dtl=39, dta_pre=40, dta_rec=41, dt_net=42, dt_open=43, dt_open_in=44, dt_exp=45, dt_led=46, dt_new=47,
          r_pbt=51, r_rate=52, r_nonded=53, r_exempt=54, r_other=55, r_prior=56, r_resid=57, r_total=58, r_etr=59, complete=61)
Q = lambda s: "'" + s + "'" if (" " in s or "&" in s or "-" in s) else s


def dec(v: Any) -> Decimal:
    return v if isinstance(v, Decimal) else Decimal(str(v))


def r3(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def fnum(v: Optional[Decimal]) -> Optional[float]:
    return None if v is None else float(v)


def xq(s: str) -> str:
    """Excel string literal(s) joined with & so that no literal exceeds 255 characters."""
    s = str(s).replace('"', '""')
    chunks = [s[i:i + 240] for i in range(0, len(s), 240)] or [""]
    return "&".join('"%s"' % c for c in chunks)


def ensure_unique_output(path: Path, sources: Sequence[Path]) -> Path:
    """Never overwrite a source file or an existing output - append _v2, _v3 ... instead."""
    src = {str(Path(s).resolve()).lower() for s in sources if s}
    p = Path(path)
    cand, n = p, 1
    while str(cand.resolve()).lower() in src or cand.exists():
        n += 1
        cand = p.with_name(f"{p.stem}_v{n}{p.suffix}")
    return cand


# ----------------------------------------------------------------------------------------------
# 3. INPUT LOADING  (Excel / CSV  ->  journal lines or trial-balance rows; source values preserved)
# ----------------------------------------------------------------------------------------------
@dataclass
class Line:
    """One journal / ledger line exactly as supplied (original text and numbers are preserved)."""
    row: int
    raw_date: Any
    date: Optional[dt.date]
    ref: str
    desc: str
    code: str
    name: str
    dr: Optional[Decimal]
    cr: Optional[Decimal]
    signed: Optional[Decimal]
    typ: str = ""
    key: str = ""          # assigned account key (code, else name, else classifier output)
    key_desc: str = ""     # account description for the key
    basis: str = ""        # how the key was obtained
    cp: str = ""           # counterpart class (derived; used for revenue disaggregation)


@dataclass
class TBRow:
    row: int
    code: str
    name: str
    vals: Dict[Tuple[str, str], Decimal] = field(default_factory=dict)   # (role, 'dr'|'cr') -> amount
    signed: Dict[str, Decimal] = field(default_factory=dict)            # role -> original signed amount


@dataclass
class SrcFile:
    path: str
    sheet: str
    kind: str                       # 'journal' | 'tb'
    role: str                       # CUR | OPEN | CMP_POS | CMPP | CMPP_OPEN
    lines: List[Line] = field(default_factory=list)
    tbrows: List[TBRow] = field(default_factory=list)
    roles: set = field(default_factory=set)       # TB roles present: open / mov / close
    mode: str = "drcr"                            # journal amount mode: drcr | signed
    has_code: bool = False
    has_name: bool = False
    has_ref: bool = False
    has_type: bool = False
    headers: Dict[str, str] = field(default_factory=dict)
    basis: str = ""                               # TB basis chosen by user
    dates: Optional[Tuple[dt.date, dt.date]] = None
    note: str = ""


def exc(sev: str, cat: str, text: str, action: str = "", file: str = "", sheet: str = "", row: Any = "", account: str = "") -> dict:
    return dict(sev=sev, cat=cat, file=file, sheet=sheet, row=row, account=account, text=text, action=action)


def _norm(h: Any) -> str:
    return re.sub(r"[^a-z0-9/#]+", " ", str(h).lower()).strip()


def classify_header(h: Any) -> Optional[Tuple[str, Optional[str], Optional[str]]]:
    """Return (field, role, side).  field in date/ref/desc/code/name/type/amount."""
    n = _norm(h)
    if not n:
        return None
    if re.search(r"\bdate\b", n) and not re.search(r"debit|credit", n):
        return ("date", None, None)
    if re.search(r"(account|acct|a/c|gl|ledger) ?(code|no|number|num|id)\b|^code$|^acc? code$", n):
        return ("code", None, None)
    if re.search(r"^(jv|journal|voucher|document|doc|entry|transaction|txn|reference|ref)( (no|number|num|id|#|ref))?$|^(jv|voucher|doc) ?(no|number)|^ref$", n):
        return ("ref", None, None)
    if re.search(r"particular|description|narration|narrative|memo|\bdetails?\b|remarks?", n):
        return ("desc", None, None)
    if re.search(r"^(entry |transaction |txn )?type$|entry type|line type", n):
        return ("type", None, None)
    role = None
    if re.search(r"\bopen|b/f|brought|beginning|\bbf\b", n):
        role = "open"
    elif re.search(r"\bclos|c/f|carried|ending|\bcf\b|final", n):
        role = "close"
    elif re.search(r"movement|period|activity|turnover", n):
        role = "mov"
    hasdr, hascr = bool(re.search(r"\bdr\b|debit", n)), bool(re.search(r"\bcr\b|credit", n))
    if hasdr and hascr:
        return ("amount", role, "net")
    if hasdr:
        return ("amount", role, "dr")
    if hascr:
        return ("amount", role, "cr")
    if re.search(r"\bamount\b|\bbalance\b|\bnet\b|\bsigned\b|\bvalue\b", n):
        return ("amount", role, "net")
    if re.search(r"^(account|acct|a/c|ledger|gl account|account (name|title|description|head)|head|ledger name|nature( of the item)?)$|account (name|title|description|head)", n):
        return ("name", None, None)
    return None


def parse_date(v: Any, dayfirst: bool = True) -> Optional[dt.date]:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return from_excel(v).date() if 20000 <= v <= 80000 else None
    s = str(v).strip()
    if re.fullmatch(r"\d{5}(\.0+)?", s):
        return from_excel(float(s)).date()
    fmts = ["%Y-%m-%d", "%Y/%m/%d", "%d-%b-%Y", "%d %b %Y", "%d %B %Y", "%d-%B-%Y", "%d-%b-%y", "%d.%m.%Y"]
    fmts += (["%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%m/%d/%Y"] if dayfirst else ["%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y", "%d/%m/%Y"])
    for f in fmts:
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def parse_amount(v: Any) -> Optional[Decimal]:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return Decimal(repr(v)) if isinstance(v, float) else Decimal(v)
    s = str(v).strip()
    if s in ("", "-", "–", "—"):
        return None
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    s = re.sub(r"(?i)omr|r\.?o\.?|[,\s]", "", s)
    if s.endswith("-"):
        neg, s = True, s[:-1]
    try:
        d = Decimal(s)
    except Exception:
        raise ValueError(f"not a number: {v!r}")
    return -d if neg else d


def read_rows(path: str, sheet: Optional[str] = None) -> Tuple[List[list], str, List[str]]:
    """Read every row of a worksheet (read-only) or CSV.  Returns (rows, sheet name, all sheet names)."""
    p = Path(path)
    if not p.exists():
        raise InputError(f"File not found: {path}")
    ext = p.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        try:
            wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
        except Exception as e:
            raise InputError(f"Cannot open workbook {p.name}: {e}")
        names = wb.sheetnames
        sh = sheet if sheet in names else None
        if sheet and not sh:
            raise InputError(f"Worksheet '{sheet}' not found in {p.name}. Available: {', '.join(names)}")
        sh = sh or names[0]
        rows = [list(r) for r in wb[sh].iter_rows(values_only=True)]
        wb.close()
        return rows, sh, names
    if ext in (".csv", ".txt", ".tsv"):
        raw = p.read_bytes()
        for enc in ("utf-8-sig", "cp1256", "cp1252", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = [list(r) for r in csv.reader(text.splitlines(), dialect)]
        return rows, "(csv)", ["(csv)"]
    raise InputError(f"Unsupported file type '{ext}' for {p.name}. Use .xlsx, .xlsm or .csv (save .xls as .xlsx first).")


def list_sheets(path: str) -> List[str]:
    try:
        return read_rows(path)[2] if Path(path).suffix.lower() == ".csv" else openpyxl.load_workbook(path, read_only=True).sheetnames
    except Exception:
        return []


def find_header(rows: List[list], need_amount: bool = True, fname: str = "", sheet: str = "") -> Tuple[int, Dict[int, tuple]]:
    best, best_i, best_map = -1, -1, {}
    for i, r in enumerate(rows[:25]):
        m = {}
        for j, c in enumerate(r):
            if c is None or str(c).strip() == "":
                continue
            cl = classify_header(c)
            if cl:
                m[j] = cl
        fields = {v[0] for v in m.values()}
        score = len(fields) + (3 if "amount" in fields else 0) + (2 if ("code" in fields or "name" in fields) else 0)
        if "amount" in fields and score > best:
            best, best_i, best_map = score, i, m
    if best_i < 0:
        raise InputError(f"{fname} / {sheet}: cannot find a header row with amount columns (Debit/Credit, Amount or Balance) "
                         "in the first 25 rows. Check the selected worksheet.")
    return best_i, best_map


def _text(v: Any) -> str:
    return "" if v is None else str(v)


def load_journal(path: str, sheet: Optional[str], convention: str = "debit_positive", dayfirst: bool = True,
                 role: str = "CUR") -> Tuple[SrcFile, List[dict]]:
    rows, sh, _ = read_rows(path, sheet)
    fname = Path(path).name
    hi, hm = find_header(rows, fname=fname, sheet=sh)
    byfield: Dict[str, list] = defaultdict(list)
    for j, (f, rl, sd) in hm.items():
        byfield[f].append((j, rl, sd))
    sf = SrcFile(path=path, sheet=sh, kind="journal", role=role)
    sf.headers = {f: str(rows[hi][v[0][0]]) for f, v in byfield.items()}
    ex: List[dict] = []
    drc = next((j for j, _, s in byfield.get("amount", []) if s == "dr"), None)
    crc = next((j for j, _, s in byfield.get("amount", []) if s == "cr"), None)
    netc = next((j for j, _, s in byfield.get("amount", []) if s == "net"), None)
    if drc is not None and crc is not None:
        sf.mode = "drcr"
    elif netc is not None:
        sf.mode = "signed"
    else:
        raise InputError(f"{fname} / {sh}: journal needs Debit and Credit columns, or one signed Amount column.")
    col = {f: (byfield[f][0][0] if f in byfield else None) for f in ("date", "ref", "desc", "code", "name", "type")}
    if col["date"] is None:
        raise InputError(f"{fname} / {sh}: no Date column found in header row {hi + 1}.")
    anomalies: List[Tuple[int, str]] = []
    for i in range(hi + 1, len(rows)):
        r = rows[i]
        rn = i + 1
        get = lambda c: (r[c] if (c is not None and c < len(r)) else None)
        vals = [get(col[k]) for k in col if col[k] is not None] + [get(drc), get(crc), get(netc)]
        if all(v is None or str(v).strip() == "" for v in vals):
            continue
        desc, code, name = _text(get(col["desc"])), _text(get(col["code"])).strip(), _text(get(col["name"])).strip()
        if re.match(r"^\s*(grand )?total\b", desc + " " + name, re.I) and get(col["date"]) in (None, ""):
            ex.append(exc("Info", "Total row skipped", "Row looks like a total row and was not treated as a transaction.", "", fname, sh, rn))
            continue
        rawd = get(col["date"])
        d = parse_date(rawd, dayfirst)
        try:
            dr = parse_amount(get(drc)) if sf.mode == "drcr" else None
            cr = parse_amount(get(crc)) if sf.mode == "drcr" else None
            sg = parse_amount(get(netc)) if sf.mode == "signed" else None
        except ValueError as e:
            raise InputError(f"{fname} / {sh} / row {rn}: amount {e}")
        if sf.mode == "signed" and sg is not None:
            drpos = convention == "debit_positive"
            dr = (sg if sg > 0 else D0) if drpos else (-sg if sg < 0 else D0)
            cr = (-sg if sg < 0 else D0) if drpos else (sg if sg > 0 else D0)
        typ = _text(get(col["type"])).strip()
        t = "Opening" if re.search(r"open|b/f|brought", typ, re.I) else ""
        if not t and re.match(r"^\s*(opening balance|balance b/?f|brought forward)", desc, re.I):
            t = "Opening"
        ln = Line(rn, rawd, d, _text(get(col["ref"])), desc, code, name, dr, cr, sg, t)
        if d is None:
            ex.append(exc("High", "Date unreadable", ("Date is blank" if rawd in (None, "") else f"Date value {rawd!r} cannot be read as a date") + "; the line is excluded from the period.",
                          "Correct the date in the source or enter a valid date in the Journal sheet.", fname, sh, rn, code or name))
        if (dr or D0) != 0 and (cr or D0) != 0:
            ex.append(exc("Medium", "Debit and credit on one line", "Both debit and credit are populated; the net effect is used.",
                          "Confirm the line.", fname, sh, rn, code or name))
        if (dr or D0) < 0 or (cr or D0) < 0:
            ex.append(exc("Medium", "Negative amount in debit/credit column", "A negative amount appears in a debit or credit column.",
                          "Confirm sign convention.", fname, sh, rn, code or name))
        if dr is None and cr is None:
            ex.append(exc("Medium", "Line without amount", "No debit, credit or amount value on this line.", "", fname, sh, rn, code or name))
        for amt in (dr, cr):
            if amt is not None and amt != amt.quantize(Decimal("0.001")):
                ex.append(exc("Low", "More than 3 decimals", f"Amount {amt} has more than three decimals; the workbook rounds account totals to 3 d.p.",
                              "", fname, sh, rn, code or name))
                break
        if re.search(r"\b(\w+)\s+\1\b", desc, re.I):
            anomalies.append((rn, desc.strip()))
        sf.lines.append(ln)
    if anomalies:
        shown = ", ".join(str(r_) for r_, _ in anomalies[:25]) + (" ..." if len(anomalies) > 25 else "")
        ex.append(exc("Info", "Narrative anomaly", f"{len(anomalies)} narrative(s) contain a repeated word, e.g. '{anomalies[0][1]}'. Source text preserved unchanged.",
                      "No action needed unless the narrative is used for classification.", fname, sh, shown))
    sf.has_code = any(l.code for l in sf.lines)
    sf.has_name = any(l.name for l in sf.lines)
    sf.has_ref = any(l.ref.strip() for l in sf.lines)
    sf.has_type = any(l.typ for l in sf.lines)
    if not sf.lines:
        raise InputError(f"{fname} / {sh}: no transaction rows found below the header in row {hi + 1}.")
    if "name" in byfield and not sf.has_name and not sf.has_code:
        ex.append(exc("High", "Account column empty",
                      f"Column '{sf.headers.get('name')}' exists but is empty on every row; the journal carries no account information.",
                      "Accounts are classified from narratives by rule (see Journal sheet) and MUST be approved by the preparer.", fname, sh, hi + 1))
    ds = [l.date for l in sf.lines if l.date]
    sf.dates = (min(ds), max(ds)) if ds else None
    return sf, ex


def load_tb(path: str, sheet: Optional[str], basis: str, convention: str, role: str) -> Tuple[SrcFile, List[dict]]:
    """basis: 'movement' | 'closing' - applies to amount columns that do not state opening/closing/movement."""
    rows, sh, _ = read_rows(path, sheet)
    fname = Path(path).name
    hi, hm = find_header(rows, fname=fname, sheet=sh)
    ex: List[dict] = []
    sf = SrcFile(path=path, sheet=sh, kind="tb", role=role, basis=basis)
    namec = next((j for j, v in hm.items() if v[0] == "name"), None)
    codec = next((j for j, v in hm.items() if v[0] == "code"), None)
    if namec is None and codec is None:       # fall back: first text column left of the first amount column
        first_amt = min(j for j, v in hm.items() if v[0] == "amount")
        for j in range(first_amt):
            if any(isinstance(r[j], str) for r in rows[hi + 1:hi + 6] if j < len(r)):
                namec = j
                break
    if namec is None and codec is None:
        raise InputError(f"{fname} / {sh}: no account code or account name column found.")
    default_role = "close" if basis == "closing" else "mov"
    amts = []                                   # (col, role, side)
    for j, (f, rl, sd) in sorted(hm.items()):
        if f == "amount":
            amts.append((j, rl or default_role, sd))
    for i in range(hi + 1, len(rows)):
        r = rows[i]
        rn = i + 1
        get = lambda c: (r[c] if (c is not None and c < len(r)) else None)
        code, name = _text(get(codec)).strip(), _text(get(namec)).strip()
        raw = [get(j) for j, _, _ in amts]
        if all(v is None or str(v).strip() == "" for v in raw) and not (code or name):
            continue
        if re.match(r"^\s*(grand )?total", name or code, re.I) or (not code and not name):
            ex.append(exc("Info", "Total row skipped", "Total / unlabelled row skipped (the program recomputes totals).", "", fname, sh, rn))
            continue
        tr = TBRow(rn, code, name)
        for (j, rl, sd), v in zip(amts, raw):
            try:
                a = parse_amount(v)
            except ValueError as e:
                raise InputError(f"{fname} / {sh} / row {rn} (account {code or name}): amount {e}")
            if a is None:
                continue
            if sd == "net":
                tr.signed[rl] = a
                dpos = convention == "debit_positive"
                dr = (a if a > 0 else D0) if dpos else (-a if a < 0 else D0)
                cr = (-a if a < 0 else D0) if dpos else (a if a > 0 else D0)
                tr.vals[(rl, "dr")] = tr.vals.get((rl, "dr"), D0) + dr
                tr.vals[(rl, "cr")] = tr.vals.get((rl, "cr"), D0) + cr
            else:
                tr.vals[(rl, sd)] = tr.vals.get((rl, sd), D0) + a
            sf.roles.add(rl)
        if tr.vals:
            sf.tbrows.append(tr)
    if not sf.tbrows:
        raise InputError(f"{fname} / {sh}: no account rows with amounts found.")
    sf.has_code = any(t.code for t in sf.tbrows)
    sf.has_name = any(t.name for t in sf.tbrows)
    for rl in sf.roles:       # internal balance of each column set
        d_ = sum((t.vals.get((rl, "dr"), D0) for t in sf.tbrows), D0)
        c_ = sum((t.vals.get((rl, "cr"), D0) for t in sf.tbrows), D0)
        if abs(d_ - c_) > TOL:
            ex.append(exc("High", "Trial balance does not balance",
                          f"{rl} columns: total debits {d_:,.3f} vs total credits {c_:,.3f} (difference {d_ - c_:,.3f}).",
                          "Correct the source or supply the missing accounts before relying on the statements.", fname, sh, "", ""))
    return sf, ex


def classify_narratives(lines: List[Line]) -> List[dict]:
    """Assign an account to every journal line that has neither account code nor account name, using the
    narrative rules.  Output is a suggestion (basis 'Narrative rule Nxx') - never silently final."""
    ex: List[dict] = []
    for ln in lines:
        if ln.code or ln.name:
            continue
        text = ln.desc.strip().lower()
        hits = [r for r in NARRATIVE_RULES if re.search(r["rx"], text)]
        side = "dr" if (ln.dr or D0) > 0 else ("cr" if (ln.cr or D0) > 0 else None)
        if side is None:
            continue
        accts = {(h["dr"] if side == "dr" else h["cr"]) for h in hits}
        if len(accts) == 1:
            h = hits[0]
            ln.key = h["dr"] if side == "dr" else h["cr"]
            ln.key_desc = ln.key
            ln.basis = f"Narrative rule {h['id']} - confirm"
        elif len(accts) > 1:
            ln.basis = "Ambiguous narrative: " + " / ".join(sorted(accts))
            ex.append(exc("High", "Ambiguous classification", f"Narrative '{ln.desc.strip()}' matches rules for {', '.join(sorted(accts))}.",
                          "Assign the account manually in the Journal sheet (column K).", "", "", ln.row))
        else:
            ln.basis = "Unclassified"
            ex.append(exc("High", "Unclassified line", f"No account and no narrative rule for '{ln.desc.strip()}'.",
                          "Assign the account manually in the Journal sheet (column K).", "", "", ln.row))
    return ex


def assign_keys(sf: SrcFile) -> List[dict]:
    """Journal: key = account code (description = account name) else account name; narrative rules otherwise."""
    ex: List[dict] = []
    names_by_code: Dict[str, set] = defaultdict(set)
    for ln in sf.lines:
        if ln.code:
            ln.key = re.sub(r"\s+", " ", ln.code).strip()
            ln.key_desc = ln.name.strip()
            ln.basis = "Source account code"
            names_by_code[ln.key].add(ln.name.strip())
        elif ln.name:
            ln.key = re.sub(r"\s+", " ", ln.name).strip()
            ln.key_desc = ln.key
            ln.basis = "Source account name"
    for k, ns in names_by_code.items():
        ns.discard("")
        if len(ns) > 1:
            ex.append(exc("Medium", "Account code with several names", f"Code {k} appears with different names: {', '.join(sorted(ns))}.",
                          "Confirm the account.", Path(sf.path).name, sf.sheet, "", k))
    if any(not (l.code or l.name) for l in sf.lines):
        ex.extend(classify_narratives(sf.lines))
        for e in ex:
            e["file"], e["sheet"] = Path(sf.path).name, sf.sheet
    for ln in sf.lines:
        if not ln.key and (ln.dr or ln.cr):
            ex.append(exc("High", "Missing account code", "Line has no account code or name and could not be classified.",
                          "Assign the account in the Journal sheet.", Path(sf.path).name, sf.sheet, ln.row))
    return ex


def tb_key(t: TBRow) -> Tuple[str, str]:
    key = re.sub(r"\s+", " ", t.code or t.name).strip()
    return key, (t.name.strip() or key)


def detect_file_kind(path: str, sheet: Optional[str]) -> str:
    """'journal' if the header row has a date column, otherwise 'tb' (trial balance)."""
    rows, sh, _ = read_rows(path, sheet)
    try:
        _, hm = find_header(rows, fname=Path(path).name, sheet=sh)
    except InputError:
        return "tb"
    return "journal" if any(v[0] == "date" for v in hm.values()) else "tb"


# ----------------------------------------------------------------------------------------------
# 4. CONFIGURATION, MAPPING AND THE PYTHON MIRROR OF THE ACCOUNTING (independent cross-check)
# ----------------------------------------------------------------------------------------------
@dataclass
class Config:
    entity: str = ""
    legal_form: str = "Sole proprietorship / establishment"
    framework: str = FRAMEWORKS[1]
    period_type: str = "Interim"                  # Annual | Interim
    start: Optional[dt.date] = None
    end: Optional[dt.date] = None
    fy_start: Optional[dt.date] = None
    route: str = "journal"                        # journal | tb
    input_path: str = ""
    sheet: Optional[str] = None
    tb_basis: str = "movement"                    # movement | closing   (route 'tb')
    sign_conv: str = "debit_positive"
    opening_path: str = ""
    opening_sheet: Optional[str] = None
    opening_date: Optional[dt.date] = None
    cmp_pos_path: str = ""
    cmp_pos_sheet: Optional[str] = None
    cmp_pos_date: Optional[dt.date] = None
    cmp_per_path: str = ""
    cmp_per_sheet: Optional[str] = None
    cmp_per_basis: str = "movement"
    cmp_per_kind: str = "auto"                    # auto | tb | journal
    cmp_start: Optional[dt.date] = None
    cmp_end: Optional[dt.date] = None
    cmp_open_path: str = ""
    cmp_open_sheet: Optional[str] = None
    mapping_path: str = ""
    template_path: str = ""
    standards_path: str = ""
    commenced: bool = False
    commencement_date: Optional[dt.date] = None
    pre_treatment: str = "Include as opening balances"
    dayfirst: bool = True
    make_word: bool = True
    banner: str = ""
    out_dir: str = ""
    out_name: str = ""

    @property
    def interim(self) -> bool:
        return self.period_type == "Interim"

    @property
    def form(self) -> dict:
        return LEGAL_FORMS[self.legal_form]


def fmt_d(d: Optional[dt.date]) -> str:
    return "" if d is None else f"{d.day} {d.strftime('%B %Y')}"


def months_between(a: dt.date, b: dt.date) -> Optional[int]:
    m = (b.year - a.year) * 12 + b.month - a.month + 1
    return m if (a.day == 1 and (b + dt.timedelta(days=1)).day == 1) else None


def period_phrase(cfg: Config, start: dt.date, end: dt.date) -> str:
    m = months_between(start, end)
    words = {1: "one month", 2: "two months", 3: "three months", 4: "four months", 5: "five months", 6: "six months", 7: "seven months",
             8: "eight months", 9: "nine months", 10: "ten months", 11: "eleven months", 12: "year"}
    if m == 12 and start.month == 1:
        return f"Year ended {fmt_d(end)}"
    if m in words and m != 12:
        return f"{words[m].capitalize()} ended {fmt_d(end)}" if start == cfg.fy_start or m <= 11 else f"Period ended {fmt_d(end)}"
    if m == 12:
        return f"Year ended {fmt_d(end)}"
    return f"Period from {fmt_d(start)} to {fmt_d(end)}"


def shift_year(d: dt.date, n: int) -> dt.date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)


def kn(s: str) -> str:
    return re.sub(r"\s+", " ", str(s)).strip().lower()


@dataclass
class Agg:
    open: Optional[Decimal] = None
    movdr: Optional[Decimal] = None
    movcr: Optional[Decimal] = None
    close: Optional[Decimal] = None

    @property
    def mov(self) -> Optional[Decimal]:
        return None if self.movdr is None or self.movcr is None else self.movdr - self.movcr


@dataclass
class CtxData:
    """Python mirror of one column context of the 'Trial balance' sheet."""
    name: str
    agg: Dict[str, Agg] = field(default_factory=dict)
    avail: Dict[Tuple[str, str], bool] = field(default_factory=dict)
    present: bool = False


def load_mapping_file(path: str) -> Dict[str, dict]:
    """Previously approved mapping: our own output (sheet 'Mapping') or any CSV/XLSX with the same headers."""
    rows, sh, names = read_rows(path, "Mapping" if "Mapping" in list_sheets(path) else None)
    hi = None
    for i, r in enumerate(rows[:20]):
        txt = [_norm(c) for c in r]
        if any("caption" in t for t in txt) and any(t in ("account key", "key", "source code", "account code", "code", "account") for t in txt):
            hi = i
            break
    if hi is None:
        raise InputError(f"{Path(path).name} / {sh}: no mapping header found. Expected columns 'Account key' (or 'Source code'), "
                         "'FS caption code' and optionally 'Approved (Y/N)'.")
    h = [_norm(c) for c in rows[hi]]
    ix = lambda *names: next((j for j, t in enumerate(h) if t in names), None)
    ik, ic, id_, ica, iap = ix("account key", "key"), ix("source code", "account code", "code"), ix("source description", "description", "account name", "account"), \
        next((j for j, t in enumerate(h) if "caption" in t and "label" not in t and "description" not in t), None), \
        next((j for j, t in enumerate(h) if t.startswith("approved")), None)
    out: Dict[str, dict] = {}
    for r in rows[hi + 1:]:
        g = lambda j: _text(r[j]).strip() if (j is not None and j < len(r)) else ""
        cap = g(ica)
        if not cap or cap not in CAP:
            continue
        rec = dict(cap=cap, approved=g(iap).upper().startswith("Y"))
        for k in (g(ik), g(ic), g(id_)):
            if k:
                out.setdefault(kn(k), rec)
    return out


def suggest_caption(key: str, desc: str) -> Tuple[Optional[str], str, str]:
    """Return (caption or None, basis text, flag).  flag in '', 'Ambiguous', 'Unmapped'."""
    text = f"{desc} {key}".lower() if desc.lower() != key.lower() else key.lower()
    for rid, rx, why in AMBIGUOUS_RX:
        if re.search(rx, text):
            return None, f"Ambiguous ({rid}): {why}", "Ambiguous"
    hits = [(rid, cap) for rid, rx, cap in MAPPING_RULES if re.search(rx, text, re.I)]
    caps = []
    for rid, cap in hits:
        if cap not in caps:
            caps.append(cap)
    if not caps:
        return None, "No rule matched the account name", "Unmapped"
    if len(caps) > 1:
        return caps[0], f"Ambiguous: rules matched {', '.join(caps)}; first used", "Ambiguous"
    return caps[0], f"Name rule {hits[0][0]}", ""


# ----------------------------------------------------------------------------------------------
# 5. MODEL  (load -> classify -> map -> aggregate -> availability -> exceptions)
# ----------------------------------------------------------------------------------------------
class Model:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.files: List[SrcFile] = []
        self.exceptions: List[dict] = []
        self.needs: List[str] = []              # data the preparer must still supply
        self.cur: Optional[SrcFile] = None
        self.keys: "OrderedDict[str, dict]" = OrderedDict()      # canonical key -> {desc, code, n}
        self.canon: Dict[str, str] = {}
        self.mapping: Dict[str, dict] = {}
        self.src_tb: List[dict] = []
        self.opening_src = "none"               # journal | OPEN | CURfile | nil | none
        self.opening_status = "NOT_PROVIDED"    # SUPPLIED | NIL_CONFIRMED | NOT_PROVIDED
        self.cur_basis = "journal"              # journal | mov | closing
        self.cx = CtxData("CUR")
        self.cpos = CtxData("CMP_POS")
        self.cper = CtxData("CMP_PER")
        self.post_closing = False
        self.cmp_nil_open = False
        self.commencement_support: List[Tuple[str, bool]] = []
        self.journal_flags_static = False
        self.standards = STANDARDS_REGISTER

    # ---- loading -------------------------------------------------------------------------
    def canon_key(self, key: str, desc: str, code: str = "") -> str:
        k = kn(key)
        if k not in self.canon:
            self.canon[k] = re.sub(r"\s+", " ", key).strip()
            self.keys[self.canon[k]] = dict(desc=desc or key, code=code, n=0)
        elif desc and not self.keys[self.canon[k]]["desc"]:
            self.keys[self.canon[k]]["desc"] = desc
        return self.canon[k]

    def load(self) -> None:
        c = self.cfg
        if not c.start or not c.end or c.end < c.start:
            raise InputError("Reporting period start/end dates are missing or invalid.")
        if not c.fy_start:
            c.fy_start = c.start
        if c.route == "journal":
            sf, ex = load_journal(c.input_path, c.sheet, c.sign_conv, c.dayfirst, "CUR")
            ex += assign_keys(sf)
        else:
            sf, ex = load_tb(c.input_path, c.sheet, c.tb_basis, c.sign_conv, "CUR")
        self.cur, self.files = sf, [sf]
        self.exceptions += ex
        for path, sheet, role in ((c.opening_path, c.opening_sheet, "OPEN"), (c.cmp_pos_path, c.cmp_pos_sheet, "CMP_POS"),
                                  (c.cmp_open_path, c.cmp_open_sheet, "CMPP_OPEN")):
            if path:
                f, e = load_tb(path, sheet, "closing", c.sign_conv, role)
                self.files.append(f)
                self.exceptions += e
        if c.cmp_per_path:
            kind = detect_file_kind(c.cmp_per_path, c.cmp_per_sheet) if c.cmp_per_kind == "auto" else c.cmp_per_kind
            if kind == "journal":
                f, e = load_journal(c.cmp_per_path, c.cmp_per_sheet, c.sign_conv, c.dayfirst, "CMPP")
                e += assign_keys(f)
            else:
                f, e = load_tb(c.cmp_per_path, c.cmp_per_sheet, c.cmp_per_basis, c.sign_conv, "CMPP")
            self.files.append(f)
            self.exceptions += e
        for f in self.files:
            same_ok = (f.role == "CMPP" and f.kind == "journal" and self.cur.kind == "journal" and c.cmp_end is not None and c.cmp_end < c.start)   # one ledger, two non-overlapping windows
            if Path(f.path).resolve() == Path(c.input_path).resolve() and f is not self.cur and not same_ok:
                raise InputError(f"{Path(f.path).name} is used both as the current-period input and as another dataset. "
                                 "Using the same data twice would double count balances.")
        self._prepare_sources()

    def _prepare_sources(self) -> None:
        c, cur = self.cfg, self.cur
        for f in self.files:
            fname = Path(f.path).name
            if f.kind == "journal":
                for ln in f.lines:
                    if ln.key:
                        ln.key = self.canon_key(ln.key, ln.key_desc, ln.code)
                        self.keys[ln.key]["n"] += 1
            else:
                names_mode = cur.kind == "journal" and not cur.has_code        # ledger accounts are names: match trial-balance accounts by name, not code
                for t in f.tbrows:
                    key, desc = tb_key(t)
                    if names_mode and t.name.strip():
                        key = desc = re.sub(r"\s+", " ", t.name).strip()
                    key = self.canon_key(key, desc, t.code)
                    self.keys[key]["n"] += 1
                    tags = {"CUR": {"open": "OPEN", "mov": "CUR_MOV", "close": "CUR_CLOSE"},
                            "OPEN": {"open": "OPEN", "mov": "OPEN", "close": "OPEN"},
                            "CMP_POS": {"open": "CMP_POS", "mov": "CMP_POS", "close": "CMP_POS"},
                            "CMPP": {"open": "CMPP_OPEN", "mov": "CMPP_MOV", "close": "CMPP_CLOSE"},
                            "CMPP_OPEN": {"open": "CMPP_OPEN", "mov": "CMPP_OPEN", "close": "CMPP_OPEN"}}[f.role]
                    for rl in sorted(f.roles):
                        dr, cr = t.vals.get((rl, "dr")), t.vals.get((rl, "cr"))
                        if dr is None and cr is None:
                            continue
                        self.src_tb.append(dict(tag=tags[rl], file=fname, sheet=f.sheet, row=t.row, code=t.code, name=t.name, key=key,
                                                dr=dr, cr=cr, signed=t.signed.get(rl)))
        # comparative period supplied as a journal: aggregate by account (documented in the Source TB sheet)
        for f in self.files:
            if f.kind == "journal" and f.role == "CMPP":
                agg: Dict[str, List[Decimal]] = defaultdict(lambda: [D0, D0, D0, D0])
                for ln in f.lines:
                    if not ln.key or not ln.date:
                        continue
                    a = agg[ln.key]
                    if c.cmp_start and ln.date < c.cmp_start:
                        a[2] += ln.dr or D0
                        a[3] += ln.cr or D0
                    elif not c.cmp_end or ln.date <= c.cmp_end:
                        a[0] += ln.dr or D0
                        a[1] += ln.cr or D0
                for key, (d, cr_, od, oc) in agg.items():
                    self.src_tb.append(dict(tag="CMPP_MOV", file=Path(f.path).name, sheet=f.sheet, row="(aggregated)", code="", name=key,
                                            key=key, dr=d, cr=cr_, signed=None))
                    if od or oc:
                        self.src_tb.append(dict(tag="CMPP_OPEN", file=Path(f.path).name, sheet=f.sheet, row="(aggregated)", code="",
                                                name=key, key=key, dr=od, cr=oc, signed=None))
        # --- opening balance route ---
        self.cur_basis = "journal" if cur.kind == "journal" else ("closing" if (cur.basis == "closing" and "mov" not in cur.roles) else "mov")
        has_open_file = any(f.role == "OPEN" for f in self.files)
        cur_open_cols = cur.kind == "tb" and "open" in cur.roles
        j_open = cur.kind == "journal" and any(
            (l.typ == "Opening") or (l.date and l.date < c.start and c.pre_treatment.startswith("Include")) for l in cur.lines)
        n_src = sum([has_open_file, cur_open_cols, j_open])
        if n_src > 1:
            raise InputError("Opening balances are supplied more than once (opening file, opening columns of the input and/or journal lines "
                             "flagged Opening / dated before the period). Supply them once only, otherwise they would be counted twice. "
                             "Use 'Exclude and flag' for pre-period journal lines if an opening trial balance is provided.")
        if c.commenced and n_src:
            raise InputError("Commencement during the period was confirmed, but opening balances were also supplied. Remove one of them.")
        if has_open_file:
            self.opening_src, self.opening_status = "OPEN", "SUPPLIED"
        elif cur_open_cols:
            self.opening_src, self.opening_status = "CURfile", "SUPPLIED"
        elif j_open:
            self.opening_src, self.opening_status = "journal", "SUPPLIED"
        elif c.commenced:
            self.opening_src, self.opening_status = "nil", "NIL_CONFIRMED"
        else:
            self.opening_src, self.opening_status = "none", "NOT_PROVIDED"
        if has_open_file and c.opening_date and c.opening_date != c.start - dt.timedelta(days=1):
            self.exceptions.append(exc("High", "Opening TB date", f"Opening trial balance is dated {fmt_d(c.opening_date)}; the day before the period "
                                       f"start is {fmt_d(c.start - dt.timedelta(days=1))}. Opening balances treated as NOT PROVIDED.", "Supply the correct opening trial balance."))
            self.opening_src, self.opening_status = "none", "NOT_PROVIDED"
        if cur.kind == "journal" and c.pre_treatment.startswith("Exclude") and any(l.date and l.date < c.start for l in cur.lines) and not has_open_file:
            self.exceptions.append(exc("High", "Pre-period entries excluded",
                                       "Journal lines dated before the period start are excluded and no opening balances were supplied; opening position is NOT PROVIDED."))
        self.keys = OrderedDict(self.keys)

    # ---- mapping ---------------------------------------------------------------------------
    def build_mapping(self) -> None:
        reuse = load_mapping_file(self.cfg.mapping_path) if self.cfg.mapping_path else {}
        for key, info in self.keys.items():
            desc = info["desc"] or key
            hit = reuse.get(kn(key)) or (reuse.get(kn(info["code"])) if info["code"] else None) or reuse.get(kn(desc))
            if hit:
                m = dict(cap=hit["cap"], basis="Approved mapping reused" if hit["approved"] else "Prior mapping reused (not approved)",
                         flag="" if hit["approved"] else "Suggested", approved=hit["approved"])
            else:
                cap, basis, flag = suggest_caption(key, desc)
                m = dict(cap=cap or "", basis=basis, flag=flag or "Suggested", approved=False)
            m["note"] = ""
            code = (info.get("code") or key)
            if m["cap"] and re.match(r"^\d", code):
                cls = CODE_RANGE_HINT.get(code[0])
                s = CAP[m["cap"]]["sect"]
                actual = {"NCA": "BS_A", "CA": "BS_A", "EQ": "BS_E", "NCL": "BS_L", "CL": "BS_L"}.get(s, "PL_R" if CAP[m["cap"]]["side"] == "Cr" else "PL_X")
                if cls and cls != actual:
                    m["note"] = f"Code range {code[0]}xxx suggests a different class (indicative convention only)."
                    if m["flag"] == "Suggested":
                        m["flag"] = "Ambiguous"
            self.mapping[key] = m
            if not m["cap"]:
                self.exceptions.append(exc("High", "Mapping exception", f"Account '{desc}' ({key}): {m['basis']}.", "Assign a caption in the Mapping sheet.",
                                           "", "Mapping", "", key))
            elif m["flag"] == "Ambiguous":
                self.exceptions.append(exc("Medium", "Mapping exception", f"Account '{desc}' ({key}): {m['basis']} {m['note']}",
                                           "Confirm the caption in the Mapping sheet.", "", "Mapping", "", key))
        # order accounts: mapped by caption order, then unmapped
        order = sorted(self.keys, key=lambda k: (CAP[self.mapping[k]["cap"]]["idx"] if self.mapping[k]["cap"] else 999, k.lower()))
        self.keys = OrderedDict((k, self.keys[k]) for k in order)

    def kind(self, key: str) -> Optional[str]:
        cap = self.mapping[key]["cap"]
        return kind_of(cap) if cap else None

    # ---- aggregation (mirror of the Excel formulas) ---------------------------------------
    def _bucket(self, ln: Line) -> str:
        c = self.cfg
        if not ln.key:
            return "Unassigned"
        if ln.typ == "Opening":
            return "Opening"
        if ln.date is None:
            return "No date"
        if ln.date < c.start:
            return "Opening" if c.pre_treatment.startswith("Include") else "Pre-period excluded"
        if ln.date > c.end:
            return "After period"
        return "Movement"

    def _src_sum(self, tag: str, key: str) -> Optional[Tuple[Decimal, Decimal]]:
        rows = [r for r in self.src_tb if r["tag"] == tag and kn(r["key"]) == kn(key)]
        return (sum((r["dr"] or D0 for r in rows), D0), sum((r["cr"] or D0 for r in rows), D0)) if rows else None

    def aggregate(self) -> None:
        c, cur = self.cfg, self.cur
        ps_eq_fys = c.start == c.fy_start
        avail = self.cx.avail
        ok_open = self.opening_status != "NOT_PROVIDED"
        gross = self.cur_basis in ("journal", "mov")
        # detect post-closing TB: closing basis with no P&L balances although equity exists
        if self.cur_basis == "closing":
            pl_tot = sum((abs((self._src_sum("CUR_CLOSE", k) or (D0, D0))[0] - (self._src_sum("CUR_CLOSE", k) or (D0, D0))[1]))
                         for k in self.keys if self.kind(k) == "PL")
            self.post_closing = (pl_tot == 0)
        avail[("BS", "open")] = ok_open
        avail[("PL", "open")] = ok_open or ps_eq_fys
        if self.cur_basis == "closing":
            avail[("BS", "close")] = True
            avail[("BS", "mov")] = ok_open
            avail[("PL", "mov")] = (ok_open or ps_eq_fys) and not self.post_closing
            # post-closing: P&L accounts are nil at the reporting date by definition, so cumulative results are known (nil)
            avail[("PL", "close")] = avail[("PL", "mov")] or self.post_closing
        else:
            avail[("BS", "mov")] = True
            avail[("PL", "mov")] = True
            avail[("BS", "close")] = ok_open
            avail[("PL", "close")] = ok_open or ps_eq_fys
        for k_ in ("BS", "PL"):
            avail[(k_, "movdr")] = avail[(k_, "movcr")] = gross and avail[(k_, "mov")]
        self.cx.present = True
        for key in self.keys:
            a = Agg()
            kd = self.kind(key)
            # opening
            if self.opening_src == "journal":
                lines = [l for l in cur.lines if kn(l.key) == kn(key) and self._bucket(l) == "Opening"]
                a.open = sum(((l.dr or D0) - (l.cr or D0) for l in lines), D0)
            elif self.opening_src in ("OPEN", "CURfile"):
                s = self._src_sum("OPEN", key)
                a.open = (s[0] - s[1]) if s else D0
            elif self.opening_src == "nil":
                a.open = D0
            else:
                a.open = D0 if (kd == "PL" and ps_eq_fys) else None
            a.open = r3(a.open) if a.open is not None else None
            # movement / closing
            if self.cur_basis == "journal":
                lines = [l for l in cur.lines if kn(l.key) == kn(key) and self._bucket(l) == "Movement"]
                a.movdr, a.movcr = r3(sum((l.dr or D0 for l in lines), D0)), r3(sum((l.cr or D0 for l in lines), D0))
            elif self.cur_basis == "mov":
                s = self._src_sum("CUR_MOV", key) or (D0, D0)
                a.movdr, a.movcr = r3(s[0]), r3(s[1])
            if self.cur_basis == "closing":
                s = self._src_sum("CUR_CLOSE", key) or (D0, D0)
                a.close = r3(s[0] - s[1])
                if a.open is not None:
                    m = a.close - a.open
                    a.movdr, a.movcr = (m, D0) if m > 0 else (D0, -m)
            else:
                a.close = (a.open + a.movdr - a.movcr) if (a.open is not None) else None
            self.cx.agg[key] = a
        self._comparatives()

    def _agg_ctx(self, ctx: CtxData, open_tag: str, mov_tag: str, close_tag: str, ps_eq_fys: bool, have_open: bool) -> None:
        has_mov = any(r["tag"] == mov_tag for r in self.src_tb)
        has_close = any(r["tag"] == close_tag for r in self.src_tb)
        ctx.present = has_mov or has_close
        ctx.avail[("BS", "open")] = have_open
        ctx.avail[("PL", "open")] = have_open or ps_eq_fys
        ctx.avail[("BS", "mov")] = has_mov or (has_close and have_open)
        ctx.avail[("PL", "mov")] = has_mov or (has_close and (have_open or ps_eq_fys))
        ctx.avail[("BS", "close")] = has_close or (has_mov and have_open)
        ctx.avail[("PL", "close")] = ctx.avail[("PL", "mov")] and ctx.avail[("PL", "open")]
        for k in self.keys:
            a = Agg()
            kd = self.kind(k)
            s = self._src_sum(open_tag, k)
            a.open = r3(s[0] - s[1]) if s else (D0 if have_open or (kd == "PL" and ps_eq_fys) else None)
            if has_mov:
                s = self._src_sum(mov_tag, k) or (D0, D0)
                a.movdr, a.movcr = r3(s[0]), r3(s[1])
                a.close = (a.open + a.movdr - a.movcr) if a.open is not None else None
            elif has_close:
                s = self._src_sum(close_tag, k) or (D0, D0)
                a.close = r3(s[0] - s[1])
                if a.open is not None:
                    m = a.close - a.open
                    a.movdr, a.movcr = (m, D0) if m > 0 else (D0, -m)
            ctx.agg[k] = a

    def _comparatives(self) -> None:
        c = self.cfg
        # comparative position
        if any(r["tag"] == "CMP_POS" for r in self.src_tb):
            self.cpos.present = True
            for k in self.keys:
                s = self._src_sum("CMP_POS", k) or (D0, D0)
                self.cpos.agg[k] = Agg(close=r3(s[0] - s[1]))
            self.cpos.avail[("BS", "close")] = True
            self.cpos.avail[("PL", "close")] = True        # cumulative P&L accounts of the comparative TB, as reported
        # comparative period
        cmp_fys = shift_year(c.fy_start, -1)
        cmp_start = c.cmp_start or shift_year(c.start, -1)
        have_open = any(r["tag"] == "CMPP_OPEN" for r in self.src_tb)
        cmp_ps_eq_fys = (not c.interim) or (cmp_start in (cmp_fys, c.fy_start))
        cf_ = next((f for f in self.files if f.role == "CMPP"), None)
        if cf_ is not None and cf_.kind == "journal" and not any(l.date and cmp_start <= l.date <= (c.cmp_end or l.date) for l in cf_.lines):
            self.exceptions.append(exc("High", "Comparative period empty", f"The comparative ledger has no entries between {fmt_d(cmp_start)} and {fmt_d(c.cmp_end)}, so comparative figures are nil. "
                                       "Supply a ledger or trial balance that covers the comparative period.", "Select the comparative file or the opening trial balance."))
        pre_lines = bool(cf_ is not None and cf_.kind == "journal" and any(l.date and l.date < cmp_start for l in cf_.lines))
        if (cf_ is not None and not have_open and not pre_lines and c.commencement_date and cmp_start <= c.commencement_date
                and (c.cmp_end is None or c.commencement_date <= c.cmp_end)):
            self.cmp_nil_open = have_open = True          # the comparative period starts with the entity: opening balances nil
            self.exceptions.append(exc("Info", "Comparative opening nil", f"Comparative opening balances are nil because the commencement date {fmt_d(c.commencement_date)} falls inside "
                                       f"the comparative period and the comparative data has no earlier entries.", "Confirm."))
        if c.interim and c.cmp_start and abs((c.cmp_start - shift_year(c.start, -1)).days) > 7:
            self.exceptions.append(exc("Medium", "Comparative period (IAS 34)", f"The comparative period {fmt_d(cmp_start)} to {fmt_d(c.cmp_end)} is not the comparable interim period of the preceding "
                                       f"financial year ({fmt_d(shift_year(c.start, -1))}). IAS 34.20(c) requires that comparison, and year-to-date figures (IAS 34.20(b)).",
                                       "Acceptable for management reporting; add the prior-year and year-to-date columns before issuing IAS 34 statements."))
        self._agg_ctx(self.cper, "CMPP_OPEN", "CMPP_MOV", "CMPP_CLOSE", cmp_ps_eq_fys, have_open)
        derive = (not self.cpos.present and self.cper.present and self.cper.avail.get(("BS", "close"))
                  and (not c.interim or (c.cmp_pos_date is not None and c.cmp_end is not None and c.cmp_pos_date == c.cmp_end)))
        if derive:                       # comparative position = closing position of the comparative period
            self.cpos.present = True
            for k in self.keys:
                self.cpos.agg[k] = Agg(close=self.cper.agg[k].close)
            self.cpos.avail[("BS", "close")] = True
            self.cpos.avail[("PL", "close")] = self.cper.avail.get(("PL", "close"), False)

    # ---- data-quality exceptions ---------------------------------------------------------
    def quality_checks(self) -> None:
        c, cur = self.cfg, self.cur
        fname = Path(cur.path).name
        if cur.kind == "journal":
            groups: Dict[Any, List[Line]] = defaultdict(list)
            for l in cur.lines:
                gk = l.ref.strip() or f"{l.date}|{l.desc.strip()}"
                groups[gk].append(l)
            for gk, ls in groups.items():
                d = sum((l.dr or D0) - (l.cr or D0) for l in ls)
                if abs(d) > TOL:
                    self.exceptions.append(exc("High", "Unbalanced journal", f"Journal {gk} is out of balance by {d:,.3f} "
                                               f"(debits {sum((l.dr or D0) for l in ls):,.3f}, credits {sum((l.cr or D0) for l in ls):,.3f}).",
                                               "Correct the source entry; the imbalance flows to the trial balance.", fname, cur.sheet,
                                               ", ".join(str(l.row) for l in ls), ""))
            seen: Dict[tuple, List[Line]] = defaultdict(list)
            for l in cur.lines:
                if (l.dr or l.cr):
                    seen[self.dup_key(l)].append(l)
            for k, ls in seen.items():
                if len(ls) > 1:
                    self.exceptions.append(exc("Medium", "Possible duplicate", f"{len(ls)} lines share date, narrative and amount: '{ls[0].desc.strip()}' "
                                               f"{(ls[0].dr or ls[0].cr):,.3f} (rows {', '.join(str(x.row) for x in ls)}). Not removed.",
                                               "Confirm whether these are genuine repeats; delete nothing automatically.", fname, cur.sheet,
                                               ", ".join(str(x.row) for x in ls), ls[0].key))
            pre = [l for l in cur.lines if l.date and l.date < c.start]
            post = [l for l in cur.lines if l.date and l.date > c.end]
            if pre:
                self.exceptions.append(exc("High" if c.pre_treatment.startswith("Exclude") else "Medium", "Out-of-period: before period start",
                                           f"{len(pre)} line(s) dated before {fmt_d(c.start)} (first row {pre[0].row}). Treatment: {c.pre_treatment}.",
                                           "Confirm the journal is a complete ledger back to the last closed position."))
            if post:
                self.exceptions.append(exc("High", "Out-of-period: after reporting date", f"{len(post)} line(s) dated after {fmt_d(c.end)} (first row {post[0].row}). Excluded from the period.",
                                           "Review as possible adjusting / non-adjusting events (IAS 10)."))
            if sum(1 for l in cur.lines if (l.dr or l.cr)) and any(re.search(r"closing entr|year[- ]end clos|transfer to retained|income summary|transfer to profit", l.desc, re.I) for l in cur.lines):
                self.exceptions.append(exc("High", "Possible closing entries", "A narrative suggests year-end closing entries are inside the period; profit or loss may be distorted.",
                                           "Exclude closing entries or supply the pre-closing ledger."))
            td, tc = sum((l.dr or D0 for l in cur.lines), D0), sum((l.cr or D0 for l in cur.lines), D0)
            if abs(td - tc) > TOL:
                self.exceptions.append(exc("High", "Debits do not equal credits", f"Total debits {td:,.3f} vs credits {tc:,.3f}.", "", fname, cur.sheet))
        elif cur.kind == "tb":
            dup = defaultdict(int)
            for t in cur.tbrows:
                dup[kn(tb_key(t)[0])] += 1
            for k, n in dup.items():
                if n > 1:
                    self.exceptions.append(exc("Medium", "Duplicate account in trial balance", f"Account '{k}' appears {n} times; amounts are added together.",
                                               "Confirm.", fname, cur.sheet, "", k))
            if "open" in cur.roles and "mov" in cur.roles and "close" in cur.roles:
                for t in cur.tbrows:
                    o = t.vals.get(("open", "dr"), D0) - t.vals.get(("open", "cr"), D0)
                    m = t.vals.get(("mov", "dr"), D0) - t.vals.get(("mov", "cr"), D0)
                    cl = t.vals.get(("close", "dr"), D0) - t.vals.get(("close", "cr"), D0)
                    if abs(o + m - cl) > TOL:
                        self.exceptions.append(exc("High", "Opening + movement <> closing", f"Account {t.code or t.name}: opening {o:,.3f} + movement {m:,.3f} = {o + m:,.3f}, closing per file {cl:,.3f}.",
                                                   "Resolve in the source.", fname, cur.sheet, t.row, t.code or t.name))
        # opening / commencement evidence
        if c.commenced and cur.kind == "journal":
            first = min((l for l in cur.lines if l.date), key=lambda l: (l.date, l.row), default=None)
            cd = c.commencement_date
            ok_pre = not any(l.date and l.date < c.start for l in cur.lines)
            ok_first = bool(first and self.mapping.get(first.key, {}).get("cap") in ("EQ_CAPITAL", "CASH_BANK", "CASH_HAND") and
                            (cd is None or first.date >= cd))
            ok_date = bool(cd and c.start <= cd <= c.end)
            ok_cap = any(self.mapping.get(l.key, {}).get("cap") == "EQ_CAPITAL" and (l.cr or D0) > 0 for l in cur.lines)
            self.commencement_support = [
                ("Commencement date supplied and inside the reporting period", ok_date),
                ("No ledger entries dated before the period", ok_pre),
                ("First ledger entry is an owner/capital introduction or cash/bank receipt", ok_first),
                ("A credit to a capital account exists in the period", ok_cap)]
        elif c.commenced:
            self.commencement_support = [("Commencement date supplied and inside the reporting period",
                                          bool(c.commencement_date and c.start <= c.commencement_date <= c.end)),
                                         ("Trial balance basis supports commencement (no prior-period retained earnings or reserves)",
                                          all(not (self.mapping.get(k, {}).get("cap") in ("EQ_RE", "EQ_RES_LEGAL", "EQ_RES_OTHER") and (self.cx.agg[k].close or D0) != 0)
                                              for k in self.keys))]
        # unusual balances
        for k in self.keys:
            cap = self.mapping[k]["cap"]
            cl = self.cx.agg[k].close
            if cap and cl is not None and cl != 0 and kind_of(cap) == "BS":
                side = CAP[cap]["side"]
                if (side == "Dr" and cl < 0) or (side == "Cr" and cl > 0):
                    self.exceptions.append(exc("Medium", "Unusual balance", f"'{self.keys[k]['desc']}' ({k}) has a {'credit' if cl < 0 else 'debit'} balance of {abs(cl):,.3f}, "
                                               f"opposite to its normal {side} side.", "Confirm classification (e.g. overdraft, advance) and mapping.", "", "", "", k))
        # requirements for incomplete data
        if self.opening_status == "NOT_PROVIDED":
            self.needs.append("Opening trial balance as at " + fmt_d(c.start - dt.timedelta(days=1)) + " (or the ledger from the last closed position), or "
                              "confirmation that the entity commenced during the period. Required for closing position, statement of changes in equity, "
                              "statement of cash flows and all roll-forward notes.")
        if self.post_closing:
            self.needs.append("The input is a POST-CLOSING trial balance: income and expense accounts are nil, so profit or loss for the period cannot be recovered. "
                              "Supply the pre-closing (adjusted) trial balance, the general ledger/journal for the period, or the profit or loss ledger accounts.")
        if self.cur_basis == "closing" and not self.cx.avail.get(("PL", "mov")) and not self.post_closing:
            self.needs.append("Performance for the period cannot be isolated from a closing trial balance that starts mid-year: supply the trial balance as at the "
                              "day before the period start.")
        if self.cur_basis == "closing" and self.opening_status == "NOT_PROVIDED":
            self.needs.append("A closing trial balance alone is insufficient to derive cash flows: supply the opening trial balance and, for investing and "
                              "financing detail, a fixed-asset movement schedule and any loan / lease schedule.")
        if not self.cper.present:
            self.needs.append("Comparative period information (prior-year / prior interim period trial balance with its opening balances) - optional; comparatives are shown as 'Not provided'.")
        if not self.cpos.present:
            self.needs.append("Comparative statement of financial position (" + ("trial balance at the preceding financial year-end" if self.cfg.interim else "prior year-end trial balance") + ") - optional.")

    @staticmethod
    def dup_key(l: Line) -> tuple:
        return (l.date, re.sub(r"\s+", " ", l.desc.strip().lower()), l.dr or D0, l.cr or D0)

    def classify_counterparts(self) -> None:
        """Revenue disaggregation helper: the class of the counter-entry posted in the same journal."""
        cur = self.cur
        if cur.kind != "journal":
            return
        groups: Dict[Any, List[Line]] = defaultdict(list)
        for l in cur.lines:
            groups[(l.ref.strip() or l.desc.strip(), l.date)].append(l)
        for ls in groups.values():
            for l in ls:
                if self.mapping.get(l.key, {}).get("cap") != "REV":
                    continue
                amt = l.cr or l.dr or D0
                opp = [o for o in ls if o is not l and ((o.dr or D0) == amt if (l.cr or D0) > 0 else (o.cr or D0) == amt) and o.key]
                if len(opp) == 1:
                    cap = self.mapping.get(opp[0].key, {}).get("cap", "")
                    l.cp = "Cash and bank" if cap in CASH_CAPS else ("Trade receivables" if cap == "TRADE_REC" else "Other")
                else:
                    l.cp = "Unspecified"


# ----------------------------------------------------------------------------------------------
# 6. WORKBOOK INFRASTRUCTURE
# ----------------------------------------------------------------------------------------------
def put(ws, ref: str, v: Any = None, font: Font = F_BASE, fill: Optional[PatternFill] = None, fmt: Optional[str] = None,
        al: Optional[Alignment] = None, border: Optional[Border] = None):
    c = ws[ref]
    if v is not None:
        c.value = v
    c.font = font
    if fill:
        c.fill = fill
    if fmt:
        c.number_format = fmt
    if al:
        c.alignment = al
    if border:
        c.border = border
    return c


def widths(ws, spec: Dict[str, float]) -> None:
    for k, v in spec.items():
        ws.column_dimensions[k].width = v


def hdr_row(ws, row: int, labels: Sequence[str], start_col: int = 1) -> None:
    for i, t in enumerate(labels):
        put(ws, f"{CL(start_col + i)}{row}", t, F_HDR, FILL_HDR, al=Alignment(wrap_text=True, vertical="center", horizontal="center"))
    ws.row_dimensions[row].height = 30


class Ctx:
    """Formula factory for one column context of the 'Trial balance' sheet.  fx() returns None when the
    requested component is not available - callers then print 'Not provided' (never a silent zero)."""

    def __init__(self, bk: "Book", name: str, cols: Dict[str, str], avail: Dict[Tuple[str, str], bool]):
        self.bk, self.name, self.cols, self.avail = bk, name, cols, avail

    def _ok(self, comp: str, kinds: set) -> bool:
        return comp in self.cols and all(self.avail.get((k, comp), False) for k in kinds)

    def _rng(self, col: str) -> str:
        return f"'Trial balance'!${col}${self.bk.tb_r1}:${col}${self.bk.tb_r2}"

    def fx(self, comp: str, caps: Sequence[str], neg: bool = False) -> Optional[str]:
        req = list(caps)
        if not self._ok(comp, {kind_of(c) for c in req}):
            return None                                  # information not available: never a silent zero
        caps = [c for c in req if c in self.bk.caps_present]
        if not caps:
            return "0"                                   # no such accounts in the ledger: nil
        col = self.cols[comp]
        terms = "+".join(f'SUMIFS({self._rng(col)},{self._rng("D")},"{c}")' for c in caps)
        return f"-({terms})" if neg else f"({terms})"

    def fxk(self, comp: str, keys: Sequence[str], neg: bool = False) -> Optional[str]:
        kinds = {self.bk.m.kind(k) or "BS" for k in keys}
        if not self._ok(comp, kinds):
            return None
        col = self.cols[comp]
        terms = "+".join(f'SUMIFS({self._rng(col)},{self._rng("A")},{xq(k)})' for k in keys)
        return f"-({terms})" if neg else f"({terms})"


class NullCtx(Ctx):
    def __init__(self, bk: "Book"):
        super().__init__(bk, "none", {}, {})

    def fx(self, comp, caps, neg=False):
        return None

    def fxk(self, comp, keys, neg=False):
        return None


@dataclass
class ColCtx:
    pos: Ctx          # closing-balance context for this column (current: CUR; comparative: comparative position)
    per: Ctx          # flow / opening context for this column (current: CUR; comparative: comparative period)


def comb(*fs: Optional[str]) -> Optional[str]:
    return None if any(f is None for f in fs) else "(" + "+".join(fs) + ")"


def sub(a: Optional[str], b: Optional[str]) -> Optional[str]:
    return None if a is None or b is None else f"({a}-{b})"


def neg(f: Optional[str]) -> Optional[str]:
    return None if f is None else f"-({f})"


OPTS = {
    "compliance": ["Not confirmed", "Confirmed by preparer"],
    "ccy": ["Not confirmed", "OMR confirmed as functional currency"],
    "going": ["Not assessed", "Assessed - no material uncertainty", "Assessed - material uncertainty exists"],
    "rev_timing": ["Not determined", "At a point in time - on delivery to, or collection by, the customer", "Over time", "Other (describe in the text field)"],
    "inv_cost": ["Not determined", "First-in, first-out (FIFO)", "Weighted average cost", "Specific identification", "Other (describe in the text field)"],
    "nrv": ["Not assessed", "Assessed - no write-down required", "Assessed - write-down recorded in ledger", "Assessed - write-down required but not yet recorded"],
    "ppe_method": ["Not determined", "Straight-line", "Reducing balance", "Units of production"],
    "lease": ["Not assessed", "IFRS 16 applied - right-of-use asset and lease liability recognised", "Short-term lease exemption applied",
              "Low-value asset exemption applied", "No lease arrangements - confirmed"],
    "ecl": ["Not assessed", "Assessed - no allowance required", "Assessed - allowance recorded in ledger", "Assessed - allowance required but not yet recorded"],
    "emp": ["Not assessed", "Employees with end-of-service obligations", "No employees - confirmed", "Employees without end-of-service obligations - confirmed"],
    "fx": ["Not assessed", "Foreign currency transactions exist", "No foreign currency transactions - confirmed"],
    "vat": ["Not assessed", "VAT-registered", "Not VAT-registered - confirmed"],
    "cfint": ["Not determined", "Interest paid: operating; interest and dividends received: operating",
              "Interest and dividends paid: financing; interest and dividends received: investing"],
    "oci": ["Not assessed", "No OCI items - confirmed", "OCI items exist - record in ledger"],
    "rp": ["Not assessed", "No related-party transactions or balances - confirmed", "Related-party transactions exist - see schedule"],
    "cc": ["Not assessed", "None - confirmed", "Exist - described in the text field"],
    "ev": ["Not assessed", "No events identified - confirmed", "Events identified - described in the text field"],
    "std": ["", "Not relevant", "Relevant - no material impact", "Relevant - impact to be disclosed"],
    "taxsrc": ["Tax working sheet", "Manual entry (rows below)"],
    "taxm": ["Not selected", "Annual computation (tax on taxable profit)", "Interim - estimated average annual effective rate (IAS 34.30(c))"],
    "dta": ["Not assessed", "Yes - recovery against probable future taxable profit is supported", "No - deferred tax asset not recognised"],
}
MISSING_VALUES = ('""', '"Not assessed"', '"Not determined"', '"Not confirmed"')


class Book:
    """Holds the workbook, the cell-address registry and the shared state for all sheet builders."""

    def __init__(self, model: Model):
        self.m = model
        self.cfg = model.cfg
        self.wb = openpyxl.Workbook()
        self.wb.remove(self.wb.active)
        self.is_j = model.cur.kind == "journal"
        self.has_src_tb = bool(model.src_tb)
        self.ws: Dict[str, Any] = {}
        for n in SHEETS:
            if n == "Journal" and not self.is_j:
                continue
            if n == "Source TB" and not self.has_src_tb:
                continue
            self.ws[n] = self.wb.create_sheet(n)
        self.caps_present = {m["cap"] for m in model.mapping.values() if m["cap"]}
        self.inp: Dict[str, str] = {}
        self.inp_row: Dict[str, int] = {}
        self.anchor: Dict[Tuple[str, str], int] = {}           # (note key, anchor) -> row on Notes
        self.av: Dict[Tuple[str, int, str], bool] = {}         # (sheet, row, col) -> numeric value available
        self.perf: Dict[str, int] = {}
        self.soce: Dict[str, int] = {}
        self.sfp: Dict[str, int] = {}
        self.cf: Dict[str, int] = {}
        self.note_head: Dict[str, str] = {}
        self.stmt_note_cells: List[Tuple[str, str]] = []       # (sheet, range) for the invalid-note-reference check
        self.checks: List[dict] = []
        self.needs = list(model.needs)
        self.py: Dict[str, Optional[Decimal]] = {}
        self.err_ranges: List[Tuple[str, str]] = []
        n = len(model.keys)
        self.tb_r1, self.tb_r2 = 6, 5 + max(n, 1)
        self.tb_tot = self.tb_r2 + 1
        self.nj = len(model.cur.lines) if self.is_j else 0
        self.j_r1, self.j_r2 = 6, 5 + max(self.nj, 1)
        self.n_map = max(n, 1)
        self.map_r2 = 5 + self.n_map
        self.j_tot = self.j_r2 + 2
        self.stb_r2 = 5 + max(len(model.src_tb), 1)
        self.cap_codes = f"Registers!$J$6:$J${5 + len(CAPTIONS)}"
        self.links: List[tuple] = []
        self.last_link = None
        self.rf: List[dict] = []
        self.build_contexts()
        self.assign_notes()

    # ---- contexts -------------------------------------------------------------------------
    def build_contexts(self) -> None:
        m = self.m
        cur = Ctx(self, "CUR", dict(open="G", movdr="H", movcr="I", mov="J", close="K"), m.cx.avail)
        cpos = Ctx(self, "CMP_POS", dict(close="L"), m.cpos.avail) if m.cpos.present else NullCtx(self)
        cper = Ctx(self, "CMP_PER", dict(open="M", mov="N", close="O"), m.cper.avail) if m.cper.present else NullCtx(self)
        self.cur_c = ColCtx(cur, cur)
        self.cmp_c = ColCtx(cpos, cper)
        self.cols = {"C": self.cur_c, "D": self.cmp_c}

    def has(self, *caps: str) -> bool:
        return any(c in self.caps_present for c in caps)

    # ---- note register --------------------------------------------------------------------
    def assign_notes(self) -> None:
        h = self.has
        reg = [("ENTITY", "Reporting entity and principal activities", "IAS 1.51, 138", "Policies", True),
               ("BASIS", "Basis of preparation", "IAS 1.16, 25-26; IAS 34.19; IAS 21.9", "Policies", True),
               ("STDS", "New and amended Standards", "IAS 8.28-31", "Policies", True),
               ("POLICIES", "Material accounting policy information", "IAS 1.117", "Policies", True),
               ("JUDG", "Significant judgements and sources of estimation uncertainty", "IAS 1.122, 125", "Policies", True),
               ("REV", "Revenue from contracts with customers", "IFRS 15.113-115", "Notes", h("REV")),
               ("COS", "Cost of sales", "IAS 1.99; IAS 2.36", "Notes", h(*COS_CAPS)),
               ("OPEX", "Operating expenses", "IAS 1.99-105", "Notes", h(*OPEX_CAPS)),
               ("OTHINC", "Other income", "IAS 1.97", "Notes", h("OTH_INC")),
               ("FIN", "Finance income and finance costs", "IFRS 7.20", "Notes", h("FIN_INC", "FIN_COST")),
               ("PPE", "Property and equipment", "IAS 16.73-79", "Notes", h("PPE_COST", "PPE_AD", "OPEX_DEPR")),
               ("LEASE", "Leases", "IFRS 16.51-60", "Notes", h("ROU_ASSET", "LEASE_NC", "LEASE_C")),
               ("INV", "Inventories", "IAS 2.36", "Notes", h("INV", "INV_ALLOW")),
               ("REC", "Trade and other receivables", "IFRS 7.35A-38; IFRS 15.116", "Notes", h("TRADE_REC", "ECL_ALLOW", "OTH_REC", "VAT_REC", "ECL_EXP")),
               ("PREP", "Prepayments", "IAS 1.54(h)", "Notes", h("PREPAY")),
               ("CASH", "Cash and cash equivalents", "IAS 7.45-48", "Notes", True),
               ("PAY", "Trade and other payables", "IAS 1.54(k)", "Notes", h("TRADE_PAY", "ACCRUALS", "OTH_PAY", "VAT_PAY")),
               ("EMP", "Employee benefits", "IAS 19.51, 135-137", "Notes", h("EMP_BEN")),
               ("BORR", "Borrowings", "IFRS 7.7; IAS 7.44A", "Notes", h("BORR_NC", "BORR_C")),
               ("PROV", "Provisions", "IAS 37.84-85", "Notes", h("PROV")),
               ("EQUITY", self.cfg.form["cap"].replace("'s", "'s").split(" ")[0] + " " + "equity", "IAS 1.78(e), 79", "Notes", True),
               ("TAX", "Income tax", "IAS 12.79-81; IAS 34.30(c)", "Notes", True),
               ("RP", "Related party transactions and balances", "IAS 24.13-24", "Notes", True),
               ("COMMIT", "Commitments", "IAS 16.74(c); IFRS 16.60; IAS 1.112(c)", "Notes", True),
               ("CONT", "Contingencies", "IAS 37.86", "Notes", True),
               ("EVENTS", "Events after the reporting period and authorisation for issue", "IAS 10.17-21", "Notes", True),
               ("FINRISK", "Financial risk management", "IFRS 7.31-42; IAS 34.15B(k)", "Notes", True)]
        self.reg: List[dict] = []
        n = 0
        for key, title, std, sheet, inc in reg:
            if not inc:
                continue
            n += 1
            self.reg.append(dict(no=n, key=key, title=title, std=std, sheet=sheet, head="", total=""))
        self.eq_title = {"Sole proprietorship / establishment": "Owner's equity", "Partnership": "Partners' equity",
                         "Branch of a foreign company": "Head office equity"}.get(self.cfg.legal_form, "Share capital, reserves and retained earnings")
        for r in self.reg:
            if r["key"] == "EQUITY":
                r["title"] = self.eq_title
        self.note_keys = {r["key"] for r in self.reg}

    def note_no_f(self, key: str) -> str:
        """Excel formula returning the note number from the single register - or the text INVALID."""
        return f'IFERROR(INDEX(Registers!$A$6:$A$40,MATCH("{key}",Registers!$B$6:$B$40,0)),"INVALID")'

    # ---- input registry --------------------------------------------------------------------
    def iv(self, key: str, label: str) -> str:
        """Excel expression: the input, or a visible '[Input required: ...]' placeholder."""
        r = self.inp[key]
        cond = ",".join(f"{r}={v}" for v in MISSING_VALUES)
        return f'IF(OR({cond}),"[Input required: {label}]",{r})'

    def missing(self, key: str) -> str:
        r = self.inp[key]
        return "OR(" + ",".join(f"{r}={v}" for v in MISSING_VALUES) + ")"

    def isv(self, key: str, value: str) -> str:
        return f'({self.inp[key]}={xq(value)})'


# ----------------------------------------------------------------------------------------------
# 7. SUPPORTING SHEETS: Inputs, Registers, Mapping, Journal, Source TB, Trial balance
# ----------------------------------------------------------------------------------------------
def sheet_title(ws, title: str, sub: str = "", entity_ref: str = "") -> None:
    put(ws, "A1", title, F_TITLE)
    put(ws, "A2", ("=" + entity_ref + '&"  |  ' + sub + '"') if entity_ref else sub, F_SUB)


def build_inputs(bk: Book) -> None:
    ws, m, c = bk.ws["Inputs"], bk.m, bk.cfg
    put(ws, "A1", "Reporting inputs and preparer decisions", F_TITLE)
    put(ws, "A2", "Blue cells on yellow are INPUTS. Blank = missing information; a typed 0 = confirmed nil. Everything else is a formula.", F_SUB)
    widths(ws, {"A": 6, "B": 54, "C": 58, "D": 22, "E": 16, "F": 70})
    hdr_row(ws, 4, ["Ref", "Item", "Value", "Status", "Required", "Guidance"])
    r = 5
    cnt = [0]
    form = c.form
    fl = dict(rev=bk.has("REV"), inv=bk.has("INV", "INV_ALLOW"), ppe=bk.has("PPE_COST", "PPE_AD", "OPEX_DEPR"), rec=bk.has("TRADE_REC", "OTH_REC", "ECL_ALLOW"),
              staff=bk.has("OPEX_STAFF", "EMP_BEN"), rent=bk.has("OPEX_RENT", "ROU_ASSET", "LEASE_NC", "LEASE_C"), vat=bk.has("VAT_REC", "VAT_PAY"),
              company=form["company"], interim=c.interim)

    def section(title: str) -> None:
        nonlocal r
        put(ws, f"A{r}", None, F_BOLD, FILL_SEC)
        put(ws, f"B{r}", title, F_BOLD, FILL_SEC)
        for col in "CDEF":
            put(ws, f"{col}{r}", None, F_BOLD, FILL_SEC)
        r += 1

    def item(key: str, label: str, value: Any = None, kind: str = "text", req: bool = False, guide: str = "", opts: Optional[List[str]] = None,
             prefilled: bool = False) -> None:
        nonlocal r
        bk.inp[key] = f"Inputs!$C${r}"
        bk.inp_row[key] = r
        cnt[0] += 1
        put(ws, f"A{r}", f"I{cnt[0]:02d}", F_NOTE)
        put(ws, f"B{r}", label, F_BASE, al=WRAP)
        cell = put(ws, f"C{r}", value, F_INPUT, FILL_IN, al=WRAP)
        if kind == "date":
            cell.number_format = DATE_FMT
        elif kind == "num":
            cell.number_format = NUM_FMT
        if opts:
            setname = next(k for k, v in OPTS.items() if v is opts)
            dv = DataValidation(type="list", formula1=f"=Registers!$R${bk.list_row[setname]}:$R${bk.list_row[setname] + len(opts) - 1}", allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(cell)
        put(ws, f"E{r}", "Yes" if req else "No", F_BASE)
        miss = ",".join(f"$C{r}={v}" for v in MISSING_VALUES)
        if prefilled:
            put(ws, f"D{r}", "Provided (from run settings)", F_BASE)
        else:
            put(ws, f"D{r}", f'=IF(OR({miss}),IF($E{r}="Yes","MISSING","Blank"),"Provided")', F_BASE)
        put(ws, f"F{r}", guide, F_NOTE, al=WRAP)
        if len(str(guide)) > 80 or (isinstance(value, str) and len(value) > 60):
            ws.row_dimensions[r].height = 40
        r += 1

    # list helper ranges (for long option lists) on the Registers sheet, column R
    bk.lists, bk.list_row = {}, {}
    lr = 6
    for k in OPTS:
        bk.list_row[k] = lr
        lr += len(OPTS[k]) + 1
    bk.list_last = lr

    def L(k):
        return OPTS[k]

    section("A. Run settings (from the file-selection screen)")
    item("entity", "Entity name", c.entity, req=True, prefilled=True)
    item("legal_form", "Legal form (drives equity terminology)", c.legal_form, prefilled=True)
    item("framework", "Reporting framework", c.framework, prefilled=True, guide="Interim periods under IAS 34 follow different presentation, comparative and disclosure rules.")
    item("period_type", "Period type", c.period_type, prefilled=True)
    item("start", "Reporting period start", c.start, "date", prefilled=True)
    item("end", "Reporting date (period end)", c.end, "date", prefilled=True, guide="Closing financial position is measured at this date; performance covers start to end.")
    item("fy_start", "Financial year start", c.fy_start, "date", prefilled=True)
    item("cmp_pos_date", "Comparative position date", (c.cmp_pos_date or (c.fy_start - dt.timedelta(days=1))), "date", prefilled=True,
         guide="Annual: prior year-end. IAS 34.20(a): end of the immediately preceding financial year.")
    cs = c.cmp_start or shift_year(c.start, -1)
    ce = c.cmp_end or shift_year(c.end, -1)
    item("cmp_start", "Comparative period start", cs, "date", prefilled=True, guide="IAS 34.20(b)-(d): comparable interim period of the preceding financial year.")
    item("cmp_end", "Comparative period end", ce, "date", prefilled=True)
    item("route", "Input route", "General ledger / journal" if bk.is_j else f"Trial balance ({'closing' if m.cur_basis == 'closing' else 'period-movement'})", prefilled=True)
    item("source", "Source file / worksheet", f"{Path(m.cur.path).name} / {m.cur.sheet}", prefilled=True)
    item("opening_status", "Opening balances", {"SUPPLIED": "Supplied from source data", "NIL_CONFIRMED": "Nil - commencement during the period confirmed by preparer",
                                                 "NOT_PROVIDED": "NOT PROVIDED"}[m.opening_status], prefilled=True,
         guide="Never assumed. Nil opening balances are used only if commencement is confirmed AND the records support it (see Checks).")
    item("commence", "Commencement date (if the entity started during the period)", c.commencement_date, "date", prefilled=True)
    item("pre_treat", "Entries dated before the period start", c.pre_treatment, prefilled=True)
    item("generated", "Workbook generated", dt.datetime.now().strftime("%d-%b-%Y %H:%M"), prefilled=True)
    item("currency", "Currency / rounding", "OMR, three decimals", prefilled=True)
    pl = period_phrase(c, c.start, c.end)
    item("lbl_period", "Label: current period", pl, prefilled=True)
    item("lbl_pos", "Label: current position", f"{fmt_d(c.end)}", prefilled=True)
    item("lbl_cpos", "Label: comparative position", fmt_d(c.cmp_pos_date or (c.fy_start - dt.timedelta(days=1))), prefilled=True)
    item("lbl_cper", "Label: comparative period", period_phrase(c, cs, ce), prefilled=True)

    section("B. Entity")
    item("cr_no", "Commercial registration number", None, req=True, guide="Ministry of Commerce, Industry and Investment Promotion record.")
    item("address", "Registered office address", None, req=True)
    item("activities", "Principal activities", None, req=True, guide="Describe the trading activity. Not inferred from the ledger.")
    item("owner_party", "Owner / parent / ultimate controlling party", None, req=True, guide="IAS 24.13.")

    section("C. Basis of preparation")
    item("compliance", "IFRS compliance confirmed by preparer?", "Not confirmed", req=True, opts=L("compliance"),
         guide="Leave as 'Not confirmed' until the disclosure checklist is complete and all INCOMPLETE items on Checks are cleared. A balancing workbook does not establish compliance.")
    item("ccy", "Functional currency (IAS 21.9-12)", "Not confirmed", req=True, opts=L("ccy"))
    item("going", "Going concern assessment (IAS 1.25-26)", "Not assessed", req=True, opts=L("going"))
    item("going_text", "Going concern - basis / material uncertainty description", None, guide="Required if a material uncertainty exists.")
    item("annual_ref", "Latest annual financial statements referred to (interim only)", None, req=fl["interim"], guide="IAS 34.6, 15.")
    item("seasonality", "Seasonality or cyclicality of operations (interim only)", None, req=fl["interim"], guide="IAS 34.16A(b).")
    item("tax_interim", "Interim tax: estimated average annual effective rate and basis (interim only)", None, req=fl["interim"], guide="IAS 34.30(c). Do not use a default rate.")

    section("D. Accounting-policy choices (never inferred)")
    item("rev_timing", "Revenue: timing of recognition (IFRS 15.31-38)", "Not determined", req=fl["rev"], opts=L("rev_timing"))
    item("rev_text", "Revenue: delivery terms, returns, discounts, customer deposits", None, guide="Confirm cut-off, returns, discounts and amounts collected on behalf of third parties.")
    item("inv_cost", "Inventories: cost formula (IAS 2.23-27)", "Not determined", req=fl["inv"], opts=L("inv_cost"), guide="The ledger does not reveal the cost formula.")
    item("inv_text", "Inventories: description if 'Other'", None)
    item("stock_count", "Inventories: stock-count date and result", None, req=fl["inv"], guide="Date of the physical count and reconciliation to the ledger (IAS 2.9, 34).")
    item("nrv", "Inventories: NRV / stock-count assessment (IAS 2.28-33)", "Not assessed", req=fl["inv"], opts=L("nrv"),
         guide="If a write-down is required, post it in the ledger and re-run. Until then the inventory total is provisional.")
    item("ppe_method", "Property and equipment: depreciation method (IAS 16.60-62)", "Not determined", req=fl["ppe"], opts=L("ppe_method"))
    item("ppe_lives", "Property and equipment: useful lives by class (years)", None, req=fl["ppe"], guide="Management estimate - see the indicative analytical check next to this row on 'Preparer guide'.")
    item("ppe_resid", "Property and equipment: residual values / impairment indicators", None, req=fl["ppe"])
    item("lease", "Premises and equipment leases (IFRS 16.5, 22)", "Not assessed", req=fl["rent"], opts=L("lease"),
         guide="Obtain the lease. A monthly payment frequency does not establish the lease term.")
    item("lease_text", "Leases: terms, term end, renewal options, exemption elected", None)
    item("ecl", "Receivables: ECL assessment (IFRS 9.5.5.15)", "Not assessed", req=fl["rec"], opts=L("ecl"), guide="Until assessed, receivables are shown before any ECL allowance and flagged provisional.")
    item("ecl_text", "Receivables: ECL method, ageing basis and forward-looking information", None)
    item("ageing", "Receivables: ageing analysis and concentration of credit risk", None, req=fl["rec"], guide="IFRS 7.35M, 34(c); ageing and principal debtors are not derivable from a trial balance.")
    item("emp", "Employee benefits (IAS 19)", "Not assessed", req=fl["staff"], opts=L("emp"))
    item("emp_text", "Employee benefits: end-of-service / social insurance basis", None, guide="Confirm applicable Omani labour and social-protection legislation and whether an actuarial valuation is needed (IAS 19.67).")
    item("fx", "Foreign currency transactions (IAS 21.21)", "Not assessed", req=True, opts=L("fx"))
    item("vat", "VAT registration (Royal Decree 121/2020)", "Not assessed", req=True, opts=L("vat"), guide="Verify on the Oman Tax Authority portal (tms.taxoman.gov.om).")
    item("tax_status", "Income tax: status, applicable regime and rate basis", None, req=True, guide="Income Tax Law (Royal Decree 28/2009, as amended). Verify current text, status and any exemption on the Oman Tax Authority portal.")
    item("cfint", "Cash flows: classification of interest and dividends (IAS 7.31-34)", "Not determined", req=False, opts=L("cfint"))

    section("E. Tax, other comprehensive income and cash-flow inputs  (blank = outstanding; 0 = confirmed nil)")
    item("tax_src", "Tax amounts source", "Tax working sheet", req=True, opts=L("taxsrc"),
         guide="'Tax working sheet' uses the computation on the Tax working sheet; 'Manual entry' uses the two rows below.")
    item("tax_cur", "Current income tax expense NOT recorded in the ledger (OMR) - manual entry", None, "num", req=False,
         guide="Enter the assessed charge. This is never computed from accounting profit with a default rate. Added to profit or loss and to income tax payable.")
    item("tax_def", "Deferred tax expense/(credit) NOT recorded in the ledger (OMR) - manual entry", None, "num", req=False, guide="Positive = expense (increases deferred tax liability).")
    item("oci", "Other comprehensive income items", "Not assessed", req=True, opts=L("oci"))
    item("fx_effect", "Effect of exchange-rate changes on cash (OMR)", None, "num", req=False, guide="Blank = not assessed; 0 = none. Shown separately in the cash-flow statement (IAS 7.28).")

    section("F. Related parties, commitments, contingencies and subsequent events (a silent ledger is NOT evidence of nil)")
    item("rp", "Related party transactions and balances (IAS 24)", "Not assessed", req=True, opts=L("rp"))
    item("kmp", "Key management personnel compensation (IAS 24.17)", None, guide="Amount and categories, or confirm none.")
    item("commit", "Commitments (capital, lease, purchase)", "Not assessed", req=True, opts=L("cc"))
    item("commit_text", "Commitments - description and amounts", None)
    item("cont", "Contingent liabilities and assets (IAS 37)", "Not assessed", req=True, opts=L("cc"))
    item("cont_text", "Contingencies - description and estimate", None)
    item("events", "Events after the reporting period (IAS 10)", "Not assessed", req=True, opts=L("ev"))
    item("events_text", "Events - description, adjusting / non-adjusting, estimated effect", None)
    item("auth_date", "Date financial statements authorised for issue", None, "date", req=True, guide="IAS 10.17.")
    item("authoriser", "Authorised by (name / body)", None, req=True)
    item("judgements", "Other significant judgements and estimation uncertainty identified by management", None, guide="IAS 1.122, 125.")

    section("G. Related-party schedule (feeds the related-party note)")
    put(ws, f"B{r}", "Name | Relationship | Nature of transaction | Amount for the period (OMR) | Balance at period end Dr/(Cr) (OMR)", F_NOTE)
    r += 1
    bk.rp_rows = []
    for i in range(5):
        for j, col in enumerate("BCDEF"):
            pass
        bk.rp_rows.append(r)
        # five fields per row use columns B..F (name, relationship, nature, amount, balance)
        for col in "BCDEF":
            put(ws, f"{col}{r}", None, F_INPUT, FILL_IN, al=WRAP)
        ws[f"E{r}"].number_format = NUM_FMT
        ws[f"F{r}"].number_format = NUM_FMT
        r += 1
    section("H. Standards assessment (register compiled " + STANDARDS_REGISTER_DATE + ")")
    put(ws, f"B{r}", "Standard / amendment", F_BOLD)
    put(ws, f"C{r}", "Preparer assessment of impact", F_BOLD)
    put(ws, f"D{r}", "Status", F_BOLD)
    r += 1
    bk.std_rows = []
    for s in bk.m.standards:
        bk.std_rows.append((r, s))
        put(ws, f"B{r}", s["name"], F_BASE, al=WRAP)
        cell = put(ws, f"C{r}", None, F_INPUT, FILL_IN)
        dv = DataValidation(type="list", formula1=f"=Registers!$R${bk.list_row['std']}:$R${bk.list_row['std'] + len(OPTS['std']) - 1}", allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(cell)
        put(ws, f"D{r}", f'=IF($C{r}="","MISSING","Provided")', F_BASE)
        put(ws, f"E{r}", "Yes", F_BASE)
        put(ws, f"F{r}", f"Effective for annual periods beginning on or after {fmt_d(dt.date.fromisoformat(s['effective']))}. " + s["relevance"]
            + ("" if s.get("verified") else "  [Effective date NOT re-verified - confirm on ifrs.org]"), F_NOTE, al=WRAP)
        ws.row_dimensions[r].height = 40
        r += 1

    section("I. Status flags (formulas - do not overwrite)")
    flags_start = r

    def flag(key: str, label: str, f: str, guide: str = "") -> None:
        nonlocal r
        bk.inp[key] = f"Inputs!$C${r}"
        bk.inp_row[key] = r
        put(ws, f"B{r}", label, F_BASE)
        put(ws, f"C{r}", "=" + f, F_BASE)
        put(ws, f"F{r}", guide, F_NOTE, al=WRAP)
        r += 1

    led_c = "TAX_CUR" in bk.caps_present
    led_d = "TAX_DEF" in bk.caps_present
    tc, td, src = bk.inp["tax_cur"], bk.inp["tax_def"], bk.inp["tax_src"]
    twc, twd = f"'Tax working'!$C${TW['cur_new']}", f"'Tax working'!$C${TW['dt_new']}"
    flag("tax_cur_eff", "Current tax amount used (manual or Tax working)", f'IF(LEFT({src},6)="Manual",IF(ISNUMBER({tc}),{tc},""),IF(ISNUMBER({twc}),{twc},""))')
    flag("tax_def_eff", "Deferred tax amount used (manual or Tax working)", f'IF(LEFT({src},6)="Manual",IF(ISNUMBER({td}),{td},""),IF(ISNUMBER({twd}),{twd},""))')
    tc, td = bk.inp["tax_cur_eff"], bk.inp["tax_def_eff"]
    flag("taxc_status", "Current tax status", f'IF({str(led_c).upper()},"Recorded in ledger",IF(ISNUMBER({tc}),IF({tc}=0,"Confirmed nil","Computed / preparer input"),"Outstanding"))')
    flag("taxd_status", "Deferred tax status", f'IF({str(led_d).upper()},"Recorded in ledger",IF(ISNUMBER({td}),IF({td}=0,"Confirmed nil","Computed / preparer input"),"Outstanding"))')
    flag("taxc_amt", "Current tax input amount used (OMR)", f"IF(ISNUMBER({tc}),{tc},0)")
    flag("taxd_amt", "Deferred tax input amount used (OMR)", f"IF(ISNUMBER({td}),{td},0)")
    flag("p_tax", "PROVISIONAL: income tax outstanding", f'OR({bk.inp["taxc_status"]}="Outstanding",{bk.inp["taxd_status"]}="Outstanding")')
    ecl_r, nrv_r = bk.inp["ecl"], bk.inp["nrv"]
    flag("p_ecl", "PROVISIONAL: ECL assessment outstanding", f'AND({str(fl["rec"]).upper()},OR({ecl_r}="",{ecl_r}="Not assessed",ISNUMBER(SEARCH("not yet recorded",{ecl_r}))))')
    flag("p_nrv", "PROVISIONAL: inventory NRV assessment outstanding", f'AND({str(fl["inv"]).upper()},OR({nrv_r}="",{nrv_r}="Not assessed",ISNUMBER(SEARCH("not yet recorded",{nrv_r}))))')
    flag("p_pbt", "Profit before tax is provisional", f'OR({bk.inp["p_ecl"]},{bk.inp["p_nrv"]})')
    flag("p_any", "Any total is provisional", f'OR({bk.inp["p_tax"]},{bk.inp["p_ecl"]},{bk.inp["p_nrv"]})')
    flag("prov_list", "Outstanding items (text)", f'TRIM(IF({bk.inp["p_tax"]},"income tax assessment; ","")&IF({bk.inp["p_ecl"]},"expected credit loss assessment; ","")&IF({bk.inp["p_nrv"]},"inventory net realisable value assessment; ",""))')
    flag("f_open", "Opening position available (TRUE/FALSE)", str(m.opening_status != "NOT_PROVIDED").upper(), "Python decision at generation from the supplied files and commencement confirmation.")
    flag("n_missing", "Required inputs still MISSING (count)", f'COUNTIF($D$5:$D${flags_start - 1},"MISSING")')
    flag("fx_ok", "Foreign-exchange effect on cash assessed", f'OR(ISNUMBER({bk.inp["fx_effect"]}),{bk.inp["fx"]}="No foreign currency transactions - confirmed")')
    ws.freeze_panes = "C5"
    bk.err_ranges.append(("Inputs", f"A1:F{r}"))


def build_registers(bk: Book) -> None:
    ws = bk.ws["Registers"]
    put(ws, "A1", "Registers: note numbers, financial-statement captions and option lists", F_TITLE)
    put(ws, "A2", "ONE note-number register. Statement and note headings look up their numbers here by note key; do not type note numbers elsewhere.", F_SUB)
    hdr_row(ws, 5, ["Note no.", "Key", "Title", "Standard references", "Sheet", "Heading cell", "Total / anchor cell", "Status"])
    for i, rg in enumerate(bk.reg):
        r = 6 + i
        put(ws, f"A{r}", rg["no"], F_BASE)
        put(ws, f"B{r}", rg["key"], F_BASE)
        put(ws, f"C{r}", rg["title"], F_BASE)
        put(ws, f"D{r}", rg["std"], F_BASE)
        put(ws, f"E{r}", rg["sheet"], F_BASE)
        put(ws, f"F{r}", rg["head"], F_BASE)
        put(ws, f"G{r}", rg["total"], F_BASE)
        put(ws, f"H{r}", f'=IF(COUNTIF($A$6:$A$40,A{r})>1,"DUPLICATE NUMBER","OK")', F_BASE)
    hdr_row(ws, 5, ["Caption code", "Caption", "Section", "Normal side", "Note key", "Note no.", "Cash-flow classification"], 10)
    for i, (code, label, sect, side, note, cf) in enumerate(CAPTIONS):
        r = 6 + i
        for j, v in enumerate([code, label, sect, side, note]):
            put(ws, f"{CL(10 + j)}{r}", v, F_BASE)
        put(ws, f"O{r}", f'=IFERROR(INDEX($A$6:$A$40,MATCH(N{r},$B$6:$B$40,0)),"-")', F_BASE)
        put(ws, f"P{r}", cf, F_BASE)
    hdr_row(ws, 5, ["Option lists (feed drop-downs)"], 18)
    for k, row0 in bk.list_row.items():
        for i, o in enumerate(OPTS[k]):
            put(ws, f"R{row0 + i}", o, F_NOTE)
    widths(ws, {"A": 9, "B": 11, "C": 52, "D": 34, "E": 9, "F": 12, "G": 16, "H": 16, "I": 3, "J": 14, "K": 52, "L": 9, "M": 10, "N": 10, "O": 9, "P": 44, "Q": 3, "R": 60})
    bk.cap_codes = f"Registers!$J$6:$J${5 + len(CAPTIONS)}"
    bk.err_ranges.append(("Registers", f"A5:P{5 + len(CAPTIONS)}"))


def build_mapping(bk: Book) -> None:
    ws, m = bk.ws["Mapping"], bk.m
    put(ws, "A1", "Account mapping: source account to financial-statement caption, note and cash-flow class", F_TITLE)
    put(ws, "A2", "Edit column D (caption) and F (Y = approved) for each account.", F_SUB)
    hdr_row(ws, 5, ["Account key", "Source code", "Source description", "FS caption code", "Mapping basis", "Approved (Y/N)", "Caption", "Section",
                    "Note key", "Note no.", "Cash-flow classification", "Status", "Source lines", "Preparer comment"])
    widths(ws, {"A": 22, "B": 14, "C": 38, "D": 16, "E": 40, "F": 12, "G": 44, "H": 9, "I": 10, "J": 8, "K": 40, "L": 28, "M": 9, "N": 40})
    dv = DataValidation(type="list", formula1=f"={bk.cap_codes}", allow_blank=True, showErrorMessage=False)
    ws.add_data_validation(dv)
    dv2 = DataValidation(type="list", formula1='"Y,N"', allow_blank=True)
    ws.add_data_validation(dv2)
    for i, (key, info) in enumerate(m.keys.items()):
        r = 6 + i
        mp = m.mapping[key]
        put(ws, f"A{r}", key, F_BASE)
        put(ws, f"B{r}", info["code"], F_BASE)
        put(ws, f"C{r}", info["desc"], F_BASE)
        put(ws, f"D{r}", mp["cap"] or None, F_INPUT, FILL_IN)
        dv.add(ws[f"D{r}"])
        put(ws, f"E{r}", mp["basis"] + ((" | " + mp["note"]) if mp["note"] else ""), F_NOTE, al=WRAP)
        put(ws, f"F{r}", "Y" if mp["approved"] else None, F_INPUT, FILL_IN)
        dv2.add(ws[f"F{r}"])
        look = lambda col: f'IFERROR(INDEX(Registers!${col}$6:${col}${5 + len(CAPTIONS)},MATCH($D{r},Registers!$J$6:$J${5 + len(CAPTIONS)},0)),"")'
        put(ws, f"G{r}", "=" + look("K"), F_BASE)
        put(ws, f"H{r}", "=" + look("L"), F_BASE)
        put(ws, f"I{r}", "=" + look("N"), F_BASE)
        put(ws, f"J{r}", "=" + look("O"), F_BASE)
        put(ws, f"K{r}", "=" + look("P"), F_BASE)
        put(ws, f"L{r}", f'=IF($D{r}="","Unmapped",IF(ISNA(MATCH($D{r},{bk.cap_codes},0)),"Invalid caption",IF($F{r}="Y","Approved",'
                         f'IF(LEFT($E{r},9)="Ambiguous","Ambiguous - confirm","Suggested - approval pending"))))', F_BASE)
        if bk.is_j:
            put(ws, f"M{r}", f"=COUNTIF(Journal!$K${bk.j_r1}:$K${bk.j_r2},$A{r})", F_BASE)
        else:
            put(ws, f"M{r}", f"=COUNTIF('Source TB'!$G$6:$G${5 + len(m.src_tb)},$A{r})", F_BASE)
        put(ws, f"N{r}", None, F_INPUT, FILL_IN)
    bk.map_r2 = 5 + bk.n_map
    ws.conditional_formatting.add(f"L6:L{bk.map_r2}", FormulaRule(formula=['OR(L6="Unmapped",L6="Invalid caption",L6="Ambiguous - confirm")'], fill=FILL_FAIL))
    ws.freeze_panes = "B6"
    bk.err_ranges.append(("Mapping", f"A6:M{bk.map_r2}"))


def build_journal(bk: Book) -> None:
    ws, m, c = bk.ws["Journal"], bk.m, bk.cfg
    cur = m.cur
    put(ws, "A1", "Source journal / general ledger lines (original values preserved)", F_TITLE)
    put(ws, "A2", f"Source: {Path(cur.path).name} / {cur.sheet}. Columns A-J are as supplied. Column K is the account assigned to each line (INPUT - edit to correct); columns M onward are formulas.", F_SUB)
    heads = ["Source row", "Date (source)", "Reference (source)", "Particulars (source)", "Account code (source)", "Account name (source)", "Debit (source)",
             "Credit (source)", "Signed amount (source)", "Entry type (source)", "Assigned account key", "Classification basis", "Debit used", "Credit used",
             "Bucket", "FS caption", "Journal key", "Journal imbalance", "Duplicate key", "Possible duplicate (count)", "Counterpart class (derived)", "Flags"]
    hdr_row(ws, 5, heads)
    r1, r2 = bk.j_r1, bk.j_r2
    widths(ws, {"A": 8, "B": 12, "C": 12, "D": 56, "E": 12, "F": 20, "G": 12, "H": 12, "I": 12, "J": 10, "K": 22, "L": 28, "M": 12, "N": 12, "O": 16, "P": 12,
                "Q": 14, "R": 12, "S": 6, "T": 10, "U": 18, "V": 40})
    st, en, pre = bk.inp["start"], bk.inp["end"], bk.inp["pre_treat"]
    static = bk.nj > FORMULA_FLAG_LIMIT
    m.journal_flags_static = static
    for i, ln in enumerate(cur.lines):
        r = r1 + i
        put(ws, f"A{r}", ln.row, F_BASE)
        put(ws, f"B{r}", ln.date if ln.date else (ln.raw_date if ln.raw_date is not None else None), F_BASE, fmt=DATE_FMT)
        put(ws, f"C{r}", ln.ref or None, F_BASE)
        put(ws, f"D{r}", ln.desc or None, F_BASE)
        put(ws, f"E{r}", ln.code or None, F_BASE)
        put(ws, f"F{r}", ln.name or None, F_BASE)
        put(ws, f"G{r}", fnum(ln.dr) if cur.mode == "drcr" else None, F_BASE, fmt=NUM_FMT)
        put(ws, f"H{r}", fnum(ln.cr) if cur.mode == "drcr" else None, F_BASE, fmt=NUM_FMT)
        put(ws, f"I{r}", fnum(ln.signed) if cur.mode == "signed" else None, F_BASE, fmt=NUM_FMT)
        put(ws, f"J{r}", ln.typ or None, F_BASE)
        put(ws, f"K{r}", ln.key or None, F_INPUT, FILL_IN)
        put(ws, f"L{r}", ln.basis or None, F_NOTE)
        if cur.mode == "drcr":
            put(ws, f"M{r}", f"=IF(ISNUMBER(G{r}),G{r},0)", F_BASE, fmt=NUM_FMT)
            put(ws, f"N{r}", f"=IF(ISNUMBER(H{r}),H{r},0)", F_BASE, fmt=NUM_FMT)
        else:
            dp = c.sign_conv == "debit_positive"
            put(ws, f"M{r}", f"=IF(ISNUMBER(I{r}),MAX({'' if dp else '-'}I{r},0),0)", F_BASE, fmt=NUM_FMT)
            put(ws, f"N{r}", f"=IF(ISNUMBER(I{r}),MAX({'-' if dp else ''}I{r},0),0)", F_BASE, fmt=NUM_FMT)
        put(ws, f"O{r}", f'=IF($K{r}="","Unassigned",IF($J{r}="Opening","Opening",IF(NOT(ISNUMBER($B{r})),"No date",IF($B{r}<{st},'
                         f'IF(LEFT({pre},7)="Include","Opening","Pre-period excluded"),IF($B{r}>{en},"After period","Movement")))))', F_BASE)
        put(ws, f"P{r}", f'=IFERROR(IF(INDEX(Mapping!$D$6:$D${bk.map_r2},MATCH($K{r},Mapping!$A$6:$A${bk.map_r2},0))="","UNMAPPED",'
                         f'INDEX(Mapping!$D$6:$D${bk.map_r2},MATCH($K{r},Mapping!$A$6:$A${bk.map_r2},0))),"UNMAPPED")', F_BASE)
        jk = (ln.ref.strip() or f"{ln.date}|{ln.desc.strip()}")
        dupk = "|".join(str(x) for x in Model.dup_key(ln))
        put(ws, f"Q{r}", f'=IF(TRIM($C{r})<>"",TRIM($C{r}),$B{r}&"|"&TRIM($D{r}))' if not static else jk, F_BASE)
        put(ws, f"S{r}", dupk[:250], F_NOTE)
        if static:
            put(ws, f"R{r}", None)
            put(ws, f"T{r}", None)
        else:
            put(ws, f"R{r}", f"=ROUND(SUMIFS($M${r1}:$M${r2},$Q${r1}:$Q${r2},$Q{r})-SUMIFS($N${r1}:$N${r2},$Q${r1}:$Q${r2},$Q{r}),3)", F_BASE, fmt=NUM_FMT)
            put(ws, f"T{r}", f"=IF(M{r}+N{r}=0,0,COUNTIF($S${r1}:$S${r2},$S{r}))", F_BASE)
        put(ws, f"U{r}", ln.cp or None, F_NOTE)
        put(ws, f"V{r}", f'=TRIM(IF($K{r}="","No account; ","")&IF(OR($O{r}="Pre-period excluded",$O{r}="After period",$O{r}="No date"),"Out of period; ","")'
                         f'&IF(ABS(N($R{r}))>0.0005,"Unbalanced journal; ","")&IF(N($T{r})>1,"Possible duplicate; ","")&IF($P{r}="UNMAPPED","Unmapped; ",""))', F_FLAG)
    ws.freeze_panes = "E6"
    ws.conditional_formatting.add(f"V{r1}:V{r2}", FormulaRule(formula=[f'LEN(V{r1})>0'], fill=FILL_WARN))
    tr = r2 + 2
    put(ws, f"D{tr}", "Totals (all lines)", F_BOLD)
    put(ws, f"M{tr}", f"=SUM(M{r1}:M{r2})", F_BOLD, fmt=NUM_FMT, border=B_TOT)
    put(ws, f"N{tr}", f"=SUM(N{r1}:N{r2})", F_BOLD, fmt=NUM_FMT, border=B_TOT)
    bk.j_tot = tr
    bk.err_ranges.append(("Journal", f"A{r1}:V{r2}"))
    if static:
        put(ws, "A3", "Large journal: duplicate and imbalance flags are static values computed by Python (see Exceptions); other columns remain formulas.", F_FLAG)


def build_source_tb(bk: Book) -> None:
    ws, m = bk.ws["Source TB"], bk.m
    put(ws, "A1", "Source trial-balance rows (original values preserved)", F_TITLE)
    put(ws, "A2", "Tag identifies the dataset: OPEN (opening position), CUR_MOV / CUR_CLOSE (current period), CMP_POS (comparative position), CMPP_* (comparative period).", F_SUB)
    hdr_row(ws, 5, ["Dataset tag", "Source file", "Worksheet", "Row", "Account code", "Account name", "Account key", "Debit", "Credit", "Signed amount (source)"])
    widths(ws, {"A": 14, "B": 34, "C": 16, "D": 12, "E": 14, "F": 36, "G": 24, "H": 16, "I": 16, "J": 16})
    for i, s in enumerate(m.src_tb):
        r = 6 + i
        for col, v in zip("ABCDEFG", [s["tag"], s["file"], s["sheet"], s["row"], s["code"] or None, s["name"] or None, s["key"]]):
            put(ws, f"{col}{r}", v, F_BASE)
        put(ws, f"H{r}", fnum(s["dr"]), F_BASE, fmt=NUM_FMT)
        put(ws, f"I{r}", fnum(s["cr"]), F_BASE, fmt=NUM_FMT)
        put(ws, f"J{r}", fnum(s["signed"]), F_BASE, fmt=NUM_FMT)
    bk.stb_r2 = 5 + max(len(m.src_tb), 1)
    ws.freeze_panes = "A6"
    bk.err_ranges.append(("Source TB", f"A6:J{bk.stb_r2}"))


def build_tb(bk: Book) -> None:
    ws, m, c = bk.ws["Trial balance"], bk.m, bk.cfg
    put(ws, "A1", "Mapped trial balance: source data to statement captions", F_TITLE)
    put(ws, "A2", "Each row is one account. Debit positive / credit negative. 'n/p' = not provided (never a zero). Calculation path: Journal / Source TB -> this sheet -> Notes -> primary statements.", F_SUB)
    heads = ["Account key", "Account description", "Source", "FS caption", "Section", "Note key", "Opening Dr/(Cr)", "Movement Dr", "Movement Cr", "Net movement",
             "Closing Dr/(Cr)", "Comparative position: closing", "Comparative period: opening", "Comparative period: movement", "Comparative period: closing", "Row status"]
    hdr_row(ws, 5, heads)
    widths(ws, {"A": 22, "B": 36, "C": 14, "D": 14, "E": 9, "F": 9, "G": 15, "H": 15, "I": 15, "J": 15, "K": 15, "L": 15, "M": 15, "N": 15, "O": 15, "P": 26})
    r1, r2 = bk.tb_r1, bk.tb_r2
    JK, JM, JN, JO = (f"Journal!${col}${bk.j_r1}:${col}${bk.j_r2}" for col in "KMNO") if bk.is_j else ("",) * 4
    if bk.has_src_tb:
        e = bk.stb_r2
        SA, SG, SH, SI = (f"'Source TB'!${col}$6:${col}${e}" for col in "AGHI")
    ps_eq_fys = c.start == c.fy_start
    cmp_start = c.cmp_start or shift_year(c.start, -1)
    cmp_ps_eq = (not c.interim) or (cmp_start in (shift_year(c.fy_start, -1), c.fy_start))

    def tbsum(tag: str, row: int, side: str = "net") -> str:
        a = f'SUMIFS({SH},{SG},$A{row},{SA},"{tag}")'
        b = f'SUMIFS({SI},{SG},$A{row},{SA},"{tag}")'
        return {"dr": a, "cr": b, "net": f"{a}-{b}"}[side]

    def jsum(bucket: str, row: int, side: str = "net") -> str:
        a = f'SUMIFS({JM},{JK},$A{row},{JO},"{bucket}")'
        b = f'SUMIFS({JN},{JK},$A{row},{JO},"{bucket}")'
        return {"dr": a, "cr": b, "net": f"{a}-{b}"}[side]

    NPT = "n/p"
    has = {t: any(s["tag"] == t for s in m.src_tb) for t in ("OPEN", "CUR_MOV", "CUR_CLOSE", "CMP_POS", "CMPP_OPEN", "CMPP_MOV", "CMPP_CLOSE")}
    for i, (key, info) in enumerate(m.keys.items()):
        r = r1 + i
        kd = m.kind(key) or "BS"
        put(ws, f"A{r}", key, F_BASE)
        put(ws, f"B{r}", info["desc"], F_BASE)
        put(ws, f"C{r}", "Journal" if bk.is_j else "Trial balance", F_NOTE)
        put(ws, f"D{r}", f'=IFERROR(IF(INDEX(Mapping!$D$6:$D${bk.map_r2},MATCH($A{r},Mapping!$A$6:$A${bk.map_r2},0))="","UNMAPPED",INDEX(Mapping!$D$6:$D${bk.map_r2},MATCH($A{r},Mapping!$A$6:$A${bk.map_r2},0))),"UNMAPPED")', F_BASE)
        put(ws, f"E{r}", f'=IFERROR(INDEX(Registers!$L$6:$L${5 + len(CAPTIONS)},MATCH($D{r},Registers!$J$6:$J${5 + len(CAPTIONS)},0)),"UNMAPPED")', F_BASE)
        put(ws, f"F{r}", f'=IFERROR(INDEX(Registers!$N$6:$N${5 + len(CAPTIONS)},MATCH($D{r},Registers!$J$6:$J${5 + len(CAPTIONS)},0)),"")', F_BASE)
        # opening
        if m.opening_src == "journal":
            fo = f"=ROUND({jsum('Opening', r)},3)"
        elif m.opening_src in ("OPEN", "CURfile"):
            fo = f"=ROUND({tbsum('OPEN', r)},3)"
        elif m.opening_src == "nil":
            fo = 0
        else:
            fo = 0 if (kd == "PL" and ps_eq_fys) else NPT
        put(ws, f"G{r}", fo, F_INPUT if (m.opening_src == "nil" or fo == 0 and not isinstance(fo, str)) else F_BASE, FILL_IN if m.opening_src == "nil" else None, fmt=NUM_FMT, al=RIGHT)
        # movement and closing
        if m.cur_basis == "journal":
            put(ws, f"H{r}", f"=ROUND({jsum('Movement', r, 'dr')},3)", F_BASE, fmt=NUM_FMT)
            put(ws, f"I{r}", f"=ROUND({jsum('Movement', r, 'cr')},3)", F_BASE, fmt=NUM_FMT)
            put(ws, f"J{r}", f"=ROUND(H{r}-I{r},3)", F_BASE, fmt=NUM_FMT)
            put(ws, f"K{r}", f'=IF(ISNUMBER(G{r}),ROUND(G{r}+J{r},3),"{NPT}")', F_BASE, fmt=NUM_FMT, al=RIGHT)
        elif m.cur_basis == "mov":
            put(ws, f"H{r}", f"=ROUND({tbsum('CUR_MOV', r, 'dr')},3)", F_BASE, fmt=NUM_FMT)
            put(ws, f"I{r}", f"=ROUND({tbsum('CUR_MOV', r, 'cr')},3)", F_BASE, fmt=NUM_FMT)
            put(ws, f"J{r}", f"=ROUND(H{r}-I{r},3)", F_BASE, fmt=NUM_FMT)
            put(ws, f"K{r}", f'=IF(ISNUMBER(G{r}),ROUND(G{r}+J{r},3),"{NPT}")', F_BASE, fmt=NUM_FMT, al=RIGHT)
        else:
            put(ws, f"K{r}", f"=ROUND({tbsum('CUR_CLOSE', r)},3)", F_BASE, fmt=NUM_FMT)
            put(ws, f"J{r}", f'=IF(ISNUMBER(G{r}),K{r}-G{r},"{NPT}")', F_BASE, fmt=NUM_FMT, al=RIGHT)
            put(ws, f"H{r}", f'=IF(ISNUMBER(J{r}),MAX(J{r},0),"{NPT}")', F_BASE, fmt=NUM_FMT, al=RIGHT)
            put(ws, f"I{r}", f'=IF(ISNUMBER(J{r}),MAX(-J{r},0),"{NPT}")', F_BASE, fmt=NUM_FMT, al=RIGHT)
        # comparative position
        if m.cpos.present:
            if has["CMP_POS"]:
                put(ws, f"L{r}", f"=ROUND({tbsum('CMP_POS', r)},3)", F_BASE, fmt=NUM_FMT)
            else:
                put(ws, f"L{r}", f"=O{r}", F_BASE, fmt=NUM_FMT, al=RIGHT)
        else:
            put(ws, f"L{r}", NPT, F_NOTE, al=RIGHT)
        # comparative period
        if m.cper.present:
            put(ws, f"M{r}", f"=ROUND({tbsum('CMPP_OPEN', r)},3)" if has["CMPP_OPEN"] else (0 if (m.cmp_nil_open or (kd == "PL" and cmp_ps_eq)) else NPT), F_BASE, fmt=NUM_FMT, al=RIGHT)
            if has["CMPP_MOV"]:
                put(ws, f"N{r}", f"=ROUND({tbsum('CMPP_MOV', r)},3)", F_BASE, fmt=NUM_FMT)
                put(ws, f"O{r}", f'=IF(ISNUMBER(M{r}),M{r}+N{r},"{NPT}")', F_BASE, fmt=NUM_FMT, al=RIGHT)
            else:
                put(ws, f"O{r}", f"=ROUND({tbsum('CMPP_CLOSE', r)},3)", F_BASE, fmt=NUM_FMT)
                put(ws, f"N{r}", f'=IF(ISNUMBER(M{r}),O{r}-M{r},"{NPT}")', F_BASE, fmt=NUM_FMT, al=RIGHT)
        else:
            for col in "MNO":
                put(ws, f"{col}{r}", NPT, F_NOTE, al=RIGHT)
        put(ws, f"P{r}", f'=IF($D{r}="UNMAPPED","UNMAPPED - no caption","OK")', F_FLAG)
    t = bk.tb_tot
    put(ws, f"B{t}", "Total (must be nil / debits = credits)", F_BOLD)
    for col in "GHIJKLMNO":
        put(ws, f"{col}{t}", f"=ROUND(SUM({col}{r1}:{col}{r2}),3)", F_BOLD, fmt=NUM_FMT, border=B_TOT, al=RIGHT)
    ws.conditional_formatting.add(f"P{r1}:P{r2}", FormulaRule(formula=[f'LEFT(P{r1},8)="UNMAPPED"'], fill=FILL_FAIL))
    # reconciliation of source to trial balance (journal route)
    if bk.is_j:
        rr = t + 3
        put(ws, f"A{rr}", "Reconciliation of source journal totals to this trial balance", F_BOLD)
        put(ws, f"G{rr}", "Debits", F_BOLD)
        put(ws, f"H{rr}", "Credits", F_BOLD)
        lines = [("Source lines - all", f"=Journal!M{bk.j_tot}", f"=Journal!N{bk.j_tot}")]
        for b in ("Opening", "Movement", "Pre-period excluded", "After period", "No date", "Unassigned"):
            lines.append((f"  of which bucket: {b}", f'=SUMIFS({JM},{JO},"{b}")', f'=SUMIFS({JN},{JO},"{b}")'))
        for i, (lab, fd, fc) in enumerate(lines):
            put(ws, f"A{rr + 1 + i}", lab, F_BASE)
            put(ws, f"G{rr + 1 + i}", fd, F_BASE, fmt=NUM_FMT)
            put(ws, f"H{rr + 1 + i}", fc, F_BASE, fmt=NUM_FMT)
        k = rr + 1 + len(lines)
        put(ws, f"A{k}", "Buckets less source total (must be nil: every line is accounted for)", F_BOLD)
        put(ws, f"G{k}", f"=ROUND(SUM(G{rr + 2}:G{k - 1})-G{rr + 1},3)", F_BOLD, fmt=NUM_FMT)
        put(ws, f"H{k}", f"=ROUND(SUM(H{rr + 2}:H{k - 1})-H{rr + 1},3)", F_BOLD, fmt=NUM_FMT)
        put(ws, f"A{k + 1}", "Trial balance movement Dr/Cr less 'Movement' bucket (must be nil)", F_BOLD)
        put(ws, f"G{k + 1}", f"=ROUND(H{t}-G{rr + 3},3)", F_BOLD, fmt=NUM_FMT)
        put(ws, f"H{k + 1}", f"=ROUND(I{t}-H{rr + 3},3)", F_BOLD, fmt=NUM_FMT)
        bk.tb_recon = dict(src_row=rr + 1, bucket_diff=k, tb_vs_mov=k + 1)
    ws.freeze_panes = "C6"
    bk.err_ranges.append(("Trial balance", f"A6:P{t}"))


# ----------------------------------------------------------------------------------------------
# 8. NOTES SHEET
# ----------------------------------------------------------------------------------------------
def accts(bk: Book, caps: Sequence[str]) -> List[Tuple[str, str]]:
    return [(k, bk.m.keys[k]["desc"]) for k in bk.m.keys if bk.m.mapping[k]["cap"] in caps]


def est_height(text: str, width_chars: int, min_h: float = 15) -> float:
    lines = sum(max(1, -(-len(p) // max(width_chars, 1))) for p in str(text).split("\n"))
    return max(min_h, 13.5 * lines + 3)


class NB:
    """Notes-sheet writer.  Every amount is a formula; unavailable information is written as 'Not provided'."""

    def __init__(self, bk: Book):
        self.bk, self.ws = bk, bk.ws["Notes"]
        self.r, self.key = 5, ""
        ws = self.ws
        put(ws, "A1", "Notes to the financial statements", F_TITLE)
        put(ws, "A2", f"={bk.inp['entity']}&\"  |  Draft for preparer review\"", F_SUB)
        put(ws, "A3", f"Balances at {fmt_d(bk.cfg.end)}; flows: {period_phrase(bk.cfg, bk.cfg.start, bk.cfg.end)}  |  OMR", F_SUB)
        hdr_row(ws, 4, ["Description", "Note", "Current", "Comparative", "Preparer flag / source"])
        widths(ws, {"A": 66, "B": 7, "C": 19, "D": 19, "E": 72})
        ws.freeze_panes = "A5"

    def head(self, key: str) -> None:
        r, ws = self.r, self.ws
        self.key = key
        for col in "ABCDE":
            put(ws, f"{col}{r}", None, F_BOLD, FILL_SEC)
        m = f'MATCH("{key}",Registers!$B$6:$B$40,0)'
        ws[f"A{r}"].value = f'=INDEX(Registers!$A$6:$A$40,{m})&"   "&INDEX(Registers!$C$6:$C$40,{m})'
        for rg in self.bk.reg:
            if rg["key"] == key:
                rg["head"] = f"Notes!A{r}"
        self.r += 1

    def sub(self, label: str) -> None:
        put(self.ws, f"A{self.r}", label, F_BOLD)
        self.r += 1

    def text(self, content: str, flag: bool = False, height: Optional[float] = None) -> int:
        r, ws = self.r, self.ws
        ws.merge_cells(f"A{r}:E{r}")
        put(ws, f"A{r}", content, F_FLAG if flag else F_NOTE, al=WRAP)
        ws.row_dimensions[r].height = height or est_height(content if not content.startswith("=") else "x" * 220, 175)
        self.r += 1
        return r

    def gap(self) -> None:
        self.r += 1

    def status(self, label: str, formula: str) -> None:
        put(self.ws, f"A{self.r}", "   " + label, F_BASE)
        put(self.ws, f"C{self.r}", "=" + formula, F_BASE, al=RIGHT)
        self.r += 1

    def line(self, label: str, fn: Callable[[ColCtx], Optional[str]], anchor: str = "", style: str = "line", flag: str = "",
             cols: str = "CD") -> int:
        bk, ws, r = self.bk, self.ws, self.r
        bold = style in ("tot", "sub")
        put(ws, f"A{r}", ("   " if style == "line" else "") + label, F_BOLD if bold else F_BASE)
        for col in "CD":
            f = fn(bk.cols[col]) if col in cols else None
            if f is None:
                put(ws, f"{col}{r}", NP, F_NOTE, al=RIGHT)
                bk.av[("Notes", r, col)] = False
            else:
                put(ws, f"{col}{r}", "=" + f, F_BOLD if bold else F_BASE, fmt=NUM_FMT, border=(B_TOT if style == "tot" else B_TOP if style == "sub" else None), al=RIGHT)
                bk.av[("Notes", r, col)] = True
        if flag:
            put(ws, f"E{r}", flag, F_FLAG, al=WRAP)
        if anchor:
            bk.anchor[(self.key, anchor)] = r
        self.r += 1
        return r

    def total(self, label: str, rows: Sequence[int], anchor: str = "", style: str = "tot", flag: str = "", sign: int = 1) -> int:
        bk, ws, r = self.bk, self.ws, self.r
        put(ws, f"A{r}", label, F_BOLD)
        for col in "CD":
            ok = all(bk.av.get(("Notes", x, col)) for x in rows) and rows
            if not ok:
                put(ws, f"{col}{r}", NP, F_NOTE, al=RIGHT)
                bk.av[("Notes", r, col)] = False
            else:
                put(ws, f"{col}{r}", "=SUM(" + ",".join(f"{col}{x}" for x in rows) + ")", F_BOLD, fmt=NUM_FMT, border=B_TOT if style == "tot" else B_TOP, al=RIGHT)
                bk.av[("Notes", r, col)] = True
        if flag:
            put(ws, f"E{r}", flag, F_FLAG, al=WRAP)
        if anchor:
            bk.anchor[(self.key, anchor)] = r
        self.r += 1
        return r


def nref(bk: Book, key: str, anchor: str, col: str, sign: int = 1, text_ok: bool = False) -> Optional[str]:
    bk.last_link = (key, anchor, sign)
    row = bk.anchor.get((key, anchor))
    if row is None or not bk.av.get(("Notes", row, col)):
        return None
    ref = f"Notes!{col}{row}"
    if sign == -1:
        return f"IFERROR(-{ref},{ref})" if text_ok else f"-{ref}"
    return ref


def build_notes(bk: Book) -> None:
    nb = NB(bk)
    m, c, h = bk.m, bk.cfg, bk.has
    inp = bk.inp
    gross = bk.m.cx.avail.get(("BS", "movdr"), False)
    ob_missing = not m.cx.avail.get(("BS", "open"), False)
    miss_open_flag = "Opening balances not provided - roll-forward and movement lines unavailable; supply an opening trial balance or confirm commencement." if ob_missing else ""

    def wb(caps, neg_=False):          # closing balance
        return lambda cc: cc.pos.fx("close", caps, neg_)

    def wo(caps, neg_=False):          # opening
        return lambda cc: cc.per.fx("open", caps, neg_)

    def wm(caps, neg_=False):          # net movement
        return lambda cc: cc.per.fx("mov", caps, neg_)

    def wg(side, caps, neg_=False):    # gross debits / credits
        return lambda cc: cc.per.fx("movdr" if side == "dr" else "movcr", caps, neg_)

    notes = {r["key"] for r in bk.reg if r["sheet"] == "Notes"}

    def rollforward(caps, label_open, label_add, label_red, label_close, credit_nature: bool, anchor="total"):
        """opening + additions - reductions = closing (closing from the trial balance, independent of the roll)."""
        if credit_nature:
            add_f, red_f = wg("cr", caps), wg("dr", caps, True)
        else:
            add_f, red_f = wg("dr", caps), wg("cr", caps, True)
        o = nb.line(label_open, wo(caps, credit_nature), flag=miss_open_flag)
        a = nb.line(label_add, add_f, flag=("" if gross else "Gross debits/credits unavailable from a closing trial balance; supply movement data." if not ob_missing else ""))
        d = nb.line(label_red, red_f)
        cl = nb.line(label_close, wb(caps, credit_nature), anchor=anchor, style="tot")
        bk.rf.append(dict(label=label_close.strip(), rows=(o, a, d, cl)))
        return cl

    bk.rf = []
    # ------------------------------------------------------------------ REVENUE
    if "REV" in notes:
        nb.head("REV")
        rows = [nb.line(d, (lambda cc, k=k: cc.per.fxk("mov", [k], True))) for k, d in accts(bk, ["REV"])]
        nb.total("Total revenue", rows, "total")
        if bk.is_j:
            nb.sub("Disaggregation by settlement channel (IFRS 15.114) - derived from the counter-entry of each sale; current period only")
            jr = lambda col: f"Journal!${col}${bk.j_r1}:${col}${bk.j_r2}"
            ds = []
            for lab, cls in (("Cash and bank sales", ["Cash and bank"]), ("Credit sales (trade receivables)", ["Trade receivables"]), ("Other / unspecified settlement", ["Other", "Unspecified"])):
                parts_n = "+".join(f'SUMIFS({jr("N")},{jr("P")},"REV",{jr("U")},"{x}",{jr("O")},"Movement")' for x in cls)
                parts_m = "+".join(f'SUMIFS({jr("M")},{jr("P")},"REV",{jr("U")},"{x}",{jr("O")},"Movement")' for x in cls)
                ds.append(nb.line(lab, (lambda cc, a=parts_n, b=parts_m: f"ROUND({a}-({b}),3)" if cc is bk.cur_c else None), cols="CD"))
            nb.total("Total revenue by settlement channel", ds, "disagg", "sub")
        nb.text(f'="Timing of revenue recognition: "&{bk.iv("rev_timing", "revenue timing")}&". "&IF({bk.inp["rev_text"]}="","[Input required: delivery terms, returns, discounts]",{bk.inp["rev_text"]})', True, 30)
        nb.text("Principal customers, concentration and contract balances (IFRS 15.116-118; IFRS 7.34(c)): preparer input required - not derivable from a trial balance.", True)
        nb.gap()
    # ------------------------------------------------------------------ COST OF SALES
    if "COS" in notes:
        nb.head("COS")
        rows = [nb.line(d, (lambda cc, k=k: cc.per.fxk("mov", [k]))) for k, d in accts(bk, COS_CAPS)]
        nb.total("Total cost of sales", rows, "total")
        nb.text(f'="Inventory net realisable value assessment: "&{inp["nrv"]}&IF({inp["p_nrv"]}," - OUTSTANDING: cost of sales and inventories are provisional.","")', True, 18)
        nb.gap()
    # ------------------------------------------------------------------ OPERATING EXPENSES
    if "OPEX" in notes:
        nb.head("OPEX")
        rows = [nb.line(d, (lambda cc, k=k: cc.per.fxk("mov", [k]))) for k, d in accts(bk, OPEX_CAPS)]
        nb.total("Total operating expenses", rows, "total")
        nb.gap()
    if "OTHINC" in notes:
        nb.head("OTHINC")
        rows = [nb.line(d, (lambda cc, k=k: cc.per.fxk("mov", [k], True))) for k, d in accts(bk, ["OTH_INC"])]
        nb.total("Total other income", rows, "total")
        nb.gap()
    if "FIN" in notes:
        nb.head("FIN")
        ri = [nb.line(d, (lambda cc, k=k: cc.per.fxk("mov", [k], True))) for k, d in accts(bk, ["FIN_INC"])]
        rc = [nb.line(d, (lambda cc, k=k: cc.per.fxk("mov", [k]))) for k, d in accts(bk, ["FIN_COST"])]
        if ri:
            nb.total("Finance income", ri, "inc", "sub")
        if rc:
            nb.total("Finance costs", rc, "cost", "sub")
        nb.gap()
    # ------------------------------------------------------------------ PROPERTY AND EQUIPMENT
    if "PPE" in notes:
        nb.head("PPE")
        ppe_cost, ppe_ad = ["PPE_COST"], ["PPE_AD"]
        nb.sub("Cost")
        if len(accts(bk, ppe_cost)) > 1:
            for k, d in accts(bk, ppe_cost):
                nb.line(f"Closing cost - {d}", (lambda cc, k=k: cc.pos.fxk("close", [k])), flag="Class-level cost shown for information")
        o = nb.line("Opening cost", wo(ppe_cost), flag=miss_open_flag)
        a = nb.line("Additions (debits to cost accounts)", wg("dr", ppe_cost), flag="" if gross or ob_missing else "Gross additions unavailable: closing trial balance supplies net movement only.")
        dd = nb.line("Disposals and other reductions (credits to cost accounts)", wg("cr", ppe_cost, True))
        cl_cost = nb.line("Closing cost", wb(ppe_cost), "cost", "sub")
        nb.sub("Accumulated depreciation and impairment")
        o2 = nb.line("Opening accumulated depreciation", wo(ppe_ad, True), flag=miss_open_flag)
        ch = nb.line("Depreciation charge for the period (per profit or loss)", wm(["OPEX_DEPR"]))
        def ad_other(cc):
            a_, d_ = cc.per.fx("mov", ppe_ad), cc.per.fx("mov", ["OPEX_DEPR"])
            return None if (a_ is None or d_ is None) else f"(-({a_})-({d_}))"
        ot = nb.line("Disposals, impairment and other movements (derived: ledger movement less charge)", ad_other,
                     flag="Non-zero means accumulated depreciation moved differently from the depreciation expense (disposal, impairment or error): supply the fixed-asset register.")
        cl_ad = nb.line("Closing accumulated depreciation", wb(ppe_ad, True), "ad", "sub")
        nb.gap()
        nb.line("Carrying amount at the reporting date", lambda cc: comb(cc.pos.fx("close", ppe_cost), cc.pos.fx("close", ppe_ad)), "total", "tot")
        nb.line("Opening carrying amount", lambda cc: comb(cc.per.fx("open", ppe_cost), cc.per.fx("open", ppe_ad)), "open_nbv", flag=miss_open_flag)
        bk.rf.append(dict(label="Property and equipment - cost", rows=(o, a, dd, cl_cost)))
        bk.rf.append(dict(label="Property and equipment - accumulated depreciation", rows=(o2, ch, ot, cl_ad), mode="ad"))
        if ob_missing:
            nb.text("MOVEMENT SCHEDULE NOT AVAILABLE: only the closing balances are shown. Supply the opening trial balance and fixed-asset movement schedule (additions, disposals, depreciation).", True)
        nb.text(f'="Depreciation: "&{bk.iv("ppe_method", "depreciation method")}&"; useful lives: "&{bk.iv("ppe_lives", "useful lives by class")}&"; residual values / impairment: "&{bk.iv("ppe_resid", "residual values")}', True, 30)
        nb.gap()
    # ------------------------------------------------------------------ LEASES
    if "LEASE" in notes:
        nb.head("LEASE")
        r1 = nb.line("Right-of-use assets - carrying amount", wb(["ROU_ASSET"]), "rou")
        r2 = nb.line("Lease liabilities - non-current", wb(["LEASE_NC"], True), "nc")
        r3 = nb.line("Lease liabilities - current", wb(["LEASE_C"], True), "c")
        nb.total("Total lease liabilities", [r2, r3], "liab", "sub")
        nb.text("Maturity analysis, interest expense, short-term / low-value lease expense and total cash outflow for leases (IFRS 16.53, 58-59): preparer input required.", True)
        nb.gap()
    # ------------------------------------------------------------------ INVENTORIES
    if "INV" in notes:
        nb.head("INV")
        cl = rollforward(["INV", "INV_ALLOW"], "Opening carrying amount", "Purchases / additions (debits)", "Issued to cost of sales and other reductions (credits)",
                         "Closing carrying amount (lower of cost and net realisable value)", False)
        bk.anchor[("INV", "reductions")] = cl - 1
        bk.anchor[("INV", "additions")] = cl - 2
        nb.text(f'="Cost formula: "&{bk.iv("inv_cost", "inventory cost formula")}&IF(LEFT({inp["inv_cost"]},5)="Other"," ("&{inp["inv_text"]}&")","")&". NRV assessment: "&{inp["nrv"]}&".  Stock count: "&{bk.iv("stock_count", "stock-count date and result")}', True, 30)
        nb.gap()
    # ------------------------------------------------------------------ RECEIVABLES
    if "REC" in notes:
        nb.head("REC")
        rws = []
        for cap, lab in (("TRADE_REC", "Trade receivables - gross, before ECL allowance"), ("OTH_REC", "Other receivables and deposits"), ("VAT_REC", "VAT receivable")):
            if h(cap):
                rws.append(nb.line(lab, wb([cap]), cap.lower()))
        if h("TRADE_REC"):
            if h("ECL_ALLOW"):
                rws.append(nb.line("Less: allowance for expected credit losses (IFRS 9.5.5.15)", wb(["ECL_ALLOW"]), "ecl"))
            else:
                rws.append(nb.line("Less: allowance for expected credit losses (IFRS 9.5.5.15)",
                                   lambda cc: ((f'IF(ISNUMBER(SEARCH("no allowance required",{inp["ecl"]})),0,"Outstanding")' if m.cx.avail.get(("BS", "close")) else None)
                                               if cc is bk.cur_c else cc.pos.fx("close", ["ECL_ALLOW"])),
                                   "ecl", flag="No ECL allowance in the ledger. 'Outstanding' = assessment not completed; receivables are provisional. Comparative: as recorded in the comparative trial balance."))
        nb.total("Trade and other receivables, net", rws, "total")
        if h("TRADE_REC"):
            nb.sub("Movement in trade receivables (gross)")
            rollforward(["TRADE_REC"], "Opening balance", "Invoices raised and other debits", "Receipts and other credits", "Closing trade receivables (gross)", False, "tr_close")
        if h("ECL_EXP"):
            nb.line("Impairment loss recognised in profit or loss (IFRS 9.5.5.8)", wm(["ECL_EXP"]), "ecl_exp")
        nb.text(f'="ECL assessment: "&{inp["ecl"]}&". Method: "&IF({inp["ecl_text"]}="","[Input required: ECL method, ageing, forward-looking information]",{inp["ecl_text"]})&" Ageing and credit-risk concentration: "&{bk.iv("ageing", "ageing analysis and concentration")}', True, 30)
        nb.gap()
    # ------------------------------------------------------------------ PREPAYMENTS
    if "PREP" in notes:
        nb.head("PREP")
        rollforward(["PREPAY"], "Opening balance", "Amounts paid in advance (debits)", "Released to profit or loss (credits)", "Closing prepayments", False)
        nb.gap()
    # ------------------------------------------------------------------ CASH
    if "CASH" in notes:
        nb.head("CASH")
        rows = [nb.line(d, (lambda cc, k=k: cc.pos.fxk("close", [k]))) for k, d in accts(bk, CASH_CAPS)]
        if not rows:
            rows = [nb.line("Cash and bank balances (no cash accounts mapped)", lambda cc: "0")]
        nb.total("Cash and cash equivalents at the reporting date", rows, "total")
        nb.text("Restrictions on cash, bank overdrafts forming part of cash management (IAS 7.8) and cash equivalents held: preparer confirmation required (IAS 7.48).", True)
        nb.gap()
    # ------------------------------------------------------------------ PAYABLES
    if "PAY" in notes:
        nb.head("PAY")
        rows = [nb.line(d, (lambda cc, k=k: cc.pos.fxk("close", [k], True))) for k, d in accts(bk, ["TRADE_PAY", "ACCRUALS", "OTH_PAY", "VAT_PAY"])]
        nb.total("Trade and other payables", rows, "total")
        if h("TRADE_PAY"):
            nb.sub("Movement in trade payables")
            rollforward(["TRADE_PAY"], "Opening balance", "Bills recorded (credits)", "Payments and other debits", "Closing trade payables", True, "tp_close")
        nb.text("Maturity profile and supplier concentration (IFRS 7.39, B11): preparer input required.", True)
        nb.gap()
    if "EMP" in notes:
        nb.head("EMP")
        rollforward(["EMP_BEN"], "Opening balance", "Provision charged (credits)", "Payments (debits)", "Closing end-of-service benefits", True)
        nb.text(f'="Basis: "&IF({inp["emp_text"]}="","[Input required: end-of-service basis and actuarial assumptions (IAS 19.67, 135-144)]",{inp["emp_text"]})', True, 20)
        nb.gap()
    if "BORR" in notes:
        nb.head("BORR")
        r1 = nb.line("Non-current", wb(["BORR_NC"], True), "nc")
        r2 = nb.line("Current", wb(["BORR_C"], True), "c")
        nb.total("Total borrowings", [r1, r2], "total")
        nb.text("Terms, security, covenants, interest rates and the reconciliation of liabilities from financing activities (IAS 7.44A-44E): preparer input required.", True)
        nb.gap()
    if "PROV" in notes:
        nb.head("PROV")
        nb.line("Provisions at the reporting date", wb(["PROV"], True), "total", "tot")
        nb.text("Nature, timing, movement and uncertainty of provisions (IAS 37.84-85): preparer input required.", True)
        nb.gap()
    # ------------------------------------------------------------------ EQUITY
    if "EQUITY" in notes:
        nb.head("EQUITY")
        f = c.form
        nb.sub(f["cap"])
        nb.line("Opening balance", wo(["EQ_CAPITAL"], True), flag=miss_open_flag)
        nb.line(f"{f['cap']} contributed / (withdrawn) during the period", wm(["EQ_CAPITAL"], True), "cap_net")
        nb.line("Closing balance", wb(["EQ_CAPITAL"], True), "cap_close", "sub")
        nb.sub(f["draw"])
        nb.line(f"{f['draw']} during the period", wm(["EQ_DRAW"]), "draw")
        if h("EQ_RES_LEGAL", "EQ_RES_OTHER", "EQ_OCI") or f["company"]:
            nb.sub("Reserves")
            nb.line("Movement in reserves recorded in the ledger (excluding other comprehensive income)", wm(["EQ_RES_LEGAL", "EQ_RES_OTHER"], True), "res_mov")
            nb.line("Closing reserves (including OCI reserve)", wb(["EQ_RES_LEGAL", "EQ_RES_OTHER", "EQ_OCI"], True), "res_close", "sub")
        else:
            nb.line("Movement in reserves recorded in the ledger", wm(["EQ_RES_LEGAL", "EQ_RES_OTHER"], True), "res_mov")
        nb.sub(f["re"])
        nb.line("Other movements in retained earnings / accumulated results recorded in the ledger", wm(["EQ_RE"], True), "re_mov")
        if f["company"]:
            nb.text("Statutory legal reserve transfer and any dividend approved: not recorded in the ledger and NOT computed here. Confirm the requirement under the Commercial Companies Law (Royal Decree 18/2019) and enter the transfer in the ledger.", True)
        nb.gap()
    # ------------------------------------------------------------------ TAX
    if "TAX" in notes:
        nb.head("TAX")
        led_c, led_d = h("TAX_CUR"), h("TAX_DEF")
        tcur = bk.inp["tax_cur_eff"]
        tdef = bk.inp["tax_def_eff"]
        rows_c = []
        if led_c:
            rows_c.append(nb.line("Current tax - recorded in the ledger", wm(["TAX_CUR"])))
        rows_c.append(nb.line("Current tax - per Tax working / preparer input (not in ledger)", lambda cc: (f'IF(ISNUMBER({tcur}),{tcur},{"0" if led_c else chr(34) + "Outstanding" + chr(34)})' if cc is bk.cur_c else None)))
        cur_tot = nb.line("Current tax expense", lambda cc: (f'IF(COUNT(' + ",".join(f"C{x}" for x in rows_c) + f')=0,"Outstanding",SUM(' + ",".join(f"C{x}" for x in rows_c) + "))" if cc is bk.cur_c
                                                          else (cc.per.fx("mov", ["TAX_CUR"]) if h("TAX_CUR", "TAX_DEF", "TAX_PAY", "TAX_REC", "DEF_TAX") else '"Outstanding"')), "cur_exp", "sub")
        rows_d = []
        if led_d:
            rows_d.append(nb.line("Deferred tax - recorded in the ledger", wm(["TAX_DEF"])))
        rows_d.append(nb.line("Deferred tax - per Tax working / preparer input (not in ledger)", lambda cc: (f'IF(ISNUMBER({tdef}),{tdef},{"0" if led_d else chr(34) + "Outstanding" + chr(34)})' if cc is bk.cur_c else None)))
        def_tot = nb.line("Deferred tax expense / (credit)", lambda cc: (f'IF(COUNT(' + ",".join(f"C{x}" for x in rows_d) + f')=0,"Outstanding",SUM(' + ",".join(f"C{x}" for x in rows_d) + "))" if cc is bk.cur_c
                                                          else (cc.per.fx("mov", ["TAX_DEF"]) if h("TAX_CUR", "TAX_DEF", "TAX_PAY", "TAX_REC", "DEF_TAX") else '"Outstanding"')), "def_exp", "sub")
        nb.line("Income tax expense", lambda cc: (f'IF(AND(NOT(ISNUMBER(C{cur_tot})),NOT(ISNUMBER(C{def_tot}))),"Outstanding",SUM(C{cur_tot},C{def_tot}))' if cc is bk.cur_c
                                                  else (f'IF(AND(NOT(ISNUMBER(D{cur_tot})),NOT(ISNUMBER(D{def_tot}))),"Outstanding",SUM(D{cur_tot},D{def_tot}))' if (bk.av.get(("Notes", cur_tot, "D")) and bk.av.get(("Notes", def_tot, "D"))) else None)), "expense", "tot",
                flag="Never computed as profit x default rate. 'Outstanding' = assessment not provided; a typed 0 on Inputs = confirmed nil.")
        nb.status("Current tax status", inp["taxc_status"])
        nb.status("Deferred tax status", inp["taxd_status"])
        nb.sub("Balances at the reporting date")

        def tax_bal(cc, caps, raw, amt, present):
            if cc is bk.cur_c:
                if not m.cx.avail.get(("BS", "close")):
                    return None
                if present:
                    return comb(cc.pos.fx("close", caps, True), f'N({inp[amt]})')
                return f'IF(ISNUMBER({inp[raw]}),{inp[raw]},"Outstanding")'
            if not h("TAX_CUR", "TAX_DEF", "TAX_PAY", "TAX_REC", "DEF_TAX"):      # no tax accounts anywhere: the comparative tax is as unassessed as the current
                return '"Outstanding"' if cc.pos.fx("close", ["CASH_BANK"]) is not None else None
            return cc.pos.fx("close", caps, True)        # comparative: as recorded in the comparative trial balance
        nb.line("Income tax payable / (receivable)", lambda cc: tax_bal(cc, ["TAX_PAY", "TAX_REC"], "tax_cur_eff", "taxc_amt", h("TAX_PAY", "TAX_REC")), "cur",
                flag="Ledger balance plus any charge entered on Inputs (assumed unpaid at the reporting date).")
        nb.line("Deferred tax liability", lambda cc: tax_bal(cc, ["DEF_TAX"], "tax_def_eff", "taxd_amt", h("DEF_TAX")), "def")
        nb.text(f'="Tax status and regime: "&IF({inp["tax_status"]}="","[Input required: tax status, applicable regime and rate basis - Income Tax Law, Royal Decree 28/2009 as amended; verify on the Oman Tax Authority portal]",{inp["tax_status"]})', True, 30)
        add_tax_note_links(bk, nb)
        nb.text("Unrecognised deferred tax assets (IAS 12.81(e)) and tax-related OCI items (IAS 12.81(a)): preparer input required. No default rate has been applied.", True)
        if c.interim:
            nb.text(f'="Interim tax (IAS 34.30(c)): "&IF({inp["tax_interim"]}="","[Input required: estimated average annual effective tax rate]",{inp["tax_interim"]})', True, 20)
        nb.gap()
    # ------------------------------------------------------------------ RELATED PARTIES
    if "RP" in notes:
        nb.head("RP")
        if h("RP_REC"):
            nb.line("Due from related parties (ledger)", wb(["RP_REC"]), "rec")
        if h("RP_PAY"):
            nb.line("Due to related parties (ledger)", wb(["RP_PAY"], True), "pay")
        nb.sub("Schedule supplied by the preparer (Inputs section G)")
        for rr in bk.rp_rows:
            r = nb.r
            nb.ws[f"A{r}"].value = f'=IF(Inputs!B{rr}="","",Inputs!B{rr}&" - "&Inputs!C{rr}&" - "&Inputs!D{rr})'
            nb.ws[f"A{r}"].font = F_BASE
            nb.ws[f"C{r}"].value = f'=IF(ISNUMBER(Inputs!E{rr}),Inputs!E{rr},"")'
            nb.ws[f"C{r}"].number_format = NUM_FMT
            nb.ws[f"C{r}"].alignment = RIGHT
            nb.ws[f"D{r}"].value = f'=IF(ISNUMBER(Inputs!F{rr}),Inputs!F{rr},"")'
            nb.ws[f"D{r}"].number_format = NUM_FMT
            nb.ws[f"D{r}"].alignment = RIGHT
            nb.ws[f"E{r}"].value = "Column C = amount for the period; column D = balance at period end Dr/(Cr)" if rr == bk.rp_rows[0] else None
            nb.ws[f"E{r}"].font = F_NOTE
            nb.r += 1
        nb.text(f'=IF({inp["rp"]}="No related-party transactions or balances - confirmed","No related-party transactions or balances exist (confirmed by preparer).",IF({inp["rp"]}="Related-party transactions exist - see schedule",'
                f'"Related-party transactions exist - see schedule above. Key management compensation: "&IF({inp["kmp"]}="","[Input required]",{inp["kmp"]}),"[Input required: related-party assessment. A silent ledger is not evidence of nil.]"))', True, 30)
        nb.text(f'="Ultimate controlling party / owner: "&{bk.iv("owner_party", "owner / controlling party")}', True, 18)
        nb.gap()
    for key, st, tx, label in (("COMMIT", "commit", "commit_text", "commitments"), ("CONT", "cont", "cont_text", "contingencies")):
        if key in notes:
            nb.head(key)
            nb.text(f'=IF({inp[st]}="None - confirmed","No {label} exist at the reporting date (confirmed by preparer).",IF({inp[st]}="Exist - described in the text field",{inp[tx]},"[Input required: assessment of {label}. A silent ledger is not evidence of nil.]"))', True, 30)
            nb.gap()
    if "EVENTS" in notes:
        nb.head("EVENTS")
        nb.text(f'=IF({inp["events"]}="No events identified - confirmed","No events after the reporting period requiring adjustment or disclosure were identified (confirmed by preparer).",IF({inp["events"]}="Events identified - described in the text field",{inp["events_text"]},"[Input required: events after the reporting period]"))', True, 30)
        if bk.is_j:
            nb.text(f'="Ledger entries dated after the reporting date: "&COUNTIF(Journal!$O${bk.j_r1}:$O${bk.j_r2},"After period")&" (see Exceptions - review as adjusting / non-adjusting events)."', True, 18)
        nb.text(f'="Authorised for issue on "&IF(ISNUMBER({inp["auth_date"]}),TEXT({inp["auth_date"]},"dd mmmm yyyy"),"[Input required: authorisation date]")&" by "&IF({inp["authoriser"]}="","[Input required: authoriser]",{inp["authoriser"]})&" (IAS 10.17)."', True, 18)
        nb.gap()
    # ------------------------------------------------------------------ FINANCIAL RISK
    if "FINRISK" in notes:
        nb.head("FINRISK")
        nb.sub("Maximum exposure to credit risk (carrying amounts)")
        er = []
        if h(*CASH_CAPS):
            er.append(nb.line("Cash at bank (excluding cash on hand)", wb(["CASH_BANK"])))
        if h("TRADE_REC", "OTH_REC"):
            er.append(nb.line("Trade and other receivables (gross, excluding VAT and prepayments)", wb(["TRADE_REC", "OTH_REC", "ECL_ALLOW"])))
        if er:
            nb.total("Maximum exposure to credit risk", er, "credit", "sub")
        nb.sub("Financial liabilities")
        if h("TRADE_PAY", "ACCRUALS", "OTH_PAY"):
            nb.line("Trade and other payables (excluding VAT)", wb(["TRADE_PAY", "ACCRUALS", "OTH_PAY"], True), "liab")
        nb.text("Credit risk (ageing, ECL), liquidity risk (contractual maturities, facilities) and market risk (currency, interest rate) disclosures per IFRS 7.31-42: preparer input required. "
                "Interim: IAS 34.15B(k)-(m) fair-value and financial-instrument disclosures as applicable.", True)
        nb.gap()
    bk.err_ranges.append(("Notes", f"A5:D{nb.r}"))
    bk.notes_last = nb.r


# ----------------------------------------------------------------------------------------------
# 9. PRIMARY STATEMENTS
# ----------------------------------------------------------------------------------------------
class SB:
    def __init__(self, bk: Book, sheet: str, title: str, kind: str, hdr: bool = True):
        self.bk, self.sheet, self.ws = bk, sheet, bk.ws[sheet]
        self.r = 5
        self.seccols = "ABCD"
        self.rows: Dict[str, int] = {}
        ws = self.ws
        put(ws, "A1", title, F_TITLE)
        put(ws, "A2", f"={bk.inp['entity']}&\"  |  Draft for preparer review\"", F_SUB)
        if kind == "pos":
            put(ws, "A3", f"As at {fmt_d(bk.cfg.end)}  |  OMR", F_SUB)
        else:
            put(ws, "A3", f"{period_phrase(bk.cfg, bk.cfg.start, bk.cfg.end)}  |  OMR", F_SUB)
        lab_c, lab_d = ("lbl_pos", "lbl_cpos") if kind == "pos" else ("lbl_period", "lbl_cper")
        if hdr:
            hdr_row(ws, 4, ["Description", "Note"])
            for col, lab in (("C", lab_c), ("D", lab_d)):
                put(ws, f"{col}4", f"={bk.inp[lab]}", F_HDR, FILL_HDR, al=Alignment(wrap_text=True, horizontal="center", vertical="center"))
        widths(ws, {"A": 62, "B": 8, "C": 20, "D": 20})
        bk.stmt_note_cells.append((sheet, "B"))

    def sec(self, label: str) -> None:
        for col in self.seccols:
            put(self.ws, f"{col}{self.r}", label if col == "A" else None, F_BOLD, FILL_SEC)
        self.r += 1

    def row(self, label: str, fn: Callable[[str], Optional[str]], note: str = "", style: str = "line", key: str = "", label_f: str = "",
            text_ok: bool = False) -> int:
        bk, ws, r = self.bk, self.ws, self.r
        bold = style in ("sub", "tot")
        put(ws, f"A{r}", label_f if label_f else (("   " if style == "line" else "") + label), F_BOLD if bold else F_BASE)
        if note:
            put(ws, f"B{r}", "=" + bk.note_no_f(note), F_BASE, al=Alignment(horizontal="center"))
        bk.last_link = None
        for col in "CD":
            f = fn(col)
            if f is None:
                put(ws, f"{col}{r}", NP, F_NOTE, al=RIGHT)
                bk.av[(self.sheet, r, col)] = False
            else:
                put(ws, f"{col}{r}", "=" + f, F_BOLD if bold else F_BASE, fmt=NUM_FMT,
                    border=(B_TOT if style == "tot" else B_TOP if style == "sub" else None), al=RIGHT)
                bk.av[(self.sheet, r, col)] = True
        if key:
            self.rows[key] = r
        if note and bk.last_link:
            bk.links.append((self.sheet, r) + bk.last_link + (label,))
        self.r += 1
        return r

    def sumf(self, rows: Sequence[int]) -> Callable[[str], Optional[str]]:
        bk = self.bk
        def f(col):
            if not (rows and all(bk.av.get((self.sheet, x, col)) for x in rows)):
                return None
            refs = ",".join(f"{col}{x}" for x in rows)
            return f'IF(COUNT({refs})=0,"Outstanding",SUM({refs}))'     # all-text components (e.g. tax outstanding) must not show a dash
        return f

    def gap(self) -> None:
        self.r += 1

    def foot(self, text_f: str, height: float = 28) -> None:
        self.ws.merge_cells(f"A{self.r}:D{self.r}")
        put(self.ws, f"A{self.r}", text_f, F_NOTE, al=WRAP)
        self.ws.row_dimensions[self.r].height = height
        self.r += 1


def mk(bk: Book, label: str, flag: str) -> str:
    return "=" + xq(label) + f'&IF({bk.inp[flag]},"¹","")'


def build_performance(bk: Book) -> None:
    sb = SB(bk, "Performance", "Statement of profit or loss and other comprehensive income", "per")
    h, inp = bk.has, bk.inp
    link = lambda key, anchor, sign=1, text_ok=False: (lambda col: nref(bk, key, anchor, col, sign, text_ok))
    rev = sb.row("Revenue", link("REV", "total"), "REV", key="rev") if "REV" in bk.note_keys else sb.row("Revenue", lambda col: None, key="rev")
    parts = [rev]
    if "COS" in bk.note_keys:
        cos = sb.row("Cost of sales", link("COS", "total", -1), "COS", key="cos")
        parts.append(cos)
    gp = sb.row("Gross profit", sb.sumf(parts), style="sub", key="gp")
    mid = [gp]
    if "OTHINC" in bk.note_keys:
        mid.append(sb.row("Other income", link("OTHINC", "total"), "OTHINC", key="othinc"))
    if "OPEX" in bk.note_keys:
        mid.append(sb.row("Operating expenses", link("OPEX", "total", -1), "OPEX", key="opex"))
    if h("ECL_EXP"):
        mid.append(sb.row("Impairment loss on trade receivables", link("REC", "ecl_exp", -1), "REC", key="ecl"))
    if h("FIN_INC"):
        mid.append(sb.row("Finance income", link("FIN", "inc"), "FIN", key="fin_inc"))
    if h("FIN_COST"):
        mid.append(sb.row("Finance costs", link("FIN", "cost", -1), "FIN", key="fin_cost"))
    pbt = sb.row("Profit before tax", sb.sumf(mid), style="sub", key="pbt", label_f=mk(bk, "Profit before tax", "p_pbt"))
    tax = sb.row("Income tax expense", link("TAX", "expense", -1, True), "TAX", key="tax",
                 label_f=f'="Income tax expense"&IF({inp["p_tax"]}," - assessment outstanding","")')
    pat = sb.row("Profit for the period", sb.sumf([pbt, tax]), style="sub", key="pat", label_f=mk(bk, "Profit for the period", "p_any"))
    oci = sb.row("Other comprehensive income", lambda col: bk.cols[col].per.fx("mov", ["EQ_OCI"], True), key="oci")
    sb.row("Total comprehensive income for the period", sb.sumf([pat, oci]), style="tot", key="tci", label_f=mk(bk, "Total comprehensive income for the period", "p_any"))
    sb.gap()
    sb.foot(f'=IF({inp["p_any"]},"¹ PROVISIONAL - outstanding: "&{inp["prov_list"]}&" Affected totals will change once resolved (IAS 8 / IAS 34.28-30).","")', 30)
    sb.foot(f'=IF({inp["oci"]}="No OCI items - confirmed","Other comprehensive income: none (confirmed by preparer).","Other comprehensive income is taken from the ledger only; preparer confirmation that no OCI items exist is outstanding.")', 28)
    if bk.cfg.form["company"] and bk.cfg.legal_form.startswith("Public"):
        sb.foot("Earnings per share (IAS 33.66) is required for entities whose ordinary shares are publicly traded: preparer input required.", 28)
    bk.perf = sb.rows
    bk.err_ranges.append(("Performance", f"A5:D{sb.r}"))


def build_equity_stmt(bk: Book) -> None:
    f = bk.cfg.form
    sb = SB(bk, "Equity", f["soce"], "per", hdr=False)
    ws, inp = sb.ws, bk.inp
    multi = f["multi"]
    sb.seccols = "ABCDEF" if multi else "ABC"
    comps = {"cap": "C", "res": "D", "re": "E", "tot": "F"} if multi else {"tot": "C"}
    heads = [f["cap"], "Reserves", f["re"], "Total"] if multi else [f["total"]]
    hdr_row(ws, 4, ["Description", "Note"] + heads)
    widths(ws, {"A": 62, "B": 8, "C": 20, "D": 20, "E": 20, "F": 20})
    colof = (lambda k: comps[k]) if multi else (lambda k: "C")
    valcols = ["C", "D", "E"] if multi else ["C"]
    bk.soce, bk.soce_cols = {}, comps

    def cell(r: int, col: str, v: Optional[str], style: str) -> None:
        if v is None:
            put(ws, f"{col}{r}", NP, F_NOTE, al=RIGHT)
            bk.av[("Equity", r, col)] = False
        else:
            put(ws, f"{col}{r}", "=" + v, F_BASE if style == "line" else F_BOLD, fmt=NUM_FMT,
                border=B_TOP if style == "sub" else B_TOT if style == "tot" else None, al=RIGHT)
            bk.av[("Equity", r, col)] = True

    def block(tag: str, label: str, cc: ColCtx, pcol: str, ncol: str) -> None:
        sb.sec(label)
        rows: Dict[str, int] = {}
        acc: Dict[str, List[int]] = defaultdict(list)

        def write(name: str, text: str, note: str, spec: Dict[str, Callable[[], Optional[str]]], style: str = "line", accumulate: bool = True) -> int:
            r = sb.r
            put(ws, f"A{r}", ("   " if style == "line" else "") + text, F_BASE if style == "line" else F_BOLD)
            if note:
                put(ws, f"B{r}", "=" + bk.note_no_f(note), F_BASE, al=Alignment(horizontal="center"))
            vals = {k: fn() for k, fn in spec.items()}
            if multi:
                for k, v in vals.items():
                    cell(r, comps[k], v, style)
                    if accumulate:
                        acc[comps[k]].append(r)
                ok = bool(vals) and all(v is not None for v in vals.values())
                cell(r, "F", f"SUM(C{r}:E{r})" if ok else None, style)
            else:
                ok = all(v is not None for v in vals.values())
                cell(r, "C", "+".join(f"({v})" for v in vals.values()) if ok else None, style)
                if accumulate:
                    acc["C"].append(r)
            rows[name] = r
            sb.r += 1
            return r

        perf = lambda key: (f"Performance!{pcol}{bk.perf[key]}" if bk.av.get(("Performance", bk.perf[key], pcol)) else None)
        nlink = lambda key, anchor, sign=1: nref(bk, key, anchor, ncol, sign)
        res_caps = ["EQ_RES_LEGAL", "EQ_RES_OTHER", "EQ_OCI"]
        write("open", "Opening balance", "", {
            "cap": lambda: cc.per.fx("open", ["EQ_CAPITAL"], True),
            "res": lambda: cc.per.fx("open", res_caps, True),
            "re": lambda: comb(cc.per.fx("open", ["EQ_RE"], True), cc.per.fx("open", ["EQ_DRAW"], True), cc.per.fx("open", PL_CAPS, True))}, "sub")
        rp = write("profit", "Profit for the period", "", {"re": lambda: perf("pat")})
        rc = write("oci", "Other comprehensive income", "", {"res": lambda: perf("oci")})
        cellref = lambda k, row: (f"{colof(k)}{row}" if bk.av.get(("Equity", row, colof(k))) else None)
        write("tci", "Total comprehensive income for the period", "", {"res": lambda: cellref("res", rc), "re": lambda: cellref("re", rp)}, "sub", accumulate=False)
        write("contrib", f"{f['cap']} contributed / (withdrawn)", "EQUITY", {"cap": lambda: nlink("EQUITY", "cap_net")})
        write("draw", f["draw"], "EQUITY", {"re": lambda: nlink("EQUITY", "draw", -1)})
        write("resmov", "Movements in reserves recorded in the ledger", "EQUITY", {"res": lambda: nlink("EQUITY", "res_mov")})
        write("remov", "Other movements recorded in the ledger", "EQUITY", {"re": lambda: nlink("EQUITY", "re_mov")})
        r = sb.r
        put(ws, f"A{r}", "Closing balance", F_BOLD)
        allok = True
        for col in valcols:
            rs = acc[col]
            ok = bool(rs) and all(bk.av.get(("Equity", x, col)) for x in rs)
            allok = allok and ok
            cell(r, col, ("SUM(" + ",".join(f"{col}{x}" for x in rs) + ")") if ok else None, "tot")
        if multi:
            cell(r, "F", f"SUM(C{r}:E{r})" if allok else None, "tot")
        rows["close"] = r
        sb.r += 1
        bk.soce[tag] = rows
        sb.gap()

    block("cur", "Current period", bk.cur_c, "C", "C")
    block("cmp", "Comparative period", bk.cmp_c, "D", "D")
    sb.foot(f'=IF({inp["p_any"]},"\u00b9 PROVISIONAL - outstanding: "&{inp["prov_list"]}&" Profit, total comprehensive income and closing equity will change once resolved.","")', 28)
    bk.err_ranges.append(("Equity", f"A5:F{sb.r}"))


def build_position(bk: Book) -> None:
    f = bk.cfg.form
    sb = SB(bk, "Position", "Statement of financial position", "pos")
    inp, h = bk.inp, bk.has
    link = lambda key, anchor, sign=1, text_ok=False: (lambda col: nref(bk, key, anchor, col, sign, text_ok))

    def add(label, key, anchor, caps_present=True, marker="", sign=1, text_ok=False, rowkey=""):
        if not caps_present or (key, anchor) not in bk.anchor:
            return None
        kw = dict(label_f=mk(bk, label, marker)) if marker else {}
        return sb.row(label, link(key, anchor, sign, text_ok), key, key=rowkey or f"{key}_{anchor}", text_ok=text_ok, **kw)

    sb.sec("Assets")
    nca = [x for x in (add("Property and equipment", "PPE", "total", rowkey="ppe"), add("Right-of-use assets", "LEASE", "rou")) if x]
    tnca = sb.row("Total non-current assets", sb.sumf(nca), style="sub", key="tnca") if nca else None
    ca = [x for x in (add("Inventories", "INV", "total", marker="p_nrv"), add("Trade and other receivables", "REC", "total", marker="p_ecl"),
                      add("Prepayments", "PREP", "total"), add("Due from related parties", "RP", "rec"), add("Cash and cash equivalents", "CASH", "total", rowkey="cash")) if x]
    tca = sb.row("Total current assets", sb.sumf(ca), style="sub", key="tca", label_f=mk(bk, "Total current assets", "p_pbt")) if ca else None
    sb.row("Total assets", sb.sumf([x for x in (tnca, tca) if x]), style="tot", key="ta", label_f=mk(bk, "Total assets", "p_pbt"))
    sb.gap()
    sb.sec("Equity")

    def eq_direct(col: str, comp: str) -> Optional[str]:
        cc = bk.cols[col]
        taxin = f'-(N({inp["taxc_amt"]})+N({inp["taxd_amt"]}))' if col == "C" else "0"
        if comp == "cap":
            return cc.pos.fx("close", ["EQ_CAPITAL"], True)
        if comp == "res":
            return cc.pos.fx("close", ["EQ_RES_LEGAL", "EQ_RES_OTHER", "EQ_OCI"], True)
        return comb(cc.pos.fx("close", ["EQ_RE"], True), cc.pos.fx("close", ["EQ_DRAW"], True), cc.pos.fx("close", PL_CAPS, True), taxin)

    def eq_link(col: str, comp: str) -> Optional[str]:
        tag = "cur" if col == "C" else "cmp"
        row = bk.soce[tag]["close"]
        scol = bk.soce_cols["tot"] if comp == "tot" else bk.soce_cols.get(comp)
        if scol and bk.av.get(("Equity", row, scol)):
            return f"Equity!{scol}{row}"
        if comp == "tot":
            parts = [eq_direct(col, k) for k in ("cap", "res", "re")]
            return comb(*parts)
        return eq_direct(col, comp)

    if f["multi"]:
        e_rows = [sb.row(lbl, (lambda col, k=k: eq_link(col, k)), "EQUITY", key=f"eq_{k}", label_f=mk(bk, lbl, "p_any") if k == "re" else "")
                  for k, lbl in (("cap", f["cap"]), ("res", "Reserves"), ("re", f["re"]))]
        teq = sb.row("Total equity", sb.sumf(e_rows), style="sub", key="teq", label_f=mk(bk, "Total equity", "p_any"))
    else:
        teq = sb.row(f["total"], (lambda col: eq_link(col, "tot")), "EQUITY", style="sub", key="teq", label_f=mk(bk, f["total"], "p_any"))
    sb.gap()
    sb.sec("Liabilities")
    ncl = [x for x in (add("Lease liabilities - non-current", "LEASE", "nc"), add("Borrowings - non-current", "BORR", "nc"), add("Employee end-of-service benefits", "EMP", "total"),
                       add("Deferred tax liability", "TAX", "def", marker="p_tax", text_ok=True)) if x]
    tncl = sb.row("Total non-current liabilities", sb.sumf(ncl), style="sub", key="tncl") if ncl else None
    cl = [x for x in (add("Trade and other payables", "PAY", "total"), add("Due to related parties", "RP", "pay"), add("Lease liabilities - current", "LEASE", "c"),
                      add("Borrowings - current", "BORR", "c"), add("Provisions", "PROV", "total"),
                      add("Income tax payable", "TAX", "cur", marker="p_tax", text_ok=True)) if x]
    tcl = sb.row("Total current liabilities", sb.sumf(cl), style="sub", key="tcl") if cl else None
    tl = sb.row("Total liabilities", sb.sumf([x for x in (tncl, tcl) if x]), style="sub", key="tl", label_f=mk(bk, "Total liabilities", "p_tax"))
    sb.gap()
    sb.row("Total equity and liabilities", sb.sumf([teq, tl]), style="tot", key="tel", label_f=mk(bk, "Total equity and liabilities", "p_any"))
    sb.gap()
    sb.foot(f'=IF({inp["p_any"]},"¹ PROVISIONAL - outstanding: "&{inp["prov_list"]}&" Amounts marked ¹ and their totals will change once resolved.","")', 30)
    sb.foot(f'=IF({inp["f_open"]},"","Opening balances were NOT provided: closing balances that depend on them are shown as Not provided. Supply an opening trial balance or confirm commencement.")', 28)
    bk.sfp = sb.rows
    bk.err_ranges.append(("Position", f"A5:D{sb.r}"))


def build_cashflows(bk: Book) -> None:
    sb = SB(bk, "Cash flows", "Statement of cash flows - indirect method", "per")
    inp, h = bk.inp, bk.has
    per = lambda comp, caps, n=False: (lambda col: bk.cols[col].per.fx(comp, caps, n))
    sb.sec("Operating activities")
    pbt = sb.row("Profit before tax", lambda col: (f"Performance!{col}{bk.perf['pbt']}" if bk.av.get(("Performance", bk.perf["pbt"], col)) else None), key="pbt")
    items = [pbt]
    if h("OPEX_DEPR"):
        items.append(sb.row("Depreciation", per("mov", ["OPEX_DEPR"]), "PPE", key="dep"))
    wc = [("INV", ["INV", "INV_ALLOW"], "(Increase)/decrease in inventories"),
          ("REC", ["TRADE_REC", "ECL_ALLOW", "OTH_REC", "VAT_REC"], "(Increase)/decrease in trade and other receivables"),
          ("PREP", ["PREPAY"], "(Increase)/decrease in prepayments"), ("RP", ["RP_REC"], "(Increase)/decrease in amounts due from related parties"),
          ("PAY", ["TRADE_PAY", "ACCRUALS", "OTH_PAY", "VAT_PAY"], "Increase/(decrease) in trade and other payables"),
          ("RP", ["RP_PAY"], "Increase/(decrease) in amounts due to related parties"),
          ("EMP", ["EMP_BEN"], "Increase/(decrease) in employee end-of-service benefits"), ("PROV", ["PROV"], "Increase/(decrease) in provisions")]
    for note, caps, lab in wc:
        if h(*caps):
            items.append(sb.row(lab, per("mov", caps, True), note))
    cgo = sb.row("Cash generated from operations", sb.sumf(items), style="sub", key="cgo")
    ops = [cgo]
    taxcaps = ["TAX_CUR", "TAX_DEF", "TAX_PAY", "TAX_REC", "DEF_TAX"]
    if h(*taxcaps):
        ops.append(sb.row("Income tax paid (derived from ledger tax accounts)", per("mov", taxcaps, True), "TAX", key="taxpaid"))
    nop = sb.row("Net cash from operating activities", sb.sumf(ops), style="sub", key="nop")
    sb.gap()
    sb.sec("Investing activities")
    inv = []
    if h("PPE_COST"):
        inv.append(sb.row("Purchase of property and equipment, net of disposals at cost", per("mov", ["PPE_COST"], True), "PPE", key="capex"))
    ninv = sb.row("Net cash from / (used in) investing activities", sb.sumf(inv) if inv else (lambda col: "0"), style="sub", key="ninv")
    sb.gap()
    sb.sec("Financing activities")
    fin = []
    f = bk.cfg.form
    if h("EQ_CAPITAL"):
        fin.append(sb.row(f"{f['cap']} contributed / (withdrawn)", per("mov", ["EQ_CAPITAL"], True), "EQUITY"))
    if h("EQ_DRAW"):
        fin.append(sb.row(f["draw"], per("mov", ["EQ_DRAW"], True), "EQUITY"))
    if h("EQ_RE", "EQ_RES_LEGAL", "EQ_RES_OTHER"):
        fin.append(sb.row("Other equity movements recorded in the ledger (confirm cash nature)", per("mov", ["EQ_RE", "EQ_RES_LEGAL", "EQ_RES_OTHER"], True), "EQUITY"))
    if h("BORR_NC", "BORR_C"):
        fin.append(sb.row("Net proceeds from / (repayment of) borrowings", per("mov", ["BORR_NC", "BORR_C"], True), "BORR"))
    if h("ROU_ASSET", "LEASE_NC", "LEASE_C"):
        fin.append(sb.row("Net lease payments (principal and interest; gross presentation needs a lease schedule)", per("mov", ["ROU_ASSET", "LEASE_NC", "LEASE_C"], True), "LEASE"))
    nfin = sb.row("Net cash from / (used in) financing activities", sb.sumf(fin) if fin else (lambda col: "0"), style="sub", key="nfin")
    sb.gap()
    net = sb.row("Net increase / (decrease) in cash and cash equivalents", sb.sumf([nop, ninv, nfin]), style="sub", key="net")
    fx = sb.row("Effect of exchange rate changes on cash and cash equivalents", lambda col: (f'IF(ISNUMBER({inp["fx_effect"]}),{inp["fx_effect"]},IF({inp["fx"]}="No foreign currency transactions - confirmed",0,"Not assessed"))' if col == "C"
                                  else (f'IF({inp["fx"]}="No foreign currency transactions - confirmed",0,"Not assessed")' if bk.m.cper.present else None)), key="fx")
    opn = sb.row("Opening cash and cash equivalents", per("open", CASH_CAPS), "CASH", key="open")
    sb.row("Closing cash and cash equivalents", sb.sumf([net, fx, opn]), "CASH", style="tot", key="close")
    sb.gap()
    sb.foot(f'=IF({inp["f_open"]},"","Cash flows cannot be derived without opening balances: supply an opening trial balance (or confirm commencement) and, for investing / financing detail, a fixed-asset movement schedule and loan / lease schedules. No balancing figure is used.")', 40)
    sb.foot("Classification of interest and dividends (IAS 7.31-34), non-cash transactions (IAS 7.43-44) and gross investing / financing flows require preparer input; movements are derived from the net change in mapped trial-balance captions.", 30)
    bk.cf = sb.rows
    bk.err_ranges.append(("Cash flows", f"A5:D{sb.r}"))


# ----------------------------------------------------------------------------------------------
# 10. ACCOUNTING POLICIES (sheet 'Policies': notes 1-5)
# ----------------------------------------------------------------------------------------------
def fx_text(*parts: Any) -> str:
    """Compose an Excel text formula from literal strings and ('f', expr) formula fragments."""
    out = []
    for p in parts:
        if isinstance(p, tuple):
            out.append(f"({p[1]})")
        else:
            out.append(xq(p))
    f = "=" + "&".join(out)
    if len(f) > 7900:
        raise ValueError("policy formula too long")
    return f


def build_policies(bk: Book) -> None:
    ws, c, m, h, inp = bk.ws["Policies"], bk.cfg, bk.m, bk.has, bk.inp
    put(ws, "A1", "Accounting policies and basis of preparation (notes 1-5)", F_TITLE)
    put(ws, "A2", f"={inp['entity']}&\"  |  Draft for preparer review - wording is formula-driven from the Inputs sheet; nothing is inferred about the entity's choices\"", F_SUB)
    put(ws, "A3", f"{period_phrase(c, c.start, c.end)}  |  OMR", F_SUB)
    hdr_row(ws, 4, ["Heading | standard reference", "Wording", "Status"])
    widths(ws, {"A": 40, "B": 118, "C": 20})
    ws.freeze_panes = "A5"
    st = {"r": 5}
    nn = lambda key: f'"Note "&{bk.note_no_f(key)}'
    ph = lambda key, label: ("f", bk.iv(key, label))

    def head(key: str) -> None:
        r = st["r"]
        for col in "ABC":
            put(ws, f"{col}{r}", None, F_BOLD, FILL_SEC)
        mt = f'MATCH("{key}",Registers!$B$6:$B$40,0)'
        ws[f"A{r}"].value = f'=INDEX(Registers!$A$6:$A$40,{mt})&"   "&INDEX(Registers!$C$6:$C$40,{mt})'
        ws.merge_cells(f"A{r}:B{r}")
        for rg in bk.reg:
            if rg["key"] == key:
                rg["head"] = f"Policies!A{r}"
        st["r"] += 1

    def para(heading: str, *parts: Any, height: Optional[float] = None) -> int:
        r = st["r"]
        put(ws, f"A{r}", heading, F_BOLD, al=WRAP)
        f = fx_text(*parts)
        put(ws, f"B{r}", f, F_BASE, al=WRAP)
        plain = "".join(p if isinstance(p, str) else "x" * 90 for p in parts)
        ws.row_dimensions[r].height = height or est_height(plain, 125)
        put(ws, f"C{r}", f'=IF(OR(ISNUMBER(SEARCH("[Input required",B{r})),ISNUMBER(SEARCH("[Compliance statement withheld",B{r})),ISNUMBER(SEARCH("Status: Not assessed",B{r})),ISNUMBER(SEARCH("status: Not assessed",B{r}))),"INPUT REQUIRED","Drafted - preparer to review")', F_BASE, al=WRAP)
        st["r"] += 1
        return r

    first_policy_row = st["r"]
    # ---------------------------------------------------------------- Note 1
    head("ENTITY")
    para("Legal status (IAS 1.138(a))", ("f", inp["entity"]), " is a ", ("f", f'LOWER(LEFT({inp["legal_form"]},1))&MID({inp["legal_form"]},2,200)'), " registered in the Sultanate of Oman under commercial registration number ",
         ph("cr_no", "commercial registration number"), ", with its registered office at ", ph("address", "registered office address"), ".")
    para("Principal activities (IAS 1.138(b))", "The principal activities of the entity are: ", ph("activities", "principal activities"), ".")
    para("Ownership and control (IAS 24.13)", "Owner / controlling party: ", ph("owner_party", "owner / ultimate controlling party"), ". Related party matters are disclosed in ", ("f", nn("RP")), ".")
    if m.opening_status == "NIL_CONFIRMED":
        para("Period covered and commencement", f"The preparer has confirmed that the entity commenced operations on {fmt_d(c.commencement_date)}, within the period from {fmt_d(c.start)} to {fmt_d(c.end)}. "
             "Opening balances are therefore nil. The records were tested for consistency with that confirmation (see Checks).")
    else:
        para("Period covered", f"The financial statements cover the period from {fmt_d(c.start)} to {fmt_d(c.end)}"
             + ("; the financial year begins on " + fmt_d(c.fy_start) + "." if c.interim else ".")
             + (" Opening balances were supplied in the source data." if m.opening_status == "SUPPLIED" else
                " OPENING BALANCES HAVE NOT BEEN PROVIDED: statements that depend on them are shown as 'Not provided'."))
    st["r"] += 1
    # ---------------------------------------------------------------- Note 2
    head("BASIS")
    if c.framework == FRAMEWORKS[0]:
        comp = ("IF(" + inp["compliance"] + '="Confirmed by preparer","These financial statements have been prepared in accordance with IFRS Accounting Standards as issued by the International Accounting Standards Board.",'
                '"[Compliance statement withheld - IFRS compliance has not been confirmed by the preparer. Complete the disclosure and measurement review, clear every INCOMPLETE item on Checks, then confirm on Inputs.]")')
    elif c.framework == FRAMEWORKS[1]:
        comp = ("IF(" + inp["compliance"] + '="Confirmed by preparer","This interim financial information has been prepared in accordance with IAS 34 Interim Financial Reporting.",'
                '"[Compliance statement withheld - IAS 34 compliance has not been confirmed by the preparer. Complete the review, clear every INCOMPLETE item on Checks, then confirm on Inputs.]")')
    else:
        comp = '"These are management accounts prepared for internal use. They have not been prepared in full compliance with IFRS Accounting Standards and no statement of compliance is made."'
    para("Statement of compliance (IAS 1.16; IAS 34.19)", ("f", comp))
    para("Presentation framework (IAS 1.10, 15; IFRS 18)", "The primary statements follow the presentation requirements of IAS 1 Presentation of Financial Statements. "
         + ("IFRS 18 Presentation and Disclosure in Financial Statements is effective for annual periods beginning on or after 1 January 2027; this reporting period begins on or after that date, so the layout of these statements MUST be updated before issue. "
            if c.fy_start >= dt.date(2027, 1, 1) else
            "IFRS 18 (effective for annual periods beginning on or after 1 January 2027) has not been applied; the preparer must confirm it has not been early adopted. ")
         + "Amounts are presented in whole Omani Rial (OMR) to three decimals; negative amounts are shown in parentheses and confirmed zeros as a dash. 'Not provided' means the information is missing, not nil.")
    para("Basis of measurement (IAS 1.24-27)", "The financial statements are prepared on the accrual basis and the historical cost basis except where an IFRS Accounting Standard requires another measurement basis. Preparer to confirm.")
    para("Functional and presentation currency (IAS 21.9-12, 53)", ("f", f'IF({inp["ccy"]}="OMR confirmed as functional currency","The functional and presentation currency is the Omani Rial (OMR), confirmed by the preparer.","[Input required: confirm OMR as the functional currency after considering IAS 21.9-12]")'))
    para("Going concern (IAS 1.25-26)", ("f", f'IF({inp["going"]}="Assessed - no material uncertainty","Management has assessed the entity\'s ability to continue as a going concern and is not aware of material uncertainties related to events or conditions that may cast significant doubt on that ability.",'
                                          f'IF({inp["going"]}="Assessed - material uncertainty exists","Material uncertainty related to going concern exists: "&IF({inp["going_text"]}="","[Input required: describe the events or conditions and management\'s plans]",{inp["going_text"]}),"[Input required: management\'s going-concern assessment covering at least twelve months from the reporting date]"))'))
    if bk.m.cper.present and bk.m.cpos.present:
        cmp_txt = "Comparative information is presented for the preceding period and position as supplied."
    elif bk.m.cper.present or bk.m.cpos.present:
        cmp_txt = "Comparative information has been provided only in part; columns without data are marked 'Not provided'."
    else:
        cmp_txt = "Comparative information has NOT been provided; comparative columns are marked 'Not provided' (IAS 1.38; IAS 34.20)."
    if c.interim:
        cs_ = c.cmp_start or shift_year(c.start, -1)
        if abs((cs_ - shift_year(c.start, -1)).days) <= 7:
            cmp_txt += (" For interim reporting (IAS 34.20) the statement of financial position is compared with the end of the immediately preceding financial year, "
                        "and the statements of profit or loss, changes in equity and cash flows with the comparable interim period of the preceding year.")
        else:
            cmp_txt += (f" The statements of profit or loss, changes in equity and cash flows are compared with the preceding period {fmt_d(cs_)} to {fmt_d(c.cmp_end)}. "
                        "IAS 34.20(c) requires comparison with the comparable interim period of the preceding financial year and year-to-date figures; this presentation is for management reporting.")
    para("Comparative information (IAS 1.38; IAS 34.20)", cmp_txt)
    para("Opening balances", {"SUPPLIED": "Opening balances were supplied in the source data and are shown separately from current-period transactions.",
                              "NIL_CONFIRMED": "Opening balances are nil because the preparer confirmed commencement during the period and the records were found consistent (see Checks).",
                              "NOT_PROVIDED": "Opening balances were not provided and have NOT been assumed to be nil."}[m.opening_status])
    if c.interim:
        para("Interim reporting (IAS 34.15-16A, 28)", "These interim statements should be read with the annual financial statements: ", ph("annual_ref", "latest annual financial statements"),
             ". Seasonality or cyclicality: ", ph("seasonality", "seasonality / cyclicality"), ". The same accounting policies and methods of computation are applied as in the most recent annual statements unless stated (IAS 34.28).")
    para("Use of judgements and estimates", "Significant judgements and sources of estimation uncertainty are set out in ", ("f", nn("JUDG")), ".")
    st["r"] += 1
    # ---------------------------------------------------------------- Note 3
    head("STDS")
    para("Basis of this note (IAS 8.28-31)", f"The register below was compiled on {STANDARDS_REGISTER_DATE} and is evaluated against the financial year beginning {fmt_d(c.fy_start)}. "
         "Entries marked 'not re-verified' must be confirmed on ifrs.org. The register is a starting list: standards issued after its compilation date are NOT included, so the preparer must "
         "review it for this reporting period. The 2026 wording is never carried forward automatically: each run re-evaluates effective dates against the period selected.", height=70)
    window_start = c.fy_start - dt.timedelta(days=366)
    for (srow, s) in bk.std_rows:
        eff = dt.date.fromisoformat(s["effective"])
        if eff < window_start:
            continue
        status = (f"Effective for annual periods beginning on or after {fmt_d(eff)}: applies to this reporting period."
                  if eff <= c.fy_start else
                  f"Issued but not yet effective (annual periods beginning on or after {fmt_d(eff)}); early application: preparer to state whether adopted.")
        para(s["name"], status + ("" if s.get("verified") else " [Effective date not re-verified in this session.] ") + " Preparer assessment of impact: ",
             ("f", f'IF(Inputs!$C${srow}="","[Input required: assess impact on the entity]",Inputs!$C${srow})'))
    st["r"] += 1
    # ---------------------------------------------------------------- Note 4
    head("POLICIES")
    if h("REV"):
        para("Revenue | IFRS 15.31-38, 46-47",
             "Revenue from the sale of goods is recognised when control of the goods passes to the customer. Timing determined by the preparer: ", ph("rev_timing", "timing of recognition"),
             ". Revenue is measured at the transaction price - the consideration the entity expects to be entitled to - net of returns, discounts and value added tax collected on behalf of the tax authority. ",
             ("f", f'IF({inp["rev_text"]}="","[Input required: delivery terms, returns and discount arrangements]",{inp["rev_text"]})'))
    if h("INV", "INV_ALLOW", "COGS", "PURCH"):
        para("Inventories | IAS 2.9, 10, 23-27, 28-33, 34",
             "Inventories (merchandise held for resale) are measured at the lower of cost and net realisable value. Cost comprises the purchase price, import duties and non-recoverable taxes, transport and handling, less trade discounts and rebates, determined using ",
             ph("inv_cost", "inventory cost formula"), ("f", f'IF(LEFT({inp["inv_cost"]},5)="Other"," ("&{inp["inv_text"]}&")","")'),
             ". Net realisable value is the estimated selling price less the costs necessary to make the sale. The carrying amount of inventories sold is recognised as an expense in the period in which the related revenue is recognised.")
    if h("PPE_COST", "PPE_AD", "OPEX_DEPR"):
        para("Property and equipment | IAS 16.30, 50-62",
             "Property and equipment are stated at cost less accumulated depreciation and any accumulated impairment losses. Depreciation is charged on a ", ph("ppe_method", "depreciation method"),
             " basis over estimated useful lives: ", ph("ppe_lives", "useful lives by class"), ". Residual values, useful lives and methods: ", ph("ppe_resid", "residual values and review"),
             ". They are reviewed at each reporting date and changes are accounted for prospectively (IAS 8).")
        para("Impairment of non-financial assets | IAS 36.9", "At each reporting date the entity assesses whether there is any indication that an asset may be impaired. If so, the recoverable amount is estimated and an impairment loss is recognised when the carrying amount exceeds it.")
    if h("TRADE_REC", "OTH_REC", "TRADE_PAY", "CASH_BANK", "CASH_HAND", "ACCRUALS", "OTH_PAY"):
        para("Financial instruments | IFRS 9.3.1.1, 5.1.3, 5.5.15",
             "Trade receivables without a significant financing component are initially measured at their transaction price and subsequently at amortised cost less a loss allowance. The allowance is measured at lifetime expected credit losses (simplified approach). Basis adopted: ",
             ("f", f'IF({inp["ecl_text"]}="","[Input required: ECL method, ageing basis and forward-looking information]",{inp["ecl_text"]})'),
             " Assessment status: ", ("f", inp["ecl"]), ". Trade and other payables are recognised at fair value and subsequently measured at amortised cost.")
    if h("CASH_BANK", "CASH_HAND"):
        para("Cash and cash equivalents; statement of cash flows | IAS 7.6-8, 18(b), 31-34",
             "Cash comprises cash on hand and demand deposits; cash equivalents are short-term, highly liquid investments readily convertible to known amounts of cash and subject to an insignificant risk of changes in value. "
             "The statement of cash flows is prepared using the indirect method. Classification of interest and dividends: ", ph("cfint", "interest and dividend classification"), ".")
    para("Leases | IFRS 16.5-6, 22", ("f", f'IF({inp["lease"]}="IFRS 16 applied - right-of-use asset and lease liability recognised","At commencement the entity recognises a right-of-use asset and a lease liability for each lease. Lease terms: "&IF({inp["lease_text"]}="","[Input required: lease term, payments and options]",{inp["lease_text"]}),'
                                                  f'IF({inp["lease"]}="Short-term lease exemption applied","The entity applies the short-term lease exemption: payments on leases with a term of twelve months or less are recognised as an expense on a straight-line basis over the lease term. "&IF({inp["lease_text"]}="","[Input required: confirm lease terms and expiry]",{inp["lease_text"]}),'
                                                  f'IF({inp["lease"]}="Low-value asset exemption applied","The entity applies the exemption for leases of low-value assets; payments are expensed on a straight-line basis. "&IF({inp["lease_text"]}="","[Input required: confirm the assets are low-value]",{inp["lease_text"]}),'
                                                  f'IF({inp["lease"]}="No lease arrangements - confirmed","The preparer has confirmed that the entity has no lease arrangements.","[Input required: obtain the lease agreement(s) and conclude on IFRS 16. A monthly payment frequency does not establish the lease term.]"))))'))
    para("Employee benefits | IAS 19.11, 51, 155", ("f", f'IF({inp["emp"]}="Employees with end-of-service obligations","Short-term employee benefits are expensed as the related service is rendered. End-of-service benefits are accrued under applicable Omani labour legislation and contributions to the social insurance scheme are expensed when due (defined contribution). Basis: "&IF({inp["emp_text"]}="","[Input required: end-of-service basis, social insurance treatment and whether an actuarial valuation is required]",{inp["emp_text"]}),'
                                                      f'IF(OR({inp["emp"]}="No employees - confirmed",{inp["emp"]}="Employees without end-of-service obligations - confirmed"),"Employee benefit assessment confirmed by the preparer: "&{inp["emp"]}&".","[Input required: employee benefit assessment (wages are recorded in the ledger)]"))'))
    para("Provisions and contingencies | IAS 37.14, 27-28, 86", "A provision is recognised when the entity has a present obligation as a result of a past event, an outflow of resources is probable and the amount can be estimated reliably. Contingent liabilities are disclosed unless the possibility of an outflow is remote. See ", ("f", nn("CONT")), ".")
    para("Foreign currency | IAS 21.21-23, 28", ("f", f'IF({inp["fx"]}="Foreign currency transactions exist","Foreign currency transactions are translated at the spot rate on the transaction date; monetary items are retranslated at the closing rate and exchange differences are recognised in profit or loss.",'
                                                  f'IF({inp["fx"]}="No foreign currency transactions - confirmed","The preparer has confirmed that the entity has no foreign currency transactions.","[Input required: confirm whether any transactions or balances are denominated in a currency other than OMR]"))'))
    para("Income tax | IAS 12.12, 46, 58; IAS 34.30(c)", "Income tax expense comprises current and deferred tax. Current tax is the amount expected to be payable on taxable profit for the period using rates enacted or substantively enacted at the reporting date under the Income Tax Law of the Sultanate of Oman (Royal Decree 28/2009, as amended). Deferred tax is recognised on temporary differences. "
         "Tax status, regime and rate basis: ", ("f", f'IF({inp["tax_status"]}="","[Input required: tax status, applicable regime and rate basis - verify on the Oman Tax Authority portal]",{inp["tax_status"]})'),
         ". Current status of the charge: ", ("f", f'"current - "&{inp["taxc_status"]}&"; deferred - "&{inp["taxd_status"]}'), ". Current and deferred tax are computed on the Tax working sheet from the preparer's inputs (rate, tax adjustments, tax bases); no default rate is applied to accounting profit.")
    para("Value added tax | Royal Decree 121/2020", ("f", f'IF({inp["vat"]}="VAT-registered","Revenue, expenses and assets are recognised net of VAT, except where VAT incurred is not recoverable from the tax authority, in which case it forms part of the cost of the asset or expense. Net VAT recoverable or payable is presented in receivables or payables.",'
                                                       f'IF({inp["vat"]}="Not VAT-registered - confirmed","The preparer has confirmed the entity is not registered for VAT; VAT incurred is part of the cost of purchases.","[Input required: VAT registration status]"))'))
    if h("EQ_CAPITAL", "EQ_DRAW", "EQ_RE") or True:
        f = c.form
        para(f"{f['total']} | IAS 1.78(e), 79", f"{f['cap']} represents amounts contributed. {f['draw']} are amounts withdrawn and are presented as a deduction from equity "
             + ("when declared." if f["company"] else "and are not an expense of the entity."))
    para("Related parties | IAS 24.9, 18", "Parties are related to the entity if they control, are controlled by or are under common control with it, or exercise significant influence, including key management personnel. Transactions are disclosed per ", ("f", nn("RP")), ".")
    para("Events after the reporting period | IAS 10.3, 8-10", "Adjusting events are reflected in the amounts recognised; material non-adjusting events are disclosed (see ", ("f", nn("EVENTS")), ").")
    st["r"] += 1
    # ---------------------------------------------------------------- Note 5
    head("JUDG")
    para("Going concern", "Judgement. Status: ", ("f", inp["going"]), ".")
    if h("REV"):
        para("Revenue - timing and cut-off", "Judgement. ", ("f", f'IF({inp["rev_text"]}="","[Input required: cut-off, returns and discount judgements]",{inp["rev_text"]})'))
    if h("TRADE_REC", "OTH_REC"):
        para("Receivables - expected credit losses", "Estimate. ", ("f", f'"Status: "&{inp["ecl"]}&". "&IF({inp["ecl_text"]}="","[Input required: key inputs and sensitivity]",{inp["ecl_text"]})'))
    if h("INV", "INV_ALLOW"):
        para("Inventories - net realisable value and obsolescence", "Estimate. ", ("f", f'"Status: "&{inp["nrv"]}&". Stock count: "&{bk.iv("stock_count", "stock-count date and result")}'))
    if h("PPE_COST", "PPE_AD"):
        para("Property and equipment - useful lives and residual values", "Estimate. ", ("f", f'IF({inp["ppe_lives"]}="","[Input required: useful lives and residual values]",{inp["ppe_lives"]})'))
    para("Leases - term and classification of premises", "Judgement. ", ("f", f'"Status: "&{inp["lease"]}'))
    para("Income tax - status, positions and deferred tax recognition", "Judgement. ", ("f", f'IF({inp["tax_status"]}="","[Input required]",{inp["tax_status"]})'))
    para("Other judgements and estimation uncertainty identified by management", ("f", f'IF({inp["judgements"]}="","[Input required: IAS 1.122 and 125 - or confirm none]",{inp["judgements"]})'))
    bk.err_ranges.append(("Policies", f"A5:C{st['r']}"))
    bk.policy_rows = (first_policy_row, st["r"])


# ----------------------------------------------------------------------------------------------
# 11. COVERAGE TABLE, EXCEPTIONS, PREPARER GUIDE
# ----------------------------------------------------------------------------------------------
REFERENCE_TEMPLATE = ["1 Entity and period", "1 Basis of preparation", "1 Presentation and comparatives", "2 Revenue | IFRS 15.31, 38", "2 Stock | IAS 2.9, 25, 34",
                      "2 Equipment | IAS 16.30, 50-55", "2 Receivables and payables | IFRS 9", "2 Insurance and wages", "2 Premises | IFRS 16.5, 22", "2 Cash flows | IAS 7.6, 18",
                      "11 Owner transactions | IAS 24", "12 Income taxes | IAS 12, IAS 34.30(c)", "13 Financial risk | IFRS 7", "14 Completion and authorisation",
                      "3 Revenue from the sale of goods", "4 Inventories and cost of sales", "5 Operating expenses", "6 Office equipment", "7 Trade receivables", "8 Prepayments",
                      "9 Cash and cash equivalents", "10 Trade payables", "11 Owner transactions"]


def read_template_headings(path: str) -> List[str]:
    out: List[str] = []
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    names = sorted(wb.sheetnames, key=lambda n: (0 if "polic" in n.lower() else 1, wb.sheetnames.index(n)))
    for name in names:
        if name.lower() in ("policies", "notes") or "polic" in name.lower() or "note" in name.lower():
            for row in wb[name].iter_rows(values_only=True):
                v = row[0] if row else None
                if isinstance(v, str) and re.match(r"^\s*\d+(\.\d+)?\s", v):
                    out.append(re.sub(r"\s+", " ", v.strip()))
    wb.close()
    return out


def build_coverage(bk: Book) -> None:
    ws, c, m, h, inp = bk.ws["Coverage"], bk.cfg, bk.m, bk.has, bk.inp
    put(ws, "A1", "Disclosure coverage table: policies and notes", F_TITLE)
    put(ws, "A2", "Built before the notes: every heading and sub-heading, its note number, applicability, data source and destination. Status columns are formulas on the Inputs sheet.", F_SUB)
    hdr_row(ws, 5, ["Ref", "Template heading (reference / supplied template)", "Disclosure / sub-heading", "Standard reference", "Note no.", "Applicability", "Basis of assessment",
                    "Source data", "Destination in workbook", "Status", "Preparer action"])
    widths(ws, {"A": 6, "B": 36, "C": 46, "D": 26, "E": 8, "F": 18, "G": 44, "H": 34, "I": 26, "J": 22, "K": 54})
    tmpl = read_template_headings(c.template_path) if c.template_path else REFERENCE_TEMPLATE
    matched: set = set()
    q = lambda key, label: f'=IF({bk.missing(key)},"Input required","Populated")'
    LED = "Populated (formula-driven)"
    rows = [
        # (template keyword, heading, standard, note key, applicability, basis, source, destination, status formula/str, action)
        ("entity|legal", "Legal status", "IAS 1.138(a)", "ENTITY", "Applicable", "Mandatory.", "Inputs (entity, legal form, CR no., address)", "Policies - note 1", q("cr_no", ""), "Enter CR number and address."),
        ("activit|entity", "Principal activities", "IAS 1.138(b)", "ENTITY", "Applicable", "Mandatory.", "Inputs: principal activities", "Policies - note 1", q("activities", ""), "Describe activities."),
        ("owner|control", "Ownership / ultimate controlling party", "IAS 24.13", "ENTITY", "Applicable", "Mandatory.", "Inputs: owner / parent", "Policies - note 1", q("owner_party", ""), "Name the owner/controlling party."),
        ("basis", "Statement of compliance / reporting framework", "IAS 1.16; IAS 34.19", "BASIS", "Applicable", f"Framework selected: {c.framework}.", "Inputs: framework, compliance confirmation", "Policies - note 2",
         q("compliance", ""), "Confirm only after the review is complete."),
        ("basis|present", "Basis of measurement and presentation", "IAS 1.24-27", "BASIS", "Applicable", "Mandatory.", "Program text (preparer to confirm)", "Policies - note 2", "Drafted - preparer to review", "Confirm."),
        ("basis", "Functional and presentation currency", "IAS 21.9-12, 53", "BASIS", "Applicable", "Mandatory.", "Inputs: functional currency confirmation", "Policies - note 2", q("ccy", ""), "Confirm OMR."),
        ("basis", "Going concern", "IAS 1.25-26", "BASIS", "Applicable", "Mandatory.", "Inputs: going concern assessment", "Policies - note 2", q("going", ""), "Management assessment required."),
        ("present|compar", "Comparative information", "IAS 1.38; IAS 34.20", "BASIS", "Applicable", "Comparatives " + ("provided" if (m.cper.present or m.cpos.present) else "NOT supplied") + ".",
         "Optional comparative files", "All primary statements", LED if (m.cper.present or m.cpos.present) else "Not provided - data required", "Supply comparative trial balances."),
        ("present|basis", "Opening balances / commencement", "IAS 1.40A; IAS 8", "BASIS", "Applicable", "Opening status: " + m.opening_status.replace("_", " ").lower() + ".", "Opening TB / commencement confirmation", "Trial balance col G",
         LED if m.opening_status != "NOT_PROVIDED" else "Not provided - data required", "Supply opening TB or confirm commencement."),
        ("present", "Interim reporting specifics", "IAS 34.15-16A, 28", "BASIS", "Applicable" if c.interim else "Not applicable", "Interim period selected." if c.interim else "Annual statements.", "Inputs: annual reference, seasonality, interim tax",
         "Policies - note 2", q("seasonality", "") if c.interim else "Not applicable (assessed)", "Complete if interim."),
        ("", "New and amended Standards (effective / not yet effective)", "IAS 8.28-31", "STDS", "Applicable", "Register evaluated against the financial year start; not carried forward from prior years.", "Standards register + Inputs section H", "Policies - note 3",
         f'=IF(COUNTIF(Inputs!$D$5:$D$400,"MISSING")=0,"Populated","Input required")', "Assess each standard; verify the register on ifrs.org."),
        ("revenue", "Revenue recognition policy", "IFRS 15.31-38", "POLICIES", "Applicable" if h("REV") else "Not applicable", "Revenue accounts mapped." if h("REV") else "No revenue accounts in ledger.", "Inputs: timing, terms", "Policies - note 4",
         q("rev_timing", "") if h("REV") else "Not applicable (assessed)", "Choose timing; describe terms."),
        ("stock|invent", "Inventories - cost formula and NRV", "IAS 2.9, 25, 34", "POLICIES", "Applicable" if h("INV") else "Not applicable", "Inventory accounts mapped." if h("INV") else "No inventory accounts.", "Inputs: cost formula, NRV status", "Policies - note 4",
         q("inv_cost", "") if h("INV") else "Not applicable (assessed)", "Choose cost formula; complete stock count / NRV review."),
        ("equipment|ppe", "Property and equipment, depreciation", "IAS 16.30, 50-55", "POLICIES", "Applicable" if h("PPE_COST") else "Not applicable", "PPE accounts mapped." if h("PPE_COST") else "No PPE accounts.", "Inputs: method, lives, residual", "Policies - note 4",
         q("ppe_lives", "") if h("PPE_COST") else "Not applicable (assessed)", "Enter useful lives and residual values (not inferred)."),
        ("", "Impairment of non-financial assets", "IAS 36.9", "POLICIES", "Applicable" if h("PPE_COST") else "Not applicable", "PPE present." if h("PPE_COST") else "No PPE.", "Program text", "Policies - note 4", "Drafted - preparer to review", "Assess indicators."),
        ("receiv|financial", "Receivables, ECL and payables", "IFRS 9.5.5.15", "POLICIES", "Applicable" if h("TRADE_REC", "TRADE_PAY") else "Not applicable", "Receivable / payable accounts mapped.", "Inputs: ECL status and method", "Policies - note 4; Notes",
         q("ecl", "") if h("TRADE_REC") else "Drafted - preparer to review", "Obtain ageing and subsequent receipts."),
        ("cash", "Cash equivalents; indirect-method cash flows", "IAS 7.6-8, 18, 31-34", "POLICIES", "Applicable", "Mandatory.", "Inputs: interest / dividend classification", "Policies - note 4; Cash flows", "Drafted - preparer to review", "Choose classification."),
        ("premises|lease", "Leases", "IFRS 16.5, 22", "POLICIES", "Applicable" if h("OPEX_RENT", "ROU_ASSET", "LEASE_NC", "LEASE_C") else "Requires input", "Rent expense / lease accounts present." if h("OPEX_RENT", "ROU_ASSET") else "No rent in ledger - confirm no leases.", "Inputs: lease status and terms", "Policies - note 4; Note leases",
         q("lease", ""), "Obtain lease(s); conclude on IFRS 16."),
        ("insur|wage|employ", "Employee benefits", "IAS 19.11, 51", "POLICIES", "Applicable" if h("OPEX_STAFF", "EMP_BEN") else "Requires input", "Staff costs present." if h("OPEX_STAFF") else "Confirm employee position.", "Inputs: employee status, basis", "Policies - note 4; Note employee benefits",
         q("emp", ""), "Confirm end-of-service and social-insurance position."),
        ("", "Provisions and contingent liabilities", "IAS 37.14, 86", "POLICIES", "Applicable", "Assessment mandatory.", "Inputs: contingencies", "Policies - note 4; Contingencies", q("cont", ""), "Assess."),
        ("", "Foreign currency", "IAS 21.21-28", "POLICIES", "Requires input", "Ledger in OMR; foreign transactions cannot be ruled out from the ledger alone.", "Inputs: foreign currency status", "Policies - note 4", q("fx", ""), "Confirm."),
        ("tax", "Income tax policy and status", "IAS 12.12, 46; IAS 34.30(c)", "POLICIES", "Applicable", "Mandatory; no default rate.", "Inputs: tax status", "Policies - note 4; Income tax note", q("tax_status", ""), "Enter status and assessment."),
        ("", "Value added tax", "Royal Decree 121/2020", "POLICIES", "Requires input", "VAT registration cannot be inferred.", "Inputs: VAT status", "Policies - note 4", q("vat", ""), "Confirm registration."),
        ("owner|equity", "Owner's / shareholders' equity policy", "IAS 1.78(e), 79", "POLICIES", "Applicable", "Mandatory.", "Program text by legal form", "Policies - note 4", "Drafted - preparer to review", "Confirm."),
        ("", "Significant judgements and estimation uncertainty", "IAS 1.122, 125", "JUDG", "Applicable", "Mandatory.", "Inputs", "Policies - note 5", q("judgements", ""), "Document judgements."),
        ("revenue", "Revenue note", "IFRS 15.113-115", "REV", "Applicable" if h("REV") else "Not applicable", "", "Trial balance (REV)", "Notes", LED if h("REV") else "Not applicable (assessed)", ""),
        ("cost of sales", "Cost of sales note", "IAS 2.36", "COS", "Applicable" if h(*COS_CAPS) else "Not applicable", "", "Trial balance (COS)", "Notes", LED if h(*COS_CAPS) else "Not applicable (assessed)", ""),
        ("operating", "Operating expenses note", "IAS 1.99-105", "OPEX", "Applicable" if h(*OPEX_CAPS) else "Not applicable", "", "Trial balance (OPEX)", "Notes", LED if h(*OPEX_CAPS) else "Not applicable (assessed)", ""),
        ("equipment", "Property and equipment reconciliation", "IAS 16.73-79", "PPE", "Applicable" if h("PPE_COST") else "Not applicable", "", "Trial balance (opening, movements, closing)", "Notes",
         (LED if m.cx.avail.get(("BS", "open")) else "Movement schedule not available") if h("PPE_COST") else "Not applicable (assessed)", "Supply opening TB / fixed-asset register."),
        ("inventories", "Inventories note and reconciliation", "IAS 2.36", "INV", "Applicable" if h("INV") else "Not applicable", "", "Trial balance", "Notes",
         (LED if m.cx.avail.get(("BS", "open")) else "Movement schedule not available") if h("INV") else "Not applicable (assessed)", ""),
        ("receiv", "Trade and other receivables note", "IFRS 7.35A-38", "REC", "Applicable" if h("TRADE_REC") else "Not applicable", "", "Trial balance; Inputs ECL", "Notes", LED if h("TRADE_REC") else "Not applicable (assessed)", "Ageing: input."),
        ("prepay", "Prepayments note", "IAS 1.54(h)", "PREP", "Applicable" if h("PREPAY") else "Not applicable", "", "Trial balance", "Notes", LED if h("PREPAY") else "Not applicable (assessed)", ""),
        ("cash", "Cash and cash equivalents note", "IAS 7.45-48", "CASH", "Applicable", "", "Trial balance", "Notes", LED, "Confirm restrictions."),
        ("payable", "Trade and other payables note", "IAS 1.54(k)", "PAY", "Applicable" if h("TRADE_PAY", "ACCRUALS", "OTH_PAY") else "Not applicable", "", "Trial balance", "Notes", LED if h("TRADE_PAY", "ACCRUALS", "OTH_PAY") else "Not applicable (assessed)", ""),
        ("owner|equity", "Equity note", "IAS 1.78(e), 79", "EQUITY", "Applicable", "", "Trial balance", "Notes; Equity", LED, "Confirm statutory reserve (companies)."),
        ("tax", "Tax and deferred tax working", "IAS 12.46-47, 51, 81(c), 81(g)", "TAX", "Applicable", "Mandatory; rate, tax bases and adjustments are preparer inputs.", "Tax working sheet; Inputs", "Tax working; Notes",
         f'=IF(\'Tax working\'!$C${TW["complete"]},"Populated","Input required")', "Complete the Tax working inputs."),
        ("tax", "Income tax note", "IAS 12.79-81", "TAX", "Applicable", "Mandatory; outstanding items provisional.", "Trial balance; Inputs tax", "Notes", f'=IF({inp["p_tax"]},"Provisional - tax outstanding","Populated")', "Provide current / deferred tax."),
        ("owner|related", "Related parties", "IAS 24.13-24", "RP", "Applicable", "A silent ledger is not evidence of nil.", "Inputs section G", "Notes", q("rp", ""), "Complete the related-party assessment."),
        ("", "Commitments", "IAS 16.74(c); IFRS 16.60", "COMMIT", "Applicable", "A silent ledger is not evidence of nil.", "Inputs", "Notes", q("commit", ""), "Assess."),
        ("", "Contingencies", "IAS 37.86", "CONT", "Applicable", "A silent ledger is not evidence of nil.", "Inputs", "Notes", q("cont", ""), "Assess."),
        ("completion|authoris", "Events after the reporting period; authorisation", "IAS 10.17-21", "EVENTS", "Applicable", "Mandatory.", "Inputs; ledger entries after the reporting date", "Notes", q("events", ""), "Assess; enter authorisation date."),
        ("risk", "Financial risk management", "IFRS 7.31-42", "FINRISK", "Applicable", "Financial instruments exist.", "Trial balance; Inputs", "Notes", "Input required", "Complete credit, liquidity, market risk disclosures."),
        ("", "Other income / finance income and costs", "IAS 1.97; IFRS 7.20", "OTHINC" if h("OTH_INC") else "FIN", "Applicable" if h("OTH_INC", "FIN_INC", "FIN_COST") else "Not applicable", "", "Trial balance", "Notes",
         LED if h("OTH_INC", "FIN_INC", "FIN_COST") else "Not applicable (assessed)", ""),
        ("", "Borrowings, provisions, employee-benefit notes", "IFRS 7.7; IAS 37.84; IAS 19", "BORR" if h("BORR_NC", "BORR_C") else "PROV", "Applicable" if h("BORR_NC", "BORR_C", "PROV", "EMP_BEN") else "Not applicable", "",
         "Trial balance", "Notes", LED if h("BORR_NC", "BORR_C", "PROV", "EMP_BEN") else "Not applicable (assessed)", "Terms and schedules: input."),
        ("", "Earnings per share", "IAS 33.2", "", "Applicable" if c.legal_form.startswith("Public") else "Not applicable", "Applies only if ordinary shares are publicly traded.", "-", "-",
         "Input required" if c.legal_form.startswith("Public") else "Not applicable (assessed)", ""),
        ("", "Segment information", "IFRS 8.2", "", "Not applicable", "IFRS 8 applies only to entities with publicly traded instruments.", "-", "-", "Not applicable (assessed)", "Reassess if the entity lists."),
    ]
    r = 6
    for i, (kw, heading, std, key, appl, basis, src, dest, status, action) in enumerate(rows):
        tm = ""
        if kw:
            cands = [t for t in tmpl if re.search(kw, t, re.I)]
            fresh = [t for t in cands if t not in matched]
            if cands:
                tm = (fresh or cands)[0]
                matched.add(tm)
        put(ws, f"A{r}", f"C{i + 1:02d}", F_NOTE)
        put(ws, f"B{r}", tm or "(no template heading - added by program)", F_BASE if tm else F_NOTE, al=WRAP)
        put(ws, f"C{r}", heading, F_BOLD, al=WRAP)
        put(ws, f"D{r}", std, F_BASE, al=WRAP)
        if key and key in bk.note_keys:
            put(ws, f"E{r}", "=" + bk.note_no_f(key), F_BASE)
        put(ws, f"F{r}", appl, F_BASE)
        put(ws, f"G{r}", basis, F_BASE, al=WRAP)
        put(ws, f"H{r}", src, F_BASE, al=WRAP)
        put(ws, f"I{r}", dest, F_BASE, al=WRAP)
        put(ws, f"J{r}", status, F_BASE, al=WRAP)
        put(ws, f"K{r}", action, F_NOTE, al=WRAP)
        ws.row_dimensions[r].height = 30
        r += 1
    for t in tmpl:
        if t not in matched:
            put(ws, f"A{r}", f"T{r - 5:02d}", F_NOTE)
            put(ws, f"B{r}", t, F_BASE, al=WRAP)
            put(ws, f"C{r}", "Template heading not matched to a program disclosure", F_FLAG, al=WRAP)
            put(ws, f"F{r}", "Requires input", F_BASE)
            put(ws, f"J{r}", "Preparer review", F_BASE)
            put(ws, f"K{r}", "Decide applicability and add the disclosure manually if required.", F_NOTE, al=WRAP)
            r += 1
    ws.freeze_panes = "D6"
    ws.auto_filter.ref = f"A5:K{r - 1}"
    ws.conditional_formatting.add(f"J6:J{r}", FormulaRule(formula=['OR(LEFT(J6,5)="Input",LEFT(J6,3)="Not ",LEFT(J6,5)="Movem",LEFT(J6,5)="Provi")'], fill=FILL_WARN))
    bk.err_ranges.append(("Coverage", f"A6:K{r}"))


def build_exceptions(bk: Book) -> None:
    ws, m = bk.ws["Exceptions"], bk.m
    put(ws, "A1", "Exceptions: data-quality and mapping items found at generation", F_TITLE)
    put(ws, "A2", "Static list produced by Python when the workbook was generated. Nothing was deleted or changed automatically; flagged items are included in the figures unless stated.", F_SUB)
    hdr_row(ws, 5, ["#", "Severity", "Category", "File", "Worksheet", "Row(s)", "Account", "Description", "Treatment / action"])
    widths(ws, {"A": 5, "B": 10, "C": 30, "D": 30, "E": 14, "F": 14, "G": 22, "H": 90, "I": 56})
    order = {"High": 0, "Medium": 1, "Low": 2, "Info": 3}
    exs = sorted(m.exceptions, key=lambda e: (order.get(e["sev"], 9), e["cat"]))
    for i, e in enumerate(exs):
        r = 6 + i
        for col, v in zip("ABCDEFGHI", [i + 1, e["sev"], e["cat"], e["file"], e["sheet"], str(e["row"]) if e["row"] != "" else None, e["account"] or None, e["text"], e["action"]]):
            put(ws, f"{col}{r}", v, F_BASE, al=WRAP if col in "HI" else None)
        if e["sev"] == "High":
            ws[f"B{r}"].fill = FILL_FAIL
        elif e["sev"] == "Medium":
            ws[f"B{r}"].fill = FILL_WARN
    if not exs:
        put(ws, "A6", "No exceptions were detected.", F_BASE)
    bk.n_exc = len(exs)
    ws.freeze_panes = "A6"
    ws.auto_filter.ref = f"A5:I{max(6, 5 + len(exs))}"


def build_guide(bk: Book) -> None:
    ws, c, m, inp = bk.ws["Preparer guide"], bk.cfg, bk.m, bk.inp
    put(ws, "A1", "Preparer guide: instructions, outstanding information and limitations", F_TITLE)
    put(ws, "A2", "Preparation instructions are kept here and on Inputs - not on the primary statements.", F_SUB)
    widths(ws, {"A": 6, "B": 70, "C": 28, "D": 70})
    r = 4

    def sec(t: str) -> None:
        nonlocal r
        for col in "ABCD":
            put(ws, f"{col}{r}", t if col == "B" else None, F_BOLD, FILL_SEC)
        r += 1

    def line(b: str, cc: Any = None, d: Any = None, h: float = 0) -> None:
        nonlocal r
        put(ws, f"B{r}", b, F_BASE, al=WRAP)
        if cc is not None:
            put(ws, f"C{r}", cc, F_BASE, al=WRAP)
        if d is not None:
            put(ws, f"D{r}", d, F_BASE, al=WRAP)
        ws.row_dimensions[r].height = h or est_height(str(b), 75)
        r += 1

    sec("1. Workflow")
    for i, t in enumerate(["Review 'Exceptions': unbalanced journals, duplicates (never deleted), out-of-period lines, missing accounts, mapping exceptions.",
                           "Review 'Mapping': confirm or correct every caption (column D) and mark Approved = Y.",
                           "If accounts were classified from narratives, check column K of 'Journal' line by line and correct (blue cells).",
                           "Complete 'Inputs': every row marked Required that shows MISSING. Blank = missing; a typed 0 = confirmed nil.",
                           "Complete 'Tax working' (rate, tax depreciation, adjustments, tax bases); set 'Tax amounts source' on Inputs. Statements show Outstanding until current and deferred tax are both computed.",
                           "Post any adjustments (ECL allowance, inventory write-down, unrecorded accruals) in the ledger and re-run. Statements flag these as provisional until resolved.",
                           "Review 'Checks': every line must be PASS before issue. INCOMPLETE = information missing; FAIL = arithmetic or reference error.",
                           "Excel opens this file with automatic recalculation. If the file opens in Protected View, click 'Enable Editing' so formulas calculate."], 1):
        line(f"{i}. {t}")
    sec("2. Colour code")
    put(ws, f"B{r}", "Blue text on yellow = input cell (edit)", F_INPUT, FILL_IN)
    r += 1
    put(ws, f"B{r}", "Black = formula (do not overwrite)", F_BASE)
    r += 1
    put(ws, f"B{r}", "Grey italic 'Not provided' = information missing (never a zero)", F_NOTE)
    r += 1
    put(ws, f"B{r}", "Dash (-) = confirmed or calculated nil", F_BASE)
    r += 2
    sec("3. Data still required (determined by the program at generation)")
    if bk.needs:
        for t in bk.needs:
            line("- " + t)
    else:
        line("None identified.")
    sec("4. Outstanding preparer inputs (live - from Inputs)")
    put(ws, f"B{r}", "Input", F_BOLD)
    put(ws, f"C{r}", "Status", F_BOLD)
    r += 1
    for key, row in bk.inp_row.items():
        if row and ws.parent["Inputs"][f"E{row}"].value == "Yes" and ws.parent["Inputs"][f"D{row}"].value and str(ws.parent["Inputs"][f"D{row}"].value).startswith("=IF(OR("):
            put(ws, f"B{r}", f"=Inputs!B{row}", F_BASE, al=WRAP)
            put(ws, f"C{r}", f"=Inputs!D{row}", F_BASE)
            r += 1
    put(ws, f"B{r}", "Provisional items (affect profit, equity or liabilities):", F_BOLD)
    put(ws, f"C{r}", f'=IF({inp["p_any"]},{inp["prov_list"]},"None")', F_BASE, al=WRAP)
    r += 2
    sec("5. Analytical observations (indicative only - NOT adopted as policy or estimate)")
    if bk.has("PPE_COST", "OPEX_DEPR"):
        cc = bk.cur_c
        dep, cost = cc.per.fx("mov", ["OPEX_DEPR"]), cc.pos.fx("close", ["PPE_COST"]) or cc.per.fx("movdr", ["PPE_COST"])
        mo = months_between(c.start, c.end)
        if dep and cost and mo:
            line("Implied useful life of property and equipment", f'=IFERROR(IF({dep}=0,"No depreciation charged","Depreciation of "&TEXT({dep},"#,##0.000")&" on cost "&TEXT({cost},"#,##0.000")&" over {mo} months implies about "&TEXT(({cost})/(({dep})/{mo}*12),"0.0")&" years if residual value is nil."),"")',
                 "Compare with management's estimate on Inputs (useful lives). The ledger does not establish the useful life.", 45)
    if bk.is_j:
        line("Journal period covered", f"{m.cur.dates[0]:%d-%b-%Y} to {m.cur.dates[1]:%d-%b-%Y}" if m.cur.dates else "n/a", "Reporting period selected: " + f"{c.start:%d-%b-%Y} to {c.end:%d-%b-%Y}")
        line("Journal lines / distinct journals", f"{len(m.cur.lines)} lines")
    sec("6. Limitations")
    for t in ["The workbook is arithmetically driven by the supplied data. A balancing workbook does not establish compliance with IFRS Accounting Standards or IAS 34.",
              "Nothing is assumed for: opening balances, inventory cost formula, useful lives, lease terms, tax status or rate, ECL allowance, related parties, commitments, contingencies or subsequent events.",
              "Cash flows are derived from net movements of mapped captions. Gross investing / financing flows, disposal proceeds, non-cash transactions and the classification of interest need schedules.",
              "Statutory references (Income Tax Law - Royal Decree 28/2009 as amended; VAT Law - Royal Decree 121/2020) are pointers only; verify the current text, effective dates and status on the Oman Tax Authority portal and in the Official Gazette."]:
        line("- " + t)


# ----------------------------------------------------------------------------------------------
# 12b. TAX WORKING: current tax, deferred tax and IAS 12.81(c) reconciliation (all inputs by the preparer)
# ----------------------------------------------------------------------------------------------
def build_tax_working(bk: Book) -> None:
    ws, c, m, inp, h = bk.ws["Tax working"], bk.cfg, bk.m, bk.inp, bk.has
    T = TW
    put(ws, "A1", "Tax working: current tax, deferred tax and reconciliation of the tax expense", F_TITLE)
    put(ws, "A2", f"={inp['entity']}&\"  |  {period_phrase(c, c.start, c.end)}  |  OMR\"", F_SUB)
    put(ws, "A3", "Yellow cells are INPUTS. No tax rate, tax depreciation or tax base is assumed: blank = not provided (result shows 'Outstanding'); a typed 0 = confirmed nil. "
                  "Results feed the statements when 'Tax amounts source' on Inputs = 'Tax working sheet'.", F_NOTE, al=WRAP)
    ws.merge_cells("A3:F3")
    ws.row_dimensions[3].height = 30
    widths(ws, {"A": 66, "B": 18, "C": 20, "D": 20, "E": 20, "F": 48})
    cur = bk.cur_c

    def sec(r: int, text: str) -> None:
        for col in "ABCDEF":
            put(ws, f"{col}{r}", text if col == "A" else None, F_BOLD, FILL_SEC)

    def lab(r: int, text: str, bold: bool = False, note: str = "") -> None:
        put(ws, f"A{r}", text, F_BOLD if bold else F_BASE, al=WRAP)
        if note:
            put(ws, f"F{r}", note, F_NOTE, al=WRAP)

    def inp_cell(ref: str, v: Any = None, fmt: str = NUM_FMT):
        return put(ws, ref, v, F_INPUT, FILL_IN, fmt=fmt, al=RIGHT)

    def calc(ref: str, f: str, bold: bool = False, fmt: str = NUM_FMT, border: Optional[Border] = None):
        return put(ws, ref, "=" + f, F_BOLD if bold else F_BASE, fmt=fmt, al=RIGHT, border=border)

    def np_or(f: Optional[str]) -> str:
        return f if f is not None else '"Not provided"'

    # ---------------- A. method and rate
    sec(5, "A. Method and rates")
    lab(T["method"], "Tax method", note="Annual: tax on taxable profit. Interim: estimated average annual effective rate applied to year-to-date profit (IAS 34.30(c)).")
    cell = inp_cell(f"C{T['method']}", "Not selected", "@")
    dv = DataValidation(type="list", formula1=f"=Registers!$R${bk.list_row['taxm']}:$R${bk.list_row['taxm'] + len(OPTS['taxm']) - 1}", allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(cell)
    lab(T["rate"], "Tax rate enacted or substantively enacted (annual computation and deferred tax)",
        note="Obtain from the Income Tax Law and the Oman Tax Authority. Secondary sources report 15% standard and 3% for qualifying small taxpayers (all conditions must be met) - verify before use.")
    inp_cell(f"C{T['rate']}", None, "0.00%")
    lab(T["aaetr"], "Estimated average annual effective tax rate (interim method only)", note="Applied to year-to-date profit before tax as the TOTAL (current + deferred) tax expense; current tax is the remainder after deferred tax (IAS 34.B12-B14).")
    inp_cell(f"C{T['aaetr']}", None, "0.00%")
    lab(T["regime"], "Tax status / regime (from Inputs)")
    put(ws, f"C{T['regime']}", f'=IF({inp["tax_status"]}="","[Input required on Inputs]",{inp["tax_status"]})', F_BASE, al=Alignment(wrap_text=True))
    ws.merge_cells(f"C{T['regime']}:F{T['regime']}")
    # ---------------- B. current tax
    sec(11, "B. Current tax")
    pbt = f"Performance!C{bk.perf['pbt']}" if bk.av.get(("Performance", bk.perf["pbt"], "C")) else None
    lab(T["pbt"], "Accounting profit before tax (from the statement of profit or loss)", True)
    put(ws, f"C{T['pbt']}", ("=" + pbt) if pbt else NP, F_BOLD if pbt else F_NOTE, fmt=NUM_FMT, al=RIGHT)
    lab(T["dep"], "Add: accounting depreciation (ledger)")
    calc(f"C{T['dep']}", np_or(cur.per.fx("mov", ["OPEX_DEPR"])))
    lab(T["nonded"], "Add: other non-deductible expenses", note="Enter positive. Obtain from the preparer's review of expenses against the Income Tax Law.")
    inp_cell(f"C{T['nonded']}")
    lab(T["taxdep"], "Less: tax depreciation / capital allowances", note="Enter positive. Rates and rules from the Income Tax Law and executive regulations - not defaulted here.")
    inp_cell(f"C{T['taxdep']}")
    lab(T["exempt"], "Less: exempt / non-taxable income")
    inp_cell(f"C{T['exempt']}")
    lab(T["otherperm"], "Add / (less): other permanent adjustments (signed)")
    inp_cell(f"C{T['otherperm']}")
    lab(T["taxable_pre"], "Taxable profit before losses", True)
    calc(f"C{T['taxable_pre']}", f'IF(AND(ISNUMBER(C{T["pbt"]}),COUNT(C{T["dep"]}:C{T["otherperm"]})=5),C{T["pbt"]}+C{T["dep"]}+C{T["nonded"]}-C{T["taxdep"]}-C{T["exempt"]}+C{T["otherperm"]},"Outstanding")', True, border=B_TOP)
    lab(T["losses"], "Less: tax losses brought forward utilised", note="Enter positive. Secondary sources: five-year carry-forward, no carry-back (verify limits and conditions).")
    inp_cell(f"C{T['losses']}")
    lab(T["taxable"], "Taxable profit", True)
    calc(f"C{T['taxable']}", f'IF(AND(ISNUMBER(C{T["taxable_pre"]}),ISNUMBER(C{T["losses"]})),MAX(0,C{T["taxable_pre"]}-C{T["losses"]}),"Outstanding")', True, border=B_TOP)
    lab(T["tax_amt"], "Tax at the applicable rate (annual computation)")
    calc(f"C{T['tax_amt']}", f'IF(AND(ISNUMBER(C{T["taxable"]}),ISNUMBER(C{T["rate"]})),ROUND(C{T["taxable"]}*C{T["rate"]},3),"Outstanding")')
    lab(T["discrete"], "Interim only: tax effect of discrete items in the period (blank = nil)")
    inp_cell(f"C{T['discrete']}")
    lab(T["cur_method"], "Current tax for the period (annual: on taxable profit; interim: total at the estimated annual rate less deferred tax)", True)
    calc(f"C{T['cur_method']}", f'IF(LEFT(C{T["method"]},6)="Annual",C{T["tax_amt"]},IF(LEFT(C{T["method"]},7)="Interim",IF(AND(ISNUMBER(C{T["pbt"]}),ISNUMBER(C{T["aaetr"]}),ISNUMBER(C{T["dt_exp"]})),ROUND(C{T["pbt"]}*C{T["aaetr"]},3)+N(C{T["discrete"]})-C{T["dt_exp"]},"Outstanding"),"Outstanding"))', True)
    lab(T["prior"], "Adjustment for prior periods - under / (over) provision (blank = nil)")
    inp_cell(f"C{T['prior']}")
    lab(T["cur_total"], "Total current tax required", True)
    calc(f"C{T['cur_total']}", f'IF(ISNUMBER(C{T["cur_method"]}),C{T["cur_method"]}+N(C{T["prior"]}),"Outstanding")', True, border=B_TOP)
    lab(T["cur_led"], "Less: current tax already recorded in the ledger")
    calc(f"C{T['cur_led']}", np_or(cur.per.fx("mov", ["TAX_CUR"])))
    lab(T["cur_new"], "Current tax to recognise now (feeds Inputs / statements)", True)
    calc(f"C{T['cur_new']}", f'IF(AND(ISNUMBER(C{T["cur_total"]}),ISNUMBER(C{T["cur_led"]})),C{T["cur_total"]}-C{T["cur_led"]},"Outstanding")', True, border=B_TOT)
    # ---------------- C. deferred tax
    sec(29, "C. Deferred tax (IAS 12.15-33): temporary differences at the reporting date")
    for col, t in zip("ABCDE", ["Item", "Carrying amount", "Tax base (tax written-down value)", "Temporary difference: taxable / (deductible)", "Deferred tax liability / (asset)"]):
        put(ws, f"{col}30", t, F_HDR, FILL_HDR, al=Alignment(wrap_text=True, horizontal="center", vertical="center"))
    ws.row_dimensions[30].height = 42
    rate = f"$C${T['rate']}"
    rows = [("d_ppe", "Property and equipment", "PPE", "total", "asset", h("PPE_COST", "PPE_AD")),
            ("d_inv", "Inventories", "INV", "total", "asset", h("INV", "INV_ALLOW")),
            ("d_rec", "Trade and other receivables (net of ECL allowance)", "REC", "total", "asset", h("TRADE_REC", "OTH_REC", "ECL_ALLOW")),
            ("d_emp", "Employee end-of-service benefits (liability)", "EMP", "total", "liab", h("EMP_BEN")),
            ("d_oth", "Other provisions and accruals (liability) - enter both amounts", "", "", "liab", False)]
    for key, text, nkey, anchor, kind, present in rows:
        r = T[key]
        lab(r, text)
        nrow = bk.anchor.get((nkey, anchor)) if nkey else None
        if present and nrow and bk.av.get(("Notes", nrow, "C")):
            put(ws, f"B{r}", f"=Notes!C{nrow}", F_BASE, fmt=NUM_FMT, al=RIGHT)
        else:
            inp_cell(f"B{r}")
        inp_cell(f"C{r}")
        diff = f"B{r}-C{r}" if kind == "asset" else f"C{r}-B{r}"
        calc(f"D{r}", f'IF(AND(ISNUMBER(B{r}),ISNUMBER(C{r})),{diff},IF(AND(B{r}="",C{r}=""),"n/a","Outstanding"))')
        calc(f"E{r}", f'IF(ISNUMBER(D{r}),IF(ISNUMBER({rate}),ROUND(D{r}*{rate},3),"Outstanding"),D{r})')
    r = T["d_loss"]
    lab(r, "Unused tax losses carried forward after utilisation (deductible) - enter 0 if none", note="Deferred tax asset arises only if recognition criteria are met (below).")
    put(ws, f"B{r}", None, F_BASE, FILL_GREY)
    inp_cell(f"C{r}")
    calc(f"D{r}", f'IF(ISNUMBER(C{r}),-C{r},"Outstanding")')
    calc(f"E{r}", f'IF(ISNUMBER(D{r}),IF(ISNUMBER({rate}),ROUND(D{r}*{rate},3),"Outstanding"),D{r})')
    r = T["d_tot"]
    lab(r, "Total before the recognition test", True)
    calc(f"E{r}", f'IF(COUNTIF(E{T["d_ppe"]}:E{T["d_loss"]},"Outstanding")>0,"Outstanding",SUM(E{T["d_ppe"]}:E{T["d_loss"]}))', True, border=B_TOP)
    r = T["dta_flag"]
    lab(r, "Deferred tax assets: is recovery against probable future taxable profit supported? (IAS 12.24, 34)")
    cell = inp_cell(f"C{r}", "Not assessed", "@")
    dv2 = DataValidation(type="list", formula1=f"=Registers!$R${bk.list_row['dta']}:$R${bk.list_row['dta'] + len(OPTS['dta']) - 1}", allow_blank=True)
    ws.add_data_validation(dv2)
    dv2.add(cell)
    E = lambda k: f"E{T[k]}"
    rng = f"E{T['d_ppe']}:E{T['d_loss']}"
    lab(T["dtl"], "Deferred tax liability (taxable differences)")
    calc(f"C{T['dtl']}", f'IF(ISNUMBER({E("d_tot")}),SUMIF({rng},">0"),"Outstanding")')
    lab(T["dta_pre"], "Deferred tax asset before the recognition test (deductible differences and losses)")
    calc(f"C{T['dta_pre']}", f'IF(ISNUMBER({E("d_tot")}),-SUMIF({rng},"<0"),"Outstanding")')
    lab(T["dta_rec"], "Deferred tax asset recognised")
    calc(f"C{T['dta_rec']}", f'IF(NOT(ISNUMBER(C{T["dta_pre"]})),"Outstanding",IF(C{T["dta_pre"]}=0,0,IF(LEFT(C{T["dta_flag"]},3)="Yes",C{T["dta_pre"]},IF(LEFT(C{T["dta_flag"]},2)="No",0,"Outstanding"))))')
    lab(T["dt_net"], "Net deferred tax liability / (asset) at the reporting date", True,
        note="Offset presented only if a legal right of set-off exists (IAS 12.74): confirm.")
    calc(f"C{T['dt_net']}", f'IF(AND(ISNUMBER(C{T["dtl"]}),ISNUMBER(C{T["dta_rec"]})),C{T["dtl"]}-C{T["dta_rec"]},"Outstanding")', True, border=B_TOP)
    lab(T["dt_open"], "Opening net deferred tax liability / (asset)")
    if m.opening_status != "NOT_PROVIDED":
        led = cur.per.fx("open", ["DEF_TAX"], True)
        calc(f"C{T['dt_open']}", np_or(led))
    else:
        calc(f"C{T['dt_open']}", f'IF(ISNUMBER(C{T["dt_open_in"]}),C{T["dt_open_in"]},"Outstanding")')
    lab(T["dt_open_in"], "Opening net deferred tax if not available from the ledger (input)")
    inp_cell(f"C{T['dt_open_in']}")
    lab(T["dt_exp"], "Deferred tax expense / (credit) required", True)
    calc(f"C{T['dt_exp']}", f'IF(AND(ISNUMBER(C{T["dt_net"]}),ISNUMBER(C{T["dt_open"]})),C{T["dt_net"]}-C{T["dt_open"]},"Outstanding")', True)
    lab(T["dt_led"], "Less: deferred tax expense already recorded in the ledger")
    calc(f"C{T['dt_led']}", np_or(cur.per.fx("mov", ["TAX_DEF"])))
    lab(T["dt_new"], "Deferred tax to recognise now (feeds Inputs / statements)", True)
    calc(f"C{T['dt_new']}", f'IF(AND(ISNUMBER(C{T["dt_exp"]}),ISNUMBER(C{T["dt_led"]})),C{T["dt_exp"]}-C{T["dt_led"]},"Outstanding")', True, border=B_TOT)
    # ---------------- D. reconciliation
    sec(49, "D. Reconciliation of the tax expense to accounting profit (IAS 12.81(c))")
    num = lambda *refs: "AND(" + ",".join(f"ISNUMBER({x})" for x in refs) + ")"
    lab(T["r_pbt"], "Accounting profit before tax")
    calc(f"C{T['r_pbt']}", f"C{T['pbt']}")
    lab(T["r_rate"], "Tax at the applicable rate")
    calc(f"C{T['r_rate']}", f'IF({num("C%d" % T["pbt"], rate)},ROUND(C{T["pbt"]}*{rate},3),"Outstanding")')
    lab(T["r_nonded"], "Tax effect of non-deductible expenses")
    calc(f"C{T['r_nonded']}", f'IF({num("C%d" % T["nonded"], rate)},ROUND(C{T["nonded"]}*{rate},3),"Outstanding")')
    lab(T["r_exempt"], "Tax effect of exempt income")
    calc(f"C{T['r_exempt']}", f'IF({num("C%d" % T["exempt"], rate)},-ROUND(C{T["exempt"]}*{rate},3),"Outstanding")')
    lab(T["r_other"], "Tax effect of other permanent adjustments")
    calc(f"C{T['r_other']}", f'IF({num("C%d" % T["otherperm"], rate)},ROUND(C{T["otherperm"]}*{rate},3),"Outstanding")')
    lab(T["r_prior"], "Under / (over) provision in respect of prior periods")
    calc(f"C{T['r_prior']}", f"N(C{T['prior']})")
    lab(T["r_resid"], "Other differences (unrecognised deferred tax assets, rate differences, opening balances): investigate", note="Should be nil when all differences are explained; rounding up to 0.001 per line is tolerated.")
    calc(f"C{T['r_resid']}", f'IF(AND(ISNUMBER(C{T["r_total"]}),COUNT(C{T["r_rate"]}:C{T["r_prior"]})=5),C{T["r_total"]}-SUM(C{T["r_rate"]}:C{T["r_prior"]}),"Outstanding")')
    lab(T["r_total"], "Total income tax expense (current + deferred required)", True)
    calc(f"C{T['r_total']}", f'IF(AND(ISNUMBER(C{T["cur_total"]}),ISNUMBER(C{T["dt_exp"]})),C{T["cur_total"]}+C{T["dt_exp"]},"Outstanding")', True, border=B_TOT)
    lab(T["r_etr"], "Effective tax rate")
    calc(f"C{T['r_etr']}", f'IF(AND(ISNUMBER(C{T["r_total"]}),ISNUMBER(C{T["pbt"]})),IF(C{T["pbt"]}=0,"n/a",C{T["r_total"]}/C{T["pbt"]}),"Outstanding")', fmt="0.00%")
    lab(T["complete"], "Working complete (current and deferred tax both computed)", True)
    calc(f"C{T['complete']}", f'AND(ISNUMBER(C{T["cur_new"]}),ISNUMBER(C{T["dt_new"]}))', True, fmt="General")
    ws.conditional_formatting.add(f"B{T['d_ppe']}:E{T['complete']}", FormulaRule(formula=[f'B{T["d_ppe"]}="Outstanding"'], font=Font(name=FONT, size=10, color="C00000", italic=True)))
    ws.conditional_formatting.add(f"C6:C{T['r_etr']}", FormulaRule(formula=['C6="Outstanding"'], font=Font(name=FONT, size=10, color="C00000", italic=True)))
    ws.freeze_panes = "B5"
    bk.err_ranges.append(("Tax working", f"A5:E{T['complete']}"))


def add_tax_note_links(bk: Book, nb: "NB") -> None:
    """Reconciliation and deferred-tax-by-origin lines of the income tax note, linked to the Tax working."""
    T = TW
    tw = lambda col, key: (lambda cc: f"'Tax working'!{col}{T[key]}" if cc is bk.cur_c else None)
    nb.sub("Reconciliation of tax expense to accounting profit (IAS 12.81(c)) - from the Tax working")
    for key, label in (("r_pbt", "Accounting profit before tax"), ("r_rate", "Tax at the applicable rate"), ("r_nonded", "Non-deductible expenses"), ("r_exempt", "Exempt income"),
                       ("r_other", "Other permanent adjustments"), ("r_prior", "Prior-period under / (over) provision"), ("r_resid", "Other differences (to investigate)")):
        nb.line(label, tw("C", key))
    nb.line("Total income tax expense required", tw("C", "r_total"), style="sub")
    r = nb.line("Effective tax rate", tw("C", "r_etr"))
    nb.ws[f"C{r}"].number_format = "0.00%"
    nb.sub("Deferred tax by temporary difference (IAS 12.81(g)) - from the Tax working")
    for key, label in (("d_ppe", "Property and equipment"), ("d_inv", "Inventories"), ("d_rec", "Trade and other receivables"), ("d_emp", "Employee end-of-service benefits"),
                       ("d_oth", "Other provisions and accruals"), ("d_loss", "Unused tax losses")):
        nb.line(label, tw("E", key))
    nb.line("Net deferred tax liability / (asset)", tw("C", "dt_net"), style="sub")


# ----------------------------------------------------------------------------------------------
# 15. WORD (AND PDF) REPORT - a formatted transcription of the CALCULATED workbook
# ----------------------------------------------------------------------------------------------
def temp_copy(path: Path, retries: int = 6) -> Path:
    """Private copy for all post-save work, so the saved file is never held open (Excel, OneDrive sync, antivirus)."""
    d = Path(tempfile.mkdtemp(prefix="fsg_work_"))
    dst = d / path.name
    last: Optional[Exception] = None
    for _ in range(retries):
        try:
            shutil.copyfile(str(path), str(dst))
            return dst
        except OSError as e:
            last = e
            time.sleep(1.0)
    raise InputError(f"Cannot read {path.name} ({last}). Close the file in Excel, pause OneDrive syncing or choose a local output folder (for example C:\\FSGen\\out), then run again.")


def has_cached_values(path: Path) -> bool:
    wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    try:
        for row in wb["Position"].iter_rows(min_row=5, max_row=30, min_col=3, max_col=3, values_only=True):
            if row[0] is not None:
                return True
    finally:
        wb.close()
    return False


def _amt(v: Any, pct: bool = False) -> Tuple[str, bool]:
    """(text, is_missing_marker)"""
    if v is None or v == "":
        return "", False
    if isinstance(v, bool):
        return ("TRUE" if v else "FALSE"), False
    if isinstance(v, (int, float)):
        if pct:
            return f"{v * 100:,.2f}%", False
        if abs(v) < 0.0005:
            return "-", False
        return (f"({abs(v):,.3f})" if v < 0 else f"{v:,.3f}"), False
    s = str(v)
    return s, s in (NP, "Outstanding", "Not assessed", "n/a", "n/p")


def build_word(calc: Any, out_path: Path, banner: str = "") -> Path:
    """calc: an openpyxl Workbook holding calculated values (or a path to a workbook saved with values)."""
    try:
        from docx import Document
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Cm, Pt, RGBColor
    except ImportError:
        raise InputError("The Word report needs the 'python-docx' package: run  pip install python-docx  (see requirements.txt).")
    if getattr(sys, "frozen", False) and getattr(sys, "_MEIPASS", None):
        # one-file executable: python-docx resolves its header/footer templates as 'docx/parts/../templates'; the 'parts' folder must exist on disk
        os.makedirs(os.path.join(sys._MEIPASS, "docx", "parts"), exist_ok=True)
    wb = calc if hasattr(calc, "sheetnames") else openpyxl.load_workbook(str(calc), data_only=True)

    def inputs_val(label: str) -> Any:
        for r in wb["Inputs"].iter_rows(min_row=5, values_only=True):
            if r[1] == label:
                return r[2]
        return None

    entity = inputs_val("Entity name") or "Entity"
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.0)
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.0)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Arial", Pt(9.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    NAVY_RGB = RGBColor(0x1F, 0x38, 0x64)
    for name, size in (("Heading 1", 15), ("Heading 2", 11.5), ("Title", 24)):
        hs = doc.styles[name]
        hs.font.name, hs.font.size, hs.font.bold, hs.font.color.rgb = "Arial", Pt(size), True, NAVY_RGB
        hs.element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")

    def shade(cell, hex_: str) -> None:
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"), shd.set(qn("w:color"), "auto"), shd.set(qn("w:fill"), hex_)
        tcPr.append(shd)

    def border(cell, top: Optional[str] = None, bottom: Optional[str] = None) -> None:
        tcPr = cell._tc.get_or_add_tcPr()
        b = OxmlElement("w:tcBorders")
        for edge, val in (("top", top), ("bottom", bottom)):
            if val:
                el = OxmlElement(f"w:{edge}")
                el.set(qn("w:val"), val), el.set(qn("w:sz"), "6" if val == "single" else "4"), el.set(qn("w:color"), "404040")
                if val == "double":
                    el.set(qn("w:sz"), "4")
                b.append(el)
        tcPr.append(b)

    def put_text(cell, text: str, bold: bool = False, italic: bool = False, right: bool = False, size: float = 9, color: Optional[RGBColor] = None, center: bool = False) -> None:
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = p.paragraph_format.space_before = Pt(1.5)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if right else (WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT)
        run = p.add_run(text)
        run.bold, run.italic, run.font.size = bold, italic, Pt(size)
        if color is not None:
            run.font.color.rgb = color

    GREY, RED = RGBColor(0x7F, 0x7F, 0x7F), RGBColor(0xC0, 0x00, 0x00)

    def para(text: str, bold: bool = False, italic: bool = False, size: float = 9.5, color: Optional[RGBColor] = None, after: float = 4, align=None) -> Any:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(after)
        if align is not None:
            p.alignment = align
        r = p.add_run(text)
        r.bold, r.italic, r.font.size = bold, italic, Pt(size)
        if color is not None:
            r.font.color.rgb = color
        return p

    def table(ncols: int, widths_cm: Sequence[float]) -> Any:
        t = doc.add_table(rows=0, cols=ncols)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        tblPr = t._tbl.tblPr
        lay = OxmlElement("w:tblLayout")
        lay.set(qn("w:type"), "fixed")
        tblPr.append(lay)
        for i, w in enumerate(widths_cm):          # grid widths are what Word and LibreOffice honour
            t.columns[i].width = Cm(w)
        return t

    def add_row(t, cells: Sequence[str], widths_cm: Sequence[float], bold: bool = False, italic_flags: Sequence[bool] = (), fill: Optional[str] = None, top: Optional[str] = None,
                bottom: Optional[str] = None, size: float = 9, header: bool = False) -> None:
        row = t.add_row()
        for i, txt in enumerate(cells):
            c = row.cells[i]
            c.width = Cm(widths_cm[i])
            missing = i < len(italic_flags) and italic_flags[i]
            put_text(c, txt, bold=bold or header, italic=missing, right=(i > 0 and not header and i != 1 and not (len(cells) > 2 and i == 1)) or (header and i > 1),
                     size=size, color=(GREY if missing else (RGBColor(255, 255, 255) if header else None)), center=(i == 1 and len(cells) > 2))
            if fill:
                shade(c, fill)
            if top or bottom:
                border(c, top, bottom)
        if header:
            trPr = row._tr.get_or_add_trPr()
            h = OxmlElement("w:tblHeader")
            h.set(qn("w:val"), "true")
            trPr.append(h)
        return row

    def footer_fields() -> None:
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = fp.add_run(f"{entity} - draft financial statements - not audited; no compliance with IFRS is asserted - page ")
        r.font.size = Pt(7.5)
        for instr in ("PAGE",):
            run = fp.add_run()
            run.font.size = Pt(7.5)
            f1, f2, f3 = OxmlElement("w:fldChar"), OxmlElement("w:instrText"), OxmlElement("w:fldChar")
            f1.set(qn("w:fldCharType"), "begin")
            f2.set(qn("xml:space"), "preserve")
            f2.text = instr
            f3.set(qn("w:fldCharType"), "end")
            run._r.append(f1), run._r.append(f2), run._r.append(f3)
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hr = hp.add_run(f"{entity}  |  DRAFT" + (f"  |  {banner}" if banner else ""))
        hr.font.size, hr.font.color.rgb = Pt(7.5), GREY

    footer_fields()
    # ------------------------------------------------ cover and status
    chk = wb["Checks"]
    overall, counts = chk["B4"].value, chk["C4"].value
    period_line = wb["Performance"]["A3"].value or ""
    for _ in range(4):
        doc.add_paragraph()
    doc.add_paragraph(entity, style="Title")
    para("Financial statements - draft for preparer review", bold=True, size=14, color=NAVY_RGB, after=6)
    para(str(period_line), size=11, after=14)
    if banner:
        t = table(1, [17])
        add_row(t, [banner], [17], bold=True, fill="FFF2CC", size=9.5)
        para("", after=8)
    t = table(2, [5.0, 12.0])
    add_row(t, ["Workbook checks", f"{overall}   ({counts})"], [5.0, 12.0], fill="F2F2F2")
    prov = ""
    for r in wb["Position"].iter_rows(min_row=5, values_only=True):
        if r[0] and str(r[0]).startswith("\u00b9 PROVISIONAL"):
            prov = str(r[0])
    add_row(t, ["Provisional items", prov.replace("\u00b9 PROVISIONAL - outstanding: ", "").split(" Amounts marked")[0] or "None"], [5.0, 12.0])
    add_row(t, ["Currency / rounding", "Omani Rial (OMR), three decimals; negatives in parentheses; a dash is a confirmed nil; 'Not provided' / 'Outstanding' means information is missing"], [5.0, 12.0])
    para("", after=6)
    para("Contents: Statement of financial position - Statement of profit or loss and other comprehensive income - Statement of changes in equity - Statement of cash flows - "
         "Notes 1-5 (basis of preparation and accounting policies) - Supporting notes - Appendix A: Tax working - Appendix B: Checks and outstanding items.", italic=True, size=8.5, color=GREY)
    doc.add_page_break()

    # ------------------------------------------------ primary statements
    def statement(sheet: str) -> None:
        ws = wb[sheet]
        doc.add_heading(str(ws["A1"].value), level=1)
        para(str(ws["A2"].value), size=8.5, color=GREY, after=0)
        para(str(ws["A3"].value), size=8.5, color=GREY, after=6)
        hdr = [c.value for c in ws[4]]
        ncols = max(i for i, v in enumerate(hdr) if v not in (None, "")) + 1
        first, note_w = (8.2, 1.2) if ncols <= 4 else (5.0, 1.2)
        widths_cm = [first, note_w] + [(17 - first - note_w) / (ncols - 2)] * (ncols - 2)
        t = table(ncols, widths_cm)
        add_row(t, [str(h) if h not in (None,) else "" for h in hdr[:ncols]], widths_cm, header=True, fill="1F3864")
        notes_after: List[str] = []
        for r in range(5, ws.max_row + 1):
            a = ws.cell(row=r, column=1)
            vals = [ws.cell(row=r, column=c).value for c in range(2, ncols + 1)]
            if a.value in (None, "") and all(v in (None, "") for v in vals):
                continue
            label = str(a.value) if a.value is not None else ""
            has_vals = any(v not in (None, "") for v in vals[1:])
            if not has_vals and not (a.fill and a.fill.fgColor and a.fill.fgColor.rgb not in (None, "00000000")):
                if (a.font and a.font.i) or label.startswith("\u00b9") or len(label) > 70:
                    if label.strip():
                        notes_after.append(label)
                    continue
            if a.fill and a.fill.fill_type == "solid" and not has_vals:
                add_row(t, [label] + [""] * (ncols - 1), widths_cm, bold=True, fill="DDEBF7")
                continue
            cells, flags = [label.strip() if not a.font.b else label], [False]
            note = vals[0]
            cells.append(str(int(note)) if isinstance(note, (int, float)) else (str(note) if note else ""))
            flags.append(False)
            for v in vals[1:]:
                txt, miss = _amt(v)
                cells.append(txt)
                flags.append(miss)
            bold = bool(a.font.b)
            dbl = any(ws.cell(row=r, column=c).border.bottom and ws.cell(row=r, column=c).border.bottom.style == "double" for c in range(3, ncols + 1))
            sgl = any(ws.cell(row=r, column=c).border.top and ws.cell(row=r, column=c).border.top.style for c in range(3, ncols + 1))
            add_row(t, cells, widths_cm, bold=bold, italic_flags=flags, top="single" if (bold and sgl) else None, bottom="double" if dbl else None)
        for n in notes_after:
            para(n, italic=True, size=8, color=GREY, after=2)
        doc.add_page_break()

    for sh in ("Position", "Performance", "Equity", "Cash flows"):
        statement(sh)

    # ------------------------------------------------ notes 1-5 (policies)
    doc.add_heading("Notes to the financial statements", level=1)
    para("Notes 1-5: reporting entity, basis of preparation and accounting policies. Text in [square brackets] is information the preparer has not yet supplied.", italic=True, size=8.5, color=GREY)
    ws = wb["Policies"]
    for r in range(5, ws.max_row + 1):
        a, b = ws.cell(row=r, column=1).value, ws.cell(row=r, column=2).value
        if a and re.match(r"^\d+\s{3}", str(a)):
            doc.add_heading(str(a), level=2)
        elif a and b:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(4)
            r1 = p.add_run(str(a) + ". ")
            r1.bold, r1.font.size = True, Pt(9)
            parts = re.split(r"(\[[^\]]*\])", str(b))
            for part in parts:
                rr = p.add_run(part)
                rr.font.size = Pt(9)
                if part.startswith("["):
                    rr.font.color.rgb, rr.italic = RED, True
    doc.add_page_break()

    # ------------------------------------------------ supporting notes
    ws = wb["Notes"]
    cur_t: List[Any] = [None]
    flags_pending: List[str] = []
    w3 = [10.2, 3.4, 3.4]
    doc.add_heading("Supporting notes", level=1)
    para(f"Balances are at the reporting date; flows are for the reporting period. Comparative columns show 'Not provided' where no comparative data was supplied.", italic=True, size=8.5, color=GREY)

    def flush_flags() -> None:
        for fl in flags_pending:
            para("Preparer note: " + fl, italic=True, size=7.5, color=RED, after=1)
        flags_pending.clear()

    for r in range(5, ws.max_row + 1):
        a = ws.cell(row=r, column=1)
        c_, d_, e_ = (ws.cell(row=r, column=k).value for k in (3, 4, 5))
        label = str(a.value) if a.value is not None else ""
        if re.match(r"^\d+\s{3}", label):
            cur_t[0] = None
            flush_flags()
            doc.add_heading(label, level=2)
            continue
        if c_ in (None, "") and d_ in (None, ""):
            if not label.strip():
                continue
            cur_t[0] = None
            flush_flags()
            if a.font.b:
                para(label.strip(), bold=True, size=9, after=2)
            else:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(3)
                for part in re.split(r"(\[[^\]]*\])", label):
                    rr = p.add_run(part)
                    rr.font.size = Pt(8)
                    rr.italic = True
                    rr.font.color.rgb = RED if part.startswith("[") else GREY
            continue
        if cur_t[0] is None:
            cur_t[0] = table(3, w3)
            add_row(cur_t[0], ["OMR", "Current", "Comparative"], w3, header=True, fill="1F3864")
        ct, cm_ = _amt(c_, pct=str(ws.cell(row=r, column=3).number_format).endswith("%"))
        dt_, dm = _amt(d_)
        bold = bool(a.font.b)
        dbl = bool(ws.cell(row=r, column=3).border.bottom and ws.cell(row=r, column=3).border.bottom.style == "double")
        add_row(cur_t[0], [label if bold else label.strip(), ct, dt_], w3, bold=bold, italic_flags=[False, cm_, dm], top="single" if bold else None, bottom="double" if dbl else None)
        if e_:
            flags_pending.append(str(e_))
    flush_flags()
    doc.add_page_break()

    # ------------------------------------------------ appendix A: tax working
    if "Tax working" in wb.sheetnames:
        ws = wb["Tax working"]
        doc.add_heading("Appendix A - Tax working", level=1)
        para("Current tax, deferred tax and the reconciliation of the tax expense. Rates, tax depreciation and tax bases are the preparer's inputs; 'Outstanding' = not yet provided.", italic=True, size=8.5, color=GREY)
        wA = [8.4, 2.3, 2.3, 2.0, 2.0]
        tA = table(5, wA)
        for r in range(5, TW["complete"] + 1):
            a = ws.cell(row=r, column=1)
            vals = [ws.cell(row=r, column=c).value for c in range(2, 6)]
            if a.value in (None, "") and all(v in (None, "") for v in vals):
                continue
            label = str(a.value or "")
            if a.fill and a.fill.fill_type == "solid" and a.fill.fgColor.rgb in ("00DDEBF7", "FFDDEBF7") and all(v in (None, "") for v in vals):
                add_row(tA, [label, "", "", "", ""], wA, bold=True, fill="DDEBF7", size=8)
                continue
            if r == 30:
                add_row(tA, [label] + [str(v or "") for v in vals], wA, header=True, fill="1F3864", size=7.5)
                continue
            cells, flags = [label], [False]
            for c_i, v in enumerate(vals, start=2):
                txt, miss = _amt(v, pct=str(ws.cell(row=r, column=c_i).number_format).endswith("%"))
                if r in range(TW["method"], TW["regime"] + 1) and c_i == 2:
                    txt = ""
                cells.append(txt)
                flags.append(miss)
            if r in (TW["method"], TW["regime"], TW["dta_flag"]):       # long text values: merge B..E, left aligned
                row_ = add_row(tA, [label, "", "", "", ""], wA, bold=False, size=8)
                mc = row_.cells[1].merge(row_.cells[4])
                put_text(mc, str(vals[1] or ""), size=8)
                continue
            add_row(tA, cells, wA, bold=bool(a.font.b), italic_flags=flags, size=8, top="single" if (a.font.b and ws.cell(row=r, column=3).border.top.style) else None)
        doc.add_page_break()

    # ------------------------------------------------ appendix B: checks and outstanding items
    doc.add_heading("Appendix B - Checks and outstanding items", level=1)
    para(f"Workbook checks: {overall}  ({counts}). PASS = agrees and nothing missing; INCOMPLETE = information missing or not reviewed; FAIL = arithmetic or reference error. "
         "The workbook is the controlling document; every figure above is transcribed from it.", size=8.5, after=6)
    wB = [1.2, 8.0, 2.6, 2.6, 2.6]
    tB = table(5, wB)
    add_row(tB, ["ID", "Check not yet passing", "Expected", "Actual", "Status"], wB, header=True, fill="1F3864", size=8)
    n_np = 0
    for row in chk.iter_rows(min_row=8, values_only=True):
        if row[0] and str(row[0]).startswith("K") and row[6] in ("INCOMPLETE", "FAIL"):
            e1, m1 = _amt(row[3])
            a1, m2 = _amt(row[4])
            add_row(tB, [str(row[0]), str(row[1])[:150], e1, a1, str(row[6])], wB, italic_flags=[False, False, m1, m2, False], size=7.5, fill="FCE4D6" if row[6] == "FAIL" else None)
            n_np += 1
    if n_np == 0:
        para("All checks pass.", bold=True)
    miss = [r[1] for r in wb["Inputs"].iter_rows(min_row=5, values_only=True) if len(r) > 3 and r[3] == "MISSING"]
    para("", after=4)
    para(f"Required preparer inputs still missing: {len(miss)}", bold=True, size=9.5, after=2)
    for x in miss:
        para("- " + str(x), size=8, after=0)
    doc.save(str(out_path))
    return out_path


# ----------------------------------------------------------------------------------------------
# 16. BUILT-IN CALCULATION ENGINE  (evaluates the workbook's own formulas - no Excel / LibreOffice needed)
# ----------------------------------------------------------------------------------------------
class XErr:
    """An Excel error value (#N/A, #VALUE! ...)."""
    def __init__(self, code: str):
        self.code = code

    def __repr__(self) -> str:
        return self.code


E_NA, E_VALUE, E_DIV0, E_REF, E_NAME = XErr("#N/A"), XErr("#VALUE!"), XErr("#DIV/0!"), XErr("#REF!"), XErr("#NAME?")


class Arr:
    """A rectangular range of values (row-major)."""
    def __init__(self, rows: List[List[Any]]):
        self.rows = rows

    def flat(self) -> List[Any]:
        return [v for r in self.rows for v in r]

    def shape(self) -> Tuple[int, int]:
        return len(self.rows), (len(self.rows[0]) if self.rows else 0)


class UnsupportedFormula(Exception):
    pass


_TOKEN = re.compile(r"""\s*(?:
    (?P<str>"(?:[^"]|"")*")
  | (?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<func>[A-Za-z][A-Za-z0-9\.]*)\(
  | (?P<ref>(?:(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_\.]*)!)?\$?[A-Za-z]{1,3}\$?\d+(?::\$?[A-Za-z]{1,3}\$?\d+)?)
  | (?P<bool>TRUE|FALSE)
  | (?P<op><>|<=|>=|[-+*/^&=<>(),%])
)""", re.X | re.I)


def _col_num(s: str) -> int:
    n = 0
    for ch in s.upper():
        n = n * 26 + ord(ch) - 64
    return n


def _parse_ref(tok: str, cur_sheet: str) -> tuple:
    sheet = cur_sheet
    if "!" in tok:
        sh, tok = tok.rsplit("!", 1)
        sheet = sh[1:-1].replace("''", "'") if sh.startswith("'") else sh
    parts = tok.replace("$", "").split(":")
    cells = []
    for p in parts:
        m = re.match(r"([A-Za-z]+)(\d+)$", p)
        cells.append((int(m.group(2)), _col_num(m.group(1))))
    if len(cells) == 1:
        return ("cell", sheet, cells[0][0], cells[0][1])
    (r1, c1), (r2, c2) = cells
    return ("range", sheet, min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2))


class _Parser:
    def __init__(self, text: str, sheet: str):
        self.sheet = sheet
        self.toks: List[Tuple[str, str]] = []
        pos = 0
        text = text.strip()
        while pos < len(text):
            m = _TOKEN.match(text, pos)
            if not m or m.end() == pos:
                if text[pos:].strip() == "":
                    break
                raise UnsupportedFormula(f"cannot tokenise {text[pos:pos + 25]!r}")
            kind = m.lastgroup
            self.toks.append((kind, m.group(kind)))
            pos = m.end()
        self.i = 0

    def peek(self) -> Tuple[str, str]:
        return self.toks[self.i] if self.i < len(self.toks) else ("end", "")

    def take(self) -> Tuple[str, str]:
        t = self.peek()
        self.i += 1
        return t

    def parse(self) -> tuple:
        node = self.cmp()
        if self.i != len(self.toks):
            raise UnsupportedFormula("trailing tokens")
        return node

    def cmp(self) -> tuple:
        n = self.cat()
        while self.peek()[0] == "op" and self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.take()[1]
            n = ("bin", op, n, self.cat())
        return n

    def cat(self) -> tuple:
        n = self.add()
        while self.peek() == ("op", "&"):
            self.take()
            n = ("bin", "&", n, self.add())
        return n

    def add(self) -> tuple:
        n = self.mul()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            n = ("bin", op, n, self.mul())
        return n

    def mul(self) -> tuple:
        n = self.pow()
        while self.peek()[0] == "op" and self.peek()[1] in ("*", "/"):
            op = self.take()[1]
            n = ("bin", op, n, self.pow())
        return n

    def pow(self) -> tuple:
        n = self.unary()
        while self.peek() == ("op", "^"):
            self.take()
            n = ("bin", "^", n, self.unary())
        return n

    def unary(self) -> tuple:
        if self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            return ("neg", self.unary()) if op == "-" else self.unary()
        return self.primary()

    def primary(self) -> tuple:
        kind, val = self.take()
        if kind == "num":
            return ("lit", float(val))
        if kind == "str":
            return ("lit", val[1:-1].replace('""', '"'))
        if kind == "bool":
            return ("lit", val.upper() == "TRUE")
        if kind == "ref":
            return _parse_ref(val, self.sheet)
        if kind == "func":
            args: List[tuple] = []
            if self.peek() == ("op", ")"):
                self.take()
            else:
                while True:
                    args.append(self.cmp())
                    t = self.take()
                    if t == ("op", ")"):
                        break
                    if t != ("op", ","):
                        raise UnsupportedFormula("bad argument list")
            return ("func", val.upper(), args)
        if (kind, val) == ("op", "("):
            n = self.cmp()
            if self.take() != ("op", ")"):
                raise UnsupportedFormula("missing )")
            return n
        raise UnsupportedFormula(f"unexpected token {val!r}")


def _is_err(v: Any) -> bool:
    return isinstance(v, XErr)


def _num(v: Any) -> Any:
    """Coerce to float (Excel arithmetic rules); returns XErr on failure."""
    if isinstance(v, XErr):
        return v
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip().replace(",", ""))
        except ValueError:
            return E_VALUE
    return E_VALUE


def _xtext(v: Any) -> Any:
    if isinstance(v, XErr):
        return v
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        if v == int(v) and abs(v) < 1e15:
            return str(int(v))
        return format(v, ".15g")
    return str(v)


def _cmp_key(v: Any, other: Any) -> Tuple[int, Any]:
    if v is None:
        v = "" if isinstance(other, str) else (False if isinstance(other, bool) else 0.0)
    if isinstance(v, bool):
        return (3, v)
    if isinstance(v, (int, float)):
        return (1, float(v))
    return (2, str(v).lower())


def _xround(x: float, n: int) -> float:
    q = Decimal(1).scaleb(-n)
    return float(Decimal(repr(x)).quantize(q, rounding=ROUND_HALF_UP))


def _fmt_text(v: Any, fmt: str) -> Any:
    if isinstance(v, XErr):
        return v
    f = fmt.strip()
    if f.lower() == "dd mmmm yyyy":
        n = _num(v)
        if _is_err(n):
            return n
        d = from_excel(n)
        return f"{d.day:02d} {d.strftime('%B %Y')}"
    n = _num(v)
    if _is_err(n):
        return n
    if f == "#,##0.000":
        return f"{n:,.3f}"
    if f == "0.0":
        return f"{_xround(n, 1):.1f}"
    if f == "0.00%":
        return f"{_xround(n * 100, 2):.2f}%"
    return _xtext(n)


def _criterion(crit: Any):
    """Return a predicate implementing Excel's COUNTIF/SUMIFS criterion semantics."""
    if isinstance(crit, XErr):
        return lambda v: False
    op, operand = "=", crit
    if isinstance(crit, str):
        m = re.match(r"^(<>|<=|>=|<|>|=)(.*)$", crit, re.S)
        if m:
            op, operand = m.group(1), m.group(2)
    if isinstance(operand, bool):
        return lambda v, o=operand: isinstance(v, bool) and v == o and op == "="
    num_operand = None
    if isinstance(operand, (int, float)):
        num_operand = float(operand)
    elif isinstance(operand, str):
        try:
            num_operand = float(operand.strip())
        except ValueError:
            num_operand = None
    if num_operand is not None:
        def pred_num(v, op=op, n=num_operand, s=str(operand).strip().lower()):
            if isinstance(v, bool) or isinstance(v, XErr):
                return op == "<>"
            if isinstance(v, (int, float)):
                x = float(v)
                return {"=": x == n, "<>": x != n, "<": x < n, ">": x > n, "<=": x <= n, ">=": x >= n}[op]
            if isinstance(v, str) and op in ("=", "<>"):
                eq = v.strip().lower() == s
                return eq if op == "=" else not eq
            return op == "<>"
        return pred_num
    s = "" if operand is None else str(operand)
    if op in ("=", "<>") and re.search(r"[*?~]", s):
        rx = re.compile(_wild(s), re.I | re.S)
        return (lambda v, rx=rx, op=op: (bool(rx.fullmatch(_xtext(v) if not isinstance(v, XErr) else "")) if op == "=" else not rx.fullmatch(_xtext(v) if not isinstance(v, XErr) else "")))
    low = s.lower()
    if op == "=":
        return lambda v, low=low: (not isinstance(v, XErr)) and ((v is None and low == "") or (isinstance(v, str) and v.lower() == low))
    if op == "<>":
        return lambda v, low=low: isinstance(v, XErr) or not ((v is None and low == "") or (isinstance(v, str) and v.lower() == low))
    return lambda v, low=low, op=op: isinstance(v, str) and {"<": v.lower() < low, ">": v.lower() > low, "<=": v.lower() <= low, ">=": v.lower() >= low}[op]


def _wild(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        ch = s[i]
        if ch == "~" and i + 1 < len(s):
            out.append(re.escape(s[i + 1]))
            i += 2
            continue
        out.append(".*" if ch == "*" else "." if ch == "?" else re.escape(ch))
        i += 1
    return "".join(out)


class Evaluator:
    def __init__(self, wb: Any):
        self.wb = wb
        self.cache: Dict[Tuple[str, int, int], Any] = {}
        self.busy: set = set()
        self.asts: Dict[Tuple[str, str], tuple] = {}
        self.ranges: Dict[tuple, Arr] = {}
        self.index_cache: Dict[int, Dict[Any, List[int]]] = {}

    # ---- cells -------------------------------------------------------------------------
    def cell(self, sheet: str, row: int, col: int) -> Any:
        key = (sheet, row, col)
        if key in self.cache:
            return self.cache[key]
        if sheet not in self.wb.sheetnames:
            return E_REF
        v = self.wb[sheet].cell(row=row, column=col).value
        if isinstance(v, str) and v.startswith("="):
            if key in self.busy:
                raise UnsupportedFormula(f"circular reference at {sheet}!{row},{col}")
            self.busy.add(key)
            try:
                ast = self.asts.get((sheet, v))
                if ast is None:
                    ast = _Parser(v[1:], sheet).parse()
                    self.asts[(sheet, v)] = ast
                r = self.ev(ast)
            finally:
                self.busy.discard(key)
            if isinstance(r, Arr):
                r = r.rows[0][0] if r.rows and r.rows[0] else None
            val = 0.0 if r is None else r
        else:
            val = self._plain(v)
        self.cache[key] = val
        return val

    @staticmethod
    def _plain(v: Any) -> Any:
        if v is None or isinstance(v, (str, bool)):
            return v
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, (dt.datetime, dt.date)):
            from openpyxl.utils.datetime import to_excel
            return float(to_excel(v))
        return str(v)

    def rng(self, node: tuple) -> Arr:
        key = node
        if key in self.ranges:
            return self.ranges[key]
        _, sheet, r1, c1, r2, c2 = node
        if sheet not in self.wb.sheetnames:
            a = Arr([[E_REF]])
        else:
            a = Arr([[self.cell(sheet, r, c) if self._has(sheet, r, c) else None for c in range(c1, c2 + 1)] for r in range(r1, r2 + 1)])
        self.ranges[key] = a
        return a

    def _has(self, sheet: str, r: int, c: int) -> bool:
        return self.wb[sheet].cell(row=r, column=c).value is not None

    # ---- evaluation ----------------------------------------------------------------------
    def ev(self, n: tuple) -> Any:
        k = n[0]
        if k == "lit":
            return n[1]
        if k == "cell":
            return self.cell(n[1], n[2], n[3]) if self._has(n[1], n[2], n[3]) else None
        if k == "range":
            return self.rng(n)
        if k == "neg":
            v = self.ev(n[1])
            return self._map1(v, lambda x: (lambda y: y if _is_err(y) else -y)(_num(x)))
        if k == "bin":
            return self.binop(n[1], self.ev(n[2]), self.ev(n[3]))
        return self.func(n[1], n[2])

    def _map1(self, v: Any, f: Callable[[Any], Any]) -> Any:
        if isinstance(v, Arr):
            return Arr([[f(x) for x in row] for row in v.rows])
        return f(v)

    def binop(self, op: str, a: Any, b: Any) -> Any:
        if isinstance(a, Arr) or isinstance(b, Arr):
            A = a if isinstance(a, Arr) else None
            B = b if isinstance(b, Arr) else None
            ref = A or B
            nr, nc = ref.shape()
            def at(x, X, i, j):
                if X is None:
                    return x
                rr = X.rows
                return rr[i if len(rr) > 1 else 0][j if len(rr[0]) > 1 else 0]
            return Arr([[self.binop(op, at(a, A, i, j), at(b, B, i, j)) for j in range(nc)] for i in range(nr)])
        if _is_err(a):
            return a
        if _is_err(b):
            return b
        if op == "&":
            return _xtext(a) + _xtext(b)
        if op in ("=", "<>", "<", ">", "<=", ">="):
            ka, kb = _cmp_key(a, b), _cmp_key(b, a)
            return {"=": ka == kb, "<>": ka != kb, "<": ka < kb, ">": ka > kb, "<=": ka <= kb, ">=": ka >= kb}[op]
        x, y = _num(a), _num(b)
        if _is_err(x):
            return x
        if _is_err(y):
            return y
        if op == "+":
            return x + y
        if op == "-":
            return x - y
        if op == "*":
            return x * y
        if op == "/":
            return E_DIV0 if y == 0 else x / y
        if op == "^":
            try:
                return x ** y
            except Exception:
                return E_VALUE
        raise UnsupportedFormula(op)

    # ---- helpers for function arguments ----------------------------------------------------
    def numbers(self, args: List[Any], text_ok: bool = False) -> Any:
        """Collect numeric values like SUM/MAX: ranges ignore text/bool; scalars are coerced."""
        out: List[float] = []
        for a in args:
            if isinstance(a, Arr):
                for v in a.flat():
                    if _is_err(v):
                        return v
                    if isinstance(v, float):
                        out.append(v)
            else:
                v = _num(a)
                if _is_err(v):
                    return v
                out.append(v)
        return out

    def truth(self, v: Any) -> Any:
        if _is_err(v):
            return v
        if isinstance(v, bool):
            return v
        if v is None:
            return False
        if isinstance(v, float):
            return v != 0
        if isinstance(v, str):
            if v.upper() in ("TRUE", "FALSE"):
                return v.upper() == "TRUE"
            return E_VALUE
        return E_VALUE

    def matcher_indices(self, arr: Arr, crit: Any) -> Optional[set]:
        """Indices (flat) of cells in `arr` matching `crit`; fast path through an index for plain text/number equality."""
        flat = arr.flat()
        if isinstance(crit, (int, float)) and not isinstance(crit, bool):
            crit = float(crit)
        plain = (isinstance(crit, float)) or (isinstance(crit, str) and not re.match(r"^(<>|<=|>=|<|>|=)", crit) and not re.search(r"[*?~]", crit) and crit != "")
        if plain:
            idx = self.index_cache.get(id(arr))
            if idx is None:
                idx = {}
                for i, v in enumerate(flat):
                    if isinstance(v, bool) or v is None or isinstance(v, XErr):
                        continue
                    if isinstance(v, float):
                        idx.setdefault(("n", v), []).append(i)
                    else:
                        s = str(v).strip().lower()
                        idx.setdefault(("s", str(v).lower()), []).append(i)
                        try:
                            idx.setdefault(("n", float(s)), []).append(i)
                        except ValueError:
                            pass
                self.index_cache[id(arr)] = idx
            keys = []
            if isinstance(crit, float):
                keys = [("n", crit)]
            else:
                keys = [("s", crit.lower())]
                try:
                    keys.append(("n", float(crit.strip())))
                except ValueError:
                    pass
            out: set = set()
            for kk in keys:
                out.update(idx.get(kk, ()))
            return out
        pred = _criterion(crit)
        return {i for i, v in enumerate(flat) if pred(v)}

    def func(self, name: str, args: List[tuple]) -> Any:
        # --- lazy functions
        if name == "IF":
            c = self.truth(self.ev(args[0]))
            if _is_err(c):
                return c
            if c:
                return self.ev(args[1]) if len(args) > 1 else True
            return self.ev(args[2]) if len(args) > 2 else False
        if name == "IFERROR":
            v = self.ev(args[0])
            if isinstance(v, Arr):
                v = v.rows[0][0]
            return self.ev(args[1]) if _is_err(v) else v
        if name in ("SUM", "MAX", "COUNT", "AND", "OR"):       # a reference to a single cell is a range argument: text in it is ignored, not an error
            vals = [Arr([[self.ev(a)]]) if a[0] == "cell" else self.ev(a) for a in args]
        else:
            vals = [self.ev(a) for a in args]
        f = getattr(self, "f_" + name.lower().replace(".", "_"), None)
        if f is None:
            raise UnsupportedFormula(f"function {name} is not supported")
        return f(*vals)

    # ---- functions ---------------------------------------------------------------------------
    def f_sum(self, *a):
        n = self.numbers(list(a))
        return n if _is_err(n) else float(sum(n))

    def f_count(self, *a):
        c = 0
        for x in a:
            for v in (x.flat() if isinstance(x, Arr) else [x]):
                if isinstance(v, float):
                    c += 1
        return float(c)

    def f_max(self, *a):
        n = self.numbers(list(a))
        return n if _is_err(n) else (max(n) if n else 0.0)

    def f_abs(self, x):
        return self._map1(x, lambda v: (lambda y: y if _is_err(y) else abs(y))(_num(v)))

    def f_round(self, x, n):
        x, n = _num(x), _num(n)
        if _is_err(x):
            return x
        if _is_err(n):
            return n
        return _xround(x, int(n))

    def f_n(self, x):
        if isinstance(x, XErr):
            return x
        if isinstance(x, bool):
            return 1.0 if x else 0.0
        return float(x) if isinstance(x, float) else 0.0

    def f_isnumber(self, x):
        return self._map1(x, lambda v: isinstance(v, float))

    def f_iserror(self, x):
        return self._map1(x, _is_err)

    def f_isna(self, x):
        return self._map1(x, lambda v: isinstance(v, XErr) and v.code == "#N/A")

    def f_not(self, x):
        t = self.truth(x)
        return t if _is_err(t) else (not t)

    def _bools(self, a):
        out = []
        for x in a:
            for v in (x.flat() if isinstance(x, Arr) else [x]):
                if isinstance(x, Arr) and (v is None or isinstance(v, str)):
                    continue
                t = self.truth(v)
                if _is_err(t):
                    return t
                out.append(t)
        return out

    def f_and(self, *a):
        b = self._bools(a)
        return b if _is_err(b) else all(b)

    def f_or(self, *a):
        b = self._bools(a)
        return b if _is_err(b) else any(b)

    def f_trim(self, x):
        t = _xtext(x)
        return t if _is_err(t) else re.sub(r" +", " ", t).strip(" ")

    def f_lower(self, x):
        t = _xtext(x)
        return t if _is_err(t) else t.lower()

    def f_left(self, x, n=1.0):
        t, k = _xtext(x), _num(n)
        if _is_err(t):
            return t
        return k if _is_err(k) else t[:max(int(k), 0)]

    def f_mid(self, x, s, n):
        t, a, b = _xtext(x), _num(s), _num(n)
        for z in (t, a, b):
            if _is_err(z):
                return z
        return t[max(int(a) - 1, 0): max(int(a) - 1, 0) + max(int(b), 0)]

    def f_search(self, find, within, start=1.0):
        f, w, st = _xtext(find), _xtext(within), _num(start)
        for z in (f, w, st):
            if _is_err(z):
                return z
        rx = re.compile(_wild(f), re.I | re.S)
        m = rx.search(w, max(int(st) - 1, 0))
        return float(m.start() + 1) if m else E_VALUE

    def f_text(self, v, fmt):
        return _fmt_text(v, _xtext(fmt))

    def f_index(self, arr, r, c=None):
        if not isinstance(arr, Arr):
            return arr
        rn = _num(r)
        if _is_err(rn):
            return rn
        rows = arr.rows
        if c is None:
            if len(rows) == 1:
                i, j = 0, int(rn) - 1
            else:
                i, j = int(rn) - 1, 0
        else:
            cn = _num(c)
            if _is_err(cn):
                return cn
            i, j = int(rn) - 1, int(cn) - 1
        if i < 0 or j < 0 or i >= len(rows) or j >= len(rows[0]):
            return E_REF
        return rows[i][j]

    def f_match(self, x, arr, mtype=1.0):
        if not isinstance(arr, Arr):
            return E_NA
        if _is_err(x):
            return x
        if x is None:
            return E_NA
        flat = arr.flat()
        for i, v in enumerate(flat):
            if isinstance(x, str) and isinstance(v, str) and x.lower() == v.lower():
                return float(i + 1)
            if isinstance(x, float) and isinstance(v, float) and x == v:
                return float(i + 1)
            if isinstance(x, bool) and isinstance(v, bool) and x == v:
                return float(i + 1)
        return E_NA

    def f_countif(self, arr, crit):
        if not isinstance(arr, Arr):
            return E_VALUE
        return float(len(self.matcher_indices(arr, crit)))

    def f_sumif(self, arr, crit, sum_arr=None):
        if not isinstance(arr, Arr):
            return E_VALUE
        s = (sum_arr if isinstance(sum_arr, Arr) else arr).flat()
        return float(sum(s[i] for i in self.matcher_indices(arr, crit) if i < len(s) and isinstance(s[i], float)))

    def f_sumifs(self, sum_arr, *pairs):
        if not isinstance(sum_arr, Arr) or len(pairs) % 2:
            return E_VALUE
        sel = None
        for k in range(0, len(pairs), 2):
            arr, crit = pairs[k], pairs[k + 1]
            if not isinstance(arr, Arr):
                return E_VALUE
            m = self.matcher_indices(arr, crit)
            sel = m if sel is None else (sel & m)
            if not sel:
                return 0.0
        s = sum_arr.flat()
        return float(sum(s[i] for i in sel if i < len(s) and isinstance(s[i], float)))

    def f_sumproduct(self, *a):
        arrs = []
        for x in a:
            arrs.append(x.flat() if isinstance(x, Arr) else [x])
        n = max(len(x) for x in arrs)
        if any(len(x) not in (1, n) for x in arrs):
            return E_VALUE
        total = 0.0
        for i in range(n):
            p = 1.0
            for x in arrs:
                v = x[i if len(x) > 1 else 0]
                if _is_err(v):
                    return v
                p *= (1.0 if v is True else 0.0 if v is False else (v if isinstance(v, float) else 0.0))
            total += p
        return total


def evaluate_workbook(path: Path) -> Any:
    """Return an openpyxl Workbook in which every formula cell holds its calculated value (styles preserved)."""
    wb = openpyxl.load_workbook(str(path))
    ev = Evaluator(wb)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="):
                    v = ev.cell(ws.title, c.row, c.column)
                    c.value = v.code if isinstance(v, XErr) else v
    return wb


# ----------------------------------------------------------------------------------------------
# 12. PYTHON INDEPENDENT COMPUTATION AND THE CHECKS SHEET
# ----------------------------------------------------------------------------------------------
def py_totals(m: Model) -> Dict[str, Optional[Decimal]]:
    """Totals recomputed in Python straight from the source data - independent of the Excel formulas."""
    ag, av = m.cx.agg, m.cx.avail

    def total(pred: Callable[[str], bool], comp: str) -> Optional[Decimal]:
        vals = []
        for k in m.keys:
            if not pred(k):
                continue
            a = ag[k]
            v = a.mov if comp == "mov" else getattr(a, comp)
            if v is None:
                return None
            vals.append(v)
        return sum(vals, D0)

    sect = lambda k: CAP[m.mapping[k]["cap"]]["sect"] if m.mapping[k]["cap"] else "?"
    cap = lambda k: m.mapping[k]["cap"]
    out: Dict[str, Optional[Decimal]] = {}
    out["assets"] = total(lambda k: sect(k) in ("NCA", "CA"), "close")
    out["pbt"] = None if not av.get(("PL", "mov")) else total(lambda k: sect(k) == "PL" and cap(k) not in ("TAX_CUR", "TAX_DEF"), "mov")
    out["pbt"] = None if out["pbt"] is None else -out["pbt"]
    eq, pl = total(lambda k: sect(k) == "EQ", "close"), total(lambda k: sect(k) == "PL", "close")
    out["equity"] = None if (eq is None or pl is None) else -(eq + pl)
    c = total(lambda k: cap(k) in CASH_CAPS, "close")
    out["cash"] = c
    r = total(lambda k: cap(k) == "REV", "mov") if av.get(("PL", "mov")) else None
    out["revenue"] = None if r is None else -r
    return out


class Checks:
    def __init__(self, bk: Book):
        self.bk, self.ws = bk, bk.ws["Checks"]
        ws = self.ws
        put(ws, "A1", "Checks and reconciliations", F_TITLE)
        put(ws, "A2", "PASS = agrees and no input is missing. INCOMPLETE = information missing or not yet reviewed (never PASS). FAIL = arithmetic or reference error. "
                      "All rows below are Excel formulas and recalculate when the workbook opens, except the static Python results at the bottom.", F_SUB)
        hdr_row(ws, 7, ["ID", "Check", "Performed by", "Expected", "Actual", "Difference", "Status", "Comment / reason"])
        widths(ws, {"A": 7, "B": 70, "C": 24, "D": 18, "E": 18, "F": 14, "G": 14, "H": 70})
        self.r = 8
        self.n = 0

    def add(self, desc: str, exp: Any, act: Any, deps: Sequence[str] = (), short: bool = False, comment: str = "", by: str = "Excel formula") -> int:
        ws, r = self.ws, self.r
        self.n += 1
        put(ws, f"A{r}", f"K{self.n:02d}", F_NOTE)
        put(ws, f"B{r}", desc, F_BASE, al=WRAP)
        put(ws, f"C{r}", by, F_NOTE)
        for col, v in (("D", exp), ("E", act)):
            if isinstance(v, str) and v != NP and not v.startswith("="):
                v = "=" + v
            put(ws, f"{col}{r}", v, F_BASE, fmt=NUM_FMT, al=RIGHT)
        put(ws, f"F{r}", f'=IF(AND(ISNUMBER(D{r}),ISNUMBER(E{r})),ROUND(E{r}-D{r},3),"n/a")', F_BASE, fmt=NUM_FMT, al=RIGHT)
        dep = f"NOT(AND({','.join(deps)}))" if deps else "FALSE"
        put(ws, f"G{r}", f'=IF(OR(ISERROR(D{r}),ISERROR(E{r})),"FAIL",IF({dep},"INCOMPLETE",IF(OR(NOT(ISNUMBER(D{r})),NOT(ISNUMBER(E{r}))),"INCOMPLETE",'
                         f'IF(ABS(E{r}-D{r})<0.0005,"PASS","{"INCOMPLETE" if short else "FAIL"}"))))', F_BOLD, al=Alignment(horizontal="center"))
        put(ws, f"H{r}", comment, F_NOTE, al=WRAP)
        if len(comment) > 90 or len(desc) > 80:
            ws.row_dimensions[r].height = 30
        self.r += 1
        return r


def build_checks(bk: Book) -> None:
    ck = Checks(bk)
    ws, m, c, inp, h = ck.ws, bk.m, bk.cfg, bk.inp, bk.has
    TB = lambda col: f"'Trial balance'!${col}${bk.tb_r1}:${col}${bk.tb_r2}"
    tbs = lambda comp_col, caps, sg: ("-" if sg < 0 else "") + "(" + "+".join(f'SUMIFS({TB(comp_col)},{TB("D")},"{x}")' for x in caps) + ")"
    sec = lambda cols, s: f'SUMIFS({TB(cols)},{TB("E")},"{s}")'
    avail_close = m.cx.avail.get(("BS", "close"), False)
    f_open = inp["f_open"]
    # ---------------- source and mapping
    if bk.is_j:
        jt = bk.j_tot
        ck.add("Total debits agree to total credits (all source journal lines)", f"Journal!M{jt}", f"Journal!N{jt}")
        ck.add("Lines belonging to unbalanced journals (count)", 0, f"SUMPRODUCT(--(ABS(Journal!$R${bk.j_r1}:$R${bk.j_r2})>0.0005))" if not m.journal_flags_static else 0,
               comment="Static value if the journal exceeds %d lines (see Exceptions)." % FORMULA_FLAG_LIMIT)
        ck.add("Source lines without an assigned account (count)", 0, f'COUNTIF(Journal!$O${bk.j_r1}:$O${bk.j_r2},"Unassigned")', short=True)
        rc = bk.tb_recon
        ck.add("All source balances accounted for: opening + movement + excluded buckets = source total (debits and credits)", 0, f"ABS('Trial balance'!G{rc['bucket_diff']})+ABS('Trial balance'!H{rc['bucket_diff']})")
        ck.add("Trial balance movements agree to the 'Movement' bucket of the journal (debits and credits)", 0, f"ABS('Trial balance'!G{rc['tb_vs_mov']})+ABS('Trial balance'!H{rc['tb_vs_mov']})")
        ck.add("Journal lines dated outside the reporting period or without a date (count)", 0,
               f'COUNTIF(Journal!$O${bk.j_r1}:$O${bk.j_r2},"Pre-period excluded")+COUNTIF(Journal!$O${bk.j_r1}:$O${bk.j_r2},"After period")+COUNTIF(Journal!$O${bk.j_r1}:$O${bk.j_r2},"No date")',
               short=True, comment="Excluded from the period; review as opening balances or subsequent events.")
        ck.add("Possible duplicate lines flagged for review (count; none deleted)", 0, f"SUMPRODUCT(--(Journal!$T${bk.j_r1}:$T${bk.j_r2}>1))" if not m.journal_flags_static else
               sum(1 for e in m.exceptions if e["cat"] == "Possible duplicate"), short=True)
    else:
        e = bk.stb_r2
        st = lambda col: f"'Source TB'!${col}$6:${col}${e}"
        tags = ["CUR_MOV", "CUR_CLOSE"]
        ck.add("Total debits agree to total credits (current-period source rows)", "+".join(f'SUMIFS({st("H")},{st("A")},"{t}")' for t in tags), "+".join(f'SUMIFS({st("I")},{st("A")},"{t}")' for t in tags))
        ck.add("Trial balance debits agree to source debits (all current-period source rows)", "+".join(f'SUMIFS({st("H")},{st("A")},"{t}")' for t in tags),
               f'SUMIF({TB("K")},">0")' if m.cur_basis == "closing" else f"'Trial balance'!H{bk.tb_tot}", comment="Closing basis: positive closing balances; movement basis: movement debits.")
    ck.add("Trial balance: movement debits equal movement credits", f"'Trial balance'!H{bk.tb_tot}", f"'Trial balance'!I{bk.tb_tot}", deps=[f_open] if m.cur_basis == "closing" else ())
    ck.add("Trial balance: closing balances net to nil", 0, f"'Trial balance'!K{bk.tb_tot}", deps=[("TRUE" if avail_close else "FALSE")])
    ck.add("Trial balance: opening balances net to nil", 0, f"'Trial balance'!G{bk.tb_tot}", deps=[f_open])
    ck.add("All trial-balance accounts mapped to a valid caption (unmapped / invalid / ambiguous count)", 0,
           f'COUNTIF(Mapping!$L$6:$L${bk.map_r2},"Unmapped")+COUNTIF(Mapping!$L$6:$L${bk.map_r2},"Invalid caption")+COUNTIF(Mapping!$L$6:$L${bk.map_r2},"Ambiguous - confirm")',
           short=True, comment="Unmapped balances would be missing from the statements.")
    ck.add("Account mappings approved by the preparer (accounts pending approval)", 0, f'COUNTIF(Mapping!$L$6:$L${bk.map_r2},"Suggested - approval pending")+COUNTIF(Mapping!$L$6:$L${bk.map_r2},"Ambiguous - confirm")',
           short=True, comment="Mark Approved = Y on Mapping after review.")
    # ---------------- opening position
    if m.opening_status == "NIL_CONFIRMED":
        ok = sum(1 for _, v in m.commencement_support if v)
        ck.add("Nil opening balances: preparer-confirmed commencement supported by the records (tests passed)", len(m.commencement_support), ok, short=True,
               by="Python (static)", comment="; ".join(f"{'OK' if v else 'NOT MET'}: {t}" for t, v in m.commencement_support))
    else:
        ck.add("Opening balances available (1 = supplied)", 1, f"IF({f_open},1,0)", short=True, comment="Never assumed nil unless commencement is confirmed.")
    # ---------------- statement integrity
    sf, pf = bk.sfp, bk.perf
    for col, lab in (("C", "current"), ("D", "comparative")):
        ck.add(f"Total assets equal total equity and liabilities ({lab})", f"Position!{col}{sf['ta']}", f"Position!{col}{sf['tel']}", short=(col == "D"))
    ck.add("Statement of financial position agrees to the trial balance: total assets", f"Position!C{sf['ta']}", f'{sec("K", "NCA")}+{sec("K", "CA")}', deps=[("TRUE" if avail_close else "FALSE")])
    ck.add("Statement of financial position agrees to the trial balance: total equity and liabilities", f"Position!C{sf['tel']}",
           f'-({sec("K", "EQ")}+{sec("K", "NCL")}+{sec("K", "CL")}+{sec("K", "PL")})', deps=[("TRUE" if avail_close else "FALSE")],
           comment="Preparer-input tax adjusts equity and liabilities by equal and opposite amounts.")
    ck.add("Profit before tax agrees to the profit or loss balances in the trial balance", f"Performance!C{pf['pbt']}",
           f'-({sec("J", "PL")}-SUMIFS({TB("J")},{TB("D")},"TAX_CUR")-SUMIFS({TB("J")},{TB("D")},"TAX_DEF"))')
    tci_row, cl_row = bk.soce["cur"]["tci"], bk.soce["cur"]["close"]
    tc = bk.soce_cols["tot"]
    ck.add("Total comprehensive income agrees to the statement of changes in equity (other equity movements are shown on separate lines)", f"Performance!C{pf['tci']}", f"Equity!{tc}{tci_row}")
    ck.add("Closing equity per the statement of changes in equity agrees to the statement of financial position", f"Position!C{sf['teq']}", f"Equity!{tc}{cl_row}")
    taxin = f'(N({inp["taxc_amt"]})+N({inp["taxd_amt"]}))'
    ck.add("Closing equity per the statement of changes in equity agrees to the trial balance (equity + results, after preparer tax input)", f"Equity!{tc}{cl_row}",
           f'-({sec("K", "EQ")}+{sec("K", "PL")})-{taxin}', deps=[f_open if m.cur_basis != "closing" else "TRUE", "TRUE" if m.cx.avail.get(("PL", "close")) else "FALSE"])
    # ---------------- cash
    cf = bk.cf
    ck.add("Opening cash + net cash movement + separately identified exchange effect = closing cash and cash equivalents", f"'Cash flows'!C{cf['close']}",
           f'IF(AND(ISNUMBER(\'Cash flows\'!C{cf["net"]}),ISNUMBER(\'Cash flows\'!C{cf["open"]})),\'Cash flows\'!C{cf["open"]}+\'Cash flows\'!C{cf["net"]}+N(\'Cash flows\'!C{cf["fx"]}),"Not provided")',
           deps=[inp["fx_ok"], f_open])
    ck.add("Closing cash per cash-flow statement agrees to the statement of financial position", f"Position!C{sf['cash_total']}", f"'Cash flows'!C{cf['close']}", deps=[inp["fx_ok"]],
           comment="No balancing figure is used: a difference indicates a mapping, classification or non-cash item to investigate.")
    ck.add("Closing cash per cash-flow statement agrees to the cash accounts in the trial balance", f'SUMIFS({TB("K")},{TB("D")},"CASH_BANK")+SUMIFS({TB("K")},{TB("D")},"CASH_HAND")', f"'Cash flows'!C{cf['close']}",
           deps=[inp["fx_ok"], "TRUE" if avail_close else "FALSE"])
    ck.add("Foreign-exchange effect on cash assessed (1 = assessed)", 1, f'IF({inp["fx_ok"]},1,0)', short=True)
    # ---------------- notes vs statements
    N_TB = [("Revenue", "REV", "total", ["REV"], "J", -1), ("Cost of sales", "COS", "total", COS_CAPS, "J", 1), ("Operating expenses", "OPEX", "total", OPEX_CAPS, "J", 1),
            ("Other income", "OTHINC", "total", ["OTH_INC"], "J", -1), ("Property and equipment - carrying amount", "PPE", "total", ["PPE_COST", "PPE_AD"], "K", 1),
            ("Inventories", "INV", "total", ["INV", "INV_ALLOW"], "K", 1), ("Trade and other receivables", "REC", "total", ["TRADE_REC", "ECL_ALLOW", "OTH_REC", "VAT_REC"], "K", 1),
            ("Prepayments", "PREP", "total", ["PREPAY"], "K", 1), ("Cash and cash equivalents", "CASH", "total", CASH_CAPS, "K", 1),
            ("Trade and other payables", "PAY", "total", ["TRADE_PAY", "ACCRUALS", "OTH_PAY", "VAT_PAY"], "K", -1), ("Employee benefits", "EMP", "total", ["EMP_BEN"], "K", -1),
            ("Provisions", "PROV", "total", ["PROV"], "K", -1), ("Equity - capital", "EQUITY", "cap_close", ["EQ_CAPITAL"], "K", -1),
            ("Equity - drawings / dividends for the period", "EQUITY", "draw", ["EQ_DRAW"], "J", 1)]
    for lab, key, anchor, caps, col, sg in N_TB:
        row = bk.anchor.get((key, anchor))
        if row is None:
            continue
        ck.add(f"Note agrees to trial balance - {lab}", tbs(col, caps, sg), f"Notes!C{row}", deps=[("TRUE" if m.cx.avail.get(("BS" if col == "K" else "PL", "close" if col == "K" else "mov"), False) else "FALSE")])
    row = bk.anchor.get(("TAX", "expense"))
    if row:
        ck.add("Income tax expense per note agrees to ledger tax accounts plus preparer input", f'{tbs("J", ["TAX_CUR", "TAX_DEF"], 1)}+{taxin}', f"Notes!C{row}", deps=[f'NOT({inp["p_tax"]})'],
               comment="Outstanding assessment = INCOMPLETE; a typed 0 on Inputs = confirmed nil.")
    twr = lambda col, k: f"'Tax working'!{col}{TW[k]}"
    tsrc = f'LEFT({inp["tax_src"]},3)="Tax"'
    ck.add("Tax working: unexplained difference in the rate reconciliation (nil within 0.001 rounding)", 0,
           f'IF(ISNUMBER({twr("C", "r_resid")}),IF(ABS({twr("C", "r_resid")})<0.0015,0,{twr("C", "r_resid")}),{twr("C", "r_resid")})', short=True, comment="Investigate unrecognised deferred tax assets, rate changes or opening balances.")
    if ("TAX", "cur_exp") in bk.anchor:
        ck.add("Tax working: total current tax required agrees to the income tax note (ledger + amount recognised now)", twr("C", "cur_total"), f"Notes!C{bk.anchor[('TAX', 'cur_exp')]}", deps=[tsrc], short=True)
    dtl_row = bk.sfp.get("TAX_def")
    if dtl_row:
        ck.add("Tax working: net deferred tax liability agrees to the statement of financial position", twr("C", "dt_net"), f"Position!C{dtl_row}", deps=[tsrc], short=True)
    ck.add("Tax working: current and deferred tax computed (count of outstanding results)", 0,
           f'IF(ISNUMBER({twr("C", "cur_new")}),0,1)+IF(ISNUMBER({twr("C", "dt_new")}),0,1)', short=True, comment="Outstanding until rate, tax adjustments and tax bases are entered.")
    for sheet, row, key, anchor, sg, label in bk.links:
        nrow = bk.anchor.get((key, anchor))
        if nrow is None:
            continue
        act = f"IFERROR(-Notes!C{nrow},Notes!C{nrow})" if sg == -1 else f"Notes!C{nrow}"
        ck.add(f"Statement agrees to note - {sheet}: {label}", f"'{sheet}'!C{row}" if " " in sheet else f"{sheet}!C{row}", act)
    # ---------------- roll-forwards
    for rf in bk.rf:
        o, a, d, cl = rf["rows"]
        ck.add(f"Reconciliation: opening + additions - reductions = closing - {rf['label']}", f"Notes!C{cl}",
               f'IF(COUNT(Notes!C{o}:C{d})=3,SUM(Notes!C{o}:C{d}),"Not provided")', short=(rf.get("mode") == "ad"),
               comment=("Movement schedule / opening balances not available." if not m.cx.avail.get(("BS", "open")) else
                        "A difference in the accumulated-depreciation roll-forward means disposals / impairment / other movements need a fixed-asset schedule." if rf.get("mode") == "ad" else ""))
    if ("INV", "reductions") in bk.anchor and ("COS", "total") in bk.anchor:
        ck.add("Cost of sales agrees to credits to inventory (perpetual system)", f"Notes!C{bk.anchor[('COS', 'total')]}", f"IF(ISNUMBER(Notes!C{bk.anchor[('INV', 'reductions')]}),-Notes!C{bk.anchor[('INV', 'reductions')]},\"Not provided\")", short=True,
               comment="A difference may indicate a periodic system or other inventory adjustments: supply the stock-count reconciliation.")
    if bk.is_j and ("REV", "disagg") in bk.anchor:
        ck.add("Revenue disaggregation by settlement channel agrees to total revenue", f"Notes!C{bk.anchor[('REV', 'total')]}", f"Notes!C{bk.anchor[('REV', 'disagg')]}")
    # ---------------- completeness of inputs / references / errors
    ck.add("Required preparer inputs still missing (count)", 0, inp["n_missing"], short=True, comment="See Inputs (status MISSING) and 'Preparer guide' section 4.")
    ck.add("Provisional items outstanding: tax, ECL, NRV (count)", 0, f'IF({inp["p_tax"]},1,0)+IF({inp["p_ecl"]},1,0)+IF({inp["p_nrv"]},1,0)', short=True, comment="Affected totals carry the provisional marker.")
    ck.add("Other comprehensive income assessed (1 = confirmed none or recorded)", 1, f'IF({inp["oci"]}="Not assessed",0,1)', short=True)
    ck.add("Comparative information provided (1 = yes)", 1, 1 if (m.cper.present and m.cpos.present) else 0, short=True, by="Python (static)")
    inv = "+".join(f'COUNTIF({sh}!${col}$5:${col}$80,"INVALID")' for sh, col in [("Position", "B"), ("Performance", "B"), ("Equity", "B"), ("'Cash flows'", "B")])
    ck.add("Invalid note references on the primary statements, and duplicate note numbers (count)", 0, f'{inv}+COUNTIF(Registers!$H$6:$H$40,"DUPLICATE NUMBER")')
    errs = "+".join(f"SUMPRODUCT(--ISERROR({Q(sh)}!{rg}))" for sh, rg in bk.err_ranges)
    ck.add("Formula errors in the workbook (count of error cells)", 0, errs)
    # ---------------- Python independent recomputation
    py = py_totals(m)
    put(ws, f"A{ck.r}", None)
    pairs = [("Total assets", py["assets"], f"Position!C{sf['ta']}"), ("Profit before tax", py["pbt"], f"Performance!C{pf['pbt']}"),
             ("Closing cash and cash equivalents", py["cash"], f"Position!C{sf['cash_total']}"), ("Revenue", py["revenue"], f"Performance!C{pf['rev']}")]
    if py["equity"] is not None:
        pairs.append(("Total equity before preparer tax input", py["equity"], f'IF(ISNUMBER(Position!C{sf["teq"]}),Position!C{sf["teq"]}+{taxin},"Not provided")'))
    for lab, pv, ref in pairs:
        ck.add(f"Python independent computation vs workbook formula - {lab}", (float(pv) if pv is not None else "Not provided"), ref, by="Python value vs Excel formula",
               comment="Expected = value computed by Python from the source data at generation (static); Actual = the workbook formula after recalculation.")
    # ---------------- summary and formatting
    last = ck.r - 1
    put(ws, "A4", "Overall", F_BOLD)
    put(ws, "B4", f'=IF(COUNTIF($G$8:$G${last},"FAIL")>0,"FAIL",IF(COUNTIF($G$8:$G${last},"INCOMPLETE")>0,"INCOMPLETE","PASS"))', F_TITLE)
    put(ws, "C4", f'="PASS "&COUNTIF($G$8:$G${last},"PASS")&"  |  INCOMPLETE "&COUNTIF($G$8:$G${last},"INCOMPLETE")&"  |  FAIL "&COUNTIF($G$8:$G${last},"FAIL")', F_BOLD)
    for txt, fill in (("PASS", FILL_PASS), ("FAIL", FILL_FAIL), ("INCOMPLETE", FILL_WARN)):
        ws.conditional_formatting.add(f"G8:G{last}", FormulaRule(formula=[f'$G8="{txt}"'], fill=fill))
        ws.conditional_formatting.add("B4", FormulaRule(formula=[f'$B$4="{txt}"'], fill=fill))
    r = last + 3
    for col in "ABCDEFGH":
        put(ws, f"{col}{r}", "Checks performed by Python at generation (static results - not recalculated by Excel)" if col == "A" else None, F_BOLD, FILL_SEC)
    r += 1
    pre = [("Source file opened read-only and header row detected", "PASS", f"{Path(m.cur.path).name} / {m.cur.sheet}: " + ", ".join(f"{k}='{v}'" for k, v in m.cur.headers.items()) if m.cur.headers else f"{Path(m.cur.path).name} / {m.cur.sheet}")]
    if bk.is_j:
        td, tcr = sum((l.dr or D0 for l in m.cur.lines), D0), sum((l.cr or D0 for l in m.cur.lines), D0)
        pre.append(("Source debits equal credits (Python)", "PASS" if abs(td - tcr) <= TOL else "FAIL", f"Debits {td:,.3f}; credits {tcr:,.3f}; {len(m.cur.lines)} lines"))
    cnt = lambda cat: sum(1 for e in m.exceptions if e["cat"].startswith(cat))
    pre += [("Unbalanced journals found", "PASS" if cnt("Unbalanced") == 0 else "FAIL", f"{cnt('Unbalanced')} journal(s)"),
            ("Possible duplicates flagged (none deleted)", "PASS" if cnt("Possible duplicate") == 0 else "INCOMPLETE", f"{cnt('Possible duplicate')} group(s)"),
            ("Out-of-period entries", "PASS" if cnt("Out-of-period") == 0 else "INCOMPLETE", f"{cnt('Out-of-period')} item(s)"),
            ("Mapping exceptions (unmapped / ambiguous accounts)", "PASS" if cnt("Mapping exception") == 0 else "INCOMPLETE", f"{cnt('Mapping exception')} account(s)"),
            ("Every statement note reference resolves to the note register", "PASS" if all(k in bk.note_keys for _, _, k, *_ in bk.links) else "FAIL", f"{len(bk.links)} statement-to-note links; {len(bk.reg)} registered notes"),
            ("Python independent totals", "INFO", "; ".join(f"{k}={'n/p' if v is None else format(v, ',.3f')}" for k, v in py.items())),
            ("Workbook re-open test (openpyxl) and LibreOffice recalculation", "INFO", "Run after saving; result reported in the run summary / console (not stored in this sheet).")]
    for desc, res, det in pre:
        put(ws, f"B{r}", desc, F_BASE, al=WRAP)
        put(ws, f"C{r}", "Python (static)", F_NOTE)
        put(ws, f"G{r}", res, F_BOLD, al=Alignment(horizontal="center"))
        put(ws, f"H{r}", det, F_NOTE, al=WRAP)
        ws.row_dimensions[r].height = 30
        r += 1
    ws.freeze_panes = "C8"
    bk.chk_last = last
    bk.err_ranges.append(("Checks", f"A8:H{last}"))


# ----------------------------------------------------------------------------------------------
# 13. ASSEMBLY, SAVE, VERIFY
# ----------------------------------------------------------------------------------------------
def build_registers_final(bk: Book) -> None:
    for rg in bk.reg:
        k = rg["key"]
        anchors = [(a, row) for (kk, a), row in bk.anchor.items() if kk == k]
        pick = next((x for x in anchors if x[0] == "total"), anchors[0] if anchors else None)
        if pick:
            rg["total"] = f"Notes!C{pick[1]}"
    build_registers(bk)


def finalise(bk: Book) -> None:
    tabs = {"Position": "1F3864", "Performance": "1F3864", "Equity": "1F3864", "Cash flows": "1F3864", "Policies": "2E75B6", "Notes": "2E75B6"}
    for n, ws in bk.ws.items():
        ws.sheet_properties.tabColor = tabs.get(n, "A6A6A6")
        ws.sheet_view.showGridLines = n not in tabs
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    for n in ("Inputs", "Mapping"):
        bk.ws[n].sheet_properties.tabColor = "FFC000"
    bk.ws["Checks"].sheet_properties.tabColor = "70AD47"
    bk.wb.calculation.fullCalcOnLoad = True
    bk.wb.active = 0
    bk.wb.properties.title = f"{bk.cfg.entity} - financial statements (draft)"
    bk.wb.properties.creator = "financial_statement_generator.py"


def verify_output(path: Path, recalc: bool = True, calc_wb: Any = None) -> Dict[str, Any]:
    """Re-open the saved workbook, calculate every formula with the built-in engine and read the Checks sheet."""
    info: Dict[str, Any] = {"reopen": False, "sheets": [], "formulas": 0, "recalc": "not run", "errors": [], "checks": {}, "overall": "", "calc_wb": None, "note": ""}
    wb = openpyxl.load_workbook(str(path))
    info["reopen"] = True
    info["sheets"] = wb.sheetnames
    info["formulas"] = sum(1 for ws in wb for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("="))
    bad = [n for n in wb.sheetnames if len(n) > 31 or re.search(r"[\[\]\*\?/\\:]", n)]
    if bad:
        info["errors"].append(f"invalid sheet names: {bad}")
    if recalc or calc_wb is not None:
        try:
            cw = calc_wb if calc_wb is not None else evaluate_workbook(path)
        except UnsupportedFormula as e:
            info["recalc"] = f"calculation engine could not evaluate the workbook ({e}); Excel will calculate it when opened"
            return info
        info["recalc"] = "built-in calculation engine (every formula evaluated by the program)"
        info["calc_wb"] = cw
        for ws in cw:
            for row in ws.iter_rows():
                for c in row:
                    if isinstance(c.value, str) and c.value in ("#REF!", "#NAME?", "#VALUE!", "#DIV/0!", "#N/A", "#NUM!", "#NULL!"):
                        info["errors"].append(f"{ws.title}!{c.coordinate} = {c.value}")
        ws = cw["Checks"]
        info["overall"] = ws["B4"].value
        for row in ws.iter_rows(min_row=8, values_only=True):
            if row[0] and str(row[0]).startswith("K") and row[6] in ("PASS", "FAIL", "INCOMPLETE"):
                info["checks"][row[0]] = (row[1], row[3], row[4], row[5], row[6])
    return info


def generate(cfg: Config, log: Callable[[str], None] = print, verify: bool = True) -> Dict[str, Any]:
    if not cfg.entity.strip():
        raise InputError("Entity name is required.")
    if cfg.legal_form not in LEGAL_FORMS:
        raise InputError(f"Unknown legal form '{cfg.legal_form}'.")
    if not cfg.input_path:
        raise InputError("No input file selected.")
    log("Reading source data ...")
    if (not cfg.cmp_per_path and cfg.opening_path and cfg.cmp_start and cfg.cmp_end and cfg.cmp_end == cfg.start - dt.timedelta(days=1)):
        # the opening trial balance is the closing trial balance of the comparative period: it also supplies the comparative profit or loss
        cfg.cmp_per_path, cfg.cmp_per_sheet, cfg.cmp_per_kind, cfg.cmp_per_basis = cfg.opening_path, cfg.opening_sheet, "tb", "closing"
        log("Comparative period taken from the opening trial balance (closing trial balance of the comparative period).")
    if (not cfg.cmp_per_path and cfg.route == "journal" and cfg.cmp_start and cfg.cmp_end and cfg.cmp_end < cfg.start):
        cfg.cmp_per_path, cfg.cmp_per_sheet = cfg.input_path, cfg.sheet       # one ledger covers both windows
        log("Comparative period taken from the same ledger file.")
    m = Model(cfg)
    if cfg.standards_path:
        try:
            m.standards = json.loads(Path(cfg.standards_path).read_text(encoding="utf-8"))
        except Exception as e:
            raise InputError(f"Cannot read standards file {cfg.standards_path}: {e}")
    m.load()
    m.build_mapping()
    m.aggregate()
    m.quality_checks()
    m.classify_counterparts()
    log(f"  {len(m.keys)} accounts, {len(m.exceptions)} exceptions; opening balances: {m.opening_status}")
    bk = Book(m)
    log("Building workbook ...")
    build_inputs(bk)
    build_mapping(bk)
    if bk.is_j:
        build_journal(bk)
    if bk.has_src_tb:
        build_source_tb(bk)
    build_tb(bk)
    build_notes(bk)
    build_performance(bk)
    build_equity_stmt(bk)
    build_position(bk)
    bk.sfp["cash_total"] = bk.sfp.get("CASH_total", bk.sfp.get("cash"))
    build_cashflows(bk)
    build_tax_working(bk)
    build_policies(bk)
    build_coverage(bk)
    build_exceptions(bk)
    build_checks(bk)
    build_guide(bk)
    build_registers_final(bk)
    finalise(bk)
    out_dir = Path(cfg.out_dir or Path(cfg.input_path).parent)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = cfg.out_name or re.sub(r"[^\w\-]+", "_", f"{cfg.entity}_Financial_Statements_{cfg.end:%Y%m%d}") + ".xlsx"
    srcs = [Path(f.path) for f in m.files] + [Path(p) for p in (cfg.mapping_path, cfg.template_path, cfg.standards_path) if p]
    out = ensure_unique_output(out_dir / name, srcs)
    bk.wb.save(str(out))
    log(f"Saved {out}")
    # every step after saving works on a private copy: the saved file is never reopened, so Excel / OneDrive cannot lock it
    calc_wb = None
    info: Dict[str, Any] = dict(reopen=False, sheets=[], formulas=0, recalc="not run", errors=[], checks={}, overall="", calc_wb=None, note="")
    try:
        work = temp_copy(out)
        if verify or cfg.make_word:
            calc_wb = evaluate_workbook(work)
        info = verify_output(work, recalc=verify, calc_wb=calc_wb)
    except (InputError, OSError) as e:
        info["note"] = f"Verification skipped - {e}"
    except UnsupportedFormula as e:
        info["note"] = f"Verification skipped - the calculation engine could not evaluate a formula ({e})"
    word = None
    word_note = ""
    if cfg.make_word:
        if calc_wb is None:
            word_note = ("Word report NOT created: the workbook could not be read or calculated. Close it in Excel / pause OneDrive, or choose a local output folder, then run: "
                         "python financial_statement_generator.py --word-from-workbook <workbook.xlsx>")
        else:
            log("Creating Word report ...")
            try:
                word = build_word(calc_wb, ensure_unique_output(out.with_suffix(".docx"), []), cfg.banner)
            except (InputError, OSError) as e:          # e.g. python-docx missing or the Word file is locked: the Excel result is still delivered
                word_note = f"Word report not created: {e}"
    return dict(path=out, model=m, book=bk, verify=info, exceptions=len(m.exceptions), needs=m.needs, word=word, word_note=word_note)

def word_from_workbook(path: str, out_dir: str = "", out_name: str = "", banner: str = "") -> Dict[str, Any]:
    """Build the Word report from a workbook: uses the values saved by Excel if present, otherwise the built-in calculation engine."""
    src = Path(path)
    if not src.exists():
        raise InputError(f"File not found: {path}")
    work = temp_copy(src)                           # never open the user's file directly (it may be open in Excel / syncing)
    try:
        calc = openpyxl.load_workbook(str(work), data_only=True) if has_cached_values(work) else evaluate_workbook(work)
    except UnsupportedFormula as e:
        raise InputError(f"The workbook contains a formula the built-in engine cannot evaluate ({e}). Open it in Excel, save it, and run this again.")
    out_base = Path(out_dir or src.parent) / (out_name or (src.stem + "_report.docx"))
    out_base.parent.mkdir(parents=True, exist_ok=True)
    target = ensure_unique_output(out_base if out_base.suffix == ".docx" else out_base.with_suffix(".docx"), [src])
    return dict(word=build_word(calc, target, banner))


def summary_text(res: Dict[str, Any]) -> str:
    v, m = res["verify"], res["model"]
    lines = [f"Output: {res['path']}"]
    if v.get("note"):
        lines.append(v["note"] + " (the Excel workbook itself was saved)")
    else:
        lines += [f"Sheets: {', '.join(v['sheets'])}", f"Formulas: {v['formulas']}; re-open test: {'OK' if v['reopen'] else 'FAILED'}; recalculation: {v['recalc']}"]
    if v["errors"]:
        lines.append("ERRORS: " + "; ".join(v["errors"][:10]))
    if v["checks"]:
        cnt = defaultdict(int)
        for k, t in v["checks"].items():
            cnt[t[4]] += 1
        lines.append(f"Checks: PASS {cnt['PASS']} | INCOMPLETE {cnt['INCOMPLETE']} | FAIL {cnt['FAIL']}  -> overall {v['overall']}")
        for k, t in v["checks"].items():
            if t[4] == "FAIL":
                lines.append(f"  FAIL {k}: {t[0]} (expected {t[1]}, actual {t[2]})")
    lines.append(f"Exceptions logged: {res['exceptions']}")
    if res.get("word"):
        lines.append(f"Word report: {res['word']}")
    elif res.get("word_note"):
        lines.append(res["word_note"])
    for n in res["needs"]:
        lines.append("NEEDED: " + n)
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------------
# 14. COMMAND LINE AND WINDOWS GUI
# ----------------------------------------------------------------------------------------------
def _d(s: Optional[str]) -> Optional[dt.date]:
    if not s:
        return None
    d = parse_date(s.strip(), dayfirst=False) if re.match(r"^\d{4}-\d{2}-\d{2}$", s.strip()) else parse_date(s.strip(), dayfirst=True)
    if d is None:
        raise InputError(f"Cannot read date '{s}'. Use YYYY-MM-DD.")
    return d


def cli(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Raw accounting data -> formula-driven IFRS financial statements workbook (Oman trading business).")
    p.add_argument("--gui", action="store_true", help="open the file-selection window (default when no arguments are given)")
    p.add_argument("--input", help="journal / general ledger / trial balance (.xlsx, .xlsm, .csv)")
    p.add_argument("--sheet", help="worksheet name (default: first sheet)")
    p.add_argument("--route", choices=["journal", "tb"], default="journal")
    p.add_argument("--tb-basis", choices=["movement", "closing"], default="movement", help="for --route tb: period-movement or closing trial balance")
    p.add_argument("--sign", choices=["debit_positive", "credit_positive"], default="debit_positive", help="sign convention for single signed-amount columns")
    p.add_argument("--entity", default="", help="entity name")
    p.add_argument("--legal-form", default="Sole proprietorship / establishment", choices=list(LEGAL_FORMS))
    p.add_argument("--framework", default=FRAMEWORKS[1], choices=FRAMEWORKS)
    p.add_argument("--period-type", choices=["Annual", "Interim"], default="Interim")
    p.add_argument("--start", help="period start YYYY-MM-DD")
    p.add_argument("--end", help="reporting date YYYY-MM-DD")
    p.add_argument("--fy-start", help="financial year start (default: period start)")
    p.add_argument("--opening-file"), p.add_argument("--opening-sheet"), p.add_argument("--opening-date")
    p.add_argument("--cmp-position-file"), p.add_argument("--cmp-position-sheet"), p.add_argument("--cmp-position-date")
    p.add_argument("--cmp-period-file"), p.add_argument("--cmp-period-sheet"), p.add_argument("--cmp-period-basis", choices=["movement", "closing"], default="movement")
    p.add_argument("--cmp-period-kind", choices=["auto", "tb", "journal"], default="auto"), p.add_argument("--cmp-start"), p.add_argument("--cmp-end")
    p.add_argument("--cmp-opening-file"), p.add_argument("--cmp-opening-sheet")
    p.add_argument("--template", help="accounting policies / notes template workbook (headings feed the Coverage sheet)")
    p.add_argument("--commenced", action="store_true", help="confirm the entity commenced during the period (opening balances nil)")
    p.add_argument("--commencement-date")
    p.add_argument("--pre-treatment", choices=["include", "exclude"], default="include", help="journal lines dated before the period start")
    p.add_argument("--out-dir"), p.add_argument("--out-name")
    p.add_argument("--no-verify", action="store_true", help="skip the recalculation test")
    p.add_argument("--no-word", action="store_true", help="do not create the Word report")
    p.add_argument("--banner", default="", help="banner text printed on the cover and header of the Word report (e.g. ILLUSTRATIVE SAMPLE)")
    p.add_argument("--word-from-workbook", help="create the Word report from an existing workbook saved by Excel (calculated values), then exit")
    a = p.parse_args(argv)
    if a.word_from_workbook:
        try:
            res = word_from_workbook(a.word_from_workbook, a.out_dir or "", a.out_name or "", a.banner)
            print(f"Word report: {res['word']}")
            return 0
        except InputError as e:
            print(f"INPUT ERROR: {e}", file=sys.stderr)
            return 2
    if a.gui or not a.input:
        return run_gui()
    try:
        cfg = Config(entity=a.entity, legal_form=a.legal_form, framework=a.framework, period_type=a.period_type, start=_d(a.start), end=_d(a.end),
                     fy_start=_d(a.fy_start), route=a.route, input_path=a.input, sheet=a.sheet, tb_basis=a.tb_basis, sign_conv=a.sign,
                     opening_path=a.opening_file or "", opening_sheet=a.opening_sheet, opening_date=_d(a.opening_date),
                     cmp_pos_path=a.cmp_position_file or "", cmp_pos_sheet=a.cmp_position_sheet, cmp_pos_date=_d(a.cmp_position_date),
                     cmp_per_path=a.cmp_period_file or "", cmp_per_sheet=a.cmp_period_sheet, cmp_per_basis=a.cmp_period_basis, cmp_per_kind=a.cmp_period_kind,
                     cmp_start=_d(a.cmp_start), cmp_end=_d(a.cmp_end), cmp_open_path=a.cmp_opening_file or "", cmp_open_sheet=a.cmp_opening_sheet,
                     template_path=a.template or "", commenced=a.commenced,
                     commencement_date=_d(a.commencement_date), pre_treatment="Include as opening balances" if a.pre_treatment == "include" else "Exclude and flag",
                     out_dir=a.out_dir or "", out_name=a.out_name or "", make_word=not a.no_word, banner=a.banner)
        res = generate(cfg, verify=not a.no_verify)
        print(summary_text(res))
        return 0
    except InputError as e:
        print(f"INPUT ERROR: {e}", file=sys.stderr)
        return 2
    except Exception:
        traceback.print_exc()
        return 1


def run_gui() -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except Exception as e:                      # pragma: no cover
        print(f"tkinter is not available ({e}). Use the command line: python financial_statement_generator.py --help", file=sys.stderr)
        return 2
    root = tk.Tk()
    root.title("Financial statement generator - Oman trading business (offline)")
    root.geometry("980x860")
    V = {k: tk.StringVar() for k in ("input", "sheet", "route", "tbb", "sign", "entity", "form", "fw", "ptype", "start", "end", "fys", "opening", "opening_sheet", "opening_date",
                                    "cpos", "cpos_sheet", "cpos_date", "cper", "cper_sheet", "cper_basis", "cper_start", "cper_end", "copen", "copen_sheet",
                                    "template", "commenced", "cdate", "pre", "outdir", "word", "banner", "cper_kind")}
    V["route"].set("journal"); V["tbb"].set("movement"); V["sign"].set("debit_positive"); V["form"].set(list(LEGAL_FORMS)[0]); V["fw"].set(FRAMEWORKS[1])
    V["ptype"].set("Interim"); V["cper_basis"].set("movement"); V["pre"].set("Include as opening balances"); V["commenced"].set("0"); V["word"].set("1"); V["cper_kind"].set("auto")
    canvas = tk.Canvas(root)
    sb = ttk.Scrollbar(root, orient="vertical", command=canvas.yview)
    frm = ttk.Frame(canvas)
    frm.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=frm, anchor="nw")
    canvas.configure(yscrollcommand=sb.set)
    canvas.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    row = [0]

    def label_frame(title: str):
        f = ttk.LabelFrame(frm, text=title, padding=6)
        f.grid(row=row[0], column=0, sticky="we", padx=8, pady=4)
        f.columnconfigure(1, weight=1)
        row[0] += 1
        return f

    def file_row(f, r, text, var, sheetvar=None, combo=None):
        ttk.Label(f, text=text).grid(row=r, column=0, sticky="w")
        ttk.Entry(f, textvariable=var, width=70).grid(row=r, column=1, sticky="we", padx=4)

        def browse():
            p = filedialog.askopenfilename(filetypes=[("Excel / CSV", "*.xlsx *.xlsm *.csv"), ("All files", "*.*")])
            if p:
                var.set(p)
                if sheetvar is not None and combo is not None:
                    combo["values"] = list_sheets(p)
                    sheetvar.set(combo["values"][0] if combo["values"] else "")
        ttk.Button(f, text="Browse...", command=browse).grid(row=r, column=2)

    f1 = label_frame("1. Input data (read-only; the source file is never modified)")
    file_row(f1, 0, "Input file", V["input"], V["sheet"], None)
    ttk.Label(f1, text="Worksheet").grid(row=1, column=0, sticky="w")
    cb = ttk.Combobox(f1, textvariable=V["sheet"], width=40)
    cb.grid(row=1, column=1, sticky="w", padx=4)

    def refresh_sheets(*_):
        if V["input"].get():
            cb["values"] = list_sheets(V["input"].get())
            if cb["values"] and V["sheet"].get() not in cb["values"]:
                V["sheet"].set(cb["values"][0])
    ttk.Button(f1, text="Load sheets", command=refresh_sheets).grid(row=1, column=2)
    ttk.Label(f1, text="Input type").grid(row=2, column=0, sticky="w")
    rf = ttk.Frame(f1)
    rf.grid(row=2, column=1, sticky="w")
    ttk.Radiobutton(rf, text="General ledger / journal", variable=V["route"], value="journal").pack(side="left")
    ttk.Radiobutton(rf, text="Trial balance", variable=V["route"], value="tb").pack(side="left", padx=10)
    ttk.Label(f1, text="Trial balance is").grid(row=3, column=0, sticky="w")
    rf = ttk.Frame(f1)
    rf.grid(row=3, column=1, sticky="w")
    ttk.Radiobutton(rf, text="Period-movement", variable=V["tbb"], value="movement").pack(side="left")
    ttk.Radiobutton(rf, text="Closing (balances at the reporting date)", variable=V["tbb"], value="closing").pack(side="left", padx=10)
    ttk.Label(f1, text="Signed amount column").grid(row=4, column=0, sticky="w")
    ttk.Combobox(f1, textvariable=V["sign"], values=["debit_positive", "credit_positive"], width=20, state="readonly").grid(row=4, column=1, sticky="w", padx=4)

    f2 = label_frame("2. Entity and reporting period")
    for i, (t, k) in enumerate([("Entity name", "entity")]):
        ttk.Label(f2, text=t).grid(row=i, column=0, sticky="w")
        ttk.Entry(f2, textvariable=V[k], width=60).grid(row=i, column=1, sticky="w", padx=4)
    ttk.Label(f2, text="Legal form").grid(row=1, column=0, sticky="w")
    ttk.Combobox(f2, textvariable=V["form"], values=list(LEGAL_FORMS), width=50, state="readonly").grid(row=1, column=1, sticky="w", padx=4)
    ttk.Label(f2, text="Reporting framework").grid(row=2, column=0, sticky="w")
    ttk.Combobox(f2, textvariable=V["fw"], values=FRAMEWORKS, width=70, state="readonly").grid(row=2, column=1, sticky="w", padx=4)
    ttk.Label(f2, text="Period type").grid(row=3, column=0, sticky="w")
    ttk.Combobox(f2, textvariable=V["ptype"], values=["Annual", "Interim"], width=12, state="readonly").grid(row=3, column=1, sticky="w", padx=4)
    for i, (t, k) in enumerate([("Period start (YYYY-MM-DD)", "start"), ("Reporting date / period end (YYYY-MM-DD)", "end"), ("Financial year start (YYYY-MM-DD; blank = period start)", "fys")]):
        ttk.Label(f2, text=t).grid(row=4 + i, column=0, sticky="w")
        ttk.Entry(f2, textvariable=V[k], width=16).grid(row=4 + i, column=1, sticky="w", padx=4)
    ttk.Label(f2, text="Journal lines dated before period start").grid(row=7, column=0, sticky="w")
    ttk.Combobox(f2, textvariable=V["pre"], values=["Include as opening balances", "Exclude and flag"], width=34, state="readonly").grid(row=7, column=1, sticky="w", padx=4)

    f3 = label_frame("3. Opening balances (never assumed)")
    file_row(f3, 0, "Opening trial balance (optional)", V["opening"], V["opening_sheet"], None)
    ttk.Label(f3, text="Opening TB worksheet / as-at date").grid(row=1, column=0, sticky="w")
    ef = ttk.Frame(f3)
    ef.grid(row=1, column=1, sticky="w")
    ttk.Entry(ef, textvariable=V["opening_sheet"], width=22).pack(side="left")
    ttk.Entry(ef, textvariable=V["opening_date"], width=14).pack(side="left", padx=6)
    ttk.Checkbutton(f3, text="The entity COMMENCED during this period (opening balances nil) - confirm only if records support it", variable=V["commenced"]).grid(row=2, column=0, columnspan=3, sticky="w")
    ttk.Label(f3, text="Commencement date").grid(row=3, column=0, sticky="w")
    ttk.Entry(f3, textvariable=V["cdate"], width=16).grid(row=3, column=1, sticky="w", padx=4)

    f4 = label_frame("4. Comparatives (optional; shown as 'Not provided' if absent)")
    file_row(f4, 0, "Comparative position TB (closing)", V["cpos"])
    file_row(f4, 1, "Comparative period file (blank = same ledger file)", V["cper"])
    ttk.Label(f4, text="Prior-period basis / start / end").grid(row=2, column=0, sticky="w")
    ef = ttk.Frame(f4)
    ef.grid(row=2, column=1, sticky="w")
    ttk.Combobox(ef, textvariable=V["cper_basis"], values=["movement", "closing"], width=10, state="readonly").pack(side="left")
    ttk.Entry(ef, textvariable=V["cper_start"], width=12).pack(side="left", padx=6)
    ttk.Entry(ef, textvariable=V["cper_end"], width=12).pack(side="left")
    file_row(f4, 3, "Comparative period opening TB", V["copen"])
    ttk.Label(f4, text="Comparative period file is a").grid(row=4, column=0, sticky="w")
    ttk.Combobox(f4, textvariable=V["cper_kind"], values=["auto", "journal", "tb"], width=12, state="readonly").grid(row=4, column=1, sticky="w", padx=4)
    ttk.Label(f4, text="Comparative position date (YYYY-MM-DD; blank = last year-end)").grid(row=5, column=0, sticky="w")
    ttk.Entry(f4, textvariable=V["cpos_date"], width=16).grid(row=5, column=1, sticky="w", padx=4)

    f5 = label_frame("5. Policies / notes template (optional)")
    file_row(f5, 0, "Policies / notes template", V["template"])

    f6 = label_frame("6. Output")
    ttk.Label(f6, text="Output folder").grid(row=0, column=0, sticky="w")
    ttk.Entry(f6, textvariable=V["outdir"], width=70).grid(row=0, column=1, padx=4, sticky="we")
    ttk.Button(f6, text="Browse...", command=lambda: V["outdir"].set(filedialog.askdirectory() or V["outdir"].get())).grid(row=0, column=2)
    ttk.Label(f6, text="A new file is always created; source files are never overwritten.").grid(row=1, column=1, sticky="w")
    ttk.Checkbutton(f6, text="Create Word report with the workbook", variable=V["word"]).grid(row=2, column=1, sticky="w")
    ttk.Label(f6, text="Banner text (optional)").grid(row=4, column=0, sticky="w")
    ttk.Entry(f6, textvariable=V["banner"], width=70).grid(row=4, column=1, sticky="we", padx=4)
    status = tk.StringVar(value="Ready.")

    def go():
        try:
            cfg = Config(entity=V["entity"].get(), legal_form=V["form"].get(), framework=V["fw"].get(), period_type=V["ptype"].get(), start=_d(V["start"].get()), end=_d(V["end"].get()),
                         fy_start=_d(V["fys"].get()), route=V["route"].get(), input_path=V["input"].get(), sheet=V["sheet"].get() or None, tb_basis=V["tbb"].get(),
                         sign_conv=V["sign"].get(), opening_path=V["opening"].get(), opening_sheet=V["opening_sheet"].get() or None, opening_date=_d(V["opening_date"].get()),
                         cmp_pos_path=V["cpos"].get(), cmp_pos_date=_d(V["cpos_date"].get()), cmp_per_path=V["cper"].get(), cmp_per_kind=V["cper_kind"].get() or "auto", cmp_per_basis=V["cper_basis"].get(), cmp_start=_d(V["cper_start"].get()), cmp_end=_d(V["cper_end"].get()),
                         cmp_open_path=V["copen"].get(), template_path=V["template"].get(),
                         commenced=V["commenced"].get() == "1", commencement_date=_d(V["cdate"].get()), pre_treatment=V["pre"].get(), out_dir=V["outdir"].get(),
                         make_word=V["word"].get() == "1", banner=V["banner"].get())
            status.set("Working ...")
            root.update_idletasks()
            res = generate(cfg, log=lambda s: status.set(s))
            status.set("Done.")
            messagebox.showinfo("Workbook created", summary_text(res)[:3500])
        except InputError as e:
            status.set("Input error.")
            messagebox.showerror("Input error", str(e))
        except PermissionError as e:
            status.set("File is locked.")
            messagebox.showerror("File is locked or not writable", f"{e}\n\nClose the file in Excel / Word, pause OneDrive syncing, or choose a local output folder such as C:\\FSGen\\out, then try again.")
        except Exception as e:
            status.set("Unexpected error.")
            messagebox.showerror("Unexpected error", f"{e}\n\n{traceback.format_exc()[-1500:]}")
    bf = ttk.Frame(frm)
    bf.grid(row=row[0], column=0, pady=10)
    ttk.Button(bf, text="Generate workbook", command=go).pack(side="left", padx=8)
    def from_wb():
        p = filedialog.askopenfilename(title="Workbook saved by Excel", filetypes=[("Excel", "*.xlsx")])
        if not p:
            return
        try:
            res = word_from_workbook(p, V["outdir"].get(), "", V["banner"].get())
            messagebox.showinfo("Word report created", str(res["word"]))
        except InputError as e:
            messagebox.showerror("Input error", str(e))
    ttk.Button(bf, text="Word report from a saved workbook...", command=from_wb).pack(side="left", padx=8)
    ttk.Button(bf, text="Close", command=root.destroy).pack(side="left")
    ttk.Label(frm, textvariable=status).grid(row=row[0] + 1, column=0, sticky="w", padx=8)
    root.mainloop()
    return 0


if __name__ == "__main__":
    for _name in ("stdout", "stderr"):          # a windowed (no-console) executable has no stdout/stderr
        if getattr(sys, _name) is None:
            setattr(sys, _name, open(os.devnull, "w"))
    sys.exit(cli())
