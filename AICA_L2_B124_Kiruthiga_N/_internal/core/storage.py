"""Local SQLite persistence & JSON backup/restore for CATaxEdge client records."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date, datetime
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any, List, Optional

from core.models import (
    BusinessInput,
    CapitalAssetItem,
    CapitalGainsInput,
    DeductionsInput,
    HousePropertyItem,
    OtherSourcesInput,
    SalaryInput,
    TaxCase,
    TaxCreditsInput,
    TaxPaymentItem,
    TaxpayerProfile,
)


def get_db_path() -> Path:
    """Resolve persistent SQLite path next to app or frozen executable."""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent.parent
    data_dir = base / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "cataxedge_clients.db"


def _json_default(obj: Any) -> Any:
    if isinstance(obj, date):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _parse_date(val: Any, fallback: Optional[date] = None) -> Optional[date]:
    if val is None or val == "":
        return fallback
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val)[:10])


def serialize_case(case: TaxCase) -> str:
    """Convert a TaxCase dataclass tree into a JSON string."""
    return json.dumps(asdict(case), default=_json_default, indent=2)


def deserialize_case(raw_json: str) -> TaxCase:
    """Reconstruct a typed TaxCase dataclass tree from a JSON string."""
    data = json.loads(raw_json)

    p_raw = dict(data.get("profile", {}))
    p_raw["dob"] = _parse_date(p_raw.get("dob"), date(1990, 6, 15))
    p_raw["return_due_date"] = _parse_date(p_raw.get("return_due_date"), None)
    p_raw["expected_filing_date"] = _parse_date(p_raw.get("expected_filing_date"), None)
    profile = TaxpayerProfile(**p_raw)

    salary = SalaryInput(**data.get("salary", {}))

    properties = [HousePropertyItem(**item) for item in data.get("properties", [])]

    business = BusinessInput(**data.get("business", {}))

    cg_raw = dict(data.get("capital_gains", {}))
    assets: List[CapitalAssetItem] = []
    for a in cg_raw.get("assets", []):
        a_dict = dict(a)
        a_dict["purchase_date"] = _parse_date(a_dict.get("purchase_date"), date(2021, 5, 10))
        a_dict["sale_date"] = _parse_date(a_dict.get("sale_date"), date(2026, 9, 20))
        a_dict["improvement_date"] = _parse_date(a_dict.get("improvement_date"), None)
        assets.append(CapitalAssetItem(**a_dict))
    cg_raw["assets"] = assets
    capital_gains = CapitalGainsInput(**cg_raw)

    other_sources = OtherSourcesInput(**data.get("other_sources", {}))

    deductions = DeductionsInput(**data.get("deductions", {}))

    cr_raw = dict(data.get("credits", {}))
    payments: List[TaxPaymentItem] = []
    for pay in cr_raw.get("payments", []):
        pay_dict = dict(pay)
        pay_dict["payment_date"] = _parse_date(pay_dict.get("payment_date"), date(2026, 6, 15))
        payments.append(TaxPaymentItem(**pay_dict))
    cr_raw["payments"] = payments
    credits = TaxCreditsInput(**cr_raw)

    return TaxCase(
        profile=profile,
        salary=salary,
        properties=properties,
        business=business,
        capital_gains=capital_gains,
        other_sources=other_sources,
        deductions=deductions,
        credits=credits,
    )


def _connect(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS clients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pan TEXT NOT NULL,
            name TEXT NOT NULL,
            tax_period TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(pan, tax_period)
        )
        """
    )
    conn.commit()
    return conn


def save_client(case: TaxCase, db_path: Optional[Path] = None) -> dict:
    """Insert or update a client record keyed by (PAN, tax_period)."""
    pan = (case.profile.pan or "UNKNOWN").strip().upper()
    name = (case.profile.name or "Unnamed Taxpayer").strip()
    tax_period = case.profile.tax_period
    payload = serialize_case(case)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO clients (pan, name, tax_period, payload_json, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(pan, tax_period) DO UPDATE SET
                name = excluded.name,
                payload_json = excluded.payload_json,
                updated_at = excluded.updated_at
            """,
            (pan, name, tax_period, payload, now_str),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, pan, name, tax_period, updated_at FROM clients WHERE pan = ? AND tax_period = ?",
            (pan, tax_period),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def list_clients(db_path: Optional[Path] = None) -> List[dict]:
    """Return all saved clients sorted by most recently updated."""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT id, pan, name, tax_period, updated_at FROM clients ORDER BY updated_at DESC, id DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def load_client(client_id: int, db_path: Optional[Path] = None) -> TaxCase:
    """Load and deserialize a saved client TaxCase by database id."""
    conn = _connect(db_path)
    try:
        row = conn.execute("SELECT payload_json FROM clients WHERE id = ?", (client_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise KeyError(f"Saved client id {client_id} not found.")
    return deserialize_case(row["payload_json"])


def delete_client(client_id: int, db_path: Optional[Path] = None) -> None:
    """Delete a saved client record by database id."""
    conn = _connect(db_path)
    try:
        conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))
        conn.commit()
    finally:
        conn.close()


def export_case_json(case: TaxCase) -> bytes:
    """Export the current TaxCase as UTF-8 JSON bytes for portable backup."""
    return serialize_case(case).encode("utf-8")


def import_case_json(raw_bytes: bytes) -> TaxCase:
    """Import a TaxCase from JSON backup bytes."""
    return deserialize_case(raw_bytes.decode("utf-8"))
