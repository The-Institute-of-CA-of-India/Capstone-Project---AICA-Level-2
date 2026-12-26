"""Reading and normalising ledger data.

The loader accepts a CSV or Excel export of a ledger or day book. Column names
differ between a Tally export, a Zoho export and a hand-made working file, so the
loader maps a range of common headings onto a single internal schema before any
rule is applied.
"""

from __future__ import annotations

import csv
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


ALL_ALIASES = {alias for aliases in COLUMN_ALIASES.values() for alias in aliases}


def _read_raw(path: Path, header: int | None) -> pd.DataFrame:
    """Read the file using the given row as the column headings."""
    if path.suffix.lower() in {".xlsx", ".xls", ".xlsm"}:
        return pd.read_excel(path, header=header)
    # skip_blank_lines stays off so that the row numbering matches the probe's:
    # a blank spacer row above the table would otherwise shift the header by one.
    return pd.read_csv(
        path,
        header=header,
        engine="python",
        encoding_errors="replace",
        skip_blank_lines=False,
    )


def _probe_rows(path: Path, search_rows: int = 25) -> list[list]:
    """Return the first rows as plain lists, tolerating ragged lines.

    The rows above a Tally table hold one or two cells each while the table holds
    eight or nine, which a dataframe reader refuses outright, so the probe is done
    row by row instead.
    """
    if path.suffix.lower() in {".xlsx", ".xls", ".xlsm"}:
        frame = pd.read_excel(path, header=None, nrows=search_rows)
        return [list(row) for row in frame.itertuples(index=False)]

    rows: list[list] = []
    with path.open("r", newline="", encoding="utf-8-sig", errors="replace") as handle:
        for position, row in enumerate(csv.reader(handle)):
            if position >= search_rows:
                break
            rows.append(row)
    return rows


def _find_header_row(path: Path) -> int:
    """Find the row that actually carries the column headings.

    A Tally or Zoho export usually opens with the company name, the report title
    and the period before the table starts, and an Excel working paper often has a
    title row or two. Reading such a file with the first row as the header gives
    columns called "Unnamed: 3", so the real heading row is located first: the row
    within the first few that matches the most known headings.
    """
    try:
        probe = _probe_rows(path)
    except Exception:
        return 0

    best_row, best_score = 0, 0
    for position, cells in enumerate(probe):
        normalised = [
            _normalise(cell) for cell in cells if cell is not None and pd.notna(cell)
        ]
        score = sum(1 for cell in normalised if cell in ALL_ALIASES)
        if score > best_score:
            best_row, best_score = position, score

    # Two recognised headings in one row is enough to call it the header.
    return best_row if best_score >= 2 else 0


def load_ledger(path: str | Path) -> pd.DataFrame:
    """Load a ledger file and return it in the internal schema.

    A single `amount` column, positive for debit and negative for credit, is
    accepted as an alternative to separate debit and credit columns. Title rows
    above the table are skipped, and blank spacer rows are dropped.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Ledger file not found: {path}")

    header_row = _find_header_row(path)
    frame = _read_raw(path, header=header_row)
    if header_row:
        print(f"  (skipped {header_row} title row(s) above the table)")

    # Drop fully blank rows and any unnamed spacer columns the export carried.
    frame = frame.dropna(how="all")
    frame = frame.loc[:, ~frame.columns.astype(str).str.match(r"^Unnamed: \d+$")]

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
