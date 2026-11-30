"""Stage 2 - data validation and cleaning of the mapped ledger."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from .config import CANONICAL_COLUMNS


@dataclass
class ValidationResult:
    is_valid: bool
    clean_df: pd.DataFrame | None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    info: dict = field(default_factory=dict)
    available_fields: set[str] = field(default_factory=set)


_AMOUNT_JUNK = re.compile(r"[,\s₹]|INR|Rs\.?|Dr|Cr", re.IGNORECASE)


def parse_amount(value) -> float | None:
    """Parse an amount string. Blank -> 0.0; '(1,000)' -> -1000; unparseable -> None."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return 0.0 if pd.isna(value) else float(value)
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "-"}:
        return 0.0
    negative = text.startswith("(") and text.endswith(")")
    text = _AMOUNT_JUNK.sub("", text.strip("()"))
    try:
        number = float(text)
    except ValueError:
        return None
    return -number if negative else number


def _blank(series: pd.Series) -> pd.Series:
    return series.isna() | series.astype(str).str.strip().isin(["", "nan", "None", "NaT"])


def validate_ledger(mapped: pd.DataFrame, mapping: dict[str, str | None]) -> ValidationResult:
    """Validate a ledger already renamed to canonical columns (see data_loader.apply_mapping)."""
    errors: list[str] = []
    warnings: list[str] = []

    missing_required = [CANONICAL_COLUMNS[k][0] for k, (_, req) in CANONICAL_COLUMNS.items()
                        if req and not mapping.get(k)]
    if missing_required:
        errors.append("Required column(s) not mapped: " + ", ".join(missing_required) + ".")
    sources = [v for v in mapping.values() if v]
    if len(sources) != len(set(sources)):
        errors.append("The same source column is mapped to more than one field.")
    if mapped is None or mapped.empty:
        errors.append("The ledger contains no rows.")
    if errors:
        return ValidationResult(False, None, errors, warnings)

    available = {k for k, v in mapping.items() if v}
    for key in ("voucher_no", "party", "narration"):
        if key not in available:
            warnings.append(f"'{CANONICAL_COLUMNS[key][0]}' is not mapped - related checks will be skipped.")

    df = mapped.copy()
    total_rows = len(df)

    # Dates
    raw_dates = df["date"]
    parsed = pd.to_datetime(raw_dates, errors="coerce", dayfirst=True, format="mixed")
    bad_dates = parsed.isna()
    df["date"] = parsed.dt.normalize()

    # Amounts
    bad_amount_rows = pd.Series(False, index=df.index)
    for col in ("debit", "credit"):
        values = df[col].map(parse_amount)
        bad_amount_rows |= values.isna()
        df[col] = values.fillna(0.0).astype(float).round(2)

    # Text fields
    for col in ("voucher_no", "ledger", "party", "narration"):
        df[col] = df[col].where(~_blank(df[col]), "").astype(str).str.strip()

    blank_ledger = df["ledger"] == ""
    excluded = bad_dates | blank_ledger
    if bad_dates.any():
        warnings.append(f"{int(bad_dates.sum())} row(s) with missing/unreadable dates were excluded "
                        f"(spreadsheet rows: {_rows(df, bad_dates)}).")
    if blank_ledger.any():
        warnings.append(f"{int((blank_ledger & ~bad_dates).sum())} row(s) without a ledger name were excluded.")
    if bad_amount_rows.any():
        warnings.append(f"{int(bad_amount_rows.sum())} amount value(s) could not be read and were treated as zero "
                        f"(rows: {_rows(df, bad_amount_rows)}).")

    df = df[~excluded].copy()
    zero_rows = (df["debit"] == 0) & (df["credit"] == 0)
    if zero_rows.any():
        warnings.append(f"{int(zero_rows.sum())} row(s) have zero debit and credit; retained but not valued.")

    if df.empty:
        errors.append("No valid transactions remain after validation. Check the date and ledger columns.")
        return ValidationResult(False, None, errors, warnings, available_fields=available)
    if excluded.sum() > 0.5 * total_rows:
        errors.append("More than half of the rows failed validation - please verify the column mapping.")
        return ValidationResult(False, None, errors, warnings, available_fields=available)

    df["amount"] = df[["debit", "credit"]].abs().max(axis=1)
    df = df.reset_index(drop=True)
    df.insert(0, "row_id", range(1, len(df) + 1))

    info = {
        "rows_received": total_rows,
        "rows_valid": len(df),
        "rows_excluded": int(excluded.sum()),
        "date_min": df["date"].min().date(),
        "date_max": df["date"].max().date(),
        "total_debit": float(df["debit"].sum()),
        "total_credit": float(df["credit"].sum()),
        "ledgers": int(df["ledger"].nunique()),
        "parties": int(df.loc[df["party"] != "", "party"].nunique()),
    }
    return ValidationResult(True, df, errors, warnings, info, available)


def _rows(df: pd.DataFrame, mask: pd.Series, limit: int = 10) -> str:
    rows = df.loc[mask, "source_row"].astype(int).tolist()
    text = ", ".join(map(str, rows[:limit]))
    return text + (" ..." if len(rows) > limit else "")
