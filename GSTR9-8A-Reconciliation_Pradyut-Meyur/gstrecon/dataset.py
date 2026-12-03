"""Loading a Tally Purchase Register ('T') or a GSTR-8A / Table 8A download ('G') into records.

Mirrors the proven browser tool: the portal file is read from its "B2B" sheet; otherwise the
sheet with the best header score is used; header row and column mapping are detected
automatically and can be changed by the user.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import classic as C
from .xlio import read_workbook, safe_extract_zip

PORTAL_INVOICE_SHEET = re.compile(r"^b2b$", re.I)
SIDE_NAME = {"T": "Tally Purchase Register", "G": "GSTR-8A / Table 8A", "J": "Tally Journal Register",
             "D": "Tally Debit Note Register", "C": "Tally Credit Note Register"}


def _data_rows_below(aoa, idx):
    return sum(1 for r in aoa[idx + 1:] if any(v != "" and v is not None for v in (r or [])))


def inspect(data: bytes, filename: str) -> list[dict]:
    sheets = []
    for name, aoa in read_workbook(data, filename):
        det = C.detect_header_row(aoa)
        sheets.append({"name": name, "aoa": aoa, "det": det, "dataRows": _data_rows_below(aoa, det["index"])})
    return sheets


def choose_sheet(sheets: list[dict], src: str) -> tuple[dict, bool]:
    if src == "G":
        for s in sheets:
            if PORTAL_INVOICE_SHEET.match(s["name"].strip()) and s["det"]["fields"] >= 4:
                return s, True
    best = sheets[0]
    for s in sheets:
        if s["det"]["fields"] > best["det"]["fields"] or \
                (s["det"]["fields"] == best["det"]["fields"] and s["det"]["score"] > best["det"]["score"]):
            best = s
    return best, False


def new_file(data: bytes, filename: str, src: str) -> dict:
    sheets = inspect(data, filename)
    if not sheets:
        raise ValueError(f"{filename} contains no worksheets")
    best, portal = choose_sheet(sheets, src)
    f = {"name": filename, "src": src, "sheets": sheets, "portal": portal, "sheet": best["name"],
         "hdrIdx": best["det"]["index"], "map": None}
    return f


def sheet_aoa(f: dict) -> list[list]:
    return next(s["aoa"] for s in f["sheets"] if s["name"] == f["sheet"])


def apply_mapping(f: dict, keep_map: bool = False, abs_amounts: bool = False, id_prefix: str = "") -> dict:
    aoa = sheet_aoa(f)
    f["labels"] = C.build_headers(aoa, f["hdrIdx"])
    if not keep_map or not f.get("map"):
        f["map"] = C.auto_map(f["labels"], aoa, f["hdrIdx"])
    parsed = C.parse_records(aoa, f["hdrIdx"], f["map"], f["src"],
                             {"absAmounts": abs_amounts, "labels": f["labels"], "idPrefix": id_prefix,
                              "file": f["name"]})
    f["records"], f["excluded"] = parsed["records"], parsed["excluded"]
    return f


def set_sheet(f: dict, sheet: str) -> None:
    f["sheet"] = sheet
    f["hdrIdx"] = next(s["det"]["index"] for s in f["sheets"] if s["name"] == sheet)
    f["map"] = None


def column_total(f: dict, c: int, abs_amounts: bool = False) -> int:
    aoa = sheet_aoa(f)
    return sum(C.parse_amount(C._cell(r or [], c), abs_amounts)["v"] for r in aoa[f["hdrIdx"] + 1:])


def side_records(files: list[dict]) -> list[dict]:
    out = []
    for f in files:
        out.extend(f.get("records", []))
    return out


def issue_summary(records: list[dict], excluded: list[dict]) -> dict:
    counts: dict = {}
    for r in records:
        for i in r["issues"]:
            counts[i["code"]] = counts.get(i["code"], 0) + 1
    S = C.full_settings({})
    tmp = [dict(r) for r in records]
    C.prepare_keys(tmp, S)
    dups = C.mark_duplicates(tmp)
    counts["DUPLICATE"] = sum(d["count"] for d in dups)
    counts["EXCLUDED"] = sum(1 for x in excluded if not x["reason"].startswith("Journal entry"))
    counts["JOURNAL_LEFT_OUT"] = sum(1 for x in excluded if x["reason"].startswith("Journal entry"))
    return counts


def issue_rows(records: list[dict], excluded: list[dict]) -> list[dict]:
    rows = []
    for r in records:
        for i in r["issues"]:
            rows.append({"File": r.get("file", ""), "Row": r["row"], "GSTIN": r["gstin"], "Invoice No": r["inv"],
                         "Issue": C.ISSUE_TEXT.get(i["code"], i["code"]), "Detail": i.get("detail", "")})
    for x in excluded:
        rows.append({"File": "", "Row": x["row"], "GSTIN": "", "Invoice No": "", "Issue": "Excluded: " + x["reason"],
                     "Detail": x["text"]})
    return rows


# ---- Tally Journal Register (purchases / expenses booked as Journal vouchers) ------------------------------
_CR = re.compile(r"(?i)\bcr\.?\s*$")


def _is_credit(v) -> bool:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v < 0
    s = C.js_str(v).strip()
    return bool(s) and (s.startswith("-") or (s.startswith("(") and s.endswith(")")) or bool(_CR.search(s)))


def journal_column_check(f: dict) -> list[dict]:
    """Classify the auto-detected 'taxable' ledger columns of a ledger-wise Journal Register.

    In a journal every ledger of the entry is a column, so the party / creditor ledger (credit side) shows up
    as an amount column too and must not be counted as taxable value. A column is a PARTY column when
      * most of its amounts are credits (negative, (..) or 'Cr'), or
      * on entries that carry GST, its amount equals the other ledgers + GST - TDS (it balances the entry).
    Columns that cannot be decided either way are reported as 'unclear' for the user to check.
    """
    m = f["map"]
    cols = C.cols_of(m.get("taxable", -1))
    aoa = sheet_aoa(f)
    rows = [r or [] for r in aoa[f["hdrIdx"] + 1:]]
    tax_cols = [c for k in ("igst", "cgst", "sgst") for c in C.cols_of(m.get(k, -1))]
    ded_cols = [c for k in ("tds", "roundoff") for c in C.cols_of(m.get(k, -1))]
    amt = lambda row, c: abs(C.parse_amount(C._cell(row, c))["v"])
    out = []
    for c in cols:
        vals = [C._cell(r, c) for r in rows if amt(r, c)]
        credits = sum(1 for v in vals if _is_credit(v))
        taxed = bal = untaxed_bal = untaxed = 0
        for r in rows:
            v = amt(r, c)
            if not v:
                continue
            others = sum(amt(r, o) for o in cols if o != c)
            tax = sum(amt(r, t) for t in tax_cols)
            ded = sum(amt(r, t) for t in ded_cols)
            balances = others > 0 and (abs(v - (others + tax - ded)) <= 100 or abs(v - (others + tax)) <= 100)
            if tax:
                taxed += 1
                bal += balances
            else:
                untaxed += 1
                untaxed_bal += balances
        if vals and credits / len(vals) >= 0.6:
            kind, why = "party", f"{credits} of {len(vals)} amounts are credits"
        elif taxed and bal / taxed >= 0.6:
            kind, why = "party", f"balances the entry (= other ledgers + GST − TDS) in {bal} of {taxed} GST entries"
        elif taxed:
            kind, why = "taxable", "expense / purchase ledger"
        elif untaxed and untaxed_bal / untaxed >= 0.6:
            kind, why = "unclear", "no GST entries – could be the party or the expense; please check"
        else:
            kind, why = "taxable", "expense / purchase ledger"
        out.append({"col": c, "label": f["labels"][c] if c < len(f["labels"]) else "", "kind": kind, "why": why,
                    "total": sum(C.parse_amount(C._cell(r, c))["v"] for r in rows)})
    # an 'unclear' column is resolved when every entry it appears in already has a party column
    party = [x["col"] for x in out if x["kind"] == "party"]
    for x in out:
        if x["kind"] == "unclear":
            used = [r for r in rows if amt(r, x["col"])]
            if used and all(any(amt(r, pc) for pc in party) for r in used):
                x["kind"], x["why"] = "taxable", "expense ledger (the party of these entries is another column)"
    return out


def journal_fix_map(f: dict) -> list[dict]:
    """Remove party / creditor columns from the auto-detected taxable value of a journal register."""
    # in a journal the supplier's bill date is the reference date, not the voucher date
    for c, lab in enumerate(f["labels"]):
        if re.search(r"(?i)\bref(erence)?\.?\s*date|supplier.*date|bill\s*date|invoice\s*date", lab or ""):
            if f["map"].get("date") != c:
                f["map"]["date"] = c
            break
    check = journal_column_check(f)
    party = {x["col"] for x in check if x["kind"] == "party"}
    if party:
        keep = [c for c in C.cols_of(f["map"].get("taxable", -1)) if c not in party]
        f["map"]["taxable"] = keep if len(keep) > 1 else (keep[0] if keep else -1)
    f["journalCheck"] = check
    return check


def journal_filter(f: dict, include_all: bool = False) -> None:
    """Keep journal entries that look like purchases (GSTIN or GST present); list the others as excluded."""
    keep = []
    for r in f["records"]:
        r["journal"] = True
        if include_all or r["gstin"] or (r["igst"] + r["cgst"] + r["sgst"]) != 0:
            keep.append(r)
        else:
            f["excluded"].append({"src": "T", "row": r["row"], "reason": "Journal entry without GSTIN and without "
                                  "GST – not a purchase, left out", "text": f"{r['name']} {r['inv']}".strip()})
    f["journalDropped"] = len(f["records"]) - len(keep)
    f["records"] = keep


def find_8a_files(paths: list[Path]) -> list[tuple[Path, int]]:
    """Rank extracted files by number of GSTR-8A invoice records."""
    ranked = []
    for p in paths:
        if p.suffix.lower() not in (".xlsx", ".xls", ".xlsm", ".csv"):
            continue
        try:
            f = apply_mapping(new_file(p.read_bytes(), p.name, "G"))
            n = len(f["records"]) if f["map"].get("invoice", -1) != -1 else 0
        except Exception:
            n = 0
        ranked.append((p, n))
    return sorted(ranked, key=lambda t: t[1], reverse=True)


__all__ = ["new_file", "apply_mapping", "set_sheet", "column_total", "side_records", "issue_summary",
           "issue_rows", "find_8a_files", "safe_extract_zip", "inspect", "choose_sheet", "SIDE_NAME"]
