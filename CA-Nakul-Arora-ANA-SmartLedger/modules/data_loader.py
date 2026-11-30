"""Reading uploaded ledgers and suggesting / applying a column mapping."""
from __future__ import annotations

import io
import re

import pandas as pd

from .config import CANONICAL_COLUMNS, COLUMN_SYNONYMS

SUPPORTED_EXTENSIONS = (".csv", ".xlsx", ".xls")


class LedgerLoadError(Exception):
    """Raised when an uploaded file cannot be read as a table."""


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9()]+", " ", str(text).lower()).strip()


def read_ledger_file(file_bytes: bytes, file_name: str) -> pd.DataFrame:
    """Read CSV/XLSX bytes into a DataFrame (all values as read; no type coercion yet)."""
    name = (file_name or "").lower()
    if not name.endswith(SUPPORTED_EXTENSIONS):
        raise LedgerLoadError("Unsupported file type. Please upload a .csv or .xlsx file.")
    if not file_bytes:
        raise LedgerLoadError("The uploaded file is empty.")
    try:
        if name.endswith(".csv"):
            try:
                df = pd.read_csv(io.BytesIO(file_bytes), dtype=str, keep_default_na=False)
            except UnicodeDecodeError:
                df = pd.read_csv(io.BytesIO(file_bytes), dtype=str, keep_default_na=False, encoding="latin-1")
        else:
            df = pd.read_excel(io.BytesIO(file_bytes), dtype=object, engine="openpyxl")
    except pd.errors.EmptyDataError as exc:
        raise LedgerLoadError("The uploaded file contains no data.") from exc
    except Exception as exc:  # noqa: BLE001 - surface a friendly message
        raise LedgerLoadError(f"Could not read the file: {exc}") from exc

    df = df.dropna(how="all")
    df.columns = [str(c).strip() for c in df.columns]
    if df.empty or len(df.columns) == 0:
        raise LedgerLoadError("The uploaded file contains no data rows.")
    return df.reset_index(drop=True)


def suggest_mapping(columns: list[str]) -> dict[str, str | None]:
    """Suggest a source column for each canonical field using synonyms (exact, then partial match)."""
    normalised = {c: _norm(c) for c in columns}
    mapping: dict[str, str | None] = {}
    used: set[str] = set()
    for key in CANONICAL_COLUMNS:
        synonyms = COLUMN_SYNONYMS[key]
        match = next((c for s in synonyms for c, n in normalised.items() if n == s and c not in used), None)
        if match is None:
            match = next(
                (c for s in synonyms if len(s) > 3 for c, n in normalised.items() if s in n and c not in used),
                None,
            )
        mapping[key] = match
        if match:
            used.add(match)
    return mapping


def apply_mapping(raw: pd.DataFrame, mapping: dict[str, str | None]) -> pd.DataFrame:
    """Return a DataFrame with canonical column names. Unmapped optional fields become blank columns."""
    out = pd.DataFrame(index=raw.index)
    for key in CANONICAL_COLUMNS:
        src = mapping.get(key)
        out[key] = raw[src] if src and src in raw.columns else None
    out.insert(0, "source_row", raw.index + 2)  # spreadsheet row number (header is row 1)
    return out
