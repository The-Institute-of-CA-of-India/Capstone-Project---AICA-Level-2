"""Central configuration: branding, canonical schema, default thresholds and rule metadata."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

APP_NAME = "ANA SmartLedger"
APP_TAGLINE = "AI-Powered Ledger Scrutiny & Financial Exception Reporting"
FIRM_NAME = "Arora Nakul & Associates"
FIRM_URL = "aroranakul.com"
APP_VERSION = "1.0.1"

# Brand palette
NAVY = "#0B1F3A"
NAVY_LIGHT = "#1C3559"
GOLD = "#B8975A"
GOLD_LIGHT = "#E9DFC9"
WHITE = "#FFFFFF"
SURFACE = "#F6F7F9"
INK = "#1F2937"
INK_MUTED = "#6B7280"
RISK_COLOURS = {"High": "#B42318", "Medium": "#C27C0E", "Low": "#3B6E8F"}

# Canonical ledger schema: key -> (display label, required?)
CANONICAL_COLUMNS = {
    "date": ("Transaction Date", True),
    "voucher_no": ("Voucher Number", False),
    "ledger": ("Ledger Name", True),
    "party": ("Party Name", False),
    "narration": ("Narration", False),
    "debit": ("Debit", True),
    "credit": ("Credit", True),
}

# Synonyms used to auto-suggest a column mapping (compared after normalisation).
COLUMN_SYNONYMS = {
    "date": ["date", "transaction date", "txn date", "voucher date", "posting date", "entry date", "vch date"],
    "voucher_no": ["voucher number", "voucher no", "vch no", "voucher", "vch", "voucher ref", "doc no",
                   "document number", "reference", "ref no", "entry no"],
    "ledger": ["ledger name", "ledger", "account", "account name", "gl account", "account head", "particulars"],
    "party": ["party name", "party", "vendor", "customer", "counterparty", "supplier", "payee", "name"],
    "narration": ["narration", "description", "remarks", "memo", "details", "notes"],
    "debit": ["debit", "dr", "debit amount", "dr amount", "debit (inr)", "debit amt", "withdrawal"],
    "credit": ["credit", "cr", "credit amount", "cr amount", "credit (inr)", "credit amt", "deposit"],
}

# Exception categories: code -> metadata
CATEGORIES = {
    "DUPLICATE": {
        "label": "Potential duplicate transaction",
        "base_risk": "High",
        "procedure": "Compare both entries with the source documents (invoice, bill, bank statement). "
                     "Confirm whether two distinct transactions occurred; if not, obtain approval to reverse the duplicate.",
    },
    "MISSING_NARRATION": {
        "label": "Missing narration",
        "base_risk": "Low",
        "procedure": "Obtain the supporting voucher and ascertain the nature and purpose of the transaction. "
                     "Request the accountant to update the narration.",
    },
    "MISSING_VOUCHER": {
        "label": "Missing voucher number",
        "base_risk": "Medium",
        "procedure": "Trace the entry to the day book and supporting document. Confirm that it was authorised "
                     "and that voucher numbering controls are operating.",
    },
    "LARGE_AMOUNT": {
        "label": "Unusually large for ledger",
        "base_risk": "High",
        "procedure": "Vouch the transaction to invoice, agreement and approval. Confirm the business purpose "
                     "and correct ledger classification.",
    },
    "ROUND_AMOUNT": {
        "label": "Round-number amount",
        "base_risk": "Medium",
        "procedure": "Verify the basis of the round amount (advance, estimate, provision or cash payment) "
                     "and agree it to supporting documentation.",
    },
    "WEEKEND": {
        "label": "Weekend transaction",
        "base_risk": "Low",
        "procedure": "Confirm whether the entity operated on the date and whether the posting date agrees "
                     "with the document date. Review authorisation.",
    },
    "PERSONAL_EXPENSE": {
        "label": "Potential personal expense",
        "base_risk": "Medium",
        "procedure": "Examine the bill and establish whether the expense was incurred wholly for business. "
                     "If personal, consider reclassification to the proprietor/director/partner account.",
    },
    "NEGATIVE_AMOUNT": {
        "label": "Negative debit/credit amount",
        "base_risk": "High",
        "procedure": "Ascertain why a negative value was recorded instead of a reversing entry on the opposite side. "
                     "Review the original transaction and its correction.",
    },
    "BOTH_DR_CR": {
        "label": "Both debit and credit on one line",
        "base_risk": "Medium",
        "procedure": "Review the voucher to determine the correct side and amount. Check whether the line "
                     "represents a data-entry or export error.",
    },
    "OUT_OF_PERIOD": {
        "label": "Outside selected financial period",
        "base_risk": "Medium",
        "procedure": "Confirm the transaction date against the source document and assess whether the entry "
                     "belongs to a different accounting period (cut-off).",
    },
}

RISK_ORDER = {"High": 0, "Medium": 1, "Low": 2}
REVIEW_STATUSES = ["Pending", "Accepted for further verification", "Rejected", "Resolved"]

DEFAULT_PERSONAL_KEYWORDS = [
    "personal", "family", "school fees", "tuition fees", "jewellery", "jewelry", "gold",
    "vacation", "holiday trip", "netflix", "club membership", "gym", "residence", "birthday",
    "household", "wife", "son", "daughter", "salon", "spa",
]

NARRATION_PLACEHOLDERS = {"", "-", "--", ".", "na", "n/a", "nil", "none", "null", "nan", "tbd"}


def current_fy_defaults() -> tuple[date, date]:
    """Default to the most recently completed Indian financial year (1 April - 31 March)."""
    today = date.today()
    end_year = today.year if today.month >= 4 else today.year - 1
    return date(end_year - 1, 4, 1), date(end_year, 3, 31)


@dataclass
class ScrutinyConfig:
    period_start: date = field(default_factory=lambda: current_fy_defaults()[0])
    period_end: date = field(default_factory=lambda: current_fy_defaults()[1])
    materiality: float = 100_000.0          # findings at/above this amount are escalated one risk level
    round_threshold: float = 50_000.0       # minimum amount for the round-number test
    round_base: float = 10_000.0            # amount must be an exact multiple of this
    large_multiplier: float = 5.0           # amount > multiplier x ledger median
    large_min_amount: float = 10_000.0      # ignore trivial amounts in the large-transaction test
    large_min_ledger_txns: int = 5          # ledgers with fewer entries are compared with the overall median
    weekend_days: tuple[int, ...] = (5, 6)  # Monday=0 ... Sunday=6
    personal_keywords: tuple[str, ...] = tuple(DEFAULT_PERSONAL_KEYWORDS)
    enabled_checks: tuple[str, ...] = tuple(CATEGORIES.keys())
