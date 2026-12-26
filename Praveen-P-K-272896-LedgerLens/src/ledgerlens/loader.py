"""Reading and normalising ledger data.

The loader accepts a CSV or Excel export of a ledger or day book. Column names
differ between a Tally export, a Zoho export and a hand-made working file, so the
loader maps a range of common headings onto a single internal schema before any
rule is applied.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

INTERNAL_COLUMNS = [
    "date",
    "voucher_no",
    "voucher_type",
    "ledger",
    "party",
    "debit",
    "credit",
    "narration",
    "mode",
]

# Each internal column, and the headings seen in the wild that map onto it.
COLUMN_ALIASES: dict[str, list[str]] = {
    "date": ["date", "voucher date", "vch date", "dt", "transaction date"],
    "voucher_no": ["voucher_no", "voucher no", "vch no", "voucher number", "vno"],
    "voucher_type": ["voucher_type", "voucher type", "vch type", "type"],
    "ledger": ["ledger", "ledger name", "account", "account head", "group"],
    "party": ["party", "party name", "particulars", "party ledger", "name"],
    "debit": ["debit", "dr", "debit amount", "dr amount"],
    "credit": ["credit", "cr", "credit amount", "cr amount"],
    "narration": ["narration", "remarks", "description", "note"],
    "mode": ["mode", "payment mode", "instrument", "method"],
}


def _normalise(name: str) -> str:
    return " ".join(str(name).strip().lower().replace("_", " ").split())


def _parse_dates(values: pd.Series) -> pd.Series:
    """Parse a date column that may be ISO or Indian day-first, or a mix of both.

    An ISO date such as 2025-04-13 is misread when day-first parsing is forced, so
    the column is read as ISO first and only the rows that fail are retried in the
    day-first form that a Tally or Excel export normally carries.
    """
    parsed = pd.to_datetime(values, errors="coerce", format="ISO8601")
    unresolved = parsed.isna() & values.notna()
    if unresolved.any():
        retry = pd.to_datetime(values[unresolved], errors="coerce", dayfirst=True)
        parsed = parsed.where(~unresolved, retry)
    return parsed


def _resolve_columns(frame: pd.DataFrame) -> dict[str, str]:
    """Return a mapping of {source column: internal column}."""
    lookup = {_normalise(col): col for col in frame.columns}
    resolved: dict[str, str] = {}
    for internal, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in lookup:
                resolved[lookup[alias]] = internal
                break
    return resolved


def load_ledger(path: str | Path) -> pd.DataFrame:
    """Load a ledger file and return it in the internal schema.

    A single `amount` column, positive for debit and negative for credit, is
    accepted as an alternative to separate debit and credit columns.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Ledger file not found: {path}")

    if path.suffix.lower() in {".xlsx", ".xls", ".xlsm"}:
        frame = pd.read_excel(path)
    else:
        frame = pd.read_csv(path)

    frame = frame.rename(columns=_resolve_columns(frame))

    if "debit" not in frame.columns and "credit" not in frame.columns:
        amount_col = next(
            (c for c in frame.columns if _normalise(c) in {"amount", "value", "net"}), None
        )
        if amount_col is None:
            raise ValueError(
                "No debit/credit or amount column found. Expected one of: "
                "debit, credit, amount."
            )
        amounts = pd.to_numeric(frame[amount_col], errors="coerce").fillna(0)
        frame["debit"] = amounts.clip(lower=0)
        frame["credit"] = (-amounts).clip(lower=0)

    for column in INTERNAL_COLUMNS:
        if column not in frame.columns:
            frame[column] = "" if column not in {"debit", "credit"} else 0

    frame = frame[INTERNAL_COLUMNS].copy()

    frame["date"] = _parse_dates(frame["date"])
    frame["debit"] = pd.to_numeric(frame["debit"], errors="coerce").fillna(0.0)
    frame["credit"] = pd.to_numeric(frame["credit"], errors="coerce").fillna(0.0)
    for column in ["voucher_no", "voucher_type", "ledger", "party", "narration", "mode"]:
        frame[column] = frame[column].fillna("").astype(str).str.strip()

    frame = frame.dropna(subset=["date"]).reset_index(drop=True)
    frame["amount"] = frame["debit"] - frame["credit"]
    frame["abs_amount"] = frame["amount"].abs()
    frame["row_id"] = frame.index + 1

    if frame.empty:
        raise ValueError("The ledger file contains no usable rows.")

    return frame


def load_trial_balance(path: str | Path) -> pd.DataFrame:
    """Load a two-column or three-column trial balance."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Trial balance file not found: {path}")

    frame = pd.read_excel(path) if path.suffix.lower().startswith(".xls") else pd.read_csv(path)
    frame = frame.rename(columns=_resolve_columns(frame))

    if "ledger" not in frame.columns:
        frame = frame.rename(columns={frame.columns[0]: "ledger"})
    for column in ("debit", "credit"):
        if column not in frame.columns:
            frame[column] = 0
        frame[column] = pd.to_numeric(frame[column], errors="coerce").fillna(0.0)

    frame["ledger"] = frame["ledger"].astype(str).str.strip()
    return frame[["ledger", "debit", "credit"]]


def financial_year(frame: pd.DataFrame) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Infer the Indian financial year that the ledger sits in."""
    first = frame["date"].min()
    start_year = first.year if first.month >= 4 else first.year - 1
    return (
        pd.Timestamp(year=start_year, month=4, day=1),
        pd.Timestamp(year=start_year + 1, month=3, day=31),
    )
