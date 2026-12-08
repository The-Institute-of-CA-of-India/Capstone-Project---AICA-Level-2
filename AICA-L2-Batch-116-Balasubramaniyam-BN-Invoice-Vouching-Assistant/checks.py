"""Vouching checks run on each extracted invoice.

Each check takes the invoice fields (the dict returned by extract_invoice) and
returns a Flag if something needs review, or None. run_checks() runs them all.
"""
from dataclasses import asdict, dataclass
from datetime import date

from gstin import is_valid_format, is_valid_gstin

TOTAL_TOLERANCE = 1.00       # Rs - check 2
PAISE_TOLERANCE = 0.01       # Rs - "zero" / "equal" comparisons in checks 3 and 4
ROUND_FIGURE_UNIT = 1000     # check 7: totals that are an exact multiple of Rs 1,000


@dataclass
class Flag:
    code: str
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


def _num(x) -> float | None:
    try:
        return None if x is None or x == "" else float(x)
    except (TypeError, ValueError):
        return None


def _amt(x) -> float:
    """Tax amount, treating missing as zero."""
    return _num(x) or 0.0


def _is_zero(x: float) -> bool:
    return abs(x) < PAISE_TOLERANCE


def _norm(s) -> str:
    return (s or "").strip().upper()


# 1 ------------------------------------------------------------------------- #
def check_gstin_format(inv: dict) -> list[Flag]:
    flags = []
    for field, label in (("vendor_gstin", "Vendor"), ("buyer_gstin", "Buyer")):
        value = _norm(inv.get(field))
        if not value:
            flags.append(Flag("GSTIN_FORMAT", f"{label} GSTIN is missing."))
        elif not is_valid_format(value):
            flags.append(Flag("GSTIN_FORMAT",
                              f"{label} GSTIN '{value}' does not match the GSTIN format."))
        elif not is_valid_gstin(value):
            flags.append(Flag("GSTIN_FORMAT",
                              f"{label} GSTIN '{value}' has an invalid check character "
                              f"(checksum failed)."))
    return flags


# 2 ------------------------------------------------------------------------- #
def check_total(inv: dict) -> Flag | None:
    taxable, total = _num(inv.get("taxable_value")), _num(inv.get("total"))
    if taxable is None or total is None:
        return Flag("TOTAL_MISMATCH", "Taxable value or total is missing.")
    computed = taxable + _amt(inv.get("cgst")) + _amt(inv.get("sgst")) + _amt(inv.get("igst"))
    diff = total - computed
    if abs(diff) > TOTAL_TOLERANCE:
        return Flag("TOTAL_MISMATCH",
                    f"Taxable value + taxes = {computed:,.2f} but total is {total:,.2f} "
                    f"(difference {diff:+,.2f}).")
    return None


# 3 ------------------------------------------------------------------------- #
def check_tax_type(inv: dict) -> Flag | None:
    v, b = _norm(inv.get("vendor_gstin")), _norm(inv.get("buyer_gstin"))
    if len(v) < 2 or len(b) < 2 or not (v[:2].isdigit() and b[:2].isdigit()):
        return None  # cannot tell the states; check 1 reports the GSTIN problem
    cgst, sgst, igst = _amt(inv.get("cgst")), _amt(inv.get("sgst")), _amt(inv.get("igst"))

    if v[:2] == b[:2]:
        if not _is_zero(igst):
            return Flag("TAX_TYPE",
                        f"Intra-state supply (state {v[:2]}) but IGST of {igst:,.2f} "
                        f"charged; CGST + SGST expected.")
        if _is_zero(cgst) and _is_zero(sgst):
            return Flag("TAX_TYPE",
                        f"Intra-state supply (state {v[:2]}) but no CGST/SGST charged.")
    else:
        if not (_is_zero(cgst) and _is_zero(sgst)):
            return Flag("TAX_TYPE",
                        f"Inter-state supply ({v[:2]} to {b[:2]}) but CGST/SGST charged; "
                        f"IGST only expected.")
        if _is_zero(igst):
            return Flag("TAX_TYPE",
                        f"Inter-state supply ({v[:2]} to {b[:2]}) but no IGST charged.")
    return None


