"""
GST IntelliScrutiny AI - Deterministic Reconciliation Engine
=============================================================
AICA Level 2 (Batch 113) Capstone - CA Sumit Notani

All financial figures are computed here using Python Decimal.
Generative AI is NEVER used as the calculator; AI only explains
results produced by this module.

Standardised CSV input format (one row per line item):

    record_id, category, line_type, tax_period, description,
    igst, cgst, sgst, cess, evidence_ref, evidence_status, remarks

category      : OUTWARD | ITC
line_type     :
    OUTWARD reported figures : GSTR1, GSTR3B
    ITC reported figures     : GSTR3B_ITC, GSTR2B, GSTR2A
    Reconciling adjustments  : AMENDMENT, CREDIT_NOTE, TIMING,
                               REVERSAL, RECLAIM, OTHER
evidence_status (adjustments only): VERIFIED | PENDING | NOT_AVAILABLE

Adjustments are entered as POSITIVE amounts that explain (reduce) the
discrepancy. Only adjustments that carry an evidence reference AND are
marked VERIFIED are treated as valid reconciling adjustments. All other
claimed adjustments are reported separately and never silently counted.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field, asdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Iterable

APP_NAME = "GST IntelliScrutiny AI"
APP_VERSION = "3.0 - Capstone Edition"

HEADS = ("igst", "cgst", "sgst", "cess")
REQUIRED_COLUMNS = ("record_id", "category", "line_type", "igst", "cgst", "sgst")
OPTIONAL_COLUMNS = ("tax_period", "description", "cess", "evidence_ref",
                    "evidence_status", "remarks")
ALL_COLUMNS = ("record_id", "category", "line_type", "tax_period", "description",
               "igst", "cgst", "sgst", "cess", "evidence_ref", "evidence_status",
               "remarks")

CATEGORIES = ("OUTWARD", "ITC")
REPORTED_TYPES = {
    "OUTWARD": ("GSTR1", "GSTR3B"),
    "ITC": ("GSTR3B_ITC", "GSTR2B", "GSTR2A"),
}
ADJUSTMENT_TYPES = {
    "OUTWARD": ("AMENDMENT", "CREDIT_NOTE", "TIMING", "OTHER"),
    "ITC": ("TIMING", "REVERSAL", "RECLAIM", "OTHER"),
}
EVIDENCE_STATUSES = ("VERIFIED", "PENDING", "NOT_AVAILABLE")

CATEGORY_LABELS = {
    "OUTWARD": "Outward tax liability (GSTR-1 vs GSTR-3B)",
    "ITC": "Input Tax Credit (GSTR-3B vs GSTR-2A/2B)",
}

ZERO = Decimal("0.00")
TWO_PLACES = Decimal("0.01")

DRAFT_DISCLAIMER = (
    "DRAFT FOR PROFESSIONAL REVIEW - Prepared with the assistance of "
    "GST IntelliScrutiny AI (an educational AICA Level 2 Capstone prototype). "
    "This draft does not constitute a final opinion or an admission of liability. "
    "All facts, figures, legal references and submissions must be independently "
    "verified by the Chartered Accountant before use. Unresolved differences are "
    "matters for professional examination and are not automatically a tax liability."
)


# --------------------------------------------------------------------------
# Data structures
# --------------------------------------------------------------------------
@dataclass
class Issue:
    severity: str          # ERROR | WARNING | INFO
    code: str
    message: str
    record_id: str = ""
    category: str = ""

    def as_dict(self):
        return asdict(self)


@dataclass
class LineItem:
    row_no: int
    record_id: str
    category: str
    line_type: str
    tax_period: str
    description: str
    amounts: dict            # head -> Decimal
    evidence_ref: str
    evidence_status: str
    remarks: str
    is_adjustment: bool = False
    is_valid_adjustment: bool = False
    exclusion_reason: str = ""

    @property
    def total(self) -> Decimal:
        return sum(self.amounts.values(), ZERO)

    def as_dict(self):
        d = {
            "row_no": self.row_no, "record_id": self.record_id,
            "category": self.category, "line_type": self.line_type,
            "tax_period": self.tax_period, "description": self.description,
        }
        for h in HEADS:
            d[h] = self.amounts.get(h, ZERO)
        d["total"] = self.total
        d.update({
            "evidence_ref": self.evidence_ref,
            "evidence_status": self.evidence_status,
            "remarks": self.remarks,
            "is_adjustment": self.is_adjustment,
            "counted_as_valid": self.is_valid_adjustment,
            "exclusion_reason": self.exclusion_reason,
        })
        return d


@dataclass
class CategoryResult:
    category: str
    label: str
    source_a: str                 # e.g. GSTR1 / GSTR3B_ITC
    source_b: str                 # e.g. GSTR3B / GSTR2B
    reported_a: dict
    reported_b: dict
    signed_difference: dict       # head -> A - B (may be negative)
    gross_discrepancy: Decimal    # adverse discrepancy (>= 0)
    valid_adjustments: Decimal
    valid_adjustments_by_head: dict
    unsupported_adjustments: Decimal
    unresolved: Decimal
    unresolved_by_head: dict
    reconciled_pct: Decimal | None
    note: str = ""

    def as_dict(self):
        d = asdict(self)
        return d


@dataclass
class ReconciliationResult:
    financial_year: str
    fy_start: int | None
    categories: dict = field(default_factory=dict)   # cat -> CategoryResult
    items: list = field(default_factory=list)         # LineItem
    issues: list = field(default_factory=list)        # Issue
    total_gross: Decimal = ZERO
    total_valid_adjustments: Decimal = ZERO
    total_unsupported_adjustments: Decimal = ZERO
    total_unresolved: Decimal = ZERO
    reconciled_pct: Decimal | None = None
    unresolved_pct: Decimal | None = None

    @property
    def has_errors(self) -> bool:
        return any(i.severity == "ERROR" for i in self.issues)

    def issue_counts(self):
        out = {"ERROR": 0, "WARNING": 0, "INFO": 0}
        for i in self.issues:
            out[i.severity] = out.get(i.severity, 0) + 1
        return out

    def summary_rows(self):
        """Rows for the summary table (Particulars x Outward / ITC / Total)."""
        o = self.categories.get("OUTWARD")
        i = self.categories.get("ITC")

        def g(c, attr):
            return getattr(c, attr) if c else ZERO

        return [
            ("Gross discrepancy", g(o, "gross_discrepancy"), g(i, "gross_discrepancy"), self.total_gross),
            ("Valid reconciling adjustments (evidence verified)", g(o, "valid_adjustments"),
             g(i, "valid_adjustments"), self.total_valid_adjustments),
            ("Unresolved discrepancy", g(o, "unresolved"), g(i, "unresolved"), self.total_unresolved),
            ("Claimed adjustments NOT counted (evidence pending / unsupported)",
             g(o, "unsupported_adjustments"), g(i, "unsupported_adjustments"),
             self.total_unsupported_adjustments),
        ]


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
_MONEY_CLEAN = re.compile(r"[₹,\s]|^rs\.?|^inr", re.IGNORECASE)


def parse_money(value) -> Decimal:
    """Parse an Indian-format amount string into Decimal (2 dp).

    Accepts '1,50,000', '₹ 1,50,000.00', 'Rs. 500', '' (=> 0).
    Raises ValueError for anything that is not a finite number.
    """
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        d = value
    elif isinstance(value, bool):
        raise ValueError("Boolean is not a valid amount")
    elif isinstance(value, int):
        d = Decimal(value)
    elif isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError("Amount is not a finite number")
        d = Decimal(str(value))
    else:
        s = str(value).strip()
        if s == "" or s.lower() in ("nan", "none", "-"):
            return ZERO
        neg = False
        if s.startswith("(") and s.endswith(")"):
            neg, s = True, s[1:-1]
        s = _MONEY_CLEAN.sub("", s.strip())
        s = s.replace("rs.", "").replace("Rs.", "")
        if not re.fullmatch(r"[+-]?\d+(\.\d+)?", s):
            raise ValueError(f"'{value}' is not a valid amount")
        d = Decimal(s)
        if neg:
            d = -d
    if not d.is_finite():
        raise ValueError("Amount is not a finite number")
    return d.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def pct(numerator: Decimal, denominator: Decimal) -> Decimal | None:
    if denominator is None or denominator <= 0:
        return None
    return (numerator / denominator * Decimal(100)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def fmt_inr(value, symbol: bool = True) -> str:
    """Format a number in the Indian digit grouping, e.g. 1,50,000.00"""
    if value is None:
        return "N/A"
    d = Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    neg = d < 0
    d = abs(d)
    whole, frac = f"{d:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    s = f"{whole}.{frac}"
    if symbol:
        s = "₹" + s
    return ("-" if neg else "") + s


def parse_fy(text: str | None) -> int | None:
    """Return the starting calendar year of a GST financial year.
    '2023-24', 'FY 2023-2024', '2023–24' -> 2023. Returns None if unparseable."""
    if not text:
        return None
    m = re.search(r"(20\d{2})\s*[-–/]\s*(\d{2,4})", str(text))
    if m:
        start = int(m.group(1))
        end = m.group(2)
        end_full = int(end) if len(end) == 4 else int(str(start)[:2] + end)
        if end_full == start + 1:
            return start
        return None
    m = re.fullmatch(r"\s*(20\d{2})\s*", str(text))
    if m:
        return int(m.group(1))
    return None


def fy_label(fy_start: int | None) -> str:
    if fy_start is None:
        return "Not specified"
    return f"{fy_start}-{str(fy_start + 1)[-2:]}"


def itc_regime(fy_start: int | None) -> str:
    """Plain-language note on which ITC matching regime applies.
    This is a research aid and must be verified against the statute."""
    if fy_start is None:
        return ("Financial year not specified - the applicable ITC conditions "
                "(GSTR-2A / GSTR-2B / rule 36(4)) cannot be determined.")
    if fy_start <= 2018:
        return ("FY {0}: GSTR-2B did not exist. Rule 36(4) restriction applied only from "
                "9 Oct 2019. Comparison is ordinarily with GSTR-2A; see Circular "
                "183/15/2022-GST for FY 2017-18 and 2018-19 mismatches (verify).").format(fy_label(fy_start))
    if fy_start in (2019, 2020):
        return ("FY {0}: Rule 36(4) provisional-credit limits applied (20% from 9 Oct 2019, "
                "10% from 1 Jan 2020, 5% from 1 Jan 2021) by reference to GSTR-2A; GSTR-2B "
                "was introduced in Aug 2020. Section 16(2)(aa) was not yet in force (verify).").format(fy_label(fy_start))
    if fy_start == 2021:
        return ("FY 2021-22: Mixed period. Up to 31 Dec 2021 rule 36(4) 5% limit applied; from "
                "1 Jan 2022 section 16(2)(aa) and amended rule 36(4) restrict ITC to invoices "
                "communicated in GSTR-2B (verify).")
    return ("FY {0}: Section 16(2)(aa) and rule 36(4) restrict ITC to invoices furnished by "
            "suppliers and communicated in GSTR-2B. Comparison of GSTR-3B ITC with GSTR-2B "
            "is appropriate (verify).").format(fy_label(fy_start))


def proceedings_regime(fy_start: int | None) -> str:
    if fy_start is None:
        return "Financial year not specified."
    if fy_start <= 2023:
        return (f"FY {fy_label(fy_start)}: demand provisions under Section 73 (non-fraud) / "
                "Section 74 (fraud, wilful misstatement or suppression) apply (verify).")
    return (f"FY {fy_label(fy_start)}: Section 74A (inserted by the Finance (No. 2) Act, 2024) "
            "applies to demands for FY 2024-25 onwards (verify).")


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    """Neutralise spreadsheet formula injection for TEXT values.
    Numbers are returned unchanged."""
    if isinstance(value, str) and value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
def _normalise_header(h: str) -> str:
    return re.sub(r"[^a-z0-9_]", "", str(h).strip().lower().replace(" ", "_"))


def read_rows(source) -> list[dict]:
    """Read CSV (path, bytes, str or file-like) or Excel (.xlsx bytes/path)
    into a list of dicts with normalised headers. Values are strings."""
    data = None
    name = ""
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    elif hasattr(source, "read"):
        name = getattr(source, "name", "") or ""
        data = source.read()
        if isinstance(data, str):
            data = data.encode("utf-8")
    elif isinstance(source, str) and "\n" not in source and len(source) < 500:
        name = source
        with open(source, "rb") as f:
            data = f.read()
    else:
        data = str(source).encode("utf-8")

    if data[:2] == b"PK" or name.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        ws = wb.worksheets[0]
        rows_iter = ws.iter_rows(values_only=True)
        headers = [_normalise_header(h or "") for h in next(rows_iter)]
        rows = []
        for r in rows_iter:
            if r is None or all(v in (None, "") for v in r):
                continue
            rows.append({headers[i]: ("" if v is None else str(v)) for i, v in enumerate(r) if i < len(headers)})
        return rows

    text = data.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        return []
    reader.fieldnames = [_normalise_header(h) for h in reader.fieldnames]
    rows = []
    for r in reader:
        if all((v or "").strip() == "" for v in r.values() if isinstance(v, str)):
            continue
        rows.append({k: (v if isinstance(v, str) else "") for k, v in r.items() if k})
    return rows


# --------------------------------------------------------------------------
# Reconciliation
# --------------------------------------------------------------------------
def _empty_heads():
    return {h: ZERO for h in HEADS}


def reconcile(rows: Iterable[dict], financial_year: str | None = None) -> ReconciliationResult:
    rows = list(rows)
    fy_start = parse_fy(financial_year)
    result = ReconciliationResult(financial_year=fy_label(fy_start) if fy_start else (financial_year or ""),
                                  fy_start=fy_start)
    issues = result.issues

    if not rows:
        issues.append(Issue("ERROR", "NO_DATA", "The input file contains no data rows."))
        return result

    cols = set(rows[0].keys())
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in cols]
    if missing_cols:
        issues.append(Issue("ERROR", "MISSING_COLUMNS",
                            "Mandatory column(s) missing: " + ", ".join(missing_cols)))
        return result

    if fy_start is None:
        issues.append(Issue("WARNING", "FY_MISSING",
                            "Financial year not specified or invalid; FY-specific legal checks skipped."))

    seen_ids = set()
    seen_signatures = {}
    for idx, raw in enumerate(rows, start=2):  # row 1 = header
        rid = (raw.get("record_id") or "").strip()
        cat = (raw.get("category") or "").strip().upper()
        ltype = (raw.get("line_type") or "").strip().upper()
        ref = (raw.get("evidence_ref") or "").strip()
        status = (raw.get("evidence_status") or "").strip().upper().replace(" ", "_")

        missing = [c for c, v in (("record_id", rid), ("category", cat), ("line_type", ltype)) if not v]
        if missing:
            issues.append(Issue("ERROR", "MISSING_FIELD",
                                f"Row {idx}: mandatory field(s) blank: {', '.join(missing)}. Row excluded.",
                                rid, cat))
            continue
        if rid in seen_ids:
            issues.append(Issue("ERROR", "DUPLICATE_ID",
                                f"Row {idx}: record_id '{rid}' is repeated. Duplicate row excluded.", rid, cat))
            continue
        seen_ids.add(rid)
        if cat not in CATEGORIES:
            issues.append(Issue("ERROR", "BAD_CATEGORY",
                                f"Row {idx}: category '{cat}' is invalid (use OUTWARD or ITC). Row excluded.",
                                rid, cat))
            continue
        allowed = REPORTED_TYPES[cat] + ADJUSTMENT_TYPES[cat]
        if ltype not in allowed:
            issues.append(Issue("ERROR", "BAD_LINE_TYPE",
                                f"Row {idx}: line_type '{ltype}' is not valid for {cat}. "
                                f"Allowed: {', '.join(allowed)}. Row excluded.", rid, cat))
            continue

        amounts = {}
        bad = []
        for h in HEADS:
            try:
                amounts[h] = parse_money(raw.get(h, ""))
            except ValueError as e:
                bad.append(f"{h.upper()}: {e}")
        if bad:
            issues.append(Issue("ERROR", "INVALID_NUMBER",
                                f"Row {idx}: invalid numerical value(s) - {'; '.join(bad)}. Row excluded.",
                                rid, cat))
            continue

        item = LineItem(idx, rid, cat, ltype, (raw.get("tax_period") or "").strip(),
                        (raw.get("description") or "").strip(), amounts, ref, status,
                        (raw.get("remarks") or "").strip())
        item.is_adjustment = ltype in ADJUSTMENT_TYPES[cat]

        if any(v < 0 for v in amounts.values()):
            if item.is_adjustment:
                item.exclusion_reason = "Negative adjustment amount"
                issues.append(Issue("ERROR", "NEGATIVE_ADJUSTMENT",
                                    f"Row {idx}: adjustment has a negative amount. Enter adjustments as "
                                    "positive amounts that explain the discrepancy. Not counted.", rid, cat))
            else:
                issues.append(Issue("WARNING", "NEGATIVE_VALUE",
                                    f"Row {idx}: reported figure contains a negative value - please verify.",
                                    rid, cat))
        if item.total == ZERO:
            issues.append(Issue("WARNING", "ZERO_ROW", f"Row {idx}: all amounts are zero.", rid, cat))

        sig = (cat, ltype, item.tax_period.lower(), item.description.lower(),
               tuple(amounts[h] for h in HEADS))
        if sig in seen_signatures and item.total != ZERO:
            if item.is_adjustment and not item.exclusion_reason:
                item.exclusion_reason = f"Possible duplicate of {seen_signatures[sig]}"
            issues.append(Issue("WARNING", "POSSIBLE_DUPLICATE",
                                f"Row {idx}: identical to record '{seen_signatures[sig]}' "
                                f"(same type, period, description and amounts)."
                                + (" Not counted as a valid adjustment." if item.is_adjustment else
                                   " Included in totals - please verify."), rid, cat))
        else:
            seen_signatures[sig] = rid

        if item.is_adjustment and not item.exclusion_reason:
            if status and status not in EVIDENCE_STATUSES:
                item.exclusion_reason = f"Unknown evidence_status '{status}'"
                issues.append(Issue("ERROR", "BAD_EVIDENCE_STATUS",
                                    f"Row {idx}: evidence_status '{status}' is invalid "
                                    f"(use {', '.join(EVIDENCE_STATUSES)}). Not counted.", rid, cat))
            elif not ref:
                item.exclusion_reason = "No evidence reference"
                issues.append(Issue("WARNING", "MISSING_EVIDENCE",
                                    f"Row {idx}: adjustment '{item.description or rid}' "
                                    f"({fmt_inr(item.total)}) has no evidence reference. Not counted "
                                    "as a valid reconciling adjustment.", rid, cat))
            elif status != "VERIFIED":
                item.exclusion_reason = f"Evidence status: {status or 'BLANK'}"
                issues.append(Issue("WARNING", "EVIDENCE_NOT_VERIFIED",
                                    f"Row {idx}: adjustment '{item.description or rid}' "
                                    f"({fmt_inr(item.total)}) - evidence status is "
                                    f"{status or 'blank'}. Not counted until verified.", rid, cat))
            else:
                item.is_valid_adjustment = True
        result.items.append(item)

    # ---- per-category computation ----
    for cat in CATEGORIES:
        cat_items = [it for it in result.items if it.category == cat]
        if not cat_items:
            continue
        sums = {t: _empty_heads() for t in REPORTED_TYPES[cat]}
        present = set()
        for it in cat_items:
            if not it.is_adjustment:
                present.add(it.line_type)
                for h in HEADS:
                    sums[it.line_type][h] += it.amounts[h]

        if cat == "OUTWARD":
            src_a, src_b = "GSTR1", "GSTR3B"
        else:
            src_a = "GSTR3B_ITC"
            if "GSTR2B" in present and "GSTR2A" in present:
                src_b = "GSTR2B" if (fy_start or 0) >= 2022 else "GSTR2A"
                issues.append(Issue("WARNING", "BOTH_2A_2B",
                                    f"Both GSTR-2A and GSTR-2B rows supplied; {src_b} used for "
                                    f"FY {fy_label(fy_start)}. The other is ignored in the comparison.",
                                    category=cat))
            elif "GSTR2A" in present:
                src_b = "GSTR2A"
            else:
                src_b = "GSTR2B"
            if fy_start is not None:
                if src_b == "GSTR2A" and fy_start >= 2022:
                    issues.append(Issue("WARNING", "REGIME_2A",
                                        "For this FY, ITC is restricted to GSTR-2B (s.16(2)(aa) / "
                                        "rule 36(4)). Comparison with GSTR-2A may not be appropriate.",
                                        category=cat))
                if src_b == "GSTR2B" and fy_start <= 2019:
                    issues.append(Issue("WARNING", "REGIME_2B",
                                        "GSTR-2B was introduced from August 2020. For this FY, "
                                        "comparison is ordinarily with GSTR-2A.", category=cat))

        missing_src = [s for s in (src_a, src_b) if s not in present]
        if missing_src:
            issues.append(Issue("ERROR", "MISSING_REPORTED_FIGURE",
                                f"{CATEGORY_LABELS[cat]}: reported figure row(s) missing for "
                                f"{', '.join(missing_src)}. Category not reconciled.", category=cat))
            continue

        a, b = sums[src_a], sums[src_b]
        signed = {h: a[h] - b[h] for h in HEADS}
        net = sum(signed.values(), ZERO)
        note = ""
        if net > 0:
            gross = net
            pos = [h.upper() for h in HEADS if signed[h] > 0]
            neg = [h.upper() for h in HEADS if signed[h] < 0]
            if pos and neg:
                issues.append(Issue("WARNING", "HEAD_MISMATCH",
                                    f"{CATEGORY_LABELS[cat]}: head-wise differences have opposite signs "
                                    f"(excess in {', '.join(pos)}, shortfall in {', '.join(neg)}). Possible "
                                    "wrong-head reporting (IGST vs CGST/SGST) - examine separately.",
                                    category=cat))
        else:
            gross = ZERO
            note = ("No adverse discrepancy: " + (
                "GSTR-3B liability is equal to or higher than GSTR-1." if cat == "OUTWARD" else
                "ITC claimed in GSTR-3B is equal to or lower than the auto-drafted statement."))
            issues.append(Issue("INFO", "NO_ADVERSE_DIFF", f"{CATEGORY_LABELS[cat]}: {note}", category=cat))

        valid_by_head = _empty_heads()
        unsupported = ZERO
        for it in cat_items:
            if it.is_adjustment:
                if it.is_valid_adjustment:
                    for h in HEADS:
                        valid_by_head[h] += it.amounts[h]
                elif not it.exclusion_reason.startswith("Negative"):
                    unsupported += it.total
        valid = sum(valid_by_head.values(), ZERO)
        unresolved = gross - valid
        unresolved_by_head = {h: (signed[h] if gross > 0 else ZERO) - valid_by_head[h] for h in HEADS}

        if valid > gross:
            issues.append(Issue("WARNING", "EXCESS_ADJUSTMENT",
                                f"{CATEGORY_LABELS[cat]}: verified adjustments ({fmt_inr(valid)}) exceed the "
                                f"gross discrepancy ({fmt_inr(gross)}). Adjustments appear excessive or "
                                "inconsistent - review required.", category=cat))
        for h in HEADS:
            if gross > 0 and valid_by_head[h] > 0 and valid_by_head[h] > max(signed[h], ZERO):
                issues.append(Issue("WARNING", "HEAD_EXCESS_ADJUSTMENT",
                                    f"{CATEGORY_LABELS[cat]}: verified {h.upper()} adjustments "
                                    f"({fmt_inr(valid_by_head[h])}) exceed the {h.upper()} difference "
                                    f"({fmt_inr(max(signed[h], ZERO))}).", category=cat))
        if unresolved > 0:
            issues.append(Issue("WARNING", "UNRESOLVED",
                                f"{CATEGORY_LABELS[cat]}: unresolved discrepancy of {fmt_inr(unresolved)} "
                                "requires professional examination (not automatically a tax liability).",
                                category=cat))

        result.categories[cat] = CategoryResult(
            category=cat, label=CATEGORY_LABELS[cat], source_a=src_a, source_b=src_b,
            reported_a=a, reported_b=b, signed_difference=signed, gross_discrepancy=gross,
            valid_adjustments=valid, valid_adjustments_by_head=valid_by_head,
            unsupported_adjustments=unsupported, unresolved=unresolved,
            unresolved_by_head=unresolved_by_head, reconciled_pct=pct(valid, gross), note=note)

    cats = result.categories.values()
    result.total_gross = sum((c.gross_discrepancy for c in cats), ZERO)
    result.total_valid_adjustments = sum((c.valid_adjustments for c in cats), ZERO)
    result.total_unsupported_adjustments = sum((c.unsupported_adjustments for c in cats), ZERO)
    result.total_unresolved = sum((c.unresolved for c in cats), ZERO)
    result.reconciled_pct = pct(result.total_valid_adjustments, result.total_gross)
    result.unresolved_pct = pct(result.total_unresolved, result.total_gross)
    return result


def reconcile_source(source, financial_year: str | None = None) -> ReconciliationResult:
    try:
        rows = read_rows(source)
    except Exception as e:  # malformed file
        r = ReconciliationResult(financial_year=financial_year or "", fy_start=parse_fy(financial_year))
        r.issues.append(Issue("ERROR", "UNREADABLE_FILE", f"Could not read the input file: {e}"))
        return r
    return reconcile(rows, financial_year)


def result_to_facts(result: ReconciliationResult) -> dict:
    """Compact, JSON-safe representation for AI prompts and reports."""
    facts = {"financial_year": result.financial_year, "categories": {}}
    for cat, c in result.categories.items():
        facts["categories"][cat] = {
            "label": c.label,
            "comparison": f"{c.source_a} vs {c.source_b}",
            "gross_discrepancy": fmt_inr(c.gross_discrepancy),
            "valid_adjustments": fmt_inr(c.valid_adjustments),
            "unresolved": fmt_inr(c.unresolved),
            "unsupported_adjustments_not_counted": fmt_inr(c.unsupported_adjustments),
            "reconciled_pct": None if c.reconciled_pct is None else f"{c.reconciled_pct}%",
            "note": c.note,
            "adjustments": [
                {"id": it.record_id, "type": it.line_type, "description": it.description,
                 "amount": fmt_inr(it.total), "evidence_ref": it.evidence_ref or "NONE",
                 "counted": it.is_valid_adjustment, "reason_not_counted": it.exclusion_reason}
                for it in result.items if it.category == cat and it.is_adjustment
            ],
        }
    facts["totals"] = {
        "gross_discrepancy": fmt_inr(result.total_gross),
        "valid_adjustments": fmt_inr(result.total_valid_adjustments),
        "unresolved": fmt_inr(result.total_unresolved),
        "reconciled_pct": None if result.reconciled_pct is None else f"{result.reconciled_pct}%",
        "unresolved_pct": None if result.unresolved_pct is None else f"{result.unresolved_pct}%",
    }
    return facts


def known_amounts(result: ReconciliationResult, extra=()) -> set:
    """All amounts the engine produced (used to verify AI drafts)."""
    vals = set()
    for c in result.categories.values():
        for v in (c.gross_discrepancy, c.valid_adjustments, c.unresolved, c.unsupported_adjustments):
            vals.add(Decimal(v).quantize(TWO_PLACES))
        for d in (c.reported_a, c.reported_b, c.signed_difference,
                  c.valid_adjustments_by_head, c.unresolved_by_head):
            for v in d.values():
                vals.add(abs(Decimal(v)).quantize(TWO_PLACES))
            vals.add(abs(sum(d.values(), ZERO)).quantize(TWO_PLACES))
    for it in result.items:
        vals.add(it.total.quantize(TWO_PLACES))
        for v in it.amounts.values():
            vals.add(v.quantize(TWO_PLACES))
    for v in (result.total_gross, result.total_valid_adjustments, result.total_unresolved,
              result.total_unsupported_adjustments):
        vals.add(Decimal(v).quantize(TWO_PLACES))
    for e in extra:
        try:
            vals.add(parse_money(e))
        except (ValueError, InvalidOperation):
            pass
    vals.discard(ZERO)
    return vals


_AMOUNT_IN_TEXT = re.compile(r"(?:₹|Rs\.?|INR)\s*([0-9][0-9,]*(?:\.\d{1,2})?)", re.IGNORECASE)


def verify_draft_amounts(draft: str, allowed: set) -> list[str]:
    """Return list of rupee amounts in the draft that do not match any figure
    from the reconciliation engine or verified notice data."""
    problems = []
    for m in _AMOUNT_IN_TEXT.finditer(draft or ""):
        try:
            v = parse_money(m.group(1))
        except ValueError:
            continue
        if v != ZERO and v not in allowed:
            problems.append(m.group(0).strip())
    return sorted(set(problems))


RISKY_PHRASES = (
    "we admit", "admit the liability", "accept the liability", "we accept the demand",
    "guarantee", "assured outcome", "will certainly be dropped", "fully explained",
    "no discrepancy remains",
)


def verify_draft_text(draft: str, result: ReconciliationResult | None) -> list[str]:
    """Deterministic checks applied to every draft (AI or template)."""
    findings = []
    low = (draft or "").lower()
    for p in RISKY_PHRASES:
        for m in re.finditer(re.escape(p), low):
            before = low[max(0, m.start() - 25):m.start()]
            # "have not been fully explained" is an honest statement, not a risky claim
            if re.search(r"\b(not|n't|never|yet to be)\b[\w\s]{0,15}$", before):
                continue
            findings.append(f"Contains potentially inappropriate phrase: '{p}' - review wording.")
            break
    if result is not None and result.total_unresolved > 0 and "unresolved" not in low:
        findings.append("Draft does not mention the unresolved discrepancy of "
                        f"{fmt_inr(result.total_unresolved)}.")
    if "draft for professional review" not in low:
        findings.append("Mandatory draft disclaimer is missing.")
    if result is not None:
        bad = verify_draft_amounts(draft, known_amounts(result))
        if bad:
            findings.append("Amounts not traceable to the reconciliation engine: " + ", ".join(bad))
    return findings
