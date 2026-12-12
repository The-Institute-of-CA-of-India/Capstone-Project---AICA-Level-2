import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

DB_PATH = Path(__file__).resolve().parent / "financials.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                cin TEXT DEFAULT '',
                sector TEXT DEFAULT 'Manufacturing / Corporate',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS filings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id INTEGER NOT NULL,
                fiscal_year TEXT NOT NULL,
                basis TEXT NOT NULL CHECK(basis IN ('Consolidated', 'Standalone')),
                source_file TEXT DEFAULT '',
                original_unit TEXT DEFAULT 'INR Crores',
                uploaded_at TEXT NOT NULL,
                UNIQUE(company_id, fiscal_year, basis),
                FOREIGN KEY(company_id) REFERENCES companies(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS financial_facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filing_id INTEGER NOT NULL,
                statement TEXT NOT NULL CHECK(statement IN ('BS', 'PL', 'CF')),
                canonical_code TEXT NOT NULL,
                raw_label TEXT DEFAULT '',
                amount_cr REAL NOT NULL,
                confidence REAL DEFAULT 1.0,
                UNIQUE(filing_id, canonical_code),
                FOREIGN KEY(filing_id) REFERENCES filings(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS label_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                raw_label_clean TEXT NOT NULL,
                statement TEXT NOT NULL,
                canonical_code TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(raw_label_clean, statement)
            );
            """
        )


def upsert_company(name: str, sector: str = "Manufacturing / Corporate", cin: str = "") -> int:
    clean_name = name.strip()
    now = datetime.now().isoformat(timespec="seconds")
    with _connect() as conn:
        row = conn.execute(
            "SELECT id FROM companies WHERE LOWER(name) = LOWER(?)", (clean_name,)
        ).fetchone()
        if row:
            company_id = int(row[0])
            conn.execute(
                "UPDATE companies SET sector = ?, cin = ? WHERE id = ?",
                (sector.strip() or "Corporate", cin.strip(), company_id),
            )
            return company_id
        cur = conn.execute(
            "INSERT INTO companies (name, cin, sector, created_at) VALUES (?, ?, ?, ?)",
            (clean_name, cin.strip(), sector.strip() or "Corporate", now),
        )
        return int(cur.lastrowid)


def list_companies() -> pd.DataFrame:
    with _connect() as conn:
        return pd.read_sql_query(
            """
            SELECT c.id, c.name, c.sector, c.cin,
                   COUNT(DISTINCT f.fiscal_year) AS years_count,
                   GROUP_CONCAT(DISTINCT f.basis) AS bases
            FROM companies c
            LEFT JOIN filings f ON c.id = f.company_id
            GROUP BY c.id
            ORDER BY c.name
            """,
            conn,
        )


def delete_company(company_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM companies WHERE id = ?", (company_id,))


def delete_filing(filing_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM filings WHERE id = ?", (filing_id,))


def save_filing_and_facts(
    company_id: int,
    fiscal_year: str,
    basis: str,
    facts: List[Dict],
    source_file: str = "",
    original_unit: str = "INR Crores",
) -> int:
    now = datetime.now().isoformat(timespec="seconds")
    with _connect() as conn:
        existing = conn.execute(
            "SELECT id FROM filings WHERE company_id = ? AND fiscal_year = ? AND basis = ?",
            (company_id, fiscal_year, basis),
        ).fetchone()
        if existing:
            filing_id = int(existing[0])
            conn.execute(
                "UPDATE filings SET source_file = ?, original_unit = ?, uploaded_at = ? WHERE id = ?",
                (source_file, original_unit, now, filing_id),
            )
            conn.execute("DELETE FROM financial_facts WHERE filing_id = ?", (filing_id,))
        else:
            cur = conn.execute(
                """
                INSERT INTO filings (company_id, fiscal_year, basis, source_file, original_unit, uploaded_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (company_id, fiscal_year, basis, source_file, original_unit, now),
            )
            filing_id = int(cur.lastrowid)

        for item in facts:
            code = item.get("canonical_code", "")
            if not code or code == "UNMAPPED":
                continue
            amt = item.get("amount_cr")
            if amt is None or pd.isna(amt):
                continue
            conn.execute(
                """
                INSERT INTO financial_facts (filing_id, statement, canonical_code, raw_label, amount_cr, confidence)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(filing_id, canonical_code)
                DO UPDATE SET amount_cr = excluded.amount_cr,
                              raw_label = excluded.raw_label,
                              confidence = excluded.confidence
                """,
                (
                    filing_id,
                    item["statement"],
                    code,
                    str(item.get("raw_label", "")),
                    float(amt),
                    float(item.get("confidence", 1.0)),
                ),
            )
        return filing_id


def get_available_bases(company_id: int) -> List[str]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT basis FROM filings WHERE company_id = ? ORDER BY basis",
            (company_id,),
        ).fetchall()
    bases = [r[0] for r in rows]
    if "Consolidated" in bases:
        bases.remove("Consolidated")
        bases.insert(0, "Consolidated")
    return bases


def get_company_filings(company_id: int) -> pd.DataFrame:
    with _connect() as conn:
        return pd.read_sql_query(
            """
            SELECT id, fiscal_year, basis, original_unit, source_file, uploaded_at
            FROM filings
            WHERE company_id = ?
            ORDER BY fiscal_year DESC, basis
            """,
            conn,
            params=(company_id,),
        )


def get_company_financial_matrix(company_id: int, basis: str) -> pd.DataFrame:
    """Returns DataFrame indexed by canonical_code with columns sorted by fiscal_year."""
    with _connect() as conn:
        df = pd.read_sql_query(
            """
            SELECT f.fiscal_year, ff.canonical_code, ff.amount_cr
            FROM filings f
            JOIN financial_facts ff ON f.id = ff.filing_id
            WHERE f.company_id = ? AND f.basis = ?
            ORDER BY f.fiscal_year
            """,
            conn,
            params=(company_id, basis),
        )
    if df.empty:
        return pd.DataFrame()
    pivoted = df.pivot_table(
        index="canonical_code", columns="fiscal_year", values="amount_cr", aggfunc="first"
    )
    sorted_cols = sorted(pivoted.columns.tolist())
    return pivoted[sorted_cols]


def get_label_memory() -> Dict[Tuple[str, str], str]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT raw_label_clean, statement, canonical_code FROM label_memory"
        ).fetchall()
    return {(r[0], r[1]): r[2] for r in rows}


def save_label_memory(raw_label: str, statement: str, canonical_code: str) -> None:
    clean = " ".join(raw_label.lower().split())
    if not clean or not canonical_code or canonical_code == "UNMAPPED":
        return
    now = datetime.now().isoformat(timespec="seconds")
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO label_memory (raw_label_clean, statement, canonical_code, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(raw_label_clean, statement)
            DO UPDATE SET canonical_code = excluded.canonical_code, updated_at = excluded.updated_at
            """,
            (clean, statement, canonical_code, now),
        )