# 4 ------------------------------------------------------------------------- #
def check_cgst_equals_sgst(inv: dict) -> Flag | None:
    cgst, sgst = _amt(inv.get("cgst")), _amt(inv.get("sgst"))
    if abs(cgst - sgst) >= PAISE_TOLERANCE:
        return Flag("CGST_SGST_UNEQUAL",
                    f"CGST {cgst:,.2f} does not equal SGST {sgst:,.2f}.")
    return None


# 5 ------------------------------------------------------------------------- #
def check_duplicate(inv: dict, existing: list[dict]) -> Flag | None:
    """`existing` holds earlier invoices, each with id, vendor_gstin and invoice_no."""
    key = (_norm(inv.get("vendor_gstin")), _norm(inv.get("invoice_no")))
    if not all(key):
        return None
    for other in existing:
        if (_norm(other.get("vendor_gstin")), _norm(other.get("invoice_no"))) == key:
            return Flag("DUPLICATE",
                        f"Invoice no. {inv.get('invoice_no')} from vendor GSTIN {key[0]} "
                        f"already recorded (record #{other.get('id')}).")
    return None


# 6 ------------------------------------------------------------------------- #
def check_sunday(inv: dict) -> Flag | None:
    raw = inv.get("invoice_date")
    try:
        d = date.fromisoformat(str(raw))
    except (TypeError, ValueError):
        return Flag("SUNDAY_DATE", f"Invoice date '{raw}' could not be read as YYYY-MM-DD.")
    if d.weekday() == 6:
        return Flag("SUNDAY_DATE", f"Invoice dated on a Sunday ({d:%d-%m-%Y}).")
    return None


# 7 ------------------------------------------------------------------------- #
def check_round_total(inv: dict) -> Flag | None:
    total = _num(inv.get("total"))
    if total is None or total <= 0:
        return None
    if round(total, 2) % ROUND_FIGURE_UNIT == 0:
        return Flag("ROUND_TOTAL",
                    f"Round-figure total of {total:,.2f} (multiple of {ROUND_FIGURE_UNIT:,}).")
    return None


# --------------------------------------------------------------------------- #
# Check catalogue, per-check results and overall status
# --------------------------------------------------------------------------- #
ERROR, WARNING = "error", "warning"

# (code, label shown to the auditor, severity). Order is the display order.
CHECKS = [
    ("GSTIN_FORMAT", "GSTIN format and checksum", ERROR),
    ("TOTAL_MISMATCH", "Taxable value + taxes = total (within Rs 1)", ERROR),
    ("TAX_TYPE", "Tax type matches place of supply", ERROR),
    ("CGST_SGST_UNEQUAL", "CGST equals SGST", ERROR),
    ("DUPLICATE", "No duplicate vendor GSTIN + invoice no.", ERROR),
    ("SUNDAY_DATE", "Invoice not dated on a Sunday", WARNING),
    ("ROUND_TOTAL", "Total is not a round figure", WARNING),
]
SEVERITY = {code: sev for code, _, sev in CHECKS}

PASSED, REVIEW, FLAGGED = "Passed", "Review", "Flagged"


def invoice_status(flags: list[dict]) -> str:
    """Passed: no flags. Review: warnings only. Flagged: any error."""
    if not flags:
        return PASSED
    if any(SEVERITY.get(f["code"], ERROR) == ERROR for f in flags):
        return FLAGGED
    return REVIEW


def check_results(flags: list[dict]) -> list[dict]:
    """One entry per check: Pass, Fail (error) or Warning, with the flag messages."""
    results = []
    for code, label, severity in CHECKS:
        messages = [f["message"] for f in flags if f["code"] == code]
        if not messages:
            result = "Pass"
        else:
            result = "Fail" if severity == ERROR else "Warning"
        results.append({"code": code, "label": label, "severity": severity,
                        "result": result, "messages": messages})
    return results


# --------------------------------------------------------------------------- #
def run_checks(inv: dict, existing: list[dict] | None = None) -> list[Flag]:
    flags = list(check_gstin_format(inv))
    for result in (
        check_total(inv),
        check_tax_type(inv),
        check_cgst_equals_sgst(inv),
        check_duplicate(inv, existing or []),
        check_sunday(inv),
        check_round_total(inv),
    ):
        if result:
            flags.append(result)
    return flags
